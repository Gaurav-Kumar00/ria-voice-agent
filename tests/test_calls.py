import json
import wave

import numpy as np

from agent import cost
from tests.conftest import SCENARIOS
from tests.fake_gemini import USAGE


def actions(got):
    return [m for _, m in got["msgs"] if m["type"] == "action"]


def wav(world, name):
    with wave.open(str(world["dir"] / name / "audio.wav")) as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (2, 2, 16000)
        return np.frombuffer(w.readframes(w.getnframes()), "<i2").reshape(-1, 2).astype(float)


def rms(x):
    return float(np.sqrt(np.mean(x * x))) if len(x) else 0.0


def test_every_call_has_a_complete_log(world):
    for k in SCENARIOS:
        d = world["docs"][f"t-{k}"]
        assert {"call_id", "version", "duration_s", "models", "transcript", "events", "usage", "cost_usd"} <= set(d)
        assert abs(len(wav(world, f"t-{k}")) / 16000 - d["duration_s"]) < 0.01
        assert not [n for n in d["notes"] if "bug" in n], d["notes"]
        sent = [m for _, m in world["got"][k]["msgs"]]
        assert [{a: b for a, b in e.items() if a != "t_ms"} for e in d["events"]][:len(sent)] == sent
        for t in d["transcript"]:
            assert set(t) >= {"role", "text", "start_ms", "end_ms"} and 0 <= t["start_ms"] <= t["end_ms"] <= d["duration_s"] * 1000 + 1


def test_usage_is_kept_unchanged_and_cost_adds_up(world):
    d = world["docs"]["t-basic"]
    assert d["usage"] and all(u["usageMetadata"] == USAGE for u in d["usage"])
    # by hand: 100 text*0.75 + 1000 cached*0.0375 + 100 audio*3 + 50 audio out*12 + 10 text out*4.5, per million
    one = (100 * .75 + 1000 * .0375 + 100 * 3 + 50 * 12 + 10 * 4.5) / 1e6
    assert abs(d["cost_usd"] - one * len(d["usage"])) < 2e-6
    assert cost.usage_cost("gemini-4-live", USAGE)[0] > one          # no cache discount there


def test_recording_is_aligned_and_resampled(world):
    x = wav(world, "t-basic")
    d = world["docs"]["t-basic"]
    ria = next(t for t in d["transcript"] if t["role"] == "agent")
    a, b = ria["start_ms"] * 16, ria["end_ms"] * 16
    assert rms(x[a + 200:b - 400, 1]) > 4000 and rms(x[: a - 50, 1]) < 5 and abs((b - a) / 16000 - 1.0) < 0.02
    spec = np.abs(np.fft.rfft(x[a:a + 16000, 1]))
    assert abs(np.argmax(spec) - 440) <= 2                             # the pitch survived 24k -> 16k
    voice = np.where(np.abs(x[:, 0]) > 3000)[0]
    assert abs(voice[0] / 16000 - 3.0) < 0.25 and abs((voice[-1] - voice[0]) / 16000 - 1.0) < 0.1
    caller = next(t for t in d["transcript"] if t["role"] == "caller")
    assert abs(caller["start_ms"] - 3000) < 300


def test_barge_in_clears_and_the_log_shows_only_what_was_heard(world):
    g, d = world["got"]["barge"], world["docs"]["t-barge"]
    clears = [t for t, m in g["msgs"] if m["type"] == "clear"]
    assert len(clears) == 1 and 3.3 < clears[0] < 3.9
    first = d["transcript"][0]
    assert first["interrupted"] and first["text"].endswith("-") and abs(first["end_ms"] - clears[0] * 1000) < 200
    x = wav(world, "t-barge")
    cut = first["end_ms"] * 16
    assert rms(x[cut - 8000:cut - 400, 1]) > 4000 and rms(x[cut + 200:cut + 3000, 1]) < 5


def test_short_backchannel_does_not_stop_ria(world):
    assert not [m for _, m in world["got"]["backchannel"]["msgs"] if m["type"] == "clear"]


