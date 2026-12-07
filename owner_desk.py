"""Calling desk logic (BLUEPRINT.md). Pure functions, no Streamlit, fully testable.

Everything is rebuilt from the append-only events that Suite already collects.
Results use only logged calls: nothing is estimated.
"""
import json
import re

import identity
import uuid
from collections import Counter
from datetime import date, datetime, timedelta

from suite_model import CALL_OUTCOMES, OWNER_STAGES, OWNER_STATUSES, PHONE_STATES, ZONE

PHONE_ORDER = {state: i for i, state in enumerate(PHONE_STATES)}
import theme as _theme

# (dot colour, text colour that reads on it): BLUEPRINT_V3.md 8.2. The same dot is used in the list, the table and the Sheet.
STATUS_COLORS = {s: (v[0], "#FFFFFF" if s in ("Wrong number", "Don't call again") else "#000000") for s, v in _theme.STATUS.items()}
STATUS_TINTS = {s: v[1] for s, v in _theme.STATUS.items()}  # the light pill background, a wash of the same hue for the rest of a row
INACTIVE = {"Wrong number", "Don't call again"}
CALL_OUTCOME_SET = {"Left VM", "Talked", "Nothing", "No answer", "Wrong number", "Reached wrong person", "VM full", "No voicemail"}
WIN_STAGES = ("Meeting set", "Valuation sent", "Listing signed")
DEAL_READY_STAGES = ("Interested", *WIN_STAGES)  # far enough along that a deal is worth opening
PIPELINE = ("Conversation", "Interested", "Meeting set", "Valuation sent", "Listing signed")


def new_id(prefix):
    return f"{prefix}{uuid.uuid4().hex[:12]}"


def digits(number):
    return re.sub(r"\D", "", number or "")


def ten(number):
    d = digits(number)
    return d[-10:] if len(d) >= 10 else ""


def pretty(number):
    """(713) 555-0100 for a bare 10-digit number; anything else is shown exactly as typed."""
    d = digits(number)
    if len(d) == 11 and d[0] == "1":
        d = d[1:]
    if len(d) == 10 and (number or "").strip() == digits(number):
        return f"({d[:3]}) {d[3:6]}-{d[6:]}"
    return number


def us_date(value):
    if not value:
        return ""
    day = date.fromisoformat(value)
    return f"{day.month:02d}/{day.day:02d}/{day.year}"


def short_date(value, today):
    if not value:
        return "No date"
    day = date.fromisoformat(value)
    if day == today:
        return "Today"
    if day == today + timedelta(days=1):
        return "Tomorrow"
    return day.strftime("%a ") + f"{day.month:02d}/{day.day:02d}"


# ---------------------------------------------------------------- reading events

def owners_from(suite):
    """{owner_id: owner dict with phones and log}. Log newest first; phones best first."""
    owners = {oid: {"id": oid, **card, "phones": [], "log": []} for oid, card in suite.by("owner").items()}
    for target, phone in suite.by("phone").items():
        owner = owners.get(phone.get("owner"))
        if owner is not None:
            added = suite.history[("suite_phone", target)][0]["created_at"]
            owner["phones"].append({"id": target, "added_at": added, **phone})
    first_seen = {t: ev[0]["created_at"] for (k, t), ev in suite.history.items() if k == "suite_owner_log"}
    for target, entry in suite.records["suite_owner_log"].items():
        owner = owners.get(entry.get("owner"))
        if owner is not None and not entry.get("void"):  # an undone note stays in history but is not shown or counted
            owner["log"].append({"id": target, "saved_at": first_seen.get(target, ""), **entry})
    for owner in owners.values():
        owner["phones"].sort(key=lambda p: (PHONE_ORDER.get(p.get("state"), 9), p["added_at"]))
        owner["log"].sort(key=lambda e: (e.get("logged_on", ""), e["saved_at"]), reverse=True)
    return owners


def properties_from(suite):
    """{property_id: property dict}, keyed by Hamza's Property ID. 'id' is the saved record's own target."""
    return {p["pid"]: {"id": target, **p} for target, p in suite.by("property").items() if p.get("pid")}


def owner_ids(prop):
    """The owners linked to a station. The link lives on the property, so linking never edits an owner card."""
    return prop.get("owners", "").split()


def properties_of(owner, props):
    return sorted((p for p in props.values() if owner["id"] in owner_ids(p)), key=lambda p: int(p["pid"]))


def owners_of(prop, owners):
    return sorted((owners[i] for i in owner_ids(prop) if i in owners), key=lambda o: o.get("title", "").lower())


def pids_by_owner(props):
    """{owner_id: [property ids]} for every owner linked to at least one station."""
    out = {}
    for p in sorted(props.values(), key=lambda p: int(p["pid"])):
        for oid in owner_ids(p):
            out.setdefault(oid, []).append(p["pid"])
    return out

def property_address(prop):
    return ", ".join(x for x in (prop.get("street"), prop.get("city"), " ".join(x for x in (prop.get("state"), prop.get("zip")) if x)) if x)


def property_payload(prop, **changes):
    from suite_model import FIELDS
    payload = {k: prop.get(k, "") for k in FIELDS["suite_property"].split()}
    payload.update(changes)
    return {k: v.strip() for k, v in payload.items() if v and v.strip()}


def new_property(pid, **fields):
    pid = str(pid).strip()
    if not pid.isdecimal():
        raise ValueError("Property ID must be a whole number.")
    return ("suite_property", f"prop-{pid}", property_payload({}, pid=pid, **fields))


def link_owner(prop, owner_id):
    """One event: this station with the owner added to its owners (kept once, in order)."""
    ids = owner_ids(prop)
    if owner_id not in ids:
        ids.append(owner_id)
    return ("suite_property", prop["id"], property_payload(prop, owners=" ".join(ids)))


def unlink_owner(prop, owner_id):
    return ("suite_property", prop["id"], property_payload(prop, owners=" ".join(i for i in owner_ids(prop) if i != owner_id)))

OWNER_EDIT_COLUMNS = {"Owner": "title", "Status": "status", "Stage": "stage", "Station": "station", "Email": "email",
                      "Next step": "next_step", "Next date": "next_date", "VMs": "vm_count"}


def owner_table_edits(rows, edited):
    """rows: the owners shown, in table order. edited: Streamlit's {row index: {column: new value}}.
    Returns (saves, problems). A bad cell is reported and skipped; nothing else is lost."""
    saves, problems = [], []
    for index, cells in sorted(edited.items()):
        owner = rows[int(index)]
        changes, name = {}, owner.get("title", "owner")
        for column, value in cells.items():
            if column == "Phone":
                number = ("" if value is None else str(value)).strip()
                current = best_phone(owner)
                if not number or number in (current, pretty(current)):
                    continue
                if len(digits(number)) < 7:
                    problems.append(f"{name}: a phone number needs at least 7 digits.")
                    continue
                target = next((p for p in owner["phones"] if p["number"] == current), None)
                saves.append(("suite_phone", target["id"], phone_payload(target, number=number)) if target
                             else new_phone(owner["id"], number))
                continue
            field = OWNER_EDIT_COLUMNS.get(column)
            if not field:
                continue
            text = "" if value is None else str(value).strip()
            if field == "next_date" and text:
                try:
                    text = date.fromisoformat(text[:10]).isoformat()
                except ValueError:
                    problems.append(f"{name}: {text!r} is not a date.")
                    continue
            if field == "vm_count":
                try:
                    text = str(int(float(value))) if int(float(value)) >= 0 and float(value) == int(float(value)) else ""
                except (TypeError, ValueError):
                    text = ""
                if not text:
                    problems.append(f"{name}: voicemails must be a whole number.")
                    continue
            if field == "title" and not text:
                problems.append("An owner needs a name.")
                continue
            if field == "status" and text not in OWNER_STATUSES:
                problems.append(f"{name}: choose a status.")
                continue
            if field == "stage" and text not in ("", *OWNER_STAGES):
                problems.append(f"{name}: choose a stage.")
                continue
            changes[field] = text
        if changes:
            saves.append(("suite_owner", owner["id"], card_payload(owner, **changes)))  # an emptied cell clears its field
    return saves, problems


