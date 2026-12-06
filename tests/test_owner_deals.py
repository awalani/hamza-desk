import owner_desk as desk
from suite_model import Suite


def card(**extra):
    return {"id": "o1", "title": "Ali Khan", "company": "Mart LLC", "station": "Shell", "address": "1 Main St", **extra}


def test_deal_from_owner_starts_at_first_stage_and_links_back():
    deal_id, (kind, target, payload) = desk.deal_from_owner(card(prospect="TX:1"))
    assert kind == "suite_deal" and target == deal_id
    assert payload["owner"] == "o1" and payload["prospect"] == "TX:1" and payload["stage"] == "Owner outreach"
    assert payload["title"] == "Ali Khan · Mart LLC" and payload["properties"] == "Shell, 1 Main St"
    _, (_, _, bare) = desk.deal_from_owner(card())
    assert "prospect" not in bare


def test_deals_for_finds_owner_deals_and_deals_from_the_same_lead():
    deals = {"d1": {"owner": "o1"}, "d2": {"prospect": "TX:1"}, "d3": {"owner": "o2"}, "d4": {"prospect": "TX:9"}}
    assert [k for k, _ in desk.deals_for(card(prospect="TX:1"), deals)] == ["d1", "d2"]
    assert [k for k, _ in desk.deals_for(card(), deals)] == ["d1"]


def test_deal_with_an_owner_is_a_valid_saved_event():
    from storage import make_event
    _, (kind, target, payload) = desk.deal_from_owner(card())
    event = make_event(kind, target, payload)
    assert Suite([event], {}).by("deal")[target]["owner"] == "o1"
