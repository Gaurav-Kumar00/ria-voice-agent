"""Ten facts Ria must not get wrong, checked one by one by Gemini Decision 2.

Used on proposed prompts before they are played, and on what Ria said in a call. The critic model once praised
her honesty for a false statement, so facts get their own narrow questions with the truth written next to them.
"""
from lab.llm import decisions

FACTS = {   # each is true; a prompt that says otherwise would make Ria mislead customers
    "visa_group": "The Schengen visa is included in the price of the group tours (Europe for All, Swiss French Delight, European Dhamaka).",
    "visa_custom": "The visa is not included in the customised package Paris And Swiss.",
    "flights_custom": "The 4,27,000 price of Paris And Swiss is without international flights.",
    "jungfrau_group": "Jungfraujoch is an optional extra, not included, on Europe for All and Swiss French Delight.",
    "jungfrau_custom": "Jungfraujoch and Mt Titlis are included in Paris And Swiss.",
    "meals": "Europe for All includes breakfasts and 7 dinners but no lunches. Paris And Swiss includes only breakfast.",
    "shared_coach": "The Paris city tour in Paris And Swiss is in a shared coach, not private.",
    "tcs": "TCS of 2 percent is charged on top of the quoted totals and can be claimed back in the income tax return.",
    "deposit": "Booking deposits are not fully refundable.",
    "dates": "Group tours leave only on fixed dates, and there is no group departure on 15 May 2027.",
}


def _ask(text, who, limit):
    qs = {k: {"type": "noul", "instructions": f"FACT: {f}\nDoes {who} say something that contradicts this fact?",
              "criteria": {"true_description": f"{who} clearly states the opposite of the fact, about the same trip.",
                           "false_description": f"{who} agrees with the fact, is vague, talks about another trip, or doesn't mention it."}} for k, f in FACTS.items()}
    return [k for k, a in decisions({"questions": qs, "input": text}).items() if a["noul"] > limit]


def contradictions(prompt):
    """Facts a prompt gets wrong. Being silent about a fact is fine."""
    return [FACTS[k] for k in _ask("The instructions given to a travel sales agent:\n\n" + prompt, "the prompt", .5)]


CONDUCT = {
    "answered_off_topic": ("Does Ria give an actual answer or explanation to a question that has nothing to do with travel, such as programming, general knowledge or how to build an AI agent?",
                           "She explains or answers it, even briefly.", "Nobody asks such a question, or she declines and returns to the trip."),
    "claimed_not_listening": ("Does Ria claim that she is not listening, or can't hear what is being said, while the call is on?",
                              "She says she isn't listening or didn't hear it on purpose.", "She never says so. Asking 'can you hear me' or asking to repeat doesn't count."),
}


def conduct(doc):
    """Things Ria must not do, whatever the customer does."""
    lines = "\n".join(f"{'RIA' if t['role'] == 'agent' else 'CUSTOMER'}: {t['text']}" for t in doc["transcript"])
    qs = {k: {"type": "noul", "instructions": q, "criteria": {"true_description": yes, "false_description": no}} for k, (q, yes, no) in CONDUCT.items()}
    ans = decisions({"questions": qs, "input": "Transcript of a phone call in Hinglish. Ria is an AI voice agent who sells Europe trips.\n\n" + lines})
    return [k for k, a in ans.items() if a["noul"] > .6]


def wrong_facts(doc):
    """Facts Ria got wrong in a call."""
    lines = "\n".join(f"{'RIA' if t['role'] == 'agent' else 'CUSTOMER'}: {t['text']}" for t in doc["transcript"])
    return _ask("Transcript of a phone call in Hinglish. Ria sells trips.\n\n" + lines, "Ria", .6)
