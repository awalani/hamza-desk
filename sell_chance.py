"""Sell chance: who is most likely to sell, and why. BLUEPRINT_V3.md section 5B. Free, no AI service, no network.

An ESTIMATE to decide who to call first, never a fact. Every point comes with its reason and its source. Facts that are
missing add nothing and are never invented. All the weights live in SIGNALS so they can be tuned without touching anything else
(changing them needs the owner's yes).
"""
import re
from datetime import date

import research
from owner_desk import add_months_safe

# key -> (points, reason template). Templates use {x}.
SIGNALS = {
    "gold": (20, "You marked gold"),
    "interest": (15, "Said '{x}' ({when})"),
    "refusal": (-30, "Said '{x}' ({when})"),
    "buyer": (-20, "Looking to buy: '{x}' ({when}) - a buyer"),
    "tanks_30": (15, "Tanks from {x} - replacement costs coming"),
    "tanks_20": (8, "Tanks from {x}"),
    "owned_15": (10, "Owned {x} years"),
    "owned_10": (5, "Owned {x} years"),
    "old_building": (8, "Building from {x}, no recent upgrade"),
    "out_of_state": (5, "{x} - may not live nearby"),
    "single_site": (5, "Single-site owner"),
    "chain": (-20, "Large chain - unlikely to sell one site"),
    "closed": (10, "Station reported closed"),
    "never_tried": (5, "Not called yet"),
    "unanswered": (-2, "{x} tries, never reached"),     # per try beyond 3, at most -12
}
UNANSWERED_FREE, UNANSWERED_MAX = 3, -12
BANDS = (("High", 35), ("Medium", 15), ("Low", -10 ** 6))      # High >= 35, Medium 15-34, Low < 15
INTEREST = ("interested", "maybe", "how much", "value", "price", "offer", "thinking about", "retire", "health", "tired",
            "partner", "next year", "call back in")
REFUSAL = ("not selling", "not interested", "never sell", "no thanks")
BUYER = ("looking for", "wants to buy", "buying", "looking to buy")
CHAIN_NAMES = ("7-eleven", "7 eleven", "circle k", "racetrac", "race trac", "buc-ee", "bucee", "speedway", "murphy", "kroger", "walmart",
               "wal-mart", "costco", "sam's club", "h-e-b", "h e b", "heb", "valero", "shell oil", "chevron", "exxon", "exxonmobil", "bp products",
               "bp america", "love's", "loves travel", "pilot travel", "flying j", "casey's", "sunoco", "marathon petroleum", "phillips 66",
               "citgo", "conoco", "texaco", "fiesta mart", "stripes", "susser", "energy transfer", "cefco", "tom thumb")


def band_of(score):
    for name, floor in BANDS:
        if score >= floor:
            return name
    return "Low"


def _has(text, phrase):
    return re.search(r"(?<![a-z])" + re.escape(phrase) + r"(?![a-z])", text) is not None


def _when(entry, today):
    day = entry.get("logged_on")
    if not day:
        return "before Dec 2026"
    d = date.fromisoformat(day)
    return f"{d.strftime('%b')} {d.day}"


def _note_signals(owner):
    """Scan his notes, newest first. A note that refuses is not also counted as interest."""
    found = {}
    for entry in (owner or {}).get("log", []):
        text = " ".join(((entry.get("notes") or ""), (entry.get("next_step") or ""))).lower().replace("’", "'")
        if not text.strip():
            continue
        refusal = next((p for p in REFUSAL if _has(text, p)), None)
        buyer = next((p for p in BUYER if _has(text, p)), None)
        interest = next((p for p in INTEREST if _has(text, p)), None) if not refusal else None
        for key, phrase in (("refusal", refusal), ("buyer", buyer), ("interest", interest)):
            if phrase and key not in found:
                found[key] = (phrase, entry, text)
    return found


def _quote(text, phrase, width=24):
    """A short piece of his own note around the phrase, so the reason shows his words."""
    at = text.find(phrase)
    start = max(at - 3, 0) if at >= 0 else 0
    piece = text[start:start + len(phrase) + width].strip(" ,.;")
    return piece if len(piece) <= 40 else piece[:40].rstrip() + "..."


def _chain(facts):
    names = " ".join(facts.get("names") or [facts.get("operator", ""), facts.get("tank_owner", ""), facts.get("property_owner", "")]).lower()
    return any(_has(names, c.strip()) for c in CHAIN_NAMES)


