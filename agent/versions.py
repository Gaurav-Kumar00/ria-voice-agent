"""A version of Ria is a folder: prompt.md + config.json + meta.json. The server code never changes between them."""
import json
import os
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
VERSIONS = ROOT / "versions"

DEFAULTS = {
    "models": ["gemini-live-1", "gemini-4-live"],   # tried in order
    "context_files": [],                            # appended to the prompt as package information
    "lead_heading": "# Customer details",
    "voice": None, "language_code": None, "temperature": None, "thinking_level": None,
    "silence_ms": None, "compression": None,        # compression: {"trigger": 25000, "target": 8000}
    "silent_actions": False,                        # no extra reply after an action she has already announced
    "start_sensitivity": None,                      # "LOW": noise is less often taken for speech
    "barge_in_ms": 400,                             # this much speech over Ria stops her; a short "haan" doesn't
    "confirm_before_end": False,                    # after an action, no hanging up before the customer has spoken again
    "gate_silence": False,                          # don't stream long silences to the model
    "max_call_s": 720, "wrap_up_s": 540, "max_cost_usd": 2.0,
}


def resolve(name):
    """'baseline', 'final', or a folder under versions/."""
    if name == "baseline":
        name = "000"
    elif name == "final":
        name = (VERSIONS / "FINAL").read_text().strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,60}", name) or not (VERSIONS / name / "prompt.md").is_file():
        raise SystemExit(f"Unknown version: {name!r}")
    return name


def load(name):
    folder = VERSIONS / resolve(name)
    cfg = {**DEFAULTS, **json.loads((folder / "config.json").read_text())}
    if os.environ.get("RIA_MODELS"):                # the lab can tune on a model with more free quota
        cfg["models"] = os.environ["RIA_MODELS"].split(",")
    return {"id": folder.name, "prompt": (folder / "prompt.md").read_text(), "config": cfg}


def clean_lead(lead):
    """The lead is data typed by a stranger on a website. Keep plain strings, bounded, with no control characters."""
    out, budget = {}, 6000
    for k, v in (lead.items() if isinstance(lead, dict) else []):
        k = re.sub(r"[^\w \-/]", "", str(k))[:60].strip()
        v = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, default=str)
        v = " ".join("".join(c if c.isprintable() else " " for c in v).split())[:1500]
        if k and budget > 0:
            out[k] = v[:budget]
            budget -= len(v)
    return out


def system_prompt(version, lead):
    """Stable text first and the lead last, so the cached prefix is the same for every customer."""
    cfg, parts = version["config"], [version["prompt"].strip()]
    if cfg["context_files"]:
        parts.append("# Package information")
        parts += [(ROOT / f).read_text().strip() for f in cfg["context_files"]]
    parts.append(cfg["lead_heading"] + "\n```json\n" + json.dumps(clean_lead(lead), ensure_ascii=False, indent=1).replace("```", "'''") + "\n```")
    return "\n\n".join(parts)
