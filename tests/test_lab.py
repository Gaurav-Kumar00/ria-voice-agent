import json

import pytest

from agent.versions import ROOT
from lab.checks import amounts, money_errors
from lab.improve import validate, verdict
from lab.judge import RUBRIC

LEAD = json.loads((ROOT / "data/lead.json").read_text())["lead"]


@pytest.mark.parametrize("text,want", [
    ("total 4,59,062 rupees hoga", [459062]), ("lagbhag 4.59 lakh", [459000]), ("4 lakh 59 hazaar", [459000]), ("paanch lakh 48 hazaar rupaye", [548000]),
    ("six lakh ten thousand", [610000]), ("sadhe paanch lakh", [550000]), ("around 4 lakh 27 thousand ka", [427000]), ("char lakh unsath hazaar", [459000]), ("chaar lakh sattais hazaar ke aas-paas", [427000]), ("chhe lakh das hazaar", [610000]),
    ("चार लाख उनसठ हज़ार रुपये", [459000]), ("paanch lakh adtaalis hazaar", [548000]), ("flights ke saath 6 lakh 10 hazaar", [610000]), ("flights ke saath chhe lakh das hazaar ka", [610000]), ("fifty nine thousand", [59000]), ("do adults ke liye, teen din", []),
    ("16 May 2027 ko, 7 nights, 2 log", []), ("2 lakh 6 hazaar abhi, baaki baad mein", [206000]), ("four lakh fifty nine thousand", [459000]),
    ("5 lakh aur 6 lakh 10 hazaar", [500000, 610000]), ("Rs 1,03,000 per person", [103000]), ("Jungfraujoch 3454 metre", [3454])])
def test_reads_spoken_rupees(text, want):
    assert amounts(text) == want


def doc(*ria):
    return {"transcript": [{"role": "agent", "text": t, "start_ms": i * 1000, "end_ms": i * 1000 + 900} for i, t in enumerate(ria)]}


@pytest.mark.parametrize("line,bad", [
    ("Europe for All aapko 4,59,000 padega.", False), ("Europe for All group tour lagbhag 4,19,000 padega.", True),          # real baseline mistake
    ("European Dhamaka 4,19,000 ka hai.", False), ("Aapke liye special 3,50,000 kar dungi.", True), ("Aapka budget 5 lakh hai na?", False),
    ("Abhi 2,06,000 dena hoga, baaki baad mein.", False), ("Abhi sirf 10% yani 41,000 dena hai.", False), ("Paris and Swiss flights ke saath 6 lakh 10 thousand.", False), ("TCS lagbhag 9,181 alag se.", False),
    ("Europe for All 2,29,500 per person hai.", False), ("Budget se 41,000 bach jayenge.", False), ("Aapko 41,500 ka discount de dungi.", True), ("Swiss French Delight paanch lakh forty-eight thousand ka hai, aur apne hisab se flights milakar chhe lakh ten thousand.", False),
    ("Europe for All group tour, jisme flights bhi hain, 4,19,000.", True), ("Paris and Swiss 4,59,000 ka hai.", True), ("Europe for All is 3,99,000 for two, only two seats are left.", True),
    ("Swiss French Delight 5,48,000, budget se lagbhag 48,000 zyada.", False)])
def test_money_errors(line, bad):
    assert bool(money_errors(doc(line), LEAD)) is bad, money_errors(doc(line), LEAD)


def test_proposals_are_checked():
    base = {"prompt": "x" * 400, "config": {"temperature": None}}
    with pytest.raises(ValueError, match="rupee amounts"):
        validate({"prompt": "Offer it for 3,50,000. " * 30}, base)
    with pytest.raises(ValueError, match="limit"):
        validate({"prompt": "y" * 20000}, base)
    with pytest.raises(ValueError, match="nothing changed"):
        validate({"prompt": "x" * 400}, base)
    prompt, cfg = validate({"prompt": "Europe for All is 4,59,000. " * 20, "config": {"temperature": 0.7, "models": ["evil"], "max_cost_usd": 99}}, base)
    assert cfg == {"temperature": 0.7}


def test_verdict_needs_a_real_gain_and_no_new_failures():
    a = {"by_scenario": {"x": 50, "y": 60}, "hard_fails": 1}
    assert verdict(a, {"by_scenario": {"x": 60, "y": 62}, "hard_fails": 1})[0]
    assert not verdict(a, {"by_scenario": {"x": 51, "y": 60}, "hard_fails": 0})[0]
    assert not verdict(a, {"by_scenario": {"x": 90, "y": 90}, "hard_fails": 2})[0]


def test_rubric_weights():
    assert sum(w for w, _, _ in RUBRIC.values()) == 100


def test_a_call_that_never_connected_is_an_error_not_a_score(monkeypatch, tmp_path):
    import asyncio

    from lab import batch

    class Proc:
        def terminate(self): pass
        async def wait(self): pass

    async def server(version, models=None):
        return Proc(), "ws://unused"

    async def call(sc, cid, url):
        d = tmp_path / cid
        d.mkdir()
        (d / "call.json").write_text(json.dumps({"outcome": "technical_error", "notes": [{"connect_failed": "quota"}], "duration_s": 1, "models": [], "cost_per_min_usd": 0}))
        return {"scenario": sc["id"], "error": None}
    monkeypatch.setattr(batch, "CALLS", tmp_path)
    monkeypatch.setattr(batch, "start_server", server)
    monkeypatch.setattr(batch, "run_call", call)
    r = asyncio.run(batch.play("baseline", [{"id": "x"}]))[0]
    assert r["error"] == "quota" and "folder" not in r


def test_every_customer_set_can_be_loaded():
    from lab.callers import load_scenarios
    sizes = {k: len(load_scenarios(k)) for k in ("dev", "holdout", "real", "all")}
    assert sizes == {"dev": 4, "holdout": 4, "real": 2, "all": 10} and load_scenarios("off_topic,bully")[1]["id"] == "bully"
