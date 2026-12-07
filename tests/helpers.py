"""Shared test tools: start a real server and fake phones (Member 2).

A FakePhone speaks the real protocol over a real WebSocket, exactly like
the browser client, so the tests check the same thing the TA checks.
"""
import asyncio
import os
import socket
import subprocess
import sys
import tempfile
import time

import aiohttp

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from protocols import get_codec  # noqa: E402


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


class Server:
    """Runs server/main.py as a separate process (like on the laptop)."""

    def __init__(self, db=None):
        self.port = free_port()
        self.db = db or os.path.join(tempfile.mkdtemp(), "test.db")
        self.proc = None

    def start(self):
        self.proc = subprocess.Popen(
            [sys.executable, os.path.join(ROOT, "server", "main.py"),
             "--port", str(self.port), "--db", self.db, "--ip", "127.0.0.1"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(100):
            try:
                socket.create_connection(("127.0.0.1", self.port), 0.1).close()
                return self
            except OSError:
                time.sleep(0.05)
        raise RuntimeError("server did not start")

    def stop(self):
        self.proc.terminate()
        self.proc.wait()

    @property
    def url(self):
        return f"http://127.0.0.1:{self.port}"

    async def metrics(self):
        async with aiohttp.ClientSession() as s:
            async with s.get(self.url + "/api/metrics") as r:
                return await r.json()


class FakePhone:
    def __init__(self, server, name, proto="json", password="pass1234"):
        self.server, self.name, self.password = server, name, password
        self.codec = get_codec(proto)
        self.inbox = []           # every MSG received (duplicates kept, to detect them)
        self.acks = {}
        self.errors = []
        self.groups = {}
        self.last_seq = 0
        self.synced = asyncio.Event()
        self.authed = asyncio.Event()
        self.session = None
        self.ws = None
        self.reader = None
        self.got_msg = asyncio.Event()

    async def connect(self, mode="LOGIN", last_seq=None):
        self.session = aiohttp.ClientSession()
        self.ws = await self.session.ws_connect(
            f"{self.server.url}/ws?proto={self.codec.name}")
        self.synced.clear(); self.authed.clear()
        self.reader = asyncio.create_task(self._read())
        await self.send({"type": mode, "username": self.name, "password": self.password})
        await asyncio.wait_for(self.authed.wait(), 5)
        await self.send({"type": "SYNC",
                         "last_seq": self.last_seq if last_seq is None else last_seq})
        await asyncio.wait_for(self.synced.wait(), 5)
        return self

    async def send(self, msg):
        await self.ws.send_str(self.codec.encode(msg))

    async def _read(self):
        async for frame in self.ws:
            msg = self.codec.decode(frame.data)
            t = msg["type"]
            if t == "AUTH_OK":
                self.authed.set()
            elif t == "SYNC_DONE":
                self.synced.set()
            elif t == "MSG":
                msg["_recv"] = time.perf_counter()
                self.inbox.append(msg)
                self.last_seq = max(self.last_seq, msg["seq"])
                self.got_msg.set()
            elif t == "ACK":
                self.acks[msg["id"]] = msg
            elif t == "GROUP":
                self.groups[msg["group"]] = msg
            elif t == "PING":
                await self.send({"type": "PONG", "t": msg["t"]})
            elif t == "ERROR":
                self.errors.append(msg)
                self.authed.set()

    async def chat(self, to, body, msg_id=None, group=None):
        msg_id = msg_id or f"{self.name}-{time.perf_counter_ns()}"
        m = {"type": "SEND", "id": msg_id, "body": body}
        m.update({"group": group} if group is not None else {"to": to})
        await self.send(m)
        return msg_id

    def bodies_from(self, sender, group=None, one_to_one=False):
        out = []
        for m in self.inbox:
            if m["from"] != sender:
                continue
            if group is not None and m.get("group") != group:
                continue
            if one_to_one and "group" in m:
                continue
            out.append(m["body"])
        return out

    async def airplane_mode(self):
        """Cut the connection WITHOUT a goodbye, like a phone losing Wi-Fi."""
        self.reader.cancel()
        self.ws._response.connection.transport.abort()
        await self.session.close()

    async def close(self):
        if self.reader:
            self.reader.cancel()
        if self.ws and not self.ws.closed:
            await self.ws.close()
        if self.session:
            await self.session.close()


async def wait_until(cond, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        await asyncio.sleep(0.05)
    return cond()


class Results:
    def __init__(self, title):
        self.title, self.rows = title, []

    def check(self, name, ok, detail=""):
        self.rows.append((name, bool(ok), detail))
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))

    def done(self):
        failed = [r for r in self.rows if not r[1]]
        print(f"{self.title}: {len(self.rows) - len(failed)}/{len(self.rows)} passed\n")
        return not failed
