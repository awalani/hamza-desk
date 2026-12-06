from datetime import date, datetime
from pathlib import Path
from types import SimpleNamespace

from streamlit.testing.v1 import AppTest

from broker_dashboard import dashboard_data, heat_rows, period_dates, trend_rows
from storage import LocalStore, make_event, missing_backup_events
from suite_calendar import ics, sync_google
from suite_model import ZONE, Suite, advance_task

APP = Path(__file__).parents[1] / "app.py"


def button(at, label):
    return next(item for item in at.button if item.label == label)


def test_broker_task_is_saved_completed_and_reopened(monkeypatch, tmp_path):
    path = tmp_path / "suite.sqlite"
    monkeypatch.setenv("PROSPECT_STORAGE", "local")
    monkeypatch.setenv("PROSPECT_LOCAL_DB", str(path))
    at = AppTest.from_file(str(APP), default_timeout=30)
    at.session_state["suite_page"] = "Station Leads"  # intentional change: the app now opens on Calling desk
    at.run()
    assert not at.exception
    assert at.header[0].value == "Station Leads"
    assert any(widget.label == "State" for widget in at.selectbox)
    at.session_state["suite_page"] = "Tasks & calendar"  # intentional change (BLUEPRINT_V3 Phase 4): the Today pop-up is gone; the task form is on the Tasks page
    at.run()
    next(item for item in at.toggle if item.label == "＋ New task").set_value(True).run()
    assert at.header[0].value == "Tasks & calendar"
    next(widget for widget in at.text_input if widget.label == "Task").set_value("Call station owner")
    next(widget for widget in at.date_input if widget.label == "Due date").set_value(date(2030, 3, 5))
    button(at, "Save task").click().run()
    assert not at.exception
    first, = LocalStore(path).read()
    assert first["payload"]["title"] == "Call station owner"
    assert first["payload"]["status"] == "Open"

    at = AppTest.from_file(str(APP), default_timeout=30)
    at.query_params["task"] = first["target"]
    at.run()
    assert not at.exception
    assert at.header[0].value == "Tasks & calendar"
    button(at, "Complete").click().run()
    assert not at.exception
    entries = LocalStore(path).read()
    assert len(entries) == 2 and entries[-1]["payload"]["status"] == "Done"
    assert missing_backup_events(entries, entries) == []
    assert missing_backup_events(entries, []) == entries


def test_legacy_follow_up_keeps_original_notes_and_does_not_repeat():
    records = {"station": {"notes": "Talked with seller", "follow_up": "2030-01-31"}}
    task = {"title": "Call", "prospect": "station", "due": "2030-01-31T09:00:00-07:00",
            "legacy_date": "2030-01-31", "status": "Open", "channel": "In app",
            "offset": "0", "repeat": "Monthly", "repeat_day": "31"}
    assert Suite([], records).legacy() == [("station", "2030-01-31")]
    feb = advance_task(task, datetime(2030, 1, 31, 12, tzinfo=ZONE))
    march = advance_task(feb, datetime(2030, 2, 28, 12, tzinfo=ZONE))
    assert feb["due"][:10] == "2030-02-28"
    assert march["due"][:10] == "2030-03-31"
    suite = Suite([make_event("suite_task", "linked", march)], records)
    assert not suite.legacy()
    assert suite.prospects["station"]["notes"] == "Talked with seller"


def test_dashboard_counts_real_activity_for_the_selected_arizona_period():
    def event(kind, target, stamp, **payload):
        return {"kind": kind, "target": target, "created_at": stamp, "payload": payload}

    events = [
        event("prospect", "saved-before", "2026-11-03T18:00:00+00:00", status="Saved"),
        event("suite_deal", "deal", "2026-11-03T19:00:00+00:00", stage="Owner outreach"),
        event("prospect", "saved-before", "2026-11-07T14:00:00+00:00", status="Contacted"),
        event("prospect", "new-save", "2026-11-07T14:00:00+00:00", status="Saved"),
        event("suite_call", "call", "2026-11-08T01:00:00+00:00", outcome="Reached"),
        event("suite_task", "task", "2026-11-08T02:00:00+00:00", action="Completed occurrence"),
        event("suite_deal", "deal", "2026-11-08T15:00:00+00:00", stage="Marketing"),
    ]
    day = date(2026, 11, 7)
    activity, outcomes, pipeline = dashboard_data(events, day, day)
    assert [kind for _, kind in activity] == ["Prospects added", "Calls logged", "Tasks completed"]
    assert outcomes == {"Reached": 1}
    assert pipeline == {"Owner outreach": 1}
    heat = heat_rows(activity, calls_only=True)
    assert heat.loc[heat["Count"] > 0, ["Day", "Arizona time"]].values.tolist() == [["Sat", "4–8 PM"]]
    trend, labels = trend_rows(activity, day, day)
    assert len(labels) == 6 and trend["Count"].sum() == 3
    assert period_dates("Week", day, day) == (date(2026, 11, 2), day)
    assert period_dates("Month", day, day) == (date(2026, 11, 1), day)


