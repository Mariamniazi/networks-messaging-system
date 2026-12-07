# Evaluation sheet → where it is in our project

Every item of the CSEN 503 rubric (V1), how to show it, the code that does it, and who explains it.
"Test" = the automatic check in `tests/` that already passes.

## Technical items (14 pts)

| Item (pts) | How to show it to the TA | Code | Test | Owner |
|---|---|---|---|---|
| All clients connect (1) | Phones scan the QR on `/dashboard`; count goes up. Close a tab, reopen — it logs in again by itself (saved token). | `server/main.py` (`lan_ip`, `/qr.svg`), `client/js/connection.js` (RESUME) | test_core | M1 |
| Offline sync (1) | B airplane mode, A sends 3, B Wi-Fi back on → messages appear alone. | `connection.js` (8 s watchdog, `online` event, SYNC), `handlers.py` `on_sync`, `database.py` `messages_since` | test_core, test_protocols | M1 + M4 |
| Real-time metrics (1) | `/dashboard`: active connections, msgs/s, bytes/s, avg RTT, processing ms — updates every second. | `server/metrics.py`, `client/dashboard.html` | test_core | M1 |
| Encapsulation (1) | Send Arabic + quotes + {} + \| + \ + typed `\n` `\t` + several lines; then a fast burst. | `protocols/*.py`, `client/js/protocols.js`, `.body { white-space: pre-wrap }` | test_protocols | M2 |
| No message loss (1) | Numbered 1,2,3… online and with recipient in airplane mode. | outbox + ACK in `connection.js`; commit-before-ACK in `database.py`; SYNC | test_protocols | M2 + M3 |
| No duplication (1) | Same numbered test, look for repeats. | `UNIQUE(sender,msg_id)`, client `seen` set of seq | test_protocols | M2 + M3 |
| Simultaneous clients (1) | All phones online at once; silent phone A; laptop browser joins mid-chat; two phones send at same moment. | asyncio task per socket in `ws_chat` | test_core | M1 |
| Bi-directional (1) | Message around the circle; back-and-forth; third phone sees nothing. | `handlers.py` `on_send` (only `to` + sender's devices) | test_core | M1 |
| UI with separate chat logs (1) | Open chat with one user, then another; each has its own log. Groups listed separately. | `client/js/app.js` (`u:`/`g:` chat keys) | browser test | M4 |
| Two protocols (3) | Login one phone with JSON and one with TLMP; they chat together (both run at once). Explain section 5 of the PDF. | `protocols/`, dashboard "Protocol" column | test_protocols | M2 |
| Extra feature: registration + storage (3) | Register, wrong password rejected, `pw_hash` column is not the password; log in on 2nd device → full history; restart server → nothing lost. | `storage/auth.py`, `storage/database.py` | test_features | M3 |
| Extra feature: group chat (3) | Group of 3+; one member offline gets all missed group messages once; group messages never in 1-to-1 chats. | `storage/database.py` (groups), `handlers.py` `on_group_create`/`on_send`, `app.js` | test_features | M3 |
| Graceful close (1) | Close a tab / airplane mode on one phone; others keep chatting; count drops within ~8 s. | `ws_chat` `finally`, `ConnectionManager.remove`, heartbeat=5 | test_core | M1 |
| Clean modular code (1) | Each member finds their part in ~30 s (see table above). | folder per responsibility | — | All |

## PDF (9 pts) — `docs/Design_Document.pdf`

| Item | Where in the PDF |
|---|---|
| Protocol A described (types, format, fields, rules) | Sections 2 + 3 |
| Protocol B described | Sections 2 + 4 |
| Difference A vs B | Section 5 |
| Each feature: what / how + main design decision / known limits | Section 6.1 and 6.2 |
| Three metrics with setup, 10+ samples, table, explanation | Section 7.1 latency, 7.2 protocols, 7.3 scalability (+ 7.4 feature comparison) |

## Presentation and repo (5 pts)

| Item | Status |
|---|---|
| PDF ≤ 3 pages, 11 pt, single-spaced | 3 pages, 11 pt Helvetica (built by `docs/build_pdf.py`) |
| PDF + README in the repo | `docs/Design_Document.pdf`, `README.md` |
| Sections + bullets | yes |
| Folders match parts; README says what + how to run | yes |

## Still to do by the team (cannot be done in code)

- Put your team number and member names in `docs/build_pdf.py` (top lines) and rebuild the PDF.
- Re-run `benchmarks/bench.py` over the real Wi-Fi (near and far from the hotspot) and rebuild the PDF.
- Every member pushes their own files from their own GitHub account (similar number of commits).
- Each member reads the whole code once — the TA can ask anyone about any part.
- Demo day: phones on long auto-lock, same hotspot as the test run, laptop firewall allows Python.