PROPERTY_EDIT_COLUMNS = {"Station": "station", "Street": "street", "City": "city", "ZIP": "zip", "County": "county",
                         "Parcel": "parcel", "Occupancy": "occupancy", "Lot acres": "lot_acres", "Building SF": "building_sf",
                         "Fuel positions": "fuel_positions", "Asking price": "asking_price", "Stage": "stage", "Assigned to": "assigned"}


def property_table_edits(rows, edited):
    from suite_model import STAGES
    saves, problems = [], []
    for index, cells in sorted(edited.items()):
        prop = rows[int(index)]
        changes = {}
        for column, value in cells.items():
            field = PROPERTY_EDIT_COLUMNS.get(column)
            if field:
                text = "" if value is None else str(value).strip()
                if field == "stage" and text not in ("", *STAGES):
                    problems.append(f"Property {prop['pid']}: {text!r} is not a stage.")
                    continue
                changes[field] = text
        if changes:
            payload = property_payload(prop, **changes)
            saves.append(("suite_property", prop["id"], payload))
    return saves, problems


def best_phone(owner):
    working = [p for p in owner["phones"] if p.get("state") != "Wrong"]
    return working[0]["number"] if working else ""


def shown_outcome(entry):
    """Display only: an imported note (no logged_on) saved as No answer was his Excel \"nothing\"; show it as Nothing. Stored data is unchanged."""
    out = entry.get("outcome", "")
    return "Nothing" if out == "No answer" and not entry.get("logged_on") else out


def last_outcome(owner):
    if not owner["log"]:
        return "No calls yet"
    entry = owner["log"][0]
    when = us_date(entry.get("logged_on", ""))
    return f"{shown_outcome(entry)}" + (f" · {when}" if when else "")


# ---------------------------------------------------------------- saved leads

def lead_sites(payload):
    """Sites stored in a saved lead's snapshot (a JSON text), or []."""
    try:
        sites = json.loads(payload.get("snapshot") or "[]")
    except (TypeError, ValueError):
        return []
    return [s for s in sites if isinstance(s, dict)]


def lead_numbers(sites):
    """[(number, source label)] for every public number on the lead, one per 10 digits."""
    found, seen = [], set()
    for s in sites:
        candidates = [(s.get("phone", ""), "State fuel record")]
        for p in s.get("people", []) or []:
            label = "Public record" + (f" ({p['name'].title()})" if p.get("name") else "")
            candidates.append((p.get("phone", ""), label))
        for number, label in candidates:
            key = ten(number)
            if key and key not in seen:
                seen.add(key)
                found.append((number, label))
    return found


def tank_years(sites):
    years = []
    for s in sites:
        years += [int(y) for y in re.findall(r"\b((?:19|20)\d\d)-\d\d-\d\d", s.get("ust_install_dates", "") or "")]
    return years


def link_leads(owners, history):
    """{owner_id: lead_target}: only an exact 10-digit phone match with exactly one lead and one owner."""
    by_phone = {}
    for target, payload in history.items():
        for number, _ in lead_numbers(lead_sites(payload)):
            by_phone.setdefault(ten(number), set()).add(target)
    links = {o["id"]: o["prospect"] for o in owners.values() if o.get("prospect") in history}
    taken = set(links.values())
    candidates = {}
    for oid, owner in owners.items():
        if oid in links:
            continue
        hits = set()
        for p in owner["phones"]:
            hits |= by_phone.get(ten(p["number"]), set())
        if len(hits) == 1 and next(iter(hits)) not in taken:
            candidates[oid] = next(iter(hits))
    owner_count = Counter(candidates.values())
    links.update({oid: lead for oid, lead in candidates.items() if owner_count[lead] == 1})
    return links


def unworked_leads(owners, history, links):
    taken = set(links.values()) | {o.get("prospect") for o in owners.values() if o.get("prospect")}
    return sorted(t for t in history if t not in taken)


def new_numbers_for(owner, sites):
    have = {ten(p["number"]) for p in owner["phones"]}
    return [(n, label) for n, label in lead_numbers(sites) if ten(n) not in have]


def add_lead_numbers(owner, sites):
    return [new_phone(owner["id"], n, "Unknown", "From the saved lead", source=label)
            for n, label in new_numbers_for(owner, sites)]


def lead_conflicts(payload, links, owners, props):
    """What is already on the desk for this saved lead (BLUEPRINT_V3.md 5C.3): sites whose facility key is linked to a station,
    and people with the same phone or name. Shown before anything is added."""
    import research
    sites = lead_sites(payload)
    linked = [(research.site_key(s), links[research.site_key(s)]) for s in sites if research.site_key(s) in links]
    person = next((p for p in (sites[0].get("people", []) if sites else []) if p.get("name")), {})
    name = (person.get("name") or (sites[0].get("operator") if sites else "") or "").title()
    people, seen = [], set()
    for number in [""] + [n for n, _ in lead_numbers(sites)]:
        for owner, why, where in find_duplicate_people(owners, props, name=name if not number else "", phone=number):
            if owner["id"] not in seen:
                seen.add(owner["id"])
                people.append((owner, why, where))
    return {"linked": linked, "people": people}


def owner_from_lead(target, payload, props=None, links=None, join_owner=None):
    """Events that start working a saved lead (BLUEPRINT_V3.md 5C.3): an owner card plus its public numbers, and one station per
    site (automatic Property ID, `facility_id` = STATE:facility_id, owner linked). Returns (owner_id, saves).
    join_owner (an owner dict) -> no new person; the stations and any new numbers are added to that person.
    A site already linked to a desk station (`links`) is skipped: never two desk stations for one facility.
    `props` (desk.properties_from) must be given to create stations, so Property IDs never collide; without it only the card is made."""
    import research
    oid, saves = _owner_card_from_lead(target, payload) if join_owner is None else (join_owner["id"], [])
    sites = lead_sites(payload)
    if join_owner is not None:
        saves += add_lead_numbers(join_owner, sites)
    working = dict(props or {})
    for site in sites if props is not None else ():   # no `props` given = the old card-only behaviour (Phase 3 passes the desk's stations)

        key = research.site_key(site)
        if not site.get("facility_id") or key in (links or {}):
            continue
        pairs, pid, _ = new_station(working, station=(site.get("station") or "").title(), street=(site.get("address") or "").title(),
                                    city=(site.get("city") or "").title(), zip=str(site.get("zip") or ""), owner_id=oid,
                                    state=(site.get("state") or "TX").upper() if site.get("state") else "")
        kind, station_target, station_payload = pairs[-1]
        station_payload = {**station_payload, "facility_id": key}
        pairs[-1] = (kind, station_target, station_payload)
        working[pid] = {"id": station_target, **station_payload}
        saves += pairs
    return oid, saves


def _owner_card_from_lead(target, payload):
    sites = lead_sites(payload)
    site = sites[0] if sites else {}
    person = next((p for p in site.get("people", []) or [] if p.get("name")), {})
    title = (person.get("name") or site.get("operator") or site.get("station") or target).title()
    card = {"title": title, "status": "Cold call", "stage": "New", "vm_count": "0", "source": "Saved lead", "prospect": target}
    for key, value in (("company", (site.get("operator") or "").title()), ("station", (site.get("station") or "").title()),
                       ("address", ", ".join(x.title() for x in (site.get("address", ""), site.get("city", "")) if x)),
                       ("stations", f"{len(sites)} stations" if len(sites) > 1 else "")):
        if value:
            card[key] = value
    years = tank_years(sites)
    if years:
        card["tank_from"] = str(min(years))
    if payload.get("notes"):
        card["next_step"] = payload["notes"][:200]
    oid = new_id("own-")
    saves = [("suite_owner", oid, card)]
    for n, label in lead_numbers(sites):
        saves.append(new_phone(oid, n, "Unknown", "From the saved lead", source=label))
    return oid, saves


