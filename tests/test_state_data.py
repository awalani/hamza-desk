"""Demand loading preserves full-state results, saved groups and source evidence."""
import copy
from pathlib import Path
import pytest
from catalog import load_fuel,load_qualified
from inventory import combine
from person_evidence import apply_people
from source_match import apply_enrichment
from contact_supplements import apply_supplements
from core import grouped
from state_data import state_views,inventory_catalog,saved_inventory_groups

ROOT=Path(__file__).parents[1]
CODES=['TX','TN','GA','AZ','NM','OK','AR','LA','AL','MS']


@pytest.mark.parametrize('code',CODES)
def test_one_state_retains_every_record_and_precomputed_portfolio_count(code):
    qualified,_=load_qualified(ROOT/'data')
    originals=copy.deepcopy(qualified['records'])
    view=state_views(ROOT,code,qualified['records'],[])
    raw,_,_=load_fuel([ROOT/'data/fuel'/f'{code}.json.gz'])
    assert {r['facility_id'] for r in view['inventory']}=={r['facility_id'] for r in raw}
    assert all(r['state']==code for r in view['search'])
    assert [(r['facility_id'],r.get('entity_station_count'),r.get('group_station_count')) for r in raw]==[(r['facility_id'],r.get('entity_station_count'),r.get('group_station_count')) for r in view['inventory']]
    assert originals==qualified['records']


def test_state_loader_opens_only_requested_state(monkeypatch):
    import state_data
    calls=[];original=state_data.load_fuel
    def tracked(paths):
        calls.extend(p.name for p in paths);return original(paths)
    monkeypatch.setattr(state_data,'load_fuel',tracked)
    state_views(ROOT,'GA',[],[])
    assert calls==['GA.json.gz']


def test_saved_groups_remain_available_across_states_with_reviewed_ids_and_current_evidence():
    qualified,_=load_qualified(ROOT/'data')
    tx=state_views(ROOT,'TX',qualified['records'],[])
    ga=state_views(ROOT,'GA',qualified['records'],[])
    tx_group=next(iter(grouped(tx['matched'])))
    ga_group=next(iter(grouped(ga['inventory'])))
    targets={tx_group,ga_group,'missing-record'}
    saved=saved_inventory_groups(ROOT,['TX','GA'],qualified['records'],[],targets,'GA',ga)
    assert set(saved)=={tx_group,ga_group}
    assert saved[tx_group]==grouped(tx['matched'])[tx_group]
    assert saved[ga_group]==grouped(ga['inventory'])[ga_group]


def test_coverage_cache_contains_only_small_summaries():
    summaries,coverage,errors=inventory_catalog(ROOT,['TX','GA'],[],[])
    assert not errors and set(coverage)=={'TX','GA'}
    assert summaries['TX']['count']==19193
    assert summaries['GA']['phone']>=110
    assert all(value is None or type(value) is int for summary in summaries.values() for value in summary.values())


def test_manual_evidence_wins_and_matches_previous_pipeline():
    qualified,_=load_qualified(ROOT/'data')
    raw,_,_=load_fuel([ROOT/'data/fuel/GA.json.gz'])
    target=raw[0]['facility_id']
    events=[dict(kind='enrichment',target='GA',payload={'updates':[{'facility_id':target,'fields':{'phone':'404-234-9876','phone_role':'Manually sourced business contact'}}]})]
    expected=apply_people(apply_enrichment(raw,events),events)
    expected=apply_supplements(expected,ROOT/'data/contacts/missing-only.json')
    view=state_views(ROOT,'GA',qualified['records'],events)
    for old,new in zip(expected,view['inventory']):
        assert {k:v for k,v in new.items() if k!='checked_at'}=={k:v for k,v in old.items() if k!='checked_at'}
    assert view['inventory'][0]['phone']=='404-234-9876'


def test_corrupt_or_absent_state_keeps_qualified_and_other_states(tmp_path):
    (tmp_path/'data/fuel').mkdir(parents=True)
    (tmp_path/'data/fuel/GA.json.gz').write_bytes(b'broken')
    assert 'GA' in state_views(tmp_path,'GA',[],[])['errors']
    assert not state_views(tmp_path,'ZZ',[],[])['inventory']
    assert state_views(ROOT,'TX',[],[])['inventory']


def test_reviewed_portfolio_with_sites_in_multiple_states_is_not_truncated(monkeypatch):
    import state_data
    def row(code,fid):return dict(state=code,facility_id=fid,entity_id=fid,reviewed_group_id='reviewed-multi-state')
    tx=row('TX','1');ga=row('GA','2')
    views={'TX':dict(inventory=[tx],matched=[tx]),'GA':dict(inventory=[ga],matched=[ga])}
    monkeypatch.setattr(state_data,'state_views',lambda root,code,qualified,events:views[code])
    result=saved_inventory_groups(ROOT,['TX','GA'],[],[],{'reviewed-multi-state'},'TX',views['TX'])
    assert result['reviewed-multi-state']==[tx,ga]
