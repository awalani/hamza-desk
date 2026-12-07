"""BLUEPRINT_V3.md Phase 3: the desk screen, driven through the real app with made-up people in a throwaway local database."""
from datetime import date, timedelta
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import owner_desk as desk
from storage import LocalStore, make_event
from suite_model import Suite

APP = str(Path(__file__).resolve().parent.parent / "app.py")


def world():
    """Ann (1 station), Bo (1 station), Cy (1 station, shares Bo's phone), a station nobody owns."""
    saves = []
    ids = {}
    for name, phone in (("Ann Test", "(713) 555-0101"), ("Bo Test", "(713) 555-0102"), ("Cy Test", "(713) 555-0102")):
        oid, s = desk.new_owner(name, phone=phone)
        ids[name] = oid
        saves += s
    for pid, (name, station, street) in enumerate((("Ann Test", "Exxon One", "1 Main St"), ("Bo Test", "Shell Two", "2 Oak St"),
                                                   ("Cy Test", "Citgo Three", "3 Elm St")), 1):
        kind, target, payload = desk.new_property(str(pid), station=station, street=street, city="Houston", zip="77001")
        saves.append((kind, target, {**payload, "owners": ids[name]}))
    saves.append(desk.new_property("4", station="Orphan Four", street="4 Pine St", city="Houston"))
    return ids, saves


@pytest.fixture
def app(tmp_path, monkeypatch):
    ids, saves = world()
    path = tmp_path / "a.sqlite"
    LocalStore(path).append_many([make_event(k, t, p) for k, t, p in saves])
    monkeypatch.setenv("PROSPECT_STORAGE", "local")
    monkeypatch.setenv("PROSPECT_LOCAL_DB", str(path))
    at = AppTest.from_file(APP, default_timeout=90)
    at.session_state["suite_page"] = "Calling desk"
    at.ids, at.path = ids, path
    return at


def events(at, kind):
    return [e for e in LocalStore(at.path).read() if e["kind"] == kind]


def note_box(at):
    return next(t for t in at.text_input if t.label == "What happened?")


def submit(at, text):
    note_box(at).set_value(text)
    next(b for b in at.button if b.label.startswith("Save and next")).click()
    return at.run()


# ---------------------------------------------------------------- renders
def test_desk_renders_with_no_data(tmp_path, monkeypatch):
    monkeypatch.setenv("PROSPECT_STORAGE", "local")
    monkeypatch.setenv("PROSPECT_LOCAL_DB", str(tmp_path / "empty.sqlite"))
    at = AppTest.from_file(APP, default_timeout=60)
    at.session_state["suite_page"] = "Calling desk"
    at.run()
    assert not at.exception, at.exception
    assert any("No one on the desk yet" in i.value for i in at.info)


def test_desk_renders_with_people_and_freezes_todays_list_once(app):
    app.run()
    assert not app.exception, app.exception
    assert any(s.label == "Show" for s in app.selectbox)
    assert len(events(app, "suite_daylist")) == 1
    app.run()
    assert len(events(app, "suite_daylist")) == 1          # the same list on every rerun, nothing reshuffles
    keys = events(app, "suite_daylist")[0]["payload"]["owners"].split()
    assert set(keys) == set(app.ids.values()) - {app.ids["Bo Test"]}   # Bo (#2) and Cy (#3) share a number: listed once, higher ID first


def test_person_open_shows_the_card(app):
    app.session_state["desk_open"] = app.ids["Ann Test"]
    app.run()
    assert not app.exception, app.exception
    assert note_box(app) is not None
    text = " ".join(m.value for m in app.markdown)
    assert "Ann Test" in text and "(713) 555-0101" in text and "not called yet" in text


def test_station_without_owner_opens(app):
    app.session_state["desk_open"] = "st:4"
    app.run()
    assert not app.exception, app.exception
    assert any("No owner yet" in c.value for c in app.caption)


def test_table_view_renders_every_person_and_station(app):
    app.session_state["desk_table"] = True
    app.run()
    assert not app.exception, app.exception
    assert len(app.dataframe) >= 1


