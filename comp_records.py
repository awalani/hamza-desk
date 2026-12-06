"""Evidence and filtering shared by the broker comp table and its source imports."""
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
import gzip
import json
import re
from urllib.parse import urlencode, urlsplit

from comp_locations import address_stamp, miles_between, station_point
from core import norm

SCOPES = ("Scope unavailable", "Real estate", "Business", "Real estate and business", "Net-leased real estate", "Portfolio / multiple parcels")
COMP_FIELDS = {
    "address_stamp", "source", "source_label", "reference", "sale_date", "recorded_date",
    "buyer", "seller", "sale_price", "scope", "note", "pumps", "improvements", "kind",
}
RETAIL_NAME = re.compile(
    r"\b(GAS|FUEL|CONVENIENCE|FOOD ?MART|FOOD STORE|QUICK ?MART|QUICK ?STOP|CIRCLE K|"
    r"QUIKTRIP|QUICK ?TRIP|7.?ELEVEN|SHELL|CHEVRON|EXXON|MOBIL|TEXACO|VALERO|"
    r"SUNOCO|MARATHON|SPEEDWAY|RACETRAC|MURPHY|WAWA|PILOT|LOVE'?S TRAVEL|TRUCK STOP)\b", re.I
)
NONRETAIL_NAME = re.compile(
    r"\b(TELECOM(?:MUNICATIONS)?|BELLSOUTH|WIRELESS|AIRPORT|PUBLIC WORKS|WATER TREATMENT|"
    r"FUEL TERMINAL|RAILROAD|FIRE DEPARTMENT|SCHOOL BUS)\b", re.I
)
BRANDS = (
    (r"7[ -]?ELEVEN", "7-Eleven"), (r"CIRCLE K", "Circle K"), (r"QUIKTRIP", "QuikTrip"),
    (r"RACETRAC", "RaceTrac"), (r"RACEWAY", "RaceWay"), (r"SHELL", "Shell"), (r"CHEVRON", "Chevron"),
    (r"EXXON", "Exxon"), (r"MOBIL", "Mobil"), (r"TEXACO", "Texaco"), (r"VALERO", "Valero"),
    (r"SUNOCO", "Sunoco"), (r"MARATHON", "Marathon"), (r"SPEEDWAY", "Speedway"),
    (r"MURPHY (?:USA|EXPRESS)", "Murphy"), (r"WAWA", "Wawa"), (r"KROGER", "Kroger"),
)


def validate_comp(payload):
    if not set(payload).issubset(COMP_FIELDS) or any(
        not isinstance(value, str) or len(value) > 2500 for value in payload.values()
    ):
        raise ValueError("Invalid comp fields.")
    if not re.fullmatch(r"[a-f0-9]{16}", payload.get("address_stamp", "")):
        raise ValueError("A comp must be linked to a station address.")
    url = urlsplit(payload.get("source", ""))
    if url.scheme != "https" or not url.hostname or url.username or url.password or not payload.get("source_label", "").strip():
        raise ValueError("Enter a source name and an HTTPS evidence link.")
    if payload.get("scope") not in SCOPES or payload.get("kind") not in {"Closed sale", "Recorded transfer", "Site details"}:
        raise ValueError("Choose a comp type and sale scope.")
    for key in ("sale_date", "recorded_date"):
        if payload.get(key):
            date.fromisoformat(payload[key])
    if payload.get("sale_price") and (
        payload["kind"] != "Closed sale" or money(payload["sale_price"]) is None
    ):
        raise ValueError("Enter a positive sale price only for a confirmed closed sale.")
    if payload["kind"] != "Site details" and not any(payload.get(k) for k in ("sale_date", "recorded_date")):
        raise ValueError("Enter the sale or recording date.")
    if payload.get("pumps") and (not re.fullmatch(r"[0-9]{1,3}", payload["pumps"]) or int(payload["pumps"]) < 1):
        raise ValueError("Enter a positive whole number of dispensers.")


def money(value):
    try:
        result = Decimal(str(value).replace("$", "").replace(",", "").strip())
        if result.is_finite() and 0 < result < 10**12:
            return float(result)
    except (InvalidOperation, ValueError):
        pass
    return None


def positive_int(value):
    try:
        result = int(float(value))
    except (ValueError, TypeError, OverflowError):
        return None
    return result if result > 0 else None


def known_date(value):
    for pattern in ("%Y-%m-%d", "%m/%d/%Y", "%m%d%Y", "%Y%m%d", "%m%Y", "%m/%Y"):
        try:
            if not value or (pattern == "%m%Y" and len(value) != 6) or (pattern == "%m%d%Y" and len(value) != 8):
                continue
            result = datetime.strptime(value, pattern).date()
        except (ValueError, TypeError):
            continue
        if 1850 <= result.year <= datetime.now(timezone.utc).year:
            return result.isoformat()[:7] if pattern in ("%m%Y", "%m/%Y") else result.isoformat()
    return ""


def load_properties(root, state, category="properties"):
    path = root / "data" / "comps" / f"{state}-{category}.json.gz"
    if not path.exists():
        return {}
    with gzip.open(path, "rt", encoding="utf8") as file:
        return json.load(file)["properties"]


def load_reported_sales(root, state):
    path = root / "data" / "comps" / f"{state}-sales.json"
    return json.loads(path.read_text(encoding="utf8")) if path.exists() else {}


def is_retail(site):
    known = site.get("retail_fuel")
    name = site.get("station", "")
    return known is True or (known is None and bool(RETAIL_NAME.search(name)) and not NONRETAIL_NAME.search(name))


def listed_brand(site):
    name = site.get("station", "")
    matches = [label for pattern, label in BRANDS if re.search(r"\b" + pattern + r"\b", name, re.I)]
    return " / ".join(matches)


def nearby_stations(subject, stations, points, radius, include_unclassified=False, reported_sales=None):
    """A station may appear once, with its current facility record and independent property evidence."""
    center = station_point(subject, points)
    same_city = norm(subject["city"])
    seen = {(norm(subject["address"]), same_city)}
    ordered = sorted(stations, key=lambda site: (site.get("retail_fuel") is not True, site.get("inventory_only", False)))
    nearby, local = [], []
    eligible = mapped = 0
    reported_sales = reported_sales or {}
    for site in ordered:
        if site["state"] != subject["state"] or site.get("facility_id") == subject["facility_id"]:
            continue
        if not (is_retail(site) or (site.get("retail_fuel") is None
                and (include_unclassified or lookup_comp(site, reported_sales)))):
            continue
        identity = norm(site["address"]), norm(site["city"])
        if identity in seen:
            continue
        seen.add(identity)
        eligible += 1
        point = station_point(site, points)
        if point:
            mapped += 1
        if center and point:
            distance = miles_between(center, point)
            if distance <= radius:
                nearby.append((site, distance))
        elif same_city and identity[1] == same_city:
            local.append((site, None))
    nearby.sort(key=lambda pair: pair[1])
    local.sort(key=lambda pair: (pair[0].get("zip") != subject.get("zip"), pair[0]["station"].casefold()))
    return center, nearby, local, mapped, eligible


def lookup_comp(site, records):
    details = records.get(site["facility_id"], {})
    return details if details.get("address_stamp") == address_stamp(site) else {}


def map_link(site):
    address = ", ".join(str(site[field]) for field in ("address", "city", "state", "zip") if site.get(field))
    return "https://www.google.com/maps/search/?" + urlencode({"api": 1, "query": address})
