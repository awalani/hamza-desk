"""Launch tests for the Calling desk: batch save, lead linking, suggestions, queue order, results, board sheet."""
import json
from datetime import date, datetime

import pytest

import owner_desk as desk
from storage import LocalStore, SheetStore, make_event, missing_backup_events, plan_batch
from suite_model import ZONE, Suite, validate_suite

TODAY = date(2026, 12, 5)  # Saturday; this week starts Monday 2026-12-01


def suite_from(saves):
    events = [make_event(k, t, p) for k, t, p in saves]
    missing_backup_events(events, [])
    return Suite(events, {}), events


def owner_card(title, **extra):
    return {"title": title, "status": "Lead", "vm_count": "0", **extra}


# ---------------------------------------------------------------- batch save

def test_batch_save_is_idempotent_and_refuses_conflicts(tmp_path):
    store = LocalStore(tmp_path / "a.sqlite")
    events = [make_event("suite_owner", f"o{i}", owner_card(f"Owner {i}")) for i in range(450)]
    assert store.append_many(events) == 450
    assert store.append_many(events) == 0
    assert len(store.read()) == 450
    changed = dict(events[0], payload=owner_card("Someone else"))
    with pytest.raises(ValueError):
        store.append_many([changed])
    assert len(store.read()) == 450


def test_plan_batch_collapses_repeats_inside_one_batch():
    event = make_event("suite_owner", "o1", owner_card("A"))
    assert plan_batch([], [event, event]) == [event]


class FakeSheet:
    """Just enough of a gspread worksheet to prove SheetStore.append_many writes in chunks after one read."""
    def __init__(self):
        self.rows, self.reads, self.writes = [], 0, 0

    def get_all_values(self):
        self.reads += 1
        return [["event_id", "created_at", "kind", "target", "payload_json"], *self.rows]

    def append_rows(self, rows, value_input_option=None):
        self.writes += 1
        self.rows += rows

    def col_values(self, col):
        self.col_reads = getattr(self, "col_reads", 0) + 1
        return ["event_id", *[r[col - 1] for r in self.rows]]


def test_sheet_batch_reads_only_column_a_and_writes_in_chunks():
    # Changed on purpose in v3 phase 1: new ids need only column A, never the whole sheet.
    store = SheetStore.__new__(SheetStore)
    store.sheet = FakeSheet()
    events = [make_event("suite_owner", f"o{i}", owner_card(f"Owner {i}")) for i in range(450)]
    assert store.append_many(events, chunk=200) == 450
    assert store.sheet.reads == 0 and store.sheet.col_reads == 1
    assert store.sheet.writes == 3 and len(store.sheet.rows) == 450
    assert store.append_many(events) == 0


# ---------------------------------------------------------------- validation

def test_goal_and_time_validation():
    validate_suite("suite_goal", {"calls": "50"})
    for bad in ({}, {"calls": "x"}, {"calls": "0"}):
        with pytest.raises(ValueError):
            validate_suite("suite_goal", bad)
    with pytest.raises(ValueError):
        validate_suite("suite_owner_log", {"owner": "o", "outcome": "Talked", "logged_at": "2026-12-05T10:00:00"})
    validate_suite("suite_owner_log", {"owner": "o", "outcome": "Talked", "logged_at": "2026-12-05T10:00:00-07:00"})


# ---------------------------------------------------------------- lead linking

def lead(*phones, operator="ACME FUEL", station="WESTPARK MART", ust="1979-03-01"):
    sites = [{"station": station, "operator": operator, "phone": phones[0] if phones else "",
              "people": [{"name": "SAM OKAFOR", "phone": p} for p in phones[1:]], "ust_install_dates": ust}]
    return {"snapshot": json.dumps(sites), "status": "Saved"}


def owners_with(*cards):
    saves = []
    for oid, card, numbers in cards:
        saves.append(("suite_owner", oid, card))
        for i, n in enumerate(numbers):
            saves.append(("suite_phone", f"{oid}:p{i}", {"owner": oid, "number": n, "state": "Works"}))
    return desk.owners_from(suite_from(saves)[0])


def test_link_only_on_exact_unique_phone_match():
    history = {"L1": lead("7135550142"), "L2": lead("2815550177"), "L3": lead("8325550101")}
    owners = owners_with(("o1", owner_card("One"), ["(713) 555-0142"]),
                         ("o2", owner_card("Two"), ["281-555-0177"]),
                         ("o3", owner_card("Three"), ["281-555-0177"]),   # same lead as o2 -> ambiguous, neither links
                         ("o4", owner_card("Four"), ["713-555-0143"]))    # one digit off -> no link
    links = desk.link_leads(owners, history)
    assert links == {"o1": "L1"}
    assert desk.unworked_leads(owners, history, links) == ["L2", "L3"]


