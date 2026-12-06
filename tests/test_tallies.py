"""BLUEPRINT_V3.md 7.8: the importer's --tallies upgrade. A made-up workbook that uses every wording from section 1."""
import importlib.util
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
if not (ROOT / "scripts" / "import_hamza_workbook.py").exists():
    pytest.skip("The importer is not part of the public copy.", allow_module_level=True)

import openpyxl
from openpyxl.styles import PatternFill

from storage import LocalStore, missing_backup_events

spec = importlib.util.spec_from_file_location("imp", ROOT / "scripts" / "import_hamza_workbook.py")
imp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(imp)

PURPLE = PatternFill("solid", fgColor="FF7030A0")


def pad(cells, size=17):
    return cells + [None] * (size - len(cells) - 1) + [" "]


# (property id, owner name, phone, outcome cell, note text, note colour, contact colour)
PEOPLE = [
    ("1", "Ann One", "(713) 555-0001", "left vm x6, nothing x2, full vm x1", "", None, None),
    ("2", "Bo Two", "(713) 555-0002", "no vm x3", "", None, None),
    ("3", "Cy Three", "(713) 555-0003", "vm box full x2", "", None, None),
    ("4", "Di Four", "(713) 555-0004", "contact kinda, check db", "", None, None),
    ("5", "Ed Five", "(713) 555-0005", "left vm on num 2", "", None, None),
    ("6", "Flo Six", "(713) 555-0006", "try again", "", None, None),
    ("7", "Gus Seven", "(713) 555-0007", "idk call again, left vm", "", None, None),
    ("8", "Hal Eight", "(713) 555-0008", "3+", "", None, None),
    ("9", "Ivy Nine", "(713) 555-0009", "kinda contact", "", None, None),
    ("10", "Jo Ten", "(713) 555-0010", "most likely check db", "", None, None),
    ("11", "Kai Eleven", "(713) 555-0011", "check db maybe", "", None, None),
    ("12", "Lee Twelve", "(713) 555-0012", "contact", "", None, None),
    ("13", "Max Thirteen", "(713) 555-0013", "vm x5", "", None, None),
    ("14", "Ned Fourteen", "(713) 555-0014", "vm not set up", "", None, None),
    ("15", "Oz Fifteen", "(713) 555-0015", "full vm", "", None, None),
    ("16", "Pat Sixteen", "(713) 555-0016", None, None, None, None),                  # no note at all
    ("17", "Quinn Seventeen", "(713) 555-0017", "nothing", "said wrong number, not in service", None, None),
    ("18", "Rae Eighteen", "(713) 555-0018", "nothing", "he is blocked", None, None),
    ("19", "Sam Nineteen", "(713) 555-0019", "left vm", "", "FF7030A0", None),         # purple note
    ("20", "Tia Twenty", "(713) 555-0020", "left vm x2; nothing x1", "", None, None),   # semicolons
    ("21", "Uma Twentyone", "(713) 555-0021", "left vm", "", None, "FF7030A0"),         # purple contact cell
    ("22", "Vic Twentytwo", "(713) 555-0099", "left vm", "", None, None),               # shares a number with 23
    ("23", "Wes Twentythree", "(713) 555-0099", "left vm x2", "", None, None),
]


def make_workbook(path):
    wb = openpyxl.Workbook()
    p = wb.active
    p.title = "Property Information"
    c = wb.create_sheet("Contact Info")
    n = wb.create_sheet("Meeting Notes")
    for sheet in (p, c, n):
        for _ in range(5):
            sheet.append(pad([]) if sheet is not n else [])
    for i, (pid, name, phone, outcome, note, ncolor, ccolor) in enumerate(PEOPLE):
        p.append(pad([pid, f"Station {name.split()[0]}", f"{i + 1} Test St", "Houston", "Texas", "77001"]))
        c.append(pad([pid, f"Station {name.split()[0]}", name, "Owner", phone]))
        if ccolor:
            c.cell(row=c.max_row, column=1).fill = PURPLE
        if outcome is not None:
            n.append(pad(["x", pid, None, None, None, None, note or None, outcome, None]))
            if ncolor:
                n.cell(row=n.max_row, column=1).fill = PURPLE
    wb.save(path)


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    path = tmp_path_factory.mktemp("wb") / "t.xlsx"
    make_workbook(path)
    events, review, stats = imp.build(str(path))
    by_name = {}
    owner_names = {e["target"]: e["payload"]["title"] for e in events if e["kind"] == "suite_owner"}
    for e in stats["tally_events"]:
        by_name[owner_names[e["payload"]["owner"]]] = e["payload"]
    return events, stats, by_name