# ---------------------------------------------------------------- suggestions and order

def suggest_next(outcome, vm_count, today):
    """(date or None, text). Only a suggestion: the person confirms or changes it."""
    if outcome == "Left VM":
        if vm_count + 1 >= 5:
            return today + timedelta(days=7), f"{vm_count + 1} voicemails so far. Try another number, or send a letter or text."
        return today + timedelta(days=3), "Call again in 3 days."
    if outcome in ("Nothing", "No answer", "VM full", "No voicemail"):
        return today + timedelta(days=2), "Try again in 2 days."
    if outcome == "Talked":
        return today + timedelta(days=7), "Follow up in a week."
    if outcome == "Reached wrong person":
        return today + timedelta(days=2), "Ask for the owner by name, and try another time of day."
    return None, ""


def opening_line(owner, sites, today=None):
    """One sentence from facts we hold. A missing fact is left out, never made up."""
    today = today or date.today()
    station = owner.get("station") or (sites[0].get("station", "").title() if sites else "")
    years = tank_years(sites) or ([int(owner["tank_from"])] if str(owner.get("tank_from", "")).isdigit() else [])
    if not station and not years:
        return ""
    line = f"Calling about {station}" if station else "Calling about your station"
    if len(sites) > 1:
        line += f" and your {len(sites)} sites"
    if years:
        line += f". The tanks there go back to {min(years)}"
        if today.year - min(years) >= 25:
            line += ", so upgrade costs may be coming up"
    return line + "."


def tank_year_of(owner, sites=()):
    years = tank_years(sites)
    if years:
        return min(years)
    return int(owner["tank_from"]) if str(owner.get("tank_from", "")).isdigit() else None


def station_count_of(owner, sites=()):
    if sites:
        return len(sites)
    m = re.match(r"\d+", owner.get("stations", "") or "")
    return int(m.group()) if m else 1


def priority(owner, sites=()):
    """Smaller sorts first: gold contacts, older tanks, more stations, longest since last contact."""
    last = owner["log"][0].get("logged_on", "") if owner["log"] else ""
    return (owner.get("status") != "Gold contact", tank_year_of(owner, sites) or 9999,
            -station_count_of(owner, sites), last or "0000")


def reason(owner, sites=()):
    bits = []
    if owner.get("status") == "Gold contact":
        bits.append("gold contact")
    year = tank_year_of(owner, sites)
    if year:
        bits.append(f"tanks from {year}")
    return ", ".join(bits)


def buckets(owners, today, ahead=7, sites_for=lambda o: ()):
    """Overdue, due today and coming up, skipping inactive owners. Each sorted best first."""
    overdue, due, soon = [], [], []
    for owner in owners.values():
        if owner.get("status") in INACTIVE or not owner.get("next_date"):
            continue
        day = date.fromisoformat(owner["next_date"])
        if day < today:
            overdue.append(owner)
        elif day == today:
            due.append(owner)
        elif day <= today + timedelta(days=ahead):
            soon.append(owner)
    key = lambda o: (o["next_date"], *priority(o, sites_for(o)), o.get("title", ""))
    return sorted(overdue, key=key), sorted(due, key=key), sorted(soon, key=key)


def call_queue(owners, today, sites_for=lambda o: ()):
    """Owners to call now, in order: overdue first, then due today. Only owners with a usable number."""
    overdue, due, _ = buckets(owners, today, 0, sites_for)
    return [o for o in overdue + due if best_phone(o)]


def waiting_for_date(owners, sites_for=lambda o: ()):
    out = [o for o in owners.values() if o.get("next_step") and not o.get("next_date") and o.get("status") not in INACTIVE]
    return sorted(out, key=lambda o: (*priority(o, sites_for(o)), o.get("title", "").lower()))


def gone_quiet(owners, today, days=30):
    """Active owners whose newest dated log entry is `days` or more days old (imported notes carry no date)."""
    out = []
    for owner in owners.values():
        if owner.get("status") in INACTIVE or owner.get("stage") in ("Closed", "Not now"):
            continue
        dated = [e["logged_on"] for e in owner["log"] if e.get("logged_on")]
        if dated and (today - date.fromisoformat(max(dated))).days >= days:
            out.append(owner)
    return sorted(out, key=lambda o: max(e["logged_on"] for e in o["log"] if e.get("logged_on")))


def search(owners, query="", statuses=()):
    q = (query or "").strip().lower()
    qd = digits(q)
    found = []
    for owner in owners.values():
        if statuses and owner.get("status") not in statuses:
            continue
        if q:
            text = " ".join(owner.get(k, "") for k in ("title", "company", "station", "address", "email")).lower()
            nums = " ".join(digits(p.get("number")) for p in owner["phones"])
            if q not in text and not (len(qd) >= 3 and qd in nums):
                continue
        found.append(owner)
    return sorted(found, key=lambda o: (o.get("next_date") or "9999", o.get("title", "").lower()))


def quick_dates(today):
    friday = today + timedelta(days=(4 - today.weekday()) % 7 or 7)
    monday = today + timedelta(days=(0 - today.weekday()) % 7 or 7)
    return {"Tomorrow": today + timedelta(days=1), "Friday": friday, "Next week": monday}


def templates(owner, sender="Hamza"):
    first = (owner.get("title") or "").split(",")[0].split()
    name = first[0].title() if first else ""
    station = owner.get("station") or "your station"
    greet = f"Hi {name}," if name else "Hello,"
    return {
        "Text": f"{greet} this is {sender}. I help gas station owners understand what their property and business are worth. "
                f"Would you be open to a quick call about {station}?",
        "Email": f"Subject: A quick question about {station}\n\n{greet}\n\nI'm {sender}, a commercial real estate broker who works "
                 f"with gas station owners. I'd like to share what comparable stations have recently sold for and see whether it "
                 f"makes sense to talk about {station}. There is no obligation.\n\nWhen would be a good time for a short call?\n\n"
                 f"Thank you,\n{sender}",
        "After a voicemail": f"{greet} I left you a voicemail about {station}. If it's easier, reply here and tell me when to call. - {sender}",
    }


# ---------------------------------------------------------------- saving

def card_payload(owner, **changes):
    from suite_model import FIELDS
    payload = {k: owner.get(k, "") for k in FIELDS["suite_owner"].split() if owner.get(k, "")}
    payload.update(changes)
    payload = {k: v for k, v in payload.items() if v != ""}
    payload.setdefault("vm_count", "0")
    return payload


def phone_payload(phone, **changes):
    from suite_model import FIELDS
    payload = {k: phone.get(k, "") for k in FIELDS["suite_phone"].split()}
    payload.update(changes)
    return {k: v for k, v in payload.items() if v != ""}


def log_call(owner, outcome, notes, next_step, next_date, number, today, stage="", when=None, pid="", channel="", vm_count=None,
             status=""):
    """Events for one logged call: (kind, target, payload) in save order.
    v3 extras: pid (the station the note is about), channel, vm_count (a tally he typed, e.g. "vm x6") and status."""
    if outcome not in CALL_OUTCOMES:
        raise ValueError("Choose how the call went.")
    log = {"owner": owner["id"], "outcome": outcome, "logged_on": today.isoformat()}
    for key, value in (("pid", pid), ("channel", channel)):
        if value:
            log[key] = value
    if when is not None:
        log["logged_at"] = when.isoformat()
    for key, value in (("notes", notes.strip()), ("next_step", next_step.strip()), ("number", number)):
        if value:
            log[key] = value
    if next_date:
        log["next_date"] = next_date.isoformat()
    vm = int(owner.get("vm_count") or 0) + (1 if outcome == "Left VM" else 0)
    if vm_count is not None:
        vm = int(vm_count)
    changes = {"vm_count": str(vm)}
    if status:
        changes["status"] = status
    if next_step.strip():
        changes["next_step"] = next_step.strip()
    if next_date:
        changes["next_date"] = next_date.isoformat()
    if stage:
        changes["stage"] = log["stage"] = stage
    elif outcome == "Talked" and owner.get("stage") in (None, "", "New", "Contacted"):
        changes["stage"] = log["stage"] = "Conversation"
    elif owner.get("stage") in (None, "", "New") and outcome in CALL_OUTCOME_SET:
        changes["stage"] = "Contacted"
    saves = [("suite_owner_log", new_id("log-"), log)]
    if outcome == "Wrong number" and number and len([p for p in owner["phones"] if p.get("state") != "Wrong"]) <= 1:
        changes["status"] = "Wrong number"
    saves.append(("suite_owner", owner["id"], card_payload(owner, **changes)))
    if outcome == "Wrong number" and number:
        for phone in owner["phones"]:
            if phone.get("number") == number and phone.get("state") != "Wrong":
                saves.append(("suite_phone", phone["id"], phone_payload(phone, state="Wrong")))
    return saves


