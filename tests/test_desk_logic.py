"""BLUEPRINT_V3.md 5.4, 5.5, 5A.7: what Save and next saves, the Table view edits, and the card's suggestions. Made-up people only."""
from datetime import date, datetime, timezone

import pytest

import call_lists as cl
import owner_desk as desk
from storage import make_event, missing_backup_events
from suite_model import Suite, validate_suite

TODAY = date(2026, 12, 7)
NOW = datetime(2026, 12, 7, 10, 30, tzinfo=timezone.utc)


def build(saves):
    events = [make_event(k, t, p) for k, t, p in saves]
    missing_backup_events(events, [])
    return Suite(events, {})


def world(extra=()):
    oid, saves = desk.new_owner("Ann Test", phone="(713) 555-0101")
    saves.append(desk.new_phone(oid, "(281) 555-0102"))
    saves.append(("suite_property", "prop-1", {**desk.new_property("1", station="Exxon One", street="1 Main St", city="Houston")[2], "owners": oid}))
    saves += list(extra)
    suite = build(saves)
    return oid, suite, desk.desk_rows(suite, TODAY)[0]


# ---------------------------------------------------------------- save_note
@pytest.mark.parametrize("text,outcome,channel", [("left vm, call tomorrow", "Left VM", "Call"), ("no answer", "No answer", "Call"),
                                                  ("vm full", "VM full", "Call"), ("wrong number", "Wrong number", "Call"),
                                                  ("talked, wants a value, call fri", "Talked", "Call")])
def test_save_note_reads_what_he_typed(text, outcome, channel):
    oid, suite, row = world()
    saves, reading = desk.save_note(row["owner"], text, TODAY, NOW, row["stations"])
    log = next(p for k, _, p in saves if k == "suite_owner_log")
    assert log["outcome"] == outcome and log["channel"] == channel and log["owner"] == oid and log["pid"] == "1"
    assert log["notes"] == text and log["logged_on"] == "2026-12-07" and log["logged_at"].startswith("2026-12-07T10:30")
    for kind, _, payload in saves:
        validate_suite(kind, payload)


def test_left_vm_without_a_date_suggests_one_and_counts_one_try():
    oid, suite, row = world()
    saves, reading = desk.save_note(row["owner"], "left vm", TODAY, NOW, row["stations"])
    assert reading.next_date and reading.is_try
    log = next(p for k, _, p in saves if k == "suite_owner_log")
    assert log["next_date"] == reading.next_date.isoformat()


def test_the_number_on_the_note_is_the_best_working_number_or_the_one_he_named():
    oid, suite, row = world()
    log = lambda text: next(p for k, _, p in desk.save_note(row["owner"], text, TODAY, NOW, row["stations"])[0] if k == "suite_owner_log")
    assert log("no answer")["number"] == "(713) 555-0101"
    assert log("no answer on num 2")["number"] == "(281) 555-0102"
    assert log("talked, wants a value")["number"] == "(713) 555-0101"      # a conversation is a dial on the number he called
    assert "number" not in log("sent email")                              # an email is not a dial


def test_wrong_number_marks_that_phone_wrong():
    oid, suite, row = world()
    saves, _ = desk.save_note(row["owner"], "wrong number", TODAY, NOW, row["stations"])
    phones = [p for k, _, p in saves if k == "suite_phone"]
    assert len(phones) == 1 and phones[0]["state"] == "Wrong"


def test_a_status_word_changes_the_status_and_dont_call_has_no_date():
    oid, suite, row = world()
    saves, reading = desk.save_note(row["owner"], "don't call again", TODAY, NOW, row["stations"])
    card = next(p for k, _, p in saves if k == "suite_owner")
    assert card["status"] == "Don't call again" and reading.next_date is None and "next_date" not in card


def test_empty_note_is_refused():
    oid, suite, row = world()
    with pytest.raises(ValueError, match="Type what happened first"):
        desk.save_note(row["owner"], "   ", TODAY, NOW, row["stations"])


def test_no_pid_when_a_person_has_two_stations():
    oid, suite, row = world([("suite_property", "prop-2", {**desk.new_property("2", station="Shell Two")[2], "owners": ""})])
    two = [row["stations"][0], {"pid": "2"}]
    saves, _ = desk.save_note(row["owner"], "no answer", TODAY, NOW, two)
    assert "pid" not in next(p for k, _, p in saves if k == "suite_owner_log")


def test_a_shared_number_adds_a_called_via_note_for_the_other_person_only_for_a_try():
    oid, suite, row = world()
    other = {"owner_id": "own-other", "pids": ["9"]}
    saves, _ = desk.save_note(row["owner"], "no answer", TODAY, NOW, row["stations"], shared=[other])
    via = [p for k, _, p in saves if k == "suite_owner_log" and p["owner"] == "own-other"]
    assert len(via) == 1 and via[0]["outcome"] == "Note only" and "Called via #1" in via[0]["notes"]
    saves, _ = desk.save_note(row["owner"], "talked, wants a value", TODAY, NOW, row["stations"], shared=[other])
    assert len([p for k, _, p in saves if k == "suite_owner_log" and p["owner"] == "own-other"]) == 1   # a talk is a dial too: nobody calls it twice
    saves, _ = desk.save_note(row["owner"], "sent email", TODAY, NOW, row["stations"], shared=[other])
    assert not [p for k, _, p in saves if k == "suite_owner_log" and p["owner"] == "own-other"]        # an email is not a dial
    saves, _ = desk.save_note(row["owner"], "no answer", TODAY, NOW, row["stations"], shared=[{"owner_id": "", "pids": ["9"]}])
    assert len([k for k, _, _ in saves if k == "suite_owner_log"]) == 1                                # a station with no owner gets no note