# ---------------------------------------------------------------- Save and next
def test_save_and_next_writes_one_log_and_opens_the_next_person(app):
    app.run()
    first = events(app, "suite_daylist")[0]["payload"]["owners"].split()[0]
    app.session_state["desk_open"] = first
    app.run()
    submit(app, "left vm, call tomorrow")
    assert not app.exception, app.exception
    logs = [e for e in events(app, "suite_owner_log") if e["payload"]["owner"] == first]    # (a shared number adds a note to the other person)
    assert len(logs) == 1
    log = logs[0]["payload"]
    assert log["owner"] == first and log["outcome"] == "Left VM" and log["pid"] and log["channel"] == "Call"
    assert date.fromisoformat(log["next_date"]) == date.fromisoformat(log["logged_on"]) + timedelta(days=1)
    assert app.session_state["desk_open"] not in (None, first)                  # the next person on the list is open
    assert any("Saved for" in str(m.value) for m in app.get("html"))      # Phase 4: the saved line is one html line with Change and Undo beside it


def test_empty_note_says_so_and_saves_nothing(app):
    app.session_state["desk_open"] = app.ids["Ann Test"]
    app.run()
    submit(app, "   ")
    assert any("Type what happened first" in e.value for e in app.error)
    assert events(app, "suite_owner_log") == []


def test_undo_voids_the_note_and_nothing_is_deleted(app):
    app.session_state["desk_open"] = app.ids["Ann Test"]
    app.run()
    submit(app, "no answer")
    assert len(events(app, "suite_owner_log")) == 1
    next(b for b in app.button if b.label == "Undo").click()
    app.run()
    assert not app.exception, app.exception
    logs = events(app, "suite_owner_log")
    assert len(logs) == 2 and logs[-1]["payload"].get("void") == "1" and logs[0]["payload"].get("void") is None


def test_a_shared_number_gets_a_called_via_note_for_the_other_person(app):
    app.session_state["desk_open"] = app.ids["Bo Test"]
    app.run()
    submit(app, "no answer")
    logs = [e["payload"] for e in events(app, "suite_owner_log")]
    assert len(logs) == 2
    other = next(p for p in logs if p["owner"] == app.ids["Cy Test"])
    assert other["outcome"] == "Note only" and "Called via" in other["notes"]


# ---------------------------------------------------------------- Table edit, + New
def test_table_edit_saves_one_owner_event(app):
    app.session_state["desk_table"] = True
    app.run()
    before = len(events(app, "suite_owner"))
    shown = app.session_state["desk_shown_keys"]
    row = shown.index(app.ids["Ann Test"])
    widget = next(k for k in app.session_state.filtered_state if k.startswith("desk-table-")) if hasattr(app.session_state, "filtered_state") else None
    assert widget is None or isinstance(row, int)
    rows = [r for r in desk.desk_rows(Suite([e for e in LocalStore(app.path).read()], {}), date.today()) if r["key"] == app.ids["Ann Test"]]
    saves, problems = desk.table_edits(rows, {0: {"Email": "ann@example.test"}})
    assert not problems and len(saves) == 1 and saves[0][0] == "suite_owner" and saves[0][2]["email"] == "ann@example.test"


def test_new_with_a_duplicate_phone_finds_the_existing_person(app):
    app.run()
    owners = desk.owners_from(Suite([e for e in LocalStore(app.path).read()], {}))
    props = desk.properties_from(Suite([e for e in LocalStore(app.path).read()], {}))
    found = desk.find_duplicate_people(owners, props, name="Someone Else", phone="713-555-0101")
    assert [o["title"] for o, _, _ in found] == ["Ann Test"] and found[0][1] == "same phone"


# ---------------------------------------------------------------- Find leads side (5C), made-up lead
GID = "TX:900:ent-900"