def deals_for(owner, deals):
    """Deals tied to this owner: saved with the owner, or tied to the Find-leads record the owner came from."""
    prospect = owner.get("prospect")
    return [(key, deal) for key, deal in deals.items()
            if deal.get("owner") == owner["id"] or (prospect and deal.get("prospect") == prospect)]


def deal_from_owner(owner):
    """One suite_deal event that opens a deal for this owner. It starts at the first pipeline stage."""
    place = ", ".join(x for x in (owner.get("station"), owner.get("address")) if x)
    name = owner.get("title", "Owner")
    if owner.get("company"):
        name += " · " + owner["company"]
    payload = {"title": name[:180], "type": "Deal", "stage": "Owner outreach", "owner": owner["id"]}
    if place:
        payload["properties"] = place[:3000]
    if owner.get("prospect"):
        payload["prospect"] = owner["prospect"]
    deal_id = uuid.uuid4().hex
    return deal_id, ("suite_deal", deal_id, payload)


def new_phone(owner_id, number, kind="", note="", source=""):
    number = number.strip()
    if len(digits(number)) < 7:
        raise ValueError("Enter a phone number with at least 7 digits.")
    payload = {"owner": owner_id, "number": number, "state": "Works"}
    for key, value in (("type", kind), ("note", note.strip()), ("source", source)):
        if value:
            payload[key] = value
    return ("suite_phone", f"{owner_id}:{new_id('ph-')}", payload)


def new_owner(title, company="", station="", address="", phone="", status="Cold call"):
    if not title.strip():
        raise ValueError("Enter the owner's name.")
    if status not in OWNER_STATUSES:
        raise ValueError("Choose a valid status.")
    oid = new_id("own-")
    card = {"title": title.strip(), "status": status, "stage": "New", "vm_count": "0", "source": "Added in app"}
    for key, value in (("company", company), ("station", station), ("address", address)):
        if value.strip():
            card[key] = value.strip()
    saves = [("suite_owner", oid, card)]
    if phone.strip():
        saves.append(new_phone(oid, phone))
    return oid, saves


def move_notes(entries, to_owner_id):
    """Re-point log entries (saved as new versions of the same entries) to another owner. Nothing is deleted."""
    keep = ("outcome", "notes", "next_step", "next_date", "number", "logged_on", "stage", "logged_at")
    return [("suite_owner_log", e["id"], {**{k: e[k] for k in keep if e.get(k)}, "owner": to_owner_id}) for e in entries]


# ---------------------------------------------------------------- results

def week_start(day):
    return day - timedelta(days=day.weekday())


def _in(entry, start, end):
    on = entry.get("logged_on")
    return bool(on) and start <= date.fromisoformat(on) <= end


def counts(owners, start, end):
    out = Counter()
    for owner in owners.values():
        for e in owner["log"]:
            if not _in(e, start, end):
                continue
            if e["outcome"] in CALL_OUTCOME_SET:
                out["calls"] += 1
            if e["outcome"] == "Talked":
                out["conversations"] += 1
            if e["outcome"] == "Left VM":
                out["voicemails"] += 1
            if e.get("stage") == "Meeting set":
                out["meetings"] += 1
            if e.get("stage") == "Valuation sent":
                out["valuations"] += 1
            if e.get("stage") == "Listing signed":
                out["listings"] += 1
    return out


def before_the_app(owners):
    """Totals from imported notes that carry no date. Shown once, never mixed into weekly numbers."""
    out = Counter()
    for owner in owners.values():
        for e in owner["log"]:
            if not e.get("logged_on"):
                out[shown_outcome(e)] += 1
    return out


def results(owners, today, goal=None):
    this_start = week_start(today)
    last_start = this_start - timedelta(days=7)
    month = counts(owners, today - timedelta(days=29), today)
    conversion = None
    if month["calls"] >= 20:
        conversion = {"calls": month["calls"], "talk_rate": month["conversations"] / month["calls"],
                      "meeting_rate": (month["meetings"] / month["conversations"]) if month["conversations"] else 0.0}
    hours = {}
    for owner in owners.values():
        for e in owner["log"]:
            if e.get("logged_at") and e["outcome"] in CALL_OUTCOME_SET and _in(e, today - timedelta(days=89), today):
                h = datetime.fromisoformat(e["logged_at"]).astimezone(ZONE).hour
                total, talked = hours.get(h, (0, 0))
                hours[h] = (total + 1, talked + (e["outcome"] == "Talked"))
    best = None
    if sum(t for t, _ in hours.values()) >= 50:
        ranked = sorted(((talked / total, h, total) for h, (total, talked) in hours.items() if total >= 5), reverse=True)
        best = [(h, rate, total) for rate, h, total in ranked[:2]]
    wins = sorted(((e["logged_on"], e["stage"], o["title"], o["id"]) for o in owners.values() for e in o["log"]
                   if e.get("stage") in WIN_STAGES and e.get("logged_on")), reverse=True)
    return {"this_week": counts(owners, this_start, today), "last_week": counts(owners, last_start, this_start - timedelta(days=1)),
            "today": counts(owners, today, today), "month": month, "conversion": conversion, "best_hours": best,
            "pipeline": {s: [o for o in owners.values() if o.get("stage") == s] for s in PIPELINE},
            "wins": wins[:8], "goal": goal or {}, "before": before_the_app(owners),
            "any_dated": any(e.get("logged_on") for o in owners.values() for e in o["log"])}


def current_goal(suite):
    goals = suite.records["suite_goal"]
    if not goals:
        return {}
    newest = goals[max(goals)]
    return {k: int(v) for k, v in newest.items() if v and v.isdecimal() and int(v) > 0}


# ---------------------------------------------------------------- undo and change (BLUEPRINT_V3.md 7.5)

LOG_FIELDS = ("owner", "outcome", "notes", "next_step", "next_date", "number", "logged_on", "stage", "logged_at", "pid", "channel", "void")


def previous_payloads(suite, saves):
    """Before a save: {(kind, target): the payload it will replace, or None for a new record}. Keep it for Undo."""
    return {(kind, target): (dict(suite.records[kind][target]) if target in suite.records.get(kind, {}) else None)
            for kind, target, _ in saves}


def link_note_saves(owner, new_owner_id):
    """"Link to...": one NEW version of every note of an unlinked card, now pointing at the chosen person (latest wins, nothing deleted).
    Returns (saves, restore): restore puts every note back where it was (Undo)."""
    saves, restore = [], []
    for entry in owner["log"]:
        old = {k: entry.get(k, "") for k in LOG_FIELDS if entry.get(k, "")}
        saves.append(("suite_owner_log", entry["id"], {**old, "owner": new_owner_id}))
        restore.append(("suite_owner_log", entry["id"], old))
    return saves, restore


