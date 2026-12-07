"""Who is connected right now (Member 1).

One Client object = one open WebSocket (one phone tab).
One user can have several clients (phone + laptop), so we keep
    username -> set of Client
"""
import time


class Client:
    def __init__(self, ws, codec, peer: str):
        self.ws = ws              # aiohttp WebSocketResponse
        self.codec = codec        # JsonCodec or TlmpCodec, chosen per socket
        self.peer = peer          # "ip:port", for logs
        self.user = None          # set after LOGIN / REGISTER / RESUME
        self.connected_at = time.time()
        self.rtt_ms = None        # last PING -> PONG round trip


class ConnectionManager:
    def __init__(self, metrics):
        self.metrics = metrics
        self.clients = set()      # every open socket (logged in or not)
        self.by_user = {}         # username -> set(Client)

    def add(self, client):
        self.clients.add(client)

    def login(self, client, username):
        client.user = username
        self.by_user.setdefault(username, set()).add(client)

    def remove(self, client):
        """Called when a socket closes for ANY reason (clean close, crash,
        airplane mode detected by heartbeat). Only this client is removed;
        every other connection is untouched."""
        self.clients.discard(client)
        if client.user and client.user in self.by_user:
            self.by_user[client.user].discard(client)
            if not self.by_user[client.user]:
                del self.by_user[client.user]

    def online_users(self):
        return sorted(self.by_user)

    async def send(self, client, msg: dict) -> bool:
        """Encode with THIS client's protocol and send. Never raises:
        a dead socket must not break the loop that serves other clients."""
        if client.ws.closed:
            return False
        try:
            text = client.codec.encode(msg)
            await client.ws.send_str(text)
            self.metrics.on_bytes_out(len(text.encode("utf-8")))
            return True
        except Exception as e:  # socket died mid-send
            print(f"[send] to {client.user}@{client.peer} failed: {e}")
            return False

    async def send_to_user(self, username, msg: dict, skip=None):
        """Deliver to every device of a user (except `skip`)."""
        for c in list(self.by_user.get(username, ())):
            if c is not skip:
                await self.send(c, msg)

    async def broadcast(self, msg: dict):
        for c in list(self.clients):
            if c.user:
                await self.send(c, msg)
