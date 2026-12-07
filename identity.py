"""Business and Store, read from Hamza's own text (display only; nothing stored is ever changed).

His "Station Name / Brand" cell mixes the store (brand) and the business that owns it: "Exxon/TallBoys LLC", "Shell, X FORTUNE INC",
"Store,ELEGANT INC", "TallBoysLLC". His "Contact Name" cell sometimes holds "Company LLC, Person,". These pure functions pull them apart for
the screen and the Excel download. His exact words, case and spelling are kept; only spaces and stray commas around a part are trimmed.
"""
import re

BUSINESS_WORDS = ("llc", "inc", "corp", "corporation", "co", "ltd", "lp", "llp", "pllc", "enterprise", "enterprises", "investment",
                  "investments", "holding", "holdings", "group", "properties", "partners", "ventures", "trust", "associates", "management")
_WORD = re.compile(r"[A-Za-z]+(?:\.[A-Za-z])*\.?")
_GLUED = re.compile(r"[a-z](?:LLC|INC|CORP|LTD)\.?$")
# Instruction text he typed instead of a store: dropped from Store and Business, kept in the original column.
INSTRUCTIONS = re.compile(r"^(?:use\s+(?:the\s+)?street\s+address|use\s+address|store|n/?a|none|unknown|\?+)$", re.I)


def clean(text):
    """Trim spaces and stray commas around a part; nothing else."""
    return re.sub(r"\s+", " ", (text or "")).strip(" \t,;")


def parts(text):
    """The comma- or slash-separated parts, in his order, cleaned, empty ones dropped."""
    return [p for p in (clean(x) for x in re.split(r"[,/]", text or "")) if p]


def is_business(part):
    if _GLUED.search(part):
        return True
    words = [w.replace(".", "").lower() for w in _WORD.findall(part)]
    return any(w in BUSINESS_WORDS for w in words)


def split_text(text):
    """(store, business) from one cell. With no business part the store is the cell as he typed it (slashes kept)."""
    ps = [p for p in parts(text) if not INSTRUCTIONS.match(p)]
    business = [p for p in ps if is_business(p)]
    if not business:
        return clean(text) if not INSTRUCTIONS.match(clean(text)) else "", ""
    return " · ".join(p for p in ps if not is_business(p)), " · ".join(business)


def split_contact(text):
    """(name, business) from a Contact Name cell. "Company LLC, Person," -> ("Person", "Company LLC"). Only a business -> (that text, "")."""
    ps = parts(text)
    business = [p for p in ps if is_business(p)]
    people = [p for p in ps if not is_business(p)]
    if business and people:
        return ", ".join(people), " · ".join(business)
    return clean(text), ""


def merge_business(contact_business, station_business):
    """The business from the Contact Name wins; when both exist and differ both show, joined by " · "."""
    a, b = contact_business, station_business
    if a and b and a.lower() != b.lower():
        return f"{a} · {b}"
    return a or b


def identity(contact_name, station_text, property_station="", imported=True):
    """{"name", "business", "store", "no_name"} for one card. contact_name / station_text are his cells; property_station is the Property
    Information name for the card's Property ID (used when the store comes out empty). A card whose "name" is only its station text
    (the importer's stand-in for an empty Contact Name) has no name."""
    no_name = bool(imported and station_text and clean(contact_name) == clean(station_text)) or not clean(contact_name)
    name, contact_business = split_contact(contact_name)
    store, station_business = split_text(station_text)
    if no_name:
        name = ""
    if not store:
        store = split_text(property_station)[0] if property_station else ""
    business = merge_business(contact_business, station_business)
    if not business and property_station:
        business = split_text(property_station)[1]
    return {"name": name or "Owner (no name in Excel)", "business": business, "store": store, "no_name": no_name}
