"""Daily call lists (BLUEPRINT_V3.md section 5A). Pure functions: rows in, an ordered list out. No Streamlit, no network.

Replaces the lists he used to ask ChatGPT for. His rules are the defaults: count every dial, leave out anyone reached,
Check DB, wrong numbers, do-not-call and blocked, fewest tries first, higher Property ID on a tie, one call per phone number.
"""
import csv
import io
import re
from datetime import date, datetime, timedelta

import owner_desk as desk
from suite_model import LIST_ORDERS

DEFAULT_PREFS = {"daily": 50, "tries_cap": 7, "rest_days": 30, "spacing_days": 2, "order": "Best chance"}
GROUPS = ("No owner yet", "Do not call", "Wrong number", "Needs research", "Follow-up", "Resting", "Cold call", "Reached, no date")
BAND_RANK = {"High": 0, "Medium": 1, "Low": 2}
CSV_COLUMNS = ["Done", "Priority", "Property ID", "Street", "Owner", "Phone", "Total tries", "Last tried", "Notes"]
COLD_ALL = "Cold calls (all)"
SHOW_CHOICES = ("Today's calls", "Follow-ups", "Cold calls", COLD_ALL, "Needs research (Check DB)", "Resting", "All",
                "No owner yet", "Has a deal")


# ---------------------------------------------------------------- settings (5A.5)

def prefs_from(suite):
    saved = suite.by("listprefs").get("call-list", {})
    prefs = dict(DEFAULT_PREFS)
    for key in ("daily", "tries_cap", "rest_days", "spacing_days"):
        if str(saved.get(key, "")).isdecimal():
            prefs[key] = int(saved[key])
    if saved.get("order") in LIST_ORDERS:
        prefs["order"] = saved["order"]
    return prefs


def prefs_save(prefs):
    """One event: ("suite_listprefs", "call-list", payload). Plain whole numbers; the order is one of the three choices."""
    merged = {**DEFAULT_PREFS, **prefs}
    for key in ("daily", "tries_cap", "rest_days", "spacing_days"):
        if int(merged[key]) < 1:
            raise ValueError("Use whole numbers of 1 or more.")
    if merged["order"] not in LIST_ORDERS:
        raise ValueError("Choose one of the three orders.")
    return ("suite_listprefs", "call-list", {k: str(merged[k]) for k in DEFAULT_PREFS})


# ---------------------------------------------------------------- the groups (5A.1)

def working_numbers(row):
    """Numbers that can be dialled: Works first, then Old. Wrong ones never."""
    phones = (row.get("owner") or {}).get("phones", [])
    return [p["number"] for p in phones if p.get("state") in ("Works", "Old", "", None)]


def best_ten(row):
    numbers = working_numbers(row)
    return desk.ten(numbers[0]) if numbers else ""


def _last_try_day(info):
    text = info.get("last_tried", "")
    return date.fromisoformat(text[:10]) if text else None


def group_of(row, today, prefs):
    """Exactly one group, checked in the order of 5A.1."""
    info = row["tries"]
    flags = info.get("flags", [])
    if not row["owner_id"]:
        return "No owner yet"
    if row["status"] == "Don't call again" or "dnc_hint" in flags:
        return "Do not call"
    if row["status"] == "Wrong number" or not working_numbers(row):
        return "Wrong number"
    if row["status"] == "Check database" or info.get("check_db"):
        return "Needs research"
    if info["reached"] or row.get("linked_why"):        # talked, on this card or (by status colour / a shared number or email) on another
        return "Follow-up" if row["next_date"] else "Reached, no date"
    last = _last_try_day(info)
    if info["total"] >= prefs["tries_cap"] and last and (today - last).days < prefs["rest_days"]:
        return "Resting"
    return "Cold call"


def is_follow_up_due(row, group, today):
    return group == "Follow-up" and date.fromisoformat(row["next_date"]) <= today


def cold_call_ready(row, today, prefs):
    """A cold call that may be dialled today: his typed date (if any) has come, and spacing days have passed."""
    if row["next_date"] and date.fromisoformat(row["next_date"]) > today:
        return False
    last = _last_try_day(row["tries"])
    return last is None or (today - last).days >= max(prefs["spacing_days"], 1)


def move_to_cold(row, today):
    """What "Move to cold calls" changes. Someone already reached never counts as a cold call again (his rule), so if they have no next date
    they also get today's date: they come up today as a follow-up instead of sitting in "Reached, no date"."""
    changes = {"status": "Cold call"}
    if (row["tries"]["reached"] or row.get("linked_why")) and not row["next_date"]:
        changes["next_date"] = today.isoformat()
    return changes


