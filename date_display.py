"""US date presentation with ISO dates retained in saved records."""
import re
from datetime import date, datetime

US_DATE = "MM/DD/YYYY"
ISO_DATES = re.compile(r"(?<![\w/-])(\d{4})-(\d{2})(?:-(\d{2}))?(?![\w/-])")


def display_dates(value):
    """Convert known dates, including lists and month-only source dates."""
    if not isinstance(value, str):
        return value

    def format_match(match):
        year, month, day = match.groups()
        try:
            date(int(year), int(month), int(day or 1))
        except ValueError:
            return match[0]
        return f"{month}/{day}/{year}" if day else f"{month}/{year}"

    return ISO_DATES.sub(format_match, value)


def follow_up_iso(value):
    value = value.strip()
    if not value:
        return ""
    try:
        if "/" in value:
            return datetime.strptime(value, "%m/%d/%Y").date().isoformat()
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            return date.fromisoformat(value).isoformat()
    except ValueError:
        pass
    raise ValueError("Use MM/DD/YYYY for follow-up dates, for example 11/01/2026.")