def score(row, facts, today, phone_for_area=None):
    """The estimate for one person.

    row    a desk row (owner_desk.desk_rows)
    facts  research.combine(...) of their stations, or {} when nothing matched
    Returns {score, band, reasons[{points, text, source, key}], top (first three), buyer, buyer_text, rest_until, no_public_record}.
    """
    reasons = []

    def add(key, source, **fill):
        points, template = SIGNALS[key]
        reasons.append({"key": key, "points": points, "text": template.format(**fill), "source": source})

    info = row["tries"]
    owner = row.get("owner") or {}
    if row.get("status") == "Gold contact":
        add("gold", "Your status")
    notes = _note_signals(owner)
    rest_until = None
    buyer_text = ""
    if "refusal" in notes:
        phrase, entry, text = notes["refusal"]
        add("refusal", f"Your note, {_when(entry, today)}", x=_quote(text, phrase), when=_when(entry, today))
        if entry.get("logged_on"):
            rest_until = add_months_safe(date.fromisoformat(entry["logged_on"]), 6)
    if "buyer" in notes:
        phrase, entry, text = notes["buyer"]
        buyer_text = _quote(text, phrase)
        add("buyer", f"Your note, {_when(entry, today)}", x=buyer_text, when=_when(entry, today))
    if "interest" in notes:
        phrase, entry, text = notes["interest"]
        add("interest", f"Your note, {_when(entry, today)}", x=_quote(text, phrase), when=_when(entry, today))

    src = facts.get("source", "Texas tank records (TCEQ)")
    oldest = facts.get("oldest_tank")
    if oldest:
        age = today.year - oldest
        if age >= 30:
            add("tanks_30", src, x=oldest)
        elif age >= 20:
            add("tanks_20", src, x=oldest)
    owned = facts.get("owned_years")
    if owned is not None:
        if owned >= 15:
            add("owned_15", facts.get("county_source", "County appraisal records"), x=owned)
        elif owned >= 10:
            add("owned_10", facts.get("county_source", "County appraisal records"), x=owned)
    built, improved = facts.get("year_built"), facts.get("year_improved")
    if built and built < 1990 and today.year - (improved or built) >= 20:
        add("old_building", facts.get("county_source", "County appraisal records"), x=built)

    working = [p for p in owner.get("phones", []) if p.get("state") != "Wrong"]
    area = research.phone_state_of(working[0]["number"]) if working else ""
    mail = research.mailing_state(row.get("address", ""))
    if area == "other":
        add("out_of_state", "Phone area code", x="Phone from out of state")
    elif mail and mail != "TX":
        add("out_of_state", "Mailing address", x=f"Mailing address in {mail}")

    sites = [s for s in (facts.get("all_sites") or [facts.get("operator_sites"), facts.get("tank_owner_sites")]) if s]
    if facts and (_chain(facts) or any(s >= 20 for s in sites)):
        add("chain", src)
    elif sites and any(s == 1 for s in sites):
        add("single_site", src)
    if facts.get("facility_status") and facts["facility_status"].upper() not in ("ACTIVE", "OPEN", "ACTIVE-OPEN"):
        add("closed", src)
    if info["total"] == 0 and not info["reached"]:
        add("never_tried", "Your call log")
    beyond = info["total"] - UNANSWERED_FREE
    if beyond > 0 and not info["reached"]:
        points = max(SIGNALS["unanswered"][0] * beyond, UNANSWERED_MAX)
        reasons.append({"key": "unanswered", "points": points, "text": SIGNALS["unanswered"][1].format(x=info["total"]), "source": "Your call log"})

    total = sum(r["points"] for r in reasons)
    ordered = sorted(reasons, key=lambda r: (-abs(r["points"]), r["key"]))
    return {"score": total, "band": band_of(total), "reasons": ordered, "top": ordered[:3], "buyer": "buyer" in notes,
            "buyer_text": buyer_text, "rest_until": rest_until, "no_public_record": not facts}


def facts_for_row(row, index, today, lead_sites=None):
    """Facts for a person: every station matched on its own; a linked Find-leads record fills in when nothing matched."""
    per_station = [research.facts_for_station(s, index, today) for s in row["stations"]]
    facts = research.combine(per_station)
    if not facts and lead_sites:
        facts = research.facts_from_lead_sites(lead_sites, today)
        facts["all_sites"] = [s for s in (facts.get("operator_sites"), facts.get("tank_owner_sites")) if s]
    candidates = [c for f in per_station for c in f["candidates"]]
    return facts, candidates


def score_all(rows, index, today, lead_sites_for=lambda row: None):
    """{row key: result} for every person. Cheap: one pass, no network."""
    out = {}
    for row in rows:
        facts, candidates = facts_for_row(row, index, today, lead_sites_for(row)) if row["stations"] else ({}, [])
        result = score(row, facts, today)
        result["candidates"] = candidates
        result["facts"] = facts
        out[row["key"]] = result
    return out


WIN_OR_BETTER = ("Interested", "Meeting set", "Valuation sent", "Listing signed")


def effectiveness(rows, results, enough=50):
    """'Did the sell-chance score help?' From logged calls only. Per band: people dialed, reached, reached and Interested or later.
    `enough` is False until there are 50+ reached conversations; the screen then says 'not enough calls yet'."""
    table = {band: {"dialed": 0, "reached": 0, "interested": 0} for band, _ in BANDS}
    for row in rows:
        result = results.get(row["key"])
        if not result:
            continue
        log = [e for e in (row.get("owner") or {}).get("log", []) if e.get("logged_on") and not e.get("void")]
        dialed = [e for e in log if e.get("outcome") in ("Left VM", "VM full", "No voicemail", "Nothing", "No answer", "Wrong number", "Reached wrong person", "Talked")]
        if not dialed:
            continue
        cell = table[result["band"]]
        cell["dialed"] += 1
        if any(e["outcome"] == "Talked" for e in log):
            cell["reached"] += 1
            if (row.get("stage") or "") in WIN_OR_BETTER:
                cell["interested"] += 1
    conversations = sum(c["reached"] for c in table.values())
    return {"table": table, "conversations": conversations, "enough": conversations >= enough}


def bands_of(results):
    return {key: r["band"] for key, r in results.items()}


def scores_of(results):
    """{row key: score}: the call list ranks cold calls by the score itself, highest first (owner decision 2026-12-06)."""
    return {key: r["score"] for key, r in results.items()}