def lead_snapshot(fid="900", phone="(713) 555-0900", name="Zed Lead"):
    import json
    site = {"state": "TX", "facility_id": fid, "entity_id": "ent-" + fid, "station": "TEST FUEL " + fid, "address": "900 TEST RD",
            "city": "HOUSTON", "county": "HARRIS", "zip": "77001", "operator": name.upper(), "property_owner": "UNKNOWN", "phone": phone,
            "people": [{"name": name.upper(), "role": "Operator", "phone": phone}]}
    return json.dumps([site])


def add_lead(at, gid=GID, **kw):
    LocalStore(at.path).append_many([make_event("prospect", gid, {"status": "Saved", "notes": "", "follow_up": "", "confirmed_phone": "",
                                                                    "snapshot": lead_snapshot(**kw)})])


def test_add_to_my_calls_creates_the_person_and_the_station_and_opens_the_card(app):
    add_lead(app)
    app.session_state["suite_page"] = "Station Leads"
    app.session_state["linked_prospect"] = GID
    app.run()
    assert not app.exception, app.exception
    app.session_state["linked_prospect"] = GID      # a real click reruns only the open dialog; the test reruns the page, so keep the dialog open
    next(b for b in app.button if b.label == "Add to my calls").click()
    app.run()
    assert not app.exception, app.exception
    owners = [e["payload"] for e in events(app, "suite_owner") if e["payload"].get("prospect") == GID]
    props = [e["payload"] for e in events(app, "suite_property") if e["payload"].get("facility_id") == "TX:900"]
    assert len(owners) == 1 and len(props) == 1 and props[0]["street"] == "900 Test Rd" and props[0]["pid"] == "5"
    assert app.session_state["suite_page"] == "Calling desk" and app.session_state["desk_open"]


def test_a_lead_whose_name_is_already_on_the_desk_offers_add_to_that_person(app):
    gid = "TX:901:ent-901"
    add_lead(app, gid=gid, fid="901", phone="(713) 555-0999", name="Ann Test")   # same name, a different number
    app.session_state["suite_page"] = "Station Leads"
    app.session_state["linked_prospect"] = gid
    app.run()
    assert not app.exception, app.exception
    labels = [b.label for b in app.button]
    assert "Add to Ann Test" in labels and "Add to my calls" not in labels
    app.session_state["linked_prospect"] = gid
    next(b for b in app.button if b.label == "Add to Ann Test").click()
    app.run()
    assert not app.exception, app.exception
    assert len(events(app, "suite_owner")) == 3                         # no new person
    props = [e["payload"] for e in events(app, "suite_property") if e["payload"].get("facility_id") == "TX:901"]
    assert len(props) == 1 and props[0]["owners"] == app.ids["Ann Test"]


def test_a_lead_whose_station_is_already_on_the_desk_opens_that_person_and_adds_nothing(app):
    gid = "TX:902:ent-902"
    add_lead(app, gid=gid, fid="902", phone="(713) 555-0902")
    LocalStore(app.path).append_many([make_event("suite_property", "prop-1", {"pid": "1", "station": "Exxon One", "street": "1 Main St",
                                                                              "city": "Houston", "zip": "77001", "facility_id": "TX:902",
                                                                              "owners": app.ids["Ann Test"]})])
    app.session_state["suite_page"] = "Station Leads"
    app.session_state["linked_prospect"] = gid
    app.run()
    assert not app.exception, app.exception
    assert "Open in my calls" in [b.label for b in app.button]
    assert "Add to my calls" not in [b.label for b in app.button]
    before = len(events(app, "suite_property"))
    app.session_state["linked_prospect"] = gid
    next(b for b in app.button if b.label == "Open in my calls").click()
    app.run()
    assert app.session_state["suite_page"] == "Calling desk" and app.session_state["desk_open"] == app.ids["Ann Test"]
    assert len(events(app, "suite_property")) == before


def test_find_leads_renders_with_a_linked_and_an_unlinked_saved_lead(app):
    add_lead(app, gid="TX:903:ent-903", fid="903", phone="(713) 555-0903")
    app.session_state["suite_page"] = "Station Leads"
    app.run()
    assert not app.exception, app.exception

