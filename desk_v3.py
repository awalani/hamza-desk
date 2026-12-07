"""The Calling desk, one screen (BLUEPRINT_V3.md section 5, 5A, 5B, 5C).

A list on the left (today's calls), the person on the right (numbers, one note box, history). He types what happened the way he
writes it in Excel; shorthand.py reads it. Everything saved is a new history row. The look is plain on purpose: Phase 4 restyles it.
"""
import html
import re
import time
from datetime import date, datetime

import pandas as pd
import streamlit as st

import call_lists as cl
import owner_desk as desk
import research
import sell_chance as sc
import tries as dials
import theme
import app_help
from suite_model import CALL_OUTCOMES, OWNER_STAGES, OWNER_STATUSES, PHONE_STATES, STAGES

TODAY = "Today's calls"
EXTRA_COLUMNS = {"x_tries": "Tries", "x_last_outcome": "Last outcome", "x_last_date": "Last call date", "x_notes": "All notes", "x_band": "Sell chance", "x_reason": "Why not on today's list"}
EMPTY_FRAME_COLUMNS = [" ", "Name", "Tries", "Next", "Store · Business", "Flags"]


@st.cache_resource(show_spinner=False)
def fuel_index():
    try:
        return research.load_index()
    except Exception:
        return research.Index([], {})


# ---------------------------------------------------------------- one run's data

class Desk:
    """Everything the screen needs, worked out once per run from the saved history."""

    def __init__(self, suite, write_many, today, now, history, store):
        self.suite, self.write_many, self.today, self.now, self.history, self.store = suite, write_many, today, now, history, store
        self.rows = desk.desk_rows(suite, today)
        self.by_key = {r["key"]: r for r in self.rows}
        self.owners = {r["owner_id"]: r["owner"] for r in self.rows if r["owner_id"]}
        self.props = desk.properties_from(suite)
        self.prefs = cl.prefs_from(suite)
        self.index = fuel_index()
        self.lead_links = desk.link_leads(self.owners, history)
        self.results = sc.score_all(self.rows, self.index, today, self.lead_sites_for)
        self.bands = sc.scores_of(self.results)        # the call order: highest sell-chance score first
        self.links = research.station_links(suite, history, self.index)
        self.groups = cl.classify_all(self.rows, today, self.prefs)
        self.also = cl.sharing(self.rows)
        self.cold_reasons = {r["key"]: why for r, why in cl.cold_all(self.rows, today, self.prefs, self.bands, self.groups)}
        self.frozen = cl.current_daylist(suite, today)

    def sites_for_owner(self, owner):
        lead = self.lead_links.get(owner["id"])
        return desk.lead_sites(self.history[lead]) if lead else ()

    def lead_sites_for(self, row):
        lead = self.lead_links.get(row["owner_id"])
        return desk.lead_sites(self.history[lead]) if lead else None


def pill(status):
    css = f" sp-{theme.slug(status)}" if status in theme.STATUS else ""
    return f'<span class="d3-pill{css}">{html.escape(status or "No status")}</span>'


def save_all(write_many, saves, message, after=None):
    """One batch. A failed save keeps the same events so Retry cannot duplicate anything."""
    st.session_state.desk_retry = (saves, message)
    if not write_many(saves):
        return False
    st.session_state.pop("desk_retry", None)
    st.session_state.desk_flash = message
    if after:
        after()
    st.rerun()


def open_key(key):
    st.session_state.desk_open = key
    st.session_state.pop("desk_saved", None)
    st.session_state.desk_ver = st.session_state.get("desk_ver", 0) + 1


# ---------------------------------------------------------------- the screen

def render_desk(suite, write_many, today, now, history, store):
    started = time.perf_counter()
    d = Desk(suite, write_many, today, now, history, store)
    st.session_state.desk_timing = round((time.perf_counter() - started) * 1000)
    if (opened := st.session_state.pop("desk_owner", None)) and opened in d.by_key:   # links from Find leads and Deals
        st.session_state.desk_open = opened
        st.session_state.pop("desk_table", None)
        st.session_state.pop("desk_saved", None)
    if st.session_state.pop("desk_table_off", False):      # widget values can only be changed before the widget is drawn
        st.session_state.desk_table = False
    if st.session_state.pop("desk_q_clear", False):
        st.session_state.desk_q = ""
    with st.container(key="desk3"):
        if flash := st.session_state.pop("desk_flash", None):
            st.success(flash)
        if retry := st.session_state.get("desk_retry"):
            st.warning("The last save did not finish. Nothing is lost. Press Retry.")
            if st.button("Retry save", type="primary", key="desk-retry"):
                save_all(write_many, *retry)
        if not freeze_today(d):
            return
        if app_help.first_day_visible(d.suite):
            st.html(f'<div class="d3-first">{html.escape(app_help.FIRST_DAY_LINE)}</div>')
        if st.session_state.get("desk_table") and not st.session_state.get("desk_table_seen"):
            st.session_state.desk_table_seen = True       # the first time Table is on: everyone, not just today's calls
            if show_choice() == TODAY:
                st.session_state.desk_show = "All"
        top_bar(d)
        shown = shown_rows(d)
        if line := cl.filter_summary(filters(), shown):
            st.caption(line)
        progress_line(d)
        st.html(app_help.color_key_html())
        if st.session_state.get("desk_table"):
            table_view(d, shown)
        else:
            desk_body(d, shown)


def freeze_today(d):
    """The first open of each day builds today's list and saves it (5A.3). Returns False when the page should stop (a rerun is coming)."""
    if d.frozen is not None or not d.rows:
        return True
    event = cl.build_daylist(d.rows, d.today, d.now, d.prefs, d.bands, d.suite)
    if d.write_many([event]):
        st.rerun()
    d.frozen = event[2]["owners"].split()      # the save did not confirm: show an unfrozen list for now, try again next run
    return True


def top_bar(d):
    with st.container(key="desk3_bar"):
        _top_bar(d)


