"""Build station-only extracts from verified county releases; run outside Streamlit."""
import argparse
from collections import defaultdict
import csv
import gzip
import io
import json
import re
import sys
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from comp_locations import address_stamp
from comp_records import known_date, money, positive_int
from source_match import _address_key

HCAD = "https://hcad.org/pdata/pdata-property-downloads.html"
HARRIS_DEEDS = "https://www.cclerk.hctx.net/Applications/WebSearch/RP.aspx"
MARICOPA = "https://data-maricopa.opendata.arcgis.com/datasets/936bbba512bf4c368618cc6e79e64668/about"
MARICOPA_SALES = "https://data-maricopa.opendata.arcgis.com/datasets/f3484c72a938497286adc4e5de7e9963/about"
MARICOPA_LAND = "https://data-maricopa.opendata.arcgis.com/datasets/efa5c41c405e432e9162459ad2589d16/about"


def members(path, pattern, delimiter, want=None):
    with ZipFile(path) as archive:
        filenames = [name for name in archive.namelist() if re.fullmatch(pattern, name, re.I)]
        if not filenames:
            raise ValueError(f"No matching member in {path.name}.")
        for name in filenames:
            with io.TextIOWrapper(archive.open(name), encoding="cp1252", errors="replace", newline="") as file:
                reader = csv.reader(file, delimiter=delimiter, quoting=csv.QUOTE_NONE)
                fields = next(reader)
                for row in reader:
                    if len(row) >= len(fields) and (want is None or row[0].strip() in want):
                        yield dict(zip(fields, row))


def app_address(site):
    return _address_key(site["address"], site["city"], site.get("zip"))


def date_year(value):
    year = positive_int(value)
    return year if year and 1800 <= year <= 2100 else None


def harris(sites, folder):
    site_addresses = {app_address(site) for site in sites if app_address(site) and site.get("zip")}
    known_path = ROOT / "data" / "dataset.json"
    known = {site["facility_id"]: site for site in json.loads(known_path.read_text(encoding="utf8"))["records"]
             if site.get("state") == "TX" and site.get("property_account")}
    checked_ids = {site["property_account"] for site in known.values()}
    property_archive = folder / "harris-property.zip"
    addresses, details = defaultdict(set), {}
    for row in members(property_archive, r"real_acct\.txt", "\t"):
        if row["str_unit"].strip():
            continue
        account = row["acct"].strip()
        key = _address_key(row["site_addr_1"], row["site_addr_2"], row["site_addr_3"])
        if key not in site_addresses and account not in checked_ids:
            continue
        addresses[key].add(account)
        details[account] = {
            "parcel": account, "land_sqft": positive_int(row["land_ar"]),
            "building_sqft": positive_int(row["bld_ar"]), "year_improved": date_year(row["yr_impr"]),
            "land_value": money(row["land_val"]), "improvement_value": (money(row["bld_val"]) or 0) + (money(row["x_features_val"]) or 0) or None,
            "valuation_year": row["yr"].strip(),
            "owner_record_date": known_date(row["new_own_dt"].strip()),
            "property_source": HCAD,
        }
    matched = {}
    for site in sites:
        reviewed = known.get(site["facility_id"], {})
        account = reviewed.get("property_account") if reviewed and app_address(reviewed) == app_address(site) else None
        candidates = addresses.get(app_address(site), set())
        if account not in details:
            account = next(iter(candidates)) if len(candidates) == 1 else None
        if account:
            matched[site["facility_id"]] = account
    accounts = set(matched.values())
    print(f"Harris: {len(accounts):,} unambiguous parcels", flush=True)
    owners, deeds = defaultdict(set), defaultdict(set)
    for row in members(property_archive, r"owners\.txt", "\t", accounts):
        if row["name"].strip():
            owners[row["acct"].strip()].add(row["name"].strip())
    for row in members(property_archive, r"deeds\.txt", "\t", accounts):
        reference = row["clerk_id"].strip()
        day = known_date(row["dos"].strip())
        if day and reference:
            deeds[row["acct"].strip()].add((day, reference))
    buildings_archive = folder / "harris-buildings.zip"
    built = defaultdict(list)
    for row in members(buildings_archive, r"building_other\.txt", "\t", accounts):
        year = date_year(row["date_erected"])
        if year:
            built[row["acct"].strip()].append((positive_int(row["bld_num"]) or 999, year))
    features, pumps = defaultdict(set), defaultdict(list)
    for row in members(buildings_archive, r"extra_features\.txt", "\t", accounts):
        name = row["l_dscr"].strip()
        account = row["acct"].strip()
        if re.search(r"CANOPY|CAR WASH|DISPENSER|GAS PUMP|FUEL PUMP", name, re.I):
            features[account].add(name)
        if re.search(r"\b(?:FUEL|GAS(?:OLINE)?) (?:DISPENSER|PUMP)\b", name, re.I):
            units = positive_int(row["uts"])
            if units and units <= 64:
                pumps[account].append(units)
    for account in accounts:
        detail = details[account]
        if built[account]:
            detail["year_built"] = min(built[account])[1]
        detail["property_owner"] = "; ".join(sorted(owners[account]))
        if deeds[account]:
            day = max(value[0] for value in deeds[account])
            references = sorted({ref for recorded, ref in deeds[account] if recorded == day})
            detail.update(kind="Recorded transfer", sale_date=day, reference="; ".join(references),
                          source=HARRIS_DEEDS, source_label="HCAD deed index · look up instrument",
                          note="Date reported by HCAD. Review the deed to identify the transfer type and buyer.")
        if features[account]:
            detail["improvements"] = "; ".join(sorted(features[account]))
            detail["improvement_source"] = HCAD
        if pumps[account]:
            detail["pumps"] = sum(pumps[account])
            detail["equipment_source"] = HCAD
    return {site["facility_id"]: {**details[matched[site["facility_id"]]], "address_stamp": address_stamp(site)}
            for site in sites if site["facility_id"] in matched}