def link_choices(row, rows):
    """The people an unlinked note card can be moved to: the contacts on its Property ID and the contacts at a station with the same name."""
    pid = row.get("unlinked_pid", "")
    props_station = ""
    for r in rows:
        if pid and pid in r["pids"]:
            props_station = (r["stations"][0].get("station", "") if r["stations"] else "") or props_station
    out = []
    for r in rows:
        if not r["owner_id"] or r["owner_id"].startswith("xl-u") or r.get("placeholder"):
            continue
        same_pid = pid in r["pids"]
        same_name = bool(props_station) and any(identity.clean(s.get("station", "")).lower() == identity.clean(props_station).lower() for s in r["stations"])
        if same_pid or same_name:
            out.append(r)
    return out


def undo_saves(saves, previous):
    """New events that put things back. A saved call or note is re-saved with void="1" (it stays in history, hidden and
    uncounted); an owner card or phone gets its previous payload back. Nothing is deleted."""
    out = []
    for kind, target, payload in saves:
        if kind == "suite_owner_log":
            out.append((kind, target, {**payload, "void": "1"}))
        elif previous.get((kind, target)) is not None:
            out.append((kind, target, previous[(kind, target)]))
        else:
            raise ValueError("This save cannot be undone automatically.")
    return out


def log_payload(entry, **changes):
    payload = {k: entry.get(k, "") for k in LOG_FIELDS}
    payload.update(changes)
    return {k: v for k, v in payload.items() if v != ""}


def change_log(owner, entry, outcome=None, next_date=None):
    """Fix the outcome and/or next date of a saved note: one new version of that note plus the owner card.
    `next_date` is a date, "" to clear it, or None to leave it."""
    if outcome is not None and outcome not in CALL_OUTCOMES:
        raise ValueError("Choose how the call went.")
    changes = {}
    if outcome is not None:
        changes["outcome"] = outcome
    if next_date is not None:
        changes["next_date"] = next_date.isoformat() if next_date else ""
    saves = [("suite_owner_log", entry["id"], log_payload(entry, **changes))]
    card = {}
    if next_date is not None:
        card["next_date"] = changes["next_date"]
    if outcome is not None and outcome != entry.get("outcome"):
        vm = int(owner.get("vm_count") or 0) + (outcome == "Left VM") - (entry.get("outcome") == "Left VM")
        card["vm_count"] = str(max(vm, 0))
    if card:
        saves.append(("suite_owner", owner["id"], card_payload(owner, **card)))
    return saves


# ---------------------------------------------------------------- new station / person (BLUEPRINT_V3.md 5.6)

def next_property_id(props):
    """The lowest existing blank numbered station, otherwise the highest ID + 1. He never types an ID."""
    blank = sorted(int(p) for p, prop in props.items() if not property_has_data(prop))
    if blank:
        return str(blank[0])
    return str(max((int(p) for p in props), default=0) + 1)


def _same_name(a, b):
    squash = lambda s: re.sub(r"\s+", " ", (s or "").strip().lower())
    return bool(squash(a)) and squash(a) == squash(b)


def find_duplicate_people(owners, props, name="", phone=""):
    """[(owner, why, where)] for people who already have this phone number or this name (case and spacing ignored)."""
    key = ten(phone)
    stations = pids_by_owner(props)
    found = []
    for owner in owners.values():
        why = ""
        if key and any(ten(p["number"]) == key for p in owner["phones"]):
            why = "same phone"
        elif _same_name(owner.get("title"), name):
            why = "same name"
        if why:
            where = ", ".join(x for x in (props[stations[owner["id"]][0]].get("station"), props[stations[owner["id"]][0]].get("street")) if x) \
                if owner["id"] in stations else owner.get("station", "")
            found.append((owner, why, where))
    return found


def new_station(props, station="", street="", city="Houston", zip="", owner_name="", phone="", email="", owner_id="", state=""):
    """Everything '+ New' saves, as (kind, target, payload) in order, plus the station's Property ID and the card to open.
    owner_id given -> the station is added to that existing person (no new person)."""
    if not any(x.strip() for x in (station, street, owner_name)):
        raise ValueError("Enter a station, a street or an owner name.")
    pid = next_property_id(props)
    reused = props.get(pid)
    target = reused["id"] if reused else f"prop-{pid}"
    saves, opens = [], f"st:{pid}"
    fields = {"station": station, "street": street, "city": city, "zip": zip, "state": state}
    if reused:
        fields = {**{k: reused.get(k, "") for k in ("county", "parcel", "occupancy", "lot_acres", "building_sf", "fuel_positions",
                                                    "asking_price", "stage", "assigned", "notes", "facility_id")}, **fields}
    owner_ids_here = ""
    if owner_id:
        owner_ids_here, opens = owner_id, owner_id
    elif owner_name.strip():
        oid, owner_saves = new_owner(owner_name, station=station, address="", phone=phone)
        if email.strip():
            owner_saves[0] = ("suite_owner", oid, {**owner_saves[0][2], "email": email.strip()})
        saves += owner_saves
        owner_ids_here, opens = oid, oid
    payload = property_payload({}, pid=pid, owners=owner_ids_here, **fields)
    saves.append(("suite_property", target, payload))
    return saves, pid, opens


# ---------------------------------------------------------------- one row per person (BLUEPRINT_V3.md 7.2, 7.3)

# (key, label, group, editable in the table). Labels in his words, in the order the table and Details show them.
FIELD_CATALOGUE = (      # his Excel order first (Property ID, Name, Business, Store, Role, phones, Email, Mailing address, City ... Assigned), then the rest
    ("pid", "Property ID", "Worked out by the app", False), ("name", "Name", "Person", True),
    ("business", "Business", "Worked out by the app", False), ("store", "Store", "Worked out by the app", False),
    ("role", "Role", "Person", True), ("phone", "Primary phone", "Person", True), ("phone2", "Second phone", "Person", False),
    ("email", "Email", "Person", True), ("address", "Mailing address", "Person", True),
    ("city", "City", "Station", True), ("state", "State", "Station", True), ("zip", "ZIP", "Station", True),
    ("status", "Status", "Person", True), ("last_call", "Last call", "Worked out by the app", False),
    ("next_date", "Next call", "Person", True), ("source", "Lead source", "Person", False), ("assigned", "Assigned to", "Person", True),
    ("other_phones", "More phones", "Person", False), ("next_step", "Next step", "Person", True), ("vm_count", "Voicemails", "Person", True),
    ("nothing", "Nothing", "Worked out by the app", False), ("stage", "Stage", "Person", True),
    ("station", "Station", "Station", True), ("street", "Street", "Station", True),
    ("county", "County", "Station", True),
    ("parcel", "APN / Parcel ID", "Station", True), ("occupancy", "Occupancy", "Station", True),
    ("lot_acres", "Lot size (acres)", "Station", True), ("building_sf", "Building SF", "Station", True),
    ("fuel_positions", "Fuel positions", "Station", True), ("asking_price", "Asking price", "Station", True),
    ("prop_stage", "Opportunity stage", "Station", True), ("prop_assigned", "Assigned to (station)", "Station", True),
    ("station_notes", "Station notes", "Station", True),
    ("calls", "Calls", "Worked out by the app", False), ("last_note", "Last note", "Worked out by the app", False),
    ("last_updated", "Last updated", "Worked out by the app", False),
    ("name_raw", "Contact Name (Excel)", "His own text", False), ("station_raw", "Station Name / Brand (Excel)", "His own text", False),
)
# His own words, exactly as he typed them: in the column picker but not on by default, and always at the end of the Excel download.
ORIGINAL_COLUMNS = ("name_raw", "station_raw")
FIELD_LABELS = {key: label for key, label, _, _ in FIELD_CATALOGUE}
_STATION_FIELDS = (("station", "station"), ("street", "street"), ("city", "city"), ("state", "state"), ("zip", "zip"),
                   ("county", "county"), ("parcel", "parcel"), ("occupancy", "occupancy"), ("lot_acres", "lot_acres"),
                   ("building_sf", "building_sf"), ("fuel_positions", "fuel_positions"), ("asking_price", "asking_price"),
                   ("prop_stage", "stage"), ("prop_assigned", "assigned"), ("station_notes", "notes"))
