"""The colour key (owner request 2026-12-06): every status colour the desk paints is named and explained, with its Excel colour."""
import pytest

import app_help
import owner_desk as desk
import theme


def test_every_painted_status_is_in_the_key_once_in_menu_order():
    names = [s for _, s, _, _ in app_help.color_key_rows()]
    assert set(names) == set(desk.STATUS_COLORS) == set(theme.STATUS)
    assert len(names) == len(set(names))
    assert names[0] == "Cold call"


def test_key_colours_are_the_colours_the_desk_paints():
    for colour, status, meaning, excel in app_help.color_key_rows():
        assert colour == desk.STATUS_COLORS[status][0]
        assert meaning and excel


def test_key_line_shows_each_status_with_its_colour_and_meaning():
    line = app_help.color_key_html()
    for colour, status, meaning, _ in app_help.color_key_rows():
        assert f"background:{colour}" in line
        assert status.replace("'", "&#x27;") in line
        assert meaning.replace("'", "&#x27;") in line


def test_excel_column_matches_the_importer_legends():
    importer = pytest.importorskip("scripts.import_hamza_workbook", reason="The importer is not part of the public copy.")
    CONTACT_COLORS, NOTE_COLORS = importer.CONTACT_COLORS, importer.NOTE_COLORS
    excel = {s: x for _, s, _, x in app_help.color_key_rows()}
    named = {"FF00B050": "Green", "FFFF0000": "Red", "FFFFFF00": "Yellow", "FF7030A0": "Purple", "FFFFC000": "Gold"}
    for rgb, status in CONTACT_COLORS.items():
        assert named[rgb] in excel[status], status
    for rgb, status in NOTE_COLORS.items():
        assert named[rgb] in excel[status], status
