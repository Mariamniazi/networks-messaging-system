"""Rubric checks for the server core (Member 1).

    python tests/test_core.py
"""
import asyncio
import sys
import time

from helpers import Server, FakePhone, wait_until, Results


async def main():
    r = Results("Core server tests")
    srv = Server().start()
    try:
        names = ["alice", "bob", "carol", "dave"]
        phones = {}
        for i, n in enumerate(names):   # mix both protocols
            phones[n] = await FakePhone(srv, n, "json" if i % 2 == 0 else "tlmp").connect("REGISTER")
        A, B, C, D = (phones[n] for n in names)

        # 1. All clients connect and show in the active-connection count
        m = await srv.metrics()
        r.check("All 4 phones connected and counted", m["active_connections"] == 4,
                f"active={m['active_connections']}")
        await A.close()
        await wait_until(lambda: False, 0.3)
        A = await FakePhone(srv, "alice").connect()
        m = await srv.metrics()
        r.check("A phone closes the app and joins again", m["active_connections"] == 4)

        # 2. Simultaneous connections: A silent, B -> C arrives fast
        t0 = time.perf_counter()
        await B.chat("carol", "B to C while A is silent")
        ok = await wait_until(lambda: "B to C while A is silent" in C.bodies_from("bob"), 2)
        r.check("Silent phone does not block others", ok,
                f"{(time.perf_counter() - t0) * 1000:.1f} ms")

        # a new device joins while B and C chat
        async def chatter():
            for i in range(20):
                await B.chat("carol", f"during-join {i}")
                await asyncio.sleep(0.02)
        joiner = FakePhone(srv, "eve")
        await asyncio.gather(chatter(), joiner.connect("REGISTER"))
        ok = await wait_until(lambda: len([b for b in C.bodies_from("bob") if b.startswith("during-join")]) == 20)
        r.check("New device joins while others chat; chat keeps working", ok)

        # two phones send at the exact same moment
        await asyncio.gather(B.chat("dave", "same moment from B"), C.chat("dave", "same moment from C"))
        ok = await wait_until(lambda: "same moment from B" in D.bodies_from("bob")
                              and "same moment from C" in D.bodies_from("carol"))
        r.check("Two simultaneous sends both arrive complete", ok)

        # 3. Bi-directional around the circle + privacy
        ring = [A, B, C, D]
        for i, p in enumerate(ring):
            await p.chat(ring[(i + 1) % 4].name, f"ring from {p.name}")
        ok = all(await asyncio.gather(*[
            wait_until(lambda p=p, i=i: f"ring from {ring[i - 1].name}" in p.bodies_from(ring[i - 1].name))
            for i, p in enumerate(ring)]))
        r.check("Message around the circle A->B->C->D->A", ok)
        await A.chat("bob", "private ping"); await wait_until(lambda: "private ping" in B.bodies_from("alice"))
        await B.chat("alice", "private pong"); await wait_until(lambda: "private pong" in A.bodies_from("bob"))
        leaked = [m for m in C.inbox + D.inbox if m["body"] in ("private ping", "private pong")]
        r.check("Back-and-forth arrives only at the right phone", not leaked
                and "private pong" in A.bodies_from("bob"))

        # 4. Offline sync: B in airplane mode, A sends 3, B comes back
        await B.airplane_mode()
        for i in range(1, 4):
            await A.chat("bob", f"offline {i}")
        await asyncio.sleep(0.3)
        B2 = FakePhone(srv, "bob", "tlmp"); B2.last_seq = B.last_seq
        await B2.connect()       # reconnect sends SYNC last_seq automatically
        got = B2.bodies_from("alice")
        r.check("Missed messages arrive after reconnect", got == ["offline 1", "offline 2", "offline 3"], str(got))

        # 5. Graceful close: cut C off suddenly, others keep chatting
        before = (await srv.metrics())["active_connections"]
        await C.airplane_mode()
        await A.chat("dave", "still alive?")
        ok = await wait_until(lambda: "still alive?" in D.bodies_from("alice"), 2)
        r.check("Others keep chatting after one phone is cut off", ok)
        t0 = time.time()
        dropped = False
        while time.time() - t0 < 12:
            if (await srv.metrics())["active_connections"] == before - 1:
                dropped = True
                break
            await asyncio.sleep(0.25)
        r.check("Connection count drops by 1 within 10 s", dropped and time.time() - t0 <= 10,
                f"{time.time() - t0:.1f} s")
        r.check("Server still running", srv.proc.poll() is None)

        # 6. Metrics react
        m1 = await srv.metrics()
        for i in range(10):
            await A.chat("dave", f"burst {i}")
        await asyncio.sleep(3.5)   # let at least one PING/PONG happen for RTT
        m2 = await srv.metrics()
        r.check("Metrics react to a burst", m2["total_messages"] >= m1["total_messages"] + 10
                and m2["msgs_per_sec_10s"] > 0 and m2["bytes_in_per_sec"] >= 0 and m2["avg_rtt_ms"] is not None,
                f"msgs/s(10s)={m2['msgs_per_sec_10s']} rtt={m2['avg_rtt_ms']} ms")
        for p in (A, B2, D, joiner):
            await p.close()
    finally:
        srv.stop()
    return r.done()


if __name__ == "__main__":
    sys.exit(0 if asyncio.run(main()) else 1)
