import pandas as pd

from source_match import apply_enrichment, match_rows
from storage import make_event, missing_backup_events


def test_public_file_matching_marks_zip_match_likely_and_skips_ambiguity():
    facilities = [
        dict(state="TN", facility_id="1", address="100 Main St", city="Nashville", zip="37201", operator="Fuel LLC"),
        dict(state="TN", facility_id="2", address="200 Main St", city="Nashville", zip="37201", operator="Fuel LLC"),
        dict(state="TN", facility_id="3", address="100 Main St", city="Nashville", zip="37201", operator="Other LLC"),
    ]
    frame = pd.DataFrame([
        {"Situs Address": "100 Main Street", "Situs City": "Nashville", "ZIP": "37201", "Owner Name": "Parcel One LLC", "Account": "A-1", "Phone": "615-555-0100"},
        {"Situs Address": "200 Main St", "Situs City": "Nashville", "ZIP": "37201", "Owner Name": "Parcel Two LLC", "Account": "A-2", "Phone": "615-555-0110"},
    ])
    mapping = dict(address="Situs Address", city="Situs City", zip="ZIP", party="Owner Name", account="Account", phone="Phone")
    updates, counts = match_rows(facilities, frame, mapping, "TN", "Property owner", "https://comptroller.tn.gov/office-functions/pa")
    assert counts["matched"] == 1
    assert counts["ambiguous"] == 1
    assert updates[0]["fields"]["property_owner"] == "Parcel Two LLC"
    assert updates[0]["fields"]["ownership_match"] == "likely"
    assert updates[0]["fields"]["source_match_confidence"] == "Exact address, city, and ZIP"
    assert updates[0]["fields"]["phone"] == "615-555-0110"


def test_business_match_does_not_claim_land_ownership_and_enrichment_persists():
    facilities = [dict(state="AZ", facility_id="9", address="5 Oak Ave", city="Phoenix", zip="85001", operator="")]
    frame = pd.DataFrame([{"Address": "5 Oak Avenue", "City": "Phoenix", "Business Name": "Market LLC"}])
    mapping = dict(address="Address", city="City", zip="(none)", party="Business Name", account="(none)", phone="(none)")
    updates, counts = match_rows(facilities, frame, mapping, "AZ", "Business permit / operator", "https://az.gov/business")
    assert counts["matched"] == 1
    assert updates[0]["fields"]["business_match"] == "likely"
    assert "ownership_match" not in updates[0]["fields"]
    row = dict(facilities[0], inventory_only=True)
    event = {"kind": "enrichment", "target": "AZ", "payload": {"updates": updates}}
    result = apply_enrichment([row], [event])[0]
    assert result["registered_permittee"] == "Market LLC"
    assert result["inventory_only"] is True
    assert result["public_source_match"] is True


def test_non_official_source_url_is_rejected():
    frame = pd.DataFrame([{"Address": "1 Main St", "City": "Nashville", "Owner": "A"}])
    mapping = dict(address="Address", city="City", zip="(none)", party="Owner", account="(none)", phone="(none)")
    try:
        match_rows([], frame, mapping, "TN", "Property owner", "https://example.com")
    except ValueError as exc:
        assert "official" in str(exc)
    else:
        raise AssertionError("A non-government source must not be accepted")


def test_source_match_batch_is_a_valid_persistent_history_event():
    updates = [{"facility_id": "42", "fields": {"property_owner": "Owner LLC", "property_source": "https://tn.gov/assessor", "ownership_match": "likely", "source_match_confidence": "Exact address, city, and ZIP"}}]
    event = make_event("enrichment", "TN", {"updates": updates})
    assert missing_backup_events([event], []) == [event]