def _top_bar(d):
    left, show, filt, tab, new, more = st.columns([4.6, 3, 1.3, 1.2, 1.2, 0.8], vertical_alignment="bottom")
    left.text_input("Search", key="desk_q", placeholder="Search name, station, phone, street, note, #ID", label_visibility="collapsed")
    count = len(cl.todays_calls(d.rows, d.frozen, d.today, d.prefs, d.bands)[0])
    # The count is part of the option text itself: a label made by format_func kept its old number after Rebuild (it is not part of what Streamlit compares).
    cold_label = f"{cl.COLD_ALL} · {len(d.cold_reasons)}"
    options = [f"{TODAY} ({count})", *[cold_label if c == cl.COLD_ALL else c for c in cl.SHOW_CHOICES if c != TODAY], *[s for s in OWNER_STATUSES if s in desk.STATUS_COLORS]]
    if str(st.session_state.get("desk_show") or TODAY).startswith(TODAY):
        st.session_state.desk_show = options[0]
    elif str(st.session_state.get("desk_show")).startswith(cl.COLD_ALL):
        st.session_state.desk_show = cold_label
    show.selectbox("Show", options, key="desk_show", label_visibility="collapsed")
    with filt.popover("Filter ●" if cl.filter_active(filters()) else "Filter", width="stretch"):
        filter_menu(d)
    tab.toggle("Table", key="desk_table")
    if new.button("+ New", key="desk-new", width="stretch"):
        new_dialog(d)
    with more.popover("⋯", width="stretch"):
        list_menu(d)


def filters():
    """The Filter popover's settings, as one dict (call_lists.filter_rows reads it)."""
    s = st.session_state
    return {"statuses": list(s.get("desk_f_status") or []), "cities": list(s.get("desk_f_city") or []),
            "tries_min": int(s.get("desk_f_tmin") or 0), "tries_max": int(s.get("desk_f_tmax") if s.get("desk_f_tmax") is not None else cl.TRIES_ANY_MAX),
            **{k: bool(s.get(f"desk_f_{k}")) for k, _ in cl.FILTER_TOGGLES}}


def clear_filters():
    s = st.session_state
    s.desk_f_status, s.desk_f_city = [], []
    for k in ("desk_f_tmin", "desk_f_tmax"):      # removed, not set: the boxes then come back at their own starting values (0 and 99)
        s.pop(k, None)
    for k, _ in cl.FILTER_TOGGLES:
        s[f"desk_f_{k}"] = False


def filter_menu(d):
    counts = {}
    for r in d.rows:
        key = r["status"] if r["owner_id"] else cl.NO_OWNER
        counts[key] = counts.get(key, 0) + 1
    statuses = [s for s in OWNER_STATUSES if s in counts] + ([cl.NO_OWNER] if cl.NO_OWNER in counts else [])
    # the numbers are part of the option text on purpose: a label made by format_func can keep an old number (see the Show picker)
    st.multiselect("Status", statuses, key="desk_f_status", format_func=lambda s: f"{s} ({counts.get(s, 0)})", placeholder="Any status")
    cities = sorted({r["city"] for r in d.rows if r.get("city")})
    st.multiselect("City", cities, key="desk_f_city", placeholder="Any city")
    # The starting values are given to the boxes themselves (value=), not put in session state first. With only session state,
    # the browser could draw "Tries up to" at its own default of 0 when the menu first opened and send 0 back: the list then
    # quietly shrank to people with 0 tries (seen twice on the test app, 2026-12-06).
    lo, hi = st.columns(2)
    lo.number_input("Tries from", 0, cl.TRIES_ANY_MAX, value=0, key="desk_f_tmin")
    hi.number_input("Tries up to", 0, cl.TRIES_ANY_MAX, value=cl.TRIES_ANY_MAX, key="desk_f_tmax", help=f"{cl.TRIES_ANY_MAX} means no limit")
    for k, label in cl.FILTER_TOGGLES:
        st.toggle(label, key=f"desk_f_{k}")
    st.button("Clear filters", key="desk-f-clear", type="tertiary", on_click=clear_filters)


def show_choice():
    """The Show picker without the count: "Today's calls (60)" is just "Today's calls"."""
    value = str(st.session_state.get("desk_show") or TODAY)
    return TODAY if value.startswith(TODAY) else cl.COLD_ALL if value.startswith(cl.COLD_ALL) else value


def shown_rows(d):
    query = (st.session_state.get("desk_q") or "").strip()
    show = show_choice()
    deal_owners = {x.get("owner") for x in d.suite.by("deal").values()}
    rows = cl.show_rows(d.rows, show, d.today, d.prefs, d.frozen, d.bands, deal_owners)
    if query:
        hits = desk.search_rows(rows, query)
        if not hits and show != "All":
            hits = desk.search_rows(d.rows, query)
            if hits:
                st.caption(f"No match in {show}. Showing all matches.")
        rows = hits
    rows = cl.filter_rows(rows, filters())
    st.session_state.desk_shown_keys = [r["key"] for r in rows]
    return rows


def progress_line(d):
    listed, _ = cl.todays_calls(d.rows, d.frozen, d.today, d.prefs, d.bands)
    p = cl.progress(d.rows, listed, d.today)
    due = sum(1 for r in d.rows if cl.is_follow_up_due(r, d.groups[r["key"]], d.today))
    tasks = d.suite.due_today(d.today) if hasattr(d.suite, "due_today") else 0
    plural = lambda n, one, many: f"{n} {one if n == 1 else many}"
    text = (f"Today's list {p['done']} / {p['size']} done · {plural(p['tries'], 'try', 'tries')} · {plural(p['talks'], 'talk', 'talks')} · "
            f"{plural(due, 'follow-up', 'follow-ups')} due")
    st.markdown(f'<div class="d3-progress">{html.escape(text)}</div>', unsafe_allow_html=True)
    if tasks:
        if st.button(f"{tasks} task{'s' if tasks != 1 else ''} due", key="desk-tasks", type="tertiary"):
            st.session_state.suite_route = {"suite_page": "Tasks & calendar"}
            st.rerun()


# ---------------------------------------------------------------- list and card

@st.fragment
def desk_body(d, shown):
    with st.container(key="desk3_cols_open" if st.session_state.get("desk_open") in d.by_key else "desk3_cols"):   # phone: card first once one is open
        list_col, card_col = st.columns([5, 7], gap="large")
        with list_col:
            list_view(d, shown)
        with card_col:
            card_view(d, shown)