def cold_reason(row, group, today, prefs):
    """Why a person in "Cold calls (all)" is not on today's list: '' when they are ready to dial today."""
    if group == "Cold call":
        if cold_call_ready(row, today, prefs):
            return ""
        days = []
        if row["next_date"]:
            days.append(date.fromisoformat(row["next_date"]))
        last = _last_try_day(row["tries"])
        if last:
            days.append(last + timedelta(days=max(prefs["spacing_days"], 1)))
        return f"Next try {desk.us_date(max(days).isoformat())}"
    if group == "Follow-up":
        return f"Follow-up {desk.us_date(row['next_date'])}"
    if group == "Reached, no date":
        return "Reached: change status?"
    if group == "Resting":
        return "Resting"
    if group == "Needs research":
        return "Flagged check DB in notes"
    if group == "Do not call":
        return "Do-not-call hint"
    return "No working number" if not working_numbers(row) else "Marked wrong number"


def cold_all(rows, today, prefs, bands=None, groups=None):
    """[(row, reason)]: exactly the people whose status is Cold call (the one colour), nobody else. Ready people first, then by reason,
    then in call order."""
    bands = bands or {}
    groups = groups or classify_all(rows, today, prefs)
    out = []
    for r in rows:
        if not r["owner_id"] or r["status"] != "Cold call":
            continue
        out.append((r, cold_reason(r, groups[r["key"]], today, prefs)))
    out.sort(key=lambda it: (it[1] != "", it[1], _order_key(it[0], prefs["order"], bands)))
    return out


def add_chosen(rows, suite, today, now, prefs, keys, bands=None):
    """"Add N to today's calls": one new version of today's list with these people on the end. Only people who can be listed as a
    cold call or follow-up, none already there, one per phone number. Returns (event, added, skipped)."""
    records = daylist_records(suite, today)
    if not records:
        raise ValueError("Build today's list first.")
    target, payload = records[-1]
    have = payload.get("owners", "").split()
    groups = classify_all(rows, today, prefs)
    by_key = {r["key"]: r for r in rows}
    seen = {best_ten(by_key[k]) for k in have if k in by_key and best_ten(by_key[k])}
    added = []
    for key in keys:
        row = by_key.get(key)
        if row is None or key in have or key in added or groups[key] not in ("Cold call", "Follow-up"):
            continue
        phone = best_ten(row)
        if phone and phone in seen:
            continue
        if phone:
            seen.add(phone)
        added.append(key)
    out = have + added
    return ("suite_daylist", target, {"owners": " ".join(out), "size": str(len(out)), "built_at": now.isoformat()}), len(added), len(set(keys)) - len(added)


# ---------------------------------------------------------------- flags (5A.4)

def row_flags(row, rows_by_phone=None):
    """Small tags for the row and the card. Never acted on silently, except where 5A.1 says so."""
    info, flags, out = row["tries"], row["tries"].get("flags", []), []
    if info.get("uncertain"):
        out.append("Count uncertain")
    shared = [f.split(":", 1)[1] for f in flags if f.startswith("shared:")]
    if shared:
        out.append("Shared number: also " + ", ".join("#" + p for p in shared[0].split(",")))
    if "wrong_hint" in flags:
        out.append("Notes mention wrong number / not in service")
    if "dnc_hint" in flags:
        out.append("Notes mention blocked / do not call")
    if row.get("linked_why"):
        out.append(row["linked_why"])
    return out


def clear_hint(suite, owner_id, hint):
    """He decided the hint is wrong ('check_db' or 'dnc_hint'). One NEW version of his tally record without it."""
    target = f"base-{owner_id}"
    record = suite.by("baseline").get(target)
    if record is None:
        raise ValueError("There is no tally to change for this person.")
    payload = dict(record)
    if hint == "check_db":
        payload.pop("check_db", None)
    elif hint in ("dnc_hint", "wrong_hint"):
        payload["flags"] = " ".join(f for f in payload.get("flags", "").split() if f != hint)
        if not payload["flags"]:
            payload.pop("flags")
    else:
        raise ValueError("Unknown hint.")
    return ("suite_baseline", target, payload)


# ---------------------------------------------------------------- order (5A.2)