def test_undo_after_save_note_puts_everything_back():
    oid, suite, row = world()
    saves, _ = desk.save_note(row["owner"], "wrong number", TODAY, NOW, row["stations"])
    previous = desk.previous_payloads(suite, saves)
    undo = desk.undo_saves(saves, previous)
    kinds = {k for k, _, _ in undo}
    assert kinds == {"suite_owner_log", "suite_owner", "suite_phone"}
    assert next(p for k, _, p in undo if k == "suite_owner_log")["void"] == "1"
    assert next(p for k, _, p in undo if k == "suite_phone")["state"] != "Wrong"


# ---------------------------------------------------------------- table edits
def test_table_edit_one_person_cell_makes_one_owner_event():
    oid, suite, row = world()
    saves, problems = desk.table_edits([row], {0: {"Email": "ann@example.test"}})
    assert not problems and [k for k, _, _ in saves] == ["suite_owner"] and saves[0][2]["email"] == "ann@example.test"


def test_table_edit_person_and_station_and_direct_fields_make_one_event_each():
    oid, suite, row = world()
    saves, problems = desk.table_edits([row], {0: {"Email": "a@example.test", "Role": "Owner", "Mailing address": "PO Box 1", "Street": "9 Elm St",
                                                   "Assigned to (station)": "Hamza"}})
    assert not problems
    kinds = [k for k, _, _ in saves]
    assert kinds.count("suite_owner") == 1 and kinds.count("suite_property") == 1
    card = next(p for k, _, p in saves if k == "suite_owner")
    assert card["email"] == "a@example.test" and card["role"] == "Owner" and card["address"] == "PO Box 1"
    prop = next(p for k, _, p in saves if k == "suite_property")
    assert prop["street"] == "9 Elm St" and prop["assigned"] == "Hamza" and prop["pid"] == "1" and prop["owners"] == oid
    for kind, _, payload in saves:
        validate_suite(kind, payload)


def test_table_edit_direct_field_alone_and_clearing_it():
    oid, suite, row = world()
    saves, _ = desk.table_edits([row], {0: {"Role": "Owner"}})
    assert saves[0][2]["role"] == "Owner"
    owner = {**row["owner"], "role": "Owner"}
    saves, _ = desk.table_edits([{**row, "owner": owner}], {0: {"Role": ""}})
    assert "role" not in saves[0][2]


def test_table_edit_problems_are_listed_and_the_caller_saves_nothing():
    oid, suite, row = world()
    saves, problems = desk.table_edits([row], {0: {"Status": "Nonsense", "Next call": "not a date", "Opportunity stage": "Nope"}})
    assert len(problems) == 3
    assert not [s for s in saves if s[0] == "suite_owner"]


def test_table_edit_on_a_station_with_no_owner_cannot_change_person_fields():
    oid, suite, row = world()
    orphan = {"owner": None, "owner_id": "", "name": "No owner yet · X", "stations": row["stations"]}
    saves, problems = desk.table_edits([orphan], {0: {"Email": "x@example.test"}})
    assert problems and "add an owner" in problems[0].lower()
    saves, problems = desk.table_edits([orphan], {0: {"City": "Katy"}})
    assert not problems and saves[0][2]["city"] == "Katy"


# ---------------------------------------------------------------- the card's suggestions (5A.7)
def logs(*items):
    return [("suite_owner_log", f"log-{i}", {"owner": "OID", "outcome": o, "logged_on": at[:10], "logged_at": at, "number": n})
            for i, (o, at, n) in enumerate(items)]


def row_with_logs(items):
    oid, base = desk.new_owner("Ann Test", phone="(713) 555-0101")
    saves = base + [desk.new_phone(oid, "(281) 555-0102")]
    saves += [("suite_owner_log", t, {**p, "owner": oid}) for _, t, p in logs(*items)]
    return desk.desk_rows(build(saves), TODAY)[0]


def test_after_three_unanswered_tries_the_other_number_goes_first():
    row = row_with_logs([("No answer", f"2026-12-0{d}T09:00:00+00:00", "(713) 555-0101") for d in (1, 2, 3)])
    got = cl.card_hints(row, TODAY)
    assert got["numbers"][0] == "(281) 555-0102" and any("Try (281) 555-0102 next" in h for h in got["hints"])


def test_no_switch_when_reached_or_when_the_first_number_has_fewer_than_three():
    short = row_with_logs([("No answer", "2026-12-01T09:00:00+00:00", "(713) 555-0101")])
    assert cl.card_hints(short, TODAY)["numbers"][0] == "(713) 555-0101"
    reached = row_with_logs([("No answer", f"2026-12-0{d}T09:00:00+00:00", "(713) 555-0101") for d in (1, 2, 3)] +
                            [("Talked", "2026-12-04T09:00:00+00:00", "")])
    assert cl.card_hints(reached, TODAY)["numbers"][0] == "(713) 555-0101"


def test_time_of_day_hint_after_three_morning_tries():
    row = row_with_logs([("No answer", f"2026-12-0{d}T09:15:00-07:00", "") for d in (1, 2, 3)])
    assert any("mornings" in h for h in cl.card_hints(row, TODAY)["hints"])
    late = row_with_logs([("No answer", f"2026-12-0{d}T16:15:00-07:00", "") for d in (1, 2, 3)])
    assert any("late afternoon" in h for h in cl.card_hints(late, TODAY)["hints"])
    mixed = row_with_logs([("No answer", "2026-12-01T09:15:00-07:00", ""), ("No answer", "2026-12-02T16:15:00-07:00", ""), ("No answer", "2026-12-03T09:15:00-07:00", "")])
    assert not [h for h in cl.card_hints(mixed, TODAY)["hints"] if "Last 3 tries" in h]
