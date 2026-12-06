from urllib.parse import parse_qs, urlparse

from source_discovery import SEARCH_TERMS, official_source_search_url


def test_source_search_includes_selected_state_area_and_record_type():
    url = official_source_search_url("Tennessee", "County assessor / property owner records", "Davidson County")
    query = parse_qs(urlparse(url).query)["q"][0]
    assert "site:.gov OR site:.us" in query
    assert '"Tennessee"' in query
    assert "Davidson County" in query
    assert SEARCH_TERMS["County assessor / property owner records"] in query


def test_source_search_handles_empty_area_and_encodes_spaces():
    url = official_source_search_url("Georgia", "Secretary of State business entity records")
    query = parse_qs(urlparse(url).query)["q"][0]
    assert '"Georgia"' in query
    assert "company officers" in query
    assert "+" in url


def test_source_search_rejects_unknown_record_type():
    try:
        official_source_search_url("Georgia", "Everything")
    except ValueError as exc:
        assert "supported" in str(exc)
    else:
        raise AssertionError("Unknown record types should not generate a misleading search")
