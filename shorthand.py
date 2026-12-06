"""Reads Hamza's shorthand notes ("left vm, call tomorrow"). BLUEPRINT_V3.md section 6.

Plain rules, no AI, no network. `read_note(text, owner, today)` returns a Reading that says what happened,
what to save and what the saved line should say. Nothing here saves anything.
"""
import calendar
import re
from dataclasses import dataclass
from datetime import date, timedelta

# Outcomes that are exactly one try (section 6 "Tries"). Note only, Email and Text are not tries.
TRY_OUTCOMES = ("Left VM", "VM full", "No voicemail", "Nothing", "No answer", "Wrong number", "Reached wrong person", "Talked")

WEEKDAYS = {"mon": 0, "monday": 0, "tue": 1, "tues": 1, "tuesday": 1, "wed": 2, "weds": 2, "wednesday": 2,
            "thu": 3, "thur": 3, "thurs": 3, "thursday": 3, "fri": 4, "friday": 4, "sat": 5, "saturday": 5,
            "sun": 6, "sunday": 6}
MONTHS = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "sept": 9,
          "oct": 10, "nov": 11, "dec": 12}
NUMBER_WORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
                "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "couple": 2, "couple of": 2}

_WD = "|".join(sorted(WEEKDAYS, key=len, reverse=True))
_MON = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
_TOMORROW = r"(?:tomorrow|tommorow|tommorrow|tomorow|tomarrow|tmrw|tmrrw|tmr)"
_AMOUNT = r"(?:\d{1,3}|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|an?|couple(?: of)?)"

