"""BLUEPRINT_V3.md section 5A: the daily call list. A hand-made suite; every name, number and note is made up."""
import csv
import io
from datetime import date, datetime, timedelta, timezone

import pytest

import call_lists as cl
import owner_desk as desk
from storage import make_event, missing_backup_events
from suite_model import Suite

TODAY = date(2026, 12, 7)                      # a Monday
NOW = datetime(2026, 12, 7, 8, 0, tzinfo=timezone(timedelta(hours=-7)))
PREFS = dict(cl.DEFAULT_PREFS)


class World:
    """Builds events for made-up people. Each person: a card, phones, a station, an optional tally and dated calls."""
    def __init__(self):
        self.saves, self.n = [], 0

    def person(self, name, pid, phone="auto", status="Lead", base=None, logs=(), next_date="", states=None, flags=""):
        self.n += 1
        oid = f"own-{name}"
        card = {"title": name, "status": status, "stage": "New", "vm_count": "0"}
        if next_date:
            card["next_date"] = next_date
        self.saves.append(("suite_owner", oid, card))
        numbers = [] if phone is None else ([f"(713) 555-{self.n:04d}"] if phone == "auto" else ([phone] if isinstance(phone, str) else phone))
        for i, number in enumerate(numbers):
            self.saves.append(("suite_phone", f"{oid}:p{i}", {"owner": oid, "number": number, "state": (states or ["Works"] * 9)[i]}))
        self.saves.append(("suite_property", f"prop-{pid}", {"pid": str(pid), "station": f"Station {name}", "street": f"{pid} Test St", "owners": oid}))
        if base is not None or flags:
            payload = {"owner": oid, "tries": str((base or {}).get("tries", 0))}
            payload.update({k: str(v) for k, v in (base or {}).items() if k != "tries"})
            if flags:
                payload["flags"] = flags
            self.saves.append(("suite_baseline", f"base-{oid}", payload))
        for i, (outcome, day) in enumerate(logs):
            self.saves.append(("suite_owner_log", f"{oid}:l{i}", {"owner": oid, "outcome": outcome, "logged_on": day, "notes": f"note {i}"}))
        return oid

    def suite(self, extra=()):
        events = [make_event(k, t, p) for k, t, p in [*self.saves, *extra]]
        missing_backup_events(events, [])
        return Suite(events, {})


def names(rows):
    return [r["name"] for r in rows]


def build_world():
    w = World()
    w.person("dnc", 1, status="Don't call again")
    w.person("dnc_hint", 2, base={"tries": 2}, flags="dnc_hint")
    w.person("wrong", 3, status="Wrong number")
    w.person("nophone", 4, phone=None)
    w.person("allwrong", 5, phone="(713) 555-9001", states=["Wrong"])
    w.person("research", 6, status="Check database")
    w.person("research_tally", 7, base={"tries": 3, "check_db": 1})
    w.person("fu_due_old", 8, base={"tries": 3, "reached": 1}, next_date="2026-12-01")
    w.person("fu_due_new", 9, logs=[("Talked", "2026-11-20")], next_date="2026-12-05")
    w.person("fu_future", 10, base={"tries": 1, "reached": 1}, next_date="2026-12-20")
    w.person("reached_nodate", 11, base={"tries": 1, "reached": 1})
    w.person("rest", 12, base={"tries": 6, "vm": 6}, logs=[("No answer", "2026-11-27")])
    w.person("back_from_rest", 13, base={"tries": 6, "vm": 6}, logs=[("No answer", "2026-10-20")])
    w.person("excel7", 14, base={"tries": 7, "vm": 7})
    w.person("c_a", 20, base={"tries": 2})
    w.person("c_b", 30, base={"tries": 2})
    w.person("c_c", 5, base={"tries": 0})
    w.person("c_d", 40, base={"tries": 5})
    w.person("dialed_today", 41, logs=[("No answer", "2026-12-07")])
    w.person("dialed_yesterday", 42, logs=[("No answer", "2026-12-06")])
    w.person("dialed_3d_ago", 43, logs=[("No answer", "2026-12-04")])
    w.person("future_date", 44, base={"tries": 1}, next_date="2026-12-10")
    w.person("s1", 50, phone="(713) 555-7777", base={"tries": 1})
    w.person("s2", 60, phone="(713) 555-7777", base={"tries": 3})
    w.person("s3", 70, phone="(713) 555-8888", base={"tries": 2})
    w.person("s4", 80, phone="(713) 555-8888", base={"tries": 2})
    w.person("b_low", 90, base={"tries": 0})
    w.person("b_high", 91, base={"tries": 4})
    return w


