"""Owner decision 2026-12-06, "Notes color wins": the importer's --status upgrade (a 4th launch file). Made-up workbook, made-up names."""
import importlib.util
import pathlib
from collections import Counter

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
if not (ROOT / "scripts" / "import_hamza_workbook.py").exists():
    pytest.skip("The importer is not part of the public copy.", allow_module_level=True)

import openpyxl
from openpyxl.styles import PatternFill

from storage import LocalStore, missing_backup_events
from suite_model import Suite

spec = importlib.util.spec_from_file_location("imp2", ROOT / "scripts" / "import_hamza_workbook.py")
imp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(imp)

GREEN, RED, YELLOW, PURPLE, GOLD, DARKRED, BLUE = "FF00B050", "FFFF0000", "FFFFFF00", "FF7030A0", "FFFFC000", "FFC00000", "FF00B0F0"

# name: (contact colour, [note colours oldest to newest], expected status after the upgrade, status the import gives)
CASES = {
    "Contact Only":      (RED, [], "Wrong number", "Wrong number"),                          # contact colour only: kept
    "Note Only":         (None, [GREEN], "Contact soon", "Contact soon"),                    # note colour only
    "Both Disagree":     (GREEN, [GREEN], "Contact soon", "Cold call"),                           # notes colour wins over the contact's
    "Wrong But Check":   (RED, [RED], "Check database", "Wrong number"),                     # the 40-person case
    "Lead But Gold":     (GREEN, [GOLD], "Gold contact", "Cold call"),
    "Newest Note Wins":  (YELLOW, [GOLD, GREEN], "Contact soon", "Might be institutional"),
    "Purple In Note":    (GREEN, [GREEN, PURPLE, GOLD], "Don't call again", "Don't call again"),   # purple anywhere beats a newer note
    "Purple In Contact": (PURPLE, [GREEN], "Don't call again", "Don't call again"),
    "Off Key Contact":   (DARKRED, [], "Cold call", "Cold call"),                                      # a colour in neither legend sets nothing
    "Off Key Note":      (BLUE, [], "Cold call", "Cold call"),
    "Off Key Over Note": (RED, [GREEN, DARKRED], "Contact soon", "Wrong number"),            # an off-key note colour is skipped, the older one counts
    "Plain":             (None, [], "Cold call", "Cold call"),
}


def pad(cells, size=17):
    return cells + [None] * (size - len(cells) - 1) + [" "]


def make_workbook(path):
    wb = openpyxl.Workbook()
    p = wb.active
    p.title = "Property Information"
    c = wb.create_sheet("Contact Info")
    n = wb.create_sheet("Meeting Notes")
    for sheet in (p, c, n):
        for _ in range(5):
            sheet.append(pad([]) if sheet is not n else [])
    for i, (name, (ccolor, ncolors, _, _)) in enumerate(CASES.items(), 1):
        pid = str(i)
        p.append(pad([pid, f"Station {i}", f"{i} Test St", "Houston", "Texas", "77001"]))
        c.append(pad([pid, f"Station {i}", name, "Owner", f"(713) 555-{i:04d}"]))
        if ccolor:
            c.cell(row=c.max_row, column=1).fill = PatternFill("solid", fgColor=ccolor)
        for j, color in enumerate(ncolors or [None]):
            n.append(pad(["x", pid, None, None, None, None, f"note {j}" if ncolors else None, "left vm" if ncolors else None, None]))
            if color:
                n.cell(row=n.max_row, column=1).fill = PatternFill("solid", fgColor=color)
    wb.save(path)


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    path = tmp_path_factory.mktemp("wb") / "t.xlsx"
    make_workbook(path)
    return imp.build(str(path))


def names(events):
    return {e["target"]: e["payload"]["title"] for e in events if e["kind"] == "suite_owner"}


def final_status(events, extra=()):
    suite = Suite(sorted([*events, *extra], key=lambda e: e["created_at"]), {})
    return {p["title"]: p["status"] for p in suite.by("owner").values()}


def test_the_import_itself_keeps_the_old_rule(built):
    events, _, _ = built
    got = final_status(events)
    assert {k: got[k] for k in CASES} == {k: v[3] for k, v in CASES.items()}


def test_every_rule_case(built):
    events, _, stats = built
    got = final_status(events, stats["status_events"])
    assert {k: got[k] for k in CASES} == {k: v[2] for k, v in CASES.items()}


def test_only_people_whose_status_changes_get_an_event_and_the_card_is_the_imports_with_only_the_status_changed(built):
    events, _, stats = built
    owners = names(events)
    changed = {owners[e["target"]] for e in stats["status_events"]}
    assert changed == {k for k, v in CASES.items() if v[2] != v[3]}
    old = {e["target"]: e["payload"] for e in events if e["kind"] == "suite_owner"}
    for e in stats["status_events"]:
        assert e["kind"] == "suite_owner" and {**old[e["target"]], "status": e["payload"]["status"]} == e["payload"]
        assert e["payload"]["status"] != old[e["target"]]["status"]
    counts = stats["status_counts"]
    assert counts["people"] == len(CASES) and counts["changed"] == len(changed)
    assert counts["after"] == dict(Counter(v[2] for v in CASES.values()))


def test_ids_and_stamps_are_versioned_deterministic_and_after_the_tallies(built, tmp_path):
    events, _, stats = built
    assert all(e["event_id"].count("-") == 4 for e in stats["status_events"])
    newest_tally = max(e["created_at"] for e in stats["tally_events"])
    assert all(e["created_at"] > newest_tally for e in stats["status_events"])
    assert len({e["event_id"] for e in stats["status_events"]}) == len(stats["status_events"])
    assert not {e["event_id"] for e in stats["status_events"]} & {e["event_id"] for e in events}
    again = tmp_path / "again.xlsx"
    make_workbook(again)
    assert imp.build(str(again))[2]["status_events"] == stats["status_events"]        # a rerun is byte-identical


def test_restore_order_import_properties_tallies_status_then_a_second_load_adds_nothing(built, tmp_path):
    events, _, stats = built
    store = LocalStore(tmp_path / "r.sqlite")
    files = [events, [e for e in events if e["kind"] == "suite_property"], stats["tally_events"], stats["status_events"]]
    added = []
    for f in files:
        new = missing_backup_events(f, store.read())
        store.append_many(new)
        added.append(len(new))
    assert added == [len(events), 0, len(stats["tally_events"]), len(stats["status_events"])]
    got = final_status(store.read())
    assert Counter(got[k] for k in CASES) == Counter(v[2] for v in CASES.values())
    for f in files:
        assert missing_backup_events(f, store.read()) == []


def test_status_file_restores_over_the_old_three_file_state_without_a_conflict(built, tmp_path):
    events, _, stats = built
    store = LocalStore(tmp_path / "old.sqlite")
    for f in (events, [e for e in events if e["kind"] == "suite_property"], stats["tally_events"]):
        store.append_many(missing_backup_events(f, store.read()))
    new = missing_backup_events(stats["status_events"], store.read())
    assert len(new) == len(stats["status_events"]) > 0


def test_a_later_real_edit_in_the_app_still_wins_over_the_status_upgrade(built):
    from storage import make_event
    events, _, stats = built
    some = stats["status_events"][0]
    edit = make_event("suite_owner", some["target"], {**some["payload"], "status": "Cold call"})
    assert final_status(events, [*stats["status_events"], edit])[some["payload"]["title"]] == "Cold call"