def short_words(text, limit=24):
    """His own next-step words for the list, cut to about 24 characters."""
    text = " ".join((text or "").split())
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def next_line(row):
    """Muted card line: the next date (when set) and his own next-step words."""
    parts = []
    if row.get("next_date") and row.get("next_label"):
        parts.append(f"Next call {row['next_label']}")
    if (row.get("next_words") or "").strip():
        parts.append(f"Next step: {row['next_words'].strip()}")
    return " · ".join(parts)


def list_frame(d, shown):
    rows = []
    for r in shown:
        group = d.groups[r["key"]]
        flags = cl.row_flags(r)
        if note := cl.follow_up_label(r, group):
            flags.insert(0, note)
        if also := cl.also_text(r, d.also):
            flags.insert(0, also)
        if show_choice() == cl.COLD_ALL and d.cold_reasons.get(r["key"]):
            flags.insert(0, d.cold_reasons[r["key"]])
        rows.append({" ": "", "Name": ("✓ " if r["done_today"] else "") + r["name"], "Store · Business": " · ".join(x for x in (r["store"], r["business"]) if x) or r["station_label"],
                     "Tries": dials.tries_label(r["tries"]) if r["owner_id"] else "", "Next": r["next_label"] or short_words(r.get("next_words", "")),
                     "Flags": " · ".join(flags)})
    return pd.DataFrame(rows, columns=EMPTY_FRAME_COLUMNS)


def list_view(d, shown):
    frame = list_frame(d, shown)
    grid_height = min(560, 38 + 35 * len(frame))
    # the grid is drawn lower and taller than the box Streamlit gives it, so "Add 10 more" would sit on it: reserve the real height
    st.html(f'<div id="desk-list"></div><style>.st-key-desk3 [class*="st-key-desk-list"]{{min-height:{grid_height + 56}px}}</style>')
    open_key_now = st.session_state.get("desk_open")

    def paint(row):      # no colour here depends on light or dark, so a Mac switch cannot leave the grid in the old colours
        r = shown[row.name]
        out = [""] * len(row)
        if r["status"] in desk.STATUS_COLORS:
            out[0] = f"background-color:{desk.STATUS_COLORS[r['status']][0]}"
        if r["key"] == open_key_now:
            out = [x + ";background-color:rgba(14,124,107,.22)" if i else x for i, x in enumerate(out)]
        return out
    if frame.empty:
        st.info("No one on the desk yet. Press + New to add the first station." if not d.rows else "Nothing here. Change Show above, or press + New.")
        return
    event = st.dataframe(frame.style.apply(paint, axis=1), hide_index=True, width="stretch", height=grid_height,
                         column_config={" ": st.column_config.Column(" ", width=14), "Name": st.column_config.Column("Name", width=150),
                                        "Tries": st.column_config.Column("Tries", width=70), "Next": st.column_config.Column("Next", width=80),
                                        "Store · Business": st.column_config.Column("Store · Business", width=160)}, on_select="rerun", selection_mode="single-row", key=f"desk-list-{st.session_state.get('desk_ver', 0)}")
    picked = event.selection.rows if event and event.selection else []
    if picked:
        open_key(shown[picked[0]]["key"])
        st.rerun(scope="fragment")      # only the desk reruns, not the top bar or other pages
    if show_choice() == TODAY and d.frozen is not None:
        more, csv = st.columns(2)
        if more.button("Add 10 more", key="desk-more", type="tertiary"):
            try:
                event, added = cl.add_more(d.rows, d.suite, d.today, d.now, d.prefs, d.bands)
            except ValueError as exc:
                st.error(str(exc))
            else:
                save_all(d.write_many, [event], f"Added {added} more to today's list." if added else "Nobody else is ready to call.")
        listed = cl.todays_calls(d.rows, d.frozen, d.today, d.prefs, d.bands)[0]
        csv.download_button("Download today's list", cl.csv_text(listed, d.also, d.today), file_name=f"calls-{d.today.isoformat()}.csv",
                            mime="text/csv", key="desk-csv", type="tertiary")


def card_view(d, shown):
    if saved := st.session_state.get("desk_saved"):
        saved_line(d, saved)
    key = st.session_state.get("desk_open")
    row = d.by_key.get(key)
    if row is None:
        st.session_state.pop("desk_open", None)
        st.info("Pick someone on the left, or press + New.")
        return
    st.markdown('<a class="d3-back" href="#desk-list">‹ Back to list</a>', unsafe_allow_html=True)      # phone only (CSS)
    card(d, row, shown)


def card(d, row, shown):
    owner = row["owner"] or {}
    oid = row["owner_id"]
    result = d.results.get(row["key"], {})
    with st.container(key="desk3_head"):      # name and pill, then the small status picker beside them (phone too)
        head, change = st.columns([4, 2], vertical_alignment="center")
        name_html = html.escape(row["name"])
        head.markdown(f'<span class="d3-name"{" style=\'opacity:.6;font-weight:400\'" if row.get("no_name") else ""}>{name_html}</span>{pill(row["status"]) if oid else ""}', unsafe_allow_html=True)
        if oid:
            current = row["status"] if row["status"] in OWNER_STATUSES else OWNER_STATUSES[0]
            new = change.selectbox("Status", OWNER_STATUSES, index=OWNER_STATUSES.index(current), key=f"desk-status-{row['key']}",
                                   label_visibility="collapsed")
            if new != current:
                save_all(d.write_many, [("suite_owner", oid, desk.card_payload(owner, status=new))], f"{row['name']} is now {new}.")
    if who := " · ".join(x for x in (row.get("store"), row.get("business")) if x):
        st.markdown(f'<div class="d3-muted">{html.escape(who)}</div>', unsafe_allow_html=True)
    if row.get("unlinked_pid"):
        link_picker(d, row)
    if undo := st.session_state.get("desk_link_undo"):
        if st.button(f"Undo: notes moved to {undo['name']}", key="desk-link-undo", type="tertiary"):
            save_all(d.write_many, undo["restore"], "Put the notes back where they were.", after=lambda: st.session_state.pop("desk_link_undo", None))
    stations = ", ".join(x for x in (row["station_label"], row["street"], row["city"]) if x)
    pids = f' <span class="d3-muted">· {", ".join("Station #" + p for p in row["pids"])}</span>' if row["pids"] else ""
    st.markdown(f'{html.escape(stations)}{pids}', unsafe_allow_html=True)
    if not oid:
        st.caption("No owner yet. Add one under Details, or press + New.")
        details(d, row, result)
        return
    tries_block(d, row, result)
    cold_action(d, row)
    numbers(d, row)
    note_form(d, row, shown)
    history_block(row)
    details(d, row, result)
    more(d, row)


