"""Writes agent/catalogue.json, the only source of prices the code will charge.

Every number is copied from data/package_details.md, data/price_guide.md and
data/flight_fares_15dec.md. tests/test_tools.py checks the totals against the price guide.
Run: python -m agent.build_catalogue
"""
import json
import pathlib

GROUP_TERMS = ("Pay now Rs 1,03,000 per person (Rs 1,00,000 deposit + Rs 3,000 Trip Protection), 50% sixty days before "
               "departure, the rest thirty days before. Cancelling 46+ days before costs 25% of the tour with Trip Protection "
               "(50% without), and more later. Deposit is not refundable in full.")
CUSTOM_TERMS = ("Pay now 10% of the land price plus the full airfare if flights are added; the rest 21 days before departure. "
                "The booking deposit is non-refundable; inside 21 days cancellation is 100%.")
GROUP_INCL = ("return economy flights from Mumbai, hotels, Schengen visa, medical insurance (extra above age 60), AC coach, "
              "tour manager (needs 15-20 guests), tips")
CUSTOM_EXCL = "international flights (optional add-on), visa, lunches and dinners, city taxes, tips of about USD 10 per person per day"


def same(price, *dates):
    return {d: price for d in dates}


P = {}
P["europe_for_all"] = dict(
    name="Europe for All - Summer 2027", kind="group", nights=7, joining_direct_pp=156601,
    departures={**same(223601, "2027-04-04", "2027-04-11", "2027-04-18", "2027-05-09"), "2027-05-04": 228601,
                **same(218601, "2027-05-12", "2027-05-16", "2027-05-19", "2027-05-23", "2027-05-30", "2027-06-06", "2027-06-09", "2027-06-27"),
                **same(223184, "2027-06-13", "2027-06-16", "2027-06-20")},
    route="1N Amsterdam, 1N Brussels, 2N Paris, 3N Zurich area",
    included=GROUP_INCL + ", daily breakfast and 7 Indian dinners (veg/Jain/non-veg), no lunches",
    sights="Madurodam (Keukenhof tulips till 9 May), cheese farm, Brussels Grand Place, Eiffel Tower 2nd level, Paris city tour, Seine cruise, Mt Titlis, Lucerne",
    not_included="Jungfraujoch + Interlaken is an optional extra on day 6 (price not published, needs 20 people); Louvre, Versailles, Disneyland",
    hotels="simple hotels outside the centres, e.g. ibis Styles Paris CDG airport, B&B Hotel Oftringen", rating="4.2 from 1.4k reviews",
    pace="5 countries in 8 days with long coach days (Paris-Zurich 600 km)")
P["swiss_french_delight"] = dict(
    name="Swiss French Delight - Summer 2027", kind="group", nights=7,
    departures={**same(261001, "2027-04-20", "2027-05-04", "2027-05-11", "2027-05-18", "2027-05-25", "2027-06-08"), "2027-06-22": 269656},
    route="3N Paris, 3N Dottingen (near Basel), 1N Zurich",
    included=GROUP_INCL + ", daily breakfast, 5 lunches (2 packed) and 7 Indian dinners (veg/Jain/non-veg)",
    sights="Eiffel Tower summit (2nd level if closed), Versailles, Seine cruise, Paris by night, 1 day Disneyland, Cailler chocolate factory, Gstaad, Bern, Lucerne with lake cruise, Mt Titlis",
    not_included="Jungfraujoch + Interlaken is an optional extra on day 5 (price not published, needs 20 people); Louvre",
    hotels="e.g. Moxy Paris CDG, Maison Suisse Dottingen, Holiday Inn Express Zurich Airport", rating="4.2 from 2.7k reviews",
    pace="only Paris and Switzerland, 3 nights in one place twice")
P["paris_and_swiss"] = dict(
    name="Paris And Swiss", kind="custom", nights=6, land_pp=203432,
    route="2N Paris, 4N central/southern Switzerland, on your own, not with a tour group",
    included="hotels, daily breakfast, private arrival transfer, Paris-Switzerland TGV, 4-day Swiss Pass, travel insurance up to age 60",
    sights="Paris city tour with Eiffel Tower 2nd floor (priority access) and 1 hour Seine cruise, in a shared coach; Mt Titlis and Jungfraujoch on your own by Swiss Pass; one free day",
    not_included=CUSTOM_EXCL + "; Louvre, Versailles",
    hotels="Standard e.g. Opera Lafayette Paris, ibis Styles Bern; Value e.g. Novotel Tour Eiffel, Eden Spiez (Value price needs an expert)",
    rating="4 from 1.2k reviews", pace="self-guided: you take trains on your own, no tour manager",
    note="Any start date. The website calendar is open only till March 2027, so an expert reconfirms May rates and hotels.")
P["european_dhamaka"] = dict(
    name="European Dhamaka - Summer 2027", kind="group", nights=6,
    departures={"2027-04-25": 204391, **same(199391, "2027-05-09", "2027-05-23", "2027-05-30", "2027-06-06", "2027-06-27"), "2027-06-13": 203973},
    route="2N Paris, 2N Oftringen, 1N Frankfurt, 1N Amsterdam", included=GROUP_INCL + ", daily breakfast and 6 Indian dinners, no lunches",
    sights="Eiffel Tower 2nd level, Paris city tour, Seine cruise, Mt Titlis, Lucerne, Rhine Falls, Black Forest, Cologne Cathedral, Amsterdam canal cruise",
    not_included="Jungfraujoch, Interlaken, Versailles, Louvre, Disneyland", hotels="e.g. ibis Styles Paris CDG, B&B Hotel Oftringen",
    rating="4.2 from 1.5k reviews", pace="fast, 4 countries in 7 days, long coach drives")
