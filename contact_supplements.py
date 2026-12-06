"""Add public contact evidence to empty fields without modifying source or saved data."""
import json
import re
from collections import defaultdict
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

from core import norm


def address_key(value):
    aliases = {'STREET':'ST', 'ROAD':'RD', 'AVENUE':'AVE', 'DRIVE':'DR',
               'HIGHWAY':'HWY', 'BOULEVARD':'BLVD', 'LANE':'LN', 'COURT':'CT',
               'PARKWAY':'PKWY', 'CIRCLE':'CIR', 'NORTH':'N', 'SOUTH':'S',
               'EAST':'E', 'WEST':'W', 'NORTHEAST':'NE', 'NORTHWEST':'NW',
               'SOUTHEAST':'SE', 'SOUTHWEST':'SW'}
    return ' '.join(aliases.get(w,w) for w in re.findall(r'[A-Z0-9]+',str(value).upper()))


def phone(value):
    # One public US business number only; reject ambiguous lists and extensions.
    digits=re.sub(r'\D','',str(value or ''))
    if len(digits)==11 and digits[0]=='1':digits=digits[1:]
    if len(digits)!=10 or digits[0] not in '23456789' or digits[3] not in '23456789' or digits[3:6]=='555':return ''
    return f'({digits[:3]}) {digits[3:6]}-{digits[6:]}'


def email(value):
    value=str(value or '').strip().lower()
    return value if re.fullmatch(r'[a-z0-9._%+\-]+@[a-z0-9.\-]+\.[a-z]{2,}',value) and not value.endswith(('@example.com','@example.org')) else ''


def valid_contact(c):
    if not isinstance(c,dict):return False
    if any(not isinstance(c.get(k),str) or not c[k].strip() for k in ['state','facility_id','address','city','source','checked_at','role']):return False
    try:source=urlparse(c['source'])
    except ValueError:return False
    if source.scheme!='https' or not source.hostname or source.username or source.password:return False
    try:date.fromisoformat(c['checked_at'])
    except ValueError:return False
    return bool(phone(c.get('phone')) or email(c.get('email')))


def match_listings(records,elements,state,checked_at):
    """Exact city and normalized street address; reject ambiguous facility identities."""
    index=defaultdict(list)
    for r in records:
        if r['state']==state and r.get('retail_fuel') is not False:
            index[(address_key(r['address']),norm(r['city']))].append(r)
    contacts=[]
    for obj in elements:
        t=obj.get('tags',{})
        if t.get('amenity')!='fuel' or not t.get('addr:housenumber') or not t.get('addr:street') or not t.get('addr:city'):continue
        if t.get('addr:state') and norm(t['addr:state']) not in {state,{'TX':'TEXAS','GA':'GEORGIA','MS':'MISSISSIPPI'}.get(state,state)}:continue
        tel=phone(t.get('contact:phone') or t.get('phone'));mail=email(t.get('contact:email') or t.get('email'))
        if not(tel or mail):continue
        street=t['addr:housenumber']+' '+t['addr:street']
        matches=index.get((address_key(street),norm(t['addr:city'])),[])
        if len(matches)!=1:continue
        r=matches[0]
        if t.get('addr:postcode') and r.get('zip') and t['addr:postcode'][:5]!=r['zip'][:5]:continue
        if obj.get('type') not in {'node','way','relation'} or not isinstance(obj.get('id'),int):continue
        contacts.append(dict(state=state,facility_id=r['facility_id'],station=r['station'],address=r['address'],city=r['city'],
            phone=tel,email=mail,source=f"https://www.openstreetmap.org/{obj['type']}/{obj['id']}",
            checked_at=checked_at,role='Public station/business listing; owner unconfirmed',confidence='Likely address match; not call-confirmed',
            match_basis='Unique facility with matching street address, city and state',listing_name=t.get('name','')))
    return contacts


def apply_supplements(records,path):
    """Copy changed rows only. Existing values, ownership and identities always win."""
    result=list(records)
    try:
        bundle=json.loads(Path(path).read_text(encoding='utf8'))
        contacts=bundle.get('contacts',[])
        if not isinstance(contacts,list):return result
    except (OSError,ValueError,AttributeError):return result
    by_id=defaultdict(list)
    for c in contacts:
        if valid_contact(c):by_id[(c['state'],c['facility_id'])].append(c)
    for index,original in enumerate(result):
        r=original
        evidence=[c for c in by_id.get((r['state'],r['facility_id']),[]) if address_key(c['address'])==address_key(r['address']) and norm(c['city'])==norm(r['city'])]
        added=[]
        for field,clean in [('phone',phone),('email',email)]:
            if r.get(field) is not None and str(r[field]).strip():continue
            values={clean(c.get(field)) for c in evidence if clean(c.get(field))}
            if len(values)!=1:continue
            if r is original:
                r=dict(original);result[index]=r
            value=next(iter(values));r[field]=value
            added.extend(dict(c,added_field=field,added_value=value) for c in evidence if clean(c.get(field))==value)
        if added:r['supplemental_evidence']=list(r.get('supplemental_evidence',[]))+added
    return result


def supplemental_phone_source(site):
    return '; '.join(dict.fromkeys(c['role']+' · '+c['source'] for c in site.get('supplemental_evidence',[]) if c.get('added_field')=='phone' and c.get('added_value')==site.get('phone')))
