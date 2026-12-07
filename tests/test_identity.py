"""identity.py: Business and Store read from his text. Made-up names only."""
import pytest

import identity as ident


@pytest.mark.parametrize("text, store, business", [
    ("Exxon/Tall Boys LLC", "Exxon", "Tall Boys LLC"),
    ("Exxon/TallBoysLLC", "Exxon", "TallBoysLLC"),
    ("Shell, X FORTUNE INC", "Shell", "X FORTUNE INC"),
    ("JAAN ENTERPRISES INC, MEMORIAL FOOD MART", "MEMORIAL FOOD MART", "JAAN ENTERPRISES INC"),
    ("Store,ELEGANT INC", "", "ELEGANT INC"),
    ("Use street address,AMJ AIRPORT INC", "", "AMJ AIRPORT INC"),
    ("X ENTERPRISES INC, use street address", "", "X ENTERPRISES INC"),
    ("Corner Market", "Corner Market", ""),
    ("Exxon/Corner Market", "Exxon/Corner Market", ""),             # no business: his text as typed
    ("Alpha Holdings, Beta Properties, Mini Mart", "Mini Mart", "Alpha Holdings · Beta Properties"),
    ("", "", ""),
])
def test_station_text_split(text, store, business):
    assert ident.split_text(text) == (store, business)


def test_a_word_that_merely_ends_in_inc_or_co_is_not_a_business():
    assert ident.split_text("Zinc Market, Cocoa Stop") == ("Zinc Market, Cocoa Stop", "")


@pytest.mark.parametrize("text, name, business", [
    ("Alpha Fuel LLC, Pat Example,", "Pat Example", "Alpha Fuel LLC"),
    ("Pat Example", "Pat Example", ""),
    ("Alpha Fuel LLC", "Alpha Fuel LLC", ""),                        # only a business: shown as is
    ("Example, Pat", "Example, Pat", ""),                            # his own style, no company word
    ("  Pat Example , ", "Pat Example", ""),
])
def test_contact_name_split(text, name, business):
    assert ident.split_contact(text) == (name, business)


def test_the_contact_business_wins_and_two_different_ones_show_together():
    assert ident.merge_business("A LLC", "") == "A LLC" and ident.merge_business("", "B INC") == "B INC"
    assert ident.merge_business("A LLC", "a llc") == "A LLC"
    assert ident.merge_business("A LLC", "B INC") == "A LLC · B INC"


def test_identity_uses_the_property_station_when_the_store_is_empty_and_marks_no_name():
    got = ident.identity("Pat Example", "Store,ELEGANT INC", property_station="Citgo Main")
    assert got == {"name": "Pat Example", "business": "ELEGANT INC", "store": "Citgo Main", "no_name": False}
    none = ident.identity("Corner Market", "Corner Market", property_station="")
    assert none["no_name"] and none["name"] == "Owner (no name in Excel)" and none["store"] == "Corner Market"
    assert ident.identity("", "Corner Market")["no_name"]


def test_his_case_and_spelling_are_kept():
    assert ident.split_text("sHeLL, tallBoys  Inc.") == ("sHeLL", "tallBoys Inc.")