def test_lead_numbers_and_extra_numbers_never_duplicate():
    sites = desk.lead_sites(lead("7135550142", "(713) 555-0142", "281-555-0177"))
    assert [n for n, _ in desk.lead_numbers(sites)] == ["7135550142", "281-555-0177"]
    owner = owners_with(("o1", owner_card("One"), ["713-555-0142"]))["o1"]
    assert [n for n, _ in desk.new_numbers_for(owner, sites)] == ["281-555-0177"]
    saves = desk.add_lead_numbers(owner, sites)
    assert len(saves) == 1 and saves[0][2]["source"].startswith("Public record")


def test_owner_from_lead_uses_only_known_facts():
    oid, saves = desk.owner_from_lead("L1", lead("7135550142", "281-555-0177"))
    suite, _ = suite_from(saves)
    owner = desk.owners_from(suite)[oid]
    assert owner["title"] == "Sam Okafor" and owner["station"] == "Westpark Mart" and owner["prospect"] == "L1"
    assert owner["tank_from"] == "1979" and len(owner["phones"]) == 2
    assert desk.opening_line(owner, desk.lead_sites(lead("7135550142")), TODAY) == \
        "Calling about Westpark Mart. The tanks there go back to 1979, so upgrade costs may be coming up."
    bare = {"id": "x", "phones": [], "log": []}
    assert desk.opening_line(bare, [], TODAY) == ""


# ---------------------------------------------------------------- suggestions and order

def test_suggested_next_dates():
    assert desk.suggest_next("Left VM", 0, TODAY)[0] == date(2026, 12, 8)
    assert desk.suggest_next("Left VM", 4, TODAY)[0] == date(2026, 12, 12) and "another number" in desk.suggest_next("Left VM", 4, TODAY)[1]
    assert desk.suggest_next("No answer", 1, TODAY)[0] == date(2026, 12, 7)
    assert desk.suggest_next("Talked", 1, TODAY)[0] == date(2026, 12, 12)
    assert desk.suggest_next("Note only", 1, TODAY) == (None, "")


def test_call_queue_order_overdue_first_then_gold_then_old_tanks():
    owners = owners_with(
        ("a", owner_card("A", next_date="2026-12-05", tank_from="1999"), ["713-555-0001"]),
        ("b", owner_card("B", next_date="2026-12-05", tank_from="1975"), ["713-555-0002"]),
        ("c", owner_card("C", next_date="2026-12-05", status="Gold contact", tank_from="2005"), ["713-555-0003"]),
        ("d", owner_card("D", next_date="2026-12-01", tank_from="2010"), ["713-555-0004"]),
        ("e", owner_card("E", next_date="2026-12-05"), []),                       # no number -> not in the queue
        ("f", owner_card("F", next_date="2026-12-05", status="Wrong number"), ["713-555-0006"]))  # inactive
    assert [o["title"] for o in desk.call_queue(owners, TODAY)] == ["D", "C", "B", "A"]


def test_log_call_stage_and_voicemail_rules():
    owner = owners_with(("o1", owner_card("One"), ["713-555-0142"]))["o1"]
    when = datetime(2026, 12, 5, 10, 30, tzinfo=ZONE)
    saves = desk.log_call(owner, "Left VM", "x", "", None, "713-555-0142", TODAY, when=when)
    card = next(p for k, _, p in saves if k == "suite_owner")
    log = next(p for k, _, p in saves if k == "suite_owner_log")
    assert card["vm_count"] == "1" and card["stage"] == "Contacted" and log["logged_at"] == when.isoformat()
    talk = desk.log_call(owner, "Talked", "", "", None, "", TODAY)
    assert next(p for k, _, p in talk if k == "suite_owner")["stage"] == "Conversation"
    meeting = desk.log_call(owner, "Talked", "", "Meet", date(2026, 12, 9), "", TODAY, stage="Meeting set")
    assert next(p for k, _, p in meeting if k == "suite_owner_log")["stage"] == "Meeting set"


# ---------------------------------------------------------------- results (hand-counted)

def logged_owner(entries):
    saves = [("suite_owner", "o1", owner_card("One", stage="Interested"))]
    for i, e in enumerate(entries):
        saves.append(("suite_owner_log", f"l{i}", {"owner": "o1", **e}))
    return desk.owners_from(suite_from(saves)[0])


def test_results_are_counted_from_the_log_only():
    owners = logged_owner([
        {"outcome": "Left VM", "logged_on": "2026-12-01"},                              # this week
        {"outcome": "Talked", "logged_on": "2026-12-02", "stage": "Meeting set"},       # this week
        {"outcome": "Note only", "logged_on": "2026-12-03"},                            # not a call
        {"outcome": "No answer", "logged_on": "2026-12-05"},                            # today
        {"outcome": "Talked", "logged_on": "2026-11-25"},                               # last week
        {"outcome": "Left VM", "logged_on": "2026-11-26"},                              # last week
        {"outcome": "Left VM"}, {"outcome": "Talked"}, {"outcome": "Talked"},          # Excel: no dates
    ])
    res = desk.results(owners, TODAY)
    assert dict(res["this_week"]) == {"calls": 3, "conversations": 1, "voicemails": 1, "meetings": 1}
    assert dict(res["last_week"]) == {"calls": 2, "conversations": 1, "voicemails": 1}
    assert res["today"]["calls"] == 1
    assert dict(res["before"]) == {"Left VM": 1, "Talked": 2}
    assert res["conversion"] is None and res["best_hours"] is None  # too few calls to say anything
    assert res["wins"][0][:2] == ("2026-12-02", "Meeting set")


