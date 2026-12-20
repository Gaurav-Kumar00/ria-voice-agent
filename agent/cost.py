"""Cost of a call from Gemini's own usage reports, at Google's published paid prices.

Prices: https://ai.google.dev/gemini-api/docs/pricing (read 20 Dec 2026), USD per 1M tokens.
Usage reports are never modified; this module only reads them.
"""
PRICES = {
    "gemini-live-1": dict(text_in=0.75, audio_in=3.00, text_cached=0.0375, audio_cached=0.15, text_out=4.50, audio_out=12.00),
    # These have no published cache discount, so cached tokens are charged at the full input price.
    "gemini-4-live": dict(text_in=0.75, audio_in=3.00, text_cached=0.75, audio_cached=3.00, text_out=4.50, audio_out=12.00),
    "gemini-3.8-live": dict(text_in=0.75, audio_in=3.00, text_cached=0.75, audio_cached=3.00, text_out=4.50, audio_out=12.00),
}


def _split(details, total):
    """Token counts as {'text': n, 'audio': n}.

    Tokens in the total that the report doesn't itemise are counted as text. On gemini-live-1 these are a few dozen
    tokens on replies with tool calls. On gemini-4-live more than half of the prompt is not itemised, so its cost here
    is a lower bound.
    """
    out = {"text": 0, "audio": 0}
    for d in details or []:
        out["audio" if d.get("modality") == "AUDIO" else "text"] += d.get("tokenCount", 0)
    out["text"] += max(0, (total or 0) - out["text"] - out["audio"])
    return out


def usage_cost(model, u):
    """USD for one usageMetadata report, with a breakdown by where the money went."""
    p = PRICES[model]
    prompt = _split(u.get("promptTokensDetails"), u.get("promptTokenCount"))
    cached = _split(u.get("cacheTokensDetails"), u.get("cachedContentTokenCount"))
    out = _split(u.get("responseTokensDetails"), u.get("responseTokenCount"))
    tool = u.get("toolUsePromptTokenCount", 0)
    thoughts = u.get("thoughtsTokenCount", 0)
    b = {}
    for m in ("text", "audio"):
        hit = min(cached[m], prompt[m])
        b[f"{m}_in"] = (prompt[m] - hit) * p[f"{m}_in"] / 1e6
        b[f"{m}_cached"] = hit * p[f"{m}_cached"] / 1e6
        b[f"{m}_out"] = out[m] * p[f"{m}_out"] / 1e6
    b["text_in"] += tool * p["text_in"] / 1e6
    b["text_out"] += thoughts * p["text_out"] / 1e6
    return sum(b.values()), b


def call_cost(usage):
    """usage: the `usage` list of a call.json. Returns (usd, breakdown)."""
    total, agg = 0.0, {}
    for r in usage:
        c, b = usage_cost(r["model"], r["usageMetadata"])
        total += c
        for k, v in b.items():
            agg[k] = agg.get(k, 0) + v
    return round(total, 6), {k: round(v, 6) for k, v in agg.items()}
