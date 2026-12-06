"""BLUEPRINT_V3.md section 6: his shorthand notes. Every example is made up."""
from datetime import date

import pytest

from shorthand import add_months, read_note

MON = date(2026, 12, 7)     # a Monday
SUN = date(2026, 12, 6)     # a Sunday
WED = date(2026, 12, 9)
OWNER = {"vm_count": "2"}


def r(text, today=MON, owner=OWNER):
    return read_note(text, owner, today)


# ---------------------------------------------------------------- outcome table, one row at a time
@pytest.mark.parametrize("text", ["wrong person", "reached wrong", "pick up but wrong person", "Wrong Person!", "got the wrong guy"])
def test_wrong_person(text):
    x = r(text)
    assert x.outcome == "Reached wrong person" and x.is_try and not x.mark_wrong


@pytest.mark.parametrize("text", ["wrong number", "wrong #", "wrong no", "disconnected", "not in service", "WRONG NUMBER call tomorrow"])
def test_wrong_number(text):
    x = r(text)
    assert x.outcome == "Wrong number" and x.mark_wrong and x.is_try


@pytest.mark.parametrize("text", ["full vm", "vm full", "vm box full", "mailbox full", "VM Full x2"])
def test_vm_full(text):
    x = r(text)
    assert x.outcome == "VM full" and x.is_try and x.vm_count is None   # tally unchanged


@pytest.mark.parametrize("text", ["no vm", "vm not set up", "no voicemail", "No VM x3"])
def test_no_voicemail(text):
    x = r(text)
    assert x.outcome == "No voicemail" and x.is_try and x.vm_count is None


@pytest.mark.parametrize("text", ["vm", "left vm", "voicemail", "left message", "lvm", "Left VM, call tomorrow"])
def test_left_vm(text):
    x = r(text)
    assert x.outcome == "Left VM" and x.vm_count == 3 and x.channel == "Call"


def test_xn_sets_the_tally_and_never_adds_n_tries():
    assert r("left vm x6").vm_count == 6
    assert r("vm x1").vm_count == 3                      # max(current + 1, N)
    assert r("left vm x6", owner={"vm_count": "9"}).vm_count == 10
    assert r("vm", owner={}).vm_count == 1
    assert r("left vm x6").is_try                        # still exactly one try (counted in tries.py)


@pytest.mark.parametrize("text", ["no answer", "didn't pick", "didnt pick up", "no pick up", "rang out", "ringing", "busy"])
def test_no_answer(text):
    x = r(text)
    assert x.outcome == "No answer" and x.is_try


@pytest.mark.parametrize("text", ["nothing", "nothing x2", "no ring", "didn't ring", "didnt ring", "didn't go through", "didnt go through", "nothing happened"])
def test_nothing_is_its_own_outcome(text):
    # his word: he dialed and nothing happened (no ring, the call did not go through, or something else). Not "no answer".
    x = r(text)
    assert x.outcome == "Nothing" and x.is_try and x.channel == "Call"


@pytest.mark.parametrize("text", ["met", "meeting", "in person", "visited him"])
def test_meeting(text):
    x = r(text)
    assert (x.outcome, x.channel) == ("Talked", "Meeting") and x.is_try


@pytest.mark.parametrize("text,channel", [("emailed", "Email"), ("sent email", "Email"), ("sent an email", "Email"),
                                          ("texted", "Text"), ("sent text", "Text"), ("sent a text", "Text")])
def test_email_and_text_are_not_tries(text, channel):
    x = r(text)
    assert (x.outcome, x.channel) == ("Note only", channel) and not x.is_try and x.next_date is None


@pytest.mark.parametrize("text", ["contact", "talked", "spoke", "picked up", "conversation", "call went well", "Contact, wants value"])
def test_talked(text):
    x = r(text)
    assert (x.outcome, x.channel) == ("Talked", "Call") and x.is_try and not x.guessed


def test_only_status_words_or_dates_is_note_only():
    for text in ("check db", "call tomorrow", "gold", "call again next week", "contact soon", "dnc", "11/15", "check db, call Monday"):
        x = r(text)
        assert x.outcome == "Note only" and not x.is_try and not x.guessed, text


