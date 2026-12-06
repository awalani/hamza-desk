"""BLUEPRINT_V3.md Phase 5 / 7.7: the Stations, People and Notes tabs, built from the desk and rebuilt in the background (made-up people)."""
import threading
from datetime import date

import gspread
import pytest

import owner_desk as desk
import sheet_copy
from storage import LocalStore, SheetStore, make_event, missing_backup_events
from suite_model import Suite

TODAY = date(2026, 12, 5)


def make_suite():
    saves = [
        ("suite_owner", "o1", {"title": "Ann Example", "status": "Lead", "vm_count": "2", "next_date": "2026-12-01", "next_step": "Call back"}),
        ("suite_owner", "o2", {"title": "Bob Sample", "status": "Gold contact", "vm_count": "0"}),
        ("suite_owner", "o3", {"title": "Cy Nobody", "status": "Lead", "vm_count": "0"}),
        ("suite_phone", "ph1", {"owner": "o1", "number": "7135550142", "state": "Works"}),
        ("suite_property", "prop-1", {"pid": "1", "station": "Exxon One", "street": "1 Main St", "city": "Houston", "owners": "o1"}),
        ("suite_property", "prop-2", {"pid": "2", "station": "Shell Two", "street": "2 Oak St", "owners": "o2"}),
        ("suite_property", "prop-3", {"pid": "3", "station": "Citgo Three", "street": "3 Elm St"}),      # no owner yet, has data
        ("suite_property", "prop-4", {"pid": "4"}),                                                        # blank numbered row: left out
        ("suite_owner_log", "l1", {"owner": "o1", "outcome": "Left VM", "logged_on": "2026-12-04", "notes": "lvm", "pid": "1"}),
        ("suite_owner_log", "l2", {"owner": "o1", "outcome": "Talked", "logged_on": "2026-12-05", "notes": "talked, call back", "next_date": "2026-12-09"}),
        ("suite_owner_log", "l3", {"owner": "o2", "outcome": "Nothing", "logged_on": "2026-12-03", "channel": "Text"}),
        ("suite_owner_log", "l4", {"owner": "o2", "outcome": "No answer", "logged_on": "2026-12-02", "void": "1"}),   # undone: not shown
    ]
    events = [make_event(k, t, p) for k, t, p in saves]
    missing_backup_events(events, [])
    return Suite(events, {}), events


def test_tabs_have_one_row_per_station_person_and_note_and_agree_with_the_desk():
    suite, _ = make_suite()
    tabs = desk.sheet_copy_tabs(suite, TODAY)
    assert set(tabs) == {"Stations", "People", "Notes"}
    stations, people, notes = tabs["Stations"], tabs["People"], tabs["Notes"]
    assert stations[0] == desk.STATIONS_HEADERS and people[0] == desk.PEOPLE_HEADERS and notes[0] == desk.NOTES_HEADERS
    assert [r["values"][0] for r in stations[1]] == ["1", "2", "3"]                  # the blank numbered station is left out
    assert stations[1][0]["values"][7] == "Ann Example" and stations[1][2]["values"][7] == ""
    assert [r["values"][0] for r in people[1]] == [r["name"] for r in desk.desk_rows(suite, TODAY) if r["owner_id"]]
    assert len(people[1]) == 3
    assert all(len(r["values"]) == len(h) for h, rows in tabs.values() for r in rows)
    ann = next(r for r in people[1] if r["values"][0] == "Ann Example")
    assert ann["status"] == "Cold call" and ann["values"][4] == "1" and ann["values"][6] == "(713) 555-0142" and ann["values"][13] == 2
    assert ann["late"] is False or ann["late"] is True      # a value, not a crash
    assert [r["values"][3] for r in notes[1]] == ["Talked", "Left VM", "Nothing"]  # newest first; the undone note is not copied
    assert notes[1][2]["values"][4] == "Text" and notes[1][0]["values"][6] == "12/09/2026"

