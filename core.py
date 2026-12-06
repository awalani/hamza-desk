"""Conservative, reproducible prospect screening. No network or UI dependencies."""
import csv
import io
import re
import unicodedata
from collections import defaultdict
from urllib.parse import urlparse

STATUSES = ["New", "Saved", "Contacted", "Interested", "Follow up", "Buyer only", "Not interested", "Dismissed"]
def norm(value):
    text=unicodedata.normalize('NFKD',str(value or '')).encode('ascii','ignore').decode()
    return re.sub(r"[^A-Z0-9]", "", text.upper())

def station_count(record):
    values=[record.get(k) for k in ['entity_station_count','group_station_count']]
    if any(v is not None and (type(v) is not int or v<1) for v in values):return None
    return max((v for v in values if v is not None),default=None)

def known_party(value):
    return bool(norm(value)) and norm(value) not in {'UNKNOWN','NOTKNOWN','NA','NONE','NOTAVAILABLE','NOTPROVIDED','PENDING','UNASSIGNED'}

def public_phone(value):
    parts=[]
    for part in str(value or '').split('; '):
        digits=re.sub(r'\D','',part)
        if 10<=len(digits)<=15 and len(set(digits[:10]))>1:parts.append(part.strip())
    return '; '.join(parts)

def screen(records, states, state, area_type, area):
    """Counts are precomputed statewide before any geography filter."""
    accepted = []
    for r in records:
        if r.get("state") != state or (area!='All locations' and norm(r.get(area_type)) != norm(area)):
            continue
        count = station_count(r)
        if isinstance(count, bool) or not isinstance(count, int) or not 1 <= count <= 5:
            continue
        if r.get("facility_active") is not True or r.get("retail_fuel") is not True:
            continue
        if r.get("business_active") is not True or r.get("corporate_chain") is True:
            continue
        if r.get("ownership_match") not in ["strong", "likely"]:
            continue
        if not r.get("property_owner") or not r.get("operator"):
            continue
        if norm(r["property_owner"]) != norm(r["operator"]):
            if r.get("common_control_reviewed") is not True:
                continue
        if not r.get("property_source") or not r.get("business_source") or not r.get("fuel_source"):
            continue
        accepted.append(r)
    return accepted

def grouped(records):
    groups = defaultdict(list)
    seen = set()
    for r in records:
        key = (r["state"], r["facility_id"], r["entity_id"])
        if key in seen:
            continue
        seen.add(key)
        group_id = r.get("reviewed_group_id") or f"{r['state']}:{r['entity_id']}"
        groups[group_id].append(r)
    return groups

def latest(events):
    result = {}
    for event in events:
        if event["kind"] == "prospect":
            result[event["target"]] = dict(event["payload"], updated_at=event["created_at"])
        elif event["kind"] == "prospect_batch":
            for change in event["payload"]["changes"]:
                result[change["target"]] = dict(change["payload"], updated_at=event["created_at"])
    return result

def safe_csv(rows):
    if not rows:
        return ""
    out = io.StringIO(newline="")
    w = csv.DictWriter(out, fieldnames=list(dict.fromkeys(key for row in rows for key in row)))
    w.writeheader()
    for row in rows:
        clean = {}
        for key, value in row.items():
            text = str(value if value is not None else "")
            clean[key] = "'" + text if text.lstrip().startswith(("=", "+", "-", "@")) else text
        w.writerow(clean)
    return out.getvalue()

def public_source(url):
    p = urlparse(url)
    host = (p.hostname or "").lower()
    return p.scheme == "https" and not p.username and not p.password and (host.endswith(".gov") or host.endswith(".state.ar.us") or host in {"hcad.org", "www.hcad.org", "download.hcad.org"})

def validate_import(records):
    if not isinstance(records, list) or len(records) > 50000:
        raise ValueError("Use an array of at most 50,000 processed station records.")
    required = ["state", "facility_id", "entity_id", "station", "address", "city", "county", "operator", "property_owner"]
    for i, r in enumerate(records):
        if not isinstance(r, dict) or any(not isinstance(r.get(k), str) or not r[k].strip() for k in required):
            raise ValueError(f"Record {i+1} is missing a required text field.")
        if not re.fullmatch("[A-Z]{2}", r["state"]):
            raise ValueError(f"Record {i+1} has an invalid state code.")
        for field in ["entity_station_count", "group_station_count"]:
            value = r.get(field)
            if value is not None and (isinstance(value, bool) or not isinstance(value, int) or value < 1):
                raise ValueError(f"Record {i+1} has an invalid station count.")
        if r.get('group_station_count') is not None and r.get('entity_station_count') is not None and r['group_station_count']<r['entity_station_count']:
            raise ValueError(f'Record {i+1} has a group count smaller than its entity count.')
        for field in ['facility_active','retail_fuel','business_active','corporate_chain','common_control_reviewed']:
            if r.get(field) is not None and type(r[field]) is not bool:raise ValueError(f'Record {i+1} has a non-boolean {field}.')
        if r.get('ownership_match') not in [None,'strong','likely','unconfirmed']:
            raise ValueError(f'Record {i+1} has an unknown ownership evidence label.')
        for field in ['phone','email','zip','property_account','regulatory_contact','reviewed_group_id','checked_at']:
            if field in r and not isinstance(r[field],str):raise ValueError(f'Record {i+1} has invalid text in {field}.')
        if 'people' in r and (not isinstance(r['people'],list) or any(not isinstance(p,dict) or not all(isinstance(p.get(k),str) for k in ['name','role']) for p in r['people'])):
            raise ValueError(f'Record {i+1} has invalid people evidence.')
        for field in ["property_source", "business_source", "fuel_source"]:
            if r.get(field) and not public_source(r[field]):
                raise ValueError(f"Record {i+1} needs an official HTTPS source for {field}.")
    return records
