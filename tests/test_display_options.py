import display_options as d


def test_display_choices_default_to_light_comfortable_and_never_empty_html_when_used(monkeypatch):
    monkeypatch.setattr(d.st, "query_params", {})
    assert d.current() == ("Light", "Comfortable") and "#0E1621" not in d.css() and "min-height:32px" not in d.css()
    monkeypatch.setattr(d.st, "query_params", {"theme": "dark", "density": "compact"})
    assert d.current() == ("Dark", "Compact") and "#0E1621" in d.css() and "min-height:32px" in d.css()
    monkeypatch.setattr(d.st, "query_params", {"theme": "junk", "density": "junk"})
    assert d.current() == ("Light", "Comfortable")


def test_side_menu_is_opt_in(monkeypatch):
    monkeypatch.setattr(d.st, 'query_params', {})
    assert not d.side_menu() and 'stSidebar' not in d.css()
    monkeypatch.setattr(d.st, 'query_params', {'menu': 'side'})
    assert d.side_menu() and 'stSidebar' in d.css()
