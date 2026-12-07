"""Builds docs/Design_Document.pdf (Member 4).

Rules from the rubric: max 3 pages, single-spaced, 11 pt, PDF, sections + bullets.
The performance tables are filled from benchmarks/results.json, so after
re-running the benchmark over Wi-Fi just run:   python docs/build_pdf.py
"""
import json
import os

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import (KeepTogether, ListFlowable, ListItem, Paragraph,
                                SimpleDocTemplate, Spacer, Table, TableStyle)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FS = 11  # font size everywhere (rubric: 11-12 pt)

body = ParagraphStyle("b", fontName="Helvetica", fontSize=FS, leading=FS * 1.17)
mono = ParagraphStyle("m", parent=body, fontName="Courier", fontSize=FS, leading=FS * 1.1)
h1 = ParagraphStyle("h1", parent=body, fontName="Helvetica-Bold", fontSize=FS + 1,
                    spaceBefore=5, spaceAfter=1, textColor=colors.HexColor("#1e3a8a"))
title = ParagraphStyle("t", parent=body, fontName="Helvetica-Bold", fontSize=12)
cell = ParagraphStyle("c", parent=body, leading=FS * 1.1)


def bullets(items):
    return ListFlowable([ListItem(Paragraph(t, body), leftIndent=10, value="•")
                         for t in items], bulletType="bullet", start="•",
                        leftIndent=10, bulletFontSize=FS)


def table(rows, widths):
    t = Table([[Paragraph(str(c), cell) for c in r] for r in rows], colWidths=widths, hAlign="LEFT")
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e0e7ff")),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 1), ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]))
    return t


def load_results():
    path = os.path.join(ROOT, "benchmarks", "results.json")
    with open(path) as f:
        return json.load(f)


