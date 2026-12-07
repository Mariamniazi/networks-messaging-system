"""What the server does with each message type (Member 1).

The handlers only see dicts. They do not know if the phone speaks JSON
or TLMP - the codec of that socket already decoded the text.
"""
import time

MAX_BODY = 10_000  # characters


class Handlers:
    def __init__(self, db, manager, metrics):
        self.db = db
        self.manager = manager
        self.metrics = metrics
        self.table = {
            "REGISTER": self.on_register,
            "LOGIN": self.on_login,
            "RESUME": self.on_resume,
            "SEND": self.on_send,
            "SYNC": self.on_sync,
            "GROUP_CREATE": self.on_group_create,
            "PONG": self.on_pong,
        }

    async def handle(self, client, msg: dict):
        handler = self.table.get(msg["type"])
        if handler is None:
            return await self.error(client, "bad_type",
                                    f"Clients may not send {msg['type']}")
        if msg["type"] not in ("REGISTER", "LOGIN", "RESUME") and not client.user:
            return await self.error(client, "not_logged_in", "Log in first")
        await handler(client, msg)

    async def error(self, client, code, text, msg_id=None):
        self.metrics.errors += 1
        await self.manager.send(client, {"type": "ERROR", "code": code,
                                         "text": text, "id": msg_id})

    # ---------------- login ----------------
    async def on_register(self, client, msg):
        ok, err = self.db.register(msg.get("username", ""), msg.get("password", ""))
        if not ok:
            return await self.error(client, "register_failed", err)
        await self._logged_in(client, msg["username"])

    async def on_login(self, client, msg):
        if not self.db.login(msg.get("username", ""), msg.get("password", "")):
            return await self.error(client, "login_failed",
                                    "Wrong username or password")
        await self._logged_in(client, msg["username"])

    async def on_resume(self, client, msg):
        user = self.db.user_for_token(msg.get("token"))
        if not user:
            return await self.error(client, "bad_token", "Session expired")
        await self._logged_in(client, user, token=msg.get("token"))

    async def _logged_in(self, client, username, token=None):
        token = token or self.db.create_session(username)
        self.manager.login(client, username)
        self.metrics.event(f"{username} logged in ({client.codec.name}, {client.peer})")
        print(f"[login] {username} from {client.peer} using {client.codec.name}")
        await self.manager.send(client, {"type": "AUTH_OK", "user": username,
                                         "token": token})
        for g in self.db.groups_of(username):
            await self.manager.send(client, self._group_msg(g))
        await self.broadcast_users()
        # The client now sends SYNC with the last seq it has.

    async def broadcast_users(self):
        await self.manager.broadcast({"type": "USERS",
                                      "users": self.db.all_users(),
                                      "online": self.manager.online_users()})

    # ---------------- chat messages ----------------
    async def on_send(self, client, msg):
        t0 = time.perf_counter()
        msg_id, body = str(msg.get("id", "")), msg.get("body")
        if not msg_id or body is None:
            return await self.error(client, "bad_send", "id and body required", msg_id)
        if len(body) > MAX_BODY:
            return await self.error(client, "too_long", "Message too long", msg_id)

        to, group = msg.get("to"), msg.get("group")
        if group is not None:                       # ---- group message
            members = self.db.group_members(int(group))
            if client.user not in members:
                return await self.error(client, "not_member", "Not in this group", msg_id)
            row, new = self.db.save_message(client.user, msg_id, body, group_id=int(group))
            receivers = members
        else:                                       # ---- one-to-one
            if not to or not self.db.user_exists(to):
                return await self.error(client, "no_user", f"No user {to!r}", msg_id)
            row, new = self.db.save_message(client.user, msg_id, body, recipient=to)
            receivers = [to, client.user]           # sender's other devices too

        out = self.row_to_msg(row)
        if new:
            for user in dict.fromkeys(receivers):   # unique, keep order
                await self.manager.send_to_user(user, out, skip=client)
            where = f"group {group}" if group is not None else to
            print(f"[msg #{row['seq']}] {client.user} -> {where} "
                  f"({len(body.encode())} bytes, {client.codec.name})")
        else:
            self.metrics.dup_dropped += 1           # re-send: ACK again only
        await self.manager.send(client, {"type": "ACK", "id": msg_id,
                                         "seq": row["seq"], "ts": row["ts"]})
        self.metrics.on_message((time.perf_counter() - t0) * 1000, client.codec.name)

    @staticmethod
    def row_to_msg(row):
        m = {"type": "MSG", "seq": row["seq"], "id": row["msg_id"],
             "from": row["sender"], "body": row["body"], "ts": row["ts"]}
        if row["group_id"] is not None:
            m["group"] = row["group_id"]
        else:
            m["to"] = row["recipient"]
        return m

    async def on_sync(self, client, msg):
        """Client (re)connected: send every message with seq > last_seq."""
        last = int(msg.get("last_seq") or 0)
        rows = self.db.messages_since(client.user, last)
        for row in rows:
            await self.manager.send(client, self.row_to_msg(row))
        await self.manager.send(client, {"type": "SYNC_DONE", "count": len(rows)})
        if rows:
            print(f"[sync] {client.user}: sent {len(rows)} missed message(s)")

    # ---------------- groups ----------------
    @staticmethod
    def _group_msg(g):
        return {"type": "GROUP", "group": g["id"], "name": g["name"],
                "members": g["members"]}

    async def on_group_create(self, client, msg):
        name = (msg.get("name") or "").strip()[:40]
        members = [m for m in msg.get("members", []) if m]
        unknown = [m for m in members if not self.db.user_exists(m)]
        if not name or unknown:
            return await self.error(client, "bad_group",
                                    f"Unknown users: {unknown}" if unknown else "Name required")
        gid, all_members = self.db.create_group(name, client.user, members)
        g = {"id": gid, "name": name, "members": all_members}
        self.metrics.event(f"group '{name}' created by {client.user}")
        for m in all_members:
            await self.manager.send_to_user(m, self._group_msg(g))

    # ---------------- heartbeat ----------------
    async def on_pong(self, client, msg):
        if "t" in msg:
            client.rtt_ms = time.time() * 1000 - int(msg["t"])
