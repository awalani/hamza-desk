"""Broker workflow records stored alongside the existing Activity history."""
import calendar
import hashlib
from datetime import date, datetime, timedelta, timezone

ZONE = timezone(timedelta(hours=-7), "MST")
BASE_URL = "https://stationleads.streamlit.app/"
STAGES = ("Owner outreach", "Qualified opportunity", "Listing pitch", "Signed listing",
          "Marketing", "Offers", "Under contract", "Closing", "Closed", "On hold", "Lost")
INACTIVE = {"Closed", "On hold", "Lost"}
BUYER_STAGES = ("Contacted", "Interested", "NDA signed", "Toured", "Offer received", "Passed", "Selected")
ROLES = ("Property owner", "Business owner", "Co-owner", "Seller representative", "Buyer", "Buyer representative", "Other")
CHANNELS = ("In app", "Google Calendar", "Apple Reminders")
REPEATS = ("Never", "Daily", "Weekly", "Monthly")
OFFSETS = {"At due time": 0, "15 minutes before": 15, "1 day before": 1440}
CHECKLISTS = {
    "Owner outreach": ("Identify the decision-maker", "Log first outreach"),
    "Qualified opportunity": ("Confirm owner and operator", "Confirm property and business sale scope"),
    "Listing pitch": ("Prepare valuation and seller pitch",),
    "Signed listing": ("Collect signed listing agreement", "Gather UST and environmental records",
                       "Gather fuel volumes and store sales"),
    "Marketing": ("Prepare offering memo", "Verify buyer criteria and proof of funds"),
    "Offers": ("Compare price, deposit, and contingencies", "Review terms with seller"),
    "Under contract": ("Record contract deadlines and their sources", "Track inspections and financing"),
    "Closing": ("Confirm closing date", "Verify closing and handoff documents"),
}

FIELDS = {
    "suite_task": ("title due status channel offset repeat repeat_day notes prospect prospect_label prospect_state contact deal legacy_date action"),
    "suite_deal": ("title type stage notes properties prospect prospect_label prospect_state owner"),
    "suite_contact": ("title company email phone notes criteria prospect prospect_label prospect_state"),
    "suite_party": ("deal contact role progress"),
    "suite_offer": ("deal contact price deposit financing contingencies close scope status notes"),
    "suite_deadline": ("title deal due source notes status"),
    "suite_call": ("title prospect prospect_label prospect_state contact deal outcome notes"),
    "suite_document": ("title deal url"),
    "suite_check": ("deal title status"),
    "suite_pref": ("channel"),
    "suite_sync": ("revision status"),
    # Calling desk (BLUEPRINT.md): owner cards, their phone numbers and their call log.
    "suite_owner": ("title company station address stations role email status stage next_step next_date vm_count source source_ref pinned prospect tank_from assigned cold"),
    # One record per station from Hamza's "Property Information" sheet. pid is his Property ID; its owners field lists the owner ids linked to it.
    "suite_property": ("pid station street city state zip county parcel occupancy lot_acres building_sf fuel_positions "
                       "asking_price stage assigned notes owners facility_id"),
    "suite_phone": ("owner number type state note source"),
    "suite_owner_log": ("owner outcome notes next_step next_date number logged_on stage logged_at pid channel void"),
    "suite_goal": ("calls conversations meetings"),
    # v3 (BLUEPRINT_V3.md 7.1): his Excel tally per person, the frozen daily call list, and the call-list settings.
    "suite_baseline": ("owner tries vm nothing no_answer vm_full no_vm reached check_db uncertain flags excel_outcome"),
    "suite_daylist": ("owners size built_at"),
    "suite_listprefs": ("daily tries_cap rest_days spacing_days order"),
}
# "Lead" was renamed "Cold call" (owner decision 2026-12-06). Old saved events still say "Lead"; they are accepted and read as "Cold call".
LEGACY_STATUSES = {"Lead": "Cold call"}
OWNER_STATUSES = ("Cold call", "Gold contact", "Contact soon", "Might be institutional", "Check database",
                  "Wrong number", "Don't call again")