@pytest.fixture
def world():
    return build_world()


def rows_of(suite):
    return desk.desk_rows(suite, TODAY)


def groups_of(rows, prefs=PREFS):
    return {r["name"]: cl.group_of(r, TODAY, prefs) for r in rows}


# ---------------------------------------------------------------- 5A.1 groups
def test_every_person_is_in_exactly_one_group(world):
    rows = rows_of(world.suite())
    g = groups_of(rows)
    assert set(g.values()) <= set(cl.GROUPS) and len(g) == len(rows)
    expected = {"dnc": "Do not call", "dnc_hint": "Do not call", "wrong": "Wrong number", "nophone": "Wrong number",
                "allwrong": "Wrong number", "research": "Needs research", "research_tally": "Needs research",
                "fu_due_old": "Follow-up", "fu_due_new": "Follow-up", "fu_future": "Follow-up", "reached_nodate": "Reached, no date",
                "rest": "Resting", "back_from_rest": "Cold call", "excel7": "Cold call", "c_a": "Cold call", "c_d": "Cold call",
                "dialed_today": "Cold call", "future_date": "Cold call", "s1": "Cold call"}
    for name, group in expected.items():
        assert g[name] == group, name


def test_his_status_wins_and_the_order_of_groups_is_fixed():
    w = World()
    w.person("both", 1, status="Check database", base={"tries": 2, "reached": 1}, next_date="2026-12-01")   # research beats follow-up
    w.person("dnc_and_wrong", 2, status="Wrong number", flags="dnc_hint")                                  # DNC beats wrong number
    w.person("research_not_in_tally", 3, status="Check database")                                          # status alone is enough
    g = groups_of(rows_of(w.suite()))
    assert g == {"both": "Needs research", "dnc_and_wrong": "Do not call", "research_not_in_tally": "Needs research"}


def test_station_with_no_owner_is_its_own_group():
    suite = World().suite(extra=[("suite_property", "prop-1", {"pid": "1", "station": "Lonely", "street": "1 Main"})])
    assert groups_of(rows_of(suite)) == {"No owner yet · Lonely": "No owner yet"}


def test_hint_can_be_cleared_with_a_new_version_of_the_tally(world):
    suite = world.suite()
    oid = "own-research_tally"
    save = cl.clear_hint(suite, oid, "check_db")
    assert save[0] == "suite_baseline" and save[1] == f"base-{oid}" and "check_db" not in save[2] and save[2]["tries"] == "3"
    after = world.suite(extra=[save])
    assert groups_of(rows_of(after))["research_tally"] == "Cold call"
    assert len([e for e in after.history[("suite_baseline", f"base-{oid}")]]) == 2          # the old version is still in history
    save = cl.clear_hint(suite, "own-dnc_hint", "dnc_hint")
    assert "flags" not in save[2]
    assert groups_of(rows_of(world.suite(extra=[save])))["dnc_hint"] == "Cold call"
    with pytest.raises(ValueError):
        cl.clear_hint(suite, "own-nobody", "check_db")


def test_rest_and_return():
    rows = {r["name"]: r for r in rows_of(build_world().suite())}
    assert cl.group_of(rows["rest"], TODAY, PREFS) == "Resting"
    assert cl.group_of(rows["rest"], date(2026, 12, 26), PREFS) == "Resting"        # 29 days after Nov 27: still resting
    assert cl.group_of(rows["rest"], date(2026, 12, 27), PREFS) == "Cold call"      # 30 days: comes back by itself
    assert cl.group_of(rows["rest"], TODAY, {**PREFS, "tries_cap": 8}) == "Cold call"
    assert cl.group_of(rows["rest"], TODAY, {**PREFS, "rest_days": 5}) == "Cold call"


# ---------------------------------------------------------------- 5A.2 order, spacing, shared numbers
def lists(world, **over):
    prefs = {**PREFS, **over.pop("prefs", {})}
    rows = rows_of(world.suite())
    due, cold, also = cl.eligible(rows, TODAY, prefs, over.get("bands"))
    return rows, due, cold, also


def test_follow_ups_due_come_first_oldest_due_date_first(world):
    _, due, _, _ = lists(world)
    assert names(due) == ["fu_due_old", "fu_due_new"]


