"""Build a separate, additive contact file from cached public station listings."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from catalog import load_fuel
from contact_supplements import match_listings,apply_supplements,valid_contact


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--cache',type=Path,required=True)
    args=parser.parse_args()
    rows,_,errors=load_fuel([ROOT/'data/fuel'/f'{st}.json.gz' for st in ['TX','GA','MS']])
    if errors:raise ValueError('Existing fuel snapshots failed validation')
    target=ROOT/'data/contacts/missing-only.json'
    previous=json.loads(target.read_text(encoding='utf8')) if target.exists() else {}
    contacts=list(previous.get('contacts',[]));sources={};checked=datetime.now(timezone.utc).date().isoformat()
    reviewed=ROOT/'data/contacts/reviewed-business.json'
    if reviewed.exists():contacts.extend(json.loads(reviewed.read_text(encoding='utf8')).get('contacts',[]))
    for state in ['TX','GA','MS']:
        path=args.cache/(state+'-osm.json')
        if not path.exists():raise ValueError('Missing complete source extract: '+state)
        extract=json.loads(path.read_text(encoding='utf8'))
        contacts.extend(match_listings(rows,extract['elements'],state,checked))
        sources[state]={'source':extract.get('extract_source',''),'source_date':extract.get('source_date',''),
                        'fuel_listings':len(extract['elements']),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
    unique={}
    for c in contacts:
        if valid_contact(c):unique[tuple(c.get(k,'') for k in ['state','facility_id','address','city','source','phone','email'])]=c
    target.parent.mkdir(parents=True,exist_ok=True)
    bundle={'schema_version':1,'checked_at':checked,'license':'OpenStreetMap-derived entries: ODbL 1.0; reviewed company facts retain linked attribution',
            'attribution':'https://www.openstreetmap.org/copyright','sources':sources,
            'scope':'Missing public business phone/email only; no ownership or direct-person verification',
            'contacts':list(unique.values())}
    temp=target.with_suffix('.tmp');temp.write_text(json.dumps(bundle,ensure_ascii=False,indent=2)+'\n',encoding='utf8');temp.replace(target)
    enriched=apply_supplements(rows,target);counts={}
    for state in ['TX','GA','MS']:
        pairs=[(a,b) for a,b in zip(rows,enriched) if a['state']==state]
        counts[state]={field:sum(not str(a.get(field) or '').strip() and bool(b.get(field)) for a,b in pairs) for field in ['phone','email']}
    print(json.dumps({'new_missing_fields':counts,'evidence_entries':len(unique)},indent=2))


if __name__=='__main__':main()
