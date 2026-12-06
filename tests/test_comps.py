from pathlib import Path

import pytest

from comp_locations import address_stamp, station_point
from comp_records import lookup_comp, nearby_stations
from comp_ui import row_data
from storage import make_event, missing_backup_events

ROOT = Path(__file__).parents[1]


def site(fid, address, *, name="Circle K", retail=True, city="Phoenix", state="AZ"):
    return {"facility_id": fid, "state": state, "station": name, "address": address, "city": city,
            "zip": "85040", "retail_fuel": retail, "operator": "Example Operator"}


def test_nearby_excludes_duplicate_and_nonretail_and_has_city_fallback():
    subject = site("1", "100 Main St")
    next_site = site("2", "102 Main St")
    duplicate = site("3", "102 MAIN ST", retail=None)
    far = site("4", "104 Main St")
    missing = site("5", "106 Main St")
    unrelated = site("6", "108 Main St", name="Telecommunications switch", retail=None)
    points = {r["facility_id"]: [address_stamp(r), x, 33.4] for r, x in
              ((subject, -112), (next_site, -112.015), (far, -112.2), (unrelated, -112.01))}
    inventory = [duplicate, unrelated, far, subject, next_site, missing]
    center, nearby, local, _, _ = nearby_stations(subject, inventory, points, 3)
    assert center and [row[0]["facility_id"] for row in nearby] == ["2"]
    assert 0.8 < nearby[0][1] < 1.0
    assert [row[0]["facility_id"] for row in local] == ["5"]
    assert station_point({**subject, "address": "200 Main St"}, points) is None
    _, nearby, local, _, _ = nearby_stations(subject, inventory, {}, 3)
    assert not nearby and all(distance is None for _, distance in local)


def test_sale_evidence_preserves_ownership_and_unpriced_transfers():
    station = site("1", "100 Main St")
    parcel = {"address_stamp": address_stamp(station), "kind": "Recorded transfer",
              "sale_date": "2018-05-30", "property_owner": "Current Owner LLC", "reference": "RP-2018-1234",
              "source": "https://www.cclerk.hctx.net/Applications/WebSearch/RP.aspx"}
    transfer = row_data(station, 0, lookup_comp(station, {"1": parcel}), [])
    assert transfer["Sale price"] is None and transfer["Status"] == "Recorded transfer"
    assert transfer["Property owner"] == "Current Owner LLC" and transfer["Buyer on transfer"] == ""
    assert transfer["Registered operator"] == "Example Operator"
    assert lookup_comp({**station, "address": "200 Main St"}, {"1": parcel}) == {}
    proof = {"address_stamp": address_stamp(station), "kind": "Closed sale", "scope": "Real estate and business",
             "sale_price": "1,200,000", "sale_date": "2025-01-01", "buyer": "Buyer LLC",
             "source": "https://www.costar.com/example", "source_label": "CoStar"}
    event = make_event("comp_review", "AZ:1", proof)
    assert missing_backup_events([event], []) == [event]
    sale = row_data(station, 0, parcel, [event])
    assert sale["Sale price"] == 1200000 and sale["Buyer on transfer"] == "Buyer LLC"
    assert sale["Property owner"] == "Current Owner LLC"
    invalid = make_event("comp_review", "AZ:1", {**proof, "kind": "Recorded transfer"})
    with pytest.raises(ValueError):
        missing_backup_events([invalid], [])


def test_comp_location_files_cover_every_bundled_state():
    for path in (ROOT / "data" / "fuel").glob("*.json.gz"):
        assert (ROOT / "data" / "comps" / path.name).exists()