def test_any_other_text_is_a_talk_and_says_so():
    x = r("wants a value, thinking about next year")
    assert x.outcome == "Talked" and x.guessed and "read as a talk" in x.summary


def test_empty_text_is_note_only():
    assert r("").outcome == "Note only" and r("   ").next_date is None


# ---------------------------------------------------------------- status words
@pytest.mark.parametrize("text,status", [("gold", "Gold contact"), ("Gold contact, call fri", "Gold contact"),
                                         ("check db", "Check database"), ("check database", "Check database"),
                                         ("institutional", "Might be institutional"), ("contact soon", "Contact soon"),
                                         ("don't call", "Don't call again"), ("dont call", "Don't call again"),
                                         ("do not call", "Don't call again"), ("DNC", "Don't call again"), ("remove", "Don't call again"),
                                         ("blocked", "Don't call again")])
def test_status_words(text, status):
    assert r(text).status == status


def test_status_combines_with_an_outcome():
    x = r("left vm, gold")
    assert x.outcome == "Left VM" and x.status == "Gold contact"
    y = r("contact, check db")
    assert y.outcome == "Talked" and y.status == "Check database"


def test_dont_call_has_no_next_date():
    x = r("don't call again, left vm tomorrow")
    assert x.status == "Don't call again" and x.next_date is None


def test_not_interested_is_stage_not_now_and_six_months_status_unchanged():
    x = r("not interested")
    assert x.stage == "Not now" and x.status == "" and x.next_date == date(2027, 6, 7) and x.outcome == "Talked"
    assert r("not interested, call 1/15/2027").next_date == date(2027, 1, 15)


# ---------------------------------------------------------------- dates
@pytest.mark.parametrize("text", ["call tomorrow", "call tommorow", "tommorrow", "tomorow", "tmrw", "tmr", "TOMORROW"])
def test_tomorrow_and_his_spellings(text):
    assert r(text).next_date == date(2026, 12, 8)


def test_today():
    assert r("call today").next_date == MON


def test_weekday_is_the_next_one_after_today():
    assert r("call fri").next_date == date(2026, 12, 11)
    assert r("monday").next_date == date(2026, 12, 14)          # today is Monday -> next week
    assert r("sunday", today=SUN).next_date == date(2026, 12, 13)  # today is Sunday -> a week later
    assert r("mon", today=SUN).next_date == date(2026, 12, 7)
    assert r("wed", today=WED).next_date == date(2026, 12, 16)
    assert r("thurs").next_date == date(2026, 12, 10)


def test_weekday_next_week_is_in_the_following_mon_to_sun_week():
    assert r("monday next week").next_date == date(2026, 12, 14)
    assert r("friday next week").next_date == date(2026, 12, 18)
    assert r("next week friday").next_date == date(2026, 12, 18)
    assert r("call Monday next week", today=SUN).next_date == date(2026, 12, 7)   # Sunday: "next week" starts tomorrow
    assert r("sunday next week", today=WED).next_date == date(2026, 12, 20)


def test_next_week_is_next_monday():
    assert r("call again next week").next_date == date(2026, 12, 14)
    assert r("next week", today=SUN).next_date == date(2026, 12, 7)
    assert r("next week", today=WED).next_date == date(2026, 12, 14)


@pytest.mark.parametrize("text,expected", [
    ("in 3 days", date(2026, 12, 10)), ("3 days", date(2026, 12, 10)), ("in two weeks", date(2026, 12, 21)),
    ("a week", date(2026, 12, 14)), ("in a week", date(2026, 12, 14)), ("couple weeks", date(2026, 12, 21)),
    ("in a couple of weeks", date(2026, 12, 21)), ("a month", date(2027, 1, 7)), ("call again in 6 months", date(2027, 6, 7)),
    ("in twelve months", date(2027, 12, 7)), ("next month", date(2027, 1, 7)), ("1 day", date(2026, 12, 8)),
])
def test_counts_of_days_weeks_months(text, expected):
    assert r(text).next_date == expected


