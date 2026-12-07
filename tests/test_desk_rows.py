"""BLUEPRINT_V3.md 7.1-7.5 and 5.6: records, rows, undo/change, new station. Made-up people only."""
from datetime import date, datetime, timezone

import pytest

import owner_desk as desk
import tries as dials
from storage import make_event, missing_backup_events
from suite_model import CALL_OUTCOMES, FIELDS, Suite, validate_suite

TODAY = date(2026, 12, 7)


def build(saves):
    events = [make_event(k, t, p) for k, t, p in saves]
    missing_backup_events(events, [])
    return Suite(events, {})


def owner_with(title, phone, **card):
    oid, saves = desk.new_owner(title, phone=phone)
    saves[0] = ("suite_owner", oid, {**saves[0][2], **card})
    return oid, saves


def world():
    """Ann: one owner / one station. Bo: one owner / two stations. Cy and Di share one station. Station 5 has no owner.
    Station 6 is a blank numbered row. Ann has an undated (imported) note, a dated note and a voided note."""
    ann, s1 = owner_with("Ann Test", "(713) 555-0101", email="ann@example.test")
    bo, s2 = owner_with("Bo Test", "(713) 555-0102")
    cy, s3 = owner_with("Cy Test", "(713) 555-0103")
    di, s4 = owner_with("Di Test", "(713) 555-0104")
    saves = s1 + s2 + s3 + s4
    saves += [desk.new_property("1", station="Exxon One", street="1 Main St", city="Houston", zip="77001") ,
              desk.new_property("2", station="Shell Two", street="2 Oak St", city="Houston"),
              desk.new_property("3", station="Valero Three", street="3 Elm St", city="Houston"),
              desk.new_property("4", station="Citgo Four", street="4 Pine St", city="Houston"),
              desk.new_property("5", station="Texaco Five", street="5 Fir St", city="Houston"),
              desk.new_property("6")]
    saves[-6] = ("suite_property", "prop-1", {**saves[-6][2], "owners": ann})
    saves[-5] = ("suite_property", "prop-2", {**saves[-5][2], "owners": bo})
    saves[-4] = ("suite_property", "prop-3", {**saves[-4][2], "owners": f"{bo} {cy} {di}"})
    saves[-3] = ("suite_property", "prop-4", {**saves[-3][2], "owners": ""})
    owner_ann = desk.owners_from(build(s1))[ann]
    saves.append(("suite_owner_log", "xl-n1", {"owner": ann, "outcome": "Left VM", "notes": "imported note about value"}))
    saves += desk.log_call(owner_ann, "Left VM", "dated note", "", None, "(713) 555-0101", date(2026, 12, 5), pid="1", channel="Call")
    voided = desk.log_call(owner_ann, "Talked", "undone note", "", None, "", date(2026, 12, 6))
    saves += [(k, t, {**p, "void": "1"} if k == "suite_owner_log" else p) for k, t, p in voided]
    return build(saves), dict(ann=ann, bo=bo, cy=cy, di=di)


# ---------------------------------------------------------------- 7.1 records
def test_new_fields_and_kinds_validate():
    validate_suite("suite_owner_log", {"owner": "o", "outcome": "VM full", "pid": "12", "channel": "Email", "void": "1"})
    validate_suite("suite_owner_log", {"owner": "o", "outcome": "No voicemail"})
    validate_suite("suite_owner", {"title": "A", "status": "Lead", "vm_count": "0", "assigned": "Hamza"})
    validate_suite("suite_property", {"pid": "1", "facility_id": "TX123"})
    validate_suite("suite_baseline", {"owner": "o", "tries": "6", "vm": "4", "flags": "shared:14 dnc_hint", "excel_outcome": "left vm x4, nothing x2"})
    validate_suite("suite_daylist", {"owners": "a b c", "size": "60", "built_at": "2026-12-07T08:00:00-07:00"})
    validate_suite("suite_listprefs", {"daily": "60", "tries_cap": "7", "rest_days": "30", "spacing_days": "2", "order": "Best chance"})
    assert {"VM full", "No voicemail"} <= set(CALL_OUTCOMES)
    for kind in ("suite_baseline", "suite_daylist", "suite_listprefs"):
        assert kind in FIELDS