def link_picker(d, row):
    """A note card Hamza's Excel could not link: pick the person its notes belong to; one new event per note, nothing deleted, Undo puts them back."""
    owner = row["owner"]
    choices = desk.link_choices(row, d.rows)
    st.caption(f"{len(owner['log'])} note{'s' if len(owner['log']) != 1 else ''} here are not linked to a person yet.")
    if not choices:
        st.caption("No contact on this Property ID or at a station with this name.")
        return
    labels = {r["key"]: " · ".join(x for x in (r["name"], r["store"], r["business"]) if x) + (f" ({r['pid']})" if r["pid"] else "") for r in choices}
    pick = st.selectbox("Link to…", ["(choose)", *labels], format_func=lambda k: labels.get(k, k), key=f"desk-link-{row['key']}")
    if pick != "(choose)" and st.button(f"Move {len(owner['log'])} note{'s' if len(owner['log']) != 1 else ''} to {labels[pick]}", key=f"desk-link-go-{row['key']}", type="primary"):
        saves, restore = desk.link_note_saves(owner, d.by_key[pick]["owner_id"])
        st.session_state.desk_link_undo = {"name": d.by_key[pick]["name"], "restore": restore}
        save_all(d.write_many, saves, f"Moved {len(saves)} note{'s' if len(saves) != 1 else ''} to {d.by_key[pick]['name']}.", after=lambda: open_key(pick))


def cold_action(d, row):
    """Move to cold calls: one tap sets the status to Cold call (one owner event). Not for Don't call again or for people already there."""
    owner = row["owner"]
    if row["status"] in ("Cold call", "Don't call again"):
        return
    if st.button("Move to cold calls", key=f"cold-on-{row['key']}", type="tertiary"):
        save_all(d.write_many, [("suite_owner", owner["id"], desk.card_payload(owner, **cl.move_to_cold(row, d.today)))], f"{row['name']} is now Cold call.",
                 after=lambda: st.session_state.pop(f"desk-status-{row['key']}", None))      # the status picker must show the new value


def tries_block(d, row, result):
    info = row["tries"]
    st.markdown(f'<div class="d3-muted">{html.escape(dials.tries_line(info, d.today))}</div>', unsafe_allow_html=True)
    if line := next_line(row):
        st.markdown(f'<div class="d3-muted">{html.escape(line)}</div>', unsafe_allow_html=True)
    group = d.groups[row["key"]]
    why = {"Follow-up": "Follow-up due" if cl.is_follow_up_due(row, group, d.today) else "Follow-up", "Cold call": "Cold call: fewest tries first"}.get(group, group)
    flags = cl.row_flags(row)
    if also := cl.also_text(row, d.also):
        flags.insert(0, also)
    st.markdown(f'<div class="d3-muted">{html.escape(why)}</div>' + "".join(f'<span class="d3-flag">{html.escape(f)}</span>' for f in flags),
                unsafe_allow_html=True)
    if result:
        tops = " · ".join(f"{r['text']}" for r in result["top"]) or "No public record matched yet"
        st.markdown(f'<span class="d3-band bd-{result["band"].lower()}">{result["band"]} sell chance</span> '
                    f'<span class="d3-muted">estimate · {html.escape(tops)}</span>', unsafe_allow_html=True)
        if result["buyer"]:
            st.caption("Tagged Buyer: " + result["buyer_text"])
    for hint in cl.card_hints(row, d.today)["hints"]:
        st.caption(hint)


def numbers(d, row):
    owner = row["owner"]
    order = cl.card_hints(row, d.today)["numbers"]
    wrong = [p for p in owner["phones"] if p.get("state") == "Wrong"]
    if not order and not wrong:
        st.caption("No numbers yet. Add one under Details.")
    by_number = row["tries"]["by_number"]
    for number in order:
        label = desk.pretty(number)
        copy_html(label, f"{row['key']}-{desk.ten(number)}")
        if by_number.get(desk.ten(number)):
            st.caption(f"{by_number[desk.ten(number)]} tries on this number")
    for phone in wrong:
        st.markdown(f'<div class="d3-wrong">{html.escape(desk.pretty(phone["number"]))}</div>', unsafe_allow_html=True)


def copy_html(label, key):
    """Click the number to copy it. Calls are made in Webex, so there is no dial link.
    If the browser refuses the clipboard, the number is selected and copied the old way; if that fails too it stays selected for Cmd/Ctrl+C."""
    uid = "ph" + re.sub(r"[^A-Za-z0-9]", "", key)
    text = html.escape(label)
    script = (f"(function(){{var e=document.getElementById('{uid}'),o=document.getElementById('{uid}r');if(!e||e.dataset.b)return;e.dataset.b='1';"
              f"function pick(){{var r=document.createRange();r.selectNodeContents(e);var s=getSelection();s.removeAllRanges();s.addRange(r);"
              f"var ok=false;try{{ok=document.execCommand('copy')}}catch(x){{}}o.textContent=ok?'Copied':'Selected: press Ctrl+C'}}"
              f"e.addEventListener('click',function(){{if(navigator.clipboard&&navigator.clipboard.writeText){{"
              f"navigator.clipboard.writeText('{text}').then(function(){{o.textContent='Copied'}},pick)}}else{{pick()}}}});}})();")
    st.html(f'<div><span id="{uid}" class="d3-phone" title="Click to copy">{text}</span> <span id="{uid}r" class="d3-muted"></span></div>'
            f"<script>{script}</script>", unsafe_allow_javascript=True)