def test_nobody_reached_check_db_wrong_dnc_or_blocked_is_a_cold_call(world):
    _, due, cold, _ = lists(world)
    on_list = set(names(due + cold))
    for name in ("dnc", "dnc_hint", "wrong", "nophone", "allwrong", "research", "research_tally", "fu_future", "reached_nodate", "rest"):
        assert name not in on_list, name


def test_fewest_tries_then_higher_property_id_is_his_rule(world):
    _, _, cold, _ = lists(world, prefs={"order": "Fewest tries"})
    order = names(cold)
    # c_c has 0 tries; c_b and c_a tie on 2 tries and the higher Property ID (30) comes first; c_d has 5
    assert order.index("c_c") < order.index("c_b") < order.index("c_a") < order.index("c_d")
    assert order.index("c_d") < order.index("excel7")                       # 7 tries come after 5
    tries = [r["tries"]["total"] for r in cold]
    assert tries == sorted(tries)


def test_best_chance_puts_the_band_first_then_his_rule(world):
    bands = {"own-b_high": "High", "own-b_low": "Low", "own-c_c": "Medium", "own-c_d": "High"}
    _, _, cold, _ = lists(world, bands=bands)
    order = names(cold)
    assert order.index("b_high") < order.index("c_d")                                  # inside High: fewest tries first (4 before 5)
    assert order.index("c_d") < order.index("c_c") < order.index("b_low")              # High (5 tries) beats Medium (0), Medium beats Low
    assert order.index("c_d") < order.index("b_low")
    _, _, fewest, _ = lists(world, bands=bands, prefs={"order": "Fewest tries"})
    assert names(fewest).index("c_c") < names(fewest).index("b_high")                  # the score is ignored in his order
    assert names(fewest).index("b_low") < names(fewest).index("b_high")


def test_best_chance_ranks_by_the_score_itself_highest_first(world):
    # owner decision 2026-12-06: "rank by score". A Medium 34 now beats a Medium 15 even with more tries.
    scores = {"own-b_high": 40, "own-c_d": 34, "own-c_c": 15, "own-b_low": -5}
    _, _, cold, _ = lists(world, bands=scores)
    order = names(cold)
    assert order.index("b_high") < order.index("c_d") < order.index("c_c") < order.index("b_low")
    same = {"own-c_a": 20, "own-c_b": 20}                                             # a tie: fewest tries, then higher Property ID
    order = names(lists(world, bands=same)[2])
    assert order.index("c_b") < order.index("c_a")


def test_longest_since_last_try_order(world):
    _, _, cold, _ = lists(world, prefs={"order": "Longest since last try"})
    order = names(cold)
    assert order.index("c_c") < order.index("dialed_3d_ago")       # never tried is the longest of all
    assert order.index("back_from_rest") < order.index("dialed_3d_ago")


def test_spacing_and_typed_dates_keep_people_off_the_list(world):
    _, _, cold, _ = lists(world)
    on = set(names(cold))
    assert "dialed_today" not in on and "dialed_yesterday" not in on and "dialed_3d_ago" in on
    assert "future_date" not in on                                       # he asked for a later day
    _, _, cold1, _ = lists(world, prefs={"spacing_days": 1})
    assert "dialed_yesterday" in set(names(cold1)) and "dialed_today" not in set(names(cold1))


def test_one_row_per_phone_number_the_fewest_tries_wins_and_the_other_station_stays_attached(world):
    rows, _, cold, also = lists(world)
    on = names(cold)
    assert "s1" in on and "s2" not in on                         # 1 try beats 3 tries
    assert "s4" in on and "s3" not in on                         # tie on 2 tries -> higher Property ID (80)
    by = {r["name"]: r for r in rows}
    assert cl.also_text(by["s1"], also) == "also #60" and cl.also_text(by["s4"], also) == "also #70"
    assert cl.also_text(by["c_a"], also) == ""
    assert "Shared number" not in " ".join(cl.row_flags(by["s1"]))        # the tally flag is what shows the tag (see test_flags)


def test_flags():
    w = World()
    w.person("flagged", 1, base={"tries": 3, "uncertain": 1}, flags="wrong_hint dnc_hint shared:14,27")
    w.person("plain", 2, base={"tries": 1})
    rows = {r["name"]: r for r in rows_of(w.suite())}
    assert cl.row_flags(rows["flagged"]) == ["Count uncertain", "Shared number: also #14, #27",
                                             "Notes mention wrong number / not in service", "Notes mention blocked / do not call"]
    assert cl.row_flags(rows["plain"]) == []
    assert cl.group_of(rows["flagged"], TODAY, PREFS) == "Do not call"           # the blocked flag also excludes


