"""BLUEPRINT_V3.md 5B.2-5B.3: every signal, the band edges, the reasons. Made-up people only."""
from datetime import date

import pytest

import research as rs
import sell_chance as sc
import tries as dials

TODAY = date(2026, 12, 6)


def row(status="Lead", tries=1, reached=False, notes=(), phones=("(713) 555-0100",), address="", stations=(), key="own-x"):
    """A minimal desk row. notes: [(text, logged_on or '')], newest first."""
    log = [{"notes": text, "logged_on": day, "outcome": "Talked"} for text, day in notes]
    owner = {"id": key, "log": log, "phones": [{"number": n, "state": "Works"} for n in phones]}
    info = dials.tries_of({"log": []}, {"tries": tries, "reached": 1 if reached else 0})
    return {"key": key, "status": status, "tries": info, "owner": owner, "address": address, "stations": list(stations)}


def facts(**kw):
    return {"source": "Texas tank records (TCEQ)", **kw}


def score(r=None, f=None):
    return sc.score(r or row(), f or {}, TODAY)


def keys(result):
    return {x["key"] for x in result["reasons"]}


def points(result, key):
    return next(x["points"] for x in result["reasons"] if x["key"] == key)


# ---------------------------------------------------------------- bands
@pytest.mark.parametrize("value,band", [(-50, "Low"), (0, "Low"), (14, "Low"), (15, "Medium"), (34, "Medium"), (35, "High"), (90, "High")])
def test_band_edges(value, band):
    assert sc.band_of(value) == band


def test_real_scores_land_on_both_edges():
    unanswered = dict(tries=4)                                                    # 4 tries never reached = -2
    low = score(row(**unanswered), facts(oldest_tank=2006, year_built=1979, year_improved=1979))   # 8 + 8 - 2 = 14
    assert (low["score"], low["band"]) == (14, "Low")
    mid = score(row(tries=1), facts(oldest_tank=1990))                            # 15
    assert (mid["score"], mid["band"]) == (15, "Medium")
    top_mid = score(row(status="Gold contact", **unanswered), facts(oldest_tank=2006, year_built=1979, year_improved=1979))   # 20+8+8-2
    assert (top_mid["score"], top_mid["band"]) == (34, "Medium")
    high = score(row(status="Gold contact", tries=1), facts(oldest_tank=1990))    # 20 + 15
    assert (high["score"], high["band"]) == (35, "High")


# ---------------------------------------------------------------- one test per signal, with the reason text
def test_gold():
    r = score(row(status="Gold contact", tries=1))
    assert points(r, "gold") == 20 and r["reasons"][0]["text"] == "You marked gold" and r["reasons"][0]["source"] == "Your status"
    assert "gold" not in keys(score(row(status="Lead", tries=1)))


def test_interest_words_and_the_reason_quotes_his_note_and_date():
    for word in sc.INTEREST:
        r = score(row(notes=[(f"he said {word} today", "2026-12-05")], tries=1))
        assert points(r, "interest") == 15, word
    r = score(row(notes=[("Said maybe next year, thanks", "2026-12-05")], tries=1))
    interest = next(x for x in r["reasons"] if x["key"] == "interest")
    assert "maybe" in interest["text"] and "(Dec 5)" in interest["text"] and interest["source"] == "Your note, Dec 5"
    assert "interest" not in keys(score(row(notes=[("call at noon", "2026-12-05")], tries=1)))
    assert "interest" not in keys(score(row(notes=[("a valuable lesson", "2026-12-05")], tries=1)))      # whole words only


def test_interest_counts_once_and_imported_notes_say_before_dec_2026():
    r = score(row(notes=[("maybe", "2026-12-05"), ("value?", ""), ("price", "")], tries=1))
    assert [x["key"] for x in r["reasons"]].count("interest") == 1
    r = score(row(notes=[("how much is it worth", "")], tries=1))
    assert "before Dec 2026" in next(x for x in r["reasons"] if x["key"] == "interest")["text"]