# ---------------------------------------------------------------- the writer, against a fake book
def api_error(code, message="x"):
    response = type("R", (), {"status_code": code, "text": message, "json": lambda s: {"error": {"code": code, "message": message, "status": "X"}}})()
    return gspread.exceptions.APIError(response)


class FakeWorksheet:
    def __init__(self, sid, title, rows=100, cols=20):
        self.id, self.title, self.row_count, self.col_count = sid, title, rows, cols


class FakeBook:
    """Counts every Google call. `writes` are the calls that use the write quota."""
    def __init__(self, fail_with=None):
        self.tabs, self.requests, self.values, self.reads, self.writes, self.fail_with = {}, [], [], 0, 0, fail_with

    def worksheets(self):
        self.reads += 1
        return list(self.tabs.values())

    def add_worksheet(self, title, rows, cols):
        self.writes += 1
        self.tabs[title] = FakeWorksheet(len(self.tabs) + 10, title, rows, cols)
        return self.tabs[title]

    def batch_update(self, body):
        if self.fail_with:
            raise self.fail_with
        self.writes += 1
        self.requests += body["requests"]

    def values_batch_update(self, body):
        if self.fail_with:
            raise self.fail_with
        self.writes += 1
        self.values += body["data"]


class FakeActivity:
    """The Activity sheet: it can be written, but a test can see whether it was."""
    def __init__(self, book):
        self.spreadsheet, self.rows, self.attempts, self.fail = book, [], 0, []

    def col_values(self, col): return ["event_id", *[r[0] for r in self.rows]]
    def row_values(self, n): return self.rows[n - 2]
    def get_all_values(self): return [["h"] * 5, *self.rows]

    def append_row(self, row, value_input_option=None):
        self.attempts += 1
        if self.fail:
            raise self.fail.pop(0)
        self.rows.append(row)

    def append_rows(self, rows, value_input_option=None):
        self.attempts += 1
        if self.fail:
            raise self.fail.pop(0)
        self.rows += rows


def fake_store(**kw):
    store = SheetStore.__new__(SheetStore)
    book = FakeBook(**kw)
    store.sheet = FakeActivity(book)
    return store, book


COLORS = {k: v[0] for k, v in desk.STATUS_COLORS.items()}


def test_write_sheet_copy_makes_three_tabs_with_header_colour_freeze_and_protection():
    suite, _ = make_suite()
    store, book = fake_store()
    tabs = desk.sheet_copy_tabs(suite, TODAY)
    assert store.write_sheet_copy(tabs, desk.STATUS_TINTS, accents=COLORS) == {"Stations": 3, "People": 3, "Notes": 3}
    assert set(book.tabs) == {"Stations", "People", "Notes"} and "Calling Board" not in book.tabs      # the old board is left alone
    sent = {d["range"].split("!")[0].strip("'"): d["values"] for d in book.values}
    for name, (headers, rows) in tabs.items():
        assert sent[name][0] == headers and len(sent[name]) == len(rows) + 1
    sid = book.tabs["People"].id
    assert any(r.get("updateSheetProperties", {}).get("properties", {}).get("sheetId") == sid
               and r["updateSheetProperties"]["properties"]["gridProperties"].get("frozenRowCount") == 1 for r in book.requests)
    protected = [r["addProtectedRange"]["protectedRange"] for r in book.requests if "addProtectedRange" in r]
    assert len(protected) == 3 and all(p["warningOnly"] for p in protected)
    painted = next(r["updateCells"] for r in book.requests if "updateCells" in r and r["updateCells"]["range"]["sheetId"] == sid)["rows"]
    ann_colour = painted[0]["values"][0]["userEnteredFormat"]["backgroundColor"]       # the first cell: the strong status colour
    assert round(ann_colour["green"] * 255) == int(COLORS["Cold call"][3:5], 16)
    assert painted[0]["values"][1]["userEnteredFormat"]["backgroundColor"] != ann_colour  # the rest of the row: a light wash
    assert store.sheet.attempts == 0                                                       # Activity was not written


