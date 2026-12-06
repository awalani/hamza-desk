import copy
import json
import sys
from pathlib import Path
import pytest
ROOT=Path(__file__).parents[1];sys.path.insert(0,str(ROOT))
from core import grouped,latest,screen,safe_csv,validate_import,public_source
from storage import LocalStore,make_event

@pytest.fixture
def record():return json.loads((ROOT/'data/prospects.json').read_text())[0]

def find(rows):return screen(rows,{},'TX','county','Harris')

@pytest.mark.parametrize('field,value', [('facility_active',False),('business_active',False),('retail_fuel',False),('corporate_chain',True),('property_owner',''),('entity_station_count',6),('entity_station_count',True),('property_source','')])
def test_excludes_ineligible(record,field,value):
    record[field]=value
    assert find([record])==[]

def test_shared_name_does_not_merge_or_prove_control(record):
    other=copy.deepcopy(record);other['entity_id']='different';other['facility_id']='another';other['operator']='Different LLC'
    assert len(grouped([record,other]))==2
    assert find([other])==[]
    other['common_control_reviewed']=True
    assert len(find([other]))==1

def test_statewide_group_count_applied_before_geography(record):
    record['group_station_count']=7
    assert find([record])==[]

def test_duplicate_permit_is_one_station(record):
    assert len(next(iter(grouped([record,copy.deepcopy(record)]).values())))==1

def test_persistence_survives_reopen_and_same_id_retry(tmp_path):
    path=tmp_path/'activity.sqlite';s=LocalStore(path)
    e=make_event('prospect','owner',dict(status='Contacted',notes='Call again',follow_up='2026-11-01'))
    s.append(e);s.append(e)
    reopened=LocalStore(path)
    assert len(reopened.read())==1
    assert latest(reopened.read())['owner']['notes']=='Call again'
    reopened.append(make_event('prospect','owner',dict(status='Interested',notes='Owner called back')))
    assert len(reopened.read())==2
    assert latest(reopened.read())['owner']['status']=='Interested'

def test_export_does_not_execute_formulas():
    assert "'=HYPERLINK" in safe_csv([{'notes':'=HYPERLINK("x")'}])
    assert "' +SUM" in safe_csv([{'notes':' +SUM(1)'}])

def test_import_rejects_bad_sources_and_types(record):
    validate_import([record])
    record['entity_station_count']='1'
    with pytest.raises(ValueError):validate_import([record])
    assert not public_source('https://epa.gov.evil.example/data')
    assert not public_source('http://epa.gov/data')
    assert not public_source('https://user:password@epa.gov/data')
    assert public_source('https://adeq.state.ar.us/rst/')

def test_actual_corpus_and_related_group():
    rows=json.loads((ROOT/'data/prospects.json').read_text())
    assert len(rows)==72
    assert len(find(rows))==72
    snz=next(r for r in rows if r['facility_id']=='72488')
    assert snz['entity_station_count']==1 and snz['group_station_count']==3
    assert snz['group_confidence']=='likely'

def test_no_invented_other_state_results():
    rows=json.loads((ROOT/'data/prospects.json').read_text())
    for state in ['AZ','TN','GA','NM','OK','AR','LA','AL','MS']:
        assert screen(rows,{},state,'city','Houston')==[]
