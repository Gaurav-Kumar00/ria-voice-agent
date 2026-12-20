"""A minimal phone line for tests. It shares no code with the agent."""
import asyncio
import json
import time

import numpy as np
import websockets

SIL = b"\0" * 640
VOICE = (9000 * np.sin(2 * np.pi * 300 * np.arange(320) / 16000)).astype("<i2").tobytes()


async def call(url, call_id, lead, script, seconds, extra=()):
    """script: [(start_s, end_s)] when the caller speaks. Returns what the caller saw, with times."""
    got = {"audio": [], "msgs": [], "closed": None}
    async with websockets.connect(url, max_size=1 << 24) as ws:
        await ws.send(json.dumps({"type": "start", "call_id": call_id, "lead": lead}))
        t0 = time.monotonic()

        async def listen():
            async for m in ws:
                t = time.monotonic() - t0
                if isinstance(m, bytes):
                    got["audio"].append((t, m))
                else:
                    got["msgs"].append((t, json.loads(m)))
            got["closed"] = time.monotonic() - t0

        task = asyncio.create_task(listen())
        for m in extra:
            await ws.send(m)
        n = 0
        while (t := time.monotonic() - t0) < seconds and not task.done():
            while n * 0.02 <= t:
                s = n * 0.02
                try:
                    await ws.send(VOICE if any(a <= s < b for a, b in script) else SIL)
                except websockets.ConnectionClosed:
                    break
                n += 1
            await asyncio.sleep(0.01)
        if not task.done():
            await ws.send(json.dumps({"type": "hangup"}))
            await asyncio.wait([task], timeout=5)
    return got
