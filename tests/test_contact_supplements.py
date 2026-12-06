import copy
import json
import pytest
from contact_supplements import apply_supplements,match_listings,supplemental_phone_source


def site(**kw):
    return dict(dict(state='GA',facility_id='123',station='Test Fuel',address='123 North Main Street',city='Atlanta',zip='30303',phone='',email='',property_owner='',operator='',ownership_match='unconfirmed',people=[],retail_fuel=None),**kw)


def listing(**tags):
    return dict(type='node',id=99,tags=dict({'amenity':'fuel','addr:housenumber':'123','addr:street':'N Main St','addr:city':'Atlanta','addr:state':'GA','addr:postcode':'30303','phone':'404-234-6789','email':'sales@testfuel.org'},**tags))


def write(tmp_path,contacts):
    path=tmp_path/'contacts.json';path.write_text(json.dumps({'contacts':contacts}));return path


def contacts():return match_listings([site()],[listing()],'GA','2026-10-30')


def test_only_missing_fields_are_added_and_inputs_untouched(tmp_path):
    original=site(phone='404-333-7777',people=[{'name':'Already reviewed'}],operator='Existing LLC',property_owner='Owner LLC')
    before=copy.deepcopy(original)
    result=apply_supplements([original],write(tmp_path,contacts()))[0]
    assert original==before
    assert result['email']=='sales@testfuel.org'
    for key,value in before.items():
        if key!='email':assert result[key]==value
    assert {c['added_field'] for c in result['supplemental_evidence']}=={'email'}


def test_empty_fields_gain_sourced_business_contacts_not_owners(tmp_path):
    row=apply_supplements([site()],write(tmp_path,contacts()))[0]
    assert row['phone']=='(404) 234-6789'
    assert row['property_owner']=='' and row['operator']=='' and row['people']==[]
    assert row['ownership_match']=='unconfirmed'
    assert 'owner unconfirmed' in supplemental_phone_source(row)
    assert 'https://www.openstreetmap.org/node/99' in supplemental_phone_source(row)
    assert apply_supplements([row],write(tmp_path,contacts()))==[row]


@pytest.mark.parametrize('change',[{'state':'TX'},{'facility_id':'999'},{'address':'1234 North Main Street'},{'city':'Savannah'}])
def test_stale_or_wrong_record_rejected(tmp_path,change):
    assert apply_supplements([site(**change)],write(tmp_path,contacts()))==[site(**change)]


@pytest.mark.parametrize('tags',[{'addr:city':'Savannah'},{'addr:state':'TX'},{'addr:postcode':'99999'},{'addr:housenumber':'1234'},{'addr:street':'Main Street'},{'amenity':'convenience'},{'addr:city':''}])
def test_location_mismatches_and_nonfuel_rejected(tags):
    assert not match_listings([site()],[listing(**tags)],'GA','2026-10-30')


def test_multiple_facilities_at_same_address_are_not_guessed():
    assert not match_listings([site(),site(facility_id='456')],[listing()],'GA','2026-10-30')


def test_conflicting_phones_are_not_imported_but_agreed_email_is(tmp_path):
    a=contacts()[0];b=dict(a,phone='404-222-6666')
    result=apply_supplements([site()],write(tmp_path,[a,b]))[0]
    assert not result['phone'] and result['email']=='sales@testfuel.org'


@pytest.mark.parametrize('change',[{'source':'http://example.org'},{'source':'https://['},{'checked_at':'nonsense'},{'phone':'123','email':''}])
def test_invalid_evidence_does_not_break_existing_rows(tmp_path,change):
    evidence=dict(contacts()[0],**change)
    assert apply_supplements([site()],write(tmp_path,[evidence]))==[site()]


def test_broken_or_missing_supplement_does_not_break_app(tmp_path):
    path=tmp_path/'missing.json'
    assert apply_supplements([site()],path)==[site()]
    for content in ['{','[]','{"contacts":{}}']:
        path.write_text(content)
        assert apply_supplements([site()],path)==[site()]


def test_not_retail_and_other_state_records_are_not_candidates():
    assert not match_listings([site(retail_fuel=False)],[listing()],'GA','2026-10-30')
    assert not match_listings([site(state='TX')],[listing()],'GA','2026-10-30')


def test_future_user_saved_snapshot_keeps_contact_provenance(tmp_path):
    from grid import snapshot_sites,saved_snapshot
    row=site(entity_id='fuel:123',county='Fulton')
    enriched=apply_supplements([row],write(tmp_path,contacts()))
    saved=saved_snapshot({'snapshot':snapshot_sites(enriched)})
    assert saved and supplemental_phone_source(saved[0])==supplemental_phone_source(enriched[0])