@pytest.mark.parametrize("kind,payload", [
    ("suite_owner_log", {"owner": "o", "outcome": "Left VM", "channel": "Fax"}),
    ("suite_owner_log", {"owner": "o", "outcome": "Left VM", "void": "yes"}),
    ("suite_owner_log", {"owner": "o", "outcome": "Nope"}),
    ("suite_baseline", {"owner": "o", "tries": "six"}),
    ("suite_baseline", {"tries": "6"}),
    ("suite_daylist", {"owners": "a", "size": "x"}),
    ("suite_listprefs", {"daily": "60", "tries_cap": "7", "rest_days": "30", "spacing_days": "2", "order": "Random"}),
    ("suite_listprefs", {"daily": "-1", "tries_cap": "7", "rest_days": "30", "spacing_days": "2", "order": "Best chance"}),
    ("suite_listprefs", {"daily": "60"}),
])
def test_bad_new_records_are_refused(kind, payload):
    with pytest.raises(ValueError):
        validate_suite(kind, payload)


def test_new_outcomes_count_as_contacted_never_conversation():
    owner = {"id": "o", "phones": [], "vm_count": "0", "stage": "New"}
    for outcome in ("VM full", "No voicemail"):
        saves = desk.log_call(owner, outcome, "", "", None, "", TODAY)
        card = [p for k, _, p in saves if k == "suite_owner"][0]
        assert card["stage"] == "Contacted" and card["vm_count"] == "0"
        assert outcome in desk.CALL_OUTCOME_SET
    assert desk.suggest_next("VM full", 0, TODAY)[0] == date(2026, 12, 9)


def test_log_call_extras_and_old_calls_unchanged():
    owner = {"id": "o", "phones": [], "vm_count": "2", "stage": "Contacted"}
    saves = desk.log_call(owner, "Left VM", "x", "", None, "", TODAY, pid="12", channel="Call", vm_count=6, status="Gold contact")
    log = saves[0][2]
    assert log["pid"] == "12" and log["channel"] == "Call"
    assert saves[1][2]["vm_count"] == "6" and saves[1][2]["status"] == "Gold contact"
    plain = desk.log_call(owner, "Left VM", "x", "", None, "", TODAY)
    assert "pid" not in plain[0][2] and plain[1][2]["vm_count"] == "3"


# ---------------------------------------------------------------- 7.3 rows
def test_one_row_per_person_and_per_ownerless_station_and_blank_hidden():
    suite, ids = world()
    rows = desk.desk_rows(suite, TODAY)
    names = [r["name"] for r in rows]
    assert len(rows) == 6                                   # 4 people + 2 stations nobody owns
    assert [r['owner_id'] == '' for r in rows] == [False] * 4 + [True] * 2     # cards first (made in the app: oldest first), stations after by Property ID; never alphabetical
    assert "No owner yet · Texaco Five" in names and "No owner yet · Citgo Four" in names
    assert not any(r["pids"] == ["6"] for r in rows)       # the blank numbered row is hidden


def test_station_without_owner_gets_its_own_row():
    suite, _ = world()
    rows = {r["key"]: r for r in desk.desk_rows(suite, TODAY)}
    assert rows["st:4"]["name"] == "No owner yet · Citgo Four" and rows["st:4"]["owner_id"] == ""
    assert rows["st:4"]["status"] == "" and rows["st:4"]["street"] == "4 Pine St"
    assert "st:6" not in rows


def test_one_owner_one_station_row_fields():
    suite, ids = world()
    row = {r["key"]: r for r in desk.desk_rows(suite, TODAY)}[ids["ann"]]
    assert row["station"] == "Exxon One" and row["street"] == "1 Main St" and row["zip"] == "77001"
    assert row["pids"] == ["1"] and row["pid"] == "#1" and row["station_label"] == "Exxon One" and row["station_count"] == 1
    assert row["phone"] == "(713) 555-0101" and row["phone2"] == "" and row["email"] == "ann@example.test"
    assert row["status"] == "Cold call" and row["role"] == ""