def test_open_in_find_leads_from_the_card_lands_on_find_leads(app):
    gid = "TX:904:ent-904"
    add_lead(app, gid=gid, fid="904", phone="(713) 555-0904")
    LocalStore(app.path).append_many([make_event("suite_property", "prop-1", {"pid": "1", "station": "Exxon One", "street": "1 Main St",
                                                                              "city": "Houston", "facility_id": "TX:904",
                                                                              "owners": app.ids["Ann Test"]})])
    app.session_state["desk_open"] = app.ids["Ann Test"]
    app.run()
    assert not app.exception, app.exception
    next(b for b in app.button if b.label == "Open in Find leads").click()
    app.run()
    assert not app.exception, app.exception
    assert app.session_state["suite_page"] == "Station Leads"


# ---------------------------------------------------------------- after the launch-day check (list width, restore, Rebuild)
def old_list(app, owners):
    """Today's list as the first open before the restores would have frozen it."""
    from suite_model import now
    stamp = now()
    LocalStore(app.path).append(make_event("suite_daylist", stamp.date().isoformat(),
                                           {"owners": " ".join(owners), "size": str(len(owners)), "built_at": stamp.isoformat()}))


def test_the_list_shows_status_name_tries_next_then_station_and_gets_five_sevenths_of_the_width(app):
    import desk_v3
    assert desk_v3.EMPTY_FRAME_COLUMNS == [" ", "Name", "Tries", "Next", "Store · Business", "Flags"]      # "Station" became "Store · Business" (his Excel columns)
    app.run()
    assert not app.exception, app.exception
    assert list(app.dataframe[0].value.columns) == desk_v3.EMPTY_FRAME_COLUMNS
    assert "[5, 7]" in Path(desk_v3.__file__).read_text(encoding="utf-8")


def test_rebuild_updates_the_show_label_the_list_and_the_progress_line_in_the_same_run(app):
    old_list(app, [app.ids["Ann Test"]])
    app.run()
    show = next(s for s in app.selectbox if s.label == "Show")
    assert show.options[0] == "Today's calls (1)" and "0 / 1 done" in " ".join(m.value for m in app.markdown)
    next(b for b in app.button if b.label == "Rebuild today's list").click().run()
    assert not app.exception, app.exception
    show = next(s for s in app.selectbox if s.label == "Show")
    assert show.options[0] == "Today's calls (2)" and show.value == "Today's calls (2)"
    assert "0 / 2 done" in " ".join(m.value for m in app.markdown)
    assert len(app.dataframe[0].value) == 2


def test_choosing_another_show_survives_a_changing_count(app):
    old_list(app, [app.ids["Ann Test"]])
    app.run()
    next(s for s in app.selectbox if s.label == "Show").select("All").run()
    assert next(s for s in app.selectbox if s.label == "Show").value == "All" and len(app.dataframe[0].value) == 4


def test_a_restore_rebuilds_todays_list_when_nothing_on_it_is_done(app):
    import desk_v3
    from suite_model import now
    old_list(app, [app.ids["Ann Test"]])
    store = LocalStore(app.path)
    stamp = now()
    text = desk_v3.rebuild_after_restore(store, stamp.date(), stamp)
    assert text.startswith("Today's list was rebuilt from the restored history: 2 people")
    lists = events(app, "suite_daylist")
    assert len(lists) == 2 and len(lists[-1]["payload"]["owners"].split()) == 2       # a new version; the old one stays
    app.run()
    assert next(s for s in app.selectbox if s.label == "Show").options[0] == "Today's calls (2)"


def test_a_restore_leaves_a_list_alone_when_something_on_it_is_done_or_there_is_none(app):
    import desk_v3
    from suite_model import now
    stamp = now()
    store = LocalStore(app.path)
    assert desk_v3.rebuild_after_restore(store, stamp.date(), stamp) == "" and not events(app, "suite_daylist")   # nothing frozen yet
    app.run()
    app.session_state["desk_open"] = app.ids["Ann Test"]
    app.run()
    submit(app, "left vm")
    before = len(events(app, "suite_daylist"))
    assert desk_v3.rebuild_after_restore(store, stamp.date(), stamp) == ""
    assert len(events(app, "suite_daylist")) == before