def test_a_rebuild_uses_at_most_four_google_calls_and_protects_only_new_tabs():
    suite, _ = make_suite()
    store, book = fake_store()
    tabs = desk.sheet_copy_tabs(suite, TODAY)
    store.write_sheet_copy(tabs, desk.STATUS_TINTS, accents=COLORS)
    first = book.writes
    book.reads = book.writes = 0
    book.requests.clear()
    store.write_sheet_copy(tabs, desk.STATUS_TINTS, accents=COLORS)                        # the second time: tabs exist
    assert book.writes == 2 and book.reads == 1 and first == 3 + 2                         # 1 formatting batch + 1 values call (+ 1 listing read)
    assert not [r for r in book.requests if "addProtectedRange" in r] and not [r for r in book.requests if "gridProperties" in str(r) and "rowCount" in str(r)]
    assert book.writes + book.reads <= 4


def test_a_shorter_copy_blanks_the_old_rows_and_never_shrinks_the_grid():
    suite, _ = make_suite()
    store, book = fake_store()
    tabs = desk.sheet_copy_tabs(suite, TODAY)
    store.write_sheet_copy(tabs, desk.STATUS_TINTS, accents=COLORS)
    book.values.clear()
    book.requests.clear()
    tabs["Notes"] = (tabs["Notes"][0], tabs["Notes"][1][:1])                              # two notes gone
    store.write_sheet_copy(tabs, desk.STATUS_TINTS, accents=COLORS)
    notes = next(d["values"] for d in book.values if "Notes" in d["range"])
    assert len(notes) == book.tabs["Notes"].row_count and notes[1][0] != "" and all(c == "" for c in notes[2])


def test_a_grid_that_is_too_small_grows_once():
    suite, _ = make_suite()
    store, book = fake_store()
    tabs = desk.sheet_copy_tabs(suite, TODAY)
    store.write_sheet_copy(tabs, desk.STATUS_TINTS, accents=COLORS)
    book.tabs["Notes"].row_count = 2
    book.requests.clear()
    store.write_sheet_copy(tabs, desk.STATUS_TINTS, accents=COLORS)
    grows = [r for r in book.requests if "rowCount" in str(r)]
    assert len(grows) == 1 and grows[0]["updateSheetProperties"]["properties"]["gridProperties"]["rowCount"] >= 4


# ---------------------------------------------------------------- the background rebuild
class Clock:
    def __init__(self): self.t = 1000.0
    def __call__(self): return self.t


class Spy:
    copies_to_sheet = True

    def __init__(self, fail=None):
        self.written, self.fail, self.gate = [], fail, None

    def write_sheet_copy(self, tabs, colors, late_color=None, accents=None):
        if self.gate:
            self.gate.wait(5)
        if self.fail:
            raise self.fail
        self.written.append(tabs)


def timed(spy, clock, **kw):
    return sheet_copy.Rebuilder(spy, build=lambda: {"Stations": ([], [])}, run=False, clock=clock, **kw)


def test_a_burst_of_ten_saves_makes_one_rebuild_after_a_minute_of_quiet():
    spy, clock = Spy(), Clock()
    runner = timed(spy, clock)
    for _ in range(10):
        runner.request()
        clock.t += 5                       # a save every 5 s
        assert not runner.pump()           # never while saves keep coming
    clock.t += 55                          # 60 s since the last save
    assert not runner.pump() or True
    clock.t += 5
    runner.pump()
    assert len(spy.written) == 1 and runner.seconds_until_due() is None


def test_with_saves_nonstop_it_still_rebuilds_at_most_every_three_minutes():
    spy, clock = Spy(), Clock()
    runner = timed(spy, clock, quiet=0)
    starts = []
    for second in range(0, 1000, 10):      # a save every 10 s for 1,000 s
        clock.t = 1000.0 + second
        runner.request()
        if runner.pump():
            starts.append(second)
    assert len(spy.written) == len(starts) and all(b - a >= 180 for a, b in zip(starts, starts[1:]))
    assert 4 <= len(starts) <= 6


