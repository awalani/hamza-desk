import hmac
import json
import os
from datetime import date, datetime, timezone, timedelta
import hashlib
import gzip
from importlib import reload
import pandas as pd
from st_aggrid import AgGrid, GridOptionsBuilder, JsCode
import grid
from pathlib import Path
from urllib.parse import quote_plus

import streamlit as st
from core import STATUSES, grouped, latest, norm, public_source, safe_csv, screen, validate_import, station_count, public_phone
import storage
from geography import area_options, has_matched_records
from inventory import combine, select as select_inventory, filter_capabilities, filter_records, filter_prospects
from catalog import load_fuel, load_qualified
from source_match import read_table, suggested_columns, match_rows, apply_enrichment
from source_discovery import official_source_search_url, SEARCH_TERMS
import backup_ui
import theme as theme_module
from app_help import render_help
import table_tools
import person_evidence
import executive_theme
from contact_supplements import apply_supplements
from state_data import state_views, inventory_catalog, saved_inventory_groups
import broker_research
import comp_ui
from date_display import US_DATE, display_dates, follow_up_iso
import login_quotes
import project_theme
import workspace_theme
import modern_theme
import broker_dashboard
from suite_model import Suite, now as broker_now
import sheet_copy
import suite_ui

ROOT = Path(__file__).parent
st.set_page_config(page_title="Hamza's Brokerage Suite", page_icon="🏢", layout="wide")

@st.cache_resource(show_spinner=False)
def refresh_feature_modules():
    """A hot Streamlit deploy may rerun app.py with older imports in memory."""
    if '.broker-welcome-dialog' not in executive_theme.LOGIN_CSS:
        reload(executive_theme)
    if not hasattr(login_quotes, 'show_welcome_quote'):
        reload(login_quotes)
    if not hasattr(person_evidence, 'PORTRAIT_FIELDS'):
        reload(person_evidence)
    if not hasattr(table_tools, 'DETAIL_DOUBLE_CLICK'):
        reload(table_tools)
    if not hasattr(storage, "validate_comp"):
        reload(storage)
    for module in (grid, broker_research, suite_ui, comp_ui, broker_dashboard):
        if not hasattr(module, "display_dates"):
            reload(module)
    if not hasattr(comp_ui, "show_comp_detail"):
        reload(comp_ui)
    if not hasattr(suite_ui, "table_tools"):
        reload(suite_ui)
    if "Prospect actions" in project_theme.PROJECT_CSS:
        reload(project_theme)
    if ".st-key-broker_research_panel" not in workspace_theme.WORKSPACE_CSS:
        reload(workspace_theme)

refresh_feature_modules()
from storage import CachedStore, LocalStore, SheetStore, make_event, missing_backup_events
from grid import EDITABLE, table_rows, changes_from_rows, snapshot_sites, saved_snapshot
from broker_research import render_research
from broker_dashboard import render_dashboard
from comp_ui import render_comps
from suite_ui import prospect_actions, render_contacts, render_deals, render_tasks, show_today_popup
from project_theme import PROJECT_CSS
from executive_theme import APP_CSS, LOGIN_CSS, GRID_CSS
from table_tools import NATIVE_TOOLBAR_CSS, GRID_TOOLBAR_CSS, COLUMN_TOOL, CSV_CELL, DETAIL_DOUBLE_CLICK, US_DATE_SORT, consume_detail, read_only_grid
from person_evidence import apply_people, validate_person, ROLES, PHONE_TYPES, PORTRAIT_FIELDS

st.markdown(NATIVE_TOOLBAR_CSS,unsafe_allow_html=True)

def local_day(value):
    return datetime.fromisoformat(value).astimezone(timezone(timedelta(hours=-7))).date().isoformat()

def config(key, default=None):
    try:
        return st.secrets.get(key, default)
    except st.errors.StreamlitSecretNotFoundError:
        return default

mode = config("storage_mode", os.getenv("PROSPECT_STORAGE", "unconfigured"))
password = config("access_password", "")
if password:
    if not st.session_state.get("authenticated"):
        st.title('Welcome, Hamza.')
        st.write('Good luck today. One good conversation can open a door.')
        st.html(theme_module.css())
        login_quotes.show_welcome_quote()
        with st.form("login"):
            entered = st.text_input("App password — type here", type="password",placeholder='Click here and type your password')
            if st.form_submit_button("Open Brokerage Suite",type='primary',width='stretch'):
                if hmac.compare_digest(entered.encode(), str(password).encode()):
                    st.session_state.authenticated = True
                    st.session_state.suite_today_after_login = True
                    st.rerun()
                st.error("That password did not match.")
        st.stop()
elif mode != "local":
    st.title("Station Prospects")
    st.info("One-time setup: connect your private Google Sheet and set an app password. See SETUP.md.")
    st.stop()

@st.cache_resource
def connect(storage_mode,local_path):
    if storage_mode == "google_sheets":
        return CachedStore(SheetStore(st.secrets))
    if storage_mode == "local":
        return CachedStore(LocalStore(local_path))
    raise ValueError("Choose google_sheets for hosting, or explicit local mode for a computer preview.")

try:
    store = connect(mode,os.getenv("PROSPECT_LOCAL_DB", str(ROOT / "local-data" / "activity.sqlite")))
    events = sorted(store.read(), key=lambda event: datetime.fromisoformat(event['created_at']))
except Exception:
    st.error("Your saved data could not be opened. Check the Google Sheet connection and try again. No local fallback was used.")
    if st.button("Retry connection"):
        connect.clear()
        st.rerun()
    st.stop()

def persist(kind, target, payload):
    pending = st.session_state.get("pending_save")
    if not pending or (pending["kind"], pending["target"], pending["payload"]) != (kind, target, payload):
        pending = make_event(kind, target, payload)
        st.session_state.pending_save = pending
    try:
        missing_backup_events([pending], [])
        store.append(pending)
    except Exception:
        st.error("Save did not confirm. Your draft is still on this screen; retry before closing.")
        return False
    sheet_copy.request(store, broker_now().date())
    st.session_state.pop("pending_save", None)
    if kind=='prospect' and st.session_state.get('record_dialog_prefix'):
        prefix=st.session_state.pop('record_dialog_prefix')
        st.session_state.get('row_drafts_'+prefix,{}).pop(target,None)
    st.session_state.flash = "Saved successfully."
    st.rerun()

def write_suite(kind, target, payload):
    drafts = st.session_state.setdefault("suite_save_drafts", {})
    key = (kind, target)
    try:
        pending = drafts.get(key)
        if not pending or pending["payload"] != payload:
            pending = make_event(kind, target, payload)
            missing_backup_events([pending], [])
            drafts[key] = pending
        store.append(pending)
    except ValueError as exc:
        st.error(str(exc))
        return None
    except Exception:
        st.error("Save did not confirm. Retry from this form before closing.")
        return None
    drafts.pop(key, None)
    sheet_copy.request(store, broker_now().date())     # the Sheet copy follows in the background; the screen does not wait
    return pending


def write_suite_many(saves):
    """Save a list of (kind, target, payload) in one batch. The same drafts are reused on retry, so nothing is saved twice."""
    drafts = st.session_state.setdefault("suite_batch_drafts", {})
    key = json.dumps(saves, sort_keys=True, default=str)
    try:
        batch = drafts.get(key)
        if batch is None:
            batch = [make_event(kind, target, payload) for kind, target, payload in saves]
            missing_backup_events(batch, [])
            drafts[key] = batch
        store.append_many(batch)
    except ValueError as exc:
        st.error(str(exc))
        return False
    except Exception:
        st.error("Save did not confirm. Press Retry; nothing will be saved twice.")
        return False
    drafts.pop(key, None)
    sheet_copy.request(store, broker_now().date())
    return True


