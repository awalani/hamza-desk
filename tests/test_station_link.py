"""BLUEPRINT_V3.md 5C: Find leads and the desk join by the station (facility key STATE:facility_id). Made-up facilities only."""
import json
from datetime import date

import owner_desk as desk
import research as rs
from storage import make_event, missing_backup_events
from suite_model import Suite, validate_suite

TODAY = date(2026, 12, 6)


def fac(fid, address, city="Houston", zip="77066", station="TEST STATION", state="TX", phone="", **extra):
    base = {"state": state, "facility_id": fid, "station": station, "address": address, "city": city, "zip": zip,
            "operator": "SMITH", "ust_install_dates": "1987-03-01", "phone": phone}
    base.update(extra)
    return base


def lead(*sites, notes=""):
    return {"snapshot": json.dumps(list(sites)), "notes": notes}


def idx(*records):
    return rs.Index([{k: v for k, v in r.items()} for r in records], {})


def build(saves):
    events = [make_event(k, t, p) for k, t, p in saves]
    missing_backup_events(events, [])
    return Suite(events, {})


def person(title, phone="", **card):
    oid, saves = desk.new_owner(title, phone=phone)
    saves[0] = ("suite_owner", oid, {**saves[0][2], **card})
    return oid, saves


def station(pid, owner_id="", **fields):
    kind, target, payload = desk.new_property(pid, **fields)
    return kind, target, {**payload, **({"owners": owner_id} if owner_id else {})}


# ---------------------------------------------------------------- 5C.1 the three rules, in order
def test_saved_key_wins_over_the_address_match():
    oid, s = person("Ann Test", "(713) 555-0101")
    # the street says facility 1, but he saved facility 2 on the station
    saves = s + [station("1", oid, station="X", street="10 Oak St", zip="77066", facility_id="TX:2")]
    links = rs.station_links(build(saves), {}, idx(fac("1", "10 OAK ST"), fac("2", "99 ELM ST")))
    assert links == {"TX:2": {"pid": "1", "owner_ids": [oid], "how": "saved"}}


def test_address_match_when_nothing_is_saved_and_it_is_not_saved_by_itself():
    oid, s = person("Ann Test", "(713) 555-0101")
    saves = s + [station("1", oid, station="X", street="10 Oak St", zip="77066")]
    suite = build(saves)
    links = rs.station_links(suite, {}, idx(fac("1", "10 OAK ST")))
    assert links["TX:1"]["how"] == "address" and links["TX:1"]["pid"] == "1"
    assert "facility_id" not in desk.properties_from(suite)["1"]            # worked out on each load, never saved


def test_address_match_wins_over_the_phone_match():
    oid, s = person("Ann Test", "(713) 555-0101")
    saves = s + [station("1", oid, street="10 Oak St", zip="77066")]
    history = {"lead-1": lead(fac("2", "99 ELM ST", phone="(713) 555-0101"))}
    links = rs.station_links(build(saves), history, idx(fac("1", "10 OAK ST"), fac("2", "99 ELM ST")))
    assert set(links) == {"TX:1"} and links["TX:1"]["how"] == "address"


def test_two_candidate_address_gives_no_link():
    oid, s = person("Ann Test", "(713) 555-0101")
    saves = s + [station("1", oid, street="10 Oak St", zip="77066")]
    two = idx(fac("1", "10 OAK ST", station="A"), fac("2", "10 OAK STREET", station="B"))
    assert rs.station_links(build(saves), {}, two) == {}


def test_phone_is_a_backup_only_when_the_others_found_nothing():
    oid, s = person("Ann Test", "(713) 555-0101")
    saves = s + [station("1", oid, street="1 Nowhere Rd", zip="77066")]
    history = {"lead-1": lead(fac("2", "99 ELM ST", phone="(713) 555-0101"), fac("3", "98 ELM ST"))}
    links = rs.station_links(build(saves), history, idx(fac("2", "99 ELM ST"), fac("3", "98 ELM ST")))
    assert set(links) == {"TX:2", "TX:3"} and {v["how"] for v in links.values()} == {"phone"}
    assert links["TX:2"]["owner_ids"] == [oid] and links["TX:2"]["pid"] == "1"
    # the person's station was resolved by address -> the phone match is not used at all
    resolved = s + [station("1", oid, street="99 Elm St", zip="77066")]
    got = rs.station_links(build(resolved), history, idx(fac("2", "99 ELM ST"), fac("3", "98 ELM ST")))
    assert set(got) == {"TX:2"} and got["TX:2"]["how"] == "address"


def test_a_facility_belongs_to_one_desk_station_and_the_reverse_works():
    a, sa = person("Ann Test", "(713) 555-0101")
    b, sb = person("Bo Test", "(713) 555-0102")
    saves = sa + sb + [station("1", a, facility_id="TX:7"), station("2", b, facility_id="TX:7"), station("3", b, facility_id="TX:8")]
    links = rs.station_links(build(saves), {}, idx())
    assert links["TX:7"]["pid"] == "1" and links["TX:8"]["pid"] == "3"
    assert rs.links_by_pid(links) == {"1": "TX:7", "3": "TX:8"}


def test_blank_numbered_rows_do_not_link_and_other_states_are_kept_apart():
    oid, s = person("Ann Test", "(713) 555-0101")
    saves = s + [station("1"), station("2", oid, street="5 Oak St", zip="77066", state="Tennessee")]
    assert rs.station_links(build(saves), {}, idx(fac("1", "5 OAK ST"))) == {}
    assert rs.site_key({"state": "tn", "facility_id": "55"}) == "TN:55" and rs.site_key({"facility_id": "55"}) == "TX:55"