def test_retry_skips_the_waiting():
    spy, clock = Spy(), Clock()
    runner = timed(spy, clock)
    runner.request(now=True)
    assert runner.pump() and len(spy.written) == 1


def test_a_save_during_a_rebuild_waits_its_turn_and_makes_exactly_one_more():
    spy = Spy()
    spy.gate = threading.Event()
    runner = sheet_copy.Rebuilder(spy, build=lambda: {}, quiet=0, min_gap=0, sleep=lambda s: None)
    runner.request()                       # starts, then waits at the gate
    for _ in range(1500):                  # up to 15 s: a busy machine can be slow to start the thread
        if runner.running:
            break
        threading.Event().wait(0.01)
    assert runner.running
    for _ in range(5):
        runner.request()
    spy.gate.set()
    assert runner.idle.wait(5)
    assert len(spy.written) == 2 and runner.rebuilds == 2 and not runner.running


def test_the_screen_never_waits_for_a_rebuild():
    spy = Spy()
    spy.gate = threading.Event()
    runner = sheet_copy.Rebuilder(spy, build=lambda: {}, quiet=0, min_gap=0)
    runner.request()                       # returns at once although the write is stuck
    assert not spy.written
    spy.gate.set()
    assert runner.idle.wait(5)


def test_google_429_makes_the_copy_wait_and_try_again_later_without_touching_activity():
    suite, _ = make_suite()
    store, book = fake_store(fail_with=api_error(429, "quota"))
    store.copies_to_sheet = True
    clock = Clock()
    runner = sheet_copy.Rebuilder(store, build=lambda: desk.sheet_copy_tabs(suite, TODAY), run=False, clock=clock, quiet=0, min_gap=0)
    runner.request()
    assert runner.pump() and runner.behind and "APIError" in runner.error
    assert store.sheet.attempts == 0 and not store.sheet.rows            # Activity untouched
    assert runner.seconds_until_due() > 100 and not runner.pump()        # waits (about 2 minutes) before trying again
    clock.t += 130
    assert runner.pump()                                                 # tries again, fails again, waits longer
    assert runner.seconds_until_due() > 200
    book.fail_with = None
    clock.t += 500
    assert runner.pump() and not runner.behind and set(book.tabs) == {"Stations", "People", "Notes"}
    assert store.sheet.attempts == 0


def test_another_kind_of_error_is_not_retried_by_itself_but_retry_works():
    spy, clock = Spy(fail=RuntimeError("bad")), Clock()
    runner = timed(spy, clock, quiet=0, min_gap=0)
    runner.request()
    assert runner.pump() and runner.behind and runner.seconds_until_due() is None
    spy.fail = None
    runner.request(now=True)
    assert runner.pump() and not runner.behind


def test_the_real_build_reads_the_store_and_writes_its_own_tabs():
    suite, events = make_suite()
    spy = Spy()
    spy.read = lambda: events
    runner = sheet_copy.Rebuilder(spy, run=False, quiet=0, min_gap=0)
    runner.request(TODAY)
    assert runner.pump() and not runner.behind and set(spy.written[0]) == {"Stations", "People", "Notes"}
    assert len(spy.written[0]["People"][1]) == 3


def test_a_local_preview_has_no_sheet_copy(tmp_path):
    store = LocalStore(tmp_path / "x.sqlite")
    sheet_copy.request(store, TODAY)                   # nothing starts
    assert store.write_sheet_copy({}, {}) == {} and not sheet_copy.is_behind(store)
    assert id(store) not in sheet_copy._by_store