def build():
    r = load_results()
    setup = r["setup"]
    where = ("server and test clients on the same laptop (loopback)"
             if setup["label"] == "same-laptop" else
             f"test laptop on Wi-Fi, position: {setup['label']}")
    W = A4[0] - 3 * cm
    s = []
    add = s.append

    add(Paragraph("CSEN 503 Real-Time Messaging System — Design Document (Team 1)", title))
    add(Paragraph("Members: Mariam Niazi (server core) · Maryam tamemy (protocols) · Salma helaly (storage + groups) · "
                  "Habiba Essam (web client + docs). Python 3 + aiohttp server, phone web client.", body))

    add(Paragraph("1. Architecture and layer decisions", h1))
    add(bullets([
        "<b>Network/link:</b> laptop = server, phones = clients on the same Wi-Fi/hotspot. Server binds "
        "0.0.0.0:8080 and prints its LAN address + QR code; phones just open the URL (no config on phones).",
        "<b>Transport:</b> TCP via WebSocket (phone browsers cannot open raw TCP). One asyncio task per "
        "socket, so a silent or joining phone never blocks others. Heartbeat (5 s) closes dead sockets "
        "within ~8 s; each close only removes that client.",
        "<b>Application:</b> two protocols (JSON, TLMP) behind one codec interface; the server logic only "
        "sees decoded messages, so both protocols run <b>at the same time</b> (chosen per phone at login).",
        "<b>Reliability:</b> client id per message + server <i>seq</i>. Message saved to SQLite <b>before</b> "
        "ACK; unACKed messages stay in the phone outbox and are re-sent; UNIQUE(sender,id) drops re-sends "
        "(no duplicates); client ignores a seq it already has. Reconnect sends SYNC(last_seq) and the server "
        "replays every seq &gt; last_seq (no loss).",
        "<b>Offline detection:</b> server PINGs every 3 s; the phone reconnects on 8 s of silence or on the "
        "browser 'online' event, with no manual refresh.",
        "<b>Metrics (/dashboard, live via WebSocket every 1 s):</b> active connections, msgs/s, bytes/s in/out, "
        "avg RTT (PING-PONG), avg processing time, totals, duplicates dropped, connection list, events.",
    ]))

    add(Paragraph("2. Shared message types (both protocols)", h1))
    add(table([
        ["Type", "Dir.", "Fields and meaning"],
        ["REGISTER / LOGIN", "C→S", "username, password"],
        ["RESUME", "C→S", "token — log back in after reload/reconnect"],
        ["AUTH_OK", "S→C", "user, token (session token for RESUME)"],
        ["SEND", "C→S", "id (client-made, unique per sender), to (user) <b>or</b> group (int), body (any text)"],
        ["ACK", "S→C", "id, seq (global order number), ts (server time ms) — message is stored"],
        ["MSG", "S→C", "seq, id, from, to <b>or</b> group, body, ts — delivered message"],
        ["SYNC / SYNC_DONE", "C→S / S→C", "last_seq = highest seq the phone has / count replayed"],
        ["USERS", "S→C", "users (all registered), online (connected now)"],
        ["GROUP_CREATE / GROUP", "C→S / S→C", "name, members (list) / group, name, members"],
        ["PING / PONG", "both", "t (server ms) — RTT metric and liveness"],
        ["ERROR", "S→C", "code (e.g. login_failed, not_member), text, id (if about a SEND)"],
    ], [3.9 * cm, 2.1 * cm, W - 6 * cm]))
    add(Paragraph("Rules: values are strings, ints (seq, last_seq, ts, t, group, count) or lists of strings; "
                  "one WebSocket frame = one message; everything except REGISTER/LOGIN/RESUME needs login.", body))

    add(Paragraph("3. Protocol A — JSON", h1))
    add(bullets([
        "<b>Format:</b> one JSON object per frame, field <i>type</i> + the fields above. "
        "Example: <font face='Courier'>{\"type\":\"SEND\",\"id\":\"k3j9\",\"to\":\"bob\",\"body\":\"hi\"}</font>",
        "<b>Rules:</b> UTF-8, ensure_ascii off (Arabic sent as-is); quotes, \\ and new lines are escaped by JSON; "
        "decoder rejects bad JSON, unknown types and non-integer int fields with an ERROR.",
    ]))
    add(Paragraph("4. Protocol B — TLMP (Text Line Messaging Protocol, our design)", h1))
    add(Paragraph("TLMP/1 SEND<br/>Id: k3j9<br/>To: bob<br/>Length: 11<br/><br/>hello world", mono))
    add(bullets([
        "<b>Start line</b> = version + type. <b>Headers</b> = <i>Name: value</i>, one per line (field last_seq → "
        "header Last-Seq). Empty line ends headers; then the <b>body</b>.",
        "<b>Encapsulation:</b> header values are percent-encoded (%0A, %3A...) so they never break a line; lists "
        "are comma-separated encoded items. The body is <b>raw, not escaped</b>; <i>Length</i> = body size in UTF-8 "
        "bytes, and a mismatch is rejected. So quotes, braces, |, \\, literal \\n and real new lines arrive unchanged.",
    ]))
    add(Paragraph("5. How A and B differ", h1))
    add(bullets([
        "<b>Framing of the body:</b> JSON escapes special characters inside a string; TLMP sends the body raw and "
        "trusts a byte-length field (like HTTP Content-Length).",
        "<b>Size:</b> TLMP is smaller for text with quotes/new lines (no escaping), JSON is nearly equal for plain text (see 7.2).",
        "<b>Parsing:</b> JSON uses a ready library and is self-describing; TLMP needs our own parser but is human-readable "
        "line by line and can carry a body without touching it. JSON supports nesting; TLMP only flat fields + string lists.",
    ]))

    add(Paragraph("6. Additional features", h1))
    add(Paragraph("<b>6.1 Registration and persistent storage</b>", body))
    add(bullets([
        "<b>What:</b> register/log in with username + password; full history on any device; nothing lost on server restart.",
        "<b>How / main design decision:</b> passwords stored as <b>PBKDF2-SHA256 with random salt</b> (never plain text, "
        "constant-time compare). SQLite (WAL, synchronous=FULL); each message is committed <b>before the ACK</b>. "
        "Login on a new device = SYNC(last_seq=0) → full history. Session token lets a reloaded page log in again.",
        "<b>Known limits:</b> no password reset or account deletion; HTTP (not HTTPS) so passwords cross the Wi-Fi "
        "unencrypted; single SQLite file (one server only); tokens never expire.",
    ]))
    add(Paragraph("<b>6.2 Group chat</b>", body))
    add(bullets([
        "<b>What:</b> create a named group (3+ members), every member receives every group message.",
        "<b>How / main design decision:</b> a group message is stored <b>once</b> (group_id set, recipient NULL) and the "
        "server fans it out to all online members' sockets; offline members get it through SYNC because the query "
        "includes their groups. Seq dedupe means exactly once. The client puts it only in the <i>g:id</i> chat, never in a 1-to-1 chat.",
        "<b>Known limits:</b> members are fixed at creation (no add/leave); no admin roles; no per-member read receipts.",
    ]))

    add(Paragraph("7. Performance evaluation", h1))
    add(Paragraph(f"Method: <font face='Courier'>benchmarks/bench.py</font>; {where}; sender and receiver "
                  f"in one process (one clock). {setup['n']} messages per test, one every 10 ms, latency = "
                  "send → receive at recipient. Date: " + setup["date"] + ".", body))

    lat = r["latency"][0]
    add(Paragraph(f"<b>7.1 Latency</b> (2 clients, JSON, 100-byte body): avg <b>{lat['avg']} ms</b>, median "
                  f"{lat['median']} ms, p95 {lat['p95']} ms over {lat['n']} messages. Explanation: the server "
                  "work (decode, SQLite commit, encode) is about 1–2 ms; over Wi-Fi the radio link adds most of the delay.", body))

    add(Spacer(1, 3))
    prot = [["Protocol", "Body", "Bytes/msg", "Avg ms", "p95 ms"]] + [
        [p["protocol"].upper(), p["body"], p["wire_bytes_per_msg"], p["avg"], p["p95"]] for p in r["protocols"]]
    add(KeepTogether([Paragraph("<b>7.2 Protocol comparison</b> (same setup, 2 clients)", body),
                      table(prot, [2.3 * cm, 4.6 * cm, 2.6 * cm, 2.3 * cm, 2.3 * cm])]))
    js = [p for p in r["protocols"] if "special" in p["body"]]
    if len(js) == 2:
        a, b = js
        extra = round(100 * (a["wire_bytes_per_msg"] - b["wire_bytes_per_msg"]) / b["wire_bytes_per_msg"])
        add(Paragraph(f"Explanation: plain text costs the same in both; with quotes, \\ and new lines JSON is "
                      f"~{extra}% bigger because of escaping, TLMP sends the body raw. Latency is equal within noise.", body))

    sc = [["Clients", "Messages", "Throughput msg/s", "Avg ms", "p95 ms"]] + [
        [x["clients"], x["messages"], x["throughput_msg_s"], x["avg"], x["p95"]] for x in r["scalability"]]
    add(KeepTogether([Paragraph("<b>7.3 Scalability</b> (all clients chat at once, each to the next, JSON, 100 B)", body),
                      table(sc, [2.3 * cm, 2.5 * cm, 4 * cm, 2.4 * cm, 2.4 * cm])]))
    add(Paragraph("Explanation: one event loop serves all sockets; throughput grows with clients while "
                  "average latency barely changes — enough headroom for a team-sized chat.", body))

    gr = [["Mode", "Receivers", "Avg ms (last member)", "p95 ms"]] + [
        [g["mode"], g["receivers"], g["avg"], g["p95"]] for g in r["group"]]
    add(KeepTogether([Paragraph("<b>7.4 Feature comparison: group fan-out vs one-to-one</b>", body),
                      table(gr, [3.2 * cm, 2.6 * cm, 4.4 * cm, 2.4 * cm])]))
    add(Paragraph("Explanation: the group message is written to disk once, then sent to each member, so the "
                  "extra cost per extra member is small (one encode + one socket write).", body))

    doc = SimpleDocTemplate(os.path.join(HERE, "Design_Document.pdf"), pagesize=A4,
                            leftMargin=1.5 * cm, rightMargin=1.5 * cm, topMargin=1.3 * cm,
                            bottomMargin=1.3 * cm, title="CSEN 503 Design Document")
    doc.build(s)


if __name__ == "__main__":
    build()
    print("wrote docs/Design_Document.pdf")
