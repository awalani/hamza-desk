"""Research: facts found for each station from public data the app already holds. BLUEPRINT_V3.md section 5B.1.

No network, no paid service. Matching never guesses: exactly one record, or nothing. Two or more candidates are returned
so he can pick one (saved as the station's `facility_id`).
"""
import gzip
import json
import re
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TX_AREA_CODES = {"210", "214", "254", "281", "325", "346", "361", "409", "430", "432", "469", "512", "682", "713", "726",
                 "737", "806", "817", "830", "832", "903", "915", "936", "940", "956", "972", "979"}
SUFFIX = {"road": "rd", "street": "st", "avenue": "ave", "boulevard": "blvd", "drive": "dr", "highway": "hwy", "parkway": "pkwy",
          "lane": "ln", "freeway": "fwy", "court": "ct", "circle": "cir", "place": "pl", "trail": "trl", "expressway": "expy",
          "north": "n", "south": "s", "east": "e", "west": "w", "northeast": "ne", "northwest": "nw", "southeast": "se",
          "southwest": "sw", "ih": "ih", "interstate": "ih", "hiway": "hwy", "hwy": "hwy"}
TYPE_WORDS = {"rd", "st", "ave", "blvd", "dr", "hwy", "pkwy", "ln", "fwy", "ct", "cir", "pl", "trl", "expy"}
STATE_HIGHWAY = {"sh", "state"}


def normalize_street(text):
    """('13306', 'bammel n houston') from '13306 Bammel N. Houston Road, Suite 4'. Number and name only: no suite, no road type."""
    low = (text or "").lower().replace("&", " and ")
    low = re.sub(r"\b(?:suite|ste|unit|apt|apartment|bldg|building|space|lot)\b\.?\s*#?\s*\w+", " ", low)
    low = re.sub(r"#\s*\w+", " ", low)
    low = re.sub(r"\bfarm\s*(?:to)?\s*market(?:\s+road)?\b", "fm", low)
    low = re.sub(r"\bf\.?\s?m\.?\s+(?=\d)", "fm ", low)
    low = re.sub(r"\b(?:us|u\.s\.)[\s.-]*(?:highway|hwy)?[\s.-]*(?=\d{1,4}\b)", "us ", low)
    low = re.sub(r"\b(?:i|ih|interstate)[\s.-]+(?=\d{1,4}\b)", "ih ", low)
    low = re.sub(r"\b(?:state\s+(?:highway|hwy)|sh|tx)[\s.-]+(?=\d{1,4}\b)", "sh ", low)
    tokens = [SUFFIX.get(t, t) for t in re.findall(r"[a-z0-9]+", low)]
    if not tokens or not tokens[0].isdigit():
        return "", " ".join(tokens)
    number, rest = tokens[0], tokens[1:]
    if len(rest) > 1 and re.fullmatch(r"\d{5}", rest[-1]):   # a ZIP stuck on the end of an address
        rest = rest[:-1]
    while len(rest) > 1 and rest[-1] in TYPE_WORDS:    # a trailing road type is not part of the name
        rest = rest[:-1]
    return number, " ".join(rest)


def zip5(text):
    m = re.search(r"\d{5}", text or "")
    return m.group() if m else ""


def split_address(text):
    """His street cell is often the whole address ('13306 Bammel N Houston Rd, Houston, TX 77066').
    Returns (street, city, zip) with the street part only; city and zip come from the tail when it has them."""
    parts = [p.strip() for p in (text or "").split(",")]
    street, tail = parts[0], parts[1:]
    city = ""
    if len(tail) >= 2 or (tail and not re.fullmatch(r"(?:[A-Za-z]{2}\s*)?\d{5}(?:-\d{4})?|[A-Za-z]{2}", tail[0])):
        city = tail[0]
    return street, city, zip5(" ".join(tail))


def tank_years(record):
    return sorted(int(y) for y in re.findall(r"\b((?:19|20)\d\d)-\d\d-\d\d", record.get("ust_install_dates", "") or ""))


def tank_count(record):
    return len(re.findall(r"\bTank\s+\d+", record.get("ust_tank_details", "") or ""))


class Index:
    """Texas tank records by street number + name, county records by facility id."""
    def __init__(self, records, properties):
        self.by_id = {str(r["facility_id"]): r for r in records}
        self.by_street = {}
        for r in records:
            number, name = normalize_street(r.get("address", ""))
            if number and name:
                self.by_street.setdefault((number, name), []).append(r)
        self.properties = properties


