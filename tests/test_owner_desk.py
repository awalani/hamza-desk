from datetime import date

import pytest

import owner_desk as desk
from storage import make_event, missing_backup_events
from suite_model import Suite, validate_suite

TODAY = date(2026, 12, 5)  # Saturday


def suite_from(saves):
    events = [make_event(k, t, p) for k, t, p in saves]
    missing_backup_events(events, [])  # same validator the app uses before every save
    return Suite(events, {}), events


def basic():
    oid, saves = desk.new_owner("Sam Okafor", station="Westpark Food Mart", phone="(713) 555-0142")
    saves.append(desk.new_phone(oid, "281-555-0177", "Office"))
    return oid, saves


def test_owner_validation_rejects_bad_values():
    with pytest.raises(ValueError):
        validate_suite("suite_owner", {"title": "A", "status": "Nope", "vm_count": "0"})
    with pytest.raises(ValueError):
        validate_suite("suite_owner", {"title": "A", "status": "Lead", "vm_count": "x"})
    with pytest.raises(ValueError):
        validate_suite("suite_phone", {"owner": "o", "number": "1", "state": "Bad"})
    with pytest.raises(ValueError):
        validate_suite("suite_owner_log", {"owner": "o", "outcome": "Nope"})
    with pytest.raises(ValueError):
        validate_suite("suite_owner_log", {"owner": "o", "outcome": "Talked", "logged_on": "12/05/2026"})


def test_new_owner_and_phones_round_trip():
    oid, saves = basic()
    suite, _ = suite_from(saves)
    owner = desk.owners_from(suite)[oid]
    assert owner["title"] == "Sam Okafor" and owner["status"] == "Cold call" and owner["vm_count"] == "0"
    assert [p["number"] for p in owner["phones"]] == ["(713) 555-0142", "281-555-0177"]
    assert desk.best_phone(owner) == "(713) 555-0142"
    with pytest.raises(ValueError):
        desk.new_phone(oid, "12")
    with pytest.raises(ValueError):
        desk.new_owner("  ")


def test_voicemail_counts_and_next_step():
    oid, saves = basic()
    suite, events = suite_from(saves)
    for _ in range(2):
        owner = desk.owners_from(suite)[oid]
        more = desk.log_call(owner, "Left VM", "Voicemail full", "Call again Friday", date(2026, 12, 11), "(713) 555-0142", TODAY)
        events += [make_event(*s) for s in more]
        missing_backup_events(events[-len(more):], [])
        suite = Suite(events, {})
    owner = desk.owners_from(suite)[oid]
    assert owner["vm_count"] == "2"
    assert owner["next_step"] == "Call again Friday" and owner["next_date"] == "2026-12-11"
    assert len(owner["log"]) == 2 and desk.last_outcome(owner) == "Left VM · 12/05/2026"


def test_wrong_number_marks_the_number_and_sinks_it():
    oid, saves = basic()
    suite, events = suite_from(saves)
    owner = desk.owners_from(suite)[oid]
    more = desk.log_call(owner, "Wrong number", "Restaurant", "", None, "(713) 555-0142", TODAY)
    events += [make_event(*s) for s in more]
    owner = desk.owners_from(Suite(events, {}))[oid]
    assert [(p["number"], p["state"]) for p in owner["phones"]] == [("281-555-0177", "Works"), ("(713) 555-0142", "Wrong")]
    assert owner["status"] == "Cold call"  # another working number remains, so the owner is not written off
    assert desk.best_phone(owner) == "281-555-0177"


def test_only_working_number_wrong_marks_owner_wrong():
    oid, saves = desk.new_owner("Solo", phone="(713) 555-0142")
    suite, events = suite_from(saves)
    owner = desk.owners_from(suite)[oid]
    events += [make_event(*s) for s in desk.log_call(owner, "Wrong number", "", "", None, "(713) 555-0142", TODAY)]
    assert desk.owners_from(Suite(events, {}))[oid]["status"] == "Wrong number"


def test_today_buckets_skip_inactive_and_order_by_date():
    saves = []
    for name, status, day in [("A", "Cold call", "2026-12-04"), ("B", "Gold contact", "2026-12-05"), ("C", "Cold call", "2026-12-05"),
                              ("D", "Cold call", "2026-12-09"), ("E", "Don't call again", "2026-12-05"), ("F", "Cold call", "2026-12-30"),
                              ("G", "Cold call", "")]:
        oid, s = desk.new_owner(name, status=status)
        card = dict(s[0][2], next_date=day) if day else s[0][2]
        saves.append(("suite_owner", oid, card))
    owners = desk.owners_from(suite_from(saves)[0])
    overdue, due, soon = desk.buckets(owners, TODAY)
    assert [o["title"] for o in overdue] == ["A"]
    assert [o["title"] for o in due] == ["B", "C"]  # gold contact first
    assert [o["title"] for o in soon] == ["D"]


def test_search_by_name_station_and_phone_digits():
    oid, saves = basic()
    owners = desk.owners_from(suite_from(saves)[0])
    assert desk.search(owners, "okafor") and desk.search(owners, "westpark") and desk.search(owners, "713555")
    assert not desk.search(owners, "zzz") and not desk.search(owners, "12")
    assert not desk.search(owners, "okafor", ("Gold contact",))


def test_quick_dates_and_short_dates():
    assert not hasattr(desk, "tel_link")  # he calls in Webex; the app offers no dial link
    q = desk.quick_dates(TODAY)
    assert q["Tomorrow"] == date(2026, 12, 6) and q["Friday"] == date(2026, 12, 11) and q["Next week"] == date(2026, 12, 7)
    assert desk.short_date("2026-12-05", TODAY) == "Today" and desk.short_date("2026-12-06", TODAY) == "Tomorrow"


def test_calling_desk_page_renders_and_old_pages_still_open(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest
    monkeypatch.setenv("PROSPECT_STORAGE", "local")
    monkeypatch.setenv("PROSPECT_LOCAL_DB", str(tmp_path / "a.sqlite"))
    from pathlib import Path
    at = AppTest.from_file(str(Path(__file__).resolve().parent.parent / "app.py"), default_timeout=60)
    at.session_state["suite_page"] = "Calling desk"
    at.run()
    assert not at.exception, at.exception
    assert any("No one on the desk yet" in i.value for i in at.info)    # Phase 3: new empty state (was "No owners yet")
    at.session_state["suite_page"] = "Dashboard"
    at.run()
    assert not at.exception, at.exception
