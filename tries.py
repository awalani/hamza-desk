"""Dial attempts ("tries"): the number that drives the call list. BLUEPRINT_V3.md section 7.8. Pure functions.

Total tries = his Excel tally (a `suite_baseline` record, if loaded) + one for every app-logged entry with a try
outcome that carries a `logged_on` date. Imported notes have no `logged_on` and are already inside the tally,
so nothing is ever counted twice.
"""
import re
from datetime import date, datetime

from shorthand import TRY_OUTCOMES

NUMBER_FIELDS = ("tries", "vm", "no_answer", "vm_full", "no_vm", "reached", "check_db", "uncertain")
REACHED_OUTCOMES = ("Talked",)   # any channel: a talk or a meeting


def _ten(number):
    d = re.sub(r"\D", "", number or "")
    return d[-10:] if len(d) >= 10 else d


def baselines_from(suite):
    """{owner_id: {tries, vm, ..., flags (list), excel_outcome}} from the latest suite_baseline record of each owner."""
    out = {}
    for payload in suite.by("baseline").values():
        owner = payload.get("owner")
        if not owner:
            continue
        item = {k: int(payload.get(k) or 0) for k in NUMBER_FIELDS}
        item["flags"] = [f for f in payload.get("flags", "").split() if f]
        item["excel_outcome"] = payload.get("excel_outcome", "")
        out[owner] = item
    return out


def _when(entry):
    """A sortable moment for a log entry: its exact time if known, else its day, else ''."""
    return entry.get("logged_at") or entry.get("logged_on") or ""


def tries_of(owner, baseline=None):
    """Everything the desk and the list need to know about one person's dials.

    total        exact tries (Excel tally + app-logged)
    vm, vm_full, no_vm, no_answer, other   the same split, for the "6 tries · 4 VM · 1 VM full" line
    reached      he has reached this person (Excel "contact" or an app-logged talk)
    last_tried   ISO text of the newest app-logged try, or ""
    before_app   True when all we know is the Excel tally (no dates)
    uncertain    his tally had parts we could not count ("try again", "3+")
    by_number    {10-digit number: tries} from app logs only
    last_dates   newest-first logged_at / logged_on of app-logged tries
    flags        flags from the tally record (wrong_hint, dnc_hint, shared:...)
    """
    base = baseline or {}
    out = {"total": base.get("tries", 0), "vm": base.get("vm", 0), "vm_full": base.get("vm_full", 0),
           "no_vm": base.get("no_vm", 0), "no_answer": base.get("no_answer", 0), "other": 0,
           "reached": bool(base.get("reached")), "uncertain": bool(base.get("uncertain")), "check_db": bool(base.get("check_db")),
           "flags": list(base.get("flags", [])), "by_number": {}, "app_tries": 0}
    stamps = []
    for entry in owner.get("log", []):
        if entry.get("void") or not entry.get("logged_on"):
            continue                                   # undone, or imported (already in the tally)
        outcome = entry.get("outcome")
        if outcome in REACHED_OUTCOMES:
            out["reached"] = True
        if outcome not in TRY_OUTCOMES:
            continue
        out["total"] += 1
        out["app_tries"] += 1
        key = {"Left VM": "vm", "VM full": "vm_full", "No voicemail": "no_vm", "No answer": "no_answer"}.get(outcome, "other")
        out[key] += 1
        if entry.get("number"):
            number = _ten(entry["number"])
            out["by_number"][number] = out["by_number"].get(number, 0) + 1
        stamps.append(_when(entry))
    stamps.sort(reverse=True)
    out["last_dates"] = stamps
    out["last_tried"] = stamps[0] if stamps else ""
    out["before_app"] = out["total"] > 0 and not stamps
    return out


def last_tried_text(info, today):
    """'Tue 4:10 pm', 'Dec 5', 'before Dec 2026' or 'never'."""
    if info["last_tried"]:
        text = info["last_tried"]
        if "T" in text:
            try:
                moment = datetime.fromisoformat(text)
                hour = moment.hour % 12 or 12
                return f"{moment.strftime('%a')} {hour}:{moment.minute:02d} {'am' if moment.hour < 12 else 'pm'}"
            except ValueError:
                text = text[:10]
        day = date.fromisoformat(text[:10])
        return f"{day.strftime('%b')} {day.day}"
    return "before Dec 2026" if info["before_app"] else "never"


def tries_label(info):
    """'6', or '3+?' when his tally had parts we could not count."""
    return f"{info['total']}+?" if info["uncertain"] else str(info["total"])


def tries_line(info, today):
    """6 tries · 4 VM · 1 VM full · 1 no answer · last Tue 4:10 pm · never reached"""
    n = info["total"]
    parts = [f"{tries_label(info)} {'try' if n == 1 and not info['uncertain'] else 'tries'}"]
    for key, label in (("vm", "VM"), ("vm_full", "VM full"), ("no_vm", "no VM"), ("no_answer", "no answer"), ("other", "other")):
        if info[key]:
            parts.append(f"{info[key]} {label}")
    parts.append("last " + last_tried_text(info, today) if n else "not called yet")
    parts.append("reached before" if info["reached"] else "never reached")
    return " · ".join(parts)
