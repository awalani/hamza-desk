"""Table presentation and edits, independent of Streamlit."""
import json
from core import STATUSES, station_count, known_party, public_phone
from urllib.parse import urlencode
from person_evidence import activity
from contact_supplements import supplemental_phone_source
from date_display import display_dates, follow_up_iso

EDITABLE = ["Status", "Notes", "Follow-up", "Confirmed phone"]
DATE_COLUMNS = ("Follow-up", "Checked", "Source date", "Contact source date", "UST installation dates", "UST tank details")

def maps_url(site):
    address = ', '.join(str(site.get(k,'')).strip() for k in ['address','city','state','zip'] if str(site.get(k,'')).strip())
    return 'https://www.google.com/maps/search/?' + urlencode({'api':'1','query':address})

def table_rows(groups, history):
    rows=[]
    def party(site):
        for field,label in [('operator','Registered operator'),('tank_owner','Registered tank owner'),('registered_permittee','Registered permittee')]:
            if known_party(site.get(field)):return site[field],label
        return site['station'],'Station name only; party unknown'
    for gid, sites in groups.items():
        r=sites[0];saved=history.get(gid,{})
        count=station_count(r)
        people=[]
        for s in sites:
            people.extend(p['name']+' — '+p['role']+' ('+str(p.get('year','unknown'))+')' for p in s.get('people',[]))
        if not people:
            people=[s.get('regulatory_contact','')+' — regulatory contact' for s in sites if s.get('regulatory_contact')]
        unique=lambda values:'; '.join(dict.fromkeys(v for v in values if v))
        rows.append(dict(_id=gid,Company=unique(party(s)[0] for s in sites),Stations=unique(s['station'] for s in sites),Addresses=unique(s['address'] for s in sites),City=unique(s['city'] for s in sites),County=unique(s.get('county','') for s in sites),State=r['state'],People=unique(people),Phone=unique(s.get('phone','') for s in sites),Email=unique(s.get('email','') for s in sites),**{'Known stations':count if count is not None else 'Unknown','Count confidence':r.get('count_basis','Entity only; group total unverified') if r.get('inventory_only') else 'Likely connected group' if r.get('group_confidence')=='likely' else 'Entity only; group total unverified','Ownership match':r.get('ownership_match','unconfirmed').title(),'Status':saved.get('status','New'),'Notes':saved.get('notes',''),'Follow-up':saved.get('follow_up',''),'Confirmed phone':saved.get('confirmed_phone','')}))
        rows[-1].update({'Registered operator':unique(s.get('operator','') for s in sites) or 'Not supplied','Registered tank owner':unique(s.get('tank_owner','') for s in sites) or 'See matched evidence' if not r.get('inventory_only') else unique(s.get('tank_owner','') for s in sites) or 'Not supplied','Property owner':unique(s.get('property_owner','') for s in sites) or 'Unconfirmed','Retail fuel':'Reported retail' if r.get('retail_fuel') is True else 'Reported non-retail' if r.get('retail_fuel') is False else 'Unconfirmed','Fuel record status':r.get('facility_status','Registered active retail site'),'Checked':r.get('checked_at',''),'Source date':r.get('source_date','See source snapshots')})
        rows[-1]['Maps'] = '\n'.join(dict.fromkeys(maps_url(site) for site in sites))
        persons=[p for site in sites for p in site.get('people',[])]
        rows[-1]['People']=unique(p['name']+' — '+p['role']+(' / '+p['title'] if p.get('title') else '')+' · '+p.get('company','Company unconfirmed')+' · '+p.get('confidence','Role from source; ownership unconfirmed') for p in persons) or unique(people)
        rows[-1]['Cell number']=unique(p['name']+': '+public_phone(p.get('phone','')) for p in persons if p.get('phone_type')=='Cell (source identifies as mobile)' and public_phone(p.get('phone','')))
        rows[-1]['Person phone']=unique(p['name']+': '+public_phone(p.get('phone',''))+' ('+p.get('phone_type','Unknown')+')' for p in persons if public_phone(p.get('phone','')))
        rows[-1]['Person evidence']=unique(p.get('source','') for p in persons)
        rows[-1]['Person phone source']=unique(p.get('phone_source','') for p in persons)
        rows[-1]['Activity']=unique(activity(s) for s in sites)
        rows[-1]['UST installation dates']=unique(s.get('ust_install_dates','') for s in sites) or 'Not supplied'
        rows[-1]['UST tank details']=unique(s.get('ust_tank_details','') for s in sites)
        rows[-1]['Fuel record status']=unique(s.get('facility_status','Active (registered)' if s.get('facility_active') is True else 'Not supplied') for s in sites)
        rows[-1]['Registered permittee']=unique(s.get('registered_permittee','') for s in sites)
        rows[-1]['Business match']=unique(s.get('business_match','') for s in sites)
        rows[-1]['Phone source']='; '.join(dict.fromkeys(supplemental_phone_source(s) or s.get('phone_role',{'TX':'Registered operator contact','MS':'Registered tank owner contact','OK':'Facility contact','AL':'Registered permittee contact'}.get(s['state'],'Source contact; role unconfirmed')) for s in sites))
        rows[-1]['Party role']=unique(party(s)[1] for s in sites)
        rows[-1]['Count role']=r.get('count_role','Operator / reviewed related group')
        rows[-1]['Portfolio class']='Corporate chain (identified)' if r.get('corporate_chain') is True else 'Unknown' if count is None else '1 known registered site' if count==1 else '2–5 known registered sites' if count<=5 else '6+ known registered sites'
        rows[-1]['Corporate status']='Identified corporate chain' if r.get('corporate_chain') is True else 'Not established'
        rows[-1]['Evidence origin']='Saved snapshot; not current' if r.get('history_snapshot') else 'User correction; review source evidence' if r.get('manual_correction') else 'Public source match; likely' if r.get('public_source_match') else 'Public source records'
        rows[-1]['Regulatory contact organization']=unique(s.get('regulatory_organization','') for s in sites)
        rows[-1]['Contact source date']=r.get('contact_source_date','Not supplied')
        rows[-1]['County match']=unique(s.get('county_geocode_match','') for s in sites)
        rows[-1]['Source match basis']=unique(s.get('source_match_confidence','') for s in sites)
        rows[-1]['Public source phone']=rows[-1]['Phone']
        rows[-1]['Phone']=public_phone(rows[-1]['Phone'])
        rows[-1]['Phone quality']='Source contains an incomplete/invalid number; see Public source phone' if rows[-1]['Phone']!=rows[-1]['Public source phone'] else 'Source supplied; not independently verified' if rows[-1]['Phone'] else 'Not supplied'
        if saved.get('confirmed_phone'):
            rows[-1]['Phone']=saved['confirmed_phone'];rows[-1]['Phone source']='Your confirmed phone'
        for field in DATE_COLUMNS:
            rows[-1][field] = display_dates(rows[-1][field])
    return rows