CALL_OUTCOMES = ("Left VM", "Talked", "Nothing", "No answer", "Wrong number", "Reached wrong person", "Note only", "VM full", "No voicemail")
LOG_CHANNELS = ("", "Call", "Meeting", "Email", "Text")
LIST_ORDERS = ("Best chance", "Fewest tries", "Longest since last try")
PHONE_STATES = ("Works", "Old", "Wrong")
OWNER_STAGES = ("New", "Contacted", "Conversation", "Interested", "Meeting set", "Valuation sent",
                "Listing signed", "Closed", "Not now")
REQUIRED = {
    "suite_task": "title due status channel offset repeat",
    "suite_deal": "title type stage",
    "suite_contact": "title",
    "suite_party": "deal contact role",
    "suite_offer": "deal contact price scope status",
    "suite_deadline": "title deal due source status",
    "suite_call": "title outcome",
    "suite_document": "title deal url",
    "suite_check": "deal title status",
    "suite_pref": "channel",
    "suite_sync": "revision status",
    "suite_owner": "title status vm_count",
    "suite_property": "pid",
    "suite_phone": "owner number state",
    "suite_owner_log": "owner outcome",
    "suite_goal": "",
    "suite_baseline": "owner tries",
    "suite_daylist": "owners size",
    "suite_listprefs": "daily tries_cap rest_days spacing_days order",
}


def validate_suite(kind, payload):
    if kind not in FIELDS or not set(payload).issubset(FIELDS[kind].split()):
        raise ValueError("Unsupported brokerage record fields.")
    if any(not isinstance(value, str) or len(value) > 12000 for value in payload.values()):
        raise ValueError("Brokerage fields must be text within the size limit.")
    if any(not payload.get(key, "").strip() for key in REQUIRED[kind].split()):
        raise ValueError("Fill in all required fields before saving.")
    for key in ("due", "close", "legacy_date", "next_date", "logged_on"):
        if payload.get(key):
            if key == "due" and kind == "suite_task":
                if datetime.fromisoformat(payload[key]).tzinfo is None:
                    raise ValueError("Tasks require a date, time, and time zone.")
            else:
                date.fromisoformat(payload[key])
    if payload.get("logged_at") and datetime.fromisoformat(payload["logged_at"]).tzinfo is None:
        raise ValueError("Call times need a time zone.")
    if kind == "suite_goal" and not any(payload.get(k, "").isdecimal() and int(payload[k]) > 0 for k in ("calls", "conversations", "meetings")):
        raise ValueError("Set at least one weekly goal.")
    choices = {
        "suite_task": {"status": ("Open", "Done"), "channel": CHANNELS, "repeat": REPEATS,
                       "offset": tuple(str(value) for value in OFFSETS.values())},
        "suite_deal": {"type": ("Deal", "Outreach project"), "stage": STAGES},
        "suite_party": {"role": ROLES, "progress": ("", *BUYER_STAGES)},
        "suite_offer": {"scope": ("Property and business", "Property only", "Business only"),
                        "status": ("Received", "Countered", "Accepted", "Declined", "Withdrawn")},
        "suite_deadline": {"status": ("Open", "Done")},
        "suite_check": {"status": ("Open", "Done")},
        "suite_pref": {"channel": CHANNELS},
        "suite_sync": {"status": ("Synced", "Cleared")},
        "suite_owner": {"status": (*OWNER_STATUSES, *LEGACY_STATUSES), "stage": ("", *OWNER_STAGES)},
        "suite_phone": {"state": PHONE_STATES},
        "suite_owner_log": {"outcome": CALL_OUTCOMES, "stage": ("", *OWNER_STAGES), "channel": LOG_CHANNELS, "void": ("", "1")},
        "suite_listprefs": {"order": LIST_ORDERS},
    }
    whole = {"suite_baseline": ("tries", "vm", "nothing", "no_answer", "vm_full", "no_vm", "reached", "check_db", "uncertain"),
             "suite_daylist": ("size",),
             "suite_listprefs": ("daily", "tries_cap", "rest_days", "spacing_days")}
    for key in whole.get(kind, ()):
        value = payload.get(key, "")
        if value and (not value.isascii() or not value.isdecimal() or len(value) > 5):
            raise ValueError(f"{key} must be a whole number.")
    if kind == "suite_goal" and any(payload.get(k, "0") and not payload.get(k, "0").isdecimal() for k in ("calls", "conversations", "meetings")):
        raise ValueError("Goals must be whole numbers.")
    if kind == "suite_owner" and (not payload["vm_count"].isdecimal() or len(payload["vm_count"]) > 4):
        raise ValueError("Voicemail count must be a whole number.")
    if kind == "suite_property" and (not payload["pid"].isdecimal() or len(payload["pid"]) > 6):
        raise ValueError("Property ID must be a whole number.")
    if kind == "suite_property" and payload.get("stage", "") not in ("", *STAGES):
        raise ValueError("Choose a valid stage.")
    for key, allowed in choices.get(kind, {}).items():
        if payload.get(key, "") not in allowed:
            raise ValueError(f"Choose a valid {key}.")
    if kind == "suite_offer":
        for key in ("price", "deposit"):
            value = payload.get(key, "")
            if value and (not value.isascii() or not value.isdecimal() or len(value) > 15):
                raise ValueError("Price and deposit must be whole dollar amounts.")
        if int(payload["price"]) <= 0:
            raise ValueError("Offer price must be greater than zero.")
    if kind == "suite_task" and payload.get("repeat_day") and payload["repeat_day"] not in {
        str(day) for day in range(1, 32)
    }:
        raise ValueError("Choose a valid repeat day.")
    if kind == "suite_document":
        from urllib.parse import urlsplit
        url = urlsplit(payload["url"])
        if url.scheme != "https" or not url.hostname or url.username or url.password:
            raise ValueError("Enter an HTTPS link for this document.")


