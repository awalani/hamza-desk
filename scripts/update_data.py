"""Download and publish a complete, validated Harris County dataset atomically.

Run from the app directory: python scripts/update_data.py --download-dir raw
The app reads only the last complete dataset; interrupted downloads cannot replace it.
"""
import argparse
import hashlib
import json
import os
import sys
import tempfile
import urllib.parse
import urllib.request
from datetime import datetime,timezone
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from core import validate_import
from refresh_texas import build

def get_json(url):
    with urllib.request.urlopen(url,timeout=90) as response:
        data=response.read()
    return json.loads(data)

def download(url,target):
    target.parent.mkdir(parents=True,exist_ok=True)
    part=target.with_suffix(target.suffix+'.part')
    digest=hashlib.sha256();length=0
    req=urllib.request.Request(url,headers={'User-Agent':'StationProspects/1.0 public-record-refresh'})
    with urllib.request.urlopen(req,timeout=120) as response,part.open('wb') as output:
        expected=response.headers.get('Content-Length')
        modified=response.headers.get('Last-Modified')
        while block:=response.read(1024*1024):
            output.write(block);digest.update(block);length+=len(block)
    if length==0 or (expected and length!=int(expected)):
        raise ValueError(f'Incomplete download: {target.name}; prior dataset retained.')
    os.replace(part,target)
    return dict(url=url,bytes=length,sha256=digest.hexdigest(),retrieved_at=datetime.now(timezone.utc).isoformat(),last_modified=modified)

def download_tax(target):
    where="outlet_state='TX' AND outlet_county_code='101' AND outlet_naics_code in('447110','447190','457110','457120')"
    count_url='https://data.texas.gov/resource/jrea-zgmq.json?'+urllib.parse.urlencode({'$select':'count(*)','$where':where})
    expected=int(get_json(count_url)[0]['count'])
    records=[];offset=0
    while True:
        url='https://data.texas.gov/resource/jrea-zgmq.json?'+urllib.parse.urlencode({'$where':where,'$limit':2000,'$offset':offset,'$order':'taxpayer_number,outlet_number'})
        page=get_json(url);records.extend(page)
        if len(page)<2000:break
        offset+=len(page)
        if offset>200000:raise ValueError('Unexpected permit count; dataset was not published.')
    if len(records)!=expected:raise ValueError('Permit count changed or retrieval was truncated; retry the update.')
    target.write_text(json.dumps(records),encoding='utf8')
    return dict(url=count_url,records=len(records),retrieved_at=datetime.now(timezone.utc).isoformat(),sha256=hashlib.sha256(target.read_bytes()).hexdigest())

def enrich(records, previous):
    old={(r['state'],r['facility_id'],r['entity_id']):r for r in previous}
    for r in records:
        prior=old.get((r['state'],r['facility_id'],r['entity_id']))
        if not prior:continue
        # Preserve dated reviewed annotations only when both the entity and parcel match.
        if prior.get('property_account')!=r.get('property_account'):continue
        for key in ['people','management_source','reviewed_group_id','group_station_count','group_confidence','group_note','corporate_chain']:
            if key in prior:r[key]=prior[key]
        if r.get('group_station_count'):
            r['group_station_count']=max(r['entity_station_count'],r['group_station_count'])
            r['group_review_date']=prior.get('group_review_date',prior.get('checked_at','unknown'))
            r['group_note']=r.get('group_note','').split(' Review carried forward from ')[0]+' Review carried forward from '+r['group_review_date']+'; not refreshed automatically.'
    return records

def publish(bundle,target):
    validate_import(bundle['records'])
    if not bundle['records']:raise ValueError('Empty refresh rejected; existing dataset retained.')
    expected={r['state']+':'+r['facility_id']+':'+r['entity_id'] for r in bundle['records']}
    if expected!=set(bundle['evidence']):raise ValueError('Evidence and records do not match.')
    if len(expected)!=len(bundle['records']):raise ValueError('Duplicate station/entity records in refresh.')
    target.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile('w',dir=target.parent,encoding='utf8',delete=False,suffix='.tmp') as out:
        json.dump(bundle,out,indent=2);temp=out.name
    os.replace(temp,target)

def update(download_dir,use_existing=False):
    download_dir.mkdir(parents=True,exist_ok=True)
    manifest={}
    if not use_existing:
        for suffix in ['fac','own','opr']:
            url=f'https://www.tceq.texas.gov/assets/public/admin/data/docs/pst_{suffix}.txt'
            manifest['pst_'+suffix]=download(url,download_dir/('pst_'+suffix+'.txt'))
        year=datetime.now(timezone.utc).year
        # Official annual archive path. The interactive catalog can reject automation.
        # A missing annual archive fails the run and leaves the published dataset intact.
        url=f'https://download.hcad.org/data/CAMA/{year}/Real_acct_owner.zip'
        manifest['hcad']=download(url,download_dir/'hcad.zip')
    else:
        for name in ['pst_fac.txt','pst_own.txt','pst_opr.txt','hcad.zip']:
            if not (download_dir/name).is_file():raise ValueError('Missing cached source: '+name)
            manifest[name]=dict(cache_reused=True,source_date='Existing snapshot; not redownloaded')
    manifest['permits']=download_tax(download_dir/'tax-harris.json')
    evidence={};records=build(download_dir,evidence)
    if not records:raise ValueError('No new Harris County matches; prior dataset retained')
    oldpath=ROOT/'data'/'dataset.json'
    prior_bundle=json.loads(oldpath.read_text()) if oldpath.exists() else {}
    previous=prior_bundle.get('records',json.loads((ROOT/'data'/'prospects.json').read_text()))
    previous_harris=[r for r in previous if r['state']=='TX' and r.get('county','').upper()=='HARRIS']
    if len(previous_harris)>=10 and len(records)<len(previous_harris)*0.7:raise ValueError('Unexpected fall in Harris ownership matches; prior dataset retained for review')
    records=enrich(records,previous)
    now=datetime.now(timezone.utc).isoformat()
    for e in evidence.values():e['Processing run']=now
    # A Harris refresh may replace Harris matches only; other regions are retained.
    retained=[r for r in previous if r['state']!='TX' or r.get('county','').upper()!='HARRIS']
    for r in retained:
        key=':'.join(r[k] for k in ['state','facility_id','entity_id'])
        if key not in prior_bundle.get('evidence',{}):raise ValueError('Prior regional evidence missing; refusing to erase or mislabel it')
        evidence[key]=prior_bundle['evidence'][key]
    records=retained+records
    bundle=dict(records=records,evidence=evidence,metadata=dict(refreshed_at=now,coverage='Harris County, Texas',sources=manifest,city_definition='Permit outlet city; not a municipal-boundary GIS test',portfolio_scope='Texas registered active facilities; related-company links may be incomplete'))
    publish(bundle,ROOT/'data'/'dataset.json')
    return bundle

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--download-dir',type=Path,required=True);parser.add_argument('--use-existing-raw',action='store_true',help='Development only: reuse existing TCEQ/HCAD snapshots, but fetch current Harris permits.')
    args=parser.parse_args();bundle=update(args.download_dir,args.use_existing_raw)
    print(json.dumps({'records':len(bundle['records']),'cities':sorted({r['city'] for r in bundle['records']}),'coverage':bundle['metadata']['coverage']}))