# ---------------------------------------------------------------- the note box and the saved line

def next_key_after(shown, key):
    keys = [r["key"] for r in shown]
    if key not in keys:
        return None
    for r in shown[keys.index(key) + 1:]:
        if not r["done_today"]:
            return r["key"]
    return None


def note_form(d, row, shown):
    ver = st.session_state.get("desk_note_v", 0)
    with st.container(key="desk3_note"):
        form_col, help_col = st.columns([12, 1], vertical_alignment="top", gap="small")
        with help_col.popover("?", help="What can I type?", width="stretch"):
            st.markdown("**What can I type?**")
            app_help.render_typing()
        with form_col, st.form(f"desk-note-{row['key']}-{ver}", clear_on_submit=False, border=False):
            text = st.text_input("What happened?", placeholder="What happened? e.g. left vm, call tomorrow", label_visibility="collapsed")
            go = st.form_submit_button("Save and next →", type="primary", width="stretch")
    if not go:
        return
    if not text.strip():
        st.error("Type what happened first.")
        return
    pending = st.session_state.get("desk_pending")
    if pending and pending["key"] == row["key"] and pending["text"] == text.strip():
        saves, reading = pending["saves"], pending["reading"]            # a retry: the same events, so nothing is saved twice
    else:
        shared = d.also.get(row["key"], [])
        try:
            saves, reading = desk.save_note({**row["owner"], "nothing_count": row["tries"]["nothing"]}, text, d.today, d.now, row["stations"], shared)
        except ValueError as exc:
            st.error(str(exc))
            return
        st.session_state.desk_pending = {"key": row["key"], "text": text.strip(), "saves": saves, "reading": reading}
    if not d.write_many(saves):
        st.warning("Not saved. Check the connection and press Save again. Nothing will be saved twice.")
        return
    previous = desk.previous_payloads(d.suite, saves)
    nxt = next_key_after(shown, row["key"])
    st.session_state.pop("desk_pending", None)
    st.session_state.desk_saved = {"saves": saves, "previous": previous, "name": row["name"], "owner_id": row["owner_id"], "key": row["key"],
                                   "summary": reading.summary, "log_id": next(t for k, t, _ in saves if k == "suite_owner_log")}
    st.session_state.desk_open = nxt
    st.session_state.desk_note_v = ver + 1
    st.session_state.desk_ver = st.session_state.get("desk_ver", 0) + 1
    if nxt is None:
        st.session_state.pop("desk_open", None)
    st.rerun()


def saved_line(d, saved):
    with st.container(key="desk3_saved"):     # one short line: the text, then small Change and Undo on the same line (phone too)
        text_col, change_col, undo_col = st.columns([8, 2, 1.4], vertical_alignment="center", gap="small")
        with text_col:
            st.html(f'<div class="d3-savedtext">Saved for <b>{html.escape(saved["name"])}</b> — {html.escape(saved["summary"])}</div>')
        owner = d.owners.get(saved["owner_id"])
        entry = next((e for e in (owner or {}).get("log", []) if e["id"] == saved["log_id"]), None)
        with change_col.popover("Change"):
            if entry is None:
                st.caption("This note can no longer be changed here.")
            else:
                outcome = st.selectbox("What happened", CALL_OUTCOMES, index=CALL_OUTCOMES.index(entry["outcome"]), key="desk-chg-out")
                none = st.checkbox("No next call", value=not entry.get("next_date"), key="desk-chg-none")
                when = st.date_input("Next call", value=date.fromisoformat(entry["next_date"]) if entry.get("next_date") else d.today,
                                     format="MM/DD/YYYY", key="desk-chg-date")
                if st.button("Save change", key="desk-chg-save", type="primary"):
                    saves = desk.change_log(owner, entry, outcome=outcome, next_date="" if none else when)
                    save_all(d.write_many, saves, f"Changed the note for {saved['name']}.", after=lambda: st.session_state.pop("desk_saved", None))
        if undo_col.button("Undo", key="desk-undo"):
            saves = desk.undo_saves(saved["saves"], saved["previous"])
            save_all(d.write_many, saves, f"Undid the note for {saved['name']}.",
                     after=lambda: (st.session_state.pop("desk_saved", None), open_key(saved["key"])))


def history_block(row):
    log = row["owner"]["log"]
    st.markdown('<div class="d3-muted" style="margin-top:.6rem">HISTORY</div>', unsafe_allow_html=True)
    if not log:
        st.caption("No calls or notes yet.")
    for e in log[:40]:
        when = desk.us_date(e.get("logged_on", "")) or "Before Dec 2026"
        line = f"**{when}** · {desk.shown_outcome(e)}" + (f" — {e['notes']}" if e.get("notes") else "") \
               + (f" → next: {e['next_step']}" if e.get("next_step") else "")
        if e.get("pid") and len(row["pids"]) > 1:
            line += f" (#{e['pid']})"
        st.markdown(line)
    if len(log) > 40:
        st.caption(f"{len(log) - 40} older notes.")


# ---------------------------------------------------------------- details, facts, more

def details(d, row, result):
    with st.expander("Details"):
        details_form(d, row)
        phones_block(d, row)
        reasons_block(d, row, result)
        facts_block(d, row, result)
        flags_block(d, row)


def details_form(d, row):
    owner, prop = row["owner"], (row["stations"][0] if row["stations"] else None)
    extras = st.session_state.setdefault("desk_extra_fields", [])
    fields = [(k, label, group, ed) for k, label, group, ed in desk.FIELD_CATALOGUE if ed and (group != "Person" or row["owner_id"])
              and (group != "Station" or prop)]
    has = [(k, label) for k, label, _, _ in fields if row.get(k) or k in extras]
    with st.form(f"desk-details-{row['key']}", border=False):
        values = {k: st.text_input(label, value=str(row.get(k) or ""), key=f"dd-{row['key']}-{k}") for k, label in has}
        saved = st.form_submit_button("Save details")
    empty = [(k, label) for k, label, _, _ in fields if (k, label) not in has]
    if empty:
        pick = st.selectbox("Add a field", ["(choose)"] + [label for _, label in empty], key=f"dd-add-{row['key']}")
        if pick != "(choose)":
            extras.append(next(k for k, label in empty if label == pick))
            st.rerun()
    if saved:
        changed = {k: v for k, v in values.items() if v.strip() != str(row.get(k) or "")}
        if not changed:
            st.info("Nothing changed.")
            return
        edited = {0: {desk.FIELD_LABELS[k]: v for k, v in changed.items()}}
        saves, problems = desk.table_edits([row], edited)
        for problem in problems:
            st.error(problem)
        if saves and not problems:
            save_all(d.write_many, saves, f"Saved details for {row['name']}.")