def test_month_ends_are_clamped():
    assert add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert add_months(date(2028, 1, 31), 1) == date(2028, 2, 29)
    assert r("next month", today=date(2026, 12, 31)).next_date == date(2027, 1, 31)
    assert r("in 1 month", today=date(2026, 8, 31)).next_date == date(2026, 9, 30)
    assert r("next month", today=date(2027, 1, 31)).next_date == date(2027, 2, 28)


@pytest.mark.parametrize("text,expected", [
    ("contact on 11/15", date(2027, 11, 15)),            # 11/15 is already past this year -> next year
    ("12/15", date(2026, 12, 15)), ("12/7", date(2026, 12, 7)), ("12/6", date(2027, 12, 6)),
    ("11/15/26", date(2026, 11, 15)), ("11/15/2026", date(2026, 11, 15)), ("1/5/2027", date(2027, 1, 5)),
    ("Dec 15", date(2026, 12, 15)), ("December 15", date(2026, 12, 15)), ("15 Dec", date(2026, 12, 15)),
    ("call jan 3", date(2027, 1, 3)), ("call Sept 9th", date(2027, 9, 9)), ("2nd of march", None),
])
def test_calendar_dates(text, expected):
    x = r(text)
    if expected is not None:
        assert x.next_date == expected
    else:
        assert x.next_date != date(2026, 3, 2)


def test_a_bad_calendar_date_is_ignored_not_guessed():
    assert r("13/45").next_date is None
    assert r("2/30/2027").next_date is None


def test_year_rollover():
    assert r("jan 5", today=date(2026, 12, 30)).next_date == date(2027, 1, 5)
    assert r("tomorrow", today=date(2026, 12, 31)).next_date == date(2027, 1, 1)
    assert r("in 2 weeks", today=date(2026, 12, 30)).next_date == date(2027, 1, 13)


def test_first_date_phrase_wins():
    assert r("call tomorrow or friday").next_date == date(2026, 12, 8)
    assert r("call friday, not tomorrow").next_date == date(2026, 12, 11)


def test_no_date_phrase_uses_the_suggestion():
    assert r("left vm").next_date == date(2026, 12, 10)              # +3 days
    assert r("left vm", owner={"vm_count": "4"}).next_date == date(2026, 12, 14)   # +7 from the 5th
    assert r("no answer").next_date == date(2026, 12, 9)             # +2
    assert r("vm full").next_date == date(2026, 12, 9)
    assert r("no vm").next_date == date(2026, 12, 9)
    assert r("spoke").next_date == date(2026, 12, 14)                # Talked +7
    assert r("wrong person").next_date == date(2026, 12, 9)
    assert r("wrong number").next_date is None
    assert r("check db").next_date is None and r("emailed").next_date is None


def test_a_typed_date_beats_the_suggestion():
    assert r("left vm, call fri").next_date == date(2026, 12, 11) and r("left vm, call fri").date_from_text


# ---------------------------------------------------------------- which number
def test_number_he_names():
    assert r("left vm on num 2").number_index == 2
    assert r("vm on number 2").number_index == 2
    assert r("left vm").number_index is None


# ---------------------------------------------------------------- the saved line
def test_summary_line():
    assert r("left vm, call tomorrow, gold").summary == "Left VM (3rd) · next call Tue 12/08 · Gold contact"
    assert r("left vm", owner={"vm_count": "0"}).summary.startswith("Left VM (1st)")
    assert r("left vm", owner={"vm_count": "1"}).summary.startswith("Left VM (2nd)")
    assert r("left vm", owner={"vm_count": "10"}).summary.startswith("Left VM (11th)")
    assert r("emailed").summary == "Email noted"
    assert r("met").summary.startswith("Met in person")
    assert r("check db").summary == "Note only · Check database"


@pytest.mark.parametrize("text", ["cold call", "cold", "left vm, cold call him"])
def test_cold_call_words_set_the_status(text):
    assert r(text).status == "Cold call"
    assert r("gold, cold call").status == "Gold contact"          # the other status words win, "cold" is the weakest
