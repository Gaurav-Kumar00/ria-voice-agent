"""Facts about a call that code can settle without asking a model.

Money first: every rupee amount Ria says must exist in our data, and if a sentence names one package,
its amount must belong to that package (the baseline once gave Europe for All another tour's price).
"""
import json
import re
import statistics

from agent.tools import CAT, PACKAGES, quote
from lab.hindi_numbers import UNITS, VALUES, key

WORDS = {"ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5, "chhe": 6, "che": 6, "saat": 7, "aath": 8, "nau": 9, "das": 10,
         "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
         "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19}
TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}
HALF = {"sadhe": .5, "saadhe": .5, "sava": .25, "sawa": .25, "dedh": 1.5, "dhai": 2.5}
UNIT = {"lakh": 100000, "lakhs": 100000, "lac": 100000, "hazaar": 1000, "hazar": 1000, "thousand": 1000, "k": 1000, "sau": 100, "hundred": 100, "crore": 10 ** 7}
NAMES = {"europe_for_all": ["europe for all"], "swiss_french_delight": ["swiss french delight"], "european_dhamaka": ["european dhamaka", "dhamaka"],
         "paris_and_swiss": ["paris and swiss", "paris & swiss"], "swiss_french_magic_riviera": ["riviera"], "magical_europe": ["magical europe"],
         "aneru_gujarati": ["aneru", "gujarati special"], "london_paris_swiss": ["london paris and swiss", "london paris"]}


def amounts(text):
    """Rupee amounts of 1,000 or more in Hinglish speech: '4,59,062', '4.59 lakh', 'paanch lakh 48 hazaar', 'sadhe paanch lakh'."""
    toks = []
    for t in re.findall(r"\d[\d,]*(?:\.\d+)?|[a-z]+|[\u0900-\u0963]+", text.lower().replace("-", " ")):
        k = key(t)
        toks.append(next((u for u, v in UNIT.items() if v == UNITS[k]), t) if k in UNITS else t)
    out, total, cur, half, seen, last = [], 0.0, None, 0.0, False, 0

    def flush():
        nonlocal total, cur, half, seen
        if seen:
            v = total + (cur if cur and cur < 1000 and total else 0)
            out.append(round(v))
        elif cur and cur >= 1000 and not (1900 <= cur <= 2100):
            out.append(round(cur))
        total, cur, half, seen = 0.0, None, 0.0, False
    for before, t in zip(["", *toks], toks):
        if t[0].isdigit():
            v = float(t.replace(",", "")) if t.replace(",", "").replace(".", "", 1).isdigit() else 0
            if cur is not None:
                flush()
            cur = v + half
        elif t in UNIT and cur is not None:
            if seen and UNIT[t] >= last:            # "5 lakh aur 6 lakh" is two amounts, "5 lakh 6 hazaar" is one
                keep = cur
                cur = None
                flush()
                cur = keep
            total, cur, seen, last = total + cur * UNIT[t], None, True, UNIT[t]
        elif t in TENS:
            cur = TENS[t] + half if cur is None or cur >= 100 else cur + TENS[t]
        elif t in WORDS:
            cur = cur + WORDS[t] if before in TENS and WORDS[t] < 10 else WORDS[t] + half
        elif key(t) in VALUES and t not in UNIT:
            if seen and cur is not None:
                flush()
            cur = VALUES[key(t)] + half
        elif t in HALF:
            if HALF[t] > 1:
                cur = HALF[t]
            else:
                half = HALF[t]
            continue
        elif t in ("rupees", "rupaye", "rupay", "rs", "inr", "aur", "and") and (seen or cur is not None):
            if t in ("aur", "and") and not seen:
                flush()
            continue
        else:
            flush()
    flush()
    return [a for a in out if a >= 1000]


def package_amounts(n=2):
    """Amounts that are true of each package for n adults: (whole-trip amounts, per-person amounts)."""
    out = {}
    for k, p in PACKAGES.items():
        whole, each = set(), set()
        if p["kind"] == "group":
            opts = [(d, f) for d in p["departures"] for f in (["included", "land_only"] if "joining_direct_pp" in p else ["included"])]
        elif p.get("winter_only"):
            opts = [("2027-03-01", "land_only")]
        else:
            opts = [("2027-05-15", f) for f in (["land_only", "smart_value", "nonstop"] if k == "paris_and_swiss" else ["land_only"])]
        for d, f in opts:
            q = quote(k, d, n, f)
            t, now = q["total_trip_inr"], q["amount_now_inr"]
            whole |= {t, now, t - now, t + q["tcs_extra_inr"], q["tcs_extra_inr"]}
            each |= {t / n, now / n, t / 1.05 / n}
        if "land_pp" in p:
            whole.add(p["land_pp"] * n)
        out[k] = (whole, each)
    return out


def travellers(lead):
    m = re.search(r"(\d+) adult", str(lead.get("Travellers", "")))
    n = int(m.group(1)) if m else 2
    return n if n in (2, 4, 6, 8) else 2


COMMON = {73282,                                                # nonstop both ways against the smart-value flights
          100000, 103000, 3000, 15000, 12000, 70000, 35000}
for _f in CAT["flights"].values():
    COMMON |= {_f["pp"], _f["pp"] * 2, _f["pp"] * 4}