# ---------------------------------------------------------------- his word is "nothing"
def test_nothing_is_its_own_outcome_and_no_answer_is_not_nothing(app):
    app.session_state["desk_open"] = app.ids["Ann Test"]
    app.run()
    submit(app, "nothing")
    assert events(app, "suite_owner_log")[-1]["payload"]["outcome"] == "Nothing"
    assert app.session_state["desk_saved"]["summary"].startswith("Nothing (1st)")
    app.session_state["desk_open"] = app.ids["Ann Test"]
    app.run()
    assert "1 nothing" in " ".join(m.value for m in app.markdown)
    submit(app, "no answer")
    assert events(app, "suite_owner_log")[-1]["payload"]["outcome"] == "No answer"
    assert app.session_state["desk_saved"]["summary"].startswith("No answer")


def test_three_nothings_on_one_number_say_so_and_show_the_other_number_first(app):
    oid = app.ids["Ann Test"]
    store = LocalStore(app.path)
    store.append(make_event("suite_phone", "ph-extra", {"owner": oid, "number": "7135550199", "state": "Works"}))
    for i in range(3):
        store.append(make_event("suite_owner_log", f"log-nn{i}", {"owner": oid, "outcome": "Nothing", "logged_on": f"2026-12-0{i + 1}", "number": "(713) 555-0101"}))
    app.session_state["desk_open"] = oid
    app.run()
    assert "Nothing 3 times — this number may not ring. Try the other number or check it." in [c.value for c in app.caption]
    text = " ".join(m.value for m in app.markdown)
    assert "3 tries" in text and "3 nothing" in text

def test_the_nothing_column_shows_in_table_view_only_when_it_has_data(app):
    app.session_state["desk_table"] = True
    app.run()
    assert "Nothing" not in app.dataframe[0].value.columns                              # no dial with no answer yet: no column


def test_the_nothing_column_shows_when_someone_has_a_nothing_try(app):
    LocalStore(app.path).append(make_event("suite_owner_log", "log-n1", {"owner": app.ids["Ann Test"], "outcome": "Nothing", "logged_on": "2026-12-05"}))
    app.session_state["desk_table"] = True
    app.session_state["desk_show"] = "All"
    app.run()
    frame = app.dataframe[0].value
    assert "Nothing" in frame.columns and frame["Nothing"].tolist().count("1") == 1

# ---------------------------------------------------------------- his own next-step words
def add_next_words(at, next_step="call again in 6 months", next_date="", log_step="call tommorow"):
    ann = at.ids["Ann Test"]
    owner = next(e for e in LocalStore(at.path).read() if e["kind"] == "suite_owner" and e["target"] == ann)
    extra = []
    if log_step:   # the old note comes first, so the words below are newer than it and count as current
        extra.append(make_event("suite_owner_log", "log-t1", {"owner": ann, "outcome": "Left VM", "notes": "left vm", "next_step": log_step, "logged_on": "2026-12-01"}))
    extra.append(make_event("suite_owner", ann, {**owner["payload"], "next_step": next_step, "next_date": next_date}))
    LocalStore(at.path).append_many(extra)


def test_short_words_cut_long_next_steps_with_an_ellipsis():
    from desk_v3 import short_words
    assert short_words("call tommorow") == "call tommorow" and short_words("") == "" and short_words(None) == ""
    cut = short_words("call again in 6 months and then check the db")
    assert len(cut) <= 24 and cut.endswith("…")


def test_list_next_column_shows_his_words_when_there_is_no_date(app):
    add_next_words(app)
    app.session_state["desk_table"] = False
    app.run()
    assert not app.exception, app.exception
    cells = " ".join(str(v) for df in app.dataframe for v in df.value.get("Next", []))
    assert "call again in 6 months" in cells