def now():
    return datetime.now(ZONE)


def date_for(value):
    if "T" not in value:
        return date.fromisoformat(value)
    return datetime.fromisoformat(value).astimezone(ZONE).date()


def stable_id(*parts):
    return hashlib.sha256("\x00".join(parts).encode()).hexdigest()


def advance_task(task, current):
    result = {**task, "action": "Completed"}
    if task["repeat"] == "Never":
        result["status"] = "Done"
        return result
    due = datetime.fromisoformat(task["due"])
    if task["repeat"] == "Monthly":
        anchor = int(task.get("repeat_day") or due.day)
        result["repeat_day"] = str(anchor)
        months = max(1, (current.year - due.year) * 12 + current.month - due.month)
        upcoming = next_month(due, months, anchor)
        due = upcoming if upcoming > current else next_month(due, months + 1, anchor)
    else:
        period = timedelta(days=1 if task["repeat"] == "Daily" else 7)
        due += max(1, (current - due) // period + 1) * period
    result.update(due=due.isoformat(), action="Completed occurrence")
    return result


def next_month(due, months, anchor):
    year, month = divmod(due.year * 12 + due.month - 1 + months, 12)
    month += 1
    return due.replace(year=year, month=month, day=min(anchor, calendar.monthrange(year, month)[1]))


class Suite:
    def __init__(self, events, prospects):
        self.history = {}
        self.records = {kind: {} for kind in FIELDS}
        self.prospects = prospects
        self.prospect_labels = {}
        for event in events:
            kind = event["kind"]
            if kind in FIELDS:
                target = event["target"]
                self.history.setdefault((kind, target), []).append(event)
                payload = event["payload"]
                if kind == "suite_owner" and payload.get("status") in LEGACY_STATUSES:
                    payload = {**payload, "status": LEGACY_STATUSES[payload["status"]]}      # read once, here: every screen sees "Cold call"
                self.records[kind][target] = payload
                if payload.get("prospect") and payload.get("prospect_label"):
                    self.prospect_labels[payload["prospect"]] = (payload["prospect_label"], payload.get("prospect_state", ""))

    def by(self, kind):
        return self.records[f"suite_{kind}"]

    def legacy(self):
        """Expose saved prospect dates as date-only items until managed in the suite."""
        managed = {(task.get("prospect"), task.get("legacy_date")) for task in self.by("task").values()
                   if task.get("legacy_date")}
        return [(gid, prospect["follow_up"]) for gid, prospect in self.prospects.items()
                if prospect.get("follow_up") and (gid, prospect["follow_up"]) not in managed]

    def revision(self, kind, target):
        return self.history[(f"suite_{kind}", target)][-1]["event_id"]

    def due_today(self, today):
        tasks = sum(t["status"] == "Open" and date_for(t["due"]) <= today for t in self.by("task").values())
        deadlines = sum(t["status"] == "Open" and date_for(t["due"]) <= today for t in self.by("deadline").values())
        return tasks + deadlines + sum(date_for(day) <= today for _, day in self.legacy())