def test_one_owner_two_stations_is_one_row_with_plus_one():
    suite, ids = world()
    bo = {r["key"]: r for r in desk.desk_rows(suite, TODAY)}[ids["bo"]]
    assert bo["station_count"] == 2 and bo["station_label"] == "Shell Two +1" and bo["pids"] == ["2", "3"]
    assert bo["station"] == "Shell Two"                      # the first station fills the station columns
    saves = [("suite_property", "prop-4", {"pid": "4", "station": "Citgo Four", "street": "4 Pine St", "owners": ids["bo"]})]
    rows = {r["key"]: r for r in desk.desk_rows(build(_all(suite) + saves), TODAY)}
    assert rows[ids["bo"]]["station_label"] == "Shell Two +2" and "st:4" not in rows   # now owned, so no row of its own


def _all(suite):
    return [(e["kind"], e["target"], e["payload"]) for events in suite.history.values() for e in events]


def test_two_owners_one_station_give_two_rows():
    suite, ids = world()
    rows = {r["key"]: r for r in desk.desk_rows(suite, TODAY)}
    assert rows[ids["cy"]]["pids"] == ["3"] and rows[ids["di"]]["pids"] == ["3"]
    assert rows[ids["cy"]]["station"] == "Valero Three" == rows[ids["di"]]["station"]


def test_dated_undated_and_voided_notes():
    suite, ids = world()
    row = {r["key"]: r for r in desk.desk_rows(suite, TODAY)}[ids["ann"]]
    entries = row["owner"]["log"]
    assert [e["notes"] for e in entries] == ["dated note", "imported note about value"]   # voided note is hidden
    assert row["last_call"] == "2026-12-05"                      # the imported note has no date
    assert row["last_note"] == "dated note"
    assert row["calls"] == 1                                      # only the dated call is a try (no tally loaded)
    assert row["done_today"] is False
    assert row["last_updated"] != ""


def test_next_labels_and_late():
    suite, ids = world()
    owner = desk.owners_from(suite)[ids["ann"]]
    suite2 = build(_all(suite) + [("suite_owner", ids["ann"], desk.card_payload(owner, next_date="2026-12-04"))])
    row = {r["key"]: r for r in desk.desk_rows(suite2, TODAY)}[ids["ann"]]
    assert row["next_label"] == "Late 3d" and row["late"]
    assert desk.next_label("2026-12-07", TODAY) == "Today" and desk.next_label("2026-12-08", TODAY) == "Tomorrow"
    assert desk.next_label("2026-12-09", TODAY) == "Wed 12/09" and desk.next_label("", TODAY) == ""


def test_importer_street_in_owner_address_is_not_a_mailing_address():
    suite, ids = world()
    owner = desk.owners_from(suite)[ids["ann"]]
    suite2 = build(_all(suite) + [("suite_owner", ids["ann"], desk.card_payload(owner, address="1 Main St, Houston"))])
    assert {r["key"]: r for r in desk.desk_rows(suite2, TODAY)}[ids["ann"]]["address"] == ""
    suite3 = build(_all(suite) + [("suite_owner", ids["ann"], desk.card_payload(owner, address="PO Box 9, Dallas"))])
    assert {r["key"]: r for r in desk.desk_rows(suite3, TODAY)}[ids["ann"]]["address"] == "PO Box 9, Dallas"


def test_catalogue_covers_every_row_key_and_names_in_his_words():
    suite, _ = world()
    row = desk.desk_rows(suite, TODAY)[0]
    for key, label, group, editable in desk.FIELD_CATALOGUE:
        assert key in row, key
    labels = [l for _, l, _, _ in desk.FIELD_CATALOGUE]
    assert "Lot size (acres)" in labels and "APN / Parcel ID" in labels and "Last call" in labels
    assert [g for _, _, g, _ in desk.FIELD_CATALOGUE if g == "Worked out by the app"] and \
        not any(e for k, _, g, e in desk.FIELD_CATALOGUE if g == "Worked out by the app")   # read-only


