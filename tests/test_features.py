"""Rubric checks for the two extra features (Member 3):
   1) registration + persistent storage   2) group chat

    python tests/test_features.py
"""
import asyncio
import sqlite3
import sys

import aiohttp

from helpers import Server, FakePhone, wait_until, Results


async def main():
    r = Results("Feature tests")
    srv = Server().start()
    try:
        # ---------- Registration and persistent storage ----------
        A = await FakePhone(srv, "alice", password="s3cret!").connect("REGISTER")
        B = await FakePhone(srv, "bob").connect("REGISTER")
        C = await FakePhone(srv, "carol").connect("REGISTER")
        D = await FakePhone(srv, "dave").connect("REGISTER")
        r.check("Register + log in work", A.authed.is_set() and not A.errors)

        async with aiohttp.ClientSession() as s:
            async with s.ws_connect(f"{srv.url}/ws?proto=json") as ws:
                await ws.send_str('{"type":"LOGIN","username":"alice","password":"wrong"}')
                reply = (await ws.receive()).data
        r.check("Wrong password is rejected", '"login_failed"' in reply, reply[:60])

        db = sqlite3.connect(srv.db)
        stored = db.execute("SELECT pw_hash FROM users WHERE username='alice'").fetchone()[0]
        db.close()
        r.check("Password not stored in plain text", "s3cret!" not in stored, stored[:30] + "...")

        for i in range(5):
            await A.chat("bob", f"history {i}")
            await B.chat("alice", f"reply {i}")
        await asyncio.sleep(0.3)
        A2 = await FakePhone(srv, "alice", password="s3cret!").connect()   # second device, last_seq=0
        hist = [m["body"] for m in A2.inbox]
        # two phones send at once, so compare as a sorted list (order between senders may vary)
        r.check("Second device gets the full history",
                sorted(h for h in hist if h.startswith(("history", "reply"))) ==
                sorted(x for i in range(5) for x in (f"history {i}", f"reply {i}")))

        # Restart the server process: nothing accepted is lost
        ids = [await A.chat("bob", f"before restart {i}") for i in range(5)]
        await wait_until(lambda: all(i in A.acks for i in ids))
        for p in (A, A2, B, C, D):
            await p.close()
        srv.stop()
        srv.start()
        B = await FakePhone(srv, "bob").connect()
        got = [b for b in B.bodies_from("alice") if b.startswith("before restart")]
        r.check("Server restart: no accepted message lost",
                got == [f"before restart {i}" for i in range(5)], f"{len(got)}/5")

        # ---------- Group chat ----------
        A = await FakePhone(srv, "alice", password="s3cret!").connect()
        C = await FakePhone(srv, "carol").connect()
        D = await FakePhone(srv, "dave").connect()
        await A.send({"type": "GROUP_CREATE", "name": "Team 4", "members": ["bob", "carol", "dave"]})
        await wait_until(lambda: A.groups and B.groups and C.groups and D.groups)
        gid = next(iter(A.groups))
        r.check("Group created with 4 members", A.groups[gid]["members"] == ["alice", "bob", "carol", "dave"])

        await A.chat(None, "hello group", group=gid)
        ok = await wait_until(lambda: all("hello group" in p.bodies_from("alice", group=gid) for p in (B, C, D)))
        r.check("Every member gets the group message", ok)

        last = D.last_seq
        await D.airplane_mode()
        for i in range(1, 6):
            await (A if i % 2 else B).chat(None, f"g{i}", group=gid)
        await asyncio.sleep(0.3)
        D2 = FakePhone(srv, "dave"); D2.last_seq = last
        await D2.connect()
        got = [m["body"] for m in D2.inbox if m.get("group") == gid]
        r.check("Offline member gets every missed group message exactly once",
                sorted(got) == ["g1", "g2", "g3", "g4", "g5"], str(got))

        leaked = [m for p in (A, B, C, D2) for m in p.inbox
                  if m["body"].startswith(("g", "hello group")) and "group" not in m]
        r.check("Group messages never appear in one-to-one chats", not leaked)

        outsider = await FakePhone(srv, "zed").connect("REGISTER")
        await outsider.chat(None, "let me in", group=gid)
        await asyncio.sleep(0.3)
        r.check("Non-member cannot post to the group",
                outsider.errors and outsider.errors[-1]["code"] == "not_member")
        for p in (A, B, C, D2, outsider):
            await p.close()
    finally:
        srv.stop()
    return r.done()


if __name__ == "__main__":
    sys.exit(0 if asyncio.run(main()) else 1)
