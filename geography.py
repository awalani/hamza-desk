"""Geographic choices are independent of whether prospect matching is connected."""
from core import norm

def area_options(directory, records, state, kind):
    field = 'cities' if kind == 'city' else 'counties'
    choices = list(directory.get('states', {}).get(state, {}).get(field, []))
    choices.extend(row[kind] for row in records if row.get('state') == state and row.get(kind))
    unique = {}
    for name in choices:
        unique.setdefault(norm(name), name)
    return sorted(unique.values(), key=str.casefold)

def has_matched_records(records, state, kind, area):
    return any(row.get('state') == state and norm(row.get(kind)) == norm(area) for row in records)
