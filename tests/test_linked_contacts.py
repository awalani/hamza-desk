"""Someone already contacted is never a cold call (owner decision 2026-12-06). Made-up people only."""
import call_lists as cl
import owner_desk as desk
from test_call_lists import PREFS, TODAY, World


def group_map(w, extra=()):
    rows = desk.desk_rows(w.suite(extra), TODAY)
    groups = cl.classify_all(rows, TODAY, PREFS)
    return {r["name"]: (groups[r["key"]], r["linked_why"]) for r in rows}


def talked(w, name="talked", pid=1, **kw):
    return w.person(name, pid, base={"tries": 2, "reached": 1}, **kw)


def email_of(oid, title, email, status="Cold call"):
    return ("suite_owner", oid, {"title": title, "status": status, "vm_count": "0", "email": email})


def test_a_status_colour_of_gold_or_contact_soon_is_a_talk():
    w = World()
    w.person("gold", 1, status="Gold contact")
    w.person("soon", 2, status="Contact soon")
    got = group_map(w)
    assert got["gold"] == ("Reached, no date", "Colour says talked") and got["soon"] == ("Reached, no date", "Colour says talked")


def test_a_shared_working_number_with_a_contacted_card_is_a_talk():
    w = World()
    talked(w, phone="(713) 555-0100")
    w.person("twin", 2, phone="(713) 555-0100")
    group, why = group_map(w)["twin"]
    assert group == "Reached, no date" and why.startswith("Talked on another card (#1 talked")


def test_a_shared_email_with_a_contacted_card_is_a_talk_and_the_match_ignores_case():
    w = World()
    talked(w)
    w.person("twin", 2)
    extra = [email_of("own-talked", "talked", "Same@Example.test", "Contact soon"), email_of("own-twin", "twin", "same@example.TEST")]
    assert group_map(w, extra)["twin"][0] == "Reached, no date"


def test_the_same_station_needs_two_name_words_in_common():
    w = World()
    talked(w, "Alex-Rivera-Sr", 1)
    w.person("Alex-Rivera-Jr", 2)
    w.person("Alex-Other", 3)
    share = [("suite_property", "prop-1", {"pid": "1", "station": "S", "street": "1 Test St", "owners": "own-Alex-Rivera-Sr own-Alex-Rivera-Jr own-Alex-Other"})]
    got = group_map(w, share)
    assert got["Alex-Rivera-Jr"][0] == "Reached, no date"            # alex + rivera
    assert got["Alex-Other"][0] == "Cold call"                        # only one word in common


def test_a_yellow_never_reached_person_stays_a_cold_call():
    w = World()
    w.person("yellow", 1, status="Might be institutional")
    assert group_map(w)["yellow"] == ("Cold call", "")


def test_a_shared_number_with_a_card_that_was_not_contacted_changes_nothing():
    w = World()
    w.person("a", 1, phone="(713) 555-0100", base={"tries": 3, "vm": 3})
    w.person("b", 2, phone="(713) 555-0100")
    got = group_map(w)
    assert got["a"] == ("Cold call", "") and got["b"] == ("Cold call", "")


def test_two_never_reached_cards_with_the_same_email_stay_cold():
    w = World()
    w.person("a", 1)
    w.person("b", 2)
    extra = [email_of("own-a", "a", "x@example.test"), email_of("own-b", "b", "x@example.test")]
    got = group_map(w, extra)
    assert got["a"][0] == "Cold call" and got["b"][0] == "Cold call"


def test_do_not_call_and_wrong_number_checks_still_come_first():
    w = World()
    talked(w, phone="(713) 555-0100")
    w.person("dnc", 2, phone="(713) 555-0100", status="Don't call again")
    w.person("nophone", 3, phone=None, status="Gold contact")
    got = group_map(w)
    assert got["dnc"][0] == "Do not call" and got["nophone"][0] == "Wrong number"


def test_the_flag_shows_on_the_row_and_the_person_leaves_the_cold_calls_list():
    w = World()
    talked(w, phone="(713) 555-0100")
    w.person("twin", 2, phone="(713) 555-0100")
    rows = {r["name"]: r for r in desk.desk_rows(w.suite(), TODAY)}
    assert any(f.startswith("Talked on another card") for f in cl.row_flags(rows["twin"]))
    assert "twin" not in [r["name"] for r in cl.show_rows(list(rows.values()), "Cold calls", TODAY, PREFS)]
    assert dict((r["name"], why) for r, why in cl.cold_all(list(rows.values()), TODAY, PREFS))["twin"] == "Reached: change status?"