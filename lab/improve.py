"""The improvement loop. ./improve.sh --from starter --rounds 3

Each round: play the practice customers against the best version so far, judge the recordings, let a model propose
one change aimed at the costliest weakness, play the same customers again, and keep the change only if it earned it.
Rejected versions stay on record, because what didn't work is shown to the next proposal.
"""
import argparse
import asyncio
import json
import statistics
import time

from agent.tools import DECLARATIONS
from agent.versions import ROOT, VERSIONS, load, resolve
from lab import record
from lab.batch import play
from lab.callers import load_scenarios
from lab.checks import wrong_amounts
from lab.facts import contradictions
from lab.judge import judge_all
from lab.llm import WRITERS, write_json

TUNABLE = {"temperature", "silence_ms", "voice", "language_code", "thinking_level"}
MAX_PROMPT = 9000
MIN_GAIN = 2.0          # points out of 100; smaller gains are within the noise of a handful of calls


def facts():
    return "\n\n".join((ROOT / "data" / f).read_text() for f in ("price_guide.md", "company_facts.md", "flight_fares_15dec.md", "custom_trip_builder_flow.md"))


async def evaluate(version, a):
    """Plays and judges the practice set. Calls that failed for technical reasons are replayed once."""
    scs = load_scenarios(a.scenarios)
    done = []
    for attempt in range(2):
        res = await play(version, scs, a.repeats if attempt == 0 else 1, a.parallel, a.models)
        done += [r["folder"] for r in res if not r.get("error")]
        scs = [s for s, r in zip(scs * a.repeats, res) if r.get("error")]
        if not scs:
            break
        print("replaying after a technical failure:", [s["id"] for s in scs])
    if scs:
        raise SystemExit(f"Calls kept failing ({[s['id'] for s in scs]}). Most likely a Gemini quota; see `notes` in the call logs.")
    return summarise(await judge_all(done))


def earlier(meta, a):
    """The version's last evaluation with the same customers and model, if its recordings are still here."""
    for e in reversed(meta.get("evals", [])):
        files = [ROOT / "calls" / c / "judge.json" for c in e["call_ids"]]
        if e["set"] == a.scenarios and (not a.models or e["models"] == a.models.split(",")[:1]) and all(f.exists() for f in files):
            return summarise([json.loads(f.read_text()) for f in files])


def summarise(rows):
    by = {}
    for r in rows:
        by.setdefault(r["scenario"], []).append(r["score"])
    scores = [r["score"] for r in rows]
    return {"mean": round(statistics.mean(scores), 1), "sd": round(statistics.stdev(scores), 1) if len(scores) > 1 else None, "calls": len(rows),
            "by_scenario": {k: round(statistics.mean(v), 1) for k, v in by.items()},
            "levels": {k: round(statistics.mean(r["levels_0_to_3"][k] for r in rows if k in r["levels_0_to_3"]), 2) for k in sorted({k for r in rows for k in r["levels_0_to_3"]})},
            "hard_fails": sum(len(r["checks"]["fails"]) for r in rows),
            "cost_per_min_usd": round(sum(r["cost_usd"] for r in rows) / sum(r["checks"]["minutes"] for r in rows), 4),
            "median_wait_ms": int(statistics.median([r["checks"]["median_wait_ms"] for r in rows if r["checks"]["median_wait_ms"] is not None] or [0])),
            "models": sorted({m for r in rows for m in r["models"]}), "rows": rows}


def brief(ev):
    """What the proposer gets to see about how the current version did."""
    return [{"customer": r["scenario"], "score": r["score"], "levels_0_to_3": r["levels_0_to_3"], "code_found": r["checks"]["fails"],
             "wrong_money": r["checks"]["money_errors"][:3], "ria_talk_share": r["checks"]["ria_talk_share"], "longest_turn_s": r["checks"]["longest_turn_s"],
             "actions": r["checks"]["actions"], "worst": r["critique"].get("worst"), "best": r["critique"].get("best"), "voice": r["critique"].get("voice")} for r in ev["rows"]]


def validate(p, base):
    """Returns (prompt, config changes) or raises ValueError with a reason the proposer can act on."""
    prompt = p.get("prompt")
    if not isinstance(prompt, str) or len(prompt) < 300:
        raise ValueError("`prompt` must be the full new prompt text")
    if len(prompt) > MAX_PROMPT:
        raise ValueError(f"the prompt has {len(prompt)} characters, the limit is {MAX_PROMPT}; every character is paid for on every turn")
    bad = [(a, why) for a, why, _ in wrong_amounts(prompt, given={500000})]
    if bad:
        raise ValueError(f"these rupee amounts are wrong or not in our data: {bad}")
    cfg = {k: v for k, v in (p.get("config") or {}).items() if k in TUNABLE and v != base["config"].get(k)}
    if prompt.strip() == base["prompt"].strip() and not cfg:
        raise ValueError("nothing changed")
    return prompt.strip() + "\n", cfg


