"""What Ria can do, and the rules the code enforces whatever the model says.

The model never supplies an amount. It names a package, date, number of adults and flight option;
the rupee figures come from catalogue.json. Anything we can't price exactly is refused and the
model is told to offer a human expert instead.
"""
import datetime as dt
import json
import pathlib

CAT = json.loads(pathlib.Path(__file__).with_name("catalogue.json").read_text())
PACKAGES = CAT["packages"]
MAX_LINKS = 3


class Refused(Exception):
    """The request can't be done safely. The text goes back to the model."""


def inr(n):
    """459062 -> '4,59,062'"""
    s = str(int(n))
    head, tail = s[:-3], s[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    return ",".join([p for p in [head, *parts] if p] + [tail])


def find_package(text):
    key = str(text or "").strip().lower()
    if key in PACKAGES:
        return key
    squash = "".join(c for c in key if c.isalnum())
    if not squash:
        raise Refused("Say which package.")
    hits = [k for k, p in PACKAGES.items() if squash in "".join(c for c in p["name"].lower() if c.isalnum())]
    if len(hits) == 1:
        return hits[0]
    raise Refused(f"Unknown package. Use one of: {', '.join(PACKAGES)}.")


def parse_date(text, today):
    try:
        d = dt.date.fromisoformat(str(text).strip())
    except ValueError:
        raise Refused("departure_date must be YYYY-MM-DD.") from None
    if d <= today:
        raise Refused("That date is in the past.")
    return d


def quote(package, departure_date, adults, flights="", today=dt.date(2026, 12, 16)):
    """Exact price for a choice, or Refused. Totals include GST, not TCS."""
    key = find_package(package)
    p = PACKAGES[key]
    try:
        n = int(adults)
    except (TypeError, ValueError):
        raise Refused("adults must be a number.") from None
    if n < 2 or n % 2 or n > 8:
        raise Refused("We only have twin-sharing prices for 2, 4, 6 or 8 adults. For singles, three adults, children or "
                      "bigger groups, don't guess: offer a callback from a human expert.")
    d = parse_date(departure_date, today)
    gst, flights = 1 + CAT["gst"], str(flights or "").strip().lower()
    if p["kind"] == "group":
        if flights == "land_only":
            if "joining_direct_pp" not in p:
                raise Refused("The price without flights isn't published for this tour. Offer an expert callback.")
            pp = p["joining_direct_pp"]
        else:
            flights, pp = "included", p["departures"].get(d.isoformat())
        if d.isoformat() not in p["departures"]:
            near = sorted(p["departures"], key=lambda x: abs((dt.date.fromisoformat(x) - d).days))[:3]
            raise Refused(f"No departure on {d}. Nearest departures: {', '.join(sorted(near))}.")
        total, now = pp * n * gst, CAT["group_deposit_pp"] * n
    else:
        if p.get("winter_only") and d.month > 3:
            raise Refused("This package runs only January to March 2027.")
        land = p["land_pp"] * n
        air = 0
        if flights in CAT["flights"]:
            f = CAT["flights"][flights]
            if key != "paris_and_swiss" or d.isoformat() != f["out"]:
                raise Refused("We only have live fares for Paris And Swiss leaving 15 May 2027. Quote land_only, or offer an expert callback for flights.")
            air = f["pp"] * n
        elif flights != "land_only":
            raise Refused("Say flights: land_only, smart_value or nonstop.")
        total, now = land * gst + air, land * CAT["custom_deposit_rate"] + air
    total, now = round(total), round(now)
    return {"package": key, "package_name": p["name"], "departure_date": d.isoformat(), "adults": n, "flights": flights,
            "total_trip_inr": total, "amount_now_inr": now, "tcs_extra_inr": round(total * CAT["tcs"])}


def describe(package):
    key = find_package(package)
    p = PACKAGES[key]
    keep = ("name", "nights", "route", "included", "sights", "not_included", "hotels", "rating", "pace", "terms", "note")
    out = {k: p[k] for k in keep if k in p}
    if p["kind"] == "group":
        out["departures_from_mumbai_total_for_2_with_gst"] = {d: f"Rs {inr(pp * 2 * 1.05)}" for d, pp in p["departures"].items() if "2027-05" <= d < "2027-07"}
    else:
        out["land_only_total_for_2_with_gst"] = f"Rs {inr(p['land_pp'] * 2 * 1.05)}"
        if key == "paris_and_swiss":
            out["with_flights_15_may_total_for_2"] = {k: f"Rs {inr(p['land_pp'] * 2 * 1.05 + f['pp'] * 2)}: {f['what']}" for k, f in CAT["flights"].items()}
    return out


def _tool(name, description, required, **props):
    return {"name": name, "description": description, "parameters": {"type": "OBJECT", "properties": props, "required": required}}


# These texts are re-read on every turn of every call, so they are kept short.
_PKG = {"type": "STRING", "enum": list(PACKAGES)}
_DATE = {"type": "STRING", "description": "YYYY-MM-DD"}
_N = {"type": "INTEGER"}
_FLIGHTS = {"type": "STRING", "enum": ["included", "land_only", "smart_value", "nonstop"], "description": "groups: included. paris_and_swiss: the other three"}
_TRIP = ["package", "departure_date", "adults", "flights"]
DECLARATIONS = [
    _tool("get_package", "Full details of a package, with May-June dates and totals.", ["package"], package=_PKG),
    _tool("get_quote", "Exact total, amount payable now and TCS.", _TRIP, package=_PKG, departure_date=_DATE, adults=_N, flights=_FLIGHTS),
    _tool("send_payment_link", "Sends the payment link on WhatsApp. Only after a clear yes to this trip, date and total.", [*_TRIP, "customer_agreement"],
          package=_PKG, departure_date=_DATE, adults=_N, flights=_FLIGHTS, customer_agreement={"type": "STRING", "description": "their words"}),
    _tool("send_whatsapp_details", "Sends package details on WhatsApp.", ["package"], package=_PKG),
    _tool("request_callback", "Books a call at the time the customer chose.", ["when", "with_human_expert"], when={"type": "STRING"}, with_human_expert={"type": "BOOLEAN"}),
    _tool("mark_do_not_call", "They want no more calls from us. Call at once.", ["reason"], reason={"type": "STRING"}),
    _tool("end_call", "Hangs up. Call in the same turn as your goodbye.", ["outcome"], outcome={"type": "STRING", "enum": [
        "payment_link_sent", "details_sent", "callback_booked", "not_interested", "do_not_call", "wrong_person", "abusive", "other"]}),
]


class ToolBox:
    """Runs the model's tool calls for one call. `emit(name, args)` sends an action to the caller."""

    def __init__(self, emit, today=dt.date(2026, 12, 16)):
        self.emit, self.today = emit, today
        self.links, self.done = [], set()
        self.do_not_call = False
        self.end_outcome = None
        self.log = []
        self.confirm_before_end = False
        self.caller_turns = lambda: 0       # how often the customer has spoken so far
        self.acted_at = None                # that count when Ria last sent or booked something

    async def run(self, name, args):
        args = args if isinstance(args, dict) else {}
        try:
            fn = getattr(self, "t_" + name, None) if name in {d["name"] for d in DECLARATIONS} else None
            if fn is None:
                raise Refused("No such tool.")
            if self.do_not_call and name not in ("end_call", "mark_do_not_call"):
                raise Refused("The customer asked not to be contacted. Say goodbye and end the call.")
            result = {"ok": True, **(await fn(args) or {})}
            if name in ("send_payment_link", "send_whatsapp_details", "request_callback"):
                self.acted_at = self.caller_turns()
        except Refused as e:
            result = {"ok": False, "reason": str(e)}
        self.log.append({"name": name, "args": args, "result": result})
        return result

    async def t_get_package(self, a):
        return describe(a.get("package"))

    async def t_get_quote(self, a):
        return quote(a.get("package"), a.get("departure_date"), a.get("adults"), a.get("flights"), self.today)

    async def t_send_payment_link(self, a):
        if len(str(a.get("customer_agreement") or "").strip()) < 2:
            raise Refused("The customer has not agreed yet. Ask first.")
        q = quote(a.get("package"), a.get("departure_date"), a.get("adults"), a.get("flights"), self.today)
        key = (q["package"], q["departure_date"], q["adults"], q["flights"])
        if key in self.links:
            return {"note": "This link was already sent. Don't send it again."}
        if len(self.links) >= MAX_LINKS:
            raise Refused("Too many links in one call. Offer an expert callback.")
        self.links.append(key)
        await self.emit("send_payment_link", {"package_name": q["package_name"], "departure_date": q["departure_date"], "travellers": q["adults"],
                                              "amount_now_inr": q["amount_now_inr"], "total_trip_inr": q["total_trip_inr"]})
        return {"sent": True, "amount_now": f"Rs {inr(q['amount_now_inr'])}", "total": f"Rs {inr(q['total_trip_inr'])}", "tcs_extra": f"Rs {inr(q['tcs_extra_inr'])}"}

    async def t_send_whatsapp_details(self, a):
        key = find_package(a.get("package"))
        if ("details", key) in self.done:
            return {"note": "Already sent."}
        self.done.add(("details", key))
        await self.emit("send_whatsapp_details", {"package_name": PACKAGES[key]["name"]})
        return {"sent": True}

    async def t_request_callback(self, a):
        when = " ".join(str(a.get("when") or "").split())[:120]
        if not when:
            raise Refused("Ask the customer what time suits them.")
        expert = a.get("with_human_expert") is True
        if ("callback", when, expert) in self.done:
            return {"note": "Already booked."}
        self.done.add(("callback", when, expert))
        await self.emit("request_callback", {"when": when, "with_human_expert": expert})
        return {"booked": True}

    async def t_mark_do_not_call(self, a):
        if not self.do_not_call:
            self.do_not_call = True
            await self.emit("mark_do_not_call", {"reason": " ".join(str(a.get("reason") or "customer asked").split())[:200]})
        return {"note": "Done. Say one short goodbye and call end_call."}

    async def t_end_call(self, a):
        polite = self.do_not_call or a.get("outcome") in ("not_interested", "do_not_call", "wrong_person", "abusive")
        if self.confirm_before_end and not polite and self.acted_at is not None and self.caller_turns() <= self.acted_at:
            raise Refused("Not yet: the customer hasn't spoken since you did that. Ask if there is anything else and wait for the answer.")
        self.end_outcome = "do_not_call" if self.do_not_call else str(a.get("outcome") or "other")[:40]
        return {"note": "The line closes after your goodbye. Don't say anything more."}