def load_index(root=ROOT):
    fuel = json.load(gzip.open(Path(root) / "data" / "fuel" / "TX.json.gz", "rt", encoding="utf-8"))["records"]
    props = json.load(gzip.open(Path(root) / "data" / "comps" / "TX-properties.json.gz", "rt", encoding="utf-8"))["properties"]
    return Index(fuel, props)


def bare_id(key):
    """'TX:12345' or '12345' -> '12345'."""
    return str(key or "").split(":")[-1].strip()


def site_key(site):
    """The Find-leads facility key, STATE:facility_id (the same key app.py uses)."""
    return f"{(site.get('state') or 'TX').strip().upper()}:{bare_id(site.get('facility_id'))}"


def match_station(station, index):
    """(record or None, candidates). A saved pick (`facility_id`) wins. Otherwise: same street number and name, confirmed by
    ZIP (or city when there is no ZIP) when the station has them. Exactly one record is a match; two or more are candidates."""
    if station.get("facility_id"):
        record = index.by_id.get(bare_id(station["facility_id"]))
        return record, []
    if (station.get("state") or "TX").strip().upper() not in ("TX", "TEXAS", ""):
        return None, []
    street, city_in_street, zip_in_street = split_address(station.get("street", ""))
    number, name = normalize_street(street)
    if not number or not name:
        return None, []
    found = list(index.by_street.get((number, name), []))
    wanted_zip = zip5(station.get("zip", "")) or zip_in_street
    wanted_city = (station.get("city") or city_in_street).strip().lower()
    if wanted_zip:
        found = [r for r in found if zip5(r.get("zip", "")) == wanted_zip]
    elif wanted_city:
        found = [r for r in found if (r.get("city") or "").strip().lower() == wanted_city]
    if len(found) == 1:
        return found[0], []
    return None, found if len(found) > 1 else []


def facts_from_record(record, county=None, today=None):
    """The facts one matched record holds. Anything missing is simply absent: nothing is invented."""
    today = today or date.today()
    years = tank_years(record)
    facts = {"facility_id": str(record.get("facility_id", "")), "facility_name": record.get("station", ""),
             "facility_status": (record.get("facility_status") or "").strip(),
             "tank_years": years, "oldest_tank": years[0] if years else None, "newest_tank": years[-1] if years else None,
             "tank_count": tank_count(record) or None,
             "operator": record.get("operator", ""), "tank_owner": record.get("tank_owner", ""),
             "operator_sites": record.get("operator_site_count"), "tank_owner_sites": record.get("tank_owner_site_count"),
             "property_owner": record.get("property_owner", ""), "source": "Texas tank records (TCEQ)"}
    if county:
        owned = None
        if county.get("owner_record_date"):
            try:
                owned = today.year - int(county["owner_record_date"][:4])
            except ValueError:
                owned = None
        facts.update(year_built=county.get("year_built"), year_improved=county.get("year_improved"),
                     owner_record_date=county.get("owner_record_date", ""), owned_years=owned,
                     land_value=county.get("land_value"), improvement_value=county.get("improvement_value"),
                     property_owner=county.get("property_owner") or facts["property_owner"],
                     county_source=county.get("property_source", "County appraisal records"))
    return facts


def facts_for_station(station, index, today=None):
    """{matched, facts, candidates}. `candidates` is non-empty only when two or more records fit (he picks one)."""
    record, candidates = match_station(station, index)
    if record is None:
        return {"matched": False, "facts": {}, "candidates": [
            {"facility_id": str(c["facility_id"]), "name": c.get("station", ""), "address": c.get("address", ""),
             "city": c.get("city", ""), "zip": c.get("zip", "")} for c in candidates]}
    return {"matched": True, "facts": facts_from_record(record, index.properties.get(str(record["facility_id"])), today), "candidates": []}


def facts_from_lead_sites(sites, today=None):
    """Facts from a saved Find-leads record linked to this person (same record shape as the Texas file)."""
    return facts_from_record(sites[0], None, today) if sites else {}


def pick_facility(station_payload, facility_id):
    """His pick from the candidate list: one new version of the station record with `facility_id` set (additive field)."""
    return ("suite_property", station_payload["id"], {**{k: v for k, v in station_payload.items() if k != "id" and v}, "facility_id": f"TX:{bare_id(facility_id)}"})