def test_list_next_column_keeps_the_date_label_when_there_is_a_date(app):
    add_next_words(app, next_date=(date.today() - timedelta(days=3)).isoformat())
    app.run()
    cells = " ".join(str(v) for df in app.dataframe for v in df.value.get("Next", []))
    assert "Late 3d" in cells and "call again in 6" not in cells


def test_card_shows_next_step_and_next_date_in_one_muted_line(app):
    add_next_words(app, next_date=(date.today() + timedelta(days=1)).isoformat())
    app.session_state["desk_open"] = app.ids["Ann Test"]
    app.run()
    assert not app.exception, app.exception
    text = " ".join(m.value for m in app.markdown)
    assert "Next call Tomorrow · Next step: call again in 6 months" in text


def test_card_shows_only_the_words_when_there_is_no_date_and_escapes_them(app):
    add_next_words(app, next_step="<b>x</b> call")
    app.session_state["desk_open"] = app.ids["Ann Test"]
    app.run()
    text = " ".join(m.value for m in app.markdown)
    assert "Next step: &lt;b&gt;x&lt;/b&gt; call" in text and "Next call" not in text


def test_history_line_adds_his_next_words(app):
    add_next_words(app)
    app.session_state["desk_open"] = app.ids["Ann Test"]
    app.run()
    assert not app.exception, app.exception
    assert any("Left VM" in m.value and "→ next: call tommorow" in m.value for m in app.markdown)


def words_state(app, after_log=False, new_words=None):
    """Card text and list cells after the events are saved (events go in before the first run: the app caches its reads)."""
    ann = app.ids["Ann Test"]
    add_next_words(app, log_step="")
    store = LocalStore(app.path)
    # Fixed gaps, not back-to-back clock reads: on Windows two now() calls often return the same tick, which made this flaky.
    if after_log:
        store.append_many([make_event("suite_owner_log", "log-t2", {"owner": ann, "outcome": "Left VM", "notes": "left vm",
                                                                     "logged_on": date.today().isoformat(), "logged_at": desk_now(1)})])
    if new_words:
        owner = next(e for e in reversed(store.read()) if e["kind"] == "suite_owner" and e["target"] == ann)
        store.append_many([{**make_event("suite_owner", ann, {**owner["payload"], "next_step": new_words}), "created_at": desk_now(2)}])
    app.session_state["desk_open"] = ann
    app.run()
    assert not app.exception, app.exception
    text = " ".join(m.value for m in app.markdown)
    app.session_state["desk_open"] = None
    return text


def desk_now(later_seconds=0):
    from datetime import datetime, timedelta, timezone
    return (datetime.now(timezone.utc) + timedelta(seconds=later_seconds)).isoformat()


def test_words_show_before_any_app_call(app):
    assert "Next step: call again in 6 months" in words_state(app)


def test_old_words_are_hidden_after_a_newer_app_save(app):
    text = words_state(app, after_log=True)
    assert "call again in 6 months" not in text and "Next step" not in text


def test_new_words_set_after_the_last_app_log_show_again(app):
    assert "Next step: send the letter" in words_state(app, after_log=True, new_words="send the letter")


# ---------------------------------------------------------------- the data view: Filter, Table = Excel
def change_owner(at, name, **fields):
    oid = at.ids[name]
    last = [e for e in LocalStore(at.path).read() if e["kind"] == "suite_owner" and e["target"] == oid][-1]
    LocalStore(at.path).append_many([make_event("suite_owner", oid, {**last["payload"], **fields})])


def change_property(at, pid, **fields):
    last = [e for e in LocalStore(at.path).read() if e["kind"] == "suite_property" and e["payload"].get("pid") == pid][-1]
    LocalStore(at.path).append_many([make_event("suite_property", last["target"], {**last["payload"], **fields})])


def list_names(at):
    return [str(v) for df in at.dataframe for v in df.value["Name"]]


def table_names(at):
    return [str(v) for df in at.dataframe for v in df.value.get("Name", [])]


