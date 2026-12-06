"""Build a property and decision-maker brief from the station's evidence."""
from urllib.parse import urlencode, urlsplit

import streamlit as st

from contact_supplements import supplemental_phone_source
from core import known_party, public_phone, station_count
from date_display import display_dates


def quoted(value):
    value = ' '.join(str(value or '').replace('"', '').split())
    return f'"{value}"' if value else ''


def google_search(*terms):
    return 'https://www.google.com/search?' + urlencode({'q': ' '.join(term for term in terms if term)})


def research_links(site):
    address = quoted(site.get('address'))
    city = quoted(site.get('city'))
    state = site['state']
    county = str(site.get('county') or '').strip()
    county_term = quoted(county) + (' Parish' if state == 'LA' else ' County') if county else ''
    parcel = quoted(site.get('property_account'))
    company = next((site[field] for field in ('registered_permittee', 'operator', 'property_owner', 'tank_owner')
                    if known_party(site.get(field))), '')
    links = [
        ('Google search this record', google_search(address, city, state, '("property owner" OR operator OR permit OR LLC)')),
        ('Search deeds and parcel records', google_search(parcel or address, county_term or city, state, 'assessor recorder deed transfer')),
    ]
    if company:
        links.append(('Search company filings', google_search(quoted(company), state, 'business registry filing manager member')))
    return links


def recommended_contact(site, confirmed_phone):
    if public_phone(confirmed_phone):
        return public_phone(confirmed_phone), 'Saved calling number for this prospect', ''
    roles = ('Owner', 'Member', 'Manager', 'Officer')
    people = sorted((person for person in site.get('people', []) if person.get('role') in roles),
                    key=lambda person: roles.index(person['role']))
    for person in people:
        if person.get('confidence') == 'Verified in cited record':
            phone = public_phone(person.get('phone'))
            if phone and person.get('phone_source'):
                return phone, f"{person['name']} · {person['role']} · public contact", person['phone_source']
    phone = public_phone(site.get('phone'))
    if phone:
        evidence = supplemental_phone_source(site)
        if evidence:
            entry = next((item for item in site.get('supplemental_evidence', []) if item.get('added_field') == 'phone' and item.get('added_value') == site.get('phone')), {})
            return phone, entry.get('role', 'Public business contact'), entry.get('source', '')
        return phone, site.get('phone_role') or 'Listed facility or company phone', site.get('fuel_source', '')
    return '', '', ''


def render_research(sites, row, key, expanded=False, render_nearby=None):
    with st.expander('Broker research', expanded=expanded, key="broker_research_panel"):
        site = sites[0]
        if len(sites) > 1:
            index = st.selectbox('Site to research', range(len(sites)), key=key+'site',
                                 format_func=lambda i: f"{sites[i]['station']} · {sites[i]['address']}")
            site = sites[index]
        st.subheader(site['station'])
        st.caption(', '.join(str(site[field]) for field in ('address', 'city', 'state', 'zip') if site.get(field)))
        if render_nearby and st.toggle('Nearby stations & sales', key=key+'comp-toggle'):
            render_nearby(site, key+'comps-')
        property_col, business_col = st.columns(2)
        with property_col:
            st.markdown('**Real estate**')
            st.text(site.get('property_owner') or 'Property owner unconfirmed')
            if site.get('property_account'):
                st.caption(f"Parcel or account {site['property_account']}")
            if site.get('recorded_owner_since'):
                st.caption(f"Owner date reported by source: {display_dates(site['recorded_owner_since'])}. {site.get('owner_since_note') or 'Check the deed for transfer history.'}")
            st.caption(f"Ownership match: {site.get('ownership_match', 'unconfirmed').replace('_', ' ').title()}")
            if site.get('property_source'):
                st.link_button('Property evidence', site['property_source'])
        with business_col:
            st.markdown('**Station business**')
            for label, field in [('Registered operator', 'operator'), ('Permit holder', 'registered_permittee'), ('Registered tank owner', 'tank_owner')]:
                if known_party(site.get(field)):
                    st.text(f'{label}: {site[field]}')
            count = station_count(site)
            if count is not None:
                st.caption(f'{count} known registered sites. {row["Count confidence"]}')
            if site.get('group_note'):
                st.caption(site['group_note'])
            for label, field in [('Business evidence', 'business_source'), ('Fuel registration', 'fuel_source'), ('Company management evidence', 'management_source')]:
                if site.get(field):
                    st.link_button(label, site[field])

        st.markdown('**Suggested first call**')
        phone, basis, source = recommended_contact(site, row.get('Confirmed phone', ''))
        if phone:
            st.text(phone)
            st.caption(basis)
            if source:
                st.link_button('Phone evidence', source)
        else:
            st.caption('No sourced calling number is listed. Start with the operator or property search below.')
        if site.get('email'):
            st.text(f"Listed business email: {site['email']}")

        st.markdown('**Search public records**')
        for label, url in research_links(site):
            st.link_button(label, url)

        for index, person in enumerate(site.get('people', [])):
            company = person.get('company', '')
            name = person.get('name', '')
            if not name:
                continue
            st.text(f"{name} · {person.get('role', 'Role unconfirmed')}")
            st.caption(' · '.join(value for value in (company, person.get('confidence', '')) if value))
            if person.get('source'):
                st.link_button('Person evidence', person['source'], key=f'{key}person-{index}')
            if known_party(company) and company != 'Company relationship unconfirmed':
                st.link_button('Google search this person', google_search(quoted(name), quoted(company), site['state'], 'official bio profile'), key=f'{key}person-search-{index}')
            if person.get('photo_confirmed') == 'yes' and person.get('confidence') == 'Verified in cited record' and person.get('photo_url') and person.get('photo_source'):
                # The operator attests that the source ties the portrait to this name and company.
                if urlsplit(person['photo_url']).scheme == 'https':
                    st.image(person['photo_url'], width=148, caption=name)
                    st.link_button('Portrait source', person['photo_source'], key=f'{key}portrait-{index}')
