"""The importer's link fix: a note whose Property ID cell holds several IDs of one person goes to the contact on the FIRST id; nothing else
moves and every other event keeps its content and time. Made-up workbook."""
import importlib.util
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
if not (ROOT / "scripts" / "import_hamza_workbook.py").exists():
    pytest.skip("The importer is not part of the public copy.", allow_module_level=True)

import openpyxl

spec = importlib.util.spec_from_file_location("imp3", ROOT / "scripts" / "import_hamza_workbook.py")
imp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(imp)


def pad(cells, size=17):
    return cells + [None] * (size - len(cells) - 1) + [" "]


# (property id, contact name, phone, station)
CONTACTS = [("1", "Alex Rivera Sr", "(713) 555-0001", "Shell One"), ("2", "Alex Rivera Jr", "(713) 555-0001", "Shell Two"),
            ("3", "Bo Different", "(713) 555-0003", "Citgo Three"), ("4", "Cy Another", "(713) 555-0004", "Citgo Four"),
            ("5", "Di Single", "(713) 555-0005", "Exxon Five")]


def make(path, note_cells):
    wb = openpyxl.Workbook()
    p, c, n = wb.active, wb.create_sheet("Contact Info"), wb.create_sheet("Meeting Notes")
    p.title = "Property Information"
    for sheet in (p, c, n):
        for _ in range(5):
            sheet.append(pad([]) if sheet is not n else [])
    for pid, name, phone, station in CONTACTS:
        p.append(pad([pid, station, f"{pid} Test St", "Houston", "Texas", "77001"]))
        c.append(pad([pid, station, name, "Owner", phone]))
    for i, cell in enumerate(note_cells):
        n.append(pad(["x", cell, None, None, None, None, f"note {i}", "left vm", None]))
    wb.save(path)


def build(tmp_path, cells, name="t.xlsx"):
    path = tmp_path / name
    make(path, cells)
    return imp.build(str(path))


def test_several_ids_of_one_person_link_to_the_first_id(tmp_path):
    events, _, stats = build(tmp_path, ["2/1", "1/2", "1(accidental 2nd log)"])
    assert not any(e["target"].startswith("xl-u") for e in events if e["kind"] == "suite_owner")
    notes = [e for e in events if e["kind"] == "suite_owner_log"]
    owners = {e["target"]: e["payload"]["title"] for e in events if e["kind"] == "suite_owner"}
    by_owner = {}
    for e in notes:
        by_owner.setdefault(owners[e["payload"]["owner"]], []).append(e)
    assert len(by_owner["Alex Rivera Jr"]) == 1 and len(by_owner["Alex Rivera Sr"]) == 2        # "2/1" goes to the contact on id 2 (the first id)
    assert stats["ghosts"] == 3 and stats["linked_late"] == 3


def test_different_people_on_the_ids_stay_unlinked_never_guessed(tmp_path):
    events, _, stats = build(tmp_path, ["3/4"])
    assert any(e["target"].startswith("xl-u") for e in events if e["kind"] == "suite_owner") and stats["ghosts"] == 0


def test_every_other_event_keeps_its_content_and_time(tmp_path):
    linked, _, _ = build(tmp_path, ["1/2", "5"], "a.xlsx")
    old_way, _, _ = build(tmp_path, ["99", "5"], "b.xlsx")           # "99" is not a property: the old rule leaves this note unlinked, same row, same slot
    ids_old = {e["event_id"] for e in old_way}
    new_only = [e for e in linked if e["event_id"] not in ids_old]
    sr = next(e["target"] for e in linked if e["kind"] == "suite_owner" and e["payload"]["title"] == "Alex Rivera Sr")
    assert len(new_only) == 1 and new_only[0]["kind"] == "suite_owner_log" and new_only[0]["payload"]["owner"] == sr    # the moved note, on the first-id contact
    by_id = {e["event_id"]: e for e in old_way}
    for e in linked:
        if e["event_id"] in by_id:
            assert e == by_id[e["event_id"]]                           # same content and same time
    gone = [e for e in old_way if e["event_id"] not in {x["event_id"] for x in linked}]
    assert all("xl-u" in e["target"] + e["payload"].get("owner", "") for e in gone) and len(gone) == 2     # only the unlinked card and its note
