"""BLUEPRINT_V3.md 7.9: the automatic-backup line in ⋯ > Backup and restore, and the rules for scripts/nightly-sheet-backup.gs."""
import re
from datetime import datetime
from pathlib import Path

import gspread
import pytest
from streamlit.testing.v1 import AppTest

import sheet_copy
from storage import LocalStore, SheetStore

ROOT = Path(__file__).parents[1]
NOW = datetime(2026, 12, 6, 9, 0, 0)
AMBER = ("warn", "Automatic backup is not running — see SETUP.md")


class Store:
    copies_to_sheet = True

    def __init__(self, stamp):
        self.stamp = stamp

    def backup_stamp(self):
        if isinstance(self.stamp, Exception):
            raise self.stamp
        return self.stamp


def test_a_fresh_backup_shows_its_date():
    assert sheet_copy.backup_line(Store("2026-12-06T02:00:03"), NOW) == ("ok", "Last automatic backup: Dec 6, 2026")
    assert sheet_copy.backup_line(Store("2026-12-04T09:30:00"), NOW)[0] == "ok"            # 1 day 23 h: still fine


def test_a_three_day_old_backup_shows_the_amber_line():
    assert sheet_copy.backup_line(Store("2026-12-03T02:00:00"), NOW) == AMBER


@pytest.mark.parametrize("stamp", [None, "", "garbage", RuntimeError("Google is down")])
def test_a_missing_tab_cell_or_unreadable_stamp_shows_the_amber_line(stamp):
    assert sheet_copy.backup_line(Store(stamp), NOW) == AMBER


def test_the_time_formats_google_sheets_may_hand_back_are_understood():
    for text in ("2026-12-06T02:00:00", "2026-12-06 02:00:00", "12/06/2026 2:00:00", "12/6/2026"):
        assert sheet_copy.parse_stamp(text) is not None, text


def test_local_storage_shows_nothing(tmp_path):
    assert sheet_copy.backup_line(LocalStore(tmp_path / "l.sqlite"), NOW) == (None, "")


def test_sheet_store_reads_the_backup_tab_once_and_remembers_it():
    reads = []

    class Cell:
        value = "2026-12-06T02:00:00"

    class Tab:
        def acell(self, ref):
            reads.append(ref)
            return Cell()

    class Book:
        def worksheet(self, name):
            assert name == "Backup"
            return Tab()
    store = SheetStore.__new__(SheetStore)
    store.sheet = type("S", (), {"spreadsheet": Book()})()
    assert store.backup_stamp() == store.backup_stamp() == "2026-12-06T02:00:00" and reads == ["B1"]

    class NoTab:
        def worksheet(self, name):
            raise gspread.WorksheetNotFound(name)
    bare = SheetStore.__new__(SheetStore)
    bare.sheet = type("S", (), {"spreadsheet": NoTab()})()
    assert bare.backup_stamp() is None


def test_the_backup_page_shows_no_backup_line_on_a_local_preview(tmp_path, monkeypatch):
    monkeypatch.setenv("PROSPECT_STORAGE", "local")
    monkeypatch.setenv("PROSPECT_LOCAL_DB", str(tmp_path / "b.sqlite"))
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)
    at.session_state["suite_page"] = "Backup and restore"
    at.run()
    assert not at.exception
    assert not [w for w in at.warning if "Automatic backup" in w.value]
    assert not [c for c in at.caption if "automatic backup" in c.value.lower()]


# ---------------------------------------------------------------- the script itself
GS = (ROOT / "scripts" / "nightly-sheet-backup.gs").read_text(encoding="utf-8")


def test_the_script_has_no_email_address_and_no_sheet_id():
    assert not re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", GS), "an email address is written in the script"
    assert not re.search(r"[A-Za-z0-9_-]{30,}", GS), "something that looks like a Sheet or file ID is written in the script"
    assert "openById" not in GS and "getActiveSpreadsheet" in GS


def test_the_script_has_the_two_entry_points_and_never_deletes_outright():
    assert "function backupNow()" in GS and "function installNightlyTrigger()" in GS
    assert "setTrashed(true)" in GS and "deleteFile" not in GS and "Drive.Files.remove" not in GS
    assert "Station Leads backups" in GS and "book.getName() + ' backup '" in GS and "trimOld_(folder, book.getName())" in GS and "KEEP_NEWEST = 30" in GS
    assert "Session.getEffectiveUser().getEmail()" in GS and "atHour(2)" in GS and "'Backup'" in GS
    assert "Last backup" in GS


def test_setup_md_has_the_install_steps():
    text = (ROOT / "SETUP.md").read_text(encoding="utf-8")
    assert "nightly-sheet-backup.gs" in text and "installNightlyTrigger" in text and "backupNow" in text
