"""BLUEPRINT_V3.md 7.8: exact tries, reached, last tried. Made-up people only."""
from datetime import date

import owner_desk as desk
import tries as dials
from storage import make_event, missing_backup_events
from suite_model import Suite

TODAY = date(2026, 12, 7)


def build(saves):
    events = [make_event(k, t, p) for k, t, p in saves]
    missing_backup_events(events, [])
    return Suite(events, {})


def person(**baseline):
    oid, saves = desk.new_owner("Tri Es", phone="(713) 555-0111")
    if baseline:
        saves.append(("suite_baseline", f"base-{oid}", {"owner": oid, **{k: str(v) for k, v in baseline.items()}}))
    return oid, saves


def info_for(saves, oid):
    suite = build(saves)
    return dials.tries_of(desk.owners_from(suite)[oid], dials.baselines_from(suite).get(oid))


def test_no_history_means_zero_tries_and_never():
    oid, saves = person()
    info = info_for(saves, oid)
    assert info["total"] == 0 and not info["reached"] and info["last_tried"] == "" and not info["before_app"]
    assert dials.last_tried_text(info, TODAY) == "never"
    assert dials.tries_line(info, TODAY) == "0 tries · not called yet · never reached"


def test_excel_tally_is_the_starting_point_and_has_no_dates():
    oid, saves = person(tries=6, vm=4, vm_full=1, nothing=1, excel_outcome="left vm x4, full vm, nothing")
    info = info_for(saves, oid)
    assert info["total"] == 6 and info["vm"] == 4 and info["vm_full"] == 1 and info["nothing"] == 1 and info["no_answer"] == 0
    assert info["before_app"] and info["last_tried"] == "" and dials.last_tried_text(info, TODAY) == "before Dec 2026"
    assert dials.tries_line(info, TODAY) == "6 tries · 4 VM · 1 VM full · 1 nothing · last before Dec 2026 · never reached"
    o2, s2 = person(tries=6, vm=3, nothing=2, no_answer=1)
    both = info_for(s2, o2)
    assert dials.tries_line(both, TODAY).startswith("6 tries · 3 VM · 2 nothing · 1 no answer")


def test_every_app_logged_try_adds_exactly_one_and_non_tries_add_none():
    oid, saves = person(tries=3, vm=3)
    for n, (outcome, ch) in enumerate([("Left VM", "Call"), ("VM full", "Call"), ("No voicemail", "Call"), ("Nothing", "Call"), ("No answer", "Call"), ("Talked", "Call"),
                                       ("Wrong number", "Call"), ("Reached wrong person", "Call"), ("Note only", "Email"),
                                       ("Note only", "Text"), ("Note only", "")]):
        owner = desk.owners_from(build(saves))[oid]
        saves += desk.log_call(owner, outcome, f"n{n}", "", None, "", date(2026, 12, 1 + n), channel=ch)
    info = info_for(saves, oid)
    # only unanswered dials count ("that number plus VM equals attempts"); a talk sets reached and adds nothing
    assert info["total"] == 3 + 5 and info["app_tries"] == 5
    assert (info["vm"], info["vm_full"], info["no_vm"], info["nothing"], info["no_answer"], info["other"]) == (4, 1, 1, 1, 1, 0)
    assert info["reached"] and not info["before_app"]
    assert info["last_tried"] == "2026-12-05"                      # newest counted dial (the 5th); the talk and the later notes are not tries


def test_xn_in_a_note_never_adds_n_tries():
    oid, saves = person()
    owner = desk.owners_from(build(saves))[oid]
    saves += desk.log_call(owner, "Left VM", "left vm x6", "", None, "", TODAY, vm_count=6)
    info = info_for(saves, oid)
    assert info["total"] == 1


def test_imported_notes_without_a_date_are_never_counted_twice():
    oid, saves = person(tries=2, no_answer=2)
    saves.append(("suite_owner_log", "xl-n1", {"owner": oid, "outcome": "No answer", "notes": "nothing x2"}))
    saves.append(("suite_owner_log", "xl-n2", {"owner": oid, "outcome": "Talked", "notes": "contact"}))
    info = info_for(saves, oid)
    assert info["total"] == 2 and not info["reached"]           # reached comes from the tally, not from an undated note


def test_reached_from_the_tally_or_an_app_logged_talk_or_meeting():
    oid, saves = person(tries=1, reached=1)
    assert info_for(saves, oid)["reached"]
    oid, saves = person()
    owner = desk.owners_from(build(saves))[oid]
    assert info_for(saves + desk.log_call(owner, "Talked", "x", "", None, "", TODAY), oid)["reached"]
    assert info_for(saves + desk.log_call(owner, "Talked", "met", "", None, "", TODAY, channel="Meeting"), oid)["reached"]
    assert not info_for(saves + desk.log_call(owner, "Left VM", "x", "", None, "", TODAY), oid)["reached"]
    assert not info_for(saves + desk.log_call(owner, "Note only", "emailed", "", None, "", TODAY, channel="Email"), oid)["reached"]