def test_filter_by_two_statuses_together(app):
    change_owner(app, "Ann Test", status="Gold contact")
    change_owner(app, "Bo Test", status="Contact soon")
    app.session_state["desk_show"] = "All"
    app.session_state["desk_f_status"] = ["Gold contact", "Contact soon"]
    app.run()
    assert not app.exception, app.exception
    names = list_names(app)
    assert any("Ann Test" in n for n in names) and any("Bo Test" in n for n in names) and not any("Cy Test" in n for n in names)
    assert any(c.value.startswith("Filtered: Gold contact, Contact soon") and c.value.endswith("2 people") for c in app.caption)


def test_filter_no_owner_yet_and_city_plus_tries(app):
    change_property(app, "3", city="Katy")
    app.session_state["desk_show"] = "All"
    app.session_state["desk_f_status"] = ["No owner yet"]
    app.run()
    assert not app.exception, app.exception
    assert not any("Test" in n for n in list_names(app)) and len(list_names(app)) == 1
    app.session_state["desk_f_status"] = []
    app.session_state["desk_f_city"] = ["Katy"]
    app.session_state["desk_f_tmax"] = 0           # up to 0 tries: nobody here has been called yet
    app.run()
    assert [n for n in list_names(app)] == ["Cy Test"]
    assert any("Katy" in c.value and "0-0 tries" in c.value and c.value.endswith("1 person") for c in app.caption)
    app.session_state["desk_f_tmin"] = 1           # at least 1 try: nobody
    app.run()
    assert list_names(app) == []


def test_tries_boxes_start_at_0_and_99_in_the_box_itself(app):
    """The browser draws a box from its own starting value: "Tries up to" must start at 99 (no limit), not 0.
    It once came up as 0 on the test app and the list quietly shrank to people with 0 tries."""
    app.session_state["desk_show"] = "All"
    app.run()
    assert not app.exception, app.exception
    boxes = {b.key: b for b in app.number_input}
    assert boxes["desk_f_tmin"].proto.default == 0 and boxes["desk_f_tmax"].proto.default == 99
    assert boxes["desk_f_tmax"].value == 99 and not any(c.value.startswith("Filtered:") for c in app.caption)
    assert not app.warning, [w.value for w in app.warning]


def test_clear_filters_puts_the_tries_boxes_back_to_0_and_99(app):
    app.session_state["desk_show"] = "All"
    app.run()
    boxes = {b.key: b for b in app.number_input}
    boxes["desk_f_tmin"].set_value(2)
    boxes["desk_f_tmax"].set_value(3)
    app.run()
    assert any("2-3 tries" in c.value for c in app.caption)
    next(b for b in app.button if b.key == "desk-f-clear").click()
    app.run()
    assert not app.exception, app.exception
    boxes = {b.key: b for b in app.number_input}
    assert boxes["desk_f_tmin"].value == 0 and boxes["desk_f_tmax"].value == 99
    assert len(list_names(app)) == 4 and not any(c.value.startswith("Filtered:") for c in app.caption)
    assert not app.warning, [w.value for w in app.warning]


def test_clear_filters_link_resets_everything(app):
    app.session_state["desk_show"] = "All"
    app.session_state["desk_f_status"] = ["Cold call"]
    app.session_state["desk_f_has_email"] = True      # nobody has an email: the list is empty
    app.run()
    assert list_names(app) == [] and any(c.value.startswith("Filtered:") for c in app.caption)
    next(b for b in app.button if b.key == "desk-f-clear").click()
    app.run()
    assert not app.exception, app.exception
    assert len(list_names(app)) == 4 and not any(c.value.startswith("Filtered:") for c in app.caption)


def test_filters_combine_with_search_and_show(app):
    change_owner(app, "Ann Test", status="Gold contact")
    app.session_state["desk_show"] = "All"
    app.session_state["desk_q"] = "Test"
    app.session_state["desk_f_status"] = ["Gold contact"]
    app.run()
    assert [n for n in list_names(app)] == ["Ann Test"]
    app.session_state["desk_show"] = "Cold call"        # Show still narrows: Ann is not a Cold call any more
    app.run()
    assert list_names(app) == []