history = latest(events)
suite = Suite(events, history)
managed_followups = {
    task["prospect"] for task in suite.by("task").values()
    if task.get("prospect") and task.get("legacy_date")
    and task["legacy_date"] == history.get(task["prospect"], {}).get("follow_up")
}
calendar_config = config("broker_google_calendar", {})
route = st.session_state.pop("suite_route", {})
if "task" in st.query_params:
    task_target = st.query_params.pop("task")
    if task_target in suite.by("task"):
        route = {"suite_page": "Tasks & calendar", "suite_selected_task": task_target, "suite_task_view": "Tasks"}
    else:
        st.warning("This task was not found in the current brokerage history.")
if "prospect" in st.query_params:
    st.session_state.linked_prospect = st.query_params.pop("prospect")
    linked_state = st.query_params.pop("state", "")
    if len(linked_state) == 2 and linked_state.isalpha():
        st.session_state["inventory-state"] = linked_state.upper()
    route = {"suite_page": "Station Leads"}
    st.session_state.pop("record_dialog_prefix", None)
    st.session_state.pop("record_research_prefix", None)
for key, value in route.items():
    st.session_state[key] = value
for selection, widget in (("suite_selected_task", "suite-task-picker"),
                          ("suite_selected_deal", "suite-deal-picker"),
                          ("suite_selected_contact", "suite-contact-picker")):
    if selection in route:
        st.session_state.pop(widget, None)
_desk_link_cache = {}


def desk_link_state():
    """What the desk knows, worked out once per run for Find leads (BLUEPRINT_V3.md 5C): the desk rows, its stations, and the
    one station link {facility key: person/station}. Read-only; nothing here saves anything."""
    if not _desk_link_cache:
        import owner_desk as desk_module
        import research
        from desk_v3 import fuel_index
        _desk_link_cache.update(rows=desk_module.desk_rows(suite, broker_now().date()), props=desk_module.properties_from(suite),
                                links=research.station_links(suite, history, fuel_index()))
    return _desk_link_cache


def table_rows_with_calls(groups, saved):
    """grid.table_rows plus one read-only column, 'My calls' (5C.2): In my calls · 6 tries · Cold call · last Dec 5, or empty."""
    import research
    out = table_rows(groups, saved)
    state = desk_link_state()
    for row in out:
        texts = [research.my_calls_text(research.site_key(site), state["links"], state["rows"]) for site in groups[row["_id"]]]
        row["My calls"] = "; ".join(dict.fromkeys(t for t in texts if t))
    return out


import display_options
st.html(theme_module.css())   # BLUEPRINT_V3.md 8.4: one stylesheet per page; the older PROJECT/WORKSPACE/MODERN sheets stay in the repo, unused
if display_options.layout_css():  # an empty string is an error in st.html
    st.html(display_options.layout_css())

NAV_PAGES = ("Calling desk", "Station Leads", "Deals & projects")
NAV_LABELS = {"Station Leads": "Find leads", "Deals & projects": "Deals"}
MENU_PAGES = (("Results", "Results"), ("Tasks & calendar", "Tasks and calendar"), ("Contacts", "Buyers and contacts"),
              ("Dashboard", "Dashboard"), ("Backup and restore", "Backup and restore"), ("Help", "Help"))
ALL_PAGES = (*NAV_PAGES, *[name for name, _ in MENU_PAGES])
if st.session_state.get("suite_page") not in ALL_PAGES:
    st.session_state.suite_page = "Calling desk"


def go_page(name):
    """A ⋯ item: one page name, the same one links and tests set."""
    st.session_state.suite_page = name
    st.session_state.suite_nav = name if name in NAV_PAGES else None


def refresh_data():
    store.clear()   # the next read comes straight from the saved history (BLUEPRINT_V3.md 7.6)


def more_menu():
    with st.popover("⋯", width="stretch"):
        for name, label in MENU_PAGES:
            st.button(label, key=f"menu-{name}", width="stretch", on_click=go_page, args=(name,))
        with st.expander("Display"):
            display_options.controls()
        st.button("Refresh data", key="menu-refresh", width="stretch", on_click=refresh_data)
        if sheet_copy.is_behind(store):    # BLUEPRINT_V3.md 7.7: the history is safe; only the readable Sheet tabs are late
            st.button("Sheet copy is behind — Retry", key="menu-sheet-retry", width="stretch",
                      on_click=sheet_copy.request, args=(store, broker_now().date(), True))


def top_bar():
    """One row: brand, Calling desk | Find leads | Deals, and ⋯ (BLUEPRINT_V3.md 4). "suite_page" stays the one true page name."""
    if st.session_state.suite_page != st.session_state.get("suite_page_seen"):  # a link, a test or the first visit set it
        st.session_state.suite_nav = st.session_state.suite_page if st.session_state.suite_page in NAV_PAGES else None
    with st.container(key="topbar"):
        brand, nav, menu = st.columns([3, 5, 1], vertical_alignment="center")
        brand.html('<div class="tb-brand"><span class="tb-mark"></span><span class="tb-name">Hamza’s Brokerage Suite</span></div>')
        with nav, st.container(key="topnav"):
            picked = st.segmented_control("Workspace", NAV_PAGES, key="suite_nav", format_func=lambda name: NAV_LABELS.get(name, name),
                                          label_visibility="collapsed")
        with menu, st.container(key="topmenu"):
            more_menu()
    return picked or st.session_state.suite_page


if display_options.side_menu():  # the same bar, in the sidebar, so the page keeps its width
    with st.sidebar:
        page = top_bar()
else:
    page = top_bar()
st.session_state.suite_page = st.session_state.suite_page_seen = page
if message := st.session_state.pop("suite_message", None):
    st.success(message)
if mode == "local":
    st.caption("Local preview · Saved on this computer.")
if page != "Station Leads":
    if page == "Calling desk":
        from owner_desk_ui import render_desk
        render_desk(suite, write_suite_many, broker_now().date(), broker_now(), history, store)
    elif page == "Dashboard":
        with st.container(key="broker_dashboard"):
            render_dashboard(suite, events, write_suite)
    elif page == "Tasks & calendar":
        render_tasks(suite, write_suite, calendar_config)
    elif page == "Deals & projects":
        with st.container(key="deals3"):
            import deals_v3
            deals_v3.render_deals(suite, write_suite, calendar_config)
    elif page == "Results":
        from owner_desk_ui import render_results_page
        render_results_page(suite, write_suite_many, broker_now().date(), broker_now(), history, store)
    elif page == "Backup and restore":
        st.header("Backup and restore")
        backup_ui.render_backup(events, store)
    elif page == "Help":
        render_help(ROOT)
    else:
        render_contacts(suite, write_suite, calendar_config)
    st.stop()
states = json.loads((ROOT / "data" / "states.json").read_text())
area_directory_path = ROOT / "data" / "areas.json"
area_directory = json.loads(area_directory_path.read_text(encoding="utf8")) if area_directory_path.exists() else {}
bundle,matched_error=load_qualified(ROOT/'data')
records=bundle['records'];record_evidence=bundle['evidence']
for event in events:
    if event["kind"] == "source":
        s = event["payload"]
        states[s["code"]] = s
    if event["kind"] == "import":
        records = [r for r in records if r["state"] != event["target"]] + event["payload"]["records"]
        record_evidence={k:v for k,v in record_evidence.items() if not k.startswith(event['target']+':')}
    if event["kind"] == "correction":
        for r in records:
            if r["state"] + ":" + r["facility_id"] == event["target"]:
                r.update(event["payload"])
                r['manual_correction']=True
                record_evidence.pop(':'.join(r[k] for k in ['state','facility_id','entity_id']),None)