def test_refusal_is_minus_30_rests_six_months_and_is_not_also_interest():
    r = score(row(notes=[("not interested, maybe later", "2026-11-02")], tries=1))
    assert points(r, "refusal") == -30 and "interest" not in keys(r)
    assert r["rest_until"] == date(2027, 5, 2) and "Nov 2" in next(x for x in r["reasons"] if x["key"] == "refusal")["text"]
    for phrase in sc.REFUSAL:
        assert "refusal" in keys(score(row(notes=[(f"he said {phrase}", "2026-11-02")], tries=1))), phrase
    assert score(row(notes=[("not selling", "")], tries=1))["rest_until"] is None        # an undated note cannot say when it ends


def test_buyer_intent_tags_a_buyer_and_lowers_the_seller_points():
    r = score(row(notes=[("looking for travel centers in Katy", "2026-12-01")], tries=1))
    assert r["buyer"] and points(r, "buyer") == -20 and "travel centers" in r["buyer_text"] and "buyer" in next(x for x in r["reasons"] if x["key"] == "buyer")["text"]
    for phrase in sc.BUYER:
        assert score(row(notes=[(f"he is {phrase} a site", "2026-12-01")], tries=1))["buyer"], phrase
    assert not score(row(notes=[("owns two sites", "2026-12-01")], tries=1))["buyer"]
    assert r["score"] < score(row(tries=1))["score"]


def test_tank_age():
    assert points(score(f=facts(oldest_tank=1987), r=row(tries=1)), "tanks_30") == 15
    r = score(row(tries=1), facts(oldest_tank=1987))
    assert r["reasons"][0]["text"] == "Tanks from 1987 - replacement costs coming" and r["reasons"][0]["source"] == "Texas tank records (TCEQ)"
    assert "tanks_30" in keys(score(row(tries=1), facts(oldest_tank=1996)))              # exactly 30 years old is the 30+ band
    assert points(score(row(tries=1), facts(oldest_tank=1997)), "tanks_20") == 8         # 29 years
    assert "tanks_20" in keys(score(row(tries=1), facts(oldest_tank=2006)))              # exactly 20 years
    assert not keys(score(row(tries=1), facts(oldest_tank=2007))) & {"tanks_20", "tanks_30"}


def test_years_owned():
    assert points(score(row(tries=1), facts(owned_years=22)), "owned_15") == 10
    r = score(row(tries=1), facts(owned_years=15))
    assert next(x for x in r["reasons"] if x["key"] == "owned_15")["text"] == "Owned 15 years"
    assert points(score(row(tries=1), facts(owned_years=14)), "owned_10") == 5
    assert points(score(row(tries=1), facts(owned_years=10)), "owned_10") == 5
    assert not keys(score(row(tries=1), facts(owned_years=9))) & {"owned_10", "owned_15"}
    assert not keys(score(row(tries=1), facts(owned_years=0))) & {"owned_10", "owned_15"}


def test_old_building_with_no_recent_upgrade():
    r = score(row(tries=1), facts(year_built=1979, year_improved=1979))
    assert points(r, "old_building") == 8 and next(x for x in r["reasons"] if x["key"] == "old_building")["text"] == "Building from 1979, no recent upgrade"
    assert "old_building" not in keys(score(row(tries=1), facts(year_built=1979, year_improved=2015)))
    assert "old_building" not in keys(score(row(tries=1), facts(year_built=1990, year_improved=1990)))
    assert "old_building" in keys(score(row(tries=1), facts(year_built=1979)))


def test_out_of_state_phone_or_mailing_address():
    r = score(row(tries=1, phones=("(212) 555-0100",)))
    assert points(r, "out_of_state") == 5 and "out of state" in next(x for x in r["reasons"] if x["key"] == "out_of_state")["text"]
    assert "out_of_state" not in keys(score(row(tries=1, phones=("(713) 555-0100",))))
    r = score(row(tries=1, address="12 Oak Ln, Orlando, FL 32801"))
    assert "out_of_state" in keys(r) and next(x for x in r["reasons"] if x["key"] == "out_of_state")["source"] == "Mailing address"
    assert "out_of_state" not in keys(score(row(tries=1, address="PO Box 1, Dallas, TX 75001")))
    assert "out_of_state" not in keys(score(row(tries=1, phones=())))


