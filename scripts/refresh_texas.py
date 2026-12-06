"""Rebuild Harris County prospects from full downloaded official extracts.

Usage: python scripts/refresh_texas.py --source-dir path/to/downloads
Required: pst_fac.txt, pst_own.txt, pst_opr.txt, tax-harris.json (or tax-houston.json), hcad.zip
"""
import argparse
import collections
import csv
import io
import json
import re
import zipfile
from datetime import datetime, timezone
from pathlib import Path

def norm(s):return re.sub('[^A-Z0-9]','',str(s or '').upper())
def cut(s,a,b):return s[a-1:b].strip()

def build(source, evidence=None):
    if evidence is None:evidence={}
    fac={}
    with (source/'pst_fac.txt').open(errors='replace') as file:
        for s in file:
            if len(s.rstrip('\r\n'))<1318:raise ValueError('Facility extract format changed; recheck official specifications.')
            fac[cut(s,24,29)]=dict(id=cut(s,24,29),name=cut(s,30,89),type=cut(s,90,119),status=cut(s,130,159),ust=int(cut(s,163,166) or 0),address=cut(s,171,220),city=cut(s,221,250),county=cut(s,553,587),zip=cut(s,253,257))
    owners=collections.defaultdict(list);operators=collections.defaultdict(list);counts=collections.defaultdict(set);name_counts=collections.defaultdict(set)
    for role,target in [('own',owners),('opr',operators)]:
        with (source/('pst_'+role+'.txt')).open(errors='replace') as file:
            for s in file:
                if len(s.rstrip('\r\n'))<(681 if role=='own' else 666):raise ValueError('Owner/operator extract format changed.')
                fid=cut(s,31,36)
                r=dict(cn=cut(s,37,47),name=cut(s,48,147))
                if role=='opr':
                    r.update(contact=cut(s,200,214)+' '+cut(s,230,257),phone=cut(s,582,591),email=cut(s,617,666))
                    if fac.get(fid,{}).get('status')=='ACTIVE':
                        counts[r['cn']].add(fid)
                        name_counts[norm(r['name'])].add(fid)
                target[fid].append(r)
    county_file=source/'tax-harris.json'
    county_wide=county_file.exists()
    tax=json.loads((county_file if county_wide else source/'tax-houston.json').read_text(encoding='utf-8-sig'))
    tax_byaddr=collections.defaultdict(list)
    for r in tax:
        location_ok=(r.get('outlet_county_code')=='101' and r.get('outlet_state')=='TX') if county_wide else (r.get('outlet_city')=='HOUSTON' and r.get('outlet_inside_outside_city_limits_indicator')=='Y')
        if location_ok and r.get('outlet_naics_code') in ['447110','447190','457110','457120']:
            tax_byaddr[norm(r['outlet_address'])].append(r)
    candidates=collections.defaultdict(list)
    for fid,f in fac.items():
        if (f['county'],f['status'],f['type'])!=('HARRIS','ACTIVE','RETAIL') or not f['ust']:continue
        if not county_wide and f['city']!='HOUSTON':continue
        for op in operators[fid]:
            if not 1<=len(counts[op['cn']] | name_counts[norm(op['name'])])<=5:continue
            if not any(o['cn']==op['cn'] for o in owners[fid]):continue
            for t in tax_byaddr[norm(f['address'])]:
                if norm(t['taxpayer_name'])==norm(op['name']) and t.get('outlet_zip_code','')[:5]==f['zip']:
                    candidates[norm(f['address'])].append((f,op,t))
    matched=[]
    with zipfile.ZipFile(source/'hcad.zip') as z:
        for p in csv.DictReader(io.TextIOWrapper(z.open('real_acct.txt'),encoding='cp1252',errors='replace'),delimiter='\t'):
            for f,op,t in candidates.get(norm(p['site_addr_1']),[]):
                if p.get('site_addr_3','').strip()[:5]==f['zip']:
                    matched.append((f,op,t,{k:v.strip() for k,v in p.items()}))
        needed={p['acct'] for _,_,_,p in matched};property_owners=collections.defaultdict(list)
        for o in csv.DictReader(io.TextIOWrapper(z.open('owners.txt'),encoding='cp1252',errors='replace'),delimiter='\t'):
            if o['acct'].strip() in needed:property_owners[o['acct'].strip()].append(o)
    # Multiple qualifying parcels at one station need review, not an arbitrary first parcel.
    eligible=[];accounts=collections.defaultdict(set)
    for f,op,t,p in matched:
        owning=next((o for o in property_owners[p['acct']] if norm(o['name'])==norm(op['name']) and float(o['pct_own'])==1),None)
        key=(f['id'],t['taxpayer_number'])
        if owning:
            eligible.append((f,op,t,p,owning))
            accounts[key].add(p['acct'])
    result=[];seen=set()
    for f,op,t,p,owning in eligible:
        key=(f['id'],t['taxpayer_number'])
        if len(accounts[key])!=1 or key in seen:continue
        seen.add(key)
        ph=op['phone'];ph=ph[:3]+'-'+ph[3:6]+'-'+ph[6:] if len(ph)==10 else ph
        result.append(dict(state='TX',city=t['outlet_city'].title(),county='Harris',facility_id=f['id'],entity_id=t['taxpayer_number'],station=t['outlet_name'],address=f['address'],zip=f['zip'],operator=t['taxpayer_name'],property_owner=owning['name'],property_account=p['acct'],regulatory_contact=op['contact'],phone=ph,email=op['email'],facility_active=True,retail_fuel=True,business_active=True,corporate_chain=None,entity_station_count=len(counts[op['cn']] | name_counts[norm(op['name'])]),group_station_count=None,group_confidence='entity-only',ownership_match='strong',common_control_reviewed=False,people=[],fuel_source='https://www.tceq.texas.gov/agency/data/lookup-data/pst-datasets-records.html',property_source='https://hcad.org/pdata/pdata-property-downloads.html',business_source='https://data.texas.gov/Government-and-Taxes/Active-Sales-Tax-Permit-Holders/jrea-zgmq/data/',checked_at=datetime.now(timezone.utc).date().isoformat(),recorded_owner_since=p.get('new_own_dt',''),owner_since_note='HCAD administrative field; not deed-verified',group_note='Related-company research is incomplete; count is a lower bound.'))
        evidence['TX:'+f['id']+':'+t['taxpayer_number']]={'Station':t['outlet_name'],'Address':f['address'],'City':t['outlet_city'].title(),'State':'TX','Fuel facility ID':f['id'],'Fuel customer ID':op['cn'],'Fuel facility status':f['status'],'Active UST count':f['ust'],'Registered tank owner':op['name'],'Registered operator':op['name'],'Business taxpayer ID':t['taxpayer_number'],'Business outlet number':t['outlet_number'],'Permit holder':t['taxpayer_name'],'Permit outlet address':t['outlet_address'],'Property account':p['acct'],'Property owner':owning['name'],'Property address':p['site_addr_1'],'Owner share':'100%','Ownership match':'strong','Owner date reported by HCAD':p.get('new_own_dt',''),'Owner date qualification':'Administrative field; not deed verified'}
    return result

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--source-dir',type=Path,required=True);parser.add_argument('--output',type=Path,default=Path(__file__).resolve().parents[1]/'data'/'texas-refresh-review.json')
    args=parser.parse_args();records=build(args.source_dir)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(records,indent=2),encoding='utf8')
    print(f'{len(records)} matches written for review. Existing prospects.json and reviewed group links were not overwritten.')
