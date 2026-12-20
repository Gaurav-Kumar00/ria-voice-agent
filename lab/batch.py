"""Plays a set of simulated calls against one version of Ria.

python -m lab.batch --version baseline --scenarios dev --repeats 1 --parallel 1
"""
import argparse
import asyncio
import json
import os
import socket
import sys
import time

from agent.versions import ROOT, resolve
from lab.callers import load_scenarios, run_call

CALLS = ROOT / "calls"


async def start_server(version, models=None):
    with socket.socket() as s:
        s.bind(("localhost", 0))
        port = s.getsockname()[1]
    env = {**os.environ, **({"RIA_MODELS": models} if models else {})}
    proc = await asyncio.create_subprocess_exec(sys.executable, "-m", "agent.server", "--version", version, "--port", str(port),
                                                cwd=ROOT, env=env, stderr=asyncio.subprocess.PIPE)
    while True:                                     # wait for the line it prints once it accepts calls
        line = (await proc.stderr.readline()).decode()
        if "is listening" in line:
            break
        if not line:
            raise RuntimeError("the server did not start")

    async def drain():
        async for _ in proc.stderr:
            pass
    proc.drain = asyncio.create_task(drain())
    return proc, f"ws://localhost:{port}/call"


async def play(version, scenarios, repeats=1, parallel=1, models=None):
    """Returns the folders of the finished calls, in scenario order."""
    version = resolve(version)
    proc, url = await start_server(version, models)
    gate, stamp = asyncio.Semaphore(parallel), time.strftime("%d%H%M%S")

    async def one(sc, k):
        async with gate:
            cid = f"{version}-{sc['id']}-{stamp}-{k}"
            res = await run_call(sc, cid, url)
            path = CALLS / cid / "call.json"
            for _ in range(100):                    # written right after the socket closes
                if path.exists():
                    break
                await asyncio.sleep(0.05)
            else:
                return {**res, "error": res.get("error") or "no call log"}
            (CALLS / cid / "caller.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
            d = json.loads(path.read_text())
            print(f"{cid}: {d['duration_s']:.0f}s {d['models']} {d['outcome']} ${d['cost_per_min_usd']:.4f}/min error={res['error']}", flush=True)
            if d["outcome"] == "technical_error":       # Ria never got to speak: that is no measurement of her
                return {**res, "error": "; ".join(n.get("connect_failed", "") for n in d["notes"])[:300] or "technical error"}
            return {**res, "folder": str(CALLS / cid)}
    try:
        return await asyncio.gather(*(one(sc, k) for k in range(repeats) for sc in scenarios))
    finally:
        proc.terminate()
        await proc.wait()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", default="final")
    ap.add_argument("--scenarios", default="dev")
    ap.add_argument("--repeats", type=int, default=1)
    ap.add_argument("--parallel", type=int, default=1)
    ap.add_argument("--models", help="override Ria's model")
    a = ap.parse_args()
    for r in asyncio.run(play(a.version, load_scenarios(a.scenarios), a.repeats, a.parallel, a.models)):
        if r.get("error"):
            print(r["scenario"], "ERROR", r["error"])
