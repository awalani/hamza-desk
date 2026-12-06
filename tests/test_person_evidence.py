import json
import pytest
from person_evidence import validate_person, apply_people, activity
from storage import make_event, missing_backup_events
from grid import table_rows, snapshot_sites, saved_snapshot
from inventory import consolidate
from scripts.fuel_sources import tank_evidence


def person(**changes):
    return dict(dict(name='Jane Example',company='Example LLC',role='Registered agent',source='https://ecorp.sos.ga.gov/example',confidence='Verified in cited record',phone='404-555-0123',phone_type='Unknown',phone_source='https://example.com/contact',checked_at='2026-10-20'),**changes)


def site():
    return dict(state='GA',facility_id='1',entity_id='E1',station='Example',address='1 Main St',city='Atlanta',county='Fulton',operator='Example LLC',property_owner='',facility_status='Registered in-use tank')


def test_person_evidence_restores_and_does_not_turn_agent_into_owner_or_mobile():
    event=make_event('person','GA:1',person())
    assert missing_backup_events([event],[])==[event]
    records=apply_people([site()],[event])
    row=table_rows({'GA:E1':records},{})[0]
    assert 'Registered agent' in row['People']
    assert row['Property owner']=='Unconfirmed'
    assert row['Cell number']==''
    assert '404-555-0123' in row['Person phone']
    snap=snapshot_sites(records)
    restored=saved_snapshot({'snapshot':snap})
    assert restored[0]['people'][0]['name']=='Jane Example'
    assert activity(restored[0])=='Unknown (saved snapshot)'
    mobile=make_event('person','GA:1',person(phone_type='Cell (source identifies as mobile)'))
    record=apply_people(records,[event,mobile])
    assert len(record[0]['people'])==1
    assert '404-555-0123' in table_rows({'g':record},{})[0]['Cell number']


def test_missing_phone_source_is_rejected_and_other_facility_untouched():
    with pytest.raises(ValueError,match='source link'):validate_person(person(phone_source=''))
    other=dict(site(),facility_id='2')
    records=apply_people([site(),other],[make_event('person','GA:1',person())])
    assert 'people' not in records[1]


def test_multiple_tanks_keep_distinct_install_dates_and_source_status():
    a=tank_evidence(site(),'A','01/02/1995','Currently in Use')
    b=tank_evidence(site(),'B','2002-03-04 00:00:00','Currently in Use')
    row=consolidate([a,b])[0]
    assert row['ust_install_dates']=='1995-01-02; 2002-03-04'
    assert 'Tank A' in row['ust_tank_details'] and 'Tank B' in row['ust_tank_details']
    assert activity(dict(row,facility_status='Inactive'))=='Inactive (registered)'
    assert activity(dict(row,facility_status='Certificate listed for fiscal year 2027; operation unconfirmed')).startswith('Unknown')
    assert not tank_evidence({},'C','not a date','Unknown')['ust_install_dates']