# ---------------------------------------------------------------- 5A.3 today's frozen list
def freeze(world, **kw):
    rows = rows_of(world.suite())
    return cl.build_daylist(rows, TODAY, NOW, {**PREFS, **kw})


def test_daylist_event_is_valid_and_has_follow_ups_first(world):
    event = freeze(world)
    missing_backup_events([make_event(*event)], [])
    kind, target, payload = event
    assert kind == "suite_daylist" and target == "2026-12-07" and payload["size"] == str(len(payload["owners"].split()))
    keys = payload["owners"].split()
    assert keys[:2] == ["own-fu_due_old", "own-fu_due_new"]
    assert "own-dnc" not in keys and "own-s2" not in keys and "own-rest" not in keys


def test_daily_number_is_the_cold_calls_and_the_follow_ups_due_come_on_top(world):
    # owner decision 2026-12-06: "50 cold + follow-ups"
    keys = freeze(world, daily=5)[2]["owners"].split()
    assert len(keys) == 2 + 5 and keys[:2] == ["own-fu_due_old", "own-fu_due_new"]
    keys = freeze(world, daily=1)[2]["owners"].split()
    assert len(keys) == 3 and keys[:2] == ["own-fu_due_old", "own-fu_due_new"]


def test_the_list_is_stable_across_reruns_and_does_not_reshuffle_after_a_save(world):
    event = freeze(world)
    suite = world.suite(extra=[event])
    assert cl.current_daylist(suite, TODAY) == event[2]["owners"].split()
    assert cl.current_daylist(world.suite(), TODAY) is None
    frozen = cl.current_daylist(suite, TODAY)
    rows = rows_of(suite)
    first = names(cl.todays_calls(rows, frozen, TODAY, PREFS)[0])
    # he calls c_c: log it, rebuild the rows, the order of everyone else stays the same
    extra = [event, ("suite_owner_log", "own-c_c:today", {"owner": "own-c_c", "outcome": "No answer", "logged_on": "2026-12-07"})]
    rows2 = rows_of(world.suite(extra=extra))
    second = names(cl.todays_calls(rows2, frozen, TODAY, PREFS)[0])
    assert second[-1] == "c_c" and first.index("c_c") < len(first) - 1                    # a done row moves to the bottom
    assert [n for n in second if n != "c_c"] == [n for n in first if n != "c_c"]           # nobody else moved


def test_done_rows_are_marked_and_counted_in_progress(world):
    event = freeze(world)
    extra = [event, ("suite_owner_log", "own-c_c:t", {"owner": "own-c_c", "outcome": "Left VM", "logged_on": "2026-12-07"}),
             ("suite_owner_log", "own-c_a:t", {"owner": "own-c_a", "outcome": "Talked", "logged_on": "2026-12-07"}),
             ("suite_owner_log", "own-c_b:t", {"owner": "own-c_b", "outcome": "Note only", "logged_on": "2026-12-07", "channel": "Email"})]
    rows = rows_of(world.suite(extra=extra))
    listed, _ = cl.todays_calls(rows, event[2]["owners"].split(), TODAY, PREFS)
    done = [r["name"] for r in listed if r["done_today"]]
    assert sorted(done) == ["c_a", "c_c"]                       # an email note is not a try, so c_b is not done
    assert names(listed)[-2:] == done or sorted(names(listed)[-2:]) == ["c_a", "c_c"]
    p = cl.progress(rows, listed, TODAY)
    # tries logged today: c_c, c_a and the person (dialed_today) who was already dialed this morning
    assert p["done"] == 2 and p["size"] == len(listed) and p["tries"] == 3 and p["talks"] == 1


def test_a_follow_up_that_becomes_due_during_the_day_goes_on_top(world):
    event = freeze(world)
    frozen = event[2]["owners"].split()
    owner = desk.owners_from(world.suite())["own-fu_future"]
    extra = [event, ("suite_owner", "own-fu_future", desk.card_payload(owner, next_date="2026-12-07"))]
    listed, _ = cl.todays_calls(rows_of(world.suite(extra=extra)), frozen, TODAY, PREFS)
    assert names(listed)[0] == "fu_future"


def test_a_person_who_turns_into_check_db_or_dnc_during_the_day_drops_off(world):
    event = freeze(world)
    frozen = event[2]["owners"].split()
    owner = desk.owners_from(world.suite())["own-c_c"]
    extra = [event, ("suite_owner", "own-c_c", desk.card_payload(owner, status="Check database"))]
    listed, _ = cl.todays_calls(rows_of(world.suite(extra=extra)), frozen, TODAY, PREFS)
    assert "c_c" not in names(listed)