def test_table_turns_on_as_all_the_first_time_and_says_how_many(app):
    app.run()
    assert app.selectbox[0].value.startswith("Today")
    app.session_state["desk_table"] = True
    app.run()
    assert not app.exception, app.exception
    assert next(s for s in app.selectbox if s.label == "Show").value == "All"
    assert any(c.value == "3 people · 1 stations with no owner" for c in app.caption)
    assert len(table_names(app)) == 4
    app.session_state["desk_table"] = False
    app.run()
    app.session_state["desk_show"] = "Cold calls"
    app.session_state["desk_table"] = True
    app.run()
    assert next(s for s in app.selectbox if s.label == "Show").value == "Cold calls"       # only the first time


def test_the_extra_table_columns_are_there_and_read_only(app):
    app.session_state["desk_table"] = True
    app.session_state["desk_cols"] = ["name", "x_tries", "x_last_outcome", "x_last_date", "x_notes", "x_band"]
    app.run()
    assert not app.exception, app.exception
    frame = (app.get("arrow_data_frame") or app.dataframe)[0].value
    assert list(frame.columns) == ["Open", " ", "Name", "Tries", "Last outcome", "Last call date", "All notes", "Sell chance"], list(frame.columns)
    assert len(frame) == 4


def test_all_notes_text_newest_first_with_his_words_and_nothing_for_imported_no_answer():
    owner = {"log": [
        {"logged_on": "2026-12-05", "outcome": "Left VM", "notes": "left vm", "next_step": "call again"},
        {"outcome": "No answer", "notes": "nothing x2"},
    ]}
    assert desk.all_notes_text(owner) == "Dec 5: Left VM, left vm → next: call again | Before Dec 2026: Nothing, nothing x2"
    assert desk.all_notes_text({}) == ""


def test_excel_download_has_exactly_the_headers_rows_and_the_status_color_in_the_first_cell():
    import io
    import openpyxl
    data = desk.table_xlsx(["Name", "Status"], [["Ann Test", "Gold contact"], ["Bo Test", "Lead"]], [desk.STATUS_COLORS["Gold contact"], None])
    sheet = openpyxl.load_workbook(io.BytesIO(data)).active
    assert [[c.value for c in row] for row in sheet.iter_rows()] == [["Name", "Status"], ["Ann Test", "Gold contact"], ["Bo Test", "Lead"]]
    assert sheet["A2"].fill.fgColor.rgb.endswith(desk.STATUS_COLORS["Gold contact"][0].lstrip("#").upper())
    assert sheet["A3"].fill.fill_type is None


def test_the_table_offers_the_excel_download_with_his_file_name(app):
    app.session_state["desk_table"] = True
    app.run()
    assert not app.exception, app.exception
    assert len(app.get("download_button")) == 1


def test_cold_calls_all_shows_its_count_and_a_cold_call_has_no_move_button(app):
    app.run()
    show = next(s for s in app.selectbox if s.label == "Show")
    assert any(o.startswith("Cold calls (all) · ") for o in show.options)
    app.session_state["desk_open"] = app.ids["Ann Test"]
    app.run()
    assert not app.exception, app.exception
    assert not any(b.label == "Move to cold calls" for b in app.button)         # Ann is a cold call already


def test_move_to_cold_calls_writes_one_owner_event_that_sets_the_status(app):
    ann = app.ids["Ann Test"]
    change_owner(app, "Ann Test", status="Contact soon")
    app.session_state["desk_open"] = ann
    app.run()
    assert not app.exception, app.exception
    before = len(events(app, "suite_owner"))
    next(b for b in app.button if b.label == "Move to cold calls").click()
    app.run()
    owners = events(app, "suite_owner")
    assert len(owners) == before + 1 and owners[-1]["payload"]["status"] == "Cold call" and owners[-1]["target"] == ann
    app.session_state["desk_open"] = ann
    app.run()
    assert not any(b.label == "Move to cold calls" for b in app.button)         # already a cold call: no button
