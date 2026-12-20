"""ws://localhost:8765/call  -  one call per connection. See INTERFACE.md."""
import argparse
import asyncio
import hashlib
import json
import logging
import os
import pathlib
import re
import signal
import time
from urllib.parse import urlparse

import websockets

from .call import Call
from .versions import ROOT, load

MAX_CALLS = int(os.environ.get("RIA_MAX_CALLS", "20"))
CALLS = pathlib.Path(os.environ.get("RIA_CALLS_DIR", ROOT / "calls"))
log = logging.getLogger("ria")


def call_folder(call_id):
    """calls/<call_id>. An id that isn't a plain name is replaced by a safe one, so it can't leave the folder."""
    text = str(call_id)
    safe = text if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}", text) else \
        (re.sub(r"[^A-Za-z0-9_-]+", "_", text)[:40].strip("_") or "call") + "-" + hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()[:8]
    folder = CALLS / safe
    if folder.exists():                             # never overwrite an earlier call's log
        folder.rename(CALLS / f"{safe}.old-{time.time_ns()}")
    folder.mkdir(parents=True, mode=0o700)
    return folder


def check_request(conn, request):
    if urlparse(request.path).path != "/call":
        return conn.respond(404, "Use /call\n")
    origin = request.headers.get("Origin")          # a web page must not be able to place calls through localhost
    if origin and urlparse(origin).hostname not in ("localhost", "127.0.0.1", "::1"):
        return conn.respond(403, "Forbidden\n")


class Server:
    def __init__(self, version):
        self.version, self.live = version, set()

    async def handle(self, ws):
        t0 = time.monotonic()
        try:
            msg = json.loads(await asyncio.wait_for(ws.recv(), 10))
            assert isinstance(msg, dict) and msg.get("type") == "start" and msg.get("call_id") not in (None, "")
        except Exception:
            return await ws.close(1008, "Expected a start message")
        if len(self.live) >= MAX_CALLS:
            await ws.send(json.dumps({"type": "end", "outcome": "busy"}))
            return await ws.close()
        folder = call_folder(msg["call_id"])
        call = Call(ws, self.version, str(msg["call_id"])[:200], msg.get("lead") or {}, folder, t0)
        self.live.add(call)
        log.info("call %s started", folder.name)
        try:
            await call.run()
        finally:
            self.live.discard(call)
            log.info("call %s ended: %s", folder.name, call.outcome)

    async def serve(self, port):
        stop = asyncio.get_running_loop().create_future()
        for s in (signal.SIGINT, signal.SIGTERM):
            asyncio.get_running_loop().add_signal_handler(s, lambda: stop.done() or stop.set_result(None))
        async with websockets.serve(self.handle, "localhost", port, process_request=check_request, max_size=1 << 20, max_queue=64,
                                    ping_interval=20, ping_timeout=60):
            log.info("Ria %s is listening on ws://localhost:%d/call", self.version["id"], port)
            await stop
            for call in list(self.live):
                call.finish("server_stopped")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", default="final")
    ap.add_argument("--port", type=int, default=8765)
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    logging.getLogger("websockets").setLevel(logging.ERROR)
    if not os.environ.get("GEMINI_API_KEY"):
        raise SystemExit("Set GEMINI_API_KEY (or put it in .env).")
    asyncio.run(Server(load(a.version)).serve(a.port))


if __name__ == "__main__":
    main()
