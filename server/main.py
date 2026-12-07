"""Start the chat server (Member 1).

    python server/main.py            (port 8080)
    python server/main.py --port 9000 --db chat.db

Routes
  /             web client (phones open this)
  /ws?proto=X   WebSocket for chat, X = json or tlmp
  /dashboard    live metrics page;  /metrics-ws  pushes stats every second
  /qr.svg       QR code of the server address (shown on the dashboard)
"""
import argparse
import asyncio
import io
import os
import socket
import sys
import time

from aiohttp import web, WSMsgType

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)  # so "protocols" and "storage" can be imported

from protocols import get_codec, ProtocolError          # noqa: E402
from storage import Database                            # noqa: E402
from server.connections import Client, ConnectionManager  # noqa: E402
from server.handlers import Handlers                    # noqa: E402
from server.metrics import Metrics                      # noqa: E402

CLIENT_DIR = os.path.join(ROOT, "client")
PING_EVERY = 3      # seconds between server PINGs (client reconnects after 8 s of silence)
HEARTBEAT = 5       # WebSocket-level ping; dead sockets closed within ~8 s


def lan_ip() -> str:
    """The laptop's address on the Wi-Fi / hotspot network."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))   # no packet is sent
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


async def ws_chat(request):
    """One phone = one run of this function, as an asyncio task.
    All phones run at the same time; a silent phone never blocks others."""
    app = request.app
    codec = get_codec(request.query.get("proto", "json"))
    ws = web.WebSocketResponse(heartbeat=HEARTBEAT, max_msg_size=1 << 20)
    await ws.prepare(request)

    peer = "%s:%s" % (request.transport.get_extra_info("peername") or ("?", "?"))[:2]
    client = Client(ws, codec, peer)
    manager, metrics, handlers = app["manager"], app["metrics"], app["handlers"]
    manager.add(client)
    metrics.event(f"connected {peer} ({codec.name})")
    try:
        async for frame in ws:
            if frame.type != WSMsgType.TEXT:
                continue
            metrics.on_bytes_in(len(frame.data.encode("utf-8")))
            try:
                msg = codec.decode(frame.data)
            except ProtocolError as e:
                await handlers.error(client, "protocol_error", str(e))
                continue
            try:
                await handlers.handle(client, msg)
            except Exception as e:       # a bug in one message never kills the server
                print(f"[error] {client.user}: {e!r}")
                await handlers.error(client, "server_error", "Internal error",
                                     msg.get("id"))
    finally:
        # Reached on clean close, crash, closed tab, or heartbeat timeout.
        manager.remove(client)
        metrics.event(f"disconnected {client.user or peer}")
        print(f"[close] {client.user or '-'} {peer}  "
              f"(active: {len(manager.clients)})")
        if client.user:
            await handlers.broadcast_users()
    return ws


async def ping_loop(app):
    """App-level PING lets us measure round-trip time and lets the phone
    notice a dead connection (no PING for 8 s -> reconnect)."""
    manager = app["manager"]
    while True:
        await asyncio.sleep(PING_EVERY)
        t = int(time.time() * 1000)
        for c in list(manager.clients):
            if c.user:
                await manager.send(c, {"type": "PING", "t": t})


async def metrics_ws(request):
    ws = web.WebSocketResponse(heartbeat=HEARTBEAT)
    await ws.prepare(request)
    app = request.app
    try:
        while not ws.closed:
            snap = app["metrics"].snapshot(app["manager"])
            snap["url"] = app["url"]
            await ws.send_json(snap)
            await asyncio.sleep(1)
    except (ConnectionResetError, RuntimeError):
        pass
    return ws


async def metrics_json(request):
    return web.json_response(request.app["metrics"].snapshot(request.app["manager"]))


async def qr_svg(request):
    try:
        import qrcode
        import qrcode.image.svg
        img = qrcode.make(request.app["url"],
                          image_factory=qrcode.image.svg.SvgPathImage)
        buf = io.BytesIO()
        img.save(buf)
        return web.Response(body=buf.getvalue(), content_type="image/svg+xml")
    except ImportError:
        return web.Response(status=404, text="pip install qrcode")


def page(name):
    async def handler(request):
        return web.FileResponse(os.path.join(CLIENT_DIR, name),
                                headers={"Cache-Control": "no-store"})
    return handler


def build_app(db_path, url):
    app = web.Application()
    metrics = Metrics()
    manager = ConnectionManager(metrics)
    db = Database(db_path)
    app.update(db=db, metrics=metrics, manager=manager, url=url,
               handlers=Handlers(db, manager, metrics))
    app.router.add_get("/", page("index.html"))
    app.router.add_get("/dashboard", page("dashboard.html"))
    app.router.add_get("/ws", ws_chat)
    app.router.add_get("/metrics-ws", metrics_ws)
    app.router.add_get("/api/metrics", metrics_json)
    app.router.add_get("/qr.svg", qr_svg)
    app.router.add_static("/static", CLIENT_DIR)

    async def start_bg(app):
        app["ping_task"] = asyncio.create_task(ping_loop(app))

    async def stop_bg(app):
        app["ping_task"].cancel()
        db.close()

    app.on_startup.append(start_bg)
    app.on_cleanup.append(stop_bg)
    return app


def main():
    sys.stdout.reconfigure(line_buffering=True)  # logs appear immediately
    ap = argparse.ArgumentParser(description="CSEN 503 chat server")
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--db", default=os.path.join(ROOT, "chat.db"))
    ap.add_argument("--ip", default=None, help="address to show in the QR code")
    args = ap.parse_args()

    url = f"http://{args.ip or lan_ip()}:{args.port}"
    print("=" * 52)
    print(f" Chat:      {url}   <- open on every phone")
    print(f" Dashboard: {url}/dashboard")
    print("=" * 52)
    try:
        import qrcode
        q = qrcode.QRCode(border=1)
        q.add_data(url)
        q.print_ascii(invert=True)
    except ImportError:
        pass
    web.run_app(build_app(args.db, url), host="0.0.0.0", port=args.port,
                print=None)


if __name__ == "__main__":
    main()