# ---------------------------------------------------------------- 5C.3 adding a lead creates the stations too
def two_site_lead():
    return lead(fac("11", "1 First St", station="ONE", zip="77001", people=[{"name": "JANE ROE", "phone": "(713) 555-0199"}]),
                fac("12", "2 Second St", station="TWO", zip="77002"))


def test_one_lead_with_two_sites_creates_two_stations():
    oid, saves = desk.owner_from_lead("lead-1", two_site_lead(), props={})
    kinds = [k for k, _, _ in saves]
    assert kinds.count("suite_owner") == 1 and kinds.count("suite_property") == 2 and kinds.count("suite_phone") >= 1
    stations = [p for k, _, p in saves if k == "suite_property"]
    assert [p["pid"] for p in stations] == ["1", "2"]
    assert [p["facility_id"] for p in stations] == ["TX:11", "TX:12"]
    assert all(p["owners"] == oid for p in stations)
    assert stations[0]["street"] == "1 First St" and stations[0]["zip"] == "77001" and stations[0]["station"] == "One"
    for kind, _, payload in saves:
        validate_suite(kind, payload)
    suite = build(saves)
    assert set(rs.station_links(suite, {}, idx())) == {"TX:11", "TX:12"}


def test_new_stations_take_the_next_free_property_ids():
    existing = {"1": {"id": "prop-1", "pid": "1", "station": "Old"}, "2": {"id": "prop-2", "pid": "2", "station": "Old2"}}
    _, saves = desk.owner_from_lead("lead-1", two_site_lead(), props=existing)
    assert [p["pid"] for k, _, p in saves if k == "suite_property"] == ["3", "4"]


def test_a_facility_already_on_the_desk_is_reported_and_not_duplicated():
    a, sa = person("Ann Test", "(713) 555-0101")
    suite = build(sa + [station("1", a, facility_id="TX:11", station="One")])
    owners, props = desk.owners_from(suite), desk.properties_from(suite)
    links = rs.station_links(suite, {}, idx())
    found = desk.lead_conflicts(two_site_lead(), links, owners, props)
    assert [k for k, _ in found["linked"]] == ["TX:11"] and found["linked"][0][1]["pid"] == "1"
    # "Add to <name>": no new person, only the site that is not linked yet gets a station
    oid, saves = desk.owner_from_lead("lead-1", two_site_lead(), props=props, links=links, join_owner=owners[a])
    assert oid == a and [k for k, _, _ in saves].count("suite_owner") == 0
    assert [p["facility_id"] for k, _, p in saves if k == "suite_property"] == ["TX:12"]


def test_same_phone_or_same_name_on_the_desk_is_reported():
    a, sa = person("Jane Roe", "(713) 555-0199")
    suite = build(sa)
    found = desk.lead_conflicts(two_site_lead(), {}, desk.owners_from(suite), desk.properties_from(suite))
    assert [o["id"] for o, _, _ in found["people"]] == [a] and found["linked"] == []
    clean = desk.lead_conflicts(two_site_lead(), {}, {}, {})
    assert clean == {"linked": [], "people": []}


def test_the_new_person_starts_with_no_tries_and_is_a_cold_call():
    import call_lists as cl
    oid, saves = desk.owner_from_lead("lead-1", two_site_lead(), props={})
    suite = build(saves)
    rows = desk.desk_rows(suite, TODAY)
    assert len(rows) == 1 and rows[0]["tries"]["total"] == 0
    assert cl.group_of(rows[0], TODAY, cl.DEFAULT_PREFS) == "Cold call"


# ---------------------------------------------------------------- 5C.4 bulk add lists only unlinked leads
def test_bulk_add_lists_only_unlinked_leads_and_a_second_run_lists_nothing():
    history = {"lead-1": two_site_lead(), "lead-2": lead(fac("21", "3 Third St", station="THREE"))}
    owners, props, saves = {}, {}, []
    for target in ("lead-1", "lead-2"):
        links = rs.station_links(build(saves), history, idx())
        unlinked = desk.unlinked_leads(history, links)
        if target not in unlinked:
            continue
        if target == "lead-2":                                                      # he unticks lead-2
            continue
        _, new = desk.owner_from_lead(target, history[target], props=desk.properties_from(build(saves)), links=links)
        saves += new
    links = rs.station_links(build(saves), history, idx())
    assert desk.unlinked_leads(history, links) == ["lead-2"]                        # only the unticked one is still offered
    _, new = desk.owner_from_lead("lead-2", history["lead-2"], props=desk.properties_from(build(saves)), links=links)
    saves += new
    assert desk.unlinked_leads(history, rs.station_links(build(saves), history, idx())) == []


# ---------------------------------------------------------------- 5C.2 the "My calls" column text
def test_my_calls_text_for_linked_and_unlinked_rows():
    oid, s = person("Ann Test", "(713) 555-0101", status="Cold call")
    log = ("suite_owner_log", "n1", {"owner": oid, "outcome": "No answer", "logged_on": "2026-12-05", "notes": "ringing"})
    suite = build(s + [station("1", oid, facility_id="TX:11", station="One"), log])
    rows = desk.desk_rows(suite, TODAY)
    links = rs.station_links(suite, {}, idx())
    assert rs.my_calls_text("TX:11", links, rows) == "In my calls · 1 try · Cold call · last Dec 5"
    assert rs.my_calls_text("TX:99", links, rows) == ""


def test_without_props_only_the_card_is_made_as_before():
    _, saves = desk.owner_from_lead("lead-1", two_site_lead())
    assert [k for k, _, _ in saves].count("suite_property") == 0
