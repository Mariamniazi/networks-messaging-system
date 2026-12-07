"""Performance evaluation (Member 2).

Measures the metrics reported in the PDF. Sender and receiver run in this
same process, so both timestamps come from ONE clock (no clock-sync error).

    python benchmarks/bench.py                         # starts its own server on this laptop
    python benchmarks/bench.py --server http://192.168.1.5:8080 --label far
        (run from a 2nd laptop over Wi-Fi, e.g. once near the router, once far away)

Metrics
  1. latency       : A -> B one-to-one, N messages, avg / median / p95 (ms)
  2. protocols     : JSON vs TLMP, latency + bytes on the wire, 3 message sizes
  3. scalability   : 2, 5, 10, 20 clients all chatting at once
  4. feature       : group chat fan-out (group of 3, 5, 10) vs one-to-one
Results are printed and saved to benchmarks/results.md and results.json.
"""
import argparse
import asyncio
import json
import os
import statistics
import subprocess
import sys
import tempfile
import time

import aiohttp

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from protocols import get_codec  # noqa: E402

RUN = str(int(time.time()))[-5:]   # unique usernames for every run


class Bot:
    def __init__(self, url, name, proto):
        self.url, self.name, self.codec = url, name, get_codec(proto)
        self.recv_times = {}           # body -> perf_counter when received
        self.bytes_out = 0

    async def start(self):
        self.session = aiohttp.ClientSession()
        self.ws = await self.session.ws_connect(f"{self.url}/ws?proto={self.codec.name}")
        self.task = asyncio.create_task(self.read())
        self.ready = asyncio.Event()
        self.groups = {}
        await self.raw({"type": "REGISTER", "username": self.name, "password": "bench123"})
        await asyncio.wait_for(self.ready.wait(), 10)
        return self

    async def raw(self, msg):
        text = self.codec.encode(msg)
        self.bytes_out += len(text.encode())
        await self.ws.send_str(text)

    async def read(self):
        async for f in self.ws:
            m = self.codec.decode(f.data)
            if m["type"] == "AUTH_OK":
                self.ready.set()
            elif m["type"] == "MSG":
                self.recv_times[m["body"]] = time.perf_counter()
            elif m["type"] == "GROUP":
                self.groups[m["name"]] = m["group"]
            elif m["type"] == "PING":
                await self.raw({"type": "PONG", "t": m["t"]})

    async def send(self, body, to=None, group=None):
        msg = {"type": "SEND", "id": body[:40], "body": body}
        msg.update({"group": group} if group else {"to": to})
        t = time.perf_counter()
        await self.raw(msg)
        return t

    async def stop(self):
        self.task.cancel()
        await self.ws.close()
        await self.session.close()


def stats(samples_ms):
    s = sorted(samples_ms)
    return {"n": len(s), "avg": round(statistics.mean(s), 2),
            "median": round(statistics.median(s), 2),
            "p95": round(s[int(0.95 * (len(s) - 1))], 2)}


async def wait_for(bot, body, timeout=5):
    end = time.time() + timeout
    while body not in bot.recv_times:
        if time.time() > end:
            raise TimeoutError(body)
        await asyncio.sleep(0.0005)
    return bot.recv_times[body]


SPECIAL = 'مرحبا "quote" {x}\n\\ |\n'   # Arabic, quotes, new lines, backslash