def test_search_by_name_phone_pid_street_note_email():
    suite, ids = world()
    rows = desk.desk_rows(suite, TODAY)
    keys = lambda q: {r["key"] for r in desk.search_rows(rows, q)}
    assert keys("ann") == {ids["ann"]} and keys("ANN TEST") == {ids["ann"]}
    assert keys("713 555 0102") == {ids["bo"]} and keys("555-0103") == {ids["cy"]} and keys("010") >= {ids["ann"], ids["bo"]}
    assert keys("#1") == {ids["ann"]} and keys("1") == {ids["ann"]} | {r["key"] for r in rows if "1" in r["search_text"]}
    assert keys("#3") == {ids["bo"], ids["cy"], ids["di"]}
    assert keys("oak st") == {ids["bo"]} and keys("imported note about value") == {ids["ann"]}
    assert keys("ann@example.test") == {ids["ann"]} and keys("77001") == {ids["ann"]}
    assert keys("nobody here") == set() and len(keys("")) == len(rows)
    assert keys("undone note") == set()                        # a voided note is not searchable


# ---------------------------------------------------------------- 7.5 undo and change
def test_undo_voids_the_note_and_restores_the_card_and_phone():
    oid, base = owner_with("Un Do", "(713) 555-0199")
    suite = build(base)
    owner = desk.owners_from(suite)[oid]
    saves = desk.log_call(owner, "Wrong number", "bad", "", None, owner["phones"][0]["number"], TODAY, vm_count=None)
    before = desk.previous_payloads(suite, saves)
    after = build(base + saves)
    assert desk.owners_from(after)[oid]["status"] == "Wrong number" and desk.owners_from(after)[oid]["phones"][0]["state"] == "Wrong"
    undo = desk.undo_saves(saves, before)
    final = build(base + saves + undo)
    back = desk.owners_from(final)[oid]
    assert back["status"] == "Cold call" and back["phones"][0]["state"] == "Works" and back["log"] == []
    kinds = sorted({k for k, _, _ in undo})
    assert kinds == ["suite_owner", "suite_owner_log", "suite_phone"]
    voided = [p for k, _, p in undo if k == "suite_owner_log"][0]
    assert voided["void"] == "1" and voided["notes"] == "bad"
    assert len([e for events in final.history.values() for e in events]) == len(base) + len(saves) + len(undo)   # nothing removed
    missing_backup_events([make_event(k, t, p) for k, t, p in undo], [])


def test_undo_of_a_brand_new_non_note_record_is_refused():
    with pytest.raises(ValueError):
        desk.undo_saves([("suite_phone", "o:p1", {"owner": "o", "number": "1234567", "state": "Works"})], {("suite_phone", "o:p1"): None})


def test_change_fixes_outcome_and_date_in_one_new_version():
    oid, base = owner_with("Chan Ge", "(713) 555-0188")
    suite = build(base)
    owner = desk.owners_from(suite)[oid]
    saves = desk.log_call(owner, "Left VM", "hello", "", date(2026, 12, 10), "", TODAY)
    suite = build(base + saves)
    owner = desk.owners_from(suite)[oid]
    entry = owner["log"][0]
    fix = desk.change_log(owner, entry, outcome="No answer", next_date=date(2026, 12, 12))
    assert [k for k, _, _ in fix] == ["suite_owner_log", "suite_owner"] and fix[0][1] == entry["id"]
    final = desk.owners_from(build(base + saves + fix))[oid]
    assert final["log"][0]["outcome"] == "No answer" and final["log"][0]["notes"] == "hello" and final["log"][0]["logged_on"] == "2026-12-07"
    assert final["next_date"] == "2026-12-12" and final["vm_count"] == "0"          # the voicemail it no longer is
    assert len(final["log"]) == 1
    cleared = desk.change_log(owner, entry, next_date=None)
    assert [k for k, _, _ in cleared] == ["suite_owner_log"]
    with pytest.raises(ValueError):
        desk.change_log(owner, entry, outcome="Whatever")
    gone = desk.change_log(owner, entry, next_date="")
    assert "next_date" not in gone[0][2] and "next_date" not in gone[1][2]


