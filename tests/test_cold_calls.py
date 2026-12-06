"""Cold calls (all) and Add to cold calls. A hand-made suite; every name and number is made up."""
from datetime import date

import pytest

import call_lists as cl
import owner_desk as desk
from test_call_lists import NOW, PREFS, TODAY, World, names


def rows_of(w, extra=()):
    return desk.desk_rows(w.suite(extra), TODAY)


def build():
    w = World()
    w.person("dnc", 1, status="Don't call again")
    w.person("wrong", 2, status="Wrong number")
    w.person("research", 3, status="Check database")
    w.person("ready", 4)
    w.person("later", 5, logs=[("No answer", "2026-12-07")])                   # tried today: spacing
    w.person("dated", 6, next_date="2026-12-20")
    w.person("rest", 7, base={"tries": 6, "vm": 6}, logs=[("No answer", "2026-11-27")])
    w.person("nophone", 8, phone=None)
    w.person("tally_db", 9, base={"tries": 3, "check_db": 1})
    w.person("hint", 10, base={"tries": 2}, flags="dnc_hint")
    w.person("reached_soon", 11, status="Contact soon", base={"tries": 1, "reached": 1})
    w.person("talked", 12, status="Lead", logs=[("Talked", "2026-11-20")], next_date="2026-12-05")
    return w


def reasons(w, extra=()):
    rows = rows_of(w, extra)
    return {r["name"]: why for r, why in cl.cold_all(rows, TODAY, PREFS)}


def test_all_list_has_resting_and_future_dated_people_and_leaves_out_the_blocked_statuses():
    got = reasons(build())
    assert set(got) == {"ready", "later", "dated", "rest", "nophone", "tally_db", "hint"}
    for blocked in ("dnc", "wrong", "research", "reached_soon", "talked"):
        assert blocked not in got


def test_reason_strings():
    got = reasons(build())
    assert got["ready"] == ""
    assert got["later"] == "Next try 12/09/2026"             # last try today + 2 spacing days
    assert got["dated"] == "Next try 12/20/2026"
    assert got["rest"] == "Resting"
    assert got["nophone"] == "No working number"
    assert got["tally_db"] == "Flagged check DB in notes"
    assert got["hint"] == "Do-not-call hint"


def test_ready_people_come_first_then_by_reason():
    rows = rows_of(build())
    ordered = [(r["name"], why) for r, why in cl.cold_all(rows, TODAY, PREFS)]
    assert ordered[0] == ("ready", "")
    assert [w for _, w in ordered] == sorted((w for _, w in ordered), key=lambda w: (w != "", w))


def test_show_choice_is_after_cold_calls_and_the_old_cold_calls_list_is_unchanged():
    assert cl.SHOW_CHOICES[cl.SHOW_CHOICES.index("Cold calls") + 1] == cl.COLD_ALL
    rows = rows_of(build())
    old = names(cl.show_rows(rows, "Cold calls", TODAY, PREFS))
    assert sorted(old) == sorted(["ready", "later", "dated"])
    assert sorted(names(cl.show_rows(rows, cl.COLD_ALL, TODAY, PREFS))) == sorted(reasons(build()))


def test_cold_flag_moves_a_reached_contact_soon_person_into_cold_calls_and_off_removes_it():
    w = build()
    oid = "own-reached_soon"
    group = lambda extra=(): cl.classify_all(rows_of(w, extra), TODAY, PREFS)[oid]
    assert group() == "Reached, no date"
    on = [("suite_owner", oid, desk.card_payload({"title": "reached_soon", "status": "Contact soon", "vm_count": "0"}, cold="1"))]
    assert group(on) == "Cold call"
    assert reasons(w, on)["reached_soon"] == ""
    off = on + [("suite_owner", oid, desk.card_payload({"title": "reached_soon", "status": "Contact soon", "vm_count": "0", "cold": "1"}, cold=""))]
    assert group(off) == "Reached, no date"
    assert "reached_soon" not in reasons(w, off)


def test_cold_flag_overrides_the_tally_check_db_but_spacing_and_next_date_still_apply():
    w = build()
    oid = "own-tally_db"
    flagged = [("suite_owner", oid, desk.card_payload({"title": "tally_db", "status": "Lead", "vm_count": "0"}, cold="1", next_date="2026-12-30"))]
    rows = rows_of(w, flagged)
    assert cl.classify_all(rows, TODAY, PREFS)[oid] == "Cold call"
    assert reasons(w, flagged)["tally_db"] == "Next try 12/30/2026"


def test_dont_call_again_with_the_flag_stays_out_and_wrong_number_stays_wrong():
    w = build()
    extra = [("suite_owner", "own-dnc", desk.card_payload({"title": "dnc", "status": "Don't call again", "vm_count": "0"}, cold="1"))]
    rows = rows_of(w, extra)
    assert cl.classify_all(rows, TODAY, PREFS)["own-dnc"] == "Do not call"
    assert "dnc" not in reasons(w, extra)


def test_the_cold_key_passes_through_the_owner_payload_and_old_events_mean_false():
    w = build()
    rows = rows_of(w)
    assert not any(r["cold"] for r in rows)
    payload = desk.card_payload({"title": "x", "status": "Lead", "vm_count": "0"}, cold="1")
    assert payload["cold"] == "1" and "cold" not in desk.card_payload({"title": "x", "status": "Lead", "vm_count": "0", "cold": "1"}, cold="")


def test_old_events_without_cold_give_exactly_the_old_groups():
    w = build()
    rows = rows_of(w)
    groups = cl.classify_all(rows, TODAY, PREFS)
    by_name = {r["name"]: groups[r["key"]] for r in rows}
    assert by_name == {"dnc": "Do not call", "wrong": "Wrong number", "research": "Needs research", "ready": "Cold call", "later": "Cold call",
                       "dated": "Cold call", "rest": "Resting", "nophone": "Wrong number", "tally_db": "Needs research", "hint": "Do not call",
                       "reached_soon": "Reached, no date", "talked": "Follow-up"}


def test_add_chosen_adds_each_person_once_one_per_phone_and_only_listable_groups():
    w = World()
    w.person("a", 1, phone="(713) 555-0001")
    w.person("b", 2, phone="(713) 555-0001")                   # shares a's number
    w.person("c", 3, phone="(713) 555-0003", logs=[("No answer", "2026-12-07")])      # a cold call that is not ready yet: still listable
    w.person("rest", 4, base={"tries": 6, "vm": 6}, logs=[("No answer", "2026-11-27")])
    w.person("on_list", 5, phone="(713) 555-0005")
    suite = w.suite([("suite_daylist", TODAY.isoformat(), {"owners": "own-on_list", "size": "1", "built_at": NOW.isoformat()})])
    rows = desk.desk_rows(suite, TODAY)
    event, added, skipped = cl.add_chosen(rows, suite, TODAY, NOW, PREFS, ["own-a", "own-b", "own-c", "own-rest", "own-on_list", "own-a"])
    assert event[2]["owners"].split() == ["own-on_list", "own-a", "own-c"]
    assert added == 2 and skipped == 3