_PROPERTY_DATA_FIELDS = tuple(f for f in ("station", "street", "city", "state", "zip", "county", "parcel", "occupancy", "lot_acres",
                                          "building_sf", "fuel_positions", "asking_price", "stage", "assigned", "notes"))


def property_has_data(prop):
    """A blank numbered row (only its Property ID) has no data and is hidden from the desk. It stays in the history."""
    return any((prop.get(f) or "").strip() for f in _PROPERTY_DATA_FIELDS) or bool(owner_ids(prop))


def add_months_safe(day, months):
    """Same day N months later; a short month is clamped (Aug 31 + 1 month = Sep 30)."""
    import calendar
    year, month = divmod(day.year * 12 + day.month - 1 + months, 12)
    month += 1
    return day.replace(year=year, month=month, day=min(day.day, calendar.monthrange(year, month)[1]))


def next_label(value, today):
    """Today · Tomorrow · Wed 12/09 · Late 3d, or '' with no date."""
    if not value:
        return ""
    day = date.fromisoformat(value)
    if day < today:
        return f"Late {(today - day).days}d"
    return short_date(value, today)


def station_label(stations, owner=None):
    """'Exxon TallBoys', 'Exxon TallBoys +1', or the owner's own station text when no station is linked."""
    names = [s.get("station") or s.get("street") or f"Station #{s['pid']}" for s in stations]
    if names:
        return names[0] + (f" +{len(names) - 1}" if len(names) > 1 else "")
    return (owner or {}).get("station", "")


def current_next_words(suite, owner):
    """Display only. His next_step words count as current only when no app-logged note is newer than the moment next_step itself
    last changed (the earliest version in the newest run of versions that carry today's value). Old Excel words must not
    look current after a desk save."""
    words = (owner.get("next_step") or "").strip()
    if not words:
        return ""
    versions = suite.history.get(("suite_owner", owner["id"]), [])
    changed = None
    for version in reversed(versions):
        if (version["payload"].get("next_step") or "").strip() != words:
            break
        changed = version["created_at"]
    if changed is None:
        return words
    since = datetime.fromisoformat(changed)
    for entry in owner.get("log", []):
        if entry.get("logged_on") and not entry.get("void"):
            stamp = entry.get("logged_at") or entry.get("saved_at")
            if stamp and datetime.fromisoformat(stamp) > since:
                return ""
    return words


def _last_updated(suite, owner):
    stamps = [e["created_at"] for e in suite.history.get(("suite_owner", owner["id"]), [])]
    stamps += [p["added_at"] for p in owner["phones"]] + [e["saved_at"] for e in owner["log"] if e.get("saved_at")]
    return max(stamps)[:10] if stamps else ""


def _excel_order(owner, suite):
    """His own order: Contact Info row number (the card's id is xl-c<row>), then the cards a note could not be linked to, then cards made in the
    app oldest first. Station-only rows come after, by Property ID."""
    oid = owner["id"]
    m = re.fullmatch(r"xl-c(\d+)", oid)
    if m:
        return (0, int(m.group(1)), "")
    if oid.startswith("xl-u"):
        return (1, 0, oid)
    first = suite.history.get(("suite_owner", oid), [{}])[0].get("created_at", "")
    return (2, 0, first + oid)


def is_placeholder_card(owner):
    """An Excel Contact Info row that holds only a Property ID and a role: no name, phone, email or notes. Not a person."""
    return (owner.get("source") == "Excel workbook" and (owner.get("title") or "").startswith("No name (Excel row")
            and not owner["phones"] and not owner.get("email") and not owner["log"])


def desk_rows(suite, today):
    """One row per person, plus one per station that has data but no owner. The list, the table, search, the filters and
    the Sheet copy all read these rows, so they always agree. Blank numbered stations are left out."""
    import tries as dials
    owners = owners_from(suite)
    props = properties_from(suite)
    by_owner = pids_by_owner(props)
    baselines = dials.baselines_from(suite)
    rows, owned = [], set()
    placeholders = {oid for oid, owner in owners.items() if is_placeholder_card(owner)}
    order = {}
    for oid, owner in owners.items():
        if oid in placeholders or (oid.startswith("xl-u") and not owner["log"]):      # (an unlinked-notes card whose notes were all linked elsewhere)
            continue          # not a person: its station shows under "No owner yet" as "No contact yet" (the events stay)
        stations = [props[p] for p in by_owner.get(oid, [])]
        owned.update(p["pid"] for p in stations)
        row = _row(suite, today, owner, stations, dials.tries_of(owner, baselines.get(oid)), baselines.get(oid), props)
        order[row["key"]] = _excel_order(owner, suite)
        rows.append(row)
    held = {p for oid in placeholders for p in by_owner.get(oid, [])}
    for pid, prop in props.items():
        if pid not in owned and property_has_data(prop):
            row = _row(suite, today, None, [prop], dials.tries_of({"log": []}, None), None, props)
            row["placeholder"] = pid in held
            if row["placeholder"]:
                row["name"] = "No contact yet"
            order[row["key"]] = (3, int(pid) if str(pid).isdecimal() else 10**9, pid)
            rows.append(row)
    rows.sort(key=lambda r: order[r["key"]])        # Hamza's own order, never alphabetical
    link_contacts(rows)
    return rows


CONTACT_STATUSES = ("Gold contact", "Contact soon")      # these colours only ever come from a talk note


def _name_words(name):
    return {w for w in re.findall(r"[a-z]+", (name or "").lower()) if len(w) >= 3}


def link_contacts(rows):
    """Sets row["linked_why"] on every person who was not reached on their own card but was, in effect (owner decision 2026-12-06: someone
    already contacted is never a cold call): the status colour says talked, or the same working number / the same email / the same station
    plus two name words belong to a card that was contacted ("contacted" = reached, or Gold contact / Contact soon). '' for everyone else.
    Worked out once per desk build because it looks across rows."""
    def contacted(r):
        return bool(r["owner_id"]) and (r["tries"]["reached"] or r["status"] in CONTACT_STATUSES)
    by_number, by_email, by_pid = {}, {}, {}
    for r in rows:
        if not contacted(r):
            continue
        for p in (r["owner"] or {}).get("phones", []):
            if p.get("state") in ("Works", "Old", "", None) and ten(p["number"]):
                by_number.setdefault(ten(p["number"]), []).append(r)
        if (r.get("email") or "").strip():
            by_email.setdefault(r["email"].strip().lower(), []).append(r)
        for pid in r["pids"]:
            by_pid.setdefault(pid, []).append(r)
    for r in rows:
        r["linked_why"] = ""
        if not r["owner_id"] or r["tries"]["reached"]:
            continue
        if r["status"] in CONTACT_STATUSES:
            r["linked_why"] = "Colour says talked"
            continue
        others = []
        for p in r["owner"].get("phones", []):
            if p.get("state") in ("Works", "Old", "", None):
                others += by_number.get(ten(p["number"]), [])
        if (r.get("email") or "").strip():
            others += by_email.get(r["email"].strip().lower(), [])
        mine = _name_words(r["name"])
        for pid in r["pids"]:
            others += [o for o in by_pid.get(pid, []) if len(mine & _name_words(o["name"])) >= 2]
        other = next((o for o in others if o["key"] != r["key"]), None)
        if other:
            r["linked_why"] = f"Talked on another card (#{other['pids'][0] if other['pids'] else '?'} {other['name']})"


def _identity_of(owner, first_station, props):
    """Name / Business / Store for one card, from his own text (display only; identity.py). A card a note could not be linked to is shown as
    "Note not linked yet", with the store and business of its Property ID."""
    if owner["id"].startswith("xl-u"):
        prop = (props or {}).get(owner["id"][4:], {})
        who = identity.identity("", "", prop.get("station", ""))
        who.update(name="Note not linked yet", no_name=False)
        return who
    return identity.identity(owner.get("title", ""), owner.get("station", ""), first_station.get("station", ""), imported=owner.get("source") == "Excel workbook")