def phones_block(d, row):
    owner = row["owner"]
    if not owner:
        return
    st.markdown("**Phone numbers**")
    for phone in owner["phones"]:
        a, b = st.columns([3, 2], vertical_alignment="center")
        a.write(desk.pretty(phone["number"]) + (f" · {phone['note']}" if phone.get("note") else ""))
        state = phone.get("state") or "Works"
        new = b.selectbox("State", PHONE_STATES, index=PHONE_STATES.index(state) if state in PHONE_STATES else 0,
                          key=f"dp-{phone['id']}", label_visibility="collapsed")
        if new != state:
            save_all(d.write_many, [("suite_phone", phone["id"], desk.phone_payload(phone, state=new))],
                     f"{desk.pretty(phone['number'])} marked {new}.")
    with st.form(f"dp-add-{owner['id']}", clear_on_submit=True, border=False):
        number = st.text_input("Add a number", placeholder="(713) 555-0100")
        if st.form_submit_button("Add number"):
            try:
                saves = [desk.new_phone(owner["id"], number, "Unknown", "")]
            except ValueError as exc:
                st.error(str(exc))
                return
            save_all(d.write_many, saves, "Number added.")


def reasons_block(d, row, result):
    if not result:
        return
    st.markdown("**Why this sell chance** (an estimate)")
    if not result["reasons"]:
        st.caption("No public record matched yet. The estimate uses your notes and calls only.")
    for r in result["reasons"]:
        st.markdown(f"{r['points']:+d} · {r['text']}  \n<span class='d3-muted'>{html.escape(r['source'])}</span>", unsafe_allow_html=True)


def facts_block(d, row, result):
    st.markdown("**Facts**")
    for station in row["stations"]:
        link = next((k for k, v in d.links.items() if v["pid"] == station["pid"]), "")
        got = research.facts_for_station(station, d.index, d.today)
        if got["matched"]:
            f = got["facts"]
            how = d.links[link]["how"] if link else "address"
            lines = [f"Station #{station['pid']} · linked by: {how}"]
            if f.get("oldest_tank"):
                lines.append(f"Oldest tank {f['oldest_tank']} · {f.get('tank_count') or '?'} tanks · {f.get('facility_status') or 'status unknown'}")
            if f.get("owned_years") is not None:
                lines.append(f"Owner record since {f['owner_record_date'][:4]} ({f['owned_years']} years) · built {f.get('year_built') or '?'}")
            if f.get("operator"):
                lines.append(f"Operator {f['operator'].title()}" + (f" · {f['operator_sites']} sites in Texas" if f.get("operator_sites") else ""))
            lines.append(f"Source: {f['source']}")
            st.caption("  \n".join(lines))
        elif got["candidates"]:
            st.caption(f"Station #{station['pid']}: more than one record fits. Pick the right one:")
            for c in got["candidates"]:
                if st.button(f"{c['name'].title()} · {c['address'].title()}, {c['city'].title()}", key=f"pick-{station['pid']}-{c['facility_id']}"):
                    kind, target, payload = research.pick_facility(station, c["facility_id"])
                    save_all(d.write_many, [(kind, target, payload)], "Saved your pick.")
        else:
            st.caption(f"Station #{station['pid']}: no public record matched yet.")
    if not row["stations"]:
        st.caption("No station yet.")


def flags_block(d, row):
    info = row["tries"]
    if not row["owner_id"]:
        return
    snap = d.suite.by("baseline").get(f"base-{row['owner_id']}")
    if not snap:
        return
    for hint, label in (("check_db", "Check DB (from your tally)"), ("dnc_hint", "Blocked / do not call (from your notes)"), ("wrong_hint", "Wrong number (from your notes)")):
        present = bool(snap.get("check_db")) if hint == "check_db" else hint in snap.get("flags", "").split()
        if present and st.button(f"Clear: {label}", key=f"clear-{hint}-{row['owner_id']}"):
            save_all(d.write_many, [cl.clear_hint(d.suite, row["owner_id"], hint)], "Cleared. The old version stays in history.")


def more(d, row):
    owner = row["owner"]
    with st.expander("More"):
        deals = desk.deals_for(owner, d.suite.by("deal"))
        from owner_desk_ui import go_deal
        for deal_id, deal in deals:
            if st.button(f"Open deal: {deal.get('title', 'Deal')}", key=f"deal-{deal_id}"):
                go_deal(deal_id)
                st.rerun()
        ready = owner.get("stage") in desk.DEAL_READY_STAGES
        if st.button("Start a deal", key=f"start-deal-{owner['id']}", type="primary" if ready and not deals else "secondary"):
            deal_id, save = desk.deal_from_owner(owner)
            save_all(d.write_many, [save], "Deal started.", after=lambda: go_deal(deal_id))
        link = next((k for k, v in d.links.items() if v["pid"] in row["pids"] or owner["id"] in v["owner_ids"]), "")
        if link and st.button("Open in Find leads", key=f"find-{owner['id']}"):
            open_in_find_leads(d, link)
        if len(row["stations"]) > 1:
            st.caption("Stations: " + " · ".join(f"#{s['pid']} {s.get('station') or s.get('street', '')}" for s in row["stations"]))
        if line := desk.opening_line(owner, d.sites_for_owner(owner), d.today):
            st.caption(line)
        for name, text in desk.templates(owner).items():
            st.caption(name)
            st.code(text, language=None, wrap_lines=True)


