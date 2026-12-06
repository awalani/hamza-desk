"""Fuel inventory is searchable without implying verified land/business ownership."""
from collections import defaultdict
from core import norm, station_count, known_party, public_phone

def consolidate(rows, issues=None):
    sites={}; ambiguous=set(); missing=0
    for row in rows:
        if not all(str(row.get(k,'')).strip() for k in ['state','facility_id','station','address','city']):
            missing+=1
            continue
        key=(row['state'],row['facility_id'])
        if key not in sites: sites[key]=dict(row)
        else:
            old=sites[key]
            for field in ['address','city']:
                if norm(old[field])!=norm(row[field]): ambiguous.add(key)
            for field in ['tank_owner','tank_owner_id','operator','operator_id','registered_permittee','phone','ust_install_dates','ust_tank_details']:
                if old.get(field)!=row.get(field):
                    old[field]='; '.join(sorted(set(v for r in [old,row] for v in str(r.get(field,'')).split('; ') if v)))
    for key in ambiguous: sites.pop(key,None)
    if issues is not None:issues.update(missing_identity_rows_omitted=missing,conflicting_address_facilities_omitted=len(ambiguous))
    roles=[('operator','operator_id','Registered operator'),('tank_owner','tank_owner_id','Registered tank owner'),('registered_permittee',None,'Registered permittee')]
    connections=defaultdict(set)
    def identity(r,field,idfield):
        name=r.get(field,'');identifier=r.get(idfield,'') if idfield else ''
        if not known_party(name) or '; ' in name or '; ' in identifier:return None
        if identifier in {'0','UNKNOWN','N/A'}:identifier=''
        return ('id',identifier) if identifier else ('name',norm(name))
    for key,r in sites.items():
        for field,idfield,label in roles:
            entity=identity(r,field,idfield)
            if entity:connections[(r['state'],field,entity)].add(key)
    result=[]
    for key,r in sorted(sites.items()):
        count=None;basis='Registered party not supplied';role='Unknown'
        for field,idfield,label in roles:
            entity=identity(r,field,idfield)
            r[field+'_site_count']=len(connections[(r['state'],field,entity)]) if entity else None
        for field,idfield,label in roles:
            if not known_party(r.get(field)):continue
            entity=identity(r,field,idfield);role=label
            count=r[field+'_site_count']
            basis=label+(' ID; statewide lower bound' if entity and entity[0]=='id' else ' name; possible connection, statewide lower bound' if entity else ' is ambiguous; count unknown')
            break
        r.update(entity_id='fuel:'+r['facility_id'],property_owner='',ownership_match='unconfirmed',entity_station_count=count,group_station_count=None,inventory_only=True,count_basis=basis,count_role=role)
        result.append(r)
    return result

def combine(qualified, inventory):
    """Keep reviewed IDs and their saved history when a station is already matched."""
    fuel={(r['state'],r['facility_id']):r for r in inventory}
    qualified=[dict(r,**{k:v for k,v in fuel.get((r['state'],r['facility_id']),{}).items() if k in ['people','ust_install_dates','ust_tank_details','ust_source','facility_status'] and not r.get(k)}) for r in qualified]
    matched={(r['state'],r['facility_id']) for r in qualified}
    return qualified+[r for r in inventory if (r['state'],r['facility_id']) not in matched]

def select(rows,state,kind,area,retail_only=False):
    return [r for r in rows if r['state']==state and (area=='All locations' or norm(r.get(kind))==norm(area)) and (not retail_only or r.get('retail_fuel') is True)]

def filter_capabilities(rows):
    return dict(retail=any(r.get('retail_fuel') is not None for r in rows),
                count=any(station_count(r) is not None for r in rows))

def filter_records(rows,query='',size='Any / unknown',retail_only=False,include_non_retail=False):
    tokens=[norm(t) for t in query.split() if norm(t)]
    fields=['station','address','city','county','zip','operator','tank_owner','registered_permittee','facility_id','regulatory_contact','regulatory_organization']
    def accept(r):
        if retail_only and r.get('retail_fuel') is not True:return False
        if not include_non_retail and r.get('retail_fuel') is False:return False
        if not all(any(t in norm(r.get(k)) for k in fields) or t in norm(str(r.get('people',[]))) for t in tokens):return False
        count=station_count(r)
        return size=='Any / unknown' or (size=='Count unknown' and count is None) or (count is not None and ((size=='1 known site' and count==1) or (size=='2–5 known sites' and 2<=count<=5) or (size=='6+ known sites' and count>=6)))
    return [r for r in rows if accept(r)]

def filter_prospects(rows,evidence='Any',phone_only=False):
    """Filter using distinct real-estate, business, and usable-phone evidence."""
    if evidence not in {'Any','Real estate owner identified','Business operator identified','Both'}:
        raise ValueError('Choose a supported ownership evidence filter.')
    result=[]
    for row in rows:
        has_property=bool(row.get('property_owner') and row.get('property_source'))
        has_business=bool(row.get('business_source') and (row.get('registered_permittee') or row.get('operator')))
        if evidence=='Real estate owner identified' and not has_property:continue
        if evidence=='Business operator identified' and not has_business:continue
        if evidence=='Both' and not (has_property and has_business):continue
        if phone_only and not (public_phone(row.get('phone')) or any(public_phone(p.get('phone')) for p in row.get('people',[]))):continue
        result.append(row)
    return result