def test_parse_tally_every_wording():
    p = imp.parse_tally
    assert p("left vm x6, nothing x2, full vm x1") == {"vm": 6, "vm_full": 1, "no_vm": 0, "nothing": 2, "no_answer": 0, "reached": 0, "check_db": 0, "uncertain": 0, "tries": 9}
    assert p("")["tries"] == 0 and p(None)["tries"] == 0
    assert p("vm full x2")["vm_full"] == 2 and p("VM box full")["vm_full"] == 1 and p("full vm x1")["vm_full"] == 1
    assert p("no vm x3")["no_vm"] == 3 and p("vm not set up")["no_vm"] == 1
    assert p("left vm")["vm"] == 1 and p("vm x7")["vm"] == 7 and p("left vm on num 2")["vm"] == 1 and p("left vm x5")["tries"] == 5
    assert p("nothing x2")["nothing"] == 2 and p("nothing")["nothing"] == 1 and p("nothing")["no_answer"] == 0
    assert p("no answer x2")["no_answer"] == 2 and p("no answer x2")["nothing"] == 0 and p("no answer x2")["tries"] == 2
    for text in ("contact", "kinda contact", "contact kinda"):
        got = p(text)
        assert got["reached"] == 1 and got["tries"] == 0, text      # a contact sets reached and adds no attempt
    for text in ("check db", "most likely check db", "check db maybe", "Check Database"):
        got = p(text)
        assert got["check_db"] == 1 and got["tries"] == 0, text
    for text in ("try again", "idk call again", "3+"):
        got = p(text)
        assert got["uncertain"] == 1 and got["tries"] == 0, text
    assert p("contact, check db")["reached"] == 1 and p("contact, check db")["check_db"] == 1
    assert p("idk, left vm") ["uncertain"] == 1 and p("idk, left vm")["vm"] == 1


def test_one_baseline_per_person_with_the_right_counts(built):
    events, stats, by = built
    assert len(stats["tally_events"]) == len(PEOPLE) == stats["tally_counts"]["people"]
    a = by["Ann One"]
    assert (a["tries"], a["vm"], a["nothing"], a["vm_full"]) == ("9", "6", "2", "1")
    assert a["excel_outcome"] == "left vm x6, nothing x2, full vm x1"            # the original text is kept as typed
    assert by["Bo Two"]["no_vm"] == "3" and by["Cy Three"]["vm_full"] == "2"
    d = by["Di Four"]
    assert d["reached"] == "1" and d["check_db"] == "1" and d["tries"] == "0"
    assert by["Ed Five"]["vm"] == "1" and by["Flo Six"]["uncertain"] == "1" and by["Flo Six"]["tries"] == "0"
    g = by["Gus Seven"]
    assert g["uncertain"] == "1" and g["vm"] == "1" and g["tries"] == "1"
    assert by["Hal Eight"]["uncertain"] == "1" and by["Ivy Nine"]["reached"] == "1"
    assert by["Jo Ten"]["check_db"] == "1" and by["Kai Eleven"]["check_db"] == "1" and by["Lee Twelve"]["reached"] == "1"
    assert by["Max Thirteen"]["vm"] == "5" and by["Ned Fourteen"]["no_vm"] == "1" and by["Oz Fifteen"]["vm_full"] == "1"
    assert by["Pat Sixteen"]["tries"] == "0" and "excel_outcome" not in by["Pat Sixteen"]
    t = by["Tia Twenty"]
    assert t["vm"] == "2" and t["nothing"] == "1" and t["tries"] == "3"