def phone_state_of(number):
    """'TX' / 'other' / '' from the area code of a 10-digit number."""
    digits = re.sub(r"\D", "", number or "")
    digits = digits[1:] if len(digits) == 11 and digits[0] == "1" else digits
    if len(digits) != 10:
        return ""
    return "TX" if digits[:3] in TX_AREA_CODES else "other"


def mailing_state(address):
    m = re.search(r"(?:,|\s)\s*([A-Z]{2})\s*(?:\d{5}(?:-\d{4})?)?\s*$", (address or "").strip())
    return m.group(1) if m else ""


def combine(station_facts):
    """One set of facts for a person with several stations: oldest tanks, longest owned, chain if any station says so."""
    matched = [f["facts"] for f in station_facts if f["matched"]]
    if not matched:
        return {}
    out = dict(matched[0])
    olds = [f["oldest_tank"] for f in matched if f.get("oldest_tank")]
    out["oldest_tank"] = min(olds) if olds else None
    owned = [f["owned_years"] for f in matched if f.get("owned_years") is not None]
    out["owned_years"] = max(owned) if owned else out.get("owned_years")
    out["all_sites"] = [s for f in matched for s in (f.get("operator_sites"), f.get("tank_owner_sites")) if s]
    out["names"] = [n for f in matched for n in (f.get("operator"), f.get("tank_owner"), f.get("property_owner")) if n]
    return out


# ---------------------------------------------------------------- the one link: Find leads <-> desk (BLUEPRINT_V3.md 5C.1)
def station_links(suite, history, fuel_index):
    """{facility_key: {"pid", "owner_ids", "how"}}. First rule that applies wins, one desk station per facility key:
    1 saved `facility_id` on the station; 2 exactly-one address match (worked out on each load, never saved);
    3 the saved-lead phone match (owner_desk.link_leads), only for people whose stations 1 and 2 did not resolve."""
    import owner_desk as desk
    owners, props = desk.owners_from(suite), desk.properties_from(suite)
    links, resolved = {}, set()

    def put(key, pid, owner_ids, how):
        if key and key not in links:
            links[key] = {"pid": pid, "owner_ids": list(owner_ids), "how": how}
            return True
        return False

    ordered = [p for _, p in sorted(props.items(), key=lambda kv: int(kv[0])) if desk.property_has_data(p)]
    for prop in ordered:                                            # 1 saved
        if prop.get("facility_id"):
            state = prop["facility_id"].split(":")[0].upper() if ":" in prop["facility_id"] else "TX"
            if put(f"{state}:{bare_id(prop['facility_id'])}", prop["pid"], desk.owner_ids(prop), "saved"):
                resolved |= set(desk.owner_ids(prop))
    for prop in ordered:                                            # 2 address
        if prop.get("facility_id"):
            continue
        record, _ = match_station(prop, fuel_index)
        if record is not None and put(site_key(record), prop["pid"], desk.owner_ids(prop), "address"):
            resolved |= set(desk.owner_ids(prop))
    stations = desk.pids_by_owner(props)
    for oid, target in desk.link_leads(owners, history).items():    # 3 phone, backup only
        if oid in resolved:
            continue
        for site in desk.lead_sites(history[target]):
            put(site_key(site), (stations.get(oid) or [""])[0], [oid], "phone")
    return links


def links_by_pid(links):
    """The reverse: {pid: facility_key} (stations only; a phone link with no station has no pid)."""
    out = {}
    for key, info in links.items():
        if info["pid"]:
            out.setdefault(info["pid"], key)
    return out


def my_calls_text(key, links, rows):
    """The read-only 'My calls' cell in Find leads (5C.2): `In my calls · 6 tries · Cold call · last Dec 5`, or '' when not linked."""
    info = links.get(key)
    if not info:
        return ""
    row = next((r for r in rows if r.get("owner_id") and r["owner_id"] in info["owner_ids"]), None)
    if row is None:
        row = next((r for r in rows if info["pid"] and info["pid"] in r.get("pids", [])), None)
    if row is None:
        return "In my calls"
    parts = ["In my calls", f"{row['calls']} {'try' if row['calls'] == 1 else 'tries'}"]
    if row.get("status"):
        parts.append(row["status"])
    if row.get("last_call"):
        d = date.fromisoformat(row["last_call"])
        parts.append(f"last {d.strftime('%b')} {d.day}")
    return " · ".join(parts)