def test_single_site_and_large_chain():
    assert points(score(row(tries=1), facts(operator_sites=1, tank_owner_sites=40)), "chain") == -20          # 20+ wins over single
    assert "single_site" not in keys(score(row(tries=1), facts(operator_sites=1, tank_owner_sites=40)))
    assert points(score(row(tries=1), facts(operator_sites=1, tank_owner_sites=1)), "single_site") == 5
    assert points(score(row(tries=1), facts(operator_sites=3, tank_owner_sites=1)), "single_site") == 5
    assert not keys(score(row(tries=1), facts(operator_sites=3, tank_owner_sites=4))) & {"single_site", "chain"}
    assert "chain" in keys(score(row(tries=1), facts(operator_sites=20, tank_owner_sites=2)))
    assert "chain" not in keys(score(row(tries=1), facts(operator_sites=19, tank_owner_sites=2)))
    assert "chain" in keys(score(row(tries=1), facts(operator="CIRCLE K STORES INC", operator_sites=2)))      # a known chain by name
    assert "chain" not in keys(score(row(tries=1), facts(operator="SMITH FAMILY", operator_sites=2)))
    assert "chain" not in keys(score(row(tries=1), facts(operator="SALONS OF SHELLBY", operator_sites=2)))   # whole words only
    assert "chain" in keys(score(row(tries=1), facts(operator="A", names=["SMITH", "7-ELEVEN INC"])))


def test_closed_facility():
    assert points(score(row(tries=1), facts(facility_status="CLOSED")), "closed") == 10
    assert "closed" not in keys(score(row(tries=1), facts(facility_status="ACTIVE")))
    assert "closed" not in keys(score(row(tries=1), facts()))


def test_never_tried_and_unanswered_tries():
    assert points(score(row(tries=0)), "never_tried") == 5 and score(row(tries=0))["reasons"][0]["text"] == "Not called yet"
    assert "never_tried" not in keys(score(row(tries=0, reached=True)))
    assert "never_tried" not in keys(score(row(tries=1)))
    assert "unanswered" not in keys(score(row(tries=3)))
    assert points(score(row(tries=4)), "unanswered") == -2
    r = score(row(tries=7))
    assert points(r, "unanswered") == -8 and next(x for x in r["reasons"] if x["key"] == "unanswered")["text"] == "7 tries, never reached"
    assert points(score(row(tries=40)), "unanswered") == -12                      # never worse than -12
    assert "unanswered" not in keys(score(row(tries=9, reached=True)))            # he reached them


# ---------------------------------------------------------------- facts missing, matching rules, shapes
def test_no_facts_means_no_fact_reasons_and_the_card_says_so():
    r = score(row(tries=1))
    assert r["no_public_record"] and not keys(r) & {"tanks_30", "tanks_20", "owned_15", "owned_10", "old_building", "single_site", "chain", "closed"}
    assert r["score"] == 0 and r["band"] == "Low" and r["reasons"] == []
    assert not score(row(tries=1), facts(oldest_tank=1980))["no_public_record"]


def test_top_three_are_the_biggest_and_all_reasons_keep_the_rest():
    r = score(row(status="Gold contact", tries=0, notes=[("maybe next year", "2026-12-05")]),
              facts(oldest_tank=1980, owned_years=22, year_built=1979, year_improved=1979, operator_sites=1, tank_owner_sites=1))
    assert [x["key"] for x in r["top"]] == ["gold", "interest", "tanks_30"] and len(r["reasons"]) > 3
    assert r["score"] == sum(x["points"] for x in r["reasons"])
    assert all(x["source"] and x["text"] for x in r["reasons"])


def test_two_candidate_records_means_no_facts_and_a_pick_list():
    idx = rs.Index([{"facility_id": "1", "station": "A", "address": "5 OAK ST", "city": "Houston", "zip": "77066", "ust_install_dates": "1980-01-01"},
                    {"facility_id": "2", "station": "B", "address": "5 OAK STREET", "city": "Houston", "zip": "77066", "ust_install_dates": "1980-01-01"}], {})
    r = row(tries=1, stations=[{"pid": "1", "street": "5 Oak St", "zip": "77066"}])
    result = sc.score_all([r], idx, TODAY)["own-x"]
    assert result["facts"] == {} and result["no_public_record"] and len(result["candidates"]) == 2
    assert "tanks_30" not in keys(result)