def _mailing(owner, first_station):
    """The importer copied the station's street into the owner's address. That is not a mailing address: hide it."""
    address = (owner.get("address") or "").strip()
    street = (first_station.get("street") or "").strip().lower()
    return "" if address and street and street in address.lower() else address


def _row(suite, today, owner, stations, info, baseline, props=None):
    first = stations[0] if stations else {}
    row = {"key": owner["id"] if owner else f"st:{stations[0]['pid']}", "owner_id": owner["id"] if owner else "",
           "owner": owner, "stations": stations, "tries": info, "baseline": baseline or {}}
    if owner:
        working = [p for p in owner["phones"] if p.get("state") != "Wrong"]
        row.update(name=owner.get("title", ""), role=owner.get("role", ""), status=owner.get("status", ""),
                   email=owner.get("email", ""), address=_mailing(owner, first),
                   next_date=owner.get("next_date", ""), next_step=owner.get("next_step", ""), next_words=current_next_words(suite, owner),
                   vm_count=owner.get("vm_count", "0"), stage=owner.get("stage", ""), source=owner.get("source", ""),
                   assigned=owner.get("assigned", ""),
                   phone=pretty(working[0]["number"]) if working else "",
                   phone2=pretty(working[1]["number"]) if len(working) > 1 else "",
                   other_phones="; ".join(pretty(p["number"]) for p in working[2:]))
        log = owner["log"]
        who = _identity_of(owner, first, props)
        row.update(name=who["name"], name_raw=owner.get("title", ""), station_raw=owner.get("station", ""), business=who["business"],
                   store=who["store"], no_name=who["no_name"], unlinked_pid=owner["id"][4:] if owner["id"].startswith("xl-u") else "",
                   placeholder=False)
    else:
        row.update(name="No owner yet · " + (first.get("station") or first.get("street") or f"Station #{first['pid']}"),
                   role="", status="", email="", address="", next_date="", next_step="", next_words="", vm_count="", stage="", source="",
                   assigned="", phone="", phone2="", other_phones="")
        log, owner = [], {}
        who = identity.identity("", "", first.get("station", ""))
        row.update(name_raw="", station_raw="", business=who["business"], store=who["store"], no_name=False, unlinked_pid="", placeholder=False)
    for key, source in _STATION_FIELDS:
        row[key] = first.get(source, "") if stations else ""
    if owner and not stations:   # cards made in the app or "Needs linking": show the station text they carry
        row["station"] = owner.get("station", "")
        row["street"] = owner.get("address", "")
    dated = [e for e in log if e.get("logged_on") and e.get("outcome") != "Note only"]
    noted = next((e for e in log if (e.get("notes") or "").strip()), {})
    row.update(pid=", ".join(f"#{s['pid']}" for s in stations), pids=[s["pid"] for s in stations],
               station_label=station_label(stations, owner), station_count=len(stations),
               last_call=max((e["logged_on"] for e in dated), default=""), calls=info["total"], nothing=info["nothing"],
               last_note=(noted.get("notes", "") or "")[:200],
               last_updated=_last_updated(suite, owner) if owner else "",
               next_label=next_label(row["next_date"], today),
               late=bool(row["next_date"]) and date.fromisoformat(row["next_date"]) < today,
               done_today=any(e.get("logged_on") == today.isoformat() and e.get("outcome") != "Note only" for e in log))
    phones = " ".join(digits(p.get("number")) for p in owner.get("phones", []))
    notes = " ".join((e.get("notes") or "") for e in log)
    row["phone_digits"] = phones
    row["search_text"] = " ".join(str(x) for x in (
        row["name"], row["name_raw"], row["station_raw"], row["business"], row["store"], owner.get("company", ""), " ".join(s.get("station", "") for s in stations), row["station"], row["street"],
        row["city"], row["zip"], row["email"], notes, " ".join(s.get("street", "") for s in stations))).lower()
    return row


def search_rows(rows, query):
    """Instant search: text anywhere, phone digits (3 or more), and Property ID (`12` or `#12`, exact)."""
    q = (query or "").strip().lower()
    if not q:
        return list(rows)
    digits_only = digits(q)
    pid = q.lstrip("#").strip()
    found = []
    for row in rows:
        if q in row["search_text"] or (len(digits_only) >= 3 and digits_only in row["phone_digits"]) \
                or (pid.isdecimal() and pid in row["pids"]):
            found.append(row)
    return found


# ---------------------------------------------------------------- Calling Board sheet

BOARD_HEADERS = ["Owner", "Station", "Status", "Stage", "Best number", "Other numbers", "VMs", "Next step", "Next date",
                 "Last outcome", "Last note", "Updated"]


def board_rows(owners, today):
    rows = []
    for owner in sorted(owners.values(), key=lambda o: (o.get("next_date") or "9999", o.get("title", "").lower())):
        working = [p["number"] for p in owner["phones"] if p.get("state") != "Wrong"]
        last = owner["log"][0] if owner["log"] else {}
        late = bool(owner.get("next_date")) and date.fromisoformat(owner["next_date"]) < today and owner.get("status") not in INACTIVE
        rows.append({"values": [owner.get("title", ""), owner.get("station", ""), owner.get("status", ""), owner.get("stage", ""),
                                pretty(working[0]) if working else "", "; ".join(pretty(n) for n in working[1:]),
                                int(owner.get("vm_count") or 0), owner.get("next_step", ""), us_date(owner.get("next_date", "")),
                                last.get("outcome", ""), (last.get("notes", "") or "")[:300], today.isoformat()],
                     "status": owner.get("status", ""), "late": late})
    return rows


# ---------------------------------------------------------------- Sheet copy tabs (BLUEPRINT_V3.md 7.7)

STATIONS_HEADERS = ["Property ID", "Station", "Street", "City", "State", "Zip", "County", "Owner", "Status", "Stage", "Best number",
                    "Next call", "Last call", "Tries", "VMs", "Nothing", "Asking price", "Notes"]
PEOPLE_HEADERS = ["Person", "Role", "Status", "Stage", "Station #", "Station", "Best number", "Other numbers", "Email", "Next step",
                  "Next call", "Last call", "Tries", "VMs", "Nothing", "Updated"]
NOTES_HEADERS = ["Date", "Station #", "Person", "Outcome", "Type", "Note", "Next call"]
SHEET_COPY_TABS = ("Stations", "People", "Notes")


def sheet_copy_tabs(suite, today):
    """What the Stations, People and Notes tabs hold: {tab: (headers, rows)}, each row {"values", "status", "late"}.
    Built from the same desk rows as the list on screen, so the Sheet copy and the app always agree. Blank numbered
    stations are left out, as on the desk. Dates are MM/DD/YYYY like the Calling Board, numbers the way he dials them."""
    rows = desk_rows(suite, today)
    owners = owners_from(suite)
    props = properties_from(suite)
    by_key = {r["key"]: r for r in rows}
    stations, people = [], []
    for pid, prop in sorted(props.items(), key=lambda kv: int(kv[0]) if str(kv[0]).isdecimal() else 0):
        if not property_has_data(prop):
            continue
        mine = [owners[o] for o in owner_ids(prop) if o in owners]
        row = by_key.get(mine[0]["id"]) if mine else by_key.get(f"st:{pid}")
        row = row or {}
        stations.append({"values": [pid, prop.get("station", ""), prop.get("street", ""), prop.get("city", ""), prop.get("state", ""),
                                    prop.get("zip", ""), prop.get("county", ""), ", ".join(o.get("title", "") for o in mine),
                                    row.get("status", ""), prop.get("stage", ""), row.get("phone", ""), us_date(row.get("next_date", "")),
                                    us_date(row.get("last_call", "")), row.get("calls", "") if mine else "", int(row.get("vm_count") or 0) if mine else "", row.get("nothing", "") if mine else "", prop.get("asking_price", ""),
                                    prop.get("notes", "")],
                         "status": row.get("status", ""), "late": bool(row.get("late"))})
    for row in rows:
        if not row["owner_id"]:
            continue
        people.append({"values": [row["name"], row["role"], row["status"], row["stage"], ", ".join(row["pids"]), row["station_label"],
                                  row["phone"], "; ".join(x for x in (row["phone2"], row["other_phones"]) if x), row["email"],
                                  row["next_step"], us_date(row["next_date"]), us_date(row["last_call"]), row["calls"],
                                  int(row["vm_count"] or 0), row["nothing"], row["last_updated"]],
                       "status": row["status"], "late": row["late"]})
    notes = []
    for owner in owners.values():
        for entry in owner["log"]:
            notes.append(({"values": [us_date(entry.get("logged_on", "")), entry.get("pid", ""), owner.get("title", ""),
                                      shown_outcome(entry), entry.get("channel", "") or "Call", (entry.get("notes", "") or "")[:1000],
                                      us_date(entry.get("next_date", ""))],
                           "status": owner.get("status", ""), "late": False}, entry.get("logged_on", ""), entry.get("saved_at", "")))
    notes.sort(key=lambda n: (n[1], n[2]), reverse=True)    # newest first
    return {"Stations": (STATIONS_HEADERS, stations), "People": (PEOPLE_HEADERS, people), "Notes": (NOTES_HEADERS, [n[0] for n in notes])}


