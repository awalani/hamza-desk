import sys,json,gzip
from pathlib import Path
ROOT=Path(__file__).parents[1];sys.path.insert(0,str(ROOT))
from streamlit.testing.v1 import AppTest
from storage import LocalStore

def open_station_leads():
    at = AppTest.from_file(str(ROOT / 'app.py'), default_timeout=30)
    at.session_state['suite_page'] = 'Station Leads'
    return at.run()

def test_single_record_form_validates_and_saves_only_selected_prospect(monkeypatch,tmp_path):
    database=tmp_path/'single.sqlite'
    monkeypatch.setenv('PROSPECT_STORAGE','local')
    monkeypatch.setenv('PROSPECT_LOCAL_DB',str(database))
    at=open_station_leads()
    next(b for b in at.button if b.label=='Find prospects').click().run()
    assert not at.exception
    assert next(s for s in at.selectbox if s.label=='Table view').value=='Calling'
    next(b for b in at.button if b.label=='Open one record').click().run()
    assert not at.exception
    target=next(s for s in at.selectbox if s.label=='Choose a prospect on this page').value
    next(t for t in at.text_area if t.label=='Notes').set_value('Call back after reviewing public records')
    next(t for t in at.text_input if t.label=='Follow-up (MM/DD/YYYY)').set_value('tomorrow')
    next(b for b in at.button if b.label=='Save this record').click().run()
    assert not LocalStore(database).read()
    assert any('MM/DD/YYYY' in e.value for e in at.error)
    next(t for t in at.text_input if t.label=='Follow-up (MM/DD/YYYY)').set_value('01/15/2030')
    next(b for b in at.button if b.label=='Save this record').click().run()
    assert not at.exception
    saved=LocalStore(database).read()
    assert len(saved)==1 and saved[0]['target']==target
    assert saved[0]['payload']['status']=='Saved'
    assert saved[0]['payload']['notes']=='Call back after reviewing public records'
    assert saved[0]['payload']['follow_up']=='2030-01-15'

def test_search_table_and_pending_state(monkeypatch,tmp_path):
    monkeypatch.setenv('PROSPECT_STORAGE','local')
    monkeypatch.setenv('PROSPECT_LOCAL_DB',str(tmp_path/'session.sqlite'))
    at=open_station_leads()
    assert not at.exception
    assert 'Dallas' in at.selectbox[2].options
    at.selectbox[2].select('Dallas').run()
    assert not next(b for b in at.button if b.label=='Find prospects').disabled
    at.selectbox[1].select('County').run()
    assert len(at.selectbox[2].options)==255
    assert 'Travis County' in at.selectbox[2].options
    at.selectbox[2].select('Harris').run()
    assert not next(b for b in at.button if b.label=='Find prospects').disabled
    assert len(at.selectbox[0].options)==10
    next(b for b in at.button if b.label=='Find prospects').click().run()
    assert not at.exception
    assert any('fuel-site leads' in h.value for h in at.subheader)
    assert not at.text_area
    assert any('Source records' in e.label for e in at.expander)
    at.selectbox[0].select('AZ').run()
    assert not next(b for b in at.button if b.label=='Find prospects').disabled
    at.selectbox[1].select('City').run()
    at.selectbox[2].select('Phoenix').run()
    next(b for b in at.button if b.label=='Find prospects').click().run()
    assert any('fuel-site leads' in h.value for h in at.subheader)
    assert not at.exception
    # State changes keep the safe retail-only default and reset unsupported count filters.
    retail_filter=next(c for c in at.checkbox if c.label=='Only source-classified retail facilities')
    assert retail_filter.value
    next(s for s in at.selectbox if s.label=='Known registered sites').select('2–5 known sites').run()
    at.selectbox[0].select('GA').run()
    at.selectbox[2].select('Atlanta').run()
    retail=next(c for c in at.checkbox if c.label=='Only source-classified retail facilities')
    size=next(s for s in at.selectbox if s.label=='Known registered sites')
    assert not retail.disabled and retail.value
    assert size.disabled and size.value=='Any / unknown'
    next(b for b in at.button if b.label=='Find prospects').click().run()
    assert not at.exception
    source=json.loads(gzip.decompress((ROOT/'data/fuel/GA.json.gz').read_bytes()))['records']
    expected=sum(r['city']=='Atlanta' for r in source)
    assert expected>0
    assert any('0 fuel-site leads'==h.value for h in at.subheader)
    assert any('does not label retail status' in i.value for i in at.info)
    retail.uncheck().run()
    next(b for b in at.button if b.label=='Find prospects').click().run()
    assert any(f'{expected:,} fuel-site leads'==h.value for h in at.subheader)

def test_all_connected_state_city_searches(monkeypatch,tmp_path):
    monkeypatch.setenv('PROSPECT_STORAGE','local');monkeypatch.setenv('PROSPECT_LOCAL_DB',str(tmp_path/'matrix.sqlite'))
    at=open_station_leads()
    cities={'TX':'Dallas','TN':'Nashville','GA':'Atlanta','AZ':'Phoenix','NM':'Albuquerque','OK':'Oklahoma City','AR':'Little Rock','LA':'Baton Rouge','AL':'Birmingham','MS':'Jackson'}
    for code,city in cities.items():
        at.selectbox[0].select(code).run();at.selectbox[2].select(city).run()
        if code=='TN':
            assert not next(s for s in at.selectbox if s.label=='Known registered sites').disabled
        next(b for b in at.button if b.label=='Find prospects').click().run()
        assert not at.exception,code
        source=json.loads(gzip.decompress((ROOT/f'data/fuel/{code}.json.gz').read_bytes()))['records']
        expected=sum(r['city']==city and r.get('retail_fuel') is True for r in source)
        assert any(h.value==f'{expected:,} fuel-site leads' for h in at.subheader),code
        if expected:
            assert next(b for b in at.get('download_button') if b.label==f'Download all {expected:,} results')


def test_person_form_saves_sourced_role_and_phone_without_altering_call_status(monkeypatch,tmp_path):
    database=tmp_path/'people.sqlite'
    monkeypatch.setenv('PROSPECT_STORAGE','local')
    monkeypatch.setenv('PROSPECT_LOCAL_DB',str(database))
    at=open_station_leads()
    next(b for b in at.button if b.label=='Find prospects').click().run()
    next(b for b in at.button if b.label=='Open one record').click().run()
    next(t for t in at.text_input if t.label=='Person name').set_value('Example Agent')
    next(t for t in at.text_input if t.label=='Company connected to this person').set_value('Example LLC')
    next(t for t in at.text_input if t.label=='Person / role source link').set_value('https://sos.state.tx.us/example')
    next(s for s in at.selectbox if s.label=='Person role').select('Registered agent')
    next(t for t in at.text_input if t.label=='Public person phone (optional)').set_value('713-555-0123')
    next(s for s in at.selectbox if s.label=='Phone type').select('Cell (source identifies as mobile)')
    next(b for b in at.button if b.label=='Save person and phone').click().run()
    assert not LocalStore(database).read()
    assert any('source link' in e.value for e in at.error)
    next(t for t in at.text_input if t.label=='Phone source link (required if phone supplied)').set_value('https://example.com/contact')
    next(b for b in at.button if b.label=='Save person and phone').click().run()
    assert not at.exception
    events=LocalStore(database).read()
    assert len(events)==1 and events[0]['kind']=='person'
    assert events[0]['payload']['role']=='Registered agent'
    assert events[0]['payload']['phone']=='713-555-0123'
    assert any('Example Agent' in str(c.proto) for c in at.get('component_instance'))
