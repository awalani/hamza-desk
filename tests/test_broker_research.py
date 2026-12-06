from urllib.parse import parse_qs, urlsplit

import pytest

from broker_research import recommended_contact, research_links
from person_evidence import validate_person


def test_research_queries_distinguish_property_from_operating_company():
    site = dict(state='LA', county='Orleans', city='New Orleans', address='42 Main St',
                property_account='0031234', property_owner='Main Street Property LLC',
                operator='Example Fuel LLC')
    queries = {label: parse_qs(urlsplit(url).query)['q'][0] for label, url in research_links(site)}
    assert '"42 Main St" "New Orleans" LA' in queries['Google search this record']
    assert '"0031234" "Orleans" Parish LA' in queries['Search deeds and parcel records']
    assert '"Example Fuel LLC"' in queries['Search company filings']
    assert 'Main Street Property' not in queries['Search company filings']


def test_regulatory_contact_does_not_get_recommended_as_owner():
    site = dict(phone='713-555-0150', phone_role='Facility contact', people=[dict(
        name='Example Agent', role='Registered agent', confidence='Verified in cited record',
        phone='713-555-0199', phone_source='https://example.org/contact')])
    assert recommended_contact(site, '')[:2] == ('713-555-0150', 'Facility contact')
    assert recommended_contact(site, '713-555-0100')[0] == '713-555-0100'


def test_portrait_requires_confirmed_identity_and_source():
    person = dict(name='Example Person', company='Example LLC', role='Owner', phone_type='Unknown',
                  confidence='Verified in cited record', source='https://example.org/filing',
                  checked_at='2026-10-30', photo_url='https://example.org/person.jpg')
    with pytest.raises(ValueError, match='Only attach a portrait'):
        validate_person(person)
    person['photo_confirmed'] = 'yes'
    with pytest.raises(ValueError, match='public profile page'):
        validate_person(person)
    person['photo_source'] = 'https://example.org/people/example-person'
    assert validate_person(person) == person