def test_conversion_and_best_hours_appear_only_with_enough_calls():
    when = lambda h: datetime(2026, 12, 3, h, 0, tzinfo=ZONE).isoformat()
    entries = [{"outcome": "Talked" if i < 10 else "Left VM", "logged_on": "2026-12-03", "logged_at": when(9 if i < 25 else 15)}
               for i in range(50)]
    res = desk.results(logged_owner(entries), TODAY)
    assert res["conversion"]["calls"] == 50 and res["conversion"]["talk_rate"] == pytest.approx(0.2)
    assert res["best_hours"][0] == (9, pytest.approx(0.4), 25)


def test_gone_quiet_ignores_undated_excel_notes():
    owners = logged_owner([{"outcome": "Talked", "logged_on": "2026-10-01"}])
    assert [o["id"] for o in desk.gone_quiet(owners, TODAY)] == ["o1"]
    assert desk.gone_quiet(logged_owner([{"outcome": "Talked"}]), TODAY) == []


def test_goal_is_the_newest_saved():
    suite, _ = suite_from([("suite_goal", "2026-11-23", {"calls": "40"}), ("suite_goal", "2026-12-01", {"calls": "50", "meetings": "2"})])
    assert desk.current_goal(suite) == {"calls": 50, "meetings": 2}
    assert desk.current_goal(Suite([], {})) == {}


# ---------------------------------------------------------------- Calling Board sheet

class FakeWorksheet:
    id = 7

    def __init__(self):
        self.calls = []

    def clear(self): self.calls.append("clear")
    def resize(self, rows, cols): self.calls.append(("resize", rows, cols))
    def update(self, range_name, values, value_input_option): self.calls.append(("update", len(values)))


class FakeBook:
    def __init__(self):
        self.ws, self.requests, self.created, self.protected = FakeWorksheet(), [], 0, False

    def worksheet(self, name):
        import gspread
        if name == "Calling Board" and not self.created:
            raise gspread.WorksheetNotFound(name)
        return self.ws

    def add_worksheet(self, title, rows, cols):
        self.created += 1
        return self.ws

    def batch_update(self, body):
        self.requests.append(body)

    def fetch_sheet_metadata(self, params=None):
        sheet = {"properties": {"sheetId": self.ws.id}}
        if self.protected:
            sheet["protectedRanges"] = [{"protectedRangeId": 1}]
        return {"sheets": [sheet]}


def test_board_rows_and_write_board_never_touch_activity():
    owners = owners_with(("o1", owner_card("One", next_date="2026-12-01", station="Mart", vm_count="2"), ["7135550142", "2815550177"]),
                         ("o2", owner_card("Two", status="Gold contact"), []))
    rows = desk.board_rows(owners, TODAY)
    assert [r["values"][0] for r in rows] == ["One", "Two"] and rows[0]["late"] and not rows[1]["late"]
    assert rows[0]["values"][4:7] == ["(713) 555-0142", "(281) 555-0177", 2]
    store = SheetStore.__new__(SheetStore)
    book = FakeBook()
    store.sheet = type("S", (), {"spreadsheet": book})()
    assert store.write_board(desk.BOARD_HEADERS, rows, {k: v[0] for k, v in desk.STATUS_COLORS.items()}) == 2
    assert book.created == 1 and ("update", 3) in book.ws.calls
    assert any("addProtectedRange" in r for r in book.requests[-1]["requests"])
    # His Excel look: first column in the strong colour, the rest of the row a light wash.
    assert store.write_board(desk.BOARD_HEADERS, rows, desk.STATUS_TINTS,
                             accents={k: v[0] for k, v in desk.STATUS_COLORS.items()}) == 2
    painted = [r["updateCells"] for batch in book.requests for r in batch["requests"] if "updateCells" in r][-1]["rows"]
    first = painted[1]["values"][0]["userEnteredFormat"]["backgroundColor"]  # "Two" is a Gold contact: #E0A100 (BLUEPRINT_V3 8.2)
    assert round(first["red"] * 255) == 224 and round(first["green"] * 255) == 161
    assert painted[1]["values"][1]["userEnteredFormat"]["backgroundColor"] != first
    book.requests = []
    # A second update: Google rejects a repeat protection, and that must not fail the write.
    import gspread
    book.protected, book.requests = True, []
    real = book.batch_update

    def reject_protection(body):
        if any("addProtectedRange" in r for r in body["requests"]):
            raise gspread.exceptions.APIError(type("R", (), {"status_code": 400, "text": "x", "json": lambda s: {"error": {
                "code": 400, "message": 'Sheet "Calling Board" already has sheet protection.', "status": "INVALID_ARGUMENT"}}})())
        real(body)
    book.batch_update = reject_protection
    assert store.write_board(desk.BOARD_HEADERS, rows, {k: v[0] for k, v in desk.STATUS_COLORS.items()}) == 2
