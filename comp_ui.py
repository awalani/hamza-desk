"""On-demand nearby station, parcel and sale research."""
from datetime import date
from urllib.parse import urlencode

import pandas as pd
import streamlit as st
from date_display import US_DATE, display_dates
import table_tools

from comp_locations import CENSUS_INFO, address_stamp, load_points
from comp_records import (
    SCOPES, listed_brand, load_properties, load_reported_sales, lookup_comp, map_link, money, nearby_stations, positive_int,
)

COUNTY_LINKS = {
    ("TX", "harris"): ("Harris County deed search", "https://www.cclerk.hctx.net/Applications/WebSearch/RP.aspx"),
    ("AZ", "maricopa"): ("Maricopa sale affidavits", "https://mcassessor.maricopa.gov/page/data_sales/"),
    ("MS", "desoto"): ("DeSoto County land and parcel records", "https://www.desotocountyms.gov/689/Online-Records"),
}
STATE_LINKS = {"GA": ("Georgia deed and PT-61 search", "https://www.gsccca.org/search/")}
LIMIT = 30
TRANSACTIONS = {"Closed sale", "Reported sale", "Recorded transfer"}


def row_data(site, distance, public, evidence, reported=None):
    reported = reported or {}
    matching = [e["payload"] for e in evidence if e["payload"].get("address_stamp") == address_stamp(site)]
    manual_sale = next((row for row in reversed(matching) if row["kind"] != "Site details"), {})
    manual_details = next((row for row in reversed(matching) if row.get("pumps") or row.get("improvements")), {})
    public_date = public.get("recorded_date") or public.get("deed_date") or public.get("sale_date", "")
    reported_date = reported.get("sale_date") or reported.get("announced", "")
    manual_date = manual_sale.get("recorded_date") or manual_sale.get("sale_date", "")
    evidence_by_date = [(public_date, 0, public), (reported_date, 1, reported), (manual_date, 2, manual_sale)]
    sale = max(evidence_by_date, key=lambda item: item[:2])[2] if (public_date or reported_date or manual_date) else public
    kind = sale.get("kind")
    transferred = kind in TRANSACTIONS
    prior = public.get("prior_sale") or {}
    older_prices = [(day, priority, item) for day, priority, item in evidence_by_date
                    if item is not sale and money(item.get("sale_price")) is not None]
    if prior:
        older_prices.append((prior.get("deed_date") or prior.get("sale_date", ""), 0, prior))
    prior = max(older_prices, key=lambda item: item[:2])[2] if older_prices and not money(sale.get("sale_price")) else {}
    return {
        "Station": site["station"],
        "Address": ", ".join(str(site[key]) for key in ("address", "city", "state", "zip") if site.get(key)),
        "Miles": round(distance, 2) if distance is not None else None,
        "Status": kind if transferred else "Deed reference available" if public.get("reference") or public.get("owner_deed") else "No sale on file",
        "Sale price": money(sale.get("sale_price")) if kind in {"Closed sale", "Reported sale"} else None,
        "Sale date": sale.get("sale_date", ""),
        "Recording date": sale.get("recorded_date", ""),
        "Deed date": sale.get("deed_date", ""),
        "Sale announced": sale.get("announced", ""),
        "Prior disclosed price": money(prior.get("sale_price")),
        "Prior price date": prior.get("sale_date") or prior.get("deed_date") or prior.get("announced", ""),
        "Prior sale evidence": prior.get("source", ""),
        "Scope": sale.get("scope", "Scope unavailable") if transferred else "",
        "Buyer on transfer": sale.get("buyer", ""),
        "Seller on transfer": sale.get("seller", ""),
        "Property owner": public.get("property_owner") or site.get("property_owner", ""),
        "Registered operator": site.get("operator", ""),
        "Brand listed in record": site.get("brand") or site.get("fuel_brand") or listed_brand(site),
        "Parcel": public.get("parcel") or site.get("property_account", ""),
        "Land sq ft": public.get("land_sqft") or reported.get("land_sqft"),
        "Building sq ft": public.get("building_sqft") or reported.get("building_sqft"),
        "Year built": public.get("year_built") or reported.get("year_built"),
        "Year improved": public.get("year_improved"),
        "Assessor land value": public.get("land_value"),
        "Assessor improvement value": public.get("improvement_value"),
        "Assessor valuation year": public.get("valuation_year", ""),
        "Improvements": manual_details.get("improvements") or public.get("improvements", ""),
        "Parcel use": public.get("property_use", ""),
        "Dispensers": positive_int(manual_details.get("pumps")) or public.get("pumps"),
        "Tank count": public.get("tank_count") or site.get("active_tank_count"),
        "Tank capacity (gal)": public.get("tank_capacity") or site.get("tank_capacity"),
        "UST installation dates": public.get("ust_install_dates") or site.get("ust_install_dates", ""),
        "Retail evidence": ("Source classified" if site.get("retail_fuel") is True else
                            "Source classifies as non-retail" if site.get("retail_fuel") is False else
                            "Published sale identifies fuel use" if reported else "Unclassified"),
        "Deed / instrument": sale.get("reference") or (public.get("reference", "") if sale is public else ""),
        "Owner deed on file": public.get("owner_deed", ""),
        "Owner record date": public.get("owner_record_date") or site.get("recorded_owner_since", ""),
        "Sale evidence": sale.get("source", "") if transferred or public.get("reference") else "",
        "Sale source": ("Broker entry · " if sale is manual_sale else "") + sale.get("source_label", "") if transferred else "",
        "Property evidence": public.get("property_source") or site.get("property_source") or reported.get("source", ""),
        "Land evidence": public.get("land_source", ""),
        "Dispenser / improvement evidence": manual_details.get("source") or public.get("improvement_source") or public.get("equipment_source", ""),
        "Tank evidence": public.get("tank_source") or site.get("ust_source", ""),
        "Fuel evidence": site.get("fuel_source", ""),
        "Notes": sale.get("note", ""),
        "Map": map_link(site),
    }


