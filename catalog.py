"""Validate and isolate state snapshots so one bad file cannot break every search."""
import gzip
import json
import zlib
from datetime import datetime
from core import station_count, public_source, validate_import

def validate_fuel_bundle(bundle,code):
    if not isinstance(bundle,dict) or not isinstance(bundle.get('metadata'),dict):raise ValueError('Invalid snapshot envelope')
    rows=bundle.get('records');meta=bundle.get('metadata',{})
    if not isinstance(rows,list) or not rows or meta.get('state')!=code or meta.get('record_count')!=len(rows):raise ValueError('State snapshot count or identity is invalid')
    if datetime.fromisoformat(meta['retrieved_at']).tzinfo is None:raise ValueError('Snapshot retrieval date lacks a timezone')
    seen=set()
    for r in rows:
        if not isinstance(r,dict) or r.get('state')!=code:raise ValueError('Snapshot contains another state')
        for field in ['facility_id','entity_id','station','address','city','county','operator','property_owner']:
            if not isinstance(r.get(field),str):raise ValueError('Snapshot has an invalid '+field)
        if not r['facility_id'] or not r['station'] or not r['address'] or not r['city']:raise ValueError('Snapshot has an incomplete location')
        if r['facility_id'] in seen:raise ValueError('Snapshot repeats a facility ID')
        seen.add(r['facility_id'])
        if r.get('inventory_only') is not True or r['property_owner'] or r.get('ownership_match')!='unconfirmed':raise ValueError('Fuel-only snapshot claims ownership verification')
        if r.get('retail_fuel') is not None and type(r['retail_fuel']) is not bool:raise ValueError('Invalid retail status')
        if any(r.get(k) is not None for k in ['entity_station_count','group_station_count']) and station_count(r) is None:raise ValueError('Invalid station count')
        if not public_source(r.get('fuel_source','')):raise ValueError('Snapshot lacks its official source page')
        if r.get('county_source') and not public_source(r['county_source']):raise ValueError('Snapshot county lookup source is not an official HTTPS source')
    return bundle

def load_fuel(paths):
    records=[];coverage={};errors={}
    for path in paths:
        code=path.name.split('.')[0]
        try:
            bundle=validate_fuel_bundle(json.loads(gzip.decompress(path.read_bytes())),code)
            records.extend(bundle['records']);coverage[code]=bundle['metadata']
        except (ValueError,TypeError,KeyError,OSError,EOFError,zlib.error):
            errors[code]='Snapshot could not be validated. Other states remain available.'
    return records,coverage,errors

def load_qualified(directory):
    try:
        path=directory/'dataset.json'
        bundle=json.loads(path.read_text(encoding='utf8')) if path.exists() else dict(records=json.loads((directory/'prospects.json').read_text(encoding='utf8')),evidence=json.loads((directory/'evidence.json').read_text(encoding='utf8')))
        validate_import(bundle['records'])
        expected={':'.join(r[k] for k in ['state','facility_id','entity_id']) for r in bundle['records']}
        if len(expected)!=len(bundle['records']) or expected!=set(bundle['evidence']):raise ValueError('Matched evidence is incomplete')
        return bundle,None
    except (ValueError,TypeError,KeyError,OSError):
        return dict(records=[],evidence={}), 'Matched ownership records could not be validated. Fuel inventories and saved history remain available.'