def _pid_high(row):
    pids = [int(p) for p in row["pids"] if str(p).isdecimal()]
    return max(pids) if pids else 0


def _order_key(row, order, bands):
    info = row["tries"]
    last = info["last_tried"] or "0000"                       # never or before the app: the oldest of all
    chance = bands.get(row["key"], "Medium")
    # The desk passes each person's sell-chance score (owner decision 2026-12-06: "rank by score", highest first); a band name still works.
    band = -chance if isinstance(chance, (int, float)) else BAND_RANK.get(chance, 1)
    if order == "Longest since last try":
        return (last, info["total"], -_pid_high(row), row["key"])
    if order == "Fewest tries":
        return (info["total"], -_pid_high(row), last, row["key"])
    return (band, info["total"], -_pid_high(row), last, row["key"])


def classify_all(rows, today, prefs):
    return {row["key"]: group_of(row, today, prefs) for row in rows}


def eligible(rows, today, prefs, bands=None, groups=None):
    """(follow-ups due, cold calls) in call order, one per phone number.
    `also` maps the kept row's key to the other rows that share its number, so every station stays attached."""
    bands = bands or {}
    groups = groups or classify_all(rows, today, prefs)
    due = sorted((r for r in rows if is_follow_up_due(r, groups[r["key"]], today)), key=lambda r: (r["next_date"], r["name"].lower(), r["key"]))
    cold = sorted((r for r in rows if groups[r["key"]] == "Cold call" and cold_call_ready(r, today, prefs)),
                  key=lambda r: _order_key(r, prefs["order"], bands))
    due_keys = {r["key"] for r in due}
    kept_due, kept_cold, seen = [], [], set()
    for row in due + cold:
        phone = best_ten(row)
        if phone and phone in seen:
            continue                                            # same number: listed once; the other stays attached via sharing()
        if phone:
            seen.add(phone)
        (kept_due if row["key"] in due_keys else kept_cold).append(row)
    return kept_due, kept_cold, sharing(rows)


def sharing(rows):
    """{row key: [other rows that have one of the same working numbers]}. Symmetric, so every station stays attached."""
    by_number = {}
    for row in rows:
        for number in working_numbers(row):
            by_number.setdefault(desk.ten(number), {})[row["key"]] = row
    out = {}
    for bucket in by_number.values():
        if len(bucket) > 1:
            for key in bucket:
                out.setdefault(key, {}).update({k: r for k, r in bucket.items() if k != key})
    return {key: list(others.values()) for key, others in out.items()}


def also_text(row, also):
    others = [p for r in also.get(row["key"], []) for p in r["pids"]]
    return "also " + ", ".join("#" + p for p in sorted(set(others), key=lambda p: int(p) if p.isdecimal() else 0)) if others else ""


# ---------------------------------------------------------------- today's frozen list (5A.3)

def daylist_records(suite, today):
    """[(target, payload)] for today, oldest first. 'YYYY-MM-DD' is the first build, '#2', '#3'... are rebuilds."""
    day = today.isoformat()
    items = [(t, p) for t, p in suite.by("daylist").items() if t == day or t.startswith(day + "#")]
    return sorted(items, key=lambda it: int(it[0].split("#")[1]) if "#" in it[0] else 1)


def current_daylist(suite, today):
    """The newest list for today as an ordered list of row keys, or None when none has been built yet."""
    records = daylist_records(suite, today)
    return records[-1][1].get("owners", "").split() if records else None


def build_daylist(rows, today, now, prefs, bands=None, suite=None, rebuild=False):
    """The event that freezes today's list: every follow-up that is due first, then the best `daily` cold calls on top of them
    (owner decision 2026-12-06: "50 cold + follow-ups", so a busy follow-up day never shrinks the cold calls)."""
    due, cold, _ = eligible(rows, today, prefs, bands)
    keys = [r["key"] for r in due]                                # every follow-up that is due, however many
    keys += [r["key"] for r in cold][:prefs["daily"]]
    target = today.isoformat()
    if rebuild and suite is not None:
        target += f"#{len(daylist_records(suite, today)) + 1}"
    return ("suite_daylist", target, {"owners": " ".join(keys), "size": str(len(keys)), "built_at": now.isoformat()})