def propose(base, ev, history):
    ask = f"""You improve the system prompt of Ria, a Hinglish voice agent who phones people who built a Europe trip online. A great call feels like talking to a friend who knows Europe well:
she finds out who is going and why, helps them picture the trip, recommends what truly fits even when it's cheaper, and gets an honest booking or the right next step.

Below are the current prompt, how it did on recorded practice calls, and earlier attempts. Find the ONE weakness that costs the most across calls and fix it. Change what that weakness needs and leave the rest alone.
Rules:
- It must hold for any customer. Never mention a practice customer, their name or their private facts. The prompt can't assume who is calling; the lead is added after it.
- Use only facts and prices from the data below. Don't promise discounts.
- Write how to behave, with short Hinglish examples where wording matters. Examples get copied, so give two different ones or none.
- It is a phone call: short turns, one question at a time. Keep the prompt under {MAX_PROMPT} characters. Remove text that isn't earning its place.
- Package information files ({base['config']['context_files']}) and the lead are appended automatically. Tools available: {json.dumps([{k: d[k] for k in ('name', 'description')} for d in DECLARATIONS])}

# Current prompt
{base['prompt']}

# Current config you may change
{json.dumps({k: base['config'][k] for k in TUNABLE})}

# How it did (mean {ev['mean']}/100, rubric levels run 0 to 3: {json.dumps(ev['levels'])})
{json.dumps(brief(ev), ensure_ascii=False)}

# Earlier attempts, newest last
{json.dumps(history[-8:], ensure_ascii=False)}

# Data
{facts()}

Reply in JSON: {{"weakness": "...", "hypothesis": "if we ..., then ... because ...", "change": "one sentence for the version record", "prompt": "the full new prompt", "config": {{}}}}"""

    def usable(p):
        p["prompt"], p["config"] = validate(p, base)
        wrong = contradictions(p["prompt"])
        if wrong:
            raise ValueError("the prompt contradicts our data: " + "; ".join(wrong))
        return p
    model, p = write_json([{"role": "user", "parts": [{"text": ask}]}], WRITERS, check=usable)
    return {**p, "model": model}


def next_id():
    return f"{max(int(p.name) for p in VERSIONS.iterdir() if p.is_dir() and p.name.isdigit()) + 1:03d}"


def write_version(vid, prompt, config, meta):
    d = VERSIONS / vid
    d.mkdir()
    (d / "prompt.md").write_text(prompt)
    (d / "config.json").write_text(json.dumps(config, indent=1) + "\n")
    save_meta(vid, {"id": vid, **meta})


def read_meta(vid):
    return json.loads((VERSIONS / vid / "meta.json").read_text())


def save_meta(vid, meta):
    (VERSIONS / vid / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n")


def slim(ev):
    return {**{k: v for k, v in ev.items() if k != "rows"}, "call_ids": [r["call"] for r in ev["rows"]]}


def verdict(best, cand):
    """Same customers for both, so compare them one by one."""
    diffs = [cand["by_scenario"][k] - best["by_scenario"][k] for k in best["by_scenario"]]
    gain = round(statistics.mean(diffs), 1)
    se = round(statistics.stdev(diffs) / len(diffs) ** .5, 1) if len(diffs) > 1 else None
    if cand["hard_fails"] > best["hard_fails"]:
        why, ok = f"more hard failures ({best['hard_fails']} -> {cand['hard_fails']})", False
    elif gain < MIN_GAIN:
        why, ok = f"gain {gain:+} is below {MIN_GAIN}", False
    else:
        why, ok = f"gain {gain:+} over the same customers", True
    return ok, {"accepted": ok, "why": why, "mean_gain": gain, "standard_error": se, "by_customer": dict(zip(best["by_scenario"], [round(d, 1) for d in diffs]))}


async def main(a):
    best = resolve("baseline" if a.start == "starter" else a.start)
    print(f"Starting from {best}. Judging it first.")
    meta = read_meta(best)
    ev = None if a.fresh else earlier(meta, a)
    if ev is None:
        ev = await evaluate(best, a)
        meta.setdefault("evals", []).append({"at": time.strftime("%Y-%m-%d %H:%M"), "set": a.scenarios, **slim(ev)})
        save_meta(best, meta)
    else:
        print("Using its earlier calls. Pass --fresh to play them again.")
    history = [{"id": m["id"], "change": m["change"], "result": (m.get("decision") or {}).get("why")} for m in record.all_meta() if m.get("decision")]
    print(f"{best}: {ev['mean']}/100, ${ev['cost_per_min_usd']}/min")
    for n in range(a.rounds):
        base = load(best)
        base["config"] = {**base["config"], "models": json.loads((VERSIONS / best / "config.json").read_text()).get("models", base["config"]["models"])}
        p = await asyncio.to_thread(propose, base, ev, history)
        vid = next_id()
        raw = json.loads((VERSIONS / best / "config.json").read_text())
        write_version(vid, p["prompt"], {**raw, **p["config"]}, {"parent": best, "author": f"system ({p['model']})", "weakness": p.get("weakness"),
                                                                 "hypothesis": p.get("hypothesis"), "change": p.get("change"), "config_change": p["config"]})
        print(f"\nRound {n + 1}: {vid} - {p.get('change')}")
        cand = await evaluate(vid, a)
        ok, decision = verdict(ev, cand)
        save_meta(vid, {**read_meta(vid), "decision": {"against": best, **decision}, "evals": [{"at": time.strftime("%Y-%m-%d %H:%M"), "set": a.scenarios, **slim(cand)}]})
        history.append({"id": vid, "change": p.get("change"), "result": decision["why"], "levels": cand["levels"]})
        print(f"{vid}: {cand['mean']}/100 vs {ev['mean']}, ${cand['cost_per_min_usd']}/min -> {'KEPT' if ok else 'REJECTED'}: {decision['why']}")
        if ok:
            best, ev = vid, cand
        record.write()
    record.write()
    print(f"\nBest version: {best} ({ev['mean']}/100). Try it: ./run_agent.sh --version {best}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="start", default="starter", help="starter, final, or a folder in versions/")
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--scenarios", default="dev")
    ap.add_argument("--repeats", type=int, default=1)
    ap.add_argument("--parallel", type=int, default=1, help="calls at once; 1 is safe on the free tier")
    ap.add_argument("--fresh", action="store_true", help="replay the starting version even if it was measured before")
    ap.add_argument("--models", help="Ria's model while tuning, e.g. gemini-4-live")
    asyncio.run(main(ap.parse_args()))