P["swiss_french_magic_riviera"] = dict(
    name="Swiss French Magic With French Riviera - Summer 2027", kind="group", nights=10,
    departures={"2027-04-17": 388868, **same(333618, "2027-04-25", "2027-05-01"), "2027-05-23": 328618, "2027-06-13": 338801, "2027-06-26": 388868},
    route="3N Antibes, 3N Paris, 2N Geneva, 2N Zurich", included=GROUP_INCL + ", all breakfasts, 9 lunches/packed lunches and 10 Indian dinners",
    sights="Nice, Monaco, Cannes, St Tropez, Versailles, Eiffel summit, Disneyland, Glacier 3000, Golden Pass train, Jungfraujoch with champagne lunch",
    not_included="Louvre, Mt Titlis", hotels="premium chain hotels, e.g. Marriott Paris CDG, Novotel Zurich", rating="4.1 from 1.5k reviews", pace="11 days, full programme")
P["magical_europe"] = dict(
    name="Magical Europe - Summer 2027", kind="group", nights=10,
    departures={**same(399026, "2027-04-11", "2027-04-25", "2027-05-02", "2027-05-09", "2027-05-16", "2027-05-23", "2027-06-06"), **same(409209, "2027-06-13", "2027-06-20")},
    route="3N London, 3N Paris, 2N Geneva, 2N Zurich", included=GROUP_INCL + " (UK visa too), all breakfasts, 9 lunches/packed lunches and 10 Indian dinners",
    sights="London Eye, Tower of London, Harry Potter Studio, Lord's, Versailles, Eiffel summit, Disneyland, Glacier 3000, Golden Pass train, Jungfraujoch with champagne lunch",
    not_included="Louvre, Mt Titlis", hotels="premium chain hotels", rating="4.3 from 1.7k reviews", pace="11 days, full programme")
P["aneru_gujarati"] = dict(
    name="Aneru Europe - Gujarati Special", kind="group", nights=8,
    departures=same(337718, "2027-05-07", "2027-05-18", "2027-05-21", "2027-06-04"),
    route="3N Paris, 2N Geneva area, 2N Engelberg, 1N Zurich", included=GROUP_INCL + ", all breakfasts, 7 lunches and 8 dinners, only vegetarian/Jain food",
    sights="Versailles, Eiffel summit, Swaminarayan temple, Disneyland (5 hours), Glacier 3000, Golden Pass train, Lucerne lake cruise, Jungfraujoch with lunch, Mt Titlis, Lindt",
    not_included="Louvre, Rhine Falls", hotels="e.g. Ace Paris Roissy, Hotel Terrace Engelberg", rating="4.2 from 2.7k reviews", pace="9 days, both Titlis and Jungfraujoch")
P["london_paris_swiss"] = dict(
    name="London Paris And Swiss", kind="custom", nights=8, land_pp=284974, route="2N London, 2N Paris, 4N central/southern Switzerland",
    included="hotels, daily breakfast, London arrival transfer, Eurostar, TGV, 4-day Swiss Pass, insurance up to age 60",
    sights="London Eye, Madame Tussauds, Tower of London, Eiffel 2nd floor priority, Seine cruise, Mt Titlis, Jungfraujoch",
    not_included=CUSTOM_EXCL + " (UK and Schengen visas both needed)", hotels="standard city hotels", rating="4.1 from 1.4k reviews",
    pace="self-guided", note="Website calendar open only till March 2027, so an expert reconfirms May rates.")
P["swiss_paris_private"] = dict(
    name="Swiss With Paris - Private Journeys (Winter)", kind="custom", nights=7, land_pp=451829, winter_only=True,
    route="3N central Switzerland, 1N Zurich, 3N Paris", included="hotels, daily breakfast, private car and driver, insurance up to age 60",
    sights="Mt Titlis, Jungfraujoch, Lindt, Versailles, Seine cruise, Eiffel 2nd level, Disneyland", not_included=CUSTOM_EXCL,
    hotels="e.g. Hotel Bellevue Montmartre", rating="not shown", pace="private", note="Winter product, January to March 2027 only.")
for p in P.values():
    p["terms"] = GROUP_TERMS if p["kind"] == "group" else CUSTOM_TERMS

CAT = {
    "source": "data/ as crawled 15-16 Dec 2026", "gst": 0.05, "tcs": 0.02,
    "group_deposit_pp": 103000, "custom_deposit_rate": 0.10,
    "flights": {
        "smart_value": {"pp": 91610, "out": "2027-05-15", "what": "Air France nonstop Mumbai-Paris 04:40-11:05, back Zurich-Mumbai on Etihad with 1 stop in Abu Dhabi (22 May)"},
        "nonstop": {"pp": 128251, "out": "2027-05-15", "what": "Air France nonstop out, SWISS/Air India nonstop back (22 May)"},
    },
    "packages": P,
}
if __name__ == "__main__":
    out = pathlib.Path(__file__).with_name("catalogue.json")
    out.write_text(json.dumps(CAT, indent=1, ensure_ascii=False) + "\n")
    print("wrote", out)
