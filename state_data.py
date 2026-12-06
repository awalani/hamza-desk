"""Load one state's records at a time; retain only compact coverage summaries."""
from datetime import datetime
from zoneinfo import ZoneInfo
from core import grouped, public_phone
from catalog import load_fuel
from inventory import combine
from person_evidence import apply_people
from source_match import apply_enrichment
from contact_supplements import apply_supplements


def state_views(root,code,qualified,events):
    """Fresh, session-owned rows; no global cache of complete state inventories."""
    path=root/'data/fuel'/f'{code}.json.gz'
    fuel,coverage,errors=load_fuel([path]) if path.exists() else ([],{}, {})
    if code in coverage:
        checked=datetime.fromisoformat(coverage[code]['retrieved_at']).astimezone(ZoneInfo('America/Phoenix')).date().isoformat()
        for row in fuel:row['checked_at']=checked
    fuel=apply_people(apply_enrichment(fuel,events),events)
    matched=apply_people(apply_enrichment([dict(r) for r in qualified if r['state']==code],events),events)
    matched=combine(matched,fuel)[:len(matched)]
    supplement=root/'data/contacts/missing-only.json'
    fuel=apply_supplements(fuel,supplement)
    matched=apply_supplements(matched,supplement)
    return dict(inventory=fuel,matched=matched,search=combine(matched,fuel),coverage=coverage,errors=errors)


def coverage_summary(view):
    rows=view['inventory'];search=view['search']
    return dict(count=len(rows),county=sum(bool(r.get('county')) for r in rows),
        retail=sum(r.get('retail_fuel') is True for r in rows) if any(r.get('retail_fuel') is not None for r in rows) else None,
        operator=sum(bool(r.get('operator')) for r in rows),tank_owner=sum(bool(r.get('tank_owner')) for r in rows),
        regulatory_contact=sum(bool(r.get('regulatory_contact')) for r in rows),
        registered_permittee=sum(bool(r.get('registered_permittee')) for r in search),
        phone=sum(bool(public_phone(r.get('phone'))) for r in search),
        property_matches=sum(bool(r.get('property_source') and r.get('property_owner')) for r in search),
        business_matches=sum(bool(r.get('business_source') and r.get('registered_permittee')) for r in search),
        matched=len(view['matched']),matched_facilities=len({r['facility_id'] for r in view['matched']}))


def inventory_catalog(root,codes,qualified,events):
    """Scan sequentially for coverage. Return counts/metadata only, never full rows."""
    summaries={};coverage={};errors={}
    for code in codes:
        view=state_views(root,code,qualified,events)
        summaries[code]=coverage_summary(view)
        coverage.update(view['coverage']);errors.update(view['errors'])
        del view
    return summaries,coverage,errors


def saved_inventory_groups(root,codes,qualified,events,targets,current_code,current_view):
    """Resolve saved IDs across states while discarding unrelated records immediately."""
    if not targets:return {}
    found={};reviewed={}
    for code in codes:
        view=current_view if code==current_code else state_views(root,code,qualified,events)
        inventory=grouped(view['inventory']);matched=grouped(view['matched'])
        for groups,target in [(inventory,found),(matched,reviewed)]:
            for key,rows in groups.items():
                if key in targets:target.setdefault(key,[]).extend(rows)
        del inventory,matched,view
    # Preserve the original all-state grouping and reviewed-group precedence.
    found.update(reviewed)
    return found
