import sys,gzip,json
from pathlib import Path
import pytest
ROOT=Path(__file__).parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
from inventory import consolidate,combine,filter_capabilities,filter_records,filter_prospects
from core import safe_csv
from update_fuel import refresh
import fuel_sources

def site(fid='1',**kwargs):
    return dict(state='AZ',facility_id=fid,station='Example fuel',address='123 MAIN ST',city='Phoenix',county='Maricopa',tank_owner='EXAMPLE LLC',tank_owner_id='7',operator='',phone='',**kwargs)

def test_tanks_are_not_counted_as_stations_and_no_operator_is_invented():
    rows=consolidate([site(),site(),site('2')])
    assert len(rows)==2
    assert rows[0]['entity_station_count']==2
    assert rows[0]['operator']=='' and rows[0]['property_owner']==''
    assert rows[0]['ownership_match']=='unconfirmed'

def test_ambiguous_address_is_omitted_and_reported():
    other=site();other['address']='999 OTHER ST';issues={}
    rows=consolidate([site(),other,site('2')],issues)
    assert [r['facility_id'] for r in rows]==['2']
    assert issues['conflicting_address_facilities_omitted']==1

def test_reviewed_record_retains_identity_in_inventory():
    raw=consolidate([site()]);reviewed=dict(site(),entity_id='reviewed-entity',property_owner='EXAMPLE LLC')
    assert combine([reviewed],raw)==[reviewed]

def test_failed_state_refresh_retains_last_good_dataset(monkeypatch,tmp_path):
    out=tmp_path/'published';out.mkdir();target=out/'AZ.json.gz';target.write_bytes(b'last good snapshot')
    def fail(cache):raise ValueError('source unavailable')
    monkeypatch.setitem(fuel_sources.ADAPTERS,'AZ',fail)
    code,result=refresh('AZ',tmp_path/'raw',out)
    assert target.read_bytes()==b'last good snapshot'
    assert result['prior_data_retained'] and result['status']=='update_failed'

def test_partial_gis_response_cannot_be_published(monkeypatch):
    class Response:
        def __init__(self,value):self.value=value
        def json(self):return self.value
    responses=iter([{'objectIds':[1,2],'objectIdFieldName':'OID'}, {'features':[{'attributes':{'OID':1}}]}])
    monkeypatch.setattr(fuel_sources,'get',lambda *a,**k:Response(next(responses)))
    with pytest.raises(ValueError,match='truncated'):list(fuel_sources.arcgis('https://example.gov/FeatureServer/0'))

def test_mixed_fuel_and_property_evidence_exports_all_columns():
    import csv,io
    rows=list(csv.DictReader(io.StringIO(safe_csv([{'Station':'A','Property owner':'Owner A'},{'Station':'B','Registered operator':'=unsafe'}]))))
    assert rows[0]['Property owner']=='Owner A'
    assert rows[1]['Registered operator']=="'=unsafe"

def test_unknown_source_fields_do_not_support_restrictive_filters():
    assert filter_capabilities([{'retail_fuel':None,'entity_station_count':None}])=={'retail':False,'count':False}
    assert filter_capabilities([{'retail_fuel':True,'entity_station_count':3}])=={'retail':True,'count':True}

def test_source_classified_retail_filter_excludes_unclassified_and_non_retail_sites():
    rows=[{'facility_id':'1','retail_fuel':None},{'facility_id':'2','retail_fuel':False},{'facility_id':'3','retail_fuel':True}]
    assert [r['facility_id'] for r in filter_records(rows,retail_only=True)]==['3']

def test_calling_filters_keep_property_business_evidence_separate_and_require_usable_phone():
    rows=[
        {'facility_id':'1','property_owner':'Owner LLC','property_source':'https://county.gov/parcel','phone':'713-555-0100'},
        {'facility_id':'2','registered_permittee':'Market LLC','business_source':'https://state.gov/permits','phone':'713-555-0111'},
        {'facility_id':'3','property_owner':'Owner LLC','property_source':'https://county.gov/parcel','registered_permittee':'Market LLC','business_source':'https://state.gov/permits','phone':'555'},
    ]
    assert [r['facility_id'] for r in filter_prospects(rows,'Real estate owner identified')]==['1','3']
    assert [r['facility_id'] for r in filter_prospects(rows,'Business operator identified')]==['2','3']
    assert [r['facility_id'] for r in filter_prospects(rows,'Both')]==['3']
    assert [r['facility_id'] for r in filter_prospects(rows,phone_only=True)]==['1','2']