def test_payment_link_amounts_come_from_the_catalogue(world):
    results = world["fake"].tool_results["pay"]
    assert results[0]["ok"] is False and "2027-05-16" in results[0]["reason"]     # no departure on 15 May
    assert actions(world["got"]["pay"]) == [{"type": "action", "name": "send_payment_link", "args": {
        "package_name": "Europe for All - Summer 2027", "departure_date": "2027-05-16", "travellers": 2, "amount_now_inr": 206000, "total_trip_inr": 459062}}]


def test_do_not_call_and_goodbye(world):
    assert actions(world["got"]["dnc"])[0]["name"] == "mark_do_not_call"
    g = world["got"]["bye"]
    last_t, last = g["msgs"][-1]
    assert last == {"type": "end", "outcome": "not_interested"} and g["closed"] is not None
    heard_until = g["audio"][0][0] + sum(len(a) for _, a in g["audio"]) / 32000
    assert heard_until - 0.1 < last_t < heard_until + 1.0                          # she finishes her goodbye first


def test_dropped_session_resumes_and_refused_model_falls_back(world):
    setups = [s for sc, s in world["fake"].setups if sc == "drop"]
    assert len(setups) == 2 and setups[1]["sessionResumption"] == {"handle": "h-1"}
    assert world["docs"]["t-drop"]["outcome"] == "caller_hung_up"
    assert world["docs"]["t-refuse"]["models"] == ["gemini-4-live"] and world["got"]["refuse"]["audio"]


def test_dead_air_is_nudged(world):
    assert any("silent" in t for t in world["fake"].texts["silent"])


def test_hostile_connections(world):
    assert world["got"]["_status"] == [404, 403]
    names = [p.name for p in world["dir"].iterdir()]
    assert len(names) == len(SCENARIOS) + 1 and any(n.startswith("evil_x-") for n in names), names
    blob = "".join(p.read_text() for p in world["dir"].glob("*/call.json"))
    assert "SECRET" not in blob and "4111" not in json.dumps([d["transcript"] for d in world["docs"].values()])


def test_no_words_are_lost_from_the_transcript(world):
    assert world["docs"]["t-basic"]["transcript"][0]["text"] == "Namaste main Ria bol rahi hoon Thomas Cook se aapki trip ke baare mein"


def test_short_hello_still_gets_a_greeting(world):
    first = next(t for t in world["docs"]["t-hello"]["transcript"] if t["role"] == "agent")
    assert first["start_ms"] < 2200


def test_announced_actions_come_back_silently(world):
    assert world["fake"].tool_results["dnc"][0]["scheduling"] == "SILENT"                  # she spoke, then acted
    assert [r["scheduling"] for r in world["fake"].tool_results["pay"]] == [None, None]    # refused, or nothing said yet: she must reply


def test_interruption_settings_reach_gemini(world):
    from agent.call import Call
    from agent.versions import load
    call = Call(None, load("h4"), "x", {}, None, 0)
    assert call.setup("gemini-live-1")["realtimeInputConfig"] == {"automaticActivityDetection": {"startOfSpeechSensitivity": "START_SENSITIVITY_LOW"}}
    assert "realtimeInputConfig" not in Call(None, load("baseline"), "x", {}, None, 0).setup("gemini-live-1")


def test_spending_limit_lets_her_say_goodbye_first():
    import asyncio
    import time

    from agent.call import Call
    from agent.versions import load

    class Gem:
        said = []

        async def text(self, t):
            self.said.append(t)

    async def go():
        call = Call(None, load("h4"), "x", {}, None, time.monotonic())
        call.gem, call.gem_ready, call.greeted = Gem(), 0, True
        spend = lambda usd: call.usage.append({"model": "gemini-live-1", "usageMetadata": {"responseTokenCount": int(usd / 12e-6), "responseTokensDetails": [{"modality": "AUDIO", "tokenCount": int(usd / 12e-6)}]}})
        spend(1.5)
        task = asyncio.create_task(call.watch())
        await asyncio.sleep(0.3)
        assert any("Wrap up" in t for t in Gem.said) and call.outcome is None       # asked to finish, not cut off
        spend(0.6)
        await asyncio.wait_for(task, 2)
        assert call.outcome == "limit_reached"
    asyncio.run(go())
