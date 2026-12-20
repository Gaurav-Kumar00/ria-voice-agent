import asyncio
import json
import os
import pathlib
import sys

import pytest
import websockets

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from agent import server  # noqa: E402
from agent.versions import load  # noqa: E402
from tests import line  # noqa: E402
from tests.fake_gemini import FakeGemini  # noqa: E402

SCENARIOS = {                     # caller speech windows, call length
    "basic": ([(3.0, 4.0)], 6.5), "barge": ([(3.0, 4.0)], 6.0), "backchannel": ([(3.0, 3.2)], 5.0), "pay": ([(3.0, 4.0), (6.0, 7.0)], 9.0),
    "dnc": ([(3.0, 4.0)], 6.0), "bye": ([], 8.0), "drop": ([(3.0, 4.0), (6.0, 7.0)], 9.0), "refuse": ([(3.0, 4.0)], 6.0), "silent": ([], 12.0), "hello": ([(0.6, 0.9)], 4.0),
}


@pytest.fixture(scope="session")
def world(tmp_path_factory):
    """All scenarios at once against one server: calls are real time, and this also proves they don't mix."""
    calls = tmp_path_factory.mktemp("calls")
    server.CALLS = calls
    os.environ["GEMINI_API_KEY"] = "test-key-SECRET"

    async def go():
        fake = FakeGemini()
        async with fake.serve() as g:
            os.environ["GEMINI_LIVE_URL"] = f"ws://localhost:{g.sockets[0].getsockname()[1]}"
            version = load("baseline")
            version["config"]["silent_actions"] = True
            srv = server.Server(version)
            async with websockets.serve(srv.handle, "localhost", 0, process_request=server.check_request, max_size=1 << 20) as s:
                url = f"ws://localhost:{s.sockets[0].getsockname()[1]}/call"
                jobs = {k: line.call(url, f"t-{k}", {"Customer first name": "Asha", "Scenario": k}, sp, sec,
                                     extra=[b"\1", b"", "not json", "[1]", '{"type":"??"}'] if k == "basic" else ()) for k, (sp, sec) in SCENARIOS.items()}
                jobs["evil"] = line.call(url, "../../evil/../x", {"Customer first name": "Asha"}, [], 3.0)
                got = dict(zip(jobs, await asyncio.gather(*jobs.values())))

                async def status(path, **kw):
                    try:
                        async with websockets.connect(url.replace("/call", path), **kw):
                            return 101
                    except websockets.InvalidStatus as e:
                        return e.response.status_code
                got["_status"] = [await status("/other"), await status("/call", origin="https://evil.example")]
                for _ in range(100):                 # logs are written just after the socket closes
                    if not srv.live:
                        break
                    await asyncio.sleep(0.05)
        return fake, got
    fake, got = asyncio.run(go())
    del os.environ["GEMINI_LIVE_URL"]
    docs = {p.parent.name: json.loads(p.read_text()) for p in calls.glob("*/call.json")}
    return {"fake": fake, "got": got, "docs": docs, "dir": calls}