def changes_from_rows(original, edited):
    byid={r['_id']:r for r in original}
    changes=[];seen=set()
    for r in edited:
        gid=r.get('_id')
        if gid not in byid or gid in seen:
            raise ValueError('Table rows changed unexpectedly. Reload the table before saving.')
        seen.add(gid);old=byid[gid]
        values={k:str(r.get(k) or '') for k in EDITABLE}
        if all(str(old.get(k) or '')==values[k] for k in EDITABLE):continue
        if values['Status'] not in STATUSES:raise ValueError('Choose a valid status.')
        if len(values['Notes'])>12000:raise ValueError('Keep each note below 12,000 characters.')
        if len(values['Confirmed phone'])>100:raise ValueError('A phone entry is too long.')
        values['Follow-up'] = follow_up_iso(values['Follow-up'])
        if values['Status']=='New' and old.get('Status')=='New':values['Status']='Saved'
        changes.append(dict(target=gid,payload=dict(status=values['Status'],notes=values['Notes'],follow_up=values['Follow-up'],confirmed_phone=values['Confirmed phone'])))
    return changes

def snapshot_sites(sites):
    fields=['state','facility_id','entity_id','station','address','city','county','zip','operator','tank_owner','registered_permittee','property_owner','property_account','business_account','phone','email','phone_role','entity_station_count','group_station_count','count_basis','count_role','reviewed_group_id','ownership_match','business_match','source_match_confidence','public_source_match','inventory_only','retail_fuel','facility_status','checked_at','source_date','fuel_source','business_source','property_source','regulatory_contact','regulatory_organization','contact_source','contact_source_date','county_source','county_geocode_match']
    fields+=['people','facility_active','ust_install_dates','ust_tank_details','ust_source','supplemental_evidence']
    return json.dumps([{k:r[k] for k in fields if k in r} for r in sites],ensure_ascii=False)

def saved_snapshot(payload):
    try:
        rows=json.loads(payload.get('snapshot','[]'))
        if not isinstance(rows,list) or len(rows)>100:return []
        required=['state','facility_id','entity_id','station','address','city','county','operator','property_owner']
        if any(not isinstance(r,dict) or any(not isinstance(r.get(k),str) for k in required) for r in rows):return []
        for r in rows:
            if any(k in r and not isinstance(r[k],str) for k in ['phone','email','zip','tank_owner','registered_permittee']):return []
            if any(r.get(k) is not None and (type(r[k]) is not int or r[k]<1) for k in ['entity_station_count','group_station_count']):return []
            r['history_snapshot']=True;r['facility_status']='Saved snapshot; current source record unavailable'
        return rows
    except (ValueError,TypeError):return []
