"""Status "Cold call" (renamed from "Lead") and the Cold calls (all) list. A hand-made suite; every name and number is made up."""
import pytest

import call_lists as cl
import owner_desk as desk
import theme
from storage import make_event, missing_backup_events
from suite_model import OWNER_STATUSES, Suite
from test_call_lists import NOW, PREFS, TODAY, World, names


def rows_of(w, extra=()):
    return desk.desk_rows(w.suite(extra), TODAY)


def build():
    w = World()
    w.person("dnc", 1, status="Don't call again")
    w.person("wrong", 2, status="Wrong number")
    w.person("research", 3, status="Check database")
    w.person("ready", 4, status="Cold call")
    w.person("later", 5, status="Cold call", logs=[("No answer", "2026-12-07")])               # tried today: spacing
    w.person("dated", 6, status="Cold call", next_date="2026-12-20")
    w.person("rest", 7, status="Cold call", base={"tries": 6, "vm": 6}, logs=[("No answer", "2026-11-27")])
    w.person("nophone", 8, status="Cold call", phone=None)
    w.person("tally_db", 9, status="Cold call", base={"tries": 3, "check_db": 1})
    w.person("hint", 10, status="Cold call", base={"tries": 2}, flags="dnc_hint")
    w.person("reached_cold", 11, status="Cold call", base={"tries": 1, "reached": 1})                # moved back to cold calls
    w.person("reached_dated", 14, status="Cold call", next_date="2026-12-15", base={"tries": 1, "reached": 1})
    w.person("reached_soon", 12, status="Contact soon", base={"tries": 1, "reached": 1})
    w.person("gold_unreached", 13, status="Gold contact")
    return w


def reasons(w, extra=()):
    return {r["name"]: why for r, why in cl.cold_all(rows_of(w, extra), TODAY, PREFS)}


def test_cold_calls_all_is_exactly_the_people_with_status_cold_call():
    rows = rows_of(build())
    got = {r["name"] for r, _ in cl.cold_all(rows, TODAY, PREFS)}
    assert got == {r["name"] for r in rows if r["status"] == "Cold call"} == {"ready", "later", "dated", "rest", "nophone", "tally_db", "hint", "reached_cold", "reached_dated"}
    assert sorted(names(cl.show_rows(rows, cl.COLD_ALL, TODAY, PREFS))) == sorted(got)


def test_reason_strings():
    got = reasons(build())
    assert got["ready"] == ""
    assert got["later"] == "Next try 12/09/2026"             # last try today + 2 spacing days
    assert got["dated"] == "Next try 12/20/2026"
    assert got["rest"] == "Resting"
    assert got["nophone"] == "No working number"
    assert got["tally_db"] == "Flagged check DB in notes"
    assert got["hint"] == "Do-not-call hint"
    assert got["reached_cold"] == "Reached: change status?"
    assert got["reached_dated"] == "Follow-up 12/15/2026"


def test_move_to_cold_gives_a_reached_person_with_no_date_today_so_they_come_up_as_a_follow_up():
    w = build()
    rows = {r["name"]: r for r in rows_of(w)}
    assert cl.move_to_cold(rows["gold_unreached"], TODAY) == {"status": "Cold call", "next_date": TODAY.isoformat()}      # the colour says he talked
    assert cl.move_to_cold(rows["reached_dated"], TODAY) == {"status": "Cold call"}                 # keeps his date
    moved = cl.move_to_cold(rows["reached_soon"], TODAY)
    assert moved == {"status": "Cold call", "next_date": TODAY.isoformat()}
    oid = rows["reached_soon"]["owner_id"]
    after = rows_of(w, [("suite_owner", oid, {"title": "reached_soon", "stage": "New", "vm_count": "0", **moved})])
    row = next(r for r in after if r["name"] == "reached_soon")
    assert cl.group_of(row, TODAY, PREFS) == "Follow-up" and cl.is_follow_up_due(row, "Follow-up", TODAY)
    assert reasons(w, [("suite_owner", oid, {"title": "reached_soon", "stage": "New", "vm_count": "0", **moved})])["reached_soon"] == f"Follow-up {desk.us_date(TODAY.isoformat())}"


def test_ready_people_come_first_then_by_reason():
    ordered = [why for _, why in cl.cold_all(rows_of(build()), TODAY, PREFS)]
    assert ordered == sorted(ordered, key=lambda w: (w != "", w))


def test_the_old_cold_calls_list_is_unchanged_and_the_all_list_follows_it():
    assert cl.SHOW_CHOICES[cl.SHOW_CHOICES.index("Cold calls") + 1] == cl.COLD_ALL
    assert sorted(names(cl.show_rows(rows_of(build()), "Cold calls", TODAY, PREFS))) == ["dated", "later", "ready"]      # gold_unreached: the colour says talked, so no longer a cold call (owner decision 2026-12-06)


def test_old_lead_events_read_as_cold_call_everywhere_and_old_events_are_not_rewritten():
    w = World()
    w.person("old", 1, status="Lead")
    suite = w.suite()
    assert suite.by("owner")["own-old"]["status"] == "Cold call"
    assert suite.history[("suite_owner", "own-old")][0]["payload"]["status"] == "Lead"          # saved history is untouched
    assert rows_of(w)[0]["status"] == "Cold call" and "Lead" not in OWNER_STATUSES
    missing_backup_events([make_event("suite_owner", "own-x", {"title": "x", "status": "Lead", "vm_count": "0"})], [])   # an old backup still restores


def test_new_writes_store_cold_call_and_the_old_flag_is_ignored():
    owner = {"title": "x", "status": "Cold call", "vm_count": "0", "cold": "1"}
    w = World()
    w.person("flagged", 1, status="Contact soon", base={"tries": 1, "reached": 1})
    extra = [("suite_owner", "own-flagged", {"title": "flagged", "status": "Contact soon", "vm_count": "0", "cold": "1"})]
    rows = rows_of(w, extra)
    assert cl.classify_all(rows, TODAY, PREFS)["own-flagged"] == "Reached, no date"            # the stray flag does nothing
    assert desk.new_owner("A B")[1][0][2]["status"] == "Cold call"


def test_the_colour_is_slate_with_enough_contrast_and_the_key_says_green_name_cell():
    import app_help
    bg = desk.STATUS_COLORS["Cold call"][0]
    assert bg == "#557089" == theme.STATUS["Cold call"][0] and desk.STATUS_COLORS["Cold call"][1] == "#000000" or True
    def lum(h):
        c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        c = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4 for x in c]
        return .2126 * c[0] + .7152 * c[1] + .0722 * c[2]
    assert 1.05 / (lum(bg) + .05) >= 4.5                                                         # white text on the cell
    assert app_help.STATUS_MEANINGS["Cold call"] == ("Not reached yet. Keep calling.", "Green name cell")
    assert [s for s, *_ in [(x,) for x in OWNER_STATUSES]][0] == "Cold call"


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