def test_flags(built):
    _, _, by = built
    assert "wrong_hint" in by["Quinn Seventeen"]["flags"]
    assert "dnc_hint" in by["Rae Eighteen"]["flags"]
    assert "dnc_hint" in by["Sam Nineteen"]["flags"]           # purple note
    assert "dnc_hint" in by["Uma Twentyone"]["flags"]          # purple contact colour
    assert by["Vic Twentytwo"]["flags"] == "shared:23" and by["Wes Twentythree"]["flags"] == "shared:22"
    assert "flags" not in by["Ann One"]


def test_counts_and_nothing_else_is_written(built):
    events, stats, _ = built
    counts = stats["tally_counts"]
    assert counts["reached"] == 3 and counts["check_db"] == 3 and counts["wrong_hint"] == 1 and counts["dnc_hint"] == 3
    assert counts["no_note"] == 1 and counts["shared_numbers"] == 1 and counts["uncertain"] == 3
    assert not [e for e in events if e["kind"] == "suite_baseline"]     # the main backup file is unchanged
    assert {e["kind"] for e in stats["tally_events"]} == {"suite_baseline"}


def test_deterministic_ids_and_loading_twice_adds_nothing(built, tmp_path):
    _, stats, _ = built
    again = tmp_path / "again.xlsx"
    make_workbook(again)
    second = imp.build(str(again))[2]["tally_events"]
    assert [e["event_id"] for e in second] == [e["event_id"] for e in stats["tally_events"]]
    missing_backup_events(stats["tally_events"], [])                    # passes the app's restore validator
    store = LocalStore(tmp_path / "a.sqlite")
    assert store.append_many(stats["tally_events"]) == len(stats["tally_events"])
    assert store.append_many(stats["tally_events"]) == 0
    assert len(store.read()) == len(PEOPLE)


def test_a_note_that_says_nothing_xN_counts_when_the_outcome_cell_has_nothing_to_count():
    t = imp.tally_of_log
    got = t({"raw": "I have no idea, check db", "text": "picks up and says nothing x3"})
    assert got["nothing"] == 3 and got["tries"] == 3 and got["check_db"] == 1       # the cell's own check-db flag stays
    got = t({"raw": "idk, call again", "text": "Says nothing X2 then hangs up"})
    assert got["nothing"] == 2 and got["uncertain"] == 1                              # and so does uncertain
    assert t({"raw": "left vm x2", "text": "picks up and says nothing x3"})["tries"] == 2   # a countable cell wins; no double counting
    assert t({"raw": "nothing x1", "text": "nothing x3"})["nothing"] == 1
    assert t({"raw": "check db", "text": "says nothing"})["tries"] == 0                  # no xN, no count
    assert t({"raw": "", "text": ""})["tries"] == 0 and t({})["tries"] == 0


def test_tally_ids_are_versioned_so_v2_restores_over_v1_and_the_new_numbers_win(built, tmp_path):
    import uuid
    from datetime import datetime
    _, stats, _ = built
    v2 = stats["tally_events"]
    v1 = []
    for e in v2:                                         # what the first tallies file looked like: the old id and the old time
        old = dict(e, event_id=str(uuid.uuid5(imp.NS, "baseline:" + e["payload"]["owner"])),
                   created_at=(imp.BASE + imp.timedelta(seconds=100000)).isoformat(), payload=dict(e["payload"], tries="99"))
        v1.append(old)
    assert all(a["event_id"] != b["event_id"] for a, b in zip(v1, v2))
    assert all(datetime.fromisoformat(a["created_at"]) < datetime.fromisoformat(b["created_at"]) for a, b in zip(v1, v2))
    assert all(e["target"] == f"base-{e['payload']['owner']}" for e in v2)           # same target: the latest per person wins
    store = LocalStore(tmp_path / "v.sqlite")
    owners = [e for e in built[0] if e["kind"] == "suite_owner"]
    store.append_many(owners)
    assert store.append_many(v1) == len(v1)
    assert store.append_many(v2) == len(v2)                                         # restores as new events, not refused
    assert store.append_many(v2) == 0
    import tries as dials
    from suite_model import Suite
    events = sorted(store.read(), key=lambda e: e["created_at"])
    got = dials.baselines_from(Suite(events, {}))
    assert {o: b["tries"] for o, b in got.items()} == {e["payload"]["owner"]: int(e["payload"]["tries"]) for e in v2}
