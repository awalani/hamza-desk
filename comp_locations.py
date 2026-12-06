"""Match station addresses to public coordinates and measure straight-line distance."""
import csv
import gzip
import hashlib
import io
import json
import re
from math import asin, cos, radians, sin, sqrt

import requests

CENSUS = "https://geocoding.geo.census.gov/geocoder/locations/addressbatch"
CENSUS_INFO = "https://www.census.gov/data/developers/data-sets/Geocoding-services.html"


def address_stamp(site):
    fields = (str(site.get(key) or "").upper().strip() for key in ("address", "city", "state", "zip"))
    return hashlib.sha256("|".join(fields).encode()).hexdigest()[:16]


def coordinates(lon, lat):
    try:
        lon, lat = float(lon), float(lat)
    except (TypeError, ValueError):
        return None
    if -127 <= lon <= -64 and 23 <= lat <= 51:
        return round(lon, 6), round(lat, 6)
    return None


def census_points(sites):
    by_id = {str(index): site for index, site in enumerate(sites) if re.match(r"^\s*\d", site.get("address", ""))}
    if not by_id:
        return {}
    file = io.StringIO()
    writer = csv.writer(file)
    for key, site in by_id.items():
        writer.writerow([key, site["address"], site["city"], site["state"], site.get("zip", "")])
    response = requests.post(CENSUS, data={"benchmark": "Public_AR_Current"},
                             files={"addressFile": ("stations.csv", file.getvalue(), "text/csv")}, timeout=(10, 175))
    response.raise_for_status()
    rows = [row for row in csv.reader(io.StringIO(response.text)) if row]
    if len(rows) != len(by_id) or {row[0] for row in rows} != set(by_id):
        raise ValueError("The Census geocoder returned an incomplete or unexpected response.")
    result = {}
    for row in rows:
        if len(row) < 6 or row[2:4] != ["Match", "Exact"]:
            continue
        site = by_id[row[0]]
        address = [part.strip() for part in row[4].rsplit(",", 2)]
        if len(address) != 3 or address[1] != site["state"]:
            continue
        zip_code = site.get("zip", "")[:5]
        if zip_code and zip_code != address[2][:5]:
            continue
        point = coordinates(*row[5].split(",")) if row[5].count(",") == 1 else None
        if point:
            result[site["facility_id"]] = [address_stamp(site), *point]
    return result


def load_points(path):
    if not path.exists():
        return {}
    with gzip.open(path, "rt", encoding="utf8") as file:
        return json.load(file)["points"]


def station_point(site, points):
    point = points.get(site["facility_id"])
    if point and point[0] == address_stamp(site):
        return coordinates(point[1], point[2])
    return None


def miles_between(origin, destination):
    lon1, lat1 = map(radians, origin)
    lon2, lat2 = map(radians, destination)
    square = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return 2 * 3958.76 * asin(sqrt(min(1, square)))
