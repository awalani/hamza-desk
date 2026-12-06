"""Supplement station locations and tank details from official state sources."""
import argparse
from collections import defaultdict
import csv
from datetime import datetime, timedelta, timezone
import io
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from comp_locations import address_stamp, coordinates, load_points
from comp_records import positive_int
from fuel_sources import arcgis, get, install_date, text, workbook
from source_match import _address_key
from update_comp_properties import station_rows, write_snapshot

AZ = "https://services.arcgis.com/SzoH1oFM2apCSkx3/arcgis/rest/services/UST/FeatureServer/0"
NM = "https://mercator.env.nm.gov/server/rest/services/pstb/petroleum_storage_tank_facilities/FeatureServer/1"
OK = "https://gis.occ.ok.gov/server/rest/services/Hosted/Facilities/FeatureServer/0"
MS = "https://opcgis.deq.state.ms.us/muster/MUSTERWeb/muster_export/USTinfo.csv"
GA = "https://epd.georgia.gov/document/document/ust-data-all-counties-2/download"
TX = "https://www.tceq.texas.gov/assets/public/admin/data/docs/pst_fac.txt"


def dms(row, axis):
    try:
        degree, minute, second = (float(row[f"{axis}_{part}"] or 0) for part in ("DEGREE", "MINUTES", "SECONDS"))
        if abs(degree) > 0 and 0 <= minute < 60 and 0 <= second < 60:
            result = abs(degree) + minute / 60 + second / 3600
            return -result if axis == "LONGITUDE" else result
    except (ValueError, TypeError, KeyError):
        pass
    return None


def details(state, cache):
    if state == "AZ":
        for row in arcgis(AZ, where="STATUS='Open'"):
            installed = row["INSTALL_DT"]
            if isinstance(installed, (int, float)):
                try:
                    installed = datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=installed)
                    if not 1900 <= installed.year <= datetime.now(timezone.utc).year:
                        installed = None
                except (ValueError, OverflowError):
                    installed = None
            yield (row["FACILITY"], row["ADDRESS"], row["CITY"], row["ZIP_CODE"], row["LONGITUDE"],
                   row["LATITUDE"], row["TANK_NUM"], None, install_date(installed), None)
    elif state == "OK":
        for row in arcgis(OK, where="active_ust_tank_count > 0 OR active_ast_tank_count > 0"):
            yield (row["facility_number"], row["address1"], row["city"], row["zip_code"], row["longitude"],
                   row["latitude"], None, None, "", positive_int(row["active_ust_tank_count"]))
    elif state == "NM":
        for row in arcgis(NM, where="UST_CURR_IN_USE > 0"):
            yield (row["FACILITY_ID"], row["ADDRESS1"], row["CITY"], row["ZIP"], row["LON"],
                   row["LAT"], None, None, "", positive_int(row["UST_CURR_IN_USE"]))
    elif state == "MS":
        for row in csv.DictReader(io.StringIO(get(MS).content.decode("utf-8-sig", errors="replace"))):
            if row["TankStatus"] == "Currently In Use":
                yield (row["FACILITY_ID"], row["LocAddr"], row["LocCity"], row["LocZip"], dms(row, "LONGITUDE"),
                       dms(row, "LATITUDE"), row["TANK_INDEX"], positive_int(row["TANKCAPACITY"]),
                       install_date(row["DATEINSTALLEDTANK"]), None)
    elif state == "GA":
        path = cache / "GA-comp-tanks.xlsx"
        path.write_bytes(get(GA).content)
        for row in workbook(path):
            if row["Tank Status"] == "Currently in Use":
                yield (row["Facility ID"], row["Facility Street Address"], row["Facility City"], "", None, None,
                       row["UST Legacy Tank No."], positive_int(row["Tank Capacity"]),
                       install_date(row["Tank Installation Date"]), None)
    else:
        for row in get(TX).text.splitlines():
            if len(row) >= 1318 and row[129:159].strip() == "ACTIVE":
                yield (row[23:29].strip(), row[170:220].strip(), row[220:250].strip(), row[252:257].strip(),
                       None, None, None, None, "", positive_int(row[162:166]))


SOURCES = {"AZ": AZ, "OK": OK, "NM": NM, "MS": MS, "GA": GA, "TX": TX}


def enrich(state, cache):
    sites = {row["facility_id"]: row for row in station_rows(state)}
    asset, points = defaultdict(dict), defaultdict(set)
    for fid, address, city, zipcode, lon, lat, tank, capacity, day, count in details(state, cache):
        fid = text(fid)
        site = sites.get(fid)
        if not site:
            continue
        a = _address_key(address, city, zipcode)
        b = _address_key(site["address"], site["city"], site["zip"])
        if not a or not b or a[:2] != b[:2] or (a[2] and b[2] and a[2] != b[2]):
            continue
        point = coordinates(lon, lat)
        if point:
            points[fid].add(point)
        item = asset[fid]
        if tank:
            item.setdefault("tanks", defaultdict(set))[str(tank)].add(capacity)
        if day:
            item.setdefault("dates", set()).add(day)
        if count:
            item["tank_count"] = count
    folder = ROOT / "data" / "comps"
    path = folder / f"{state}.json.gz"
    saved_points = load_points(path)
    updated = 0
    for fid, options in points.items():
        if len(options) == 1:
            saved_points[fid] = [address_stamp(sites[fid]), *next(iter(options)), SOURCES[state]]
            updated += 1
    if updated:
        write_snapshot(path, {"points": saved_points})
    output = {}
    for fid, item in asset.items():
        tanks = item.get("tanks", {})
        capacities = [next(iter(values)) for values in tanks.values() if len(values) == 1 and None not in values]
        fields = {
            "tank_count": item.get("tank_count") or len(tanks) or None,
            "tank_capacity": sum(capacities) if capacities and len(capacities) == len(tanks) else None,
            "ust_install_dates": "; ".join(sorted(item.get("dates", ()))),
        }
        if any(fields.values()):
            output[fid] = dict(**fields, tank_source=SOURCES[state], address_stamp=address_stamp(sites[fid]))
    if output:
        write_snapshot(folder / f"{state}-equipment.json.gz", {"properties": output})
    print(state, "locations from state records:", updated, "stations with equipment fields:", len(output), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("states", nargs="+", choices=SOURCES)
    args = parser.parse_args()
    args.cache.mkdir(parents=True, exist_ok=True)
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(lambda code: enrich(code, args.cache), args.states))