# ---------------------------------------------------------------- 5.6 new station
def props_of(suite):
    return desk.properties_from(suite)


def test_next_property_id_is_lowest_blank_else_highest_plus_one():
    suite, _ = world()
    assert desk.next_property_id(props_of(suite)) == "6"
    full = build([desk.new_property("1", station="A"), desk.new_property("2", station="B"), desk.new_property("9", station="C")])
    assert desk.next_property_id(props_of(full)) == "10"
    assert desk.next_property_id({}) == "1"
    two_blank = build([desk.new_property("7"), desk.new_property("3"), desk.new_property("9", station="C")])
    assert desk.next_property_id(props_of(two_blank)) == "3"


def test_new_station_with_new_person_reuses_the_blank_id_and_links():
    suite, _ = world()
    saves, pid, opens = desk.new_station(props_of(suite), station="Mobil Six", street="6 Ash St", owner_name="Eve Test",
                                         phone="(713) 555-0166", email="eve@example.test")
    assert pid == "6" and opens.startswith("own-")
    kinds = [k for k, _, _ in saves]
    assert kinds == ["suite_owner", "suite_phone", "suite_property"]
    prop = saves[-1]
    assert prop[1] == "prop-6" and prop[2]["pid"] == "6" and prop[2]["owners"] == opens and prop[2]["city"] == "Houston"
    assert saves[0][2]["email"] == "eve@example.test"
    final = build(_all(suite) + saves)
    rows = {r["key"]: r for r in desk.desk_rows(final, TODAY)}
    assert rows[opens]["station"] == "Mobil Six" and rows[opens]["pid"] == "#6"
    for kind, target, payload in saves:
        validate_suite(kind, payload)


def test_new_station_without_a_person_and_for_an_existing_person():
    suite, ids = world()
    saves, pid, opens = desk.new_station(props_of(suite), station="Lonely Gas")
    assert [k for k, _, _ in saves] == ["suite_property"] and opens == f"st:{pid}"
    saves, pid, opens = desk.new_station(props_of(suite), station="Second Site", street="9 Bay", owner_id=ids["ann"])
    assert opens == ids["ann"] and saves[-1][2]["owners"] == ids["ann"] and [k for k, _, _ in saves] == ["suite_property"]
    final = build(_all(suite) + saves)
    ann = {r["key"]: r for r in desk.desk_rows(final, TODAY)}[ids["ann"]]
    assert ann["station_count"] == 2
    with pytest.raises(ValueError):
        desk.new_station(props_of(suite))


def test_new_station_when_no_blank_id_uses_highest_plus_one():
    suite = build([desk.new_property("1", station="A"), desk.new_property("5", station="B")])
    _, pid, _ = desk.new_station(props_of(suite), station="C")
    assert pid == "6"


def test_duplicate_person_by_phone_or_name_is_found():
    suite, ids = world()
    owners, props = desk.owners_from(suite), props_of(suite)
    hit = desk.find_duplicate_people(owners, props, name="New Person", phone="713-555-0101")
    assert [(o["id"], why) for o, why, _ in hit] == [(ids["ann"], "same phone")] and hit[0][2] == "Exxon One, 1 Main St"
    hit = desk.find_duplicate_people(owners, props, name="  bo   TEST ", phone="")
    assert [(o["id"], why) for o, why, _ in hit] == [(ids["bo"], "same name")]
    assert desk.find_duplicate_people(owners, props, name="Nobody", phone="281-555-9999") == []
    assert desk.find_duplicate_people(owners, props, name="", phone="") == []
