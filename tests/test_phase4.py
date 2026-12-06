"""BLUEPRINT_V3.md Phase 4: Help, the first-day line, the top bar and ⋯ menu, Deals, and the look (made-up people only)."""
import re
from datetime import date
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import app_help
import shorthand
import theme
from storage import LocalStore, make_event, missing_backup_events
from suite_model import STAGES, Suite

APP = Path(__file__).parents[1] / "app.py"
TODAY = date(2026, 12, 7)


def suite_of(events):
    missing_backup_events(events, [])
    return Suite(events, {})


def ev(kind, target, payload, at="2026-12-07T09:00:00+00:00"):
    e = make_event(kind, target, payload)
    e["created_at"] = at
    return e


# ---------------------------------------------------------------- help
def test_every_shorthand_rule_has_examples_and_every_example_reads_as_that_rule():
    rules = {(r[0], r[2] if len(r) > 2 else "Call") for r in shorthand.OUTCOME_RULES}
    assert rules == set(shorthand.OUTCOME_EXAMPLES)
    for (outcome, channel), words in shorthand.OUTCOME_EXAMPLES.items():
        for word in words:
            got = shorthand.read_note(word, {}, TODAY)
            assert (got.outcome, got.channel or "Call") == (outcome, channel), word
    assert {s for s, _ in shorthand.STATUS_PATTERNS} == set(shorthand.STATUS_EXAMPLES)
    for status, words in shorthand.STATUS_EXAMPLES.items():
        for word in words:
            assert shorthand.read_note(word, {}, TODAY).status == status, word
    assert {name for name, _ in shorthand.DATE_PATTERNS} == set(shorthand.DATE_EXAMPLES)
    for name, (example, _) in shorthand.DATE_EXAMPLES.items():
        assert shorthand.find_date(example, TODAY)[0] is not None, name


def test_what_can_i_type_lists_every_outcome_status_and_date_word():
    tables = app_help.typing_tables()
    text = " ".join(f"{a} {b}" for _, _, rows in tables for a, b in rows).lower()
    for outcome, _ in shorthand.OUTCOME_EXAMPLES:
        assert outcome.lower() in text or outcome == "Note only"
    for words in shorthand.OUTCOME_EXAMPLES.values():
        assert all(w in text for w in words)
    for status in shorthand.STATUS_EXAMPLES:
        assert status.lower() in text
    for example, _ in shorthand.DATE_EXAMPLES.values():
        assert example in text
    for day in (w for w in shorthand.WEEKDAYS if len(w) == 3):
        assert day in text
    for month in (m for m in shorthand.MONTHS if len(m) == 3):
        assert month in text


def test_first_day_line_shows_until_three_new_desk_notes_are_saved():
    log = lambda i, **p: ev("suite_owner_log", f"log-{i}", {"owner": "o1", "outcome": "No answer", "logged_on": "2026-12-07", **p},
                            at=f"2026-12-07T1{i}:00:00+00:00")
    imported = ev("suite_owner_log", "old", {"owner": "o1", "outcome": "Talked"}, at="2026-12-01T09:00:00+00:00")
    daylist = ev("suite_daylist", "2026-12-07", {"owners": "o1", "size": "1", "built_at": "2026-12-07T09:00:00+00:00"})
    assert app_help.first_day_visible(suite_of([imported]))                                    # the new desk has never opened
    assert app_help.first_day_visible(suite_of([imported, daylist]))                           # imported notes do not count
    assert app_help.first_day_visible(suite_of([imported, daylist, log(1), log(2)]))
    assert not app_help.first_day_visible(suite_of([imported, daylist, log(1), log(2), log(3)]))
    voided = ev("suite_owner_log", "log-1", {"owner": "o1", "outcome": "No answer", "void": "1"}, at="2026-12-07T15:00:00+00:00")
    assert app_help.first_day_visible(suite_of([imported, daylist, log(1), log(2), log(3), voided]))   # an undone note is not a note


# ---------------------------------------------------------------- the app
@pytest.fixture
def app(tmp_path, monkeypatch):
    path = tmp_path / "p4.sqlite"
    monkeypatch.setenv("PROSPECT_STORAGE", "local")
    monkeypatch.setenv("PROSPECT_LOCAL_DB", str(path))
    store = LocalStore(path)
    store.append(make_event("suite_deal", "deal-one", {"title": "Example listing", "type": "Deal", "stage": STAGES[0]}))
    store.append(make_event("suite_deal", "deal-two", {"title": "Sample package", "type": "Deal", "stage": STAGES[2]}))
    at = AppTest.from_file(str(APP), default_timeout=60)
    at.store = store
    return at