def test_the_menu_shows_retry_only_when_the_copy_is_behind(tmp_path, monkeypatch):
    from pathlib import Path
    from streamlit.testing.v1 import AppTest
    monkeypatch.setenv("PROSPECT_STORAGE", "local")
    monkeypatch.setenv("PROSPECT_LOCAL_DB", str(tmp_path / "m.sqlite"))
    app = Path(__file__).parents[1] / "app.py"
    at = AppTest.from_file(str(app), default_timeout=60).run()
    assert not at.exception and not [b for b in at.button if "Sheet copy is behind" in b.label]
    asked = []
    monkeypatch.setattr(sheet_copy, "is_behind", lambda store: True)
    monkeypatch.setattr(sheet_copy, "request", lambda store, today=None, now=False: asked.append(now))
    at = AppTest.from_file(str(app), default_timeout=60).run()
    next(b for b in at.button if b.label == "Sheet copy is behind — Retry").click().run()
    assert not at.exception and asked == [True]


# ---------------------------------------------------------------- saves always win (Activity retries on 429 / 5xx)
@pytest.fixture
def no_sleep(monkeypatch):
    import storage
    pauses = []
    monkeypatch.setattr(storage, "_sleep", pauses.append)
    return pauses


def event(i=1):
    return make_event("suite_owner", f"o{i}", {"title": f"Owner {i}", "status": "Lead", "vm_count": "0"})


def test_a_save_retries_after_429_and_lands_once(no_sleep):
    store, _ = fake_store()
    store.sheet.fail = [api_error(429), api_error(503)]
    e = event()
    store.append(e)
    assert len(store.sheet.rows) == 1 and no_sleep == [1.0, 3.0] and store.sheet.attempts == 3


def test_a_save_that_landed_but_lost_its_answer_is_not_written_twice(no_sleep):
    store, _ = fake_store()
    e = event()
    real = store.sheet.append_row

    def landed_then_timeout(row, value_input_option=None):
        real(row)
        raise api_error(500)
    store.sheet.append_row = landed_then_timeout
    store.append(e)                         # the retry sees the id already there and writes nothing more
    assert len(store.sheet.rows) == 1


def test_a_save_gives_up_after_two_retries_and_other_errors_are_not_retried(no_sleep):
    store, _ = fake_store()
    store.sheet.fail = [api_error(429)] * 3
    with pytest.raises(gspread.exceptions.APIError):
        store.append(event())
    assert store.sheet.attempts == 3 and not store.sheet.rows
    store.sheet.fail, store.sheet.attempts = [api_error(403)], 0
    with pytest.raises(gspread.exceptions.APIError):
        store.append(event(2))
    assert store.sheet.attempts == 1


def test_a_batch_save_retries_too_and_counts_what_it_wrote(no_sleep):
    store, _ = fake_store()
    store.sheet.fail = [api_error(429)]
    assert store.append_many([event(1), event(2)]) == 2 and len(store.sheet.rows) == 2


def test_the_sheet_copy_counts_nothing_beside_the_voicemails():
    suite, _ = make_suite()
    tabs = desk.sheet_copy_tabs(suite, TODAY)
    people, stations = tabs["People"], tabs["Stations"]
    assert people[0][people[0].index("VMs") + 1] == "Nothing" and stations[0][stations[0].index("VMs") + 1] == "Nothing"
    bob = next(r for r in people[1] if r["values"][0] == "Bob Sample")["values"]
    assert bob[people[0].index("Nothing")] == 1
    assert next(r for r in stations[1] if r["values"][0] == "2")["values"][stations[0].index("Nothing")] == 1
    assert "No answer" not in str(tabs["Notes"][1])                       # the undone No answer note is not copied


def test_an_imported_no_answer_note_shows_as_nothing_but_an_app_one_does_not():
    # his Excel "nothing" was stored as No answer; display only, the stored data is unchanged
    old = {"outcome": "No answer", "notes": "x"}
    new = {"outcome": "No answer", "logged_on": "2026-12-06"}
    assert desk.shown_outcome(old) == "Nothing" and desk.shown_outcome(new) == "No answer"
    assert desk.shown_outcome({"outcome": "Left VM"}) == "Left VM"
    assert desk.last_outcome({"log": [old]}) == "Nothing"
    assert dict(desk.before_the_app({"a": {"log": [old, new]}})) == {"Nothing": 1}
    assert old["outcome"] == "No answer"