def payload(tag, i, size, special=False):
    head = f"{tag}-{RUN}-{i}|"
    fill = SPECIAL if special else "x"
    body = head + fill * (max(0, size - len(head)) // len(fill) + 1)
    return body[:max(size, len(head))]


async def one_to_one(url, proto, n, size, tag, special=False):
    a = await Bot(url, f"a{tag}{RUN}", proto).start()
    b = await Bot(url, f"b{tag}{RUN}", proto).start()
    lat = []
    a.bytes_out = 0
    for i in range(n):
        body = payload(tag, i, size, special)
        t = await a.send(body, to=b.name)
        lat.append((await wait_for(b, body) - t) * 1000)
        await asyncio.sleep(0.01)
    per_msg = a.bytes_out / n
    await a.stop(); await b.stop()
    return stats(lat), per_msg


async def bench_latency(url, n, label):
    s, _ = await one_to_one(url, "json", n, 100, f"lat{label}")
    return {"label": label, "protocol": "json", "size_bytes": 100, "clients": 2, **s}


async def bench_protocols(url, n):
    rows = []
    for size, special in ((20, False), (1000, False), (10000, False), (1000, True)):
        for proto in ("json", "tlmp"):
            s, per = await one_to_one(url, proto, n, size, f"p{proto[0]}{size}{int(special)}", special)
            rows.append({"protocol": proto,
                         "body": f"{size} chars" + (" special" if special else " plain"),
                         "wire_bytes_per_msg": round(per, 1), **s})
    return rows


async def bench_scalability(url, n_each):
    rows = []
    for k in (2, 5, 10, 20):
        bots = [await Bot(url, f"s{k}_{i}_{RUN}", "json").start() for i in range(k)]
        lat = []

        async def worker(i):
            me, peer = bots[i], bots[(i + 1) % k]
            for j in range(n_each):
                body = payload(f"s{k}-{i}", j, 100)
                t = await me.send(body, to=peer.name)
                lat.append((await wait_for(peer, body, 10) - t) * 1000)
                await asyncio.sleep(0.02)

        t0 = time.perf_counter()
        await asyncio.gather(*[worker(i) for i in range(k)])
        dur = time.perf_counter() - t0
        rows.append({"clients": k, "messages": len(lat),
                     "throughput_msg_s": round(len(lat) / dur, 1), **stats(lat)})
        for b in bots:
            await b.stop()
    return rows


async def bench_group(url, n):
    rows = []
    s, _ = await one_to_one(url, "json", n, 100, "g1to1")
    rows.append({"mode": "one-to-one", "receivers": 1, **s})
    for size in (3, 5, 10):
        bots = [await Bot(url, f"g{size}_{i}_{RUN}", "json").start() for i in range(size)]
        owner = bots[0]
        await owner.raw({"type": "GROUP_CREATE", "name": f"bench{size}{RUN}",
                         "members": [b.name for b in bots[1:]]})
        while f"bench{size}{RUN}" not in owner.groups:
            await asyncio.sleep(0.01)
        gid = owner.groups[f"bench{size}{RUN}"]
        lat = []
        for i in range(n):
            body = payload(f"grp{size}", i, 100)
            t = await owner.send(body, group=gid)
            done = [await wait_for(b, body) for b in bots[1:]]
            lat.append((max(done) - t) * 1000)      # time until the LAST member has it
            await asyncio.sleep(0.01)
        rows.append({"mode": "group", "receivers": size - 1, **stats(lat)})
        for b in bots:
            await b.stop()
    return rows


def table(rows):
    keys = list(rows[0])
    out = ["| " + " | ".join(keys) + " |", "|" + "---|" * len(keys)]
    out += ["| " + " | ".join(str(r[k]) for k in keys) + " |" for r in rows]
    return "\n".join(out)


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--server", help="URL of a running server (default: start one locally)")
    ap.add_argument("--label", default="same-laptop", help="setup name, e.g. near / far")
    ap.add_argument("-n", type=int, default=50, help="messages per test")
    args = ap.parse_args()

    proc = None
    url = args.server
    if not url:
        db = os.path.join(tempfile.mkdtemp(), "bench.db")
        proc = subprocess.Popen([sys.executable, os.path.join(ROOT, "server", "main.py"),
                                 "--port", "8099", "--db", db, "--ip", "127.0.0.1"],
                                stdout=subprocess.DEVNULL)
        await asyncio.sleep(1.5)
        url = "http://127.0.0.1:8099"
    try:
        res = {"setup": {"server": url, "label": args.label, "n": args.n,
                         "date": time.strftime("%Y-%m-%d %I:%M %p")}}
        print("1) latency ..."); res["latency"] = [await bench_latency(url, args.n, args.label)]
        print("2) protocols ..."); res["protocols"] = await bench_protocols(url, args.n)
        print("3) scalability ..."); res["scalability"] = await bench_scalability(url, max(10, args.n // 5))
        print("4) group vs one-to-one ..."); res["group"] = await bench_group(url, args.n)
    finally:
        if proc:
            proc.terminate()

    md = [f"# Benchmark results ({res['setup']['label']}, {res['setup']['date']})",
          f"Server: {url}, {args.n} messages per test, times in ms\n"]
    for k, title in [("latency", "1. Latency (100-byte messages, JSON, 2 clients)"),
                     ("protocols", "2. JSON vs TLMP"),
                     ("scalability", "3. Scalability (each client sends to the next one)"),
                     ("group", "4. Group chat fan-out vs one-to-one (time until last member has it)")]:
        md += [f"## {title}", table(res[k]), ""]
    text = "\n".join(md)
    print("\n" + text)
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "results.md"), "w") as f:
        f.write(text + "\n")
    with open(os.path.join(here, "results.json"), "w") as f:
        json.dump(res, f, indent=2)


if __name__ == "__main__":
    asyncio.run(main())
