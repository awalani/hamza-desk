import copy,csv,gzip,io,json,sys
from pathlib import Path
import pytest
ROOT=Path(__file__).parents[1];sys.path.insert(0,str(ROOT))
from core import norm,screen,validate_import,grouped,latest
from inventory import consolidate,select,filter_records
from catalog import load_fuel,load_qualified,validate_fuel_bundle
from grid import table_rows,changes_from_rows,snapshot_sites,saved_snapshot
from storage import LocalStore,make_event,missing_backup_events

def fuel(code):return json.loads(gzip.decompress((ROOT/f'data/fuel/{code}.json.gz').read_bytes()))
def example(fid='1',**values):
    r=dict(state='TX',facility_id=fid,station='Example fuel',address=f'{fid} MAIN ST',city='Houston',county='Harris',operator='Operator LLC',operator_id='op',tank_owner='Owner LLC',tank_owner_id='landtank',registered_permittee='',phone='713-555-0100')
    return dict(r,**values)

@pytest.mark.parametrize('code',['TX','TN','GA','AZ','NM','OK','AR','LA','AL','MS'])
def test_every_published_state_has_valid_distinct_facilities(code):
    bundle=validate_fuel_bundle(fuel(code),code)
    assert len({r['facility_id'] for r in bundle['records']})==len(bundle['records'])
    assert all(r['ownership_match']=='unconfirmed' and not r['property_owner'] for r in bundle['records'])

def test_operator_and_tank_owner_counts_are_separate():
    r=consolidate([example(),example('2',tank_owner='Other owner',tank_owner_id='other')])
    assert r[0]['operator_site_count']==2 and r[0]['tank_owner_site_count']==1
    assert r[0]['entity_station_count']==2 and r[0]['count_role']=='Registered operator'

def test_unknown_party_does_not_become_one_operator():
    r=consolidate([example(operator='UNKNOWN',operator_id='',tank_owner='',tank_owner_id='')])[0]
    assert r['entity_station_count'] is None and r['count_role']=='Unknown'

def test_county_accents_do_not_split_the_same_county():
    assert norm('Doña Ana')==norm('Dona Ana')
    rows=fuel('NM')['records']
    assert len(select(rows,'NM','county','Doña Ana'))==len(select(rows,'NM','county','Dona Ana'))>0

def test_global_search_finds_records_beyond_first_page():
    rows=fuel('GA')['records'];atl=select(rows,'GA','city','Atlanta');target=atl[250]
    assert target in filter_records(atl,query=target['facility_id'])
    assert not filter_records(atl,query='no such station zzzzzzz')

def test_known_non_retail_is_excluded_without_discarding_unknowns():
    rows=[example(retail_fuel=False),example('2',retail_fuel=None),example('3',retail_fuel=True)]
    assert [r['facility_id'] for r in filter_records(rows)]==['2','3']
    assert len(filter_records(rows,include_non_retail=True))==3

def test_confirmed_phone_is_used_while_public_source_is_retained():
    r=consolidate([example()]);gid=next(iter(grouped(r)))
    row=table_rows(grouped(r),{gid:{'status':'Saved','confirmed_phone':'713-555-0199'}})[0]
    assert row['Phone']=='713-555-0199' and row['Public source phone']=='713-555-0100'
    assert row['Phone source']=='Your confirmed phone'

def test_saved_prospect_can_return_to_new():
    old=table_rows(grouped(consolidate([example()])),{})[0];old['Status']='Contacted'
    changed=changes_from_rows([old],[dict(old,Status='New')])
    assert changed[0]['payload']['status']=='New'

def test_saved_snapshot_preserves_address_after_source_removal():
    sites=consolidate([example()]);payload=dict(status='Saved',snapshot=snapshot_sites(sites))
    restored=saved_snapshot(payload)
    assert restored[0]['address']=='1 MAIN ST' and restored[0]['history_snapshot']
    assert 'not current' in table_rows({'saved':restored},{})[0]['Evidence origin']

def test_one_damaged_state_does_not_break_another(tmp_path):
    good=tmp_path/'AZ.json.gz';good.write_bytes((ROOT/'data/fuel/AZ.json.gz').read_bytes())
    bad=tmp_path/'GA.json.gz';bad.write_bytes(b'broken download')
    records,coverage,errors=load_fuel([good,bad])
    assert records and set(coverage)=={'AZ'} and set(errors)=={'GA'}

def test_damaged_ownership_bundle_does_not_fallback_to_stale_proof(tmp_path):
    (tmp_path/'dataset.json').write_text('{broken')
    bundle,error=load_qualified(tmp_path)
    assert error and not bundle['records'] and not bundle['evidence']

@pytest.mark.parametrize('field,value',[('corporate_chain','true'),('common_control_reviewed',1),('retail_fuel','true')])
def test_import_rejects_flags_that_could_bypass_screening(field,value):
    r=json.loads((ROOT/'data/prospects.json').read_text())[0];r[field]=value
    with pytest.raises(ValueError):validate_import([r])

def test_a_smaller_group_count_cannot_hide_a_large_operator():
    r=json.loads((ROOT/'data/prospects.json').read_text())[0];r.update(entity_station_count=8,group_station_count=1)
    assert screen([r],{},'TX','county','Harris')==[]
    with pytest.raises(ValueError):validate_import([r])

def test_retry_with_same_id_and_different_notes_is_rejected(tmp_path):
    store=LocalStore(tmp_path/'history.sqlite');event=make_event('prospect','x',{'status':'Saved','notes':'first'})
    store.append(event);other=copy.deepcopy(event);other['payload']['notes']='different'
    with pytest.raises(ValueError,match='Conflicting'):store.append(other)
    assert store.read()[0]['payload']['notes']=='first'

def test_history_backup_restores_legacy_batches_and_corrections(tmp_path):
    events=[make_event('prospect_batch','batch',{'changes':[{'target':'TX:x','payload':{'status':'Contacted','notes':'keep'}}]}),make_event('correction','TX:1',{'phone':'713-555-0100'})]
    store=LocalStore(tmp_path/'history.sqlite')
    for event in missing_backup_events(events,[]):store.append(event)
    assert latest(store.read())['TX:x']['notes']=='keep'

def test_georgia_contacts_are_not_misrepresented_as_owners():
    rows=fuel('GA')['records'];with_contact=[r for r in rows if r.get('regulatory_contact')]
    assert with_contact
    assert all(not r['operator'] and not r['tank_owner'] and r['entity_station_count'] is None for r in with_contact)
    assert any(r.get('contact_source_date') and r.get('contact_source') for r in with_contact)

def test_short_source_phone_is_flagged_without_guessing_missing_digits():
    r=consolidate([example(phone='936291453')])
    row=table_rows(grouped(r),{})[0]
    assert row['Phone']=='' and row['Public source phone']=='936291453'
    assert 'incomplete' in row['Phone quality']
