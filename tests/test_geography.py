import json
import sys
from pathlib import Path
ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT))
from geography import area_options, has_matched_records

def test_directory_does_not_claim_matching_coverage():
    directory = json.loads((ROOT/'data/areas.json').read_text())
    records = json.loads((ROOT/'data/dataset.json').read_text())['records']
    counties = area_options(directory, records, 'TX', 'county')
    assert len(counties) == 254
    assert {'Dallas','Travis','Harris','Bexar'}.issubset(counties)
    assert 'San Antonio' in area_options(directory, records, 'TX', 'city')
    assert has_matched_records(records, 'TX', 'county', 'Harris')
    assert not has_matched_records(records, 'TX', 'county', 'Dallas')
    assert 'Phoenix' in area_options(directory, records, 'AZ', 'city')
    assert not has_matched_records(records, 'AZ', 'city', 'Phoenix')

def test_postal_city_is_retained_and_case_duplicates_are_removed():
    directory = {'states':{'TX':{'cities':['Houston']}}}
    records = [{'state':'TX','city':'HOUSTON'}, {'state':'TX','city':'Postal name'}]
    assert area_options(directory,records,'TX','city') == ['Houston','Postal name']