# (name, regex). Every regex is tried; the match that starts first wins, the longer one on a tie.
DATE_PATTERNS = (
    ("weekday_next_week", rf"\b(?:({_WD})\s+next\s+week|next\s+week\s+({_WD}))\b"),
    ("next_week", r"\bnext\s+week\b"),
    ("next_month", r"\bnext\s+month\b"),
    ("today", r"\btoday\b"),
    ("tomorrow", rf"\b{_TOMORROW}\b"),
    ("in_n", rf"\b(?:in\s+)?({_AMOUNT})\s+(day|week|month)s?\b"),
    ("weekday", rf"\b({_WD})\b"),
    ("numeric", r"(?<![\d/])(\d{1,2})/(\d{1,2})(?:/(\d{2}|\d{4}))?(?![\d/])"),
    ("month_day", rf"\b({_MON})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?\b(?!\s*(?:am|pm|:))"),
    ("day_month", rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({_MON})\b"),
)

STATUS_PATTERNS = (  # (status, regex): checked in this order, the first that matches wins; Don't call wins over all
    ("Don't call again", r"\b(?:(?:don'?t|do\s+not)\s+call(?:\s+again)?|dnc|remove|blocked)\b"),
    ("Check database", r"\bcheck\s*(?:db|database|data\s*base)\b"),
    ("Might be institutional", r"\binstitutional\b"),
    ("Contact soon", r"\bcontact\s+soon\b"),
    ("Gold contact", r"\bgold(?:\s+contact)?\b"),
    ("Cold call", r"\bcold(?:\s+calls?)?\b"),
)
NOT_INTERESTED = r"\bnot\s+interested\b"

FILLER = {"call", "calls", "again", "back", "on", "in", "at", "the", "to", "a", "an", "next", "and", "try", "then", "will",
          "i", "ill", "him", "her", "them", "later", "after", "before", "by", "of", "for", "me", "pls", "please", "x",
          # hedges around a status word ("most likely check db", "idk call again", "try agin on both num")
          "most", "likely", "maybe", "probably", "def", "definitely", "idk", "agin", "agian", "both", "num", "number", "on"}

OUTCOME_RULES = (
    ("Reached wrong person", r"\b(?:wrong\s+(?:person|guy|man|owner)|reached\s+wrong|not\s+the\s+owner)\b"),
    ("Wrong number", r"(?:\bwrong\s+(?:number|no|num)\b|\bwrong\s*#|\bdisconnected\b|\bnot\s+in\s+service\b|\bnot\s+working\b|\bout\s+of\s+service\b|\bbad\s+number\b)"),
    ("VM full", r"\b(?:full\s+(?:vm|voicemail|voice\s*mail)|(?:vm|voicemail|voice\s*mail|mailbox|vm\s+box|voicemail\s+box)\s+(?:box\s+)?(?:is\s+)?full|mailbox\s+full)\b"),
    ("No voicemail", r"\b(?:no\s+(?:vm|voicemail|voice\s*mail)|(?:vm|voicemail)\s+(?:is\s+)?not\s+set\s*up|no\s+vm\s+set\s*up)\b"),
    ("Left VM", r"\b(?:vm|lvm|left\s+(?:a\s+)?(?:vm|voicemail|message|msg)|voicemail|voice\s*mail|left\s+message)\b"),
    ("Nothing", r"\b(?:nothing(?:\s+happened)?|no\s+ring|didn'?t\s+ring|did\s+not\s+ring|didn'?t\s+go\s+through|did\s+not\s+go\s+through)\b"),
    ("No answer", r"\b(?:no\s+answer|no\s+ans|didn'?t\s+(?:pick|answer)|no\s+pick\s*up|not\s+pick|rang\s+out|ringing|busy)\b"),
    ("Talked", r"\b(?:met|meeting|in\s+person|visited|stopped\s+by)\b", "Meeting"),
    ("Note only", r"\b(?:emailed|sent\s+(?:an?\s+)?email|e-?mailed)\b", "Email"),
    ("Note only", r"\b(?:texted|sent\s+(?:a\s+)?text|text(?:ed)?\s+him)\b", "Text"),
    ("Talked", r"\b(?:contact|kinda\s+contact|talked|spoke|speak|picked\s+up|conversation|call\s+went|answered|reached)\b", "Call"),
)


# What Help (app_help.py) shows under "What can I type?". Each key is a rule above; tests check that every rule has examples and that
# every example is read as that rule, so the table can never disagree with the note box.
OUTCOME_EXAMPLES = {   # (outcome, channel) -> words
    ("Reached wrong person", "Call"): ("wrong person", "reached wrong guy", "not the owner"),
    ("Wrong number", "Call"): ("wrong number", "disconnected", "not in service"),
    ("VM full", "Call"): ("vm full", "mailbox full", "full voicemail"),
    ("No voicemail", "Call"): ("no vm", "no voicemail", "vm not set up"),
    ("Left VM", "Call"): ("vm", "lvm", "left message"),
    ("Nothing", "Call"): ("nothing", "no ring", "didn't ring", "didn't go through", "nothing happened"),
    ("No answer", "Call"): ("no answer", "didn't pick up", "rang out", "busy"),
    ("Talked", "Meeting"): ("met", "visited", "stopped by"),
    ("Note only", "Email"): ("emailed", "sent email"),
    ("Note only", "Text"): ("texted", "sent a text"),
    ("Talked", "Call"): ("talked", "spoke", "picked up", "contact"),
}
STATUS_EXAMPLES = {
    "Don't call again": ("don't call again", "dnc", "remove"),
    "Check database": ("check db",),
    "Might be institutional": ("institutional",),
    "Contact soon": ("contact soon",),
    "Gold contact": ("gold",),
    "Cold call": ("cold call", "cold"),
}
DATE_EXAMPLES = {      # pattern name -> (example, what it means)
    "today": ("today", "today"), "tomorrow": ("tomorrow", "tomorrow"), "weekday": ("fri", "the next Friday"),
    "weekday_next_week": ("fri next week", "that day next week"), "next_week": ("next week", "7 days from today"),
    "next_month": ("next month", "a month from today"), "in_n": ("in 2 weeks", "days, weeks or months from today"),
    "numeric": ("12/9", "that date"), "month_day": ("dec 9", "that date"), "day_month": ("9 dec", "that date"),
}


@dataclass
class Reading:
    outcome: str = "Note only"
    channel: str = ""
    vm_count: int | None = None     # the new voicemail tally, only for Left VM
    next_date: date | None = None
    date_from_text: bool = False
    status: str = ""
    stage: str = ""
    mark_wrong: bool = False
    number_index: int | None = None  # "on num 2" -> 2 (first number is 1)
    is_try: bool = False
    summary: str = ""
    guessed: bool = False            # outcome came from the "any other text" rule


def add_months(day, months):
    index = day.year * 12 + day.month - 1 + months
    year, month = divmod(index, 12)
    month += 1
    return day.replace(year=year, month=month, day=min(day.day, calendar.monthrange(year, month)[1]))


def _normalise(text):
    text = (text or "").lower().replace("’", "'").replace("‘", "'")
    return re.sub(r"[^\w\s/#'.:-]", " ", text)  # keep digits, slash, #, apostrophe, dot, colon, dash


def _next_weekday(today, weekday):
    return today + timedelta(days=(weekday - today.weekday()) % 7 or 7)


def _amount(word):
    word = word.strip()
    return int(word) if word.isdigit() else NUMBER_WORDS[word]


def _to_date(name, m, today):
    """The date a matched phrase means, or None when it is not a real date."""
    if name == "today":
        return today
    if name == "tomorrow":
        return today + timedelta(days=1)
    if name == "next_week":
        return _next_weekday(today, 0)
    if name == "next_month":
        return add_months(today, 1)
    if name == "weekday":
        return _next_weekday(today, WEEKDAYS[m.group(1)])
    if name == "weekday_next_week":
        wd = WEEKDAYS[m.group(1) or m.group(2)]
        return _next_weekday(today, 0) + timedelta(days=wd)
    if name == "in_n":
        n, unit = _amount(m.group(1)), m.group(2)
        if unit == "day":
            return today + timedelta(days=n)
        if unit == "week":
            return today + timedelta(days=7 * n)
        return add_months(today, n)
    try:
        if name == "numeric":
            month, day, year = int(m.group(1)), int(m.group(2)), m.group(3)
        elif name == "month_day":
            month, day, year = MONTHS[m.group(1)[:4] if m.group(1).startswith("sept") else m.group(1)[:3]], int(m.group(2)), None
        else:  # day_month
            month, day, year = MONTHS[m.group(2)[:3]], int(m.group(1)), None
        if year:
            year = int(year) + (2000 if len(year) == 2 else 0)
            return date(year, month, day)
        found = date(today.year, month, day)
        return found if found >= today else date(today.year + 1, month, day)
    except (ValueError, KeyError):
        return None


def find_date(text, today):
    """(date, (start, end)) for the first date phrase in the text, or (None, None)."""
    best = None
    for name, pattern in DATE_PATTERNS:
        for m in re.finditer(pattern, text):
            day = _to_date(name, m, today)
            if day is None:
                continue
            key = (m.start(), -(m.end() - m.start()))
            if best is None or key < best[0]:
                best = (key, day, (m.start(), m.end()))
            break
    return (best[1], best[2]) if best else (None, None)


def _ordinal(n):
    suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def _short(day):
    return f"{day.strftime('%a')} {day.month:02d}/{day.day:02d}"


def suggest_next(outcome, vm_count, today):
    """The date to suggest when he typed none. Same rules as owner_desk.suggest_next, plus the two new outcomes."""
    from owner_desk import suggest_next as base
    return base(outcome, vm_count, today)[0]


def read_note(text, owner, today):
    """Turn what he typed into a Reading. `owner` supplies the current voicemail tally."""
    owner = owner or {}
    r = Reading()
    low = _normalise(text)
    vm_now = int(owner.get("vm_count") or 0) if str(owner.get("vm_count") or "0").isdigit() else 0

    # 1. Dates and status words come out first, so "contact soon" is not read as "contact".
    day, span = find_date(low, today)
    rest = low if span is None else low[:span[0]] + " " + low[span[1]:]
    r.next_date, r.date_from_text = day, day is not None
    for status, pattern in STATUS_PATTERNS:
        if re.search(pattern, rest):
            r.status = status
            break
    if r.status:
        for _, pattern in STATUS_PATTERNS:
            rest = re.sub(pattern, " ", rest)
    if re.search(NOT_INTERESTED, rest):
        r.stage = "Not now"
        if not r.date_from_text:
            r.next_date, r.date_from_text = add_months(today, 6), True
        rest_for_outcome = re.sub(NOT_INTERESTED, " ", rest)
    else:
        rest_for_outcome = rest
    num = re.search(r"\b(?:on\s+)?(?:num|number|#)\s*(\d)\b", rest_for_outcome)
    if num:
        r.number_index = int(num.group(1))
        rest_for_outcome = rest_for_outcome[:num.start()] + " " + rest_for_outcome[num.end():]

    # 2. Outcome: the first rule in the table that matches.
    for rule in OUTCOME_RULES:
        if re.search(rule[1], rest_for_outcome):
            r.outcome = rule[0]
            r.channel = rule[2] if len(rule) > 2 else "Call"
            break
    else:
        words = re.findall(r"[a-z']+", rest_for_outcome)
        leftover = [w for w in words if w not in FILLER]
        if re.search(NOT_INTERESTED, rest):
            r.outcome, r.channel = "Talked", "Call"   # he spoke to them; the saved line says so
        elif leftover:
            r.outcome, r.channel, r.guessed = "Talked", "Call", True   # his free-text notes are conversations
        else:
            r.outcome, r.channel = "Note only", ""
    if r.outcome in ("Note only",) and r.channel not in ("Email", "Text"):
        r.channel = ""
    r.is_try = r.outcome in TRY_OUTCOMES
    r.mark_wrong = r.outcome == "Wrong number"

    # 3. Voicemail tally: xN only sets the tally, it never adds N tries.
    if r.outcome == "Left VM":
        n = re.search(r"\bx\s*(\d{1,3})\b|\b(\d{1,3})\s*x\b", rest_for_outcome)
        typed = int(n.group(1) or n.group(2)) if n else 0
        r.vm_count = max(vm_now + 1, typed)

    # 4. Next date: his words win, then the suggestion. Don't call again has none.
    if r.status == "Don't call again":
        r.next_date, r.date_from_text = None, False
    elif r.next_date is None and r.outcome != "Note only":
        r.next_date = suggest_next(r.outcome, vm_now, today)

    # 5. The line shown after saving.
    parts = [r.outcome if r.outcome != "Note only" or r.channel == "" else f"{r.channel} noted"]
    if r.outcome == "Left VM" and r.vm_count:
        parts[0] = f"Left VM ({_ordinal(r.vm_count)})"
    if r.outcome == "Nothing":      # a dial where nothing happened (no ring, did not go through)
        parts[0] = f"Nothing ({_ordinal(int(owner.get('nothing_count') or 0) + 1)})"
    if r.outcome == "Talked" and r.channel == "Meeting":
        parts[0] = "Met in person"
    if r.next_date:
        parts.append(f"next call {_short(r.next_date)}")
    if r.stage:
        parts.append(f"stage {r.stage}")
    if r.status:
        parts.append(r.status)
    if r.guessed:
        parts.append("read as a talk")
    r.summary = " · ".join(parts)
    return r
