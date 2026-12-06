"""Extract public DeKalb and DeSoto parcels for matching imported fuel sites."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import sys
from urllib.parse import urlencode, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from comp_locations import address_stamp, coordinates, load_points, miles_between, station_point
from comp_records import positive_int
from fuel_sources import arcgis
from source_match import _address_key
from update_comp_properties import app_address, station_rows, write_snapshot

DEKALB = "https://dcgis.dekalbcountyga.gov/hosted/rest/services/PropertyAppraisal/Parcels_IASWorld/MapServer/0"
DESOTO = "https://gis.desotocountyms.gov/arcgis/rest/services/CountyWebMap/County_Web_Map/MapServer/29"


def house_number(site):
    match = re.match(r"^\s*(\d+)\b", site["address"])
    return match.group(1) if match else None


def parcel_url(layer, row, fields):
    return layer + "/query?" + urlencode({"objectIds": row["OBJECTID"], "outFields": fields,
                                          "returnGeometry": "false", "f": "pjson"})


def acres_to_sqft(value):
    try:
        return positive_int(float(value) * 43560)
    except (TypeError, ValueError):
        return None


def prefixes(sites):
    return sorted({(house_number(site), match.group(1)) for site in sites
                   if (match := re.match(r"^\s*\d+\s+([A-Z0-9-]+)", site["address"].upper()))})


def dekalb(sites, _, _points):
    fields = "OBJECTID,PARCELID,ADDRESS_NUMBER,FULL_STREET_NAME,CITY,ZIP,UNIT_NO,OWNERNME1,OWNERNME2,BLDGAREA,ACREAGE,USEDSCRP"
    where = " OR ".join(f"UPPER(SITEADDRESS) LIKE '{number} {street}%'" for number, street in prefixes(sites))
    if not where:
        return {}
    by_street = defaultdict(dict)
    for row in arcgis(DEKALB, fields, where):
        if str(row["UNIT_NO"] or "").strip() or not row["PARCELID"] or not row["FULL_STREET_NAME"]:
            continue
        key = _address_key(f"{row['ADDRESS_NUMBER']} {row['FULL_STREET_NAME']}", row["CITY"], row["ZIP"])
        if key:
            by_street[key[:2]][row["PARCELID"]] = (key[2], row)
    result = {}
    for site in sites:
        address = app_address(site)
        matches = [row for zip_code, row in by_street[address[:2]].values() if not address[2] or address[2] == zip_code]
        if len(matches) != 1:
            continue
        row = matches[0]
        result[site["facility_id"]] = dict(
            address_stamp=address_stamp(site), parcel=row["PARCELID"], land_sqft=acres_to_sqft(row["ACREAGE"]),
            building_sqft=positive_int(row["BLDGAREA"]), property_use=row["USEDSCRP"] or "",
            property_owner="; ".join(filter(None, (row["OWNERNME1"], row["OWNERNME2"]))),
            property_source=parcel_url(DEKALB, row, fields),
        )
    return result


def desoto(sites, _, points):
    fields = "OBJECTID,PIN,FULL_ADDR,ACREAGE,OWNER_NAME,SECOND_OWNER,DEED_BOOK1,DEED_PAGE1,WD_Link,X,Y"
    where = " OR ".join(f"UPPER(FULL_ADDR) LIKE '{number} {street}%'" for number, street in prefixes(sites))
    if not where:
        return {}
    by_street = defaultdict(dict)
    for row in arcgis(DESOTO, fields, where):
        key = _address_key(row["FULL_ADDR"], "DeSoto", "")
        if key and row["PIN"]:
            by_street[key[0]][row["PIN"]] = row
    result = {}
    for site in sites:
        center = station_point(site, points)
        street = app_address(site)[0]
        candidates = by_street[street].values()
        matches = [row for row in candidates if center and coordinates(row["X"], row["Y"])
                   and miles_between(center, coordinates(row["X"], row["Y"])) <= .25]
        if len(matches) != 1:
            continue
        row = matches[0]
        detail = dict(
            address_stamp=address_stamp(site), parcel=row["PIN"].strip(), land_sqft=acres_to_sqft(row["ACREAGE"]),
            property_owner="; ".join(filter(None, (row["OWNER_NAME"], row["SECOND_OWNER"]))),
            property_source=parcel_url(DESOTO, row, fields),
        )
        if row["DEED_BOOK1"] and row["DEED_PAGE1"]:
            url = urlsplit(row["WD_Link"] or "")
            if url.scheme == "https" and url.hostname == "landrecords.desotocountyms.gov":
                detail["source"] = row["WD_Link"]
                detail["source_label"] = "DeSoto County deed index"
                detail["reference"] = f"Book {row['DEED_BOOK1']} / Page {row['DEED_PAGE1']}"
        result[site["facility_id"]] = detail
    return result


def build(state, county, adapter):
    sites = defaultdict(list)
    for site in station_rows(state):
        number = house_number(site)
        if number and app_address(site) and re.sub("[^A-Z]", "", site["county"].upper()) == county:
            sites[number].append(site)
    numbers = sorted(sites)
    if not numbers:
        raise ValueError(f"No station addresses for {county}.")
    points = load_points(ROOT / "data" / "comps" / f"{state}.json.gz") if state == "MS" else {}
    batches = [numbers[start:start + 25] for start in range(0, len(numbers), 25)]
    result = {}
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs = [pool.submit(adapter, [site for number in batch for site in sites[number]], batch, points) for batch in batches]
        for job in jobs:
            result.update(job.result())
    if not result:
        raise ValueError(f"No verified parcel matches for {county}. Previous file retained.")
    print(state, county, len(result), "parcel matches", flush=True)
    write_snapshot(ROOT / "data" / "comps" / f"{state}-properties.json.gz", {"properties": result})


if __name__ == "__main__":
    for state, county, adapter in (("GA", "DEKALB", dekalb), ("MS", "DESOTO", desoto)):
        build(state, county, adapter)
