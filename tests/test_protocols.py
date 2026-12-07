"""Rubric checks for the protocols (Member 2): encapsulation, no loss, no duplicates.

    python tests/test_protocols.py
"""
import asyncio
import sys

from helpers import Server, FakePhone, wait_until, Results

# The TA's test message: Arabic, quotes, braces, pipe, backslash,
# literal \n and \t typed as characters, and several real lines.
TRICKY = ('مرحبا بالعالم "double" \'single\' {braces} [x] | pipe \\ backslash\n'
          'literal \\n and \\t typed as text\n'
          '\n'
          'TLMP/1 SEND\nLength: 999\n\n<- fake header inside body, %41 and %0A too')


async def run_for(proto_a, proto_b, r):
    srv = Server().start()
    tag = f"{proto_a}->{proto_b}"
    try:
        A = await FakePhone(srv, "alice", proto_a).connect("REGISTER")
        B = await FakePhone(srv, "bob", proto_b).connect("REGISTER")
        C = await FakePhone(srv, "carol", proto_a).connect("REGISTER")

        # Encapsulation
        await A.chat("bob", TRICKY)
        await wait_until(lambda: B.bodies_from("alice"))
        r.check(f"[{tag}] special characters arrive exactly as typed",
                B.bodies_from("alice") == [TRICKY])

        # quick burst: each message alone, none merged or split
        B.inbox.clear()
        for i in range(30):
            await A.chat("bob", f"quick {i}|{{}}\\n")
        await wait_until(lambda: len(B.inbox) >= 30)
        r.check(f"[{tag}] 30 quick messages arrive one by one, none merged/split",
                B.bodies_from("alice") == [f"quick {i}|{{}}\\n" for i in range(30)])

        # Scenario A: all online, numbered one by one
        B.inbox.clear()
        for i in range(1, 21):
            await A.chat("bob", str(i))
            await asyncio.sleep(0.01)
        await wait_until(lambda: len(B.inbox) >= 20)
        got = [int(b) for b in B.bodies_from("alice")]
        r.check(f"[{tag}] scenario A (online): no gaps", sorted(set(got)) == list(range(1, 21)))
        r.check(f"[{tag}] scenario A (online): no repeats", len(got) == len(set(got)))

        # Scenario B: recipient in airplane mode, others send, recipient returns
        last = B.last_seq
        await B.airplane_mode()
        for i in range(21, 31):
            await A.chat("bob", str(i))
            await C.chat("bob", f"c{i}")
        await asyncio.sleep(0.3)
        B2 = FakePhone(srv, "bob", proto_b); B2.last_seq = last
        await B2.connect()
        got = [int(b) for b in B2.bodies_from("alice")]
        r.check(f"[{tag}] scenario B (offline): no gaps", got == list(range(21, 31)), str(got))
        r.check(f"[{tag}] scenario B (offline): no repeats",
                len(B2.inbox) == len({m['seq'] for m in B2.inbox}) == 20)

        # Sender re-sends the same message (lost ACK) -> stored and shown once
        B2.inbox.clear()
        await A.chat("bob", "sent twice", msg_id="same-id-1")
        await A.chat("bob", "sent twice", msg_id="same-id-1")
        await asyncio.sleep(0.4)
        r.check(f"[{tag}] re-sent message is not duplicated", B2.bodies_from("alice") == ["sent twice"])

        for p in (A, B2, C):
            await p.close()
    finally:
        srv.stop()


async def main():
    r = Results("Protocol tests")
    for a, b in [("json", "json"), ("tlmp", "tlmp"), ("json", "tlmp")]:
        await run_for(a, b, r)
    return r.done()


if __name__ == "__main__":
    sys.exit(0 if asyncio.run(main()) else 1)
