"""Names, Business, Store, his order, placeholders and the Link to... picker. Made-up people only; reading never changes stored data."""
import copy
from datetime import date

import call_lists as cl
import owner_desk as desk
from storage import make_event
from suite_model import Suite

TODAY = date(2026, 12, 8)
PREFS = dict(cl.DEFAULT_PREFS)


def owner(oid, title, station, row_phone=None, role="", email=""):
    card = {"title": title, "status": "Cold call", "vm_count": "0", "source": "Excel workbook", "station": station, "role": role,
            "source_ref": f"Contact Info row {oid.replace('xl-c', '')}"}
    if email:
        card["email"] = email
    saves = [("suite_owner", oid, card)]
    if row_phone:
        saves.append(("suite_phone", f"{oid}:xl-p1", {"owner": oid, "number": row_phone, "state": "Works"}))
    return saves


def world():
    saves = []
    saves += owner("xl-c10", "Alpha Fuel LLC, Pat Example,", "Exxon/TallBoysLLC", "(713) 555-0010")
    saves += owner("xl-c3", "Zed Plain", "Store,ELEGANT INC", "(713) 555-0003")
    saves += owner("xl-c20", "Corner Two", "Corner Two", "(713) 555-0020")                    # no Contact Name in Excel: the importer used the station
    saves += owner("xl-c30", "No name (Excel row 30)", "", None, role="Owner")                # only an ID and a role
    saves += owner("xl-c40", "Rae Stone", "Shell Nine", "(713) 555-0040")
    saves += owner("xl-c41", "Sam Other", "Shell Nine", "(713) 555-0041")
    saves += [("suite_owner", "xl-u9", {"title": "Needs linking: Shell Nine", "status": "Cold call", "vm_count": "0", "source": "Excel workbook",
                                         "station": "Shell Nine", "source_ref": "Contact Info row 200"}),
              ("suite_owner_log", "xl-u9:xl-n1", {"owner": "xl-u9", "outcome": "Note only", "notes": "first note"}),
              ("suite_owner_log", "xl-u9:xl-n2", {"owner": "xl-u9", "outcome": "Left VM", "notes": "second note", "next_step": "call again"})]
    for pid, station, owners in (("10", "Exxon One", "xl-c10"), ("3", "Citgo Three", "xl-c3"), ("20", "Corner Two", "xl-c20"),
                                 ("30", "Mobil Thirty", "xl-c30"), ("9", "Shell Nine", "xl-c40 xl-c41"), ("7", "Texaco Seven", ""), ("5", "Valero Five", "")):
        saves.append(("suite_property", f"prop-{pid}", {"pid": pid, "station": station, "street": f"{pid} Test St", "city": "Houston", "owners": owners}))
    return saves


def suite_of(extra=()):
    return Suite([make_event(k, t, p) for k, t, p in [*world(), *extra]], {})


def rows_by_key(extra=()):
    return {r["key"]: r for r in desk.desk_rows(suite_of(extra), TODAY)}


def test_rows_follow_his_contact_info_order_then_unlinked_then_app_cards_then_stations_by_property_id():
    extra = [("suite_owner", "own-app", {"title": "Aaa App Person", "status": "Cold call", "vm_count": "0"})]
    keys = [r["key"] for r in desk.desk_rows(suite_of(extra), TODAY)]
    assert keys == ["xl-c3", "xl-c10", "xl-c20", "xl-c40", "xl-c41", "xl-u9", "own-app", "st:5", "st:7", "st:30"]       # not alphabetical


def test_business_store_and_name_are_split_for_display_and_his_text_is_kept():
    rows = rows_by_key()
    a = rows["xl-c10"]
    assert (a["name"], a["business"], a["store"]) == ("Pat Example", "Alpha Fuel LLC · TallBoysLLC", "Exxon")
    assert a["name_raw"] == "Alpha Fuel LLC, Pat Example," and a["station_raw"] == "Exxon/TallBoysLLC"
    b = rows["xl-c3"]
    assert (b["name"], b["business"], b["store"]) == ("Zed Plain", "ELEGANT INC", "Citgo Three")     # empty store: the Property Information name
    assert rows["xl-c40"]["store"] == "Shell Nine" and rows["xl-c40"]["business"] == ""