def unlinked_leads(history, links):
    """Saved leads with no site linked to a desk station (5C.4), in a steady order. A second run of 'Add my saved leads' lists nothing."""
    import research
    linked = set(links)
    return sorted(t for t, payload in history.items()
                  if not any(research.site_key(s) in linked for s in lead_sites(payload)))


# ---------------------------------------------------------------- save and next (BLUEPRINT_V3.md 5.4)

def save_note(owner, text, today, now, stations=(), shared=()):
    """What 'Save and next' saves, as (saves, reading). He typed `text` the way he writes it in Excel; shorthand.py reads it.
    stations: this person's stations (the note names the station when there is exactly one).
    shared: other desk rows that share this call's number; each gets a 'Called via' note so nobody is called twice."""
    import shorthand
    text = (text or "").strip()
    if not text:
        raise ValueError("Type what happened first.")
    reading = shorthand.read_note(text, owner, today)
    working = [p for p in owner["phones"] if p.get("state") != "Wrong"]
    number = ""
    if reading.number_index and 1 <= reading.number_index <= len(working):
        number = working[reading.number_index - 1]["number"]
    elif working and (reading.is_try or reading.mark_wrong):
        number = working[0]["number"]
    pid = stations[0]["pid"] if len(stations) == 1 else ""
    saves = log_call(owner, reading.outcome, text, "", reading.next_date, number, today, reading.stage, now, pid=pid,
                     channel=reading.channel, vm_count=reading.vm_count, status=reading.status)
    if reading.is_try:
        for other in shared:
            if not other.get("owner_id"):
                continue
            via = ", ".join("#" + p for p in stations_pids(stations)) or owner.get("title", "")
            saves.append(("suite_owner_log", new_id("log-"), {"owner": other["owner_id"], "outcome": "Note only", "logged_on": today.isoformat(),
                                                              "logged_at": now.isoformat(), "notes": f"Called via {via} (same phone number)"}))
    return saves, reading


def stations_pids(stations):
    return [s["pid"] for s in stations]


# ---------------------------------------------------------------- table view edits (BLUEPRINT_V3.md 5.5)

_PERSON_CELLS = {"name": "Owner", "status": "Status", "stage": "Stage", "email": "Email", "next_step": "Next step",
                 "next_date": "Next date", "vm_count": "VMs", "phone": "Phone"}
_PERSON_DIRECT = {"role": "role", "address": "address", "assigned": "assigned"}
_STATION_CELLS = {key: field for key, field in (("station", "station"), ("street", "street"), ("city", "city"), ("state", "state"),
                                                 ("zip", "zip"), ("county", "county"), ("parcel", "parcel"), ("occupancy", "occupancy"),
                                                 ("lot_acres", "lot_acres"), ("building_sf", "building_sf"),
                                                 ("fuel_positions", "fuel_positions"), ("asking_price", "asking_price"),
                                                 ("prop_stage", "stage"), ("prop_assigned", "assigned"), ("station_notes", "notes"))}
_LABEL_TO_KEY = {}


def all_notes_text(owner):
    """Every note of a person, newest first: "Dec 5: Left VM, what he wrote → next: words | Before Dec 2026: ..." (display only)."""
    parts = []
    log = (owner or {}).get("log", [])
    year = max((e["logged_on"][:4] for e in log if e.get("logged_on")), default="")
    for e in log:
        day = e.get("logged_on", "")
        when = ("Before Dec 2026" if not day else f"{date.fromisoformat(day):%b} {int(day[8:10])}" + ("" if day[:4] == year else f" {day[:4]}"))
        text = f"{when}: {shown_outcome(e)}"
        if (e.get("notes") or "").strip():
            text += f", {e['notes'].strip()}"
        if (e.get("next_step") or "").strip():
            text += f" → next: {e['next_step'].strip()}"
        parts.append(text)
    return " | ".join(parts)


def table_xlsx(headers, rows, colors=()):
    """The Table as an Excel file: exactly these headers and rows. colors[i] = (background, text) for the first cell of row i."""
    import io
    import openpyxl
    from openpyxl.styles import Font, PatternFill
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = "Hamza data"
    sheet.append(list(headers))
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    for i, row in enumerate(rows):
        sheet.append([("" if v is None else v) for v in row])
        if i < len(colors) and colors[i] and row:
            bg, fg = (c.lstrip("#").upper() for c in colors[i])
            first = sheet.cell(row=i + 2, column=1)
            first.fill = PatternFill("solid", fgColor=bg)
            first.font = Font(color=fg)
    sheet.freeze_panes = "A2"
    for col, head in enumerate(headers, 1):
        sheet.column_dimensions[openpyxl.utils.get_column_letter(col)].width = min(60, max(12, len(str(head)) + 4))
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def table_edits(rows, edited):
    """Table view: rows = the desk rows shown, edited = Streamlit's {row index: {column label: value}} using FIELD_LABELS.
    Returns (saves, problems). One person card event per edited person, one station event per edited station.
    Any problem and the caller saves nothing."""
    from suite_model import STAGES
    if not _LABEL_TO_KEY:
        _LABEL_TO_KEY.update({label: key for key, label in FIELD_LABELS.items()})
    saves, problems = [], []
    for index, cells in sorted(edited.items()):
        row = rows[int(index)]
        owner, person, direct, station = row.get("owner") or None, {}, {}, {}
        for label, value in cells.items():
            key = _LABEL_TO_KEY.get(label)
            if key in _PERSON_CELLS:
                person[_PERSON_CELLS[key]] = value
            elif key in _PERSON_DIRECT:
                direct[_PERSON_DIRECT[key]] = "" if value is None else str(value).strip()
            elif key in _STATION_CELLS:
                station[_STATION_CELLS[key]] = "" if value is None else str(value).strip()
        if (person or direct) and not owner:
            problems.append(f"{row['name']}: add an owner before changing person details.")
        elif owner:
            new, bad = owner_table_edits([owner], {0: person}) if person else ([], [])
            problems += bad
            merged = False
            for n, (kind, target, payload) in enumerate(new):
                if kind == "suite_owner" and direct:
                    new[n] = (kind, target, {**payload, **{k: v for k, v in direct.items() if v}})
                    for k, v in direct.items():
                        if not v:
                            new[n][2].pop(k, None)
                    merged = True
            if direct and not merged:
                payload = card_payload(owner, **direct)
                new.append(("suite_owner", owner["id"], payload))
            saves += new
        if station:
            if not row["stations"]:
                problems.append(f"{row['name']}: this person has no station yet.")
                continue
            if station.get("stage") and station["stage"] not in STAGES:
                problems.append(f"{row['name']}: {station['stage']!r} is not a station stage.")
                continue
            prop = row["stations"][0]
            saves.append(("suite_property", prop["id"], property_payload(prop, **station)))
    return saves, problems
