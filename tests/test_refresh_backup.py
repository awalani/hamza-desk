import copy
import json
import sys
import zipfile
from datetime import datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts'))
from core import latest
from storage import LocalStore, SheetStore, HEADERS, make_event, missing_backup_events, ensure_sheet_header
from update_data import publish, enrich
from refresh_texas import build


def test_failed_refresh_keeps_previous_dataset(tmp_path):
    target = tmp_path / 'dataset.json'
    target.write_text('previous dataset')
    record = json.loads((ROOT / 'data/prospects.json').read_text())[0]
    with pytest.raises(ValueError):
        publish({'records': [record], 'evidence': {}}, target)
    assert target.read_text() == 'previous dataset'
    key = ':'.join(record[k] for k in ['state', 'facility_id', 'entity_id'])
    publish({'records': [record], 'evidence': {key: {'id': key}}}, target)
    assert json.loads(target.read_text())['records'] == [record]


def test_annotations_only_follow_same_entity_and_parcel():
    record = json.loads((ROOT / 'data/prospects.json').read_text())[0]
    prior = dict(record, people=[{'name': 'Reviewed person'}], group_station_count=3,
                 group_note='Reviewed link.', checked_at='2026-10-01')
    fresh = dict(record, people=[], group_station_count=None)
    result = enrich([copy.deepcopy(fresh)], [prior])[0]
    assert result['people'] == prior['people']
    again = enrich([copy.deepcopy(fresh)], [result])[0]
    assert again['group_note'] == result['group_note']
    moved = dict(fresh, property_account='different parcel')
    assert enrich([moved], [prior])[0]['people'] == []


def test_restore_retries_skip_duplicates_and_old_notes_do_not_replace_new(tmp_path):
    old = make_event('prospect', 'TX:test', {'status': 'Saved', 'notes': 'old'})
    old['created_at'] = '2026-10-01T00:00:00+00:00'
    new = make_event('prospect', 'TX:test', {'status': 'Contacted', 'notes': 'new'})
    store = LocalStore(tmp_path / 'history.sqlite')
    store.append(new)
    for event in missing_backup_events([old], store.read()):
        store.append(event)
    assert missing_backup_events([old], store.read()) == []
    ordered = sorted(store.read(), key=lambda e: datetime.fromisoformat(e['created_at']))
    assert latest(ordered)['TX:test']['notes'] == 'new'
    conflict = dict(old, payload={'status': 'Saved', 'notes': 'changed'})
    with pytest.raises(ValueError):
        missing_backup_events([conflict], store.read())


def test_whole_backup_validates_before_any_restore():
    valid = make_event('prospect', 'TX:test', {'status': 'Saved', 'notes': 'hello'})
    invalid = make_event('prospect', 'TX:bad', {'status': 'unrecognized'})
    with pytest.raises(ValueError):
        missing_backup_events([valid, invalid], [])


def test_sheet_retry_uses_same_id_and_raw_cells():
    class FakeSheet:
        def __init__(self):
            self.rows = [HEADERS]
            self.options = []

        def get_all_values(self):
            return self.rows

        def append_row(self, row, **options):
            self.rows.append(row)
            self.options.append(options)

        def col_values(self, col):  # v3 phase 1: the duplicate check reads column A, then only a matching row
            return [r[col - 1] for r in self.rows]

        def row_values(self, number):
            return self.rows[number - 1]

    store = SheetStore.__new__(SheetStore)
    store.sheet = FakeSheet()
    event = make_event('prospect', 'TX:test', {'status': 'Saved', 'notes': '=malicious_formula()'})
    store.append(event)
    store.append(event)
    assert store.read() == [event]
    assert store.sheet.options == [{'value_input_option': 'RAW'}]


@pytest.mark.parametrize('blank', [[], [[]], [['', '', '']], [[], ['', '']]])
def test_new_sheet_header_handles_google_empty_row_formats(blank):
    class BlankSheet:
        def get_all_values(self):
            return blank

        def update(self, **kwargs):
            self.written = kwargs

    sheet = BlankSheet()
    ensure_sheet_header(sheet)
    assert sheet.written == dict(range_name='A1:E1', values=[HEADERS], value_input_option='RAW')


def test_existing_unexpected_sheet_data_is_never_overwritten():
    class ExistingSheet:
        def get_all_values(self):
            return [['Existing notes']]

        def update(self, **kwargs):
            raise AssertionError('Existing data must not be overwritten.')

    with pytest.raises(ValueError):
        ensure_sheet_header(ExistingSheet())


@pytest.mark.parametrize('second_zip,expected', [('77001', 0), ('77002', 1)])
def test_property_join_rejects_ambiguous_parcels_and_cross_zip_addresses(tmp_path, second_zip, expected):
    def fixed(length, fields):
        line = [' '] * length
        for start, value in fields.items():
            line[start-1:start-1+len(value)] = value
        return ''.join(line) + '\n'

    (tmp_path / 'pst_fac.txt').write_text(fixed(1318, {24:'123456',30:'TEST STATION',90:'RETAIL',130:'ACTIVE',163:'1',171:'100 MAIN ST',221:'HOUSTON',253:'77001',553:'HARRIS'}))
    shared = {31:'123456',37:'CN123456789',48:'TEST LLC'}
    (tmp_path / 'pst_own.txt').write_text(fixed(681, shared))
    (tmp_path / 'pst_opr.txt').write_text(fixed(666, shared))
    permit = dict(outlet_state='TX',outlet_county_code='101',outlet_naics_code='447110',outlet_address='100 MAIN ST',outlet_zip_code='77001',outlet_city='HOUSTON',taxpayer_name='TEST LLC',taxpayer_number='123',outlet_name='TEST STATION',outlet_number='1')
    (tmp_path / 'tax-harris.json').write_text(json.dumps([permit]))
    with zipfile.ZipFile(tmp_path / 'hcad.zip', 'w') as archive:
        archive.writestr('real_acct.txt', 'acct\tsite_addr_1\tsite_addr_3\tnew_own_dt\n1\t100 MAIN ST\t77001\t2020\n2\t100 MAIN ST\t'+second_zip+'\t2020\n')
        archive.writestr('owners.txt', 'acct\tname\tpct_own\n1\tTEST LLC\t1\n2\tTEST LLC\t1\n')
    assert len(build(tmp_path)) == expected