def test_add_ten_more_appends_the_next_eligible_and_never_repeats(world):
    event = freeze(world, daily=2)                       # 2 follow-ups due + 2 cold calls = 4
    suite = world.suite(extra=[event])
    rows = rows_of(suite)
    assert len(event[2]["owners"].split()) == 4
    more, count = cl.add_more(rows, suite, TODAY, NOW, {**PREFS, "daily": 2}, count=3)
    assert count == 3 and more[1] == "2026-12-07"
    keys = more[2]["owners"].split()
    assert keys[:len(event[2]["owners"].split())] == event[2]["owners"].split() and len(set(keys)) == len(keys) == 7
    assert more[2]["size"] == "7"
    suite2 = world.suite(extra=[event, more])
    assert cl.current_daylist(suite2, TODAY) == keys
    big, count = cl.add_more(rows_of(suite2), suite2, TODAY, NOW, PREFS, count=500)
    assert len(set(big[2]["owners"].split())) == len(big[2]["owners"].split())
    with pytest.raises(ValueError):
        cl.add_more(rows, world.suite(), TODAY, NOW, PREFS)


def test_rebuild_is_a_new_event_and_the_old_one_stays(world):
    first = freeze(world)
    suite = world.suite(extra=[first])
    rebuilt = cl.build_daylist(rows_of(suite), TODAY, NOW, PREFS, suite=suite, rebuild=True)
    assert rebuilt[1] == "2026-12-07#2"
    suite2 = world.suite(extra=[first, rebuilt])
    assert [t for t, _ in cl.daylist_records(suite2, TODAY)] == ["2026-12-07", "2026-12-07#2"]
    assert cl.current_daylist(suite2, TODAY) == rebuilt[2]["owners"].split()
    again = cl.build_daylist(rows_of(suite2), TODAY, NOW, PREFS, suite=suite2, rebuild=True)
    assert again[1] == "2026-12-07#3"
    assert cl.daylist_records(suite2, date(2026, 12, 8)) == []              # tomorrow starts fresh


# ---------------------------------------------------------------- 5A.5 settings
def test_settings_default_save_and_load(world):
    assert cl.prefs_from(world.suite()) == cl.DEFAULT_PREFS == {"daily": 50, "tries_cap": 7, "rest_days": 30, "spacing_days": 2, "order": "Best chance"}
    save = cl.prefs_save({"daily": 40, "tries_cap": 5, "order": "Fewest tries"})
    missing_backup_events([make_event(*save)], [])
    loaded = cl.prefs_from(world.suite(extra=[save]))
    assert loaded == {"daily": 40, "tries_cap": 5, "rest_days": 30, "spacing_days": 2, "order": "Fewest tries"}
    for bad in ({"daily": 0}, {"tries_cap": -1}, {"order": "Random"}):
        with pytest.raises(ValueError):
            cl.prefs_save(bad)


def test_a_changed_try_cap_changes_the_groups(world):
    rows = rows_of(world.suite())
    assert groups_of(rows, {**PREFS, "tries_cap": 3})["c_d"] == "Cold call"            # no dated try: never resting
    assert groups_of(rows, {**PREFS, "tries_cap": 3})["rest"] == "Resting"


# ---------------------------------------------------------------- Show menu and CSV
def test_show_filters(world):
    suite = world.suite()
    rows = rows_of(suite)
    show = lambda s, **kw: set(names(cl.show_rows(rows, s, TODAY, PREFS, **kw)))
    assert show("Follow-ups") == {"fu_due_old", "fu_due_new", "fu_future", "reached_nodate"}
    assert show("Needs research (Check DB)") == {"research", "research_tally"}
    assert show("Resting") == {"rest"}
    assert "c_a" in show("Cold calls") and "dnc" not in show("Cold calls")
    assert len(cl.show_rows(rows, "All", TODAY, PREFS)) == len(rows)
    assert show("Don't call again") == {"dnc"} and show("Wrong number") == {"wrong"}
    assert show("Has a deal", deal_owner_ids=["own-c_a"]) == {"c_a"}
    assert show("No owner yet") == set()
    frozen = freeze(world)[2]["owners"].split()
    name_of = {r["key"]: r["name"] for r in rows}
    assert show("Today's calls", frozen=frozen) == {name_of[k] for k in frozen}


