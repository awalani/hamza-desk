import copy
import json
import sys
from pathlib import Path
import pytest
ROOT=Path(__file__).parents[1];sys.path.insert(0,str(ROOT))
from core import grouped,latest
from grid import table_rows,changes_from_rows
from storage import LocalStore,make_event
from grid import maps_url
from urllib.parse import parse_qs,urlparse

def test_maps_link_uses_full_address_and_separate_properties():
    url=maps_url(dict(address='123 Main St #2 & A',city='Houston',state='TX',zip='77001'))
    query=parse_qs(urlparse(url).query)
    assert query['api']==['1']
    assert query['query']==['123 Main St #2 & A, Houston, TX, 77001']
    assert urlparse(url).hostname=='www.google.com'
    group=next(r for r in rows() if '; ' in r['Addresses'])
    assert len(group['Maps'].splitlines())==len(group['Addresses'].split('; '))

def rows():
    records=json.loads((ROOT/'data/prospects.json').read_text())
    return table_rows(grouped(records),{})

def test_saving_one_row_does_not_save_another_draft(tmp_path):
    original=rows();a=copy.deepcopy(original[0]);b=copy.deepcopy(original[1])
    a.update(Status='Contacted',Notes='Keep this note')
    b.update(Status='Interested',Notes='Unsaved second draft')
    chosen=changes_from_rows([original[0]],[a])
    store=LocalStore(tmp_path/'activity.sqlite')
    store.append(make_event('prospect',chosen[0]['target'],chosen[0]['payload']))
    saved=latest(LocalStore(tmp_path/'activity.sqlite').read())
    assert saved[a['_id']]['notes']=='Keep this note'
    assert b['_id'] not in saved

def test_identity_after_sort_and_filters():
    original=rows();target=copy.deepcopy(original[-1]);target['Notes']='Last displayed row'
    change=changes_from_rows(original,[target])[0]
    assert change['target']==original[-1]['_id']
    assert change['payload']['status']=='Saved'

def test_bad_date_rejected_without_losing_notes():
    r=rows()[0];edited=dict(r,**{'Follow-up':'tomorrow','Notes':'keep draft'})
    with pytest.raises(ValueError,match='MM/DD/YYYY'):changes_from_rows([r],[edited])
    assert edited['Notes']=='keep draft'

def test_saved_iso_dates_display_and_edit_in_us_format():
    groups = grouped(json.loads((ROOT/'data/prospects.json').read_text()))
    gid = next(iter(groups))
    row = table_rows({gid: groups[gid]}, {gid: {'status': 'Saved', 'follow_up': '2030-02-28'}})[0]
    assert row['Follow-up'] == '02/28/2030'
    for entry in ('03/05/2030', '2030-03-05'):
        change = changes_from_rows([row], [dict(row, **{'Follow-up': entry})])[0]
        assert change['payload']['follow_up'] == '2030-03-05'

def test_matched_records_have_specific_source_ids():
    records=json.loads((ROOT/'data/prospects.json').read_text())
    evidence=json.loads((ROOT/'data/evidence.json').read_text())
    assert len(evidence)==len(records)
    for r in records:
        e=evidence[r['state']+':'+r['facility_id']+':'+r['entity_id']]
        assert e['Fuel facility ID']==r['facility_id']
        assert e['Business taxpayer ID']==r['entity_id']
        assert e['Property account']==r['property_account']
