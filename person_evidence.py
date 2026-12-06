"""Sourced people evidence is separate from company and property ownership."""
from datetime import date
from urllib.parse import urlparse
from core import public_phone

ROLES = ['Owner', 'Member', 'Manager', 'Officer', 'Registered agent', 'Regulatory contact', 'Other / unconfirmed']
PHONE_TYPES = ['Unknown', 'Cell (source identifies as mobile)', 'Office / business']
PORTRAIT_FIELDS = ('photo_url', 'photo_source', 'photo_confirmed')

def validate_person(person):
    if not isinstance(person, dict) or any(not isinstance(v,str) for v in person.values()):
        raise ValueError('Person evidence must contain text fields.')
    if not person.get('name','').strip() or not person.get('company','').strip():
        raise ValueError('Enter the person name and the company they are connected to.')
    if person.get('role') not in ROLES or person.get('phone_type') not in PHONE_TYPES:
        raise ValueError('Choose a person role and phone type.')
    if person.get('confidence') not in ['Likely', 'Verified in cited record']:
        raise ValueError('Choose an evidence label.')
    for key in ['source','phone_source']:
        if key=='phone_source' and not person.get('phone'):continue
        p=urlparse(person.get(key,''))
        if p.scheme!='https' or not p.hostname or p.username or p.password:
            raise ValueError('Add an HTTPS source link for the person and any phone number.')
    if any(person.get(key) for key in PORTRAIT_FIELDS):
        if person['confidence'] != 'Verified in cited record' or person.get('photo_confirmed') != 'yes':
            raise ValueError('Only attach a portrait after verifying the name and company on its source page.')
        for key in ('photo_url','photo_source'):
            link = urlparse(person.get(key, ''))
            if link.scheme != 'https' or not link.hostname or link.username or link.password:
                raise ValueError('Add the HTTPS portrait image URL and the public profile page that identifies the person.')
    if person.get('phone') and not public_phone(person['phone']):
        raise ValueError('Enter a complete public phone number, or leave it blank.')
    if date.fromisoformat(person.get('checked_at','')).isoformat()!=person['checked_at']:
        raise ValueError('Use YYYY-MM-DD for the evidence date.')
    if any(len(v)>2000 for v in person.values()):raise ValueError('Person evidence is too long.')
    return person

def apply_people(records,events):
    additions={}
    for event in events:
        if event.get('kind')=='person':
            p=validate_person(event['payload'])
            additions.setdefault(event['target'],{})[(p['name'].casefold(),p['company'].casefold(),p['role'])]=p
    for row in records:
        if not row.get('people') and row.get('regulatory_contact'):
            row['people']=[dict(name=name.strip(),company=row.get('regulatory_organization') or 'Company relationship unconfirmed',role='Regulatory contact',confidence='Contact listed; company ownership unconfirmed',source=row.get('contact_source') or row.get('fuel_source','')) for name in row['regulatory_contact'].split('; ') if name.strip()]
        people=additions.get(row['state']+':'+row['facility_id'],{})
        if people:
            keys={(p['name'].casefold(),p['company'].casefold(),p['role']) for p in people.values()}
            existing=[p for p in row.get('people',[]) if (p['name'].casefold(),p.get('company','').casefold(),p['role']) not in keys]
            row['people']=existing+list(people.values())
    return records

def activity(site):
    if site.get('history_snapshot'):return 'Unknown (saved snapshot)'
    if site.get('facility_active') is True:return 'Active (registered)'
    if site.get('facility_active') is False:return 'Inactive (registered)'
    status=site.get('facility_status','').lower()
    if 'certificate' in status:return 'Unknown (certificate only)'
    if 'inactive' in status:return 'Inactive (registered)'
    if 'in-use' in status or 'in use' in status or status in ['active','open']:return 'Active / in-use record'
    return 'Unknown'