def test_csv_has_his_columns_and_one_row_per_number(world):
    event = freeze(world)
    suite = world.suite(extra=[event])
    rows = rows_of(suite)
    listed, also = cl.todays_calls(rows, event[2]["owners"].split(), TODAY, PREFS)
    text = cl.csv_text(listed, also, TODAY)
    table = list(csv.reader(io.StringIO(text)))
    assert table[0] == ["Done", "Priority", "Property ID", "Street", "Owner", "Phone", "Total tries", "Last tried", "Notes"]
    assert len(table) == len(listed) + 1
    by = {r[4]: r for r in table[1:]}
    assert by["s1"][2] == "50, 60" and by["s1"][1].isdigit()                      # the shared number keeps both stations
    assert by["c_c"][6] == "0" and by["c_c"][7] == "never"
    assert by["fu_due_old"][7] == "before Dec 2026" and by["fu_due_old"][0] == ""
    assert [r[1] for r in table[1:]] == [str(i) for i in range(1, len(listed) + 1)]
    assert by["fu_due_new"][3] == "9 Test St" and by["fu_due_new"][5].startswith("(713) 555-")


# ---------------------------------------------------------------- his ChatGPT rules, written separately
def chatgpt_list(suite):
    """His rules, from the raw records only: skip reached / Check DB / wrong / DNC / blocked; fewest tries first;
    ties -> higher Property ID; one call per phone number (the person who would come first keeps it)."""
    recs = suite.records
    pid_of = {}
    for prop in recs["suite_property"].values():
        for oid in prop.get("owners", "").split():
            pid_of[oid] = max(pid_of.get(oid, 0), int(prop["pid"]))
    base = {b["owner"]: b for b in recs["suite_baseline"].values()}
    people = []
    for oid, card in recs["suite_owner"].items():
        b = base.get(oid, {})
        phones = [p["number"] for p in recs["suite_phone"].values() if p["owner"] == oid and p["state"] != "Wrong"]
        logs = [l for l in recs["suite_owner_log"].values() if l["owner"] == oid and l.get("logged_on")]
        tries = int(b.get("tries", 0)) + sum(l["outcome"] not in ("Note only",) for l in logs)
        reached = b.get("reached") == "1" or any(l["outcome"] == "Talked" for l in logs)
        skip = (reached or card["status"] in ("Check database", "Wrong number", "Don't call again") or b.get("check_db") == "1"
                or "dnc_hint" in b.get("flags", "") or not phones
                # owner decision 2026-12-06: Gold contact / Contact soon mean he talked to them, so they are never cold calls
                or card["status"] in ("Gold contact", "Contact soon"))
        if not skip:
            people.append((tries, -pid_of.get(oid, 0), card["title"], "".join(c for c in phones[0] if c.isdigit())[-10:]))
    people.sort()
    seen, out = set(), []
    for tries, _, name, phone in people:
        if phone not in seen:
            seen.add(phone)
            out.append(name)
    return out


def test_fewest_tries_order_gives_the_same_list_as_his_chatgpt_rules():
    w = World()
    w.person("a", 10, base={"tries": 3, "vm": 3})
    w.person("b", 11, base={"tries": 3, "vm": 3})                      # tie with a: higher ID first
    w.person("c", 12, base={"tries": 0})
    w.person("d", 13, base={"tries": 6}, logs=[("Left VM", "2026-12-01"), ("VM full", "2026-11-28")])
    w.person("e", 14, base={"tries": 2, "reached": 1})                 # reached: left out
    w.person("f", 15, status="Check database")                         # left out
    w.person("g", 16, base={"tries": 1}, flags="dnc_hint")             # left out
    w.person("h", 17, status="Wrong number")                           # left out
    w.person("i", 18, phone="(713) 555-3000", base={"tries": 4})
    w.person("j", 19, phone="(713) 555-3000", base={"tries": 1})       # same number as i: one call, j has fewer tries
    w.person("k", 20, status="Gold contact", base={"tries": 2})
    w.person("l", 21, phone=None, base={"tries": 0})                   # no number: left out
    suite = w.suite()
    prefs = {**PREFS, "order": "Fewest tries", "tries_cap": 99, "spacing_days": 1}
    _, cold, _ = cl.eligible(rows_of(suite), TODAY, prefs)
    assert names(cold) == chatgpt_list(suite) == ["c", "j", "b", "a", "d"]      # k (Gold contact) is no longer a cold call: owner decision 2026-12-06
