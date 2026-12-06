"""Build a location directory independently of prospect-data availability."""
import json
import csv
import io
import os
import re
import tempfile
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIPS = dict(zip('AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY PR'.split(),
                '01 02 04 05 06 08 09 10 11 12 13 15 16 17 18 19 20 21 22 23 24 25 26 27 28 29 30 31 32 33 34 35 36 37 38 39 40 41 42 44 45 46 47 48 49 50 51 53 54 55 56 72'.split()))

def clean_name(name, kind):
    base = name.rsplit(', ', 1)[0]
    suffix = r' (County|Parish|Borough|Census Area|Municipality)$' if kind == 'county' else r' (city|town|village|CDP|municipality|borough)$'
    return re.sub(suffix, '', base, flags=re.I)

def fetch(kind):
    filename = 'counties' if kind == 'county' else 'place'
    url = f'https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2026_Gazetteer/2026_Gaz_{filename}_national.zip'
    with urllib.request.urlopen(url, timeout=90) as response:
        raw = response.read()
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        names = [name for name in archive.namelist() if name.endswith('.txt')]
        if len(names) != 1:
            raise ValueError('Unexpected Gazetteer archive members.')
        content = archive.read(names[0]).decode('utf-8-sig')
    delimiter = '|' if content.splitlines()[0].count('|') else '\t'
    table = csv.DictReader(io.StringIO(content), delimiter=delimiter)
    if not {'NAME','USPS','GEOID'}.issubset(table.fieldnames or []):
        raise ValueError('Unexpected Census location fields; old directory retained.')
    return kind, url, list(table)

def update():
    directory = {code:dict(cities=[], counties=[]) for code in FIPS}
    sources = []
    with ThreadPoolExecutor(max_workers=2) as pool:
        for kind, url, rows in pool.map(fetch, ['county','place']):
            sources.append(url)
            field = 'counties' if kind == 'county' else 'cities'
            for row in rows:
                code = row['USPS'].strip()
                if code in directory:
                    directory[code][field].append(clean_name(row['NAME'],kind))
    for state in directory.values():
        for field in ['cities','counties']:
            state[field] = sorted(set(state[field]))
    if len(directory['TX']['counties']) != 254 or 'Houston' not in directory['TX']['cities']:
        raise ValueError('Texas geography validation failed; directory not published.')
    data = dict(metadata=dict(source='US Census 2026 Gazetteer geographic directory',source_urls=sources,
                              retrieved_at=datetime.now(timezone.utc).isoformat(),
                              note='Cities include Census-designated places; station permits may use different postal city names. Geographic listing does not establish prospect coverage.'),states=directory)
    target = ROOT / 'data/areas.json'
    with tempfile.NamedTemporaryFile('w',dir=target.parent,delete=False,encoding='utf8',suffix='.tmp') as handle:
        json.dump(data,handle,indent=2); temporary=handle.name
    os.replace(temporary,target)
    print(json.dumps({code:{field:len(directory[code][field]) for field in ['counties','cities']} for code in json.loads((ROOT/'data/states.json').read_text())}))

if __name__ == '__main__':
    update()