fuel_dir=ROOT/'data/fuel'
source_records=records
state_codes=tuple(sorted(set(states)|{r['state'] for r in source_records}))
data_stamps=tuple((str(p.relative_to(ROOT)),p.stat().st_mtime_ns) for p in sorted(fuel_dir.glob('*.json.gz')))
contact_path=ROOT/'data/contacts/missing-only.json'
contact_stamp=contact_path.stat().st_mtime_ns if contact_path.exists() else 0
data_events=[e for e in events if e['kind'] in {'person','enrichment'}]

@st.cache_data(max_entries=1,show_spinner=False)
def read_inventory_catalog(stamps,contact_stamp,codes,qualified,research_events):
    return inventory_catalog(ROOT,codes,qualified,research_events)

active_state=st.session_state.get('inventory-state','TX')
if active_state not in states:active_state='TX' if 'TX' in states else next(iter(states))
active_view=state_views(ROOT,active_state,source_records,data_events)
fuel_coverage, fuel_errors = active_view["coverage"], active_view["errors"]
records=active_view['matched']
inventory_records=active_view['inventory']
search_records=active_view['search']
fuel_refresh_path=fuel_dir/'refresh.json'
fuel_refresh=json.loads(fuel_refresh_path.read_text()) if fuel_refresh_path.exists() else {}

st.header("Station Leads")
st.caption("Research fuel sites, ownership evidence, and your calling prospects.")
if matched_error:st.warning(matched_error)
if st.session_state.get("flash"):
    st.success(st.session_state.pop("flash"))

find_tab, saved_tab, sources_tab = st.tabs(
    ["Find prospects", "My calling list", "Coverage & setup"], key="station_leads", on_change="rerun"
)

def close_prospect():
    st.session_state.pop('record_dialog_prefix',None)
    st.session_state.pop('record_research_prefix',None)
    st.session_state.pop(comp_ui.COMP_DETAIL_STATE, None)

@st.dialog("Work on one prospect", width="large", on_dismiss=close_prospect)
def open_prospect(groups, byid, prefix):
    gid=st.selectbox('Choose a prospect on this page',list(byid),format_func=lambda value:byid[value]['Company']+' · '+byid[value]['Addresses'],key=prefix+'record-choice')
    sites=groups[gid]
    original=byid[gid]
    row=dict(original)
    row.update(st.session_state.get('row_drafts_'+prefix,{}).get(gid,{}))
    st.subheader(row['Company'])
    st.caption(row['Party role']+' · '+row['Portfolio class'])
    prospect_actions(suite, gid, row, sites, write_suite, calendar_config, prefix + "-suite-" + gid)
    import owner_desk as desk
    desk_owners = desk.owners_from(suite)
    owner_id = next((o["id"] for o in desk_owners.values() if o.get("prospect") == gid), None) \
        or next((oid for oid, target in desk.link_leads(desk_owners, history).items() if target == gid), None)
    with st.container(border=True):
        note, act = st.columns([3, 2], vertical_alignment="center")
        if owner_id:
            note.markdown("**On your Calling desk.** Calls, notes and next steps for this owner are kept there.")
            if act.button("Open on Calling desk", type="primary", width="stretch", key=prefix + "desk-open-" + gid):
                st.session_state.update(suite_page="Calling desk", desk_owner=owner_id, desk_tab="Today")
                st.session_state.pop("desk_queue", None)
                st.session_state.pop("linked_prospect", None)
                st.rerun()
        else:
            payload = history.get(gid) or dict(status="Saved", notes="", follow_up="", confirmed_phone="", snapshot=snapshot_sites(sites))
            state = desk_link_state()
            found = desk.lead_conflicts(payload, state["links"], desk_owners, state["props"])
            same = [info for _, info in found["linked"] if info["owner_ids"]]
            join = None

            def go_to(person_id):
                st.session_state.update(suite_page="Calling desk", desk_owner=person_id, desk_tab="Today")
                st.session_state.pop("desk_queue", None)
                st.session_state.pop("linked_prospect", None)
                st.rerun()
            if same:     # a station of this lead is already on the desk: never a second desk station for one facility
                person = desk_owners.get(same[0]["owner_ids"][0], {})
                note.markdown(f"**Already in your calls:** {person.get('title', 'this station')}.")
                if act.button("Open in my calls", type="primary", width="stretch", key=prefix + "desk-open2-" + gid):
                    go_to(same[0]["owner_ids"][0])
            elif found["people"] and not st.session_state.get("lead_force_" + gid):
                person, why, where = found["people"][0]
                note.markdown(f"**{person.get('title', 'Someone')} is already in your calls** ({why}{', ' + where if where else ''}).")
                if act.button(f"Add to {person.get('title', 'them')}", type="primary", width="stretch", key=prefix + "desk-join-" + gid):
                    join = person
                if act.button("Open in my calls", width="stretch", key=prefix + "desk-open3-" + gid):
                    go_to(person["id"])
                if act.button("It's a different person", width="stretch", key=prefix + "desk-diff-" + gid):
                    st.session_state["lead_force_" + gid] = True
                    st.rerun()
            else:
                note.markdown("**Ready to call this owner?** Add it to your calls. Its public phone numbers and its station come with it.")
                if act.button("Add to my calls", type="primary", width="stretch", key=prefix + "desk-add-" + gid):
                    join = False
            if join is not None:
                new_id, saves = desk.owner_from_lead(gid, payload, props=state["props"], links=state["links"], join_owner=join or None)
                if gid not in history:
                    saves = [("prospect", gid, payload)] + list(saves)
                if write_suite_many(saves):
                    st.session_state.update(suite_page="Calling desk", desk_owner=new_id, desk_tab="Today",
                                            desk_flash="Added to your calls.", desk_board_dirty=True)
                    st.session_state.pop("desk_queue", None)
                    st.session_state.pop("linked_prospect", None)
                    st.rerun()
    def render_nearby(site, key):
        reviews = {}
        for event in events:
            if event["kind"] == "comp_review" and event["target"].startswith(site["state"] + ":"):
                reviews.setdefault(event["target"], []).append(event)

        def stations_for(code):
            return active_view["search"] if code == active_state else state_views(ROOT, code, source_records, data_events)["search"]

        render_comps(ROOT, site, stations_for, reviews, write_suite, key)

    render_research(sites, row, prefix+'research-'+gid+'-', st.session_state.get('record_research_prefix')==prefix,
                    render_nearby)
    read_only_grid(pd.DataFrame([{'Station':s['station'],'Address':s['address'],'City':s['city'],'Property owner':s.get('property_owner') or 'Unconfirmed','Registered operator':s.get('operator') or 'Not supplied','Registered tank owner':s.get('tank_owner') or 'Not supplied','UST installation dates':display_dates(s.get('ust_install_dates')) or 'Not supplied','Fuel record status':s.get('facility_status') or 'Not supplied'} for s in sites]),key=prefix+'properties-'+gid)
    for index,url in enumerate(row['Maps'].splitlines(),1):
        st.link_button('Open property map'+(f' {index}' if len(sites)>1 else ''),url)
    st.write('**People behind the company**')
    st.caption('Registered agents and regulatory contacts are not necessarily owners. Cell numbers appear only when the cited source identifies them as mobile. Installation dates are source-reported; they may be estimated. Active means a registered facility or in-use tank, not confirmed operation today. Current imports focus on active/in-use records; this is not a complete closed-station inventory.')
    persons=[dict(p,Station=site['station']) for site in sites for p in site.get('people',[])]
    for person in persons:
        if "checked_at" in person:
            person["checked_at"] = display_dates(person["checked_at"])
    if persons:read_only_grid(pd.DataFrame(persons).astype(str),key=prefix+'people-'+gid)
    else:st.caption('No person behind this company has been established yet.')
    with st.expander('Add or update a person and public phone'):
        site_index=st.selectbox('Property for this person',range(len(sites)),format_func=lambda i:sites[i]['station']+' · '+sites[i]['address'],key=prefix+'person-site')
        site=sites[site_index]
        companies=list(dict.fromkeys(v for v in [site.get('operator'),site.get('tank_owner'),site.get('property_owner'),site.get('registered_permittee')] if v))
        if companies:
            st.link_button('Find official company filings', 'https://www.google.com/search?q='+quote_plus(site['state']+' '+companies[0]+' company members managers registered agent site:gov'))
        with st.form(prefix+'person-form-'+gid):
            company=st.text_input('Company connected to this person',value=companies[0] if companies else '',max_chars=200)
            person_name=st.text_input('Person name',max_chars=200)
            role=st.selectbox('Person role',ROLES,index=ROLES.index('Other / unconfirmed'))
            person_source=st.text_input('Person / role source link',placeholder='https://...')
            confidence=st.selectbox('Person evidence',['Likely','Verified in cited record'])
            person_phone=st.text_input('Public person phone (optional)',max_chars=100)
            phone_type=st.selectbox('Phone type',PHONE_TYPES)
            phone_source=st.text_input('Phone source link (required if phone supplied)',placeholder='https://...')
            photo_url = st.text_input('Verified portrait image URL (optional)', placeholder='https://...')
            photo_source = st.text_input('Public profile page for the portrait', placeholder='https://...')
            photo_confirmed = st.checkbox('The profile identifies the same person and company')
            if st.form_submit_button('Save person and phone'):
                person=dict(name=person_name.strip(),company=company.strip(),role=role,source=person_source.strip(),confidence=confidence,phone=person_phone.strip(),phone_type=phone_type,phone_source=phone_source.strip(),checked_at=local_day(datetime.now(timezone.utc).isoformat()))
                if photo_url.strip() or photo_source.strip() or photo_confirmed:
                    person.update(photo_url=photo_url.strip(), photo_source=photo_source.strip(), photo_confirmed='yes' if photo_confirmed else '')
                elif confidence == 'Verified in cited record':
                    previous = next((p for p in site.get('people', []) if p.get('name','').casefold()==person['name'].casefold() and p.get('company','').casefold()==person['company'].casefold() and p.get('role')==role), {})
                    person.update({key: previous[key] for key in PORTRAIT_FIELDS if previous.get(key)})
                try:validate_person(person)
                except ValueError as exc:st.error(str(exc))
                else:persist('person',site['state']+':'+site['facility_id'],person)
    st.caption('Use this form to save calling notes. Source ownership evidence remains separate from your notes.')
    with st.form('record-form-'+prefix+gid):
        status=st.selectbox('Status',STATUSES,index=STATUSES.index(row['Status']))
        notes=st.text_area('Notes',value=row['Notes'],max_chars=12000)
        left,right=st.columns(2)
        if gid in managed_followups:
            left.caption("Use Set follow-up above to manage this reminder.")
            follow_up=original['Follow-up']
        else:
            follow_up=left.text_input(f'Follow-up ({US_DATE})',value=row['Follow-up'])
        phone=right.text_input('Confirmed phone',value=row['Confirmed phone'],max_chars=100)
        if st.form_submit_button('Save this record',type='primary'):
            edited=dict(original,Status=status,Notes=notes,**{'Follow-up':follow_up,'Confirmed phone':phone})
            try:
                changes=changes_from_rows([original],[edited])
                payload=changes[0]['payload'] if changes else dict(status='Saved' if status=='New' else status,notes=notes,follow_up=follow_up_iso(follow_up),confirmed_phone=phone)
                payload['snapshot']=snapshot_sites(sites)
            except ValueError as exc:
                st.error(str(exc))
            else:
                persist('prospect',gid,payload)
    with st.expander('Source evidence for this prospect'):
        st.write('Ownership match: '+row['Ownership match']+' · '+row['Count confidence'])
        for site in sites:
            st.write('**'+site['station']+'**')
            if site.get('ust_tank_details'):st.write('Tank records: '+display_dates(site['ust_tank_details']))
            for label,field in [('Fuel source','fuel_source'),('UST tank source','ust_source'),('Property source','property_source'),('Business source','business_source')]:
                if site.get(field):st.link_button(label,site[field])

