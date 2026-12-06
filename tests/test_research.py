"""BLUEPRINT_V3.md 5B.1: finding facts from public data we already hold. Made-up addresses only."""
from datetime import date

import pytest

import research as rs

TODAY = date(2026, 12, 6)


def rec(fid, address, city="Houston", zip="77066", station="TEST STATION", **extra):
    base = {"facility_id": fid, "station": station, "address": address, "city": city, "zip": zip, "county": "Harris",
            "operator": "SMITH", "tank_owner": "SMITH", "facility_status": "ACTIVE", "ust_install_dates": "1987-03-01; 1995-06-01",
            "ust_tank_details": "Tank 1: 1987-03-01 · IN USE; Tank 2: 1995-06-01 · IN USE", "operator_site_count": 1, "tank_owner_site_count": 1}
    base.update(extra)
    return base


def index(*records, props=None):
    return rs.Index(list(records), props or {})


# ---------------------------------------------------------------- normalising addresses
@pytest.mark.parametrize("a,b", [
    ("13306 Bammel N Houston Rd", "13306 BAMMEL N. HOUSTON ROAD"),
    ("100 North Main Street", "100 N Main St"),
    ("100 N Main St", "100 North Main"),
    ("5 Beltway 8 Suite 200", "5 Beltway 8"),
    ("5 Beltway 8 Ste. B", "5 Beltway 8 #14"),
    ("2201 FM 1960", "2201 Farm to Market Road 1960"),
    ("2201 F.M. 1960 W", "2201 FM 1960 West"),
    ("77 Gulf Freeway", "77 Gulf Fwy"),
    ("9 South Loop", "9 S Loop"),
    ("1500 Eastex Fwy 77093", "1500 Eastex Freeway"),
])
def test_same_address_written_differently_normalises_the_same(a, b):
    assert rs.normalize_street(a) == rs.normalize_street(b)
    assert rs.normalize_street(a)[0] and rs.normalize_street(a)[1]


@pytest.mark.parametrize("a,b", [
    ("100 N Main St", "100 S Main St"),
    ("100 Main St", "101 Main St"),
    ("100 Main St", "100 Elm St"),
    ("2201 FM 1960", "2201 FM 1961"),
])
def test_different_addresses_stay_different(a, b):
    assert rs.normalize_street(a) != rs.normalize_street(b)


def test_highways_and_interstates():
    assert rs.normalize_street("8000 US Highway 290")[1] == rs.normalize_street("8000 US-290")[1] == "us 290"
    assert rs.normalize_street("4 I-45 North")[1] == rs.normalize_street("4 IH 45 N")[1] == "ih 45 n"
    assert rs.normalize_street("6 State Highway 249")[1] == rs.normalize_street("6 SH 249")[1] == "sh 249"
    assert rs.normalize_street("no number here") == ("", "no number here")
    assert rs.normalize_street("") == ("", "")


def test_split_address():
    assert rs.split_address("13306 Bammel N Houston Rd, Houston, TX 77066") == ("13306 Bammel N Houston Rd", "Houston", "77066")
    assert rs.split_address("1 Main St") == ("1 Main St", "", "")
    assert rs.split_address("1 Main St, Katy") == ("1 Main St", "Katy", "")
    assert rs.split_address("1 Main St, TX 77001") == ("1 Main St", "", "77001")


# ---------------------------------------------------------------- matching: exactly one, or nothing
def test_exact_match_confirmed_by_zip():
    idx = index(rec("1", "13306 BAMMEL N HOUSTON RD", zip="77066"))
    got, cands = rs.match_station({"street": "13306 Bammel N Houston Rd, Houston, TX 77066"}, idx)
    assert got["facility_id"] == "1" and cands == []
    got, _ = rs.match_station({"street": "13306 Bammel N Houston Rd", "zip": "77066"}, idx)
    assert got["facility_id"] == "1"


def test_a_wrong_zip_is_no_match_not_a_guess():
    idx = index(rec("1", "13306 BAMMEL N HOUSTON RD", zip="77066"))
    assert rs.match_station({"street": "13306 Bammel N Houston Rd", "zip": "77099"}, idx) == (None, [])


def test_city_confirms_when_there_is_no_zip():
    idx = index(rec("1", "5 OAK ST", city="Katy", zip="77449"))
    assert rs.match_station({"street": "5 Oak St", "city": "Katy"}, idx)[0]["facility_id"] == "1"
    assert rs.match_station({"street": "5 Oak St", "city": "Dallas"}, idx) == (None, [])


def test_no_zip_or_city_needs_exactly_one_record():
    idx = index(rec("1", "5 OAK ST", zip="77001"))
    assert rs.match_station({"street": "5 Oak St"}, idx)[0]["facility_id"] == "1"
    two = index(rec("1", "5 OAK ST", zip="77001"), rec("2", "5 OAK ST", city="Katy", zip="77449"))
    got, cands = rs.match_station({"street": "5 Oak St"}, two)
    assert got is None and sorted(c["facility_id"] for c in cands) == ["1", "2"]