COMP_LINKS = ("Map", "Sale evidence", "Prior sale evidence", "Property evidence", "Land evidence",
              "Dispenser / improvement evidence", "Tank evidence", "Fuel evidence", "Location evidence")
COMP_AMOUNTS = ("Sale price", "Prior disclosed price", "Assessor land value", "Assessor improvement value")
COMP_DATES = ("Sale date", "Recording date", "Deed date", "Sale announced", "Prior price date", "Owner record date")
COMP_DETAIL_STATE = "broker_comp_detail"


def show_comp_detail(row, key):
    title, back = st.columns([3, 1])
    title.subheader(row["Station"])
    back.button("Back to comps", key=key + "-back", on_click=st.session_state.pop, args=(COMP_DETAIL_STATE, None))
    st.caption(row["Address"])
    if row.get("Map"):
        st.link_button("Open property map", row["Map"], key=key + "-map")
    left, right = st.columns(2)
    sections = (
        (left, "Ownership & sale", ("Status", "Property owner", "Registered operator", "Buyer on transfer",
                                    "Seller on transfer", "Sale price", "Sale date", "Recording date", "Deed date",
                                    "Sale announced", "Scope", "Deed / instrument", "Owner deed on file",
                                    "Owner record date", "Prior disclosed price", "Prior price date", "Sale source", "Notes")),
        (right, "Property & equipment", ("Miles", "Brand listed in record", "Parcel", "Land sq ft", "Building sq ft",
                                         "Year built", "Year improved", "Improvements", "Parcel use", "Dispensers",
                                         "Tank count", "Tank capacity (gal)", "UST installation dates", "Retail evidence",
                                         "Assessor land value", "Assessor improvement value", "Assessor valuation year")),
    )
    for column, label, fields in sections:
        with column:
            st.markdown("**" + label + "**")
            if row.get("Sale price") is None and column is left:
                st.caption("Sale price unavailable")
            table_tools.detail_fields({field: row.get(field) for field in fields}, money=COMP_AMOUNTS)
    with st.expander("Source links", expanded=True):
        table_tools.detail_fields({field: row.get(field) for field in COMP_LINKS if field != "Map"})