if gid := st.session_state.get("linked_prospect"):
    direct_groups = saved_inventory_groups(ROOT, state_codes, source_records, data_events, {gid}, active_state, active_view)
    sites = direct_groups.get(gid) or saved_snapshot(history.get(gid, {}))
    if sites:
        row = table_rows_with_calls({gid: sites}, history)[0]
        open_prospect({gid: sites}, {gid: row}, "linked-")
    else:
        st.warning("This prospect is unavailable in the current source or calling list.")
    st.session_state.pop("linked_prospect", None)

def render_grid(groups, prefix):
    if not groups:
        st.info("No prospects match this view.")
        return
    original = table_rows_with_calls(groups, history)
    byid = {r["_id"]:r for r in original}
    st.markdown('**Table tools**')
    st.caption('Double-click a non-editable cell to open that prospect in Broker Research.')
    st.caption('Use Full screen ↗ in the top-right corner of the grid to pop it out. Click it again to return.')
    st.caption('Click a cell, then press Ctrl+C (⌘+C on Mac). Select multiple cells with Ctrl+click (⌘+click on Mac), then copy or use the grid’s Copy button. Paste into Excel with Ctrl+V (⌘+V on Mac).')
    tools=st.columns([1,1,1.5])
    with tools[0].popover('Filters',width='stretch'):
        st.caption('These tools filter the current page. The search above covers the full location.')
        quick=st.text_input('Search this page',key=prefix+'quick')
        floating=st.checkbox('Show column filter boxes',value=True,key=prefix+'floating')
        def reset_grid_filters():
            st.session_state[prefix+'quick']=''
            st.session_state[prefix+'grid-reset']=st.session_state.get(prefix+'grid-reset',0)+1
        st.button('Clear table filters',on_click=reset_grid_filters,key=prefix+'reset')
    with tools[1].popover('View columns',width='stretch'):
        view=st.selectbox('Table view',['Calling','Ownership','Source details','All columns'],key=prefix+'column-view')
        presets={
            'Calling':['Party role','Stations','Addresses','City','Maps','People','Cell number','Phone','Activity','UST installation dates','Status','Notes','Follow-up','Confirmed phone','Known stations','My calls'],
            'Ownership':['People','Person phone','Person evidence','Person phone source','Stations','Addresses','City','Maps','Property owner','Registered operator','Registered tank owner','Registered permittee','Ownership match','Business match','Known stations','Count role'],
            'Source details':['Activity','UST installation dates','UST tank details','Stations','Addresses','City','County','State','Retail fuel','Fuel record status','Checked','Source date','Evidence origin','Source match basis','Phone source','Count confidence'],
            'All columns':[c for c in original[0] if not c.startswith('_') and c!='Company'],
        }
        options=[c for c in original[0] if not c.startswith('_') and c!='Company']
        columns=st.multiselect('Visible columns',options,default=presets[view],key=prefix+'columns-people-v1-'+view)
        st.caption('Save and the registered party stay visible. Scroll across the table for more columns.')
    open_control, research_control = tools[2].columns(2)
    if open_control.button('Open one record',key=prefix+'open-record',width='stretch'):
        st.session_state.record_dialog_prefix=prefix
        st.session_state.pop('record_research_prefix',None)
    if research_control.button('Research',key=prefix+'research-record',width='stretch'):
        st.session_state.record_dialog_prefix=prefix
        st.session_state.record_research_prefix=prefix
    drafts = st.session_state.setdefault("row_drafts_" + prefix, {})
    draft_versions=st.session_state.setdefault('draft_versions_'+prefix,{})
    rows = []
    for row in original:
        row = dict(row)
        revision=history.get(row['_id'],{}).get('updated_at','')
        if row['_id'] in drafts and draft_versions.get(row['_id'],'')!=revision:
            st.session_state.setdefault('recovered_drafts',{})[row['_id']]=drafts.pop(row['_id'])
            st.warning('A newer saved version exists for '+row['Company']+'. Its older draft was kept under Recover drafts below and was not applied over the saved version.')
        draft_versions[row['_id']]=revision
        row.update(drafts.get(row["_id"], {}))
        row["_suite_followup"] = row["_id"] in managed_followups
        if row["_suite_followup"]:
            row["Follow-up"] = byid[row["_id"]]["Follow-up"]
        row["Save"] = "Save"
        row["_save_token"] = ""
        row["_detail_token"] = ""
        rows.append(row)
    frame = pd.DataFrame(rows)
    leading = ["_id", "Save", "Company", "Party role", "Stations", "Addresses", "City", "County", "Maps", "Known stations", "Count role", "Phone", "Ownership match", "Business match", "Source match basis", "Property owner", "Registered permittee", "Status", "Notes", "Follow-up", "People"]
    ordered=['_id','Save','Company']+columns
    frame = frame[ordered + [c for c in frame.columns if c not in ordered]]
    builder = GridOptionsBuilder.from_dataframe(frame)
    builder.configure_default_column(editable=False, sortable=True, filter=True, floatingFilter=floating, resizable=True, minWidth=130, wrapHeaderText=True, autoHeaderHeight=True)
    builder.configure_column("_id", hide=True)
    builder.configure_column("_save_token", hide=True)
    builder.configure_column("Company", pinned="left", width=215)
    builder.configure_column('Company',headerName='Registered party / site',headerTooltip='See Party role. A site name alone does not identify an owner.')
    builder.configure_column('Known stations',headerName='Known registered sites',headerTooltip='Statewide lower bound for the party named in Count role; not proof of a single-unit operator.')
    builder.configure_column("Stations",width=220)
    builder.configure_column("Maps", width=130, minWidth=100, filter=False, sortable=False, cellRenderer=JsCode("""
        class MapsLinks {
            init(params) {
                this.element = document.createElement('div');
                this.element.style.cssText = 'display:flex;gap:10px;align-items:center;height:100%;';
                const urls = String(params.value || '').split('\\n').filter(Boolean);
                urls.forEach((value, index) => {
                    let url;
                    try { url = new URL(value); } catch (error) { return; }
                    if (url.protocol !== 'https:' || url.hostname !== 'www.google.com' || url.pathname !== '/maps/search/') return;
                    const link = document.createElement('a');
                    link.href = url.toString();
                    link.target = '_blank';
                    link.rel = 'noopener noreferrer';
                    link.textContent = urls.length === 1 ? 'Map' : 'Map ' + (index + 1);
                    link.title = url.searchParams.get('query') || 'Open property in Google Maps';
                    link.setAttribute('aria-label', 'Google Maps: ' + link.title);
                    link.style.cssText = 'color:#176B52;text-decoration:underline;text-underline-offset:3px;';
                    link.addEventListener('click', (event) => event.stopPropagation());
                    this.element.appendChild(link);
                });
            }
            getGui() { return this.element; }
        }
    """))
    builder.configure_column("Save", pinned="left", width=90, minWidth=90, filter=False, sortable=False, cellRenderer=JsCode("""
        class SaveButton {
            init(params) {
                this.button = document.createElement('button');
                this.button.textContent = 'Save';
                this.button.type = 'button';
                this.button.setAttribute('aria-label', 'Save ' + params.data.Company);
                this.button.style.cssText = 'background:#176B52;color:white;border:1px solid #12543F;border-radius:6px;padding:5px 12px;cursor:pointer;line-height:20px;font-weight:600;';
                this.button.addEventListener('click', (event) => {
                    event.stopPropagation();
                    params.api.stopEditing();
                    params.node.setDataValue('_save_token', String(Date.now()) + '-' + Math.random());
                });
            }
            getGui() { return this.button; }
        }
    """))
    for column in EDITABLE:
        builder.configure_column(column, editable=True, cellStyle={"backgroundColor":"#EAF2E7"}, width=200)
    builder.configure_column("Status",cellEditor="agSelectCellEditor",cellEditorParams={"values":STATUSES},width=145)
    builder.configure_column("Notes",cellEditor="agLargeTextCellEditor",cellEditorPopup=True,cellEditorParams={"maxLength":12000},width=250)
    builder.configure_column("Follow-up",
        editable=JsCode("p => !p.data._suite_followup"),
        cellStyle=JsCode("p => p.data._suite_followup ? {} : {backgroundColor:'#EAF2E7'}"),
        headerTooltip="MM/DD/YYYY. For scheduled reminders, open the prospect and choose Set follow-up.")
    builder.configure_columns(["Follow-up", "Checked", "Source date", "Contact source date"], comparator=US_DATE_SORT)
    builder.configure_column("People",headerName='Person / company role',width=300,headerTooltip='Roles and evidence are shown explicitly. Registered agents and regulatory contacts do not establish beneficial ownership.')
    builder.configure_column('Cell number',width=190,headerTooltip='Only numbers identified as mobile in the cited source. Blank means unavailable.')
    builder.configure_column('Activity',width=190,headerTooltip='Regulatory status, not confirmation that the station is operating today. Imports currently focus on active/in-use records.')
    builder.configure_column('UST installation dates',width=210,headerTooltip='Source-reported tank installation dates; may be estimated. Individual tank dates and statuses are in Source details.')
    builder.configure_column("Addresses",width=240)
    builder.configure_grid_options(singleClickEdit=True,stopEditingWhenCellsLoseFocus=True,getRowId=JsCode("function(params) { return params.data._id; }"),rowHeight=42,quickFilterText=quick)
    grid_options=builder.build()
    grid_options['onGridReady']=COLUMN_TOOL
    grid_options['onCellDoubleClicked']=DETAIL_DOUBLE_CLICK
    grid_options['defaultCsvExportParams']={'fileName':'station-leads.csv','processCellCallback':CSV_CELL,'columnKeys':['Company']+[c for c in columns if c not in ['Save'] and not c.startswith('_')]}
    for column in grid_options['columnDefs']:
        column['hide']=column['field'] not in ['Company','Save']+columns
    revisions = '|'.join(gid + history.get(gid,{}).get('updated_at','') + json.dumps(byid[gid],sort_keys=True,default=str) for gid in byid)
    layout=json.dumps([columns,quick,floating,st.session_state.get(prefix+'grid-reset',0),sorted(managed_followups.intersection(byid))])
    grid_key = "toolbar-" + prefix + hashlib.sha256((revisions+layout).encode()).hexdigest()[:12]
    saved_view = st.session_state.get("saved_grid_view_" + prefix)
    if saved_view and saved_view["layout"] == layout and saved_view["search"] == st.session_state.get("search"):
        grid_options["initialState"] = saved_view["state"]
    grid_css=dict(GRID_CSS)
    grid_css.update(GRID_TOOLBAR_CSS)
    response = AgGrid(frame,gridOptions=grid_options,key=grid_key,height=618,theme="streamlit",custom_css=grid_css,show_toolbar=True,show_search=True,show_download_button=True,enable_enterprise_modules=False,allow_unsafe_jscode=True,update_on=["cellValueChanged"],server_sync_strategy="client_wins",use_json_serialization=True)
    if response.grid_state:
        st.session_state["saved_grid_view_" + prefix] = {
            "layout": layout, "search": st.session_state.get("search"), "state": response.grid_state
        }
    data = response.data
    if data is None:
        data = frame
    if isinstance(data, str):
        data = pd.DataFrame(json.loads(data))
    changed = data.astype(object).where(pd.notna(data), "").to_dict("records")
    for row in changed:
        if row.get("_id") in managed_followups and row["_id"] in byid:
            row["Follow-up"] = byid[row["_id"]]["Follow-up"]
        if row.get("_id") in byid:
            drafts[row["_id"]] = {field:row.get(field,"") for field in EDITABLE}
    processed = st.session_state.setdefault("processed_row_saves", {})
    # Commit only the row whose own Save button was clicked. Editing alone never writes storage.
    for row in changed:
        gid = row.get("_id")
        token = str(row.get("_save_token") or "")
        if gid not in byid or not token or processed.get(gid)==token:
            continue
        try:
            changes = changes_from_rows([byid[gid]], [row])
            if not changes:
                payload = dict(status=history.get(gid,{}).get("status","Saved"),notes=row.get("Notes", ""),follow_up=follow_up_iso(row.get("Follow-up", "")),confirmed_phone=row.get("Confirmed phone", ""))
                if payload["status"]=="New": payload["status"]="Saved"
            else:
                payload = changes[0]["payload"]
            payload['snapshot']=snapshot_sites(groups[gid])
            pending = st.session_state.setdefault('pending_grid_events', {})
            event = pending.get(gid)
            if not event or event['payload'] != payload:
                event = make_event("prospect",gid,payload)
                pending[gid] = event
            store.append(event)
        except ValueError as exc:
            processed[gid]=token
            st.error(str(exc))
            return
        except Exception:
            processed[gid]=token
            st.error("This row did not confirm saving. Your draft remains in the table; click its Save button to retry.")
            return
        processed[gid]=token
        drafts.pop(gid,None)
        st.session_state['pending_grid_events'].pop(gid,None)
        st.session_state.flash = "Saved " + byid[gid]["Company"] + ". Other row drafts remain unsaved."
        st.rerun()
    opened = [row for row in changed if row.get("_detail_token")]
    if opened:
        request = max(opened, key=lambda row: str(row["_detail_token"]))
        gid = consume_detail(grid_key, request.get("_id"), request["_detail_token"], byid)
        if gid:
            st.session_state[prefix+'record-choice'] = gid
            st.session_state.record_dialog_prefix = prefix
            st.session_state.record_research_prefix = prefix
    if st.session_state.get('record_dialog_prefix') == prefix:
        open_prospect(groups, byid, prefix)
    st.caption("Pale green cells are editable. Each Save button saves only its row. Follow-up dates use MM/DD/YYYY. Unsaved drafts are lost if you close the browser.")
    st.caption('Grid tools: use the filter boxes below column names to narrow this page, click a column name to sort, and drag column edges to resize. Use the search and filters above to search all results in the selected location.')
    st.download_button("Download displayed page",safe_csv([{k:v for k,v in row.items() if k!="_id"} for row in original]),prefix+"calling-list.csv","text/csv",key=prefix+"export")
    if st.session_state.get('recovered_drafts'):
        with st.expander('Recover drafts from an older saved version'):
            st.json(st.session_state['recovered_drafts'])
    with st.expander("Source records — view in a table"):
        evidence = record_evidence
        details = []
        for sites in groups.values():
            for r in sites:
                key=r["state"]+":"+r["facility_id"]+":"+r["entity_id"]
                details.append(evidence.get(key, {"Station":r["station"],"Address":r["address"],"City":r['city'],"County":r.get('county','') or 'Not resolved',"County match":r.get('county_geocode_match',''),"Fuel facility ID":r["facility_id"],"Property account":r.get("property_account",""),"Property owner":r["property_owner"] or 'Unconfirmed',"Ownership match":r.get('ownership_match','unconfirmed'),"Property match basis":r.get('source_match_confidence',''),"Registered operator":r["operator"] or 'Not supplied',"Registered permittee":r.get('registered_permittee','') or 'Not supplied',"Business match":r.get('business_match',''),"Registered tank owner":r.get('tank_owner','') or 'Not supplied','Fuel record status':r.get('facility_status',''),'Source date':r.get('source_date',''),'Retrieved':r.get('checked_at','')}))
        details = [{field: display_dates(value) if "date" in field.casefold() or field == "Retrieved" else value
                    for field, value in record.items()} for record in details]
        read_only_grid(details,key=prefix+'source-records')
        st.download_button("Download source records",safe_csv(details),"source-records.csv","text/csv",key=prefix+"evidence-export")
        st.caption("Property and business file matches are labeled Likely and include their address match basis. A tax permit does not prove deed ownership; a parcel owner does not prove who operates the station. Registered tank owners are separate from landowners.")
    with st.expander("Original dataset download pages"):
        st.caption("These links open source collections, not individual station records. The matched records are in the table above.")
        seen=set()
        for sites in groups.values():
            for r in sites:
                for label,field in [("Fuel dataset page","fuel_source"),("Business permit dataset page","business_source"),("Property dataset page","property_source"),("Facility-contact download","contact_source"),("County lookup source","county_source")]:
                    url=r.get(field)
                    if url and url not in seen:
                        seen.add(url)
                        st.link_button(label,url)

