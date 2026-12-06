"""Conservative matching for downloaded public permit and assessor records."""
import re
import io
import pandas as pd
from core import norm, public_source


def read_table(upload):
    name = str(getattr(upload, "name", "")).lower()
    content = upload.getvalue()
    if len(content) > 50 * 1024 * 1024:
        raise ValueError("The file is over 50 MB. Filter it to the city or county first.")
    if name.endswith(".csv"):
        try:
            frame = pd.read_csv(io.BytesIO(content), dtype=str, keep_default_na=False, encoding="utf-8-sig")
        except UnicodeDecodeError:
            frame = pd.read_csv(io.BytesIO(content), dtype=str, keep_default_na=False, encoding="cp1252")
    elif name.endswith((".xlsx", ".xlsm")):
        frame = pd.read_excel(io.BytesIO(content), dtype=str, keep_default_na=False)
    else:
        raise ValueError("Upload a CSV or Excel file.")
    frame.columns = [str(c).strip() for c in frame.columns]
    if not len(frame) or not len(frame.columns):
        raise ValueError("The selected file has no data rows.")
    if len(frame) > 250_000:
        raise ValueError("The file is over 250,000 rows. Filter it to the city or county first.")
    return frame


def _address_key(address, city, zipcode):
    value = str(address or "").upper()
    for long, short in [("STREET", "ST"), ("ROAD", "RD"), ("AVENUE", "AVE"), ("BOULEVARD", "BLVD"), ("DRIVE", "DR"), ("LANE", "LN"), ("COURT", "CT"), ("CIRCLE", "CIR"), ("PARKWAY", "PKWY"), ("HIGHWAY", "HWY")]:
        value = re.sub(r"\b" + long + r"\b", short, value)
    a, c = norm(value), norm(city)
    z = re.sub(r"\D", "", str(zipcode or ""))[:5]
    return (a, c, z) if a and c else None


def _suggest(columns, terms):
    for col in columns:
        label = norm(col)
        if any(term in label for term in terms):
            return col
    return columns[0]


def suggested_columns(columns):
    columns = list(columns)
    return {
        "address": _suggest(columns, ["SITEADDRESS", "SITUSADDRESS", "PROPERTYADDRESS", "LOCATIONADDRESS", "STREETADDRESS", "ADDRESS"]),
        "city": _suggest(columns, ["SITUSCITY", "PROPERTYCITY", "LOCATIONCITY", "CITY"]),
        "zip": next((c for c in columns if "ZIP" in norm(c) or "POSTAL" in norm(c)), "(none)"),
        "party": _suggest(columns, ["OWNERNAME", "PROPERTYOWNER", "LEGALOWNER", "PERMITTEE", "BUSINESSNAME", "DBA", "NAME"]),
        "account": next((c for c in columns if any(k in norm(c) for k in ["PARCELID", "ACCOUNTNUMBER", "PROPERTYID", "PERMITNUMBER"])), "(none)"),
    }


def match_rows(facilities, frame, mapping, state, source_type, source_url):
    if not public_source(source_url):
        raise ValueError("Use the official public source's HTTPS webpage as the source link.")
    required = ["address", "city", "party"]
    if any(mapping.get(k) not in frame.columns for k in required):
        raise ValueError("Choose address, city, and owner/business columns from the uploaded file.")
    if mapping.get("zip") not in (None, "(none)") and mapping["zip"] not in frame.columns:
        raise ValueError("The selected ZIP column is not in the file.")
    if mapping.get("account") not in (None, "(none)") and mapping["account"] not in frame.columns:
        raise ValueError("The selected parcel/account column is not in the file.")

    by_key = {}; by_no_zip = {}
    for site in facilities:
        if site.get("state") != state:
            continue
        key = _address_key(site.get("address"), site.get("city"), site.get("zip"))
        if key:
            by_key.setdefault(key, []).append(site)
            by_no_zip.setdefault(key[:2], []).append(site)

    source = {}; source_phones = {}
    ambiguous_source = set()
    for _, row in frame.iterrows():
        zipcode = row.get(mapping["zip"], "") if mapping.get("zip") not in (None, "(none)") else ""
        key = _address_key(row.get(mapping["address"], ""), row.get(mapping["city"], ""), zipcode)
        party = str(row.get(mapping["party"], "")).strip()
        if not key or not party:
            continue
        if key in source and norm(source[key][0]) != norm(party):
            ambiguous_source.add(key)
        else:
            account = str(row.get(mapping.get("account"), "")).strip() if mapping.get("account") not in (None, "(none)") else ""
            source[key] = (party, account)
        phone_col = mapping.get("phone")
        if phone_col not in (None, "(none)") and phone_col in frame.columns:
            phone = str(row.get(phone_col, "")).strip()
            if phone:
                source_phones.setdefault(key, set()).add(phone)

    updates, counts = [], {"matched": 0, "ambiguous": 0, "unmatched": 0}
    source_keys = set(source)
    matched_site_keys = set()
    for key, sites in by_key.items():
        source_key = key if key in source_keys else key[:2] + ("",)
        if source_key not in source_keys:
            counts["unmatched"] += 1
            continue
        if source_key in ambiguous_source or len(sites) != 1:
            if source_key in ambiguous_source or (source_key in source and len(sites) != 1):
                counts["ambiguous"] += 1
            continue
        if source_key[2] == "" and len(by_no_zip.get(key[:2], [])) != 1:
            counts["ambiguous"] += 1
            continue
        if source_key[2] and source_key[2] != key[2]:
            continue
        party, account = source[source_key]
        exact_zip = bool(source_key[2]) and bool(sites[0].get("zip"))
        confidence = "Exact address, city, and ZIP" if exact_zip else "Exact address and city; ZIP unavailable"
        patch = {"source_match_confidence": confidence}
        if source_type == "Property owner":
            patch.update(property_owner=party, property_source=source_url, ownership_match="likely")
            if account:
                patch["property_account"] = account
        else:
            patch.update(registered_permittee=party, business_source=source_url, business_match="likely")
            if account:
                patch["business_account"] = account
        phone_col = mapping.get("phone")
        if phone_col not in (None, "(none)") and phone_col in frame.columns:
            values = sorted(source_phones.get(source_key, set()))
            if len(values) == 1 and not sites[0].get("phone"):
                patch.update(phone=values[0], phone_role="Public source contact; role unconfirmed")
        updates.append({"facility_id": sites[0]["facility_id"], "fields": patch})
        counts["matched"] += 1
        matched_site_keys.add(key)
    # Include location rows that had no source key at all in the unmatched count.
    counts["unmatched"] += max(0, len(by_key) - len(matched_site_keys) - counts["ambiguous"] - counts["unmatched"])
    return updates, counts


def apply_enrichment(records, events):
    """Overlay user-approved source matches; fuel snapshots remain untouched."""
    updates = {}
    for event in events:
        if event.get("kind") != "enrichment":
            continue
        for item in event.get("payload", {}).get("updates", []):
            updates.setdefault((event["target"], item["facility_id"]),{}).update(item["fields"])
    for row in records:
        fields = updates.get((row.get("state"), row.get("facility_id")))
        if fields:
            row.update(fields)
            row["public_source_match"] = True
    return records