def show_table(records, mode, key):
    if not records:
        st.caption("No matching rows in this selection.")
        return
    by_id = {row["_detail_id"]: row for row in records}
    detail_key = key + "-selected"
    view, active = st.session_state.get(COMP_DETAIL_STATE, (None, None))
    if view == detail_key and active in by_id:
        with st.container(border=True):
            show_comp_detail(by_id[active], detail_key)
        return
    first = ["Station", "Address", "Miles", "Map", "Status", "Sale price"]
    if mode == "Sales & transfers":
        first += ["Sale date", "Recording date", "Buyer on transfer", "Seller on transfer", "Scope", "Sale evidence"]
    columns = ["_detail_id", *first] + [field for field in records[0] if field not in first and not field.startswith("_")
                       and any(row[field] not in (None, "") for row in records)]
    area = st.empty()
    with area.container():
        st.caption("Double-click a row or choose Open to see that property’s details.")
        active = table_tools.read_only_grid(pd.DataFrame(records, columns=columns), key + "-grid",
                                           inline_details=False, links=COMP_LINKS, money=COMP_AMOUNTS, dates=COMP_DATES)
    if active in by_id:
        st.session_state[COMP_DETAIL_STATE] = (detail_key, active)
        with area.container(border=True):
            show_comp_detail(by_id[active], detail_key)


def render_comps(root, subject, stations_for, reviews, write, key):
    key += subject["facility_id"] + "-"
    state = subject["state"]
    radius_col, view_col = st.columns(2)
    radius = radius_col.selectbox("Radius (miles)", [1, 3, 5, 10, 25], index=1, key=key + "radius")
    mode = view_col.selectbox("Show", ("Nearby stations", "Sales & transfers"), key=key + "view")
    years = 0
    price_only = False
    if mode == "Sales & transfers":
        date_col, price_col = st.columns(2)
        years = date_col.selectbox("Transaction age", [0, 3, 5, 10], key=key + "years",
                                   format_func=lambda value: f"Past {value} years" if value else "Any year")
        price_only = price_col.checkbox("Only rows with a sourced price", key=key + "price")
    current = date.today()
    cutoff = f"{current.year - years:04d}-{current.month:02d}-{current.day:02d}" if years else ""
    broader = st.checkbox("Include all unclassified fuel facilities", key=key + "broader")
    try:
        points = load_points(root / "data" / "comps" / f"{state}.json.gz")
        properties = load_properties(root, state)
        equipment = load_properties(root, state, "equipment")
        reported = load_reported_sales(root, state)
    except (OSError, ValueError, KeyError):
        st.warning("A comp data file is temporarily unavailable. Showing the imported station records.")
        points, properties, equipment, reported = {}, {}, {}, {}
    center, nearby, local, mapped, eligible = nearby_stations(subject, stations_for(state), points, radius, broader, reported)
    if center:
        st.caption(f"{len(nearby):,} matching sites within {radius} miles. Distances are approximate, straight-line, and within {state}. "
                   f"{mapped:,} of {eligible:,} eligible sites in the state have mapped locations.")
        if local and st.checkbox("Include same-city sites with unknown distance", key=key + "city"):
            nearby += local
    else:
        st.caption("No reliable coordinates are on file for this station. Showing same-city records with distance left blank.")
        nearby = local
    st.caption("The default includes source-classified retail sites and likely retail fuel sites. Blank sale prices are unavailable. Use the grid’s full-screen button to see more columns.")
    sites = [(subject, 0 if center else None), *nearby]
    rows = []
    for site, distance in sites:
        target = state + ":" + site["facility_id"]
        public = {**lookup_comp(site, properties), **lookup_comp(site, equipment)}
        row = row_data(site, distance, public, reviews.get(target, []), lookup_comp(site, reported))
        row["_detail_id"] = target
        point_record = points.get(site["facility_id"], ())
        row["Location evidence"] = (point_record[3] if len(point_record) > 3 else CENSUS_INFO) if distance is not None else ""
        if site is subject:
            row["Station"] = "Subject · " + row["Station"]
        if mode == "Nearby stations" or row["Status"] in TRANSACTIONS | {"Deed reference available"}:
            day = row["Recording date"] or row["Deed date"] or row["Sale date"] or row["Sale announced"]
            if price_only and row["Sale price"] is None:
                day = row["Prior price date"]
            if cutoff and (not day or day < cutoff[:len(day)]):
                continue
            if price_only and row["Sale price"] is None and row["Prior disclosed price"] is None:
                continue
            for field in (*COMP_DATES, "UST installation dates"):
                row[field] = display_dates(row[field])
            rows.append(row)
    if mode == "Sales & transfers":
        priced = sum(row["Sale price"] is not None or row["Prior disclosed price"] is not None for row in rows)
        st.caption(f"{len(rows):,} sales or transfer records · {priced:,} with a sourced price")
    page = 1
    if len(rows) > LIMIT:
        page_count = (len(rows) + LIMIT - 1) // LIMIT
        page = st.number_input("Comp table page", min_value=1, max_value=page_count, key=f"{key}page-{page_count}")
    show_table(rows[(page - 1) * LIMIT:page * LIMIT], mode, key)
    if rows:
        from core import safe_csv
        st.download_button("Download comp table", safe_csv([{field: value for field, value in row.items()
                                                           if not field.startswith("_")} for row in rows]),
                           "station-comps.csv", "text/csv", key=key + "csv")
    if mode == "Sales & transfers" and not rows:
        st.caption("No sourced sales or transfers are on file for these stations. The nearby station list is still available.")
    county = "".join(char for char in subject.get("county", "").casefold() if char.isalnum())
    label, url = COUNTY_LINKS.get((state, county), STATE_LINKS.get(state, ("", "")))
    if not url:
        label = "Find official county property records"
        url = "https://www.google.com/search?" + urlencode({"q": f"{subject.get('county') or subject['city']} {state} county assessor parcel recorder deeds official"})
    st.link_button(label, url, key=key + "county")
    st.link_button("Location data method", CENSUS_INFO, key=key + "method")
    if st.toggle("Add sourced sale, transfer or site details", key=key + "add"):
        options = [site for site, _ in sites[:LIMIT]]
        index = st.selectbox("Station for this evidence", range(len(options)), key=key + "site",
                             format_func=lambda i: f"{options[i]['station']} · {options[i]['address']}")
        comp_form(options[index], write, key + "review-" + options[index]["facility_id"])