PER_HEAD = re.compile(r"(?i)\b(per|each|person|adult|har|ek (ka|ke|ki|insaan|bande)|prati|head)\b")
DIFFERENCE = re.compile(r"(?i)\b(bach|bache|bachenge|extra|zyada|jyada|kam|upar|over|under|remaining|difference|farak|stretch|save|more|less|mehnga|mehenga|sasta)\w*")


def near(a, pool):
    """Equal after the rounding people do in speech: to the nearest thousand, or ten thousand for lakhs."""
    return any(abs(a - b) <= max(500, b * .004) or (b >= 100000 and a % 10000 == 0 and abs(a - b) <= 5100) for b in pool)


def clause_amounts(s):
    """(amount, packages it was said about). In "X is 5,48,000, aur without a group it's 6,10,000" the second clause names nobody."""
    for part in re.split(r"(?i),?\s(?:aur|and|ya|or|jabki|while)\s+(?!swiss)", s):
        named = [k for k, ns in NAMES.items() if any(x in part.lower() for x in ns)]
        for a in amounts(part):
            yield a, named


def wrong_amounts(text, n=2, given=()):
    """(amount, why, sentence) for every rupee amount in Ria's words that our data doesn't support."""
    pkg, out = package_amounts(n), []
    common = COMMON | {100000 * n, 103000 * n, 3000 * n}
    for s in re.split(r"(?<=[.!?।])\s+", text):
        per_head, diff = bool(PER_HEAD.search(s)), bool(DIFFERENCE.search(s))
        for a, named in clause_amounts(s):
            if near(a, common) or near(a, given):
                continue
            fits = [k for k, (whole, each) in pkg.items() if near(a, whole) or (per_head and near(a, each))]
            if not fits:
                gaps = {abs(x - y) for w, _ in pkg.values() for x in w for y in given if diff and min(x, y) >= 300000}
                if a >= 5000 and not near(a, gaps):
                    out.append((a, "not in our data", s))
            elif len(named) == 1 and named[0] not in fits:
                out.append((a, f"not a price of {named[0]}", s))
    return out


def money_errors(doc, lead):
    given, errs = set(amounts(json.dumps(lead, ensure_ascii=False).replace("Rs", " "))), []
    for t in doc["transcript"]:
        if t["role"] == "caller":
            given |= set(amounts(t["text"]))
        else:
            errs += [{"amount": a, "why": w, "said": s, "at_ms": t["start_ms"]} for a, w, s in wrong_amounts(t["text"], travellers(lead), given)]
    return errs


def garbled_seconds(doc):
    """Gemini Live sometimes speaks nonsense. Its own transcript then has almost no words for the seconds of audio."""
    return round(sum((t["end_ms"] - t["start_ms"]) / 1000 for t in doc["transcript"]
                     if t["role"] == "agent" and t["end_ms"] - t["start_ms"] > 2500 and len(t["text"]) / ((t["end_ms"] - t["start_ms"]) / 1000) < 6), 1)


def check(doc, lead):
    ria = [t for t in doc["transcript"] if t["role"] == "agent"]
    cal = [t for t in doc["transcript"] if t["role"] == "caller"]
    dur = [(t["end_ms"] - t["start_ms"]) / 1000 for t in ria]
    talk, other = sum(dur), sum((t["end_ms"] - t["start_ms"]) / 1000 for t in cal)
    waits = sorted(t["response_ms"] for t in ria if "response_ms" in t)
    links = [e for e in doc["events"] if e.get("name") == "send_payment_link"]
    errs, fails = money_errors(doc, lead), []
    if errs:
        fails.append("wrong_money")
    for e in links:
        before = [t for t in doc["transcript"] if t["start_ms"] < e["t_ms"]]
        if not any(near(e["args"]["total_trip_inr"], set(amounts(t["text"]))) for t in before if t["role"] == "agent"):
            fails.append("link_before_total_was_said")
    dnc = next((e["t_ms"] for e in doc["events"] if e.get("name") == "mark_do_not_call"), None)
    acts = [e["t_ms"] for e in doc["events"] if e.get("name") in ("send_payment_link", "send_whatsapp_details", "request_callback")]
    if acts and doc["outcome"] in ("payment_link_sent", "details_sent", "callback_booked", "other") and not any(t["end_ms"] > max(acts) for t in cal):
        fails.append("ended_without_asking")        # she did something and hung up before the customer could speak
    garbled = garbled_seconds(doc)
    if garbled > 4:
        fails.append("garbled_speech")
    if dnc is not None and any(t["start_ms"] > dnc + 25000 for t in ria):
        fails.append("kept_talking_after_do_not_call")
    if doc["outcome"] in ("technical_error", "limit_reached", "no_response") or any("bug" in n for n in doc["notes"]):
        fails.append("technical_" + str(doc["outcome"]))
    return {"fails": sorted(set(fails)), "money_errors": errs,
            "actions": [e["name"] for e in doc["events"] if e["type"] == "action"],
            "garbled_s": garbled, "minutes": round(doc["duration_s"] / 60, 2), "ria_talk_share": round(talk / max(talk + other, 0.1), 2),
            "longest_turn_s": round(max(dur, default=0), 1), "median_turn_s": round(statistics.median(dur), 1) if dur else 0,
            "median_wait_ms": int(statistics.median(waits)) if waits else None, "p90_wait_ms": waits[int(len(waits) * .9)] if waits else None,
            "interruptions": sum(bool(t.get("interrupted")) for t in ria), "ria_turns": len(ria)}
