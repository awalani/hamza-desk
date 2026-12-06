from datetime import date

import pytest

import owner_desk as desk
from storage import make_event, missing_backup_events
from suite_model import Suite, validate_suite


def pad(cells, size=17):
    return cells + [None] * (size - len(cells) - 1) + [" "]  # a formatted last cell keeps the row full width, as in his sheets


def build(saves):
    events = [make_event(k, t, p) for k, t, p in saves]
    missing_backup_events(events, [])
    return Suite(events, {})


def setup():
    oid, saves = desk.new_owner("Pat Example", station="Exxon", phone="713-555-0188")
    saves += [desk.new_property("1", station="Exxon/TallBoys", street="13306 Bammel N Houston Rd", city="Houston", zip="77066"),
              desk.new_property("2", station="Chevron", street="3960 Anderson Rd", city="Houston")]
    suite = build(saves)
    owner = desk.owners_from(suite)[oid]
    return suite, owner, saves


def test_property_validation():
    validate_suite("suite_property", {"pid": "12", "station": "A"})
    for bad in ({"station": "A"}, {"pid": "x1"}, {"pid": "1", "stage": "Nope"}, {"pid": "1", "extra": "z"}):
        with pytest.raises(ValueError):
            validate_suite("suite_property", bad)
    with pytest.raises(ValueError):
        desk.new_property("abc")


def test_link_and_unlink_an_owner_on_the_property():
    suite, owner, base = setup()
    props = desk.properties_from(suite)
    assert desk.properties_of(owner, props) == [] and desk.pids_by_owner(props) == {}
    suite2 = build(base + [desk.link_owner(props["1"], owner["id"])])
    props2, owner2 = desk.properties_from(suite2), desk.owners_from(suite2)[owner["id"]]
    assert [p["pid"] for p in desk.properties_of(owner2, props2)] == ["1"]
    assert [o["id"] for o in desk.owners_of(props2["1"], {owner["id"]: owner2})] == [owner["id"]]
    assert desk.owners_of(props2["2"], {owner["id"]: owner2}) == []
    assert desk.pids_by_owner(props2) == {owner["id"]: ["1"]}
    assert desk.link_owner(props2["1"], owner["id"])[2]["owners"] == owner["id"]  # never added twice
    assert "owners" not in desk.unlink_owner(props2["1"], owner["id"])[2]
    assert owner2.get("title") == "Pat Example" and "owners" not in owner2  # the owner card is never rewritten

def test_property_edit_keeps_other_fields_and_clears_emptied_ones():
    suite, _, base = setup()
    prop = desk.properties_from(suite)["1"]
    saves, problems = desk.property_table_edits([prop], {0: {"Asking price": "1200000", "City": "", "Stage": "Listing pitch"}})
    assert not problems
    payload = saves[0][2]
    assert saves[0][1] == "prop-1" and payload["asking_price"] == "1200000" and payload["stage"] == "Listing pitch"
    assert "city" not in payload and payload["street"] == "13306 Bammel N Houston Rd" and payload["pid"] == "1"
    _, problems = desk.property_table_edits([prop], {0: {"Stage": "Not a stage"}})
    assert problems


def test_owner_table_edits_validate_and_save_one_event_per_owner():
    suite, owner, base = setup()
    saves, problems = desk.owner_table_edits([owner], {0: {"Status": "Gold contact", "VMs": 3.0, "Next date": "2026-12-09",
                                                           "Next step": "send listing", "Stage": "Interested"}})
    assert not problems and len(saves) == 1
    payload = saves[0][2]
    assert payload["status"] == "Gold contact" and payload["vm_count"] == "3" and payload["next_date"] == "2026-12-09"
    assert payload["title"] == "Pat Example" and payload["station"] == "Exxon"
    validate_suite("suite_owner", payload)
    for cells in ({"Status": "Pink"}, {"VMs": -1}, {"VMs": 1.5}, {"Next date": "tomorrow"}, {"Owner": " "}, {"Stage": "Whenever"}):
        saves, problems = desk.owner_table_edits([owner], {0: cells})
        assert problems and not saves, cells