def test_a_voided_note_is_not_counted():
    oid, saves = person()
    owner = desk.owners_from(build(saves))[oid]
    made = desk.log_call(owner, "Talked", "oops", "", None, "", TODAY)
    undo = desk.undo_saves(made, desk.previous_payloads(build(saves), made))
    info = info_for(saves + made + undo, oid)
    assert info["total"] == 0 and not info["reached"]


def test_tries_by_number_come_only_from_app_logs():
    oid, saves = person(tries=5, vm=5)
    for number in ("(713) 555-0111", "713-555-0111", "(281) 555-0199"):
        owner = desk.owners_from(build(saves))[oid]
        saves += desk.log_call(owner, "No answer", "", "", None, number, TODAY)
    info = info_for(saves, oid)
    assert info["by_number"] == {"7135550111": 2, "2815550199": 1} and info["total"] == 8


def test_last_tried_uses_the_exact_time_when_known():
    from datetime import datetime, timedelta, timezone
    oid, saves = person()
    owner = desk.owners_from(build(saves))[oid]
    mst = timezone(timedelta(hours=-7))
    saves += desk.log_call(owner, "No answer", "", "", None, "", date(2026, 12, 1), when=datetime(2026, 12, 1, 16, 10, tzinfo=mst))
    saves += desk.log_call(owner, "No answer", "", "", None, "", date(2026, 12, 4), when=datetime(2026, 12, 4, 9, 5, tzinfo=mst))
    info = info_for(saves, oid)
    assert info["last_dates"][0].startswith("2026-12-04T09:05")
    assert dials.last_tried_text(info, TODAY) == "Fri 9:05 am"
    no_time = {**info, "last_tried": "2026-12-05"}
    assert dials.last_tried_text(no_time, TODAY) == "Dec 5"


def test_uncertain_tally_shows_a_plus_and_a_question_mark():
    oid, saves = person(tries=3, uncertain=1)
    info = info_for(saves, oid)
    assert dials.tries_label(info) == "3+?" and info["uncertain"]
    assert dials.tries_line(info, TODAY).startswith("3+? tries")


def test_flags_travel_with_the_tally():
    oid, saves = person(tries=1)
    saves[-1] = ("suite_baseline", f"base-{oid}", {"owner": oid, "tries": "1", "flags": "wrong_hint shared:14,27"})
    assert info_for(saves, oid)["flags"] == ["wrong_hint", "shared:14,27"]


def test_rows_carry_the_tries():
    oid, saves = person(tries=4, vm=4)
    row = {r["key"]: r for r in desk.desk_rows(build(saves), TODAY)}[oid]
    assert row["calls"] == 4 and row["tries"]["vm"] == 4


def test_a_person_he_talked_to_reads_talked_before_and_a_talk_adds_no_try():
    oid, saves = person(tries=3, vm=2, nothing=1, reached=1)
    assert dials.tries_line(info_for(saves, oid), TODAY).startswith("3 tries · 2 VM · 1 nothing · last before Dec 2026 · talked before")
    oid, saves = person()
    owner = desk.owners_from(build(saves))[oid]
    saves += desk.log_call(owner, "Talked", "spoke", "", None, "", TODAY)
    info = info_for(saves, oid)
    assert info["total"] == 0 and info["reached"] and dials.tries_line(info, TODAY) == "0 tries · talked before"


def test_a_contact_in_his_tally_adds_no_attempt():
    oid, saves = person(tries=0, reached=1)
    info = info_for(saves, oid)
    assert info["total"] == 0 and info["reached"]


def test_a_newer_baseline_for_the_same_person_replaces_the_older_one_and_only_the_latest_is_read():
    # tallies v2 over tallies v1: same target, new event id, later time. Only the latest record per person counts.
    oid, saves = desk.new_owner("Tri Es", phone="(713) 555-0111")
    old = make_event("suite_baseline", f"base-{oid}", {"owner": oid, "tries": "4", "vm": "3", "no_answer": "1", "reached": "1"})
    new = make_event("suite_baseline", f"base-{oid}", {"owner": oid, "tries": "3", "vm": "3", "reached": "1"})
    old["created_at"], new["created_at"] = "2026-12-06T03:46:40+00:00", "2026-12-06T06:30:00+00:00"
    assert old["event_id"] != new["event_id"]
    base = [make_event(k, t, p) for k, t, p in saves]
    for order in ([old, new], [new, old]):                       # however the Sheet lists them, time decides
        events = sorted(base + order, key=lambda e: e["created_at"])
        missing_backup_events(events, [])
        suite = Suite(events, {})
        info = dials.tries_of(desk.owners_from(suite)[oid], dials.baselines_from(suite)[oid])
        assert info["total"] == 3 and info["vm"] == 3 and info["no_answer"] == 0 and info["nothing"] == 0 and info["reached"]