def test_dashboard_charts_render_and_log_call_updates_counts(monkeypatch, tmp_path):
    monkeypatch.setenv("PROSPECT_STORAGE", "local")
    monkeypatch.setenv("PROSPECT_LOCAL_DB", str(tmp_path / "dashboard.sqlite"))
    at = AppTest.from_file(str(APP), default_timeout=30)
    at.session_state["suite_page"] = "Dashboard"
    at.run()
    assert not at.exception
    assert len(at.get("vega_lite_chart")) == 2
    assert at.metric[0].value == "0"
    button(at, "Log a call").click().run()
    next(field for field in at.text_input if field.label == "Call subject").set_value("Example seller")
    button(at, "Save call").click().run()
    assert not at.exception
    assert at.metric[0].value == "1"
    assert len(at.get("vega_lite_chart")) == 3
    at.session_state["dashboard-period"] = "Custom"
    at.run()
    assert next(field for field in at.date_input if field.label == "Date range")
    assert not at.exception


def test_google_retry_and_apple_export():
    calls = []

    class Client:
        def __init__(self):
            self.codes = iter((404, 409, 200, 200))

        def request(self, url, *, json, timeout):
            calls.append((url, json))
            return SimpleNamespace(status_code=next(self.codes), raise_for_status=lambda: None)

        patch = post = request

    client = Client()
    task = {"title": "Review offer, update seller", "due": "2030-05-16T09:30:00-07:00", "offset": "15"}
    sync_google({}, "task", task, True, client)
    sync_google({}, "task", task, False, client)
    assert calls[1][1]["id"] == calls[0][0].rsplit("/", 1)[-1]
    assert calls[2][1]["reminders"]["overrides"] == [{"method": "popup", "minutes": 15}]
    assert calls[3][1]["reminders"]["overrides"] == []
    calendar = ics("task", task)
    assert "DTSTART:20300516T163000Z\r\n" in calendar
    assert "TRIGGER:-PT15M\r\n" in calendar
    assert "Review offer\\, update seller" in calendar


def test_deal_workflow_links_buyer_offer_and_contract_date(monkeypatch, tmp_path):
    path = tmp_path / "deal.sqlite"
    monkeypatch.setenv("PROSPECT_STORAGE", "local")
    monkeypatch.setenv("PROSPECT_LOCAL_DB", str(path))
    store = LocalStore(path)
    store.append(make_event("suite_contact", "buyer-one", {"title": "Test buyer", "company": "Buyer LLC"}))
    at = AppTest.from_file(str(APP), default_timeout=30)
    store.append(make_event("suite_deal", "deal-one", {"title": "Example fuel-site listing", "type": "Deal", "stage": "Owner outreach"}))
    at.session_state["suite_page"] = "Deals & projects"
    at.run()
    assert not at.exception
    # intentional change (BLUEPRINT_V3 Phase 4): "+ New deal" opens the existing deal form in a dialog, and the five fold-outs replace the tabs
    button(at, "+ New deal").click().run()
    assert any(item.label == "Deal or project name" for item in at.text_input if item.value == "")
    at.session_state["suite_page"] = "Deals & projects"
    deal = store.read()[-1]
    assert deal["kind"] == "suite_deal"
    at.run()
    next(item for item in at.selectbox if item.label == "Role on this deal").select("Buyer")
    next(item for item in at.selectbox if item.label.startswith("Buyer progress")).select("Interested")
    button(at, "Link contact / update buyer status").click().run()
    assert not at.exception
    party = store.read()[-1]["payload"]
    assert party["deal"] == deal["target"] and party["progress"] == "Interested"

    at.run()
    next(item for item in at.text_input if item.label == "Price ($)").set_value("1,500,000")
    button(at, "Save offer").click().run()
    assert not at.exception
    assert store.read()[-1]["payload"]["price"] == "1500000"

    at.run()
    next(item for item in at.text_input if item.label == "Deadline").set_value("Due diligence")
    next(item for item in at.text_input if item.label == "Source document, link or section").set_value("Signed agreement, section 4")
    button(at, "Save critical date").click().run()
    assert not at.exception
    assert store.read()[-1]["payload"]["source"] == "Signed agreement, section 4"
    assert len(missing_backup_events(store.read(), [])) == 5
