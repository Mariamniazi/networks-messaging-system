# CSEN 503 — Real-Time Client-Server Messaging System

A chat app for phones on the same Wi-Fi. One laptop runs the server; every
phone opens a web page (no install). Built in Python (aiohttp + SQLite) with a
plain HTML/JS client.

**Two application-layer protocols:** JSON and our own **TLMP** (HTTP-like text
protocol). Both run at the same time; each phone picks one at login.
**Two extra features:** user registration with persistent storage, and group chat.

The full design (protocols, features, performance) is in
[`docs/Design_Document.pdf`](docs/Design_Document.pdf).

## Folder layout

| Folder | What is inside | Owner |
|---|---|---|
| `server/` | WebSocket server, routing, offline sync, heartbeat, live metrics | Member 1 |
| `protocols/` | Protocol A (JSON) and Protocol B (TLMP) codecs | Member 2 |
| `storage/` | SQLite database, password hashing, groups | Member 3 |
| `client/` | Phone web app (`index.html`, `js/`), metrics dashboard | Members 4 & 1 |
| `benchmarks/` | Performance measurements used in the PDF | Member 2 |
| `tests/` | Automatic checks for every rubric item | All |
| `docs/` | Design document PDF + the script that builds it | Member 4 |

## How to run

1. Install Python 3.10+ on the laptop, then:
   ```
   pip install -r requirements.txt
   python server/main.py
   ```
2. The terminal prints an address such as `http://192.168.43.20:8080` and a QR code.
3. Connect every phone to the **same Wi-Fi/hotspot**, open that address (or scan the
   QR code), tap **Register**, choose JSON or TLMP.
4. Open `http://<address>:8080/dashboard` on the laptop to see the live metrics.

Options: `--port 9000`, `--db chat.db`, `--ip 192.168.43.20` (address shown in the QR code).

**Before the demo:** set every phone's auto-lock to 10 minutes, and do one full
test run on the same hotspot (some hotspots block devices from reaching each other).
If phones cannot connect, allow Python through the laptop firewall.

## Tests and benchmarks

```
python tests/run_all.py                       # every rubric item, about 1 minute
python benchmarks/bench.py                    # performance on this laptop
python benchmarks/bench.py --server http://192.168.43.20:8080 --label near   # from a 2nd laptop over Wi-Fi
python docs/build_pdf.py                      # rebuild the PDF with the newest results
```

## How it works (short)

- Every message gets a client `id` and a server `seq`. The server saves it to SQLite,
  then sends `ACK`. Unacknowledged messages are re-sent; `UNIQUE(sender, id)` stops duplicates.
- After a reconnect the phone sends `SYNC last_seq=N` and receives every message with `seq > N`.
- The server PINGs every 3 s. A phone that hears nothing for 8 s, or gets the browser
  `online` event, reconnects by itself — no refresh.
- A closed or dead socket only removes that one client; the heartbeat closes it within ~8 s.
