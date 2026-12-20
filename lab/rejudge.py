"""Re-scores every recorded call after a change to the checks, so versions stay comparable. Past decisions are history and stay as they were. python -m lab.rejudge"""
import asyncio
import json

from agent import cost
from agent.versions import ROOT
from lab import record
from lab.improve import read_meta, save_meta, slim, summarise
from lab.judge import judge_all


def recost(folder):
    """cost_usd is derived from `usage`, which is never touched."""
    path = folder / "call.json"
    d = json.loads(path.read_text())
    d["cost_usd"], d["cost_breakdown_usd"] = cost.call_cost(d["usage"])
    d["cost_per_min_usd"] = round(d["cost_usd"] / (d["duration_s"] / 60), 6)
    path.write_text(json.dumps(d, ensure_ascii=False, indent=1))


async def main():
    for m in record.all_meta():
        meta = read_meta(m["id"])
        for i, e in enumerate(meta.get("evals", [])):
            folders = [ROOT / "calls" / c for c in e["call_ids"]]
            if all((f / "call.json").exists() for f in folders):
                for f in folders:
                    recost(f)
                new = slim(summarise(await judge_all(folders, with_critique=False, parallel=4)))
                print(m["id"], e["set"], new["models"], e["mean"], "->", new["mean"], "hard failures", new["hard_fails"], new["by_scenario"], flush=True)
                meta["evals"][i] = {"at": e["at"], "set": e["set"], **new}
        save_meta(m["id"], meta)
    record.write()


if __name__ == "__main__":
    asyncio.run(main())
