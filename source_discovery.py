"""Build free, state- and area-specific searches for public government records."""

from urllib.parse import quote_plus


SEARCH_TERMS = {
    "Fuel facility owner/operator list": "underground storage tank fuel facility database owner operator download",
    "County assessor / property owner records": "county assessor parcel property owner data download",
    "Active sales tax permit or business license list": "active sales tax permit holders business license data download",
    "Secretary of State business entity records": "business entity search company officers registered agent",
}


def official_source_search_url(state_name, record_type, area=""):
    """Return a Google search URL scoped to official domains and selected place."""
    if record_type not in SEARCH_TERMS:
        raise ValueError("Choose one of the supported public record types.")
    state_name = " ".join(str(state_name).split())
    area = " ".join(str(area).split())
    if not state_name:
        raise ValueError("Choose a state before searching.")
    place = f'"{state_name}" {area}'.strip()
    query = f'(site:.gov OR site:.us) {place} {SEARCH_TERMS[record_type]}'
    return "https://www.google.com/search?q=" + quote_plus(query)