def test_owner_table_phone_edit_corrects_the_best_number_or_adds_one():
    suite, owner, base = setup()
    saves, problems = desk.owner_table_edits([owner], {0: {"Phone": "(832) 398-3999"}})
    assert not problems and saves[0][0] == "suite_phone" and saves[0][1] == owner["phones"][0]["id"]
    assert saves[0][2]["number"] == "(832) 398-3999" and saves[0][2]["owner"] == owner["id"]
    assert desk.owner_table_edits([owner], {0: {"Phone": "713-555-0188"}}) == ([], [])  # unchanged: nothing to save
    assert desk.owner_table_edits([owner], {0: {"Phone": "12"}})[1]
    bare = {**owner, "phones": []}
    saves, _ = desk.owner_table_edits([bare], {0: {"Phone": "281-555-0100"}})
    assert saves[0][0] == "suite_phone" and saves[0][2]["owner"] == owner["id"]


def test_clearing_next_date_removes_it():
    suite, owner, base = setup()
    owner = {**owner, "next_date": "2026-12-09"}
    saves, _ = desk.owner_table_edits([owner], {0: {"Next date": None}})
    assert "next_date" not in saves[0][2]


def test_importer_links_by_property_id(tmp_path):
    import importlib.util, pathlib, openpyxl
    root = pathlib.Path(__file__).resolve().parent.parent
    if not (root / "scripts" / "import_hamza_workbook.py").exists():
        pytest.skip("The importer is not part of the public copy.")
    spec = importlib.util.spec_from_file_location("imp", root / "scripts" / "import_hamza_workbook.py")
    imp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(imp)
    wb = openpyxl.Workbook()
    p = wb.active
    p.title = "Property Information"
    for _ in range(5):
        p.append(pad([])) 
    p.append(pad(["1", "Exxon", "1 Main St", "Houston", "Texas", "77066"])) 
    p.append(pad(["2", "Exxon", "2 Oak St", "Houston", "Texas", "77067"]))   # same brand name: the old name match could not tell them apart
    c = wb.create_sheet("Contact Info")
    for _ in range(5):
        c.append(pad([])) 
    c.append(pad(["1", "Exxon", "Ali Khan", "Owner", "(832) 111-2222"])) 
    c.append(pad(["2", "Exxon", "Bo Lee", "Owner", "(832) 333-4444"])) 
    n = wb.create_sheet("Meeting Notes")
    for _ in range(5):
        n.append([])
    n.append(pad(["1", "2", None, None, None, None, "spoke to Bo", "Contact", "call Fri"]))
    path = tmp_path / "t.xlsx"
    wb.save(path)
    events, review, stats = imp.build(str(path))
    assert stats["properties"] == 2 and not [r for r in review if "Needs linking" in r["problem"]]
    owners = {e["payload"]["title"]: e for e in events if e["kind"] == "suite_owner"}
    prop = {e["payload"]["pid"]: e["payload"] for e in events if e["kind"] == "suite_property"}
    assert prop["2"]["owners"] == owners["Bo Lee"]["target"] and prop["1"]["owners"] == owners["Ali Khan"]["target"]
    assert all("pids" not in e["payload"] for e in owners.values())


def test_desk_screens_render_with_properties(tmp_path, monkeypatch):
    from pathlib import Path
    from streamlit.testing.v1 import AppTest
    from storage import LocalStore
    suite, owner, base = setup()
    store = LocalStore(tmp_path / "a.sqlite")
    store.append_many([make_event(k, t, p) for k, t, p in base + [desk.link_owner(desk.properties_from(suite)["1"], owner["id"])]])
    monkeypatch.setenv("PROSPECT_STORAGE", "local")
    monkeypatch.setenv("PROSPECT_LOCAL_DB", str(tmp_path / "a.sqlite"))
    at = AppTest.from_file(str(Path(__file__).resolve().parent.parent / "app.py"), default_timeout=60)
    at.session_state["suite_page"] = "Calling desk"
    # BLUEPRINT_V3 Phase 3: the Properties / Owners tabs are gone; the new desk opens a person (or a station with no owner yet) by key,
    # and the Table view shows the same rows.
    for state in ({}, {"desk_open": owner["id"]}, {"desk_open": "st:2"}, {"desk_table": True}, {"desk_table": False, "desk_open": owner["id"]}):
        at.session_state["desk_open"] = state.get("desk_open")
        at.session_state["desk_table"] = state.get("desk_table", False)
        at.run()
        assert not at.exception, (state, at.exception)