with find_tab:
    search_action = st.empty()
    names = sorted(states, key=lambda k: (k != "TX", states[k]["name"]))
    a, b, c = st.columns([1, 1, 2])
    state = a.selectbox("State", names, format_func=lambda code: states[code]["name"],key='inventory-state')
    area_label = b.selectbox("Search by", ["City", "County"])
    area_type = area_label.lower()
    areas = ['All locations'] + area_options(area_directory, search_records, state, area_type)
    if not areas:
        c.selectbox(area_label, ["Data connection pending"], disabled=True)
        search_action.button("Find prospects", key="find_prospects_action", type="primary", disabled=True)
        st.info(f"{states[state]['name']}: official fuel source located. Property/business matching is not connected yet; no qualifying coverage is claimed.")
    else:
        def area_name(name):
            return name+(' Parish' if state=='LA' else ' County') if name!='All locations' and area_type=='county' else name
        area = c.selectbox(area_label, areas, index=areas.index("Houston") if state=='TX' and area_type == "city" and "Houston" in areas else 0,format_func=area_name)
        connected = state in fuel_coverage or any(r['state']==state and (area=='All locations' or norm(r.get(area_type))==norm(area)) for r in records)
        state_areas = area_directory.get('states', {}).get(state, {})
        if state_areas:
            st.caption(f"{len(state_areas.get('counties', []))} counties/parishes · {len(state_areas.get('cities', [])):,} cities, towns and Census places. City names follow source mailing addresses.")
        if state=='TN':
            tn_area=select_inventory(search_records,state,area_type,area)
            unresolved=sum(not r.get('county') for r in tn_area)
            if unresolved:st.caption(f"County search uses the Census address match. {unresolved:,} facilities in this selection could not be placed in a county and remain searchable by city.")
        baseline=select_inventory(search_records,state,area_type,area)
        capability=filter_capabilities(baseline)
        context=f'{state}:{area_type}:{area}'
        matched_here=select_inventory(records,state,area_type,area)
        view_options=['All imported fuel sites']+(['Matched property + business'] if matched_here else [])
        if st.session_state.get('view:'+context,'All imported fuel sites') not in view_options:st.session_state['view:'+context]='All imported fuel sites'
        if not capability['count']:st.session_state['size:'+context]='Any / unknown'
        view = st.radio('Show',view_options,horizontal=True,key='view:'+context)
        retail_only = st.checkbox('Only source-classified retail facilities',value=True,key='retail:'+context)
        size_filter=st.selectbox('Known registered sites',['Any / unknown','1 known site','2–5 known sites','6+ known sites','Count unknown'],disabled=not capability['count'],key='size:'+context)
        include_non_retail=st.checkbox('Also include identified non-retail facilities',value=False,disabled=retail_only,key='non-retail:'+context)
        d,e=st.columns([2,1])
        evidence_filter=d.selectbox('Ownership evidence',['Any','Real estate owner identified','Business operator identified','Both'],key='evidence:'+context)
        phone_only=e.checkbox('Only rows with a usable phone',key='phone-only:'+context)
        query=st.text_input('Search name, address or registered party',key='query:'+context)
        only_new = st.checkbox("New prospects only", value=True,key='new:'+context)
        if baseline:
            st.caption(f"{len(baseline):,} imported fuel facilities in {area if area!='All locations' else states[state]['name']} before filters.")
            unavailable=[]
            if not capability['count']:unavailable.append('owner-site counts')
            if not capability['retail']:st.info('This state source does not label retail status. By default, unclassified locations are hidden. Uncheck “Only source-classified retail facilities” to include them as unverified research leads.')
            if unavailable:st.info('This source does not supply '+ ' or '.join(unavailable)+'. Unknown values are not treated as zero.')
            if not matched_here:st.caption('Property/business ownership matches are not available for this area yet. These are fuel-facility research leads.')
        if not connected:
            st.info(f"{states[state]['name']}: fuel import is not connected yet. No results are claimed for this state.")
        if state in fuel_errors:st.error(fuel_errors[state])
        if state in fuel_coverage:
            st.caption(f"Fuel records retrieved {display_dates(local_day(fuel_coverage[state]['retrieved_at']))} (Arizona time). Fuel sites are research leads, not confirmed sellers. Counts concern registered entities; related LLCs may be missing.")
            omitted=sum(v for k,v in fuel_coverage[state].get('quality',{}).items() if k.endswith('_omitted'))
            if omitted:st.caption(f"{omitted} source rows/facilities were omitted for missing identity or conflicting addresses. Known-site counts remain lower bounds.")
            if fuel_refresh.get(state,{}).get('status')=='update_failed':st.warning('The latest source update failed. Showing the previous complete import and its retrieval date.')
        if search_action.button("Find prospects", key="find_prospects_action", type="primary", disabled=not connected):
            st.session_state.search = (state, area_type, area)
        selected = st.session_state.get("search")
        if connected and selected == (state, area_type, area):
            chosen=baseline
            if view=='Matched property + business':
                chosen=screen(records,states,state,area_type,area)
            chosen=filter_records(chosen,query,size_filter,retail_only,include_non_retail)
            chosen=filter_prospects(chosen,evidence_filter,phone_only)
            groups = grouped(chosen)
            visible = {k:v for k,v in groups.items() if (not only_new or history.get(k,{}).get("status","New") == "New")}
            st.subheader(f"{len(visible):,} {'prospects' if view=='Matched property + business' else 'fuel-site leads'}")
            if not visible and baseline:
                st.warning(f"{len(baseline):,} imported fuel facilities exist in this area. The current filters or saved statuses exclude them; this is not a finding of no facilities.")
                def clear_search_filters():
                    st.session_state['view:'+context]='All imported fuel sites'
                    st.session_state['retail:'+context]=False
                    st.session_state['size:'+context]='Any / unknown'
                    st.session_state['new:'+context]=False
                    st.session_state['non-retail:'+context]=True
                    st.session_state['evidence:'+context]='Any'
                    st.session_state['phone-only:'+context]=False
                    st.session_state['query:'+context]=''
                st.button('Show all imported sites in this area',on_click=clear_search_filters)
            if view=='Matched property + business':st.caption("Rules: registered active retail fuel site · property/business ownership evidence · 1–5 known stations · exclude identified chains.")
            else:st.caption("By default, only facilities the government source classifies as retail are shown. Other facilities can be included using the checkboxes above. Counts use registered facility IDs for the party in Count role; they can include non-retail sites and omit related LLCs. Ownership and corporate affiliation remain unconfirmed unless evidence is shown.")
            ids=list(visible);pages=max(1,(len(ids)+199)//200)
            if visible:st.download_button(f'Download all {len(visible):,} results',safe_csv([{k:v for k,v in row.items() if k!='_id'} for row in table_rows_with_calls(visible,history)]),'all-search-results.csv','text/csv',key='all-results:'+context)
            page=st.number_input('Results page',min_value=1,max_value=pages,value=1,step=1,key='page:'+context+':'+view+':'+str(pages))
            start=(page-1)*200
            render_grid({key:visible[key] for key in ids[start:start+200]}, "find-"+str(page))

def render_saved_tab():
    selected_status = st.multiselect("Show statuses", STATUSES[1:], default=["Saved", "Contacted", "Interested", "Follow up"])
    shown = {k:v for k,v in history.items() if v.get("status") in selected_status}
    st.caption(f"{len(shown)} prospects · Notes and status changes have a saved history.")
    import owner_desk as _desk
    from types import SimpleNamespace
    _state = desk_link_state()
    if _desk.unlinked_leads(history, _state["links"]) and st.button("Add my saved leads to my calls", key="bulk-from-saved"):   # 5C.4
        import desk_v3
        desk_v3.bulk_dialog(SimpleNamespace(history=history, links=_state["links"], props=_state["props"],
                                            owners=_desk.owners_from(suite), write_many=write_suite_many))
    saved_groups=saved_inventory_groups(ROOT,state_codes,source_records,data_events,set(shown),active_state,active_view)
    for gid,payload in shown.items():
        if gid not in saved_groups and saved_snapshot(payload):saved_groups[gid]=saved_snapshot(payload)
    if saved_groups:
        st.download_button('Download complete filtered calling list',safe_csv([{k:v for k,v in r.items() if k!='_id'} for r in table_rows_with_calls(saved_groups,history)]),'calling-list.csv','text/csv')
        saved_ids=list(saved_groups);saved_pages=max(1,(len(saved_ids)+199)//200)
        saved_page=st.number_input('Calling-list page',min_value=1,max_value=saved_pages,value=1,step=1,key='saved-page:'+str(saved_pages))
        render_grid({gid:saved_groups[gid] for gid in saved_ids[(saved_page-1)*200:saved_page*200]}, "saved-")
    for gid,value in shown.items():
        if gid not in saved_groups:
            st.write(f"{gid} · {value.get('status')} · {value.get('notes','')}")
            st.caption("No longer in the current source import. Saved history is preserved.")
    backup_ui.render_backup(events, store)

def render_sources_tab():
    coverage_stats, fuel_coverage, fuel_errors = read_inventory_catalog(
        data_stamps, contact_stamp, state_codes, source_records, data_events
    )
    st.subheader("Coverage")
    for code,message in fuel_errors.items():st.error(states.get(code,{}).get('name',code)+': '+message)
    if bundle.get("metadata"):
        meta = bundle["metadata"]
        st.caption(f"{meta['coverage']} · Matching run: {display_dates(local_day(meta['refreshed_at']))}. City means the permit outlet city.")
        if any(s.get("cache_reused") for s in meta.get("sources", {}).values()):
            st.info("This run reused earlier fuel and property snapshots. The processing date is not their source update date.")
        with st.expander("Source refresh details"):
            st.json(meta)
    st.caption("Connected fuel inventories are searchable even when ownership matches are missing. Unsupported filters are disabled for the selected area.")
    st.caption("Tennessee fuel records include registered tank owners and statewide owner counts. County names come from the free Census geocoder. Property and permit uploads appear as separate match counts below.")
    st.caption("The location selector lists the Census city/county directory separately from matched-record coverage. Additional postal city names are included when they appear in imported records.")
    coverage_rows=[]
    for code,source in states.items():
        stats=coverage_stats[code]
        supplied=lambda field:stats[field]
        county_coverage=(f"{stats['county']:,} of {stats['count']:,}" if code=='TN' and stats['count'] else 'Source supplies county' if stats['count'] and stats['county']==stats['count'] else 'Not fully resolved' if stats['count'] else 'Not connected')
        coverage_rows.append({
            'State':source['name'],
            'Fuel facilities':stats['count'] if code in fuel_coverage else 'Not connected',
            'County available':county_coverage,
            'Retail classification':stats['retail'] if stats['retail'] is not None else 'Not supplied',
            'Operator names':supplied('operator') or 'Not supplied',
            'Tank-owner names':supplied('tank_owner') or 'Not supplied',
            'Permittee names':stats['registered_permittee'] or 'Not supplied',
            'Regulatory contacts':supplied('regulatory_contact') or 'Not supplied',
            'Usable source phones':stats['phone'] or 'Not supplied',
            'Property file matches':stats['property_matches'],
            'Business permit matches':stats['business_matches'],
            'Harris matched records':stats['matched'],
            'Latest update':'Failed; prior data retained' if fuel_refresh.get(code,{}).get('status')=='update_failed' else 'Connected' if code in fuel_coverage else 'Pending'
        })
    read_only_grid(pd.DataFrame(coverage_rows).astype(str),key='coverage-grid')
    for code, source in states.items():
        count = coverage_stats[code]['matched_facilities']
        fuel=fuel_coverage.get(code)
        st.write(f"**{source['name']}** · {fuel['record_count']:,} imported fuel sites · {count} matched station records · retrieved {display_dates(local_day(fuel['retrieved_at']))}" if fuel else f"**{source['name']}** · {count} matched records; statewide fuel import pending")
        st.link_button(source['agency'], source['fuel_url'], key='source-'+code)
    with st.expander("Find an official source for a state or county"):
        st.caption("1. Search for the public record source. 2. Open the agency result and download its CSV or Excel file, if offered. 3. Upload the file in ‘Connect a public owner or business export’ below to match it to stations.")
        discovery_state = st.selectbox("State to search", list(states), format_func=lambda c: states[c]['name'], key="discovery-state")
        discovery_type = st.selectbox("Records to find", list(SEARCH_TERMS), key="discovery-type")
        discovery_area = st.text_input("County or city (optional)", placeholder="For example: Davidson County or Nashville", key="discovery-area")
        st.link_button("Search Google for official sources", official_source_search_url(states[discovery_state]['name'], discovery_type, discovery_area), key="discovery-search")
        st.caption("This free search opens official-domain results. It does not sign in or scrape a website. If an agency only has a record-by-record lookup, it needs its own tested connector; the search cannot safely import that site by itself.")
    with st.expander("Add another state or source"):
        new_name = st.text_input("State name")
        if new_name:
            st.link_button("Find official fuel and ownership websites", "https://www.google.com/search?q="+quote_plus(f"{new_name} underground storage tank facility owner data county assessor site:gov"))
        with st.form("add-source"):
            code = st.text_input("Two-letter state code", max_chars=2).upper()
            agency = st.text_input("Agency name")
            url = st.text_input("Official HTTPS website")
            if st.form_submit_button("Save source for connection"):
                if not new_name.strip() or len(code)!=2 or not code.isalpha() or not public_source(url):
                    st.error("Enter a state name, two-letter code, and official government HTTPS website.")
                else:
                    persist("source", code, dict(code=code,name=new_name.strip(),agency=agency or 'Official source',fuel_url=url,status="identified"))
        st.caption("Discovery opens a web search. Adding a link saves it for setup; it does not automatically import or verify that website's data.")
    with st.expander("Connect a public owner or business export"):
        st.caption("Download a CSV or Excel list from an official state or county website, then upload it here. Station Leads matches exact address and city, and uses ZIP when present. It skips ambiguous matches and labels every cross-source match as likely; this does not verify current deed ownership or common control.")
        states_with_fuel = [code for code in states if code in fuel_coverage]
        if states_with_fuel:
            selected_state = st.selectbox("State for this file", states_with_fuel, format_func=lambda c: states[c]['name'], key="public-match-state")
            source_type = st.selectbox("What does this file contain?", ["Property owner", "Business permit / permittee"], key="public-match-type")
            source_url = st.text_input("Official source webpage", placeholder="https://...gov/...", key="public-match-url")
            public_file = st.file_uploader("Choose a public CSV or Excel file", type=["csv", "xlsx", "xlsm"], key="public-match-file")
            if public_file:
                try:
                    source_frame = read_table(public_file)
                    columns = list(source_frame.columns)
                    suggestions = suggested_columns(columns)
                    st.caption(f"File contains {len(source_frame):,} rows. Choose the columns that describe the property or business location.")
                    a, b, c = st.columns(3)
                    address_col = a.selectbox("Street address", columns, index=columns.index(suggestions['address']), key="match-address-col")
                    city_col = b.selectbox("City", columns, index=columns.index(suggestions['city']), key="match-city-col")
                    party_col = c.selectbox("Owner / business name", columns, index=columns.index(suggestions['party']), key="match-party-col")
                    d, e = st.columns(2)
                    zip_options = ["(none)"] + columns
                    zip_col = d.selectbox("ZIP code, if included", zip_options, index=zip_options.index(suggestions['zip']), key="match-zip-col")
                    account_options = ["(none)"] + columns
                    account_col = e.selectbox("Parcel or permit number, if included", account_options, index=account_options.index(suggestions['account']), key="match-account-col")
                    phone_options = ["(none)"] + columns
                    phone_guess = next((col for col in columns if "PHONE" in norm(col) or "TELEPHONE" in norm(col)), "(none)")
                    phone_col = st.selectbox("Public phone, if included", phone_options, index=phone_options.index(phone_guess), key="match-phone-col")
                    mapping = dict(address=address_col, city=city_col, party=party_col, zip=zip_col, account=account_col, phone=phone_col)
                    match_view=active_view if selected_state==active_state else state_views(ROOT,selected_state,source_records,data_events)
                    proposed, match_counts = match_rows(match_view['search'], source_frame, mapping, selected_state, source_type, source_url)
                    del match_view
                    st.write(f"**{match_counts['matched']} likely matches** · {match_counts['ambiguous']} ambiguous or repeated locations skipped · {match_counts['unmatched']} locations not found")
                    if proposed:
                        read_only_grid(pd.DataFrame([{"Facility ID":u['facility_id'],"Matched name":u['fields'].get('property_owner',u['fields'].get('registered_permittee')),"Match basis":u['fields']['source_match_confidence']} for u in proposed[:20]]),key='match-preview-grid')
                    if len(proposed) > 150:
                        st.info("This save supports 150 matches at a time. Filter the public file to a smaller city or county and upload it again.")
                    elif proposed:
                        match_payload = {"updates": proposed}
                        if len(json.dumps(match_payload, ensure_ascii=False)) > 35000:
                            st.info("This group of matches is too large for one safe save. Filter the file to a smaller city or county and upload it again.")
                        elif st.button("Save these likely matches", type="primary", key="apply-public-matches"):
                            persist("enrichment", selected_state, match_payload)
                except (ValueError, TypeError, KeyError, pd.errors.ParserError, OSError) as exc:
                    st.error(str(exc))
    with st.expander("Import prepared records"):
        st.caption("Setup tool: load normalized records produced by a tested source adapter. Replaces that state's current import and preserves saved history. Not a raw government-file importer.")
        upload = st.file_uploader("Prepared JSON records", type=["json"])
        if upload:
            try:
                imported = validate_import(json.loads(upload.getvalue()))
                codes = {r['state'] for r in imported}
                if len(codes)!=1 or not codes.issubset(states):
                    raise ValueError("Import one registered state at a time.")
                st.write(f"{len(imported)} records validated; screening will still exclude records without required evidence.")
                # Split into small durable events through multiple chunks would need a commit marker.
                # Refuse large event payloads rather than saving only half an import.
                if len(json.dumps({'records':imported})) > 40000:
                    st.info("This import needs the deployment data pipeline. Publish a validated data/dataset.json bundle and redeploy; the live Sheet history remains separate.")
                elif st.button("Apply import"):
                    persist("import",next(iter(codes)),{'records':imported})
            except (ValueError,TypeError,KeyError):
                st.error("The file is not a valid single-state prepared import. See SETUP.md for the schema.")


if saved_tab.open:
    with saved_tab:
        render_saved_tab()
if sources_tab.open:
    with sources_tab:
        render_sources_tab()