@pytest.mark.parametrize("page", ["Calling desk", "Deals & projects", "Results", "Tasks & calendar", "Contacts", "Dashboard",
                                  "Backup and restore", "Help", "Station Leads"])
def test_every_page_opens_without_error(app, page):
    app.session_state["suite_page"] = page
    app.run()
    assert not app.exception, (page, app.exception)


def test_help_page_shows_the_five_steps_and_both_topics(app):
    app.session_state["suite_page"] = "Help"
    app.run()
    shown = " ".join(m.value for m in app.markdown)
    for step in ("Click a name", "Save and next", "What can I type?", "Why is this person first?"):
        assert step in " ".join([shown] + [s.value for s in app.subheader])


def test_the_old_today_button_and_popup_are_gone(app):
    app.run()
    assert not [b for b in app.button if b.label.startswith("Today")]
    assert not any(b.label == "Skip to Station Leads" for b in app.button)


def test_the_menu_pages_route_through_suite_page(app):
    app.run()
    next(b for b in app.button if b.label == "Tasks and calendar").click().run()
    assert app.session_state["suite_page"] == "Tasks & calendar" and not app.exception
    assert app.header[0].value == "Tasks & calendar"
    next(b for b in app.button if b.label == "Backup and restore").click().run()
    assert app.session_state["suite_page"] == "Backup and restore"
    next(b for b in app.button if b.label == "Refresh data").click().run()
    assert not app.exception


def test_deals_list_and_card_show_the_fold_outs_and_stage_change_is_a_new_version(app):
    app.session_state["suite_page"] = "Deals & projects"
    app.run()
    assert not app.exception
    assert app.session_state["suite_selected_deal"] in ("deal-one", "deal-two")
    stage = next(s for s in app.selectbox if s.label == "Stage")
    assert stage.value == STAGES[0]
    before = len(app.store.read())
    stage.select("Offers").run()
    events = app.store.read()
    assert len(events) == before + 1 and events[-1]["kind"] == "suite_deal" and events[-1]["payload"]["stage"] == "Offers"
    assert [e for e in events if e["kind"] == "suite_deal"][0]["payload"]["stage"] == STAGES[0]     # the old version is still there


# ---------------------------------------------------------------- the look
def test_status_colours_are_the_blueprint_ones_and_keep_their_names():
    import owner_desk as desk
    assert desk.STATUS_COLORS["Cold call"][0] == "#557089" and desk.STATUS_COLORS["Gold contact"][0] == "#E0A100"
    assert set(desk.STATUS_COLORS) == set(desk.STATUS_TINTS) == set(theme.STATUS)


def _ratio(a, b):
    def lum(h):
        c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        c = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4 for x in c]
        return .2126 * c[0] + .7152 * c[1] + .0722 * c[2]
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + .05) / (lo + .05)


def test_every_colour_pair_in_the_theme_reads_at_4_5_to_1():
    for i in (0, 1):
        t = {k: v[i] for k, v in theme.TOKENS.items()}
        for fg in ("ink", "text", "muted"):
            assert _ratio(t[fg], t["card"]) >= 4.5 and _ratio(t[fg], t["bg"]) >= 4.5, (i, fg)
        assert _ratio(t["on-primary"], t["primary"]) >= 4.5 and _ratio(t["primary"], t["card"]) >= 4.5
        assert _ratio(t["sun-text"], t["sun"]) >= 4.5
        for status, v in theme.STATUS.items():
            assert _ratio(v[2 + 2 * i], v[1 + 2 * i]) >= 7, (i, status)
        for band, v in theme.BANDS.items():
            assert _ratio(v[2 * i + 1], v[2 * i]) >= 4.5, (i, band)


def test_the_stylesheet_is_short_and_has_both_modes():
    assert theme.css("dark") != theme.css("light") and len(theme.STATIC.strip().splitlines()) <= 150
    assert "#0E1513" in theme.css("dark") and "#F4F6F5" in theme.css("light")
    toml = (Path(__file__).parents[1] / ".streamlit" / "config.toml").read_text()
    assert "[theme.light]" in toml and "[theme.dark]" in toml


def test_what_can_i_type_lists_nothing_first_for_its_own_outcome_and_no_answer_stays_separate():
    rows = {saves: typed for _, _, tbl in app_help.typing_tables() for typed, saves in tbl}
    assert rows["Nothing"].split(", ")[0] == "nothing" and rows["No answer"].split(", ")[0] == "no answer"
    assert "nothing" not in rows["No answer"].split(", ")
    assert shorthand.read_note("nothing", {"nothing_count": 2}, TODAY).summary.startswith("Nothing (3rd)")
    assert shorthand.read_note("nothing", {}, TODAY).outcome == "Nothing" and shorthand.read_note("rang out", {}, TODAY).outcome == "No answer"