def comp_form(site, write, key):
    with st.form(key):
        kind = st.selectbox("Record type", ("Closed sale", "Recorded transfer", "Site details"))
        c1, c2 = st.columns(2)
        low, high = date(1900, 1, 1), date.today()
        sale = c1.date_input("Sale date", value=None, min_value=low, max_value=high, format=US_DATE)
        recorded = c2.date_input("Recording date", value=None, min_value=low, max_value=high, format=US_DATE)
        price = c1.text_input("Closed sale price ($)", max_chars=30)
        scope = c2.selectbox("What changed hands", SCOPES)
        buyer = c1.text_input("Buyer or grantee", max_chars=250)
        seller = c2.text_input("Seller or grantor", max_chars=250)
        source_label = c1.text_input("Source name", placeholder="County recorder, CoStar, closing release", max_chars=180)
        source = c2.text_input("Evidence link", placeholder="https://", max_chars=1000)
        reference = st.text_input("Deed or transaction reference", max_chars=200)
        with st.expander("Equipment and improvements"):
            pumps = st.text_input("Documented dispenser count", max_chars=3)
            improvements = st.text_input("Documented improvements", placeholder="Canopy, car wash, extra building", max_chars=500)
        note = st.text_area("Notes", max_chars=2000)
        if st.form_submit_button("Save comp evidence", type="primary"):
            payload = dict(address_stamp=address_stamp(site), kind=kind, source=source.strip(),
                           source_label=source_label.strip(), reference=reference.strip(),
                           sale_date=sale.isoformat() if sale else "", recorded_date=recorded.isoformat() if recorded else "",
                           buyer=buyer.strip(), seller=seller.strip(), sale_price=price.strip(), scope=scope,
                           pumps=pumps.strip(), improvements=improvements.strip(), note=note.strip())
            if write("comp_review", site["state"] + ":" + site["facility_id"], payload):
                st.session_state.suite_message = "Comp evidence saved."
                st.rerun()
