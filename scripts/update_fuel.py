"""Refresh each state independently; atomic files and last-good data on failure."""
import argparse
import gzip
import hashlib
import json
import os
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from inventory import consolidate
from catalog import validate_fuel_bundle
from fuel_sources import ADAPTERS

def atomic_json(target, data, compressed=False):
    target.parent.mkdir(parents=True,exist_ok=True)
    raw=json.dumps(data,ensure_ascii=False,separators=(',',':')).encode()
    if compressed: raw=gzip.compress(raw,mtime=0)
    with tempfile.NamedTemporaryFile('wb',dir=target.parent,delete=False,suffix='.tmp') as f:
        f.write(raw); temp=f.name
    os.replace(temp,target)

def refresh(code,cache,out,allow_count_drop=False):
    now=datetime.now(timezone.utc).isoformat();target=out/(code+'.json.gz');state_cache=cache/code;state_cache.mkdir(parents=True,exist_ok=True)
    try:
        issues={};records=consolidate(ADAPTERS[code](state_cache),issues)
        if len(records)<10: raise ValueError('Unexpectedly small fuel inventory')
        if code=='TN':
            issues.update(county_exact=sum(r.get('county_geocode_match')=='Census Exact' for r in records),county_non_exact=sum(r.get('county_geocode_match')=='Census Non_Exact' for r in records),county_unresolved=sum(not r.get('county') for r in records))
        if any(r['state']!=code for r in records): raise ValueError('Adapter returned wrong state')
        previous=json.loads(gzip.decompress(target.read_bytes())) if target.exists() else {}
        if not allow_count_drop and len(records)<len(previous.get('records',[]))*0.7: raise ValueError('More than 30% of facilities disappeared; previous data retained for review')
        source=json.loads((ROOT/'data/states.json').read_text())[code]['fuel_url']
        for r in records:r.update(fuel_source=source,checked_at=now[:10],phone_role={'TX':'Registered operator contact','MS':'Registered tank owner contact','OK':'Facility contact','AL':'Registered permittee contact'}.get(code,'Source contact; role unconfirmed'))
        bundle=dict(records=records,metadata=dict(state=code,retrieved_at=now,source=source,record_count=len(records),scope='Registered fuel facilities; retail and real estate ownership may be unconfirmed',quality=issues,schema_version=1))
        validate_fuel_bundle(bundle,code)
        if previous:
            for field in ['operator','tank_owner','phone']:
                old=sum(bool(r.get(field)) for r in previous.get('records',[]));new=sum(bool(r.get(field)) for r in records)
                if old>=100 and new<old*0.7:raise ValueError('Unexpected loss of '+field+' data; previous snapshot retained')
        atomic_json(target,bundle,True)
        return code,dict(status='connected',**bundle['metadata'])
    except Exception as exc:
        return code,dict(status='update_failed' if target.exists() else 'not_connected',attempted_at=now,error=type(exc).__name__+': '+str(exc)[:240],prior_data_retained=target.exists())

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--states',nargs='+',default=list(ADAPTERS));parser.add_argument('--cache',type=Path,required=True);parser.add_argument('--output',type=Path,default=ROOT/'data/fuel');parser.add_argument('--allow-count-drop',nargs='*',default=[],help='Manual reviewed definition change only; never enabled by scheduled refresh');args=parser.parse_args()
    report_path=args.output/'refresh.json';report=json.loads(report_path.read_text()) if report_path.exists() else {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        jobs=[pool.submit(refresh,code,args.cache,args.output,code in args.allow_count_drop) for code in args.states]
        for job in as_completed(jobs):
            code,result=job.result();report[code]=result;print(code,result.get('status'),result.get('record_count',result.get('error')),flush=True)
    atomic_json(report_path,report)
    if any(report[c]['status']!='connected' for c in args.states):sys.exit(1)

if __name__=='__main__':main()