def add_more(rows, suite, today, now, prefs, bands=None, count=10):
    """'Add 10 more': one new version of today's list with the next eligible cold calls on the end."""
    records = daylist_records(suite, today)
    if not records:
        raise ValueError("Build today's list first.")
    target, payload = records[-1]
    have = payload.get("owners", "").split()
    due, cold, _ = eligible(rows, today, prefs, bands)
    extra = [r["key"] for r in due + cold if r["key"] not in have][:count]
    keys = have + extra
    return ("suite_daylist", target, {"owners": " ".join(keys), "size": str(len(keys)), "built_at": now.isoformat()}), len(extra)


def todays_calls(rows, frozen, today, prefs, bands=None):
    """Today's list as the screen shows it: new follow-ups on top, the frozen order, people done today at the bottom (greyed).
    Returns (rows in order, also-map). A frozen person who is no longer on the desk (or no longer callable) is dropped."""
    by_key = {r["key"]: r for r in rows}
    groups = classify_all(rows, today, prefs)
    due, _, also = eligible(rows, today, prefs, bands, groups)
    frozen = list(frozen or [])
    new_due = [r for r in due if r["key"] not in frozen]
    listed = []
    for key in frozen:
        row = by_key.get(key)
        if row is None:
            continue
        if row["done_today"] or groups[key] in ("Cold call", "Follow-up"):
            listed.append(row)       # still on the list; ✓ rows stay even if the call moved them to another group
    open_rows = [r for r in new_due + listed if not r["done_today"]]
    done_rows = [r for r in listed if r["done_today"]]
    return open_rows + done_rows, also


def progress(rows, listed, today):
    """Numbers for the progress line, from the day list and the calls logged today."""
    tries = talks = 0
    for row in rows:
        for entry in (row.get("owner") or {}).get("log", []):
            if entry.get("logged_on") == today.isoformat() and entry.get("outcome") in desk.CALL_OUTCOME_SET:
                tries += 1
                talks += entry.get("outcome") == "Talked"
    return {"done": sum(r["done_today"] for r in listed), "size": len(listed), "tries": tries, "talks": talks}


# ---------------------------------------------------------------- the Show menu (5.2)

def show_rows(rows, show, today, prefs, frozen=None, bands=None, deal_owner_ids=(), statuses=()):
    if show != "No owner yet":
        rows = [r for r in rows if not r.get("placeholder")]      # a Contact Info row with only an ID and a role is not a person: only under No owner yet
    groups = classify_all(rows, today, prefs)
    if show == "Today's calls":
        return todays_calls(rows, frozen, today, prefs, bands)[0]
    if show == "Follow-ups":
        return [r for r in rows if groups[r["key"]] in ("Follow-up", "Reached, no date")]
    if show == "Cold calls":
        return [r for r in rows if groups[r["key"]] == "Cold call"]
    if show == COLD_ALL:
        return [r for r, _ in cold_all(rows, today, prefs, bands, groups)]
    if show == "Needs research (Check DB)":
        return [r for r in rows if groups[r["key"]] == "Needs research"]
    if show == "Resting":
        return [r for r in rows if groups[r["key"]] == "Resting"]
    if show == "No owner yet":
        return [r for r in rows if not r["owner_id"]]
    if show == "Has a deal":
        return [r for r in rows if r["owner_id"] in set(deal_owner_ids)]
    if show in desk.STATUS_COLORS:
        return [r for r in rows if r["status"] == show]
    return list(rows)


# ---------------------------------------------------------------- the Filter popover (his Excel filters)

NO_OWNER = "No owner yet"
TRIES_ANY_MAX = 99
FILTER_TOGGLES = (("has_next", "Has a next step"), ("has_notes", "Has notes"), ("has_email", "Has an email"), ("has_phone2", "Has a second phone"))


def row_has(row, which):
    if which == "has_next":
        return bool((row.get("next_step") or "").strip() or row.get("next_date"))
    if which == "has_notes":
        return any((e.get("notes") or "").strip() for e in (row.get("owner") or {}).get("log", []))
    if which == "has_email":
        return bool((row.get("email") or "").strip())
    return bool((row.get("phone2") or "").strip())


def filter_active(f):
    return bool(f and (f.get("statuses") or f.get("cities") or f.get("tries_min", 0) > 0 or f.get("tries_max", TRIES_ANY_MAX) < TRIES_ANY_MAX
                       or any(f.get(k) for k, _ in FILTER_TOGGLES)))