def open_in_find_leads(d, facility_key):
    """5C.5: opens the saved lead for this facility in Find leads (the existing linked_prospect route). A station that was never
    saved as a lead has no record to open there, so Find leads opens with a note instead."""
    state = facility_key.split(":")[0]
    gid = next((g for g, payload in d.history.items() if any(research.site_key(s) == facility_key for s in desk.lead_sites(payload))), "")
    st.session_state["inventory-state"] = state
    if gid:
        st.session_state.linked_prospect = gid
    else:
        st.session_state.suite_message = "This station is not one of your saved leads yet. Search for it here and save it to open its record."
    st.session_state.suite_route = {"suite_page": "Station Leads"}
    st.rerun()

# ---------------------------------------------------------------- + New, list menu, table view

@st.dialog("New station")
def new_dialog(d):
    with st.form("desk-new-form", border=False):
        station = st.text_input("Station name")
        street = st.text_input("Street")
        city = st.text_input("City", value="Houston")
        zip_code = st.text_input("ZIP")
        name = st.text_input("Owner name")
        phone = st.text_input("Phone")
        email = st.text_input("Email (optional)")
        add = st.form_submit_button("Add", type="primary", width="stretch")
    existing = st.session_state.get("desk_new_dup")
    if add:
        dupes = desk.find_duplicate_people(d.owners, d.props, name=name, phone=phone) if (name.strip() or phone.strip()) else []
        if dupes and not st.session_state.get("desk_new_force"):
            st.session_state.desk_new_dup = {"form": dict(station=station, street=street, city=city, zip=zip_code, name=name, phone=phone, email=email),
                                             "people": [(o["id"], o.get("title", ""), why, where) for o, why, where in dupes]}
            st.rerun(scope="fragment")
        create_station(d, dict(station=station, street=street, city=city, zip=zip_code, name=name, phone=phone, email=email), "")
    if existing:
        owner_id, title, why, where = existing["people"][0]
        st.warning(f"{title} is already here ({why}{', ' + where if where else ''}).")
        if st.button(f"Add this station to {title}", type="primary", key="desk-new-join"):
            create_station(d, existing["form"], owner_id)
        if st.button("It's a different person", key="desk-new-diff"):
            st.session_state.desk_new_force = True
            create_station(d, existing["form"], "")


def create_station(d, f, owner_id):
    try:
        saves, pid, opens = desk.new_station(d.props, station=f["station"], street=f["street"], city=f["city"], zip=f["zip"],
                                             owner_name="" if owner_id else f["name"], phone="" if owner_id else f["phone"],
                                             email="" if owner_id else f["email"], owner_id=owner_id)
    except ValueError as exc:
        st.error(str(exc))
        return
    for key in ("desk_new_dup", "desk_new_force"):
        st.session_state.pop(key, None)
    save_all(d.write_many, saves, f"Added station #{pid}.", after=lambda: (open_key(opens), st.session_state.update(desk_q_clear=True)))


def rebuild_after_restore(store, today, now):
    """After a history restore (BLUEPRINT_V3.md 13 step 5): the first open of the day may have frozen today's list before the
    restored tallies and notes were there. If nothing on today's list is done yet, build it again from the restored history and
    return the sentence to show; otherwise (or with no list yet) leave it alone and return ''. The old list stays in history."""
    from core import latest
    from storage import make_event, missing_backup_events
    from suite_model import Suite
    events = sorted(store.read(), key=lambda e: datetime.fromisoformat(e["created_at"]))
    history = latest(events)
    d = Desk(Suite(events, history), None, today, now, history, store)
    if d.frozen is None or not d.rows:
        return ""
    listed, _ = cl.todays_calls(d.rows, d.frozen, d.today, d.prefs, d.bands)
    if cl.progress(d.rows, listed, d.today)["done"]:
        return ""
    kind, target, payload = cl.build_daylist(d.rows, d.today, d.now, d.prefs, d.bands, d.suite, rebuild=True)
    event = make_event(kind, target, payload)
    missing_backup_events([event], [])
    store.append(event)
    return f"Today's list was rebuilt from the restored history: {len(payload['owners'].split())} people (nothing on it was done yet)."


def list_menu(d):
    st.caption("Today's list")
    if st.button("Rebuild today's list", key="desk-rebuild", width="stretch"):
        event = cl.build_daylist(d.rows, d.today, d.now, d.prefs, d.bands, d.suite, rebuild=True)
        save_all(d.write_many, [event], "Built a fresh list for today. The old one stays in history.")
    if st.button("Call list settings", key="desk-settings", width="stretch"):
        settings_dialog(d)
    if st.button("Add my saved leads to my calls", key="desk-bulk", width="stretch"):
        bulk_dialog(d)


@st.dialog("Call list settings")
def settings_dialog(d):
    from suite_model import LIST_ORDERS
    p = d.prefs
    with st.form("desk-prefs", border=False):
        daily = st.number_input("Cold calls each day (follow-ups due come on top)", 1, 500, p["daily"])
        cap = st.number_input("Tries before a person rests", 1, 50, p["tries_cap"])
        rest = st.number_input("Rest days", 1, 365, p["rest_days"])
        spacing = st.number_input("Days between tries", 1, 30, p["spacing_days"])
        order = st.selectbox("Order", LIST_ORDERS, index=LIST_ORDERS.index(p["order"]),
                             format_func=lambda x: {"Fewest tries": "Fewest tries (Hamza's rule)"}.get(x, x))
        if st.form_submit_button("Save", type="primary"):
            try:
                event = cl.prefs_save({"daily": daily, "tries_cap": cap, "rest_days": rest, "spacing_days": spacing, "order": order})
            except ValueError as exc:
                st.error(str(exc))
                return
            save_all(d.write_many, [event], "Call list settings saved.")