def test_a_card_with_no_contact_name_says_so_and_still_has_a_store():
    r = rows_by_key()["xl-c20"]
    assert r["name"] == "Owner (no name in Excel)" and r["no_name"] and r["store"] == "Corner Two"


def test_a_row_with_only_an_id_and_a_role_is_not_a_person_and_shows_only_under_no_owner_yet():
    rows = list(desk.desk_rows(suite_of(), TODAY).__iter__())
    ph = [r for r in rows if r.get("placeholder")]
    assert [r["pids"] for r in ph] == [["30"]] and ph[0]["name"] == "No contact yet" and ph[0]["store"] == "Mobil Thirty" and not ph[0]["owner_id"]
    assert not any(r["key"] == "xl-c30" for r in rows)
    for show in ("All", "Cold calls", cl.COLD_ALL, "Cold call", "Follow-ups", "Resting", "Needs research (Check DB)"):
        assert not any(r.get("placeholder") for r in cl.show_rows(rows, show, TODAY, PREFS)), show
    assert any(r.get("placeholder") for r in cl.show_rows(rows, "No owner yet", TODAY, PREFS))
    groups = cl.classify_all(rows, TODAY, PREFS)
    assert groups[ph[0]["key"]] == "No owner yet"


def test_reading_never_changes_stored_data():
    suite = suite_of()
    before = copy.deepcopy({k: dict(v) for k, v in suite.records.items()})
    desk.desk_rows(suite, TODAY)
    assert {k: dict(v) for k, v in suite.records.items()} == before
    assert suite.by("owner")["xl-c10"]["title"] == "Alpha Fuel LLC, Pat Example," and suite.by("owner")["xl-c10"]["station"] == "Exxon/TallBoysLLC"


def test_an_unlinked_note_card_is_named_and_offers_the_contacts_on_its_property_and_station():
    rows = list(desk.desk_rows(suite_of(), TODAY))
    u = next(r for r in rows if r["key"] == "xl-u9")
    assert u["name"] == "Note not linked yet" and u["store"] == "Shell Nine" and u["unlinked_pid"] == "9"
    assert sorted(r["key"] for r in desk.link_choices(u, rows)) == ["xl-c40", "xl-c41"]


def test_link_to_writes_one_event_per_note_and_undo_puts_them_back_nothing_deleted():
    suite = suite_of()
    rows = list(desk.desk_rows(suite, TODAY))
    u = next(r for r in rows if r["key"] == "xl-u9")
    saves, restore = desk.link_note_saves(u["owner"], "xl-c40")
    assert len(saves) == 2 and all(k == "suite_owner_log" and p["owner"] == "xl-c40" for k, _, p in saves)
    assert [t for _, t, _ in saves] == ["xl-u9:xl-n1", "xl-u9:xl-n2"]            # same targets: the latest event wins, the old ones stay in history
    after = rows_by_key(saves)
    assert "xl-u9" not in after and len(after["xl-c40"]["owner"]["log"]) == 2
    back = rows_by_key([*saves, *restore])
    assert len(back["xl-u9"]["owner"]["log"]) == 2 and not back["xl-c40"]["owner"]["log"]


def test_the_table_columns_are_in_his_excel_order_and_his_own_text_is_off_by_default():
    keys = [k for k, *_ in desk.FIELD_CATALOGUE]
    assert keys[:9] == ["pid", "name", "business", "store", "role", "phone", "phone2", "email", "address"]
    assert keys[9:12] == ["city", "state", "zip"] and keys.index("status") < keys.index("last_call") < keys.index("next_date") < keys.index("source") < keys.index("assigned")
    assert set(desk.ORIGINAL_COLUMNS) <= set(keys)