def filter_rows(rows, f):
    """Keeps the rows that match every part of the filter (display only). statuses and cities are "any of"; the toggles are "and"."""
    if not filter_active(f):
        return list(rows)
    statuses, cities = set(f.get("statuses") or ()), set(f.get("cities") or ())
    lo, hi = f.get("tries_min", 0), f.get("tries_max", TRIES_ANY_MAX)
    out = []
    for r in rows:
        if statuses and (NO_OWNER if not r["owner_id"] else r["status"]) not in statuses:
            continue
        if cities and (r.get("city") or "") not in cities:
            continue
        if not lo <= int(r.get("calls") or 0) <= hi:
            continue
        if any(f.get(k) and not row_has(r, k) for k, _ in FILTER_TOGGLES):
            continue
        out.append(r)
    return out


def filter_summary(f, rows):
    """'Filtered: Gold contact, Contact soon · Houston · 23 people' (empty when nothing is set)."""
    if not filter_active(f):
        return ""
    parts = []
    if f.get("statuses"):
        parts.append(", ".join(f["statuses"]))
    if f.get("cities"):
        parts.append(", ".join(f["cities"]))
    lo, hi = f.get("tries_min", 0), f.get("tries_max", TRIES_ANY_MAX)
    if lo > 0 or hi < TRIES_ANY_MAX:
        parts.append(f"{lo}-{hi} tries" if hi < TRIES_ANY_MAX else f"{lo}+ tries")
    parts += [label.lower() for k, label in FILTER_TOGGLES if f.get(k)]
    people = sum(1 for r in rows if r["owner_id"])
    none = len(rows) - people
    parts.append(f"{people} {'person' if people == 1 else 'people'}" + (f" + {none} with no owner" if none else ""))
    return "Filtered: " + " · ".join(parts)


def follow_up_label(row, group):
    return "needs a date" if group == "Reached, no date" else ""


# ---------------------------------------------------------------- take it with him (5A.6)

def csv_text(listed, also, today):
    """His format, nothing else: Done, Priority, Property ID, Street, Owner, Phone, Total tries, Last tried, Notes."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\r\n")
    writer.writerow(CSV_COLUMNS)
    import tries as dials
    for n, row in enumerate(listed, 1):
        pids = list(row["pids"]) + [p for r in also.get(row["key"], []) for p in r["pids"]]
        notes = "; ".join(x for x in [*row_flags(row), (row["last_note"] or "")] if x)
        numbers = working_numbers(row)
        writer.writerow(["✓" if row["done_today"] else "", n, ", ".join(dict.fromkeys(pids)), row["street"], row["name"],
                         desk.pretty(numbers[0]) if numbers else "", dials.tries_label(row["tries"]),
                         dials.last_tried_text(row["tries"], today), notes])
    return out.getvalue()


# ---------------------------------------------------------------- what the card suggests (5A.7)

def card_hints(row, today):
    """Small suggestions for the card: {'numbers': working numbers with the better one first, 'hints': [text]}. Hints, never rules."""
    info = row["tries"]
    numbers = working_numbers(row)
    hints = []
    first = desk.ten(numbers[0]) if numbers else ""
    nothings = max(info["nothing_by_number"].get(first, 0), info.get("nothing_base", 0)) if first else 0
    if nothings >= 3:      # a hint only, never a status change: this number may not ring at all
        better = next((n for n in numbers[1:] if info["nothing_by_number"].get(desk.ten(n), 0) < 3), None)
        if better:
            numbers = [better] + [n for n in numbers if n != better]
        hints.append(f"Nothing {nothings} times — this number may not ring. Try the other number or check it." if len(numbers) > 1
                     else f"Nothing {nothings} times — this number may not ring. Check it.")
    elif len(numbers) > 1 and not info["reached"]:
        if info["by_number"].get(first, 0) >= 3:
            better = next((n for n in numbers[1:] if info["by_number"].get(desk.ten(n), 0) < info["by_number"].get(first, 0)), None)
            if better:
                numbers = [better] + [n for n in numbers if n != better]
                hints.append(f"Try {desk.pretty(better)} next. {desk.pretty(numbers[1])} did not answer 3 times.")
    stamps = [s for s in info.get("last_dates", [])[:3] if "T" in s]
    if len(stamps) == 3 and not info["reached"]:
        hours = [datetime.fromisoformat(s).hour for s in stamps]
        if all(h < 12 for h in hours):
            hints.append("Last 3 tries were mornings. Try after 3 pm.")
        elif all(h >= 15 for h in hours):
            hints.append("Last 3 tries were late afternoon. Try the morning.")
    return {"numbers": numbers, "hints": hints}
