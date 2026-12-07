"""Live server statistics shown on /dashboard (Member 1).

Tracked:
  * active connections (open sockets) and online users
  * messages per second and bytes per second (in and out), last 1 s and 10 s
  * average round-trip time (server PING -> client PONG)
  * average server processing time per chat message
  * totals and recent events (connect / disconnect / errors)
"""
import collections
import time


class Metrics:
    def __init__(self):
        self.start = time.time()
        self.total_msgs = 0
        self.total_bytes_in = 0
        self.total_bytes_out = 0
        self.dup_dropped = 0
        self.errors = 0
        self._msg_times = collections.deque()          # timestamps of chat msgs
        self._bytes_in = collections.deque()           # (time, n)
        self._bytes_out = collections.deque()
        self._proc_ms = collections.deque(maxlen=200)  # processing times
        self.events = collections.deque(maxlen=12)     # recent log lines
        self.protocol_count = collections.Counter()    # chat msgs per protocol

    # ---- called by the server ----
    def on_message(self, proc_ms: float, protocol: str):
        self.total_msgs += 1
        self._msg_times.append(time.time())
        self._proc_ms.append(proc_ms)
        self.protocol_count[protocol] += 1

    def on_bytes_in(self, n):
        self.total_bytes_in += n
        self._bytes_in.append((time.time(), n))

    def on_bytes_out(self, n):
        self.total_bytes_out += n
        self._bytes_out.append((time.time(), n))

    def event(self, text):
        self.events.appendleft(time.strftime("%I:%M:%S %p ") + text)

    # ---- helpers ----
    @staticmethod
    def _rate(q, window, weight=False):
        now = time.time()
        while q and now - (q[0][0] if weight else q[0]) > 10:
            q.popleft()
        if weight:
            return sum(n for t, n in q if now - t <= window) / window
        return sum(1 for t in q if now - t <= window) / window

    def snapshot(self, manager):
        rtts = [c.rtt_ms for c in manager.clients if c.rtt_ms is not None]
        conns = [{"user": c.user or "(not logged in)", "peer": c.peer,
                  "protocol": c.codec.name,
                  "rtt_ms": round(c.rtt_ms, 1) if c.rtt_ms is not None else None}
                 for c in manager.clients]
        return {
            "active_connections": len(manager.clients),
            "online_users": manager.online_users(),
            "msgs_per_sec_1s": self._rate(self._msg_times, 1),
            "msgs_per_sec_10s": round(self._rate(self._msg_times, 10), 2),
            "bytes_in_per_sec": round(self._rate(self._bytes_in, 1, True)),
            "bytes_out_per_sec": round(self._rate(self._bytes_out, 1, True)),
            "avg_rtt_ms": round(sum(rtts) / len(rtts), 1) if rtts else None,
            "avg_processing_ms": round(sum(self._proc_ms) / len(self._proc_ms), 2)
                                 if self._proc_ms else None,
            "total_messages": self.total_msgs,
            "total_bytes_in": self.total_bytes_in,
            "total_bytes_out": self.total_bytes_out,
            "duplicates_dropped": self.dup_dropped,
            "errors": self.errors,
            "by_protocol": dict(self.protocol_count),
            "uptime_s": int(time.time() - self.start),
            "connections": conns,
            "events": list(self.events),
        }