def test_score_all_matches_each_station_and_bands_feed_the_call_list():
    idx = rs.Index([{"facility_id": "1", "station": "A", "address": "5 OAK ST", "city": "Houston", "zip": "77066", "ust_install_dates": "1980-01-01",
                     "operator_site_count": 1, "tank_owner_site_count": 1, "facility_status": "ACTIVE"}], {"1": {"owner_record_date": "2000-01-01", "year_built": 1979, "year_improved": 1979}})
    matched = row(tries=0, stations=[{"pid": "1", "street": "5 Oak St, Houston, TX 77066"}], key="a")
    plain = row(tries=0, key="b")
    results = sc.score_all([matched, plain], idx, TODAY)
    assert results["a"]["band"] == "High" and results["a"]["score"] == 15 + 10 + 8 + 5 + 5
    assert results["b"]["band"] == "Low" and results["b"]["no_public_record"]
    assert sc.bands_of(results) == {"a": "High", "b": "Low"}


def test_a_linked_find_leads_record_fills_in_when_the_station_did_not_match():
    site = {"facility_id": "9", "station": "Z", "address": "1 X", "ust_install_dates": "1975-01-01", "operator_site_count": 1, "tank_owner_site_count": 1}
    idx = rs.Index([], {})
    r = row(tries=1, stations=[{"pid": "1", "street": "no match"}])
    result = sc.score_all([r], idx, TODAY, lambda row_: [site])["own-x"]
    assert "tanks_30" in keys(result) and "single_site" in keys(result)


def test_weights_live_in_one_table():
    assert set(sc.SIGNALS) == {"gold", "interest", "refusal", "buyer", "tanks_30", "tanks_20", "owned_15", "owned_10", "old_building",
                               "out_of_state", "single_site", "chain", "closed", "never_tried", "unanswered"}
    assert sc.SIGNALS["gold"][0] == 20 and sc.SIGNALS["refusal"][0] == -30 and sc.SIGNALS["chain"][0] == -20


# ---------------------------------------------------------------- did the score help (5B.3)
def _eff_row(key, outcomes, stage=""):
    log = [{"outcome": o, "logged_on": "2026-12-01"} for o in outcomes]
    return {"key": key, "owner": {"log": log}, "stage": stage}


def test_effectiveness_counts_dialed_reached_and_interested_per_band():
    rows = [_eff_row("a", ["No answer"]), _eff_row("b", ["Talked"], "Interested"), _eff_row("c", ["Talked"], "Lead"),
            _eff_row("d", []), _eff_row("e", ["Talked"], "Interested")]
    results = {k: {"band": b} for k, b in (("a", "High"), ("b", "High"), ("c", "Medium"), ("d", "Low"), ("e", "Low"))}
    out = sc.effectiveness(rows, results)
    assert out["table"]["High"] == {"dialed": 2, "reached": 1, "interested": 1}
    assert out["table"]["Medium"] == {"dialed": 1, "reached": 1, "interested": 0}
    assert out["table"]["Low"] == {"dialed": 1, "reached": 1, "interested": 1}
    assert out["conversations"] == 3 and out["enough"] is False


def test_effectiveness_ignores_voided_and_excel_only_history():
    row = {"key": "a", "owner": {"log": [{"outcome": "Talked", "logged_on": "2026-12-01", "void": "yes"}, {"outcome": "Talked", "logged_on": ""}]}, "stage": "Interested"}
    out = sc.effectiveness([row], {"a": {"band": "High"}}, enough=1)
    assert out["table"]["High"]["dialed"] == 0 and out["enough"] is False
    many = [_eff_row(f"k{i}", ["Talked"]) for i in range(50)]
    assert sc.effectiveness(many, {r["key"]: {"band": "Low"} for r in many})["enough"] is True