def maricopa(sites, folder):
    site_addresses = {app_address(site) for site in sites if app_address(site) and site.get("zip")}
    addresses, details = defaultdict(set), {}
    secured_archive = folder / "secured.zip"
    for row in members(secured_archive, r"Data/Secured_Master_BK\d+\.txt", "|"):
        if row["SitusUnitNumber"].strip() or row["PropertyType"].strip().upper() != "COMMERCIAL":
            continue
        key = _address_key(row["SitusAddress"], row["SitusCity"], row["SitusPostalCode"])
        if key not in site_addresses:
            continue
        account = row["FolioKey"].strip()
        if not re.fullmatch(r"[0-9A-Z]{8,11}", account):
            continue
        addresses[key].add(account)
        details[account] = {
            "parcel": account, "building_sqft": positive_int(row["TotalSqFt"]),
            "year_built": date_year(row["ConstrYear"]), "property_owner": row["OwnerName"].strip(),
            "land_value": money(row["LandValue"]), "improvement_value": money(row["ImprovementValue"]),
            "property_source": MARICOPA,
            "owner_record_date": known_date(row["DeedDate"].strip()),
            "owner_deed": row["DeedNumber"].strip(),
        }
        day, price = known_date(row["SaleDate"].strip()), money(row["SalePrice"])
        if day and price and price >= 1000:
            details[account].update(kind="Reported sale", sale_date=day, sale_price=price,
                                    source=details[account]["property_source"], source_label="Maricopa Secured Master",
                                    note="Assessor-reported sale. Confirm the transaction scope and market terms.")
    matched = {site["facility_id"]: next(iter(addresses[app_address(site)])) for site in sites
               if len(addresses.get(app_address(site), ())) == 1}
    accounts = set(matched.values())
    print(f"Maricopa: {len(accounts):,} unambiguous commercial parcels", flush=True)
    land_archive = folder / "land.zip"
    if land_archive.exists():
        land = defaultdict(set)
        for row in members(land_archive, r"Data/Land_Components\.txt", "|", accounts):
            area = positive_int(row["LANDSQUAREFEET"])
            if area:
                land[row["PARCELNUMBER"].strip()].add(area)
        for account, areas in land.items():
            if len(areas) == 1:
                details[account].update(land_sqft=next(iter(areas)), land_source=MARICOPA_LAND)
    latest, priced = defaultdict(dict), defaultdict(dict)
    for row in members(folder / "affidavits.zip", r"Data/Sales_Affidavits\.txt", "|", accounts):
        account = row["PARCELNUMBER"].strip()
        deed = row["DEEDNUMBER"].strip()
        day = known_date(row["DEEDDATE_MMDDYYYY"].strip())
        if not day or not deed or not row["GRANTEEOWNERNAME"].strip():
            continue
        price = money(row["SALEPRICE"])
        flags = []
        if row["MULTIPARCELINDICATOR"].upper() in {"Y", "YES", "1"}:
            flags.append("Reported amount covers multiple parcels.")
        if row["PARTIALINTERESTINDICATOR"].upper() in {"Y", "YES", "1"}:
            flags.append("Partial interest.")
        if row["BUY_SELLRELATIONSHIPINDICATOR"].upper() in {"Y", "YES", "1"}:
            flags.append("Related-party transfer.")
        if row["PERSONALPROPERTYINDICATOR"].upper() in {"Y", "YES", "1"}:
            flags.append("Personal property reported.")
        note = " ".join(flags + [row["ASSESSORCODEDESCRIPTION"].strip()]).strip()
        sale = dict(kind="Reported sale" if price and price >= 1000 else "Recorded transfer",
                    sale_date=known_date(row["SALEDATE_MMYYYY"].strip()), deed_date=day,
                    sale_price=price if price and price >= 1000 else None,
                    reference=deed, buyer=row["GRANTEEOWNERNAME"].strip(), seller=row["GRANTOROWNERNAME"].strip(),
                    source=MARICOPA_SALES, source_label="Maricopa sales affidavit", note=note)
        if flags and flags[0].startswith("Reported amount covers"):
            sale["scope"] = "Portfolio / multiple parcels"
        if price and price >= 1000 and day > priced[account].get("deed_date", ""):
            priced[account] = sale
        if day > latest[account].get("deed_date", ""):
            latest[account] = sale
    for account, sale in latest.items():
        detail = details[account]
        if sale["deed_date"] >= detail.get("sale_date", ""):
            if not sale["sale_price"]:
                if priced[account].get("deed_date", "") >= detail.get("sale_date", ""):
                    previous = priced[account]
                else:
                    previous = detail if detail.get("sale_price") else {}
                if previous:
                    detail["prior_sale"] = {key: previous[key] for key in ("sale_date", "deed_date", "sale_price", "source")
                                            if key in previous}
            detail.update(sale)
    return {site["facility_id"]: {**details[matched[site["facility_id"]]], "address_stamp": address_stamp(site)}
            for site in sites if site["facility_id"] in matched}


def station_rows(state):
    with gzip.open(ROOT / "data" / "fuel" / f"{state}.json.gz", "rt", encoding="utf8") as file:
        return json.load(file)["records"]


def write_snapshot(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    with gzip.open(temporary, "wt", encoding="utf8", compresslevel=7) as file:
        json.dump(data, file, separators=(",", ":"))
    temporary.replace(path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--downloads", type=Path, required=True)
    parser.add_argument("--states", nargs="+", choices=("TX", "AZ"), default=("TX", "AZ"))
    args = parser.parse_args()
    adapters = (("TX", "Harris", harris), ("AZ", "Maricopa", maricopa))
    for code, county, build in adapters:
        if code not in args.states:
            continue
        sites = [site for site in station_rows(code) if site["county"] == county]
        result = build(sites, args.downloads)
        if not result:
            raise ValueError(f"No county matches for {county}. Previous file retained.")
        counts = {key: sum(bool(value.get(key)) for value in result.values())
                  for key in ("sale_price", "buyer", "year_built", "land_sqft", "improvements", "pumps", "sale_date")}
        print(code, len(result), counts, flush=True)
        write_snapshot(ROOT / "data" / "comps" / f"{code}-properties.json.gz", {"properties": result})