def test_two_candidates_at_the_same_zip_are_offered_not_guessed():
    two = index(rec("1", "5 OAK ST", station="A"), rec("2", "5 OAK STREET", station="B"))
    result = rs.facts_for_station({"street": "5 Oak St", "zip": "77066"}, two, TODAY)
    assert not result["matched"] and result["facts"] == {}
    assert sorted(c["facility_id"] for c in result["candidates"]) == ["1", "2"]
    assert {"name", "address", "city", "zip"} <= set(result["candidates"][0])


def test_his_pick_wins_and_is_saved_as_an_additive_field():
    two = index(rec("1", "5 OAK ST", station="A"), rec("2", "5 OAK STREET", station="B"))
    prop = {"id": "prop-9", "pid": "9", "street": "5 Oak St", "zip": "77066", "facility_id": "2"}
    assert rs.match_station(prop, two)[0]["facility_id"] == "2"
    save = rs.pick_facility({"id": "prop-9", "pid": "9", "street": "5 Oak St"}, "2")
    assert save == ("suite_property", "prop-9", {"pid": "9", "street": "5 Oak St", "facility_id": "TX:2"})   # 5C: key is STATE:id
    assert rs.match_station({**prop, "facility_id": "TX:2"}, two)[0]["facility_id"] == "2"
    from suite_model import validate_suite
    validate_suite(*[save[0], save[2]])


def test_nothing_found_and_other_states_are_left_alone():
    idx = index(rec("1", "5 OAK ST"))
    assert rs.match_station({"street": "9 Elm St", "zip": "77066"}, idx) == (None, [])
    assert rs.match_station({"street": ""}, idx) == (None, [])
    assert rs.match_station({"street": "5 Oak St", "state": "Tennessee", "zip": "77066"}, idx) == (None, [])
    assert rs.facts_for_station({"street": "9 Elm St"}, idx, TODAY) == {"matched": False, "facts": {}, "candidates": []}


# ---------------------------------------------------------------- the facts themselves
def test_facts_from_the_tank_record_and_the_county_record():
    county = {"year_built": 1979, "year_improved": 1979, "owner_record_date": "2004-05-17", "land_value": 100.0,
              "improvement_value": 50.0, "property_owner": "SMITH FAMILY LP", "property_source": "https://example.test/hcad"}
    idx = index(rec("7", "5 OAK ST"), props={"7": county})
    result = rs.facts_for_station({"street": "5 Oak St", "zip": "77066"}, idx, TODAY)
    f = result["facts"]
    assert result["matched"] and f["facility_id"] == "7"
    assert f["tank_years"] == [1987, 1995] and f["oldest_tank"] == 1987 and f["newest_tank"] == 1995 and f["tank_count"] == 2
    assert f["facility_status"] == "ACTIVE" and f["operator_sites"] == 1 and f["tank_owner_sites"] == 1
    assert f["year_built"] == 1979 and f["owned_years"] == 22 and f["property_owner"] == "SMITH FAMILY LP"


def test_missing_facts_are_absent_not_invented():
    idx = index(rec("7", "5 OAK ST", ust_install_dates="", ust_tank_details=""))
    f = rs.facts_for_station({"street": "5 Oak St", "zip": "77066"}, idx, TODAY)["facts"]
    assert f["oldest_tank"] is None and f["tank_count"] is None and "year_built" not in f and "owned_years" not in f


def test_several_stations_combine_to_the_oldest_and_longest_owned():
    a = rs.facts_from_record(rec("1", "1 A ST", ust_install_dates="2001-01-01"), {"owner_record_date": "2016-01-01"}, TODAY)
    b = rs.facts_from_record(rec("2", "2 B ST", ust_install_dates="1985-01-01"), {"owner_record_date": "2000-01-01"}, TODAY)
    c = rs.combine([{"matched": True, "facts": a, "candidates": []}, {"matched": True, "facts": b, "candidates": []},
                    {"matched": False, "facts": {}, "candidates": []}])
    assert c["oldest_tank"] == 1985 and c["owned_years"] == 26
    assert rs.combine([{"matched": False, "facts": {}, "candidates": []}]) == {}


def test_lead_record_gives_the_same_kind_of_facts():
    site = rec("5", "5 OAK ST")
    f = rs.facts_from_lead_sites([site], TODAY)
    assert f["oldest_tank"] == 1987 and rs.facts_from_lead_sites([], TODAY) == {}


# ---------------------------------------------------------------- phone and mailing state
def test_area_code_and_mailing_state():
    assert rs.phone_state_of("(713) 555-0100") == "TX" and rs.phone_state_of("1-832-555-0100") == "TX"
    assert rs.phone_state_of("(212) 555-0100") == "other" and rs.phone_state_of("555-0100") == ""
    assert rs.mailing_state("PO Box 9, Dallas, TX 75001") == "TX" and rs.mailing_state("12 Oak Ln, Orlando, FL 32801") == "FL"
    assert rs.mailing_state("") == "" and rs.mailing_state("somewhere") == ""