@st.dialog("Add my saved leads to my calls")
def bulk_dialog(d):
    unlinked = desk.unlinked_leads(d.history, d.links)
    if not unlinked:
        st.success("Every saved lead is already in your calls.")
        return
    st.caption(f"{len(unlinked)} saved leads are not in your calls yet. Untick any you do not want.")
    chosen = []
    for target in unlinked:
        sites = desk.lead_sites(d.history[target])
        site = sites[0] if sites else {}
        label = " · ".join(x.title() for x in (site.get("operator") or site.get("station") or target, site.get("station") or "", site.get("city") or "") if x)
        if st.checkbox(label, value=True, key=f"bulk-{target}"):
            chosen.append(target)
    if st.button(f"Add {len(chosen)}", type="primary", key="bulk-go", disabled=not chosen):
        saves, people, stations, joined = [], 0, 0, 0
        props = dict(d.props)
        links = dict(d.links)
        owners = dict(d.owners)
        for target in chosen:
            payload = d.history[target]
            found = desk.lead_conflicts(payload, links, owners, props)
            join = found["people"][0][0] if found["people"] else None
            oid, new = desk.owner_from_lead(target, payload, props=props, links=links, join_owner=join)
            for kind, tgt, pay in new:
                if kind == "suite_property":
                    props[pay["pid"]] = {"id": tgt, **pay}
                    stations += 1
                    links[pay["facility_id"]] = {"pid": pay["pid"], "owner_ids": [oid], "how": "saved"}
            joined += join is not None
            people += join is None
            saves += new
        save_all(d.write_many, saves, f"Added {people} people and {stations} stations; {joined} joined people already in your calls.")


def extra_value(d, key, r):
    """The read-only Excel-style columns (display only; nothing here is saved)."""
    owner = r["owner"] or {}
    if key == "x_tries":
        return dials.tries_label(r["tries"]) if r["owner_id"] else ""
    if key == "x_last_outcome":
        return desk.shown_outcome(owner["log"][0]) if owner.get("log") else ""
    if key == "x_last_date":
        return desk.us_date(r.get("last_call", ""))
    if key == "x_notes":
        return desk.all_notes_text(owner)
    if key == "x_reason":
        return d.cold_reasons.get(r["key"], "")
    return d.results.get(r["key"], {}).get("band", "")


def table_view(d, shown):
    labels = {k: label for k, label, _, _ in desk.FIELD_CATALOGUE}
    labels.update(EXTRA_COLUMNS)
    editable = {k for k, _, _, ed in desk.FIELD_CATALOGUE if ed}
    people = sum(1 for r in shown if r["owner_id"])
    st.caption(f"{people} {'person' if people == 1 else 'people'} · {len(shown) - people} stations with no owner")
    data = {k: [str(r.get(k) or "") for r in shown] for k in labels if k not in ("pid",) and k not in EXTRA_COLUMNS}
    data.update({k: [extra_value(d, k, r) for r in shown] for k in EXTRA_COLUMNS})
    data["pid"] = [r["pid"] for r in shown]
    with_data = [k for k in labels if k not in desk.ORIGINAL_COLUMNS and (k in ("name", "business", "store") or any(v not in ("", "0") for v in data[k]))]       # a tally of 0 is no data; his own text is off until he asks
    chosen = st.multiselect("Columns", list(labels), default=st.session_state.get("desk_cols") or with_data, format_func=labels.get,
                            key="desk_cols_pick")
    st.session_state.desk_cols = chosen
    cold_mode = show_choice() == cl.COLD_ALL
    frame = pd.DataFrame({"Open": [False] * len(shown), **({"Add": [False] * len(shown)} if cold_mode else {}), " ": [""] * len(shown), **{labels[k]: data[k] for k in chosen}})
    version = st.session_state.get("desk_edit_v", 0)
    widget = f"desk-table-{version}-{len(shown)}"
    locked = [" "] + [labels[k] for k in chosen if k not in editable]

    def paint(row):
        r = shown[row.name]
        if r["status"] not in desk.STATUS_COLORS:
            return [""] * len(row)
        bg, fg = desk.STATUS_COLORS[r["status"]]
        at = list(row.index).index(" ")
        return [""] * at + [f"background-color:{bg};color:{fg}"] + [""] * (len(row) - at - 1)
    st.data_editor(frame.style.apply(paint, axis=1), hide_index=True, width="stretch", key=widget, num_rows="fixed", disabled=locked, height=560)
    if chosen and shown:
        sheet = frame.drop(columns=[c for c in ("Open", "Add", " ") if c in frame.columns])
        for k in desk.ORIGINAL_COLUMNS:          # his own words always travel with the file
            if labels[k] not in sheet.columns:
                sheet[labels[k]] = data[k]
        colors = [desk.STATUS_COLORS.get(r["status"]) for r in shown]
        st.download_button("Download as Excel", desk.table_xlsx(list(sheet.columns), sheet.values.tolist(), colors),
                           file_name=f"Hamza data {d.today.isoformat()}.xlsx", key="desk-xlsx", type="tertiary",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    staged = (st.session_state.get(widget) or {}).get("edited_rows", {})
    opened = [int(i) for i, cells in staged.items() if cells.get("Open")]
    ticked = [shown[int(i)]["key"] for i, cells in staged.items() if cells.get("Add")]
    if cold_mode and ticked and st.button(f"Add {len(ticked)} to today's calls", key="desk-add-chosen", type="primary"):
        try:
            event, added, skipped = cl.add_chosen(d.rows, d.suite, d.today, d.now, d.prefs, ticked, d.bands)
        except ValueError as exc:
            st.error(str(exc))
        else:
            save_all(d.write_many, [event], f"Added {added} to today's calls." + (f" {skipped} skipped (already there, same phone, or not ready to call)." if skipped else ""),
                     after=lambda: st.session_state.update(desk_edit_v=version + 1))
    if opened:
        st.session_state.desk_table_off = True
        open_key(shown[opened[0]]["key"])
        st.rerun()
    edits = {i: {k: v for k, v in cells.items() if k not in ("Open", "Add")} for i, cells in staged.items()}
    edits = {i: c for i, c in edits.items() if c}
    count = sum(len(c) for c in edits.values())
    if count and st.button(f"Save {count} change{'s' if count != 1 else ''}", key="desk-table-save", type="primary"):
        saves, problems = desk.table_edits(shown, edits)
        for p in problems:
            st.error(p)
        if saves and not problems:
            save_all(d.write_many, saves, f"Saved {count} change{'s' if count != 1 else ''}.", after=lambda: st.session_state.update(desk_edit_v=version + 1))
