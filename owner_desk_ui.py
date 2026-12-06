"""Calling desk screens (BLUEPRINT.md). New page only: other pages are untouched."""
import html
from datetime import date

import streamlit as st

import owner_desk as desk
from suite_model import CALL_OUTCOMES, OWNER_STAGES, OWNER_STATUSES, PHONE_STATES, outcome_word

DESK_CSS = """
<style>
.st-key-calling_desk{--desk-green:#0F766E;--desk-ink:#0F172A;--desk-mute:#64748B}
.stApp .st-key-calling_desk [data-testid="stButtonGroup"] [role="radiogroup"]{gap:.4rem;background:transparent;border:0;flex-wrap:wrap;width:100%}
.stApp .st-key-calling_desk [data-testid="stButtonGroup"] button{border:1px solid #CBD5E1;background:#fff;color:#334155;border-radius:9px;min-height:38px;
  font-weight:600;transition:background .15s,border-color .15s,color .15s,box-shadow .15s}
.stApp .st-key-calling_desk [data-testid="stButtonGroup"] button:hover{background:#E6F4F1;border-color:#0F766E;color:#0B5C56}
.stApp .st-key-calling_desk [data-testid="stButtonGroup"] button[aria-checked="true"]{background:#0F766E;border-color:#0F766E;color:#fff;
  box-shadow:0 1px 3px rgba(15,118,110,.35)}
.stApp .st-key-calling_desk [data-testid="stButtonGroup"] button[aria-checked="true"] p{color:#fff}
.st-key-calling_desk h1,.st-key-calling_desk h2,.st-key-calling_desk h3{color:var(--desk-ink)}
.st-key-calling_desk .desk-badge{display:inline-block;padding:3px 10px;border-radius:999px;font-size:.85rem;font-weight:700;white-space:nowrap}
.st-key-calling_desk .desk-label{font-size:.8rem;font-weight:700;letter-spacing:.06em;color:var(--desk-mute);margin:.8rem 0 .2rem}
.st-key-calling_desk .desk-late{color:#9A3412}
.st-key-calling_desk .desk-sub{color:var(--desk-mute);font-size:.95rem}
.st-key-calling_desk .desk-next{background:#E6F4F1;color:#0B4F4A;border-radius:12px;padding:.65rem .95rem;margin:.4rem 0}
.st-key-calling_desk .desk-line{background:#FFF4E5;color:#7A4A00;border-radius:12px;padding:.65rem .95rem;margin:.4rem 0}
.st-key-calling_desk .desk-num{font-size:1.15rem;font-weight:700}
.st-key-calling_desk .desk-big{font-size:1.9rem;font-weight:700;line-height:1.1}
.st-key-calling_desk [class*="st-key-queue_number"] code{font-size:1.7rem;font-weight:700}
.st-key-calling_desk .desk-wrong{text-decoration:line-through;color:#6B6B6B}
.st-key-calling_desk [data-testid="stMetricValue"]{font-size:1.5rem}
.st-key-calling_desk .desk-win{padding:.35rem .7rem;border-radius:10px;background:#E6F4F1;color:#0B4F4A;margin:.2rem 0}
.stApp .st-key-desk_view [role="radiogroup"]{gap:.5rem;border:0;background:transparent}
.stApp .st-key-desk_view button{min-height:44px;padding:0 1.15rem;font-size:.98rem;font-weight:600;border-radius:12px}
.stApp .st-key-desk_view{margin-bottom:1rem}
@media (max-width:640px){
.stApp .st-key-desk_view [role="radiogroup"]{flex-wrap:nowrap}
.stApp .st-key-desk_view button{flex:1 1 0;min-width:0;padding:0 .2rem;font-size:.85rem;min-height:42px}
.stApp .st-key-desk_view{margin-bottom:1rem}
.stApp .st-key-desk_view [role="radiogroup"]{width:100%;gap:.35rem}
.st-key-calling_desk [data-testid="stButtonGroup"],.st-key-calling_desk [data-testid="stButtonGroup"]>div{flex-wrap:wrap;gap:.3rem;width:100%}
.st-key-calling_desk [data-testid="stButtonGroup"] button{flex:1 1 auto}
}
</style>
"""


def badge(status):
    bg, fg = desk.STATUS_COLORS.get(status, ("#EEE", "#333"))
    return f'<span class="desk-badge" style="background:{bg};color:{fg}">{html.escape(status or "")}</span>'


def save_all(write_many, saves, message, after=None):
    """Save every event in one batch. A failed save keeps the same events so Retry cannot duplicate anything."""
    st.session_state.desk_retry = (saves, message)
    if not write_many(saves):
        return False
    st.session_state.pop("desk_retry", None)
    st.session_state.desk_flash = message
    st.session_state.desk_board_dirty = True
    if after:
        after()
    st.rerun()


def open_owner(oid):
    st.session_state.desk_owner = oid
    st.session_state.pop("desk_queue", None)
    st.session_state.pop("desk_property", None)


def go_owner(oid):
    """Open this person on the Calling desk (from the Results page)."""
    st.session_state.suite_route = {"suite_page": "Calling desk", "desk_owner": oid}


def open_property(pid):
    st.session_state.desk_property = pid
    st.session_state.pop("desk_queue", None)
    st.session_state.pop("desk_owner", None)


class Ctx:
    """Everything a screen needs, built once per run."""

    def __init__(self, suite, write_many, today, now, history, store):
        self.suite, self.write_many, self.today, self.now, self.history, self.store = suite, write_many, today, now, history, store
        self.owners = desk.owners_from(suite)
        self.props = desk.properties_from(suite)
        self.links = desk.link_leads(self.owners, history)

    def sites(self, owner):
        lead = self.links.get(owner["id"])
        return desk.lead_sites(self.history[lead]) if lead else ()


def render_desk(suite, write_many, today, now, history, store):
    """The Calling desk (BLUEPRINT_V3.md section 5). The screen lives in desk_v3.py; the old tabs below stay unused until launch."""
    import desk_v3
    desk_v3.render_desk(suite, write_many, today, now, history, store)


def render_desk_old(suite, write_many, today, now, history, store):
    st.html(DESK_CSS)
    ctx = Ctx(suite, write_many, today, now, history, store)
    with st.container(key="calling_desk"):
        if flash := st.session_state.pop("desk_flash", None):
            st.success(flash)
        if retry := st.session_state.get("desk_retry"):
            st.warning("The last save did not finish. Nothing is lost. Press Retry.")
            if st.button("Retry save", type="primary", key="desk-retry"):
                save_all(write_many, *retry)
        refresh_board(ctx)
        queue = st.session_state.get("desk_queue")
        if queue is not None:
            return render_queue(ctx, queue)
        oid = st.session_state.get("desk_owner")
        if oid and oid in ctx.owners:
            return render_owner(ctx, ctx.owners[oid])
        st.session_state.pop("desk_owner", None)
        pid = st.session_state.get("desk_property")
        if pid and pid in ctx.props:
            return render_property(ctx, ctx.props[pid])
        st.session_state.pop("desk_property", None)
        quick = st.text_input("Search", placeholder="Search any owner, station or phone number", key="desk-quick-search",
                              label_visibility="collapsed")
        if quick.strip():
            found = desk.search(ctx.owners, quick)
            st.caption(f"{len(found)} match{'es' if len(found) != 1 else ''}. Clear the box to go back.")
            for owner in found[:25]:
                owner_row(ctx, owner, key="find")
            if len(found) > 25:
                st.caption(f"{len(found) - 25} more. Type more of the name or number to narrow it down.")
            return
        # The tab control is not drawn while a search, owner page or queue is open, and Streamlit forgets a
        # widget's value then. The chosen tab lives under its own key; the control is built from it each time.
        def pick_tab():
            st.session_state.desk_tab = st.session_state.get("desk_view") or st.session_state.get("desk_tab", "Today")
        st.segmented_control("Calling desk view", ("Today", "Owners", "Properties", "Results", "Add owner"),
                             default=st.session_state.get("desk_tab", "Today"), key="desk_view",
                             on_change=pick_tab, label_visibility="collapsed")
        view = st.session_state.get("desk_tab", "Today")
        {"Today": render_today, "Owners": render_owners, "Properties": render_properties, "Results": render_results,
         "Add owner": render_add}[view](ctx)


def refresh_board(ctx, force=False):
    if not (force or st.session_state.pop("desk_board_dirty", False)) or ctx.store is None:
        return
    try:
        ctx.store.write_board(desk.BOARD_HEADERS, desk.board_rows(ctx.owners, ctx.today), desk.STATUS_TINTS,
                              accents={k: v[0] for k, v in desk.STATUS_COLORS.items()})
        if force:
            st.success("Calling Board sheet updated.")
    except Exception as error:
        st.warning("Your data is saved, but the Calling Board sheet could not be updated just now. "
                   f"It will update on the next save. ({type(error).__name__}: {str(error)[:300]})")
        st.session_state.desk_board_dirty = True


# ---------------------------------------------------------------- shared pieces

def owner_row(ctx, owner, late=False, key=""):
    sites = ctx.sites(owner)
    with st.container(border=True):
        left, right = st.columns([5, 1], vertical_alignment="center")
        with left:
            st.markdown(f"**{html.escape(owner.get('title', ''))}** &nbsp; {badge(owner.get('status'))}", unsafe_allow_html=True)
            where = " · ".join(x for x in (owner.get("company"), owner.get("station")) if x)
            if where:
                st.markdown(f'<div class="desk-sub">{html.escape(where)}</div>', unsafe_allow_html=True)
            if owner.get("next_step"):
                st.write(owner["next_step"])
            when = desk.short_date(owner.get("next_date"), ctx.today)
            bits = [html.escape(desk.last_outcome(owner))]
            if why := desk.reason(owner, sites):
                bits.append(html.escape(why))
            lead = f'<span class="desk-late">Was due {when}</span> · ' if late else ""
            st.markdown(f'<div class="desk-sub">{lead}{" · ".join(bits)}</div>', unsafe_allow_html=True)
        right.button("Open", key=f"open-{key}-{owner['id']}", on_click=open_owner, args=(owner["id"],), width="stretch")


def copy_number(text, key, big=True):
    """A phone number he can copy in one tap and paste into Webex. No dial link: calls are made in Webex."""
    import re
    with st.container(key=re.sub(r"[^A-Za-z0-9_-]", "-", key) + ("_big" if big else "")):
        st.code(text, language=None)


def log_form(ctx, owner, key, on_saved=None):
    """Outcome buttons, a suggested next date, and one Save. Used on the owner page and in the call queue."""
    numbers = [p["number"] for p in owner["phones"] if p.get("state") != "Wrong"]
    outcome = st.segmented_control("How did it go?", CALL_OUTCOMES, key=f"oc-{key}")
    suggestion, hint = desk.suggest_next(outcome, int(owner.get("vm_count") or 0), ctx.today) if outcome else (None, "")
    quick = desk.quick_dates(ctx.today)
    options = ["Keep as is", *quick, "Pick a date"]
    if suggestion:
        options.insert(0, f"Suggested: {desk.short_date(suggestion.isoformat(), ctx.today)}")
    if hint:
        st.caption(hint)
    with st.form(f"log-{key}", clear_on_submit=True):
        number = st.selectbox("Number called", [*numbers, "(none)"]) if numbers else "(none)"
        notes = st.text_area("Note", placeholder="What was said, who picked up…", height=90)
        next_step = st.text_input("Next step", placeholder="e.g. Send listing information")
        when = st.radio("Next date", options, horizontal=True)
        picked = st.date_input("Date (if picking)", value=ctx.today, format="MM/DD/YYYY")
        stage = st.selectbox("Stage", ["(no change)", *OWNER_STAGES], help="Move the owner along: Meeting set, Valuation sent, Listing signed…")
        if st.form_submit_button("Save", type="primary", width="stretch"):
            if not outcome:
                st.error("Choose how the call went first.")
                return
            if when.startswith("Suggested") and suggestion:
                next_date = suggestion
            else:
                next_date = quick.get(when) if when in quick else (picked if when == "Pick a date" else None)
            saves = desk.log_call(owner, outcome, notes, next_step, next_date, "" if number == "(none)" else number,
                                  ctx.today, "" if stage == "(no change)" else stage, ctx.now)
            save_all(ctx.write_many, saves, "Saved to history.", after=on_saved)


# ---------------------------------------------------------------- Today

def lead_title(payload):
    sites = desk.lead_sites(payload)
    site = sites[0] if sites else {}
    person = next((p for p in site.get("people", []) or [] if p.get("name")), {})
    return (person.get("name") or site.get("operator") or site.get("station") or "Saved lead").title(), (site.get("station") or "").title()


def render_today(ctx):
    owners = ctx.owners
    overdue, due, soon = desk.buckets(owners, ctx.today, sites_for=ctx.sites)
    st.subheader(ctx.today.strftime("%A") + f", {ctx.today.month:02d}/{ctx.today.day:02d}")
    count = len(overdue) + len(due)
    queue = desk.call_queue(owners, ctx.today, ctx.sites)
    head, button = st.columns([3, 1], vertical_alignment="center")
    head.caption(f"{count} call{'s' if count != 1 else ''} to make today." if count else "Nothing due today.")
    if queue and button.button(f"Start calling ({len(queue)})", type="primary", key="start-queue", width="stretch"):
        st.session_state.desk_queue = {"ids": [o["id"] for o in queue], "i": 0, "done": 0}
        st.session_state.pop("desk_owner", None)
        st.rerun()
    if not owners:
        st.info("No owners yet. Use **Add owner**, or start working a saved lead below.")
    if overdue:
        st.markdown(f'<div class="desk-label desk-late">OVERDUE · {len(overdue)}</div>', unsafe_allow_html=True)
        for owner in overdue:
            owner_row(ctx, owner, late=True, key="late")
    st.markdown(f'<div class="desk-label">CALL TODAY · {len(due)}</div>', unsafe_allow_html=True)
    if not due:
        st.caption("All done for today.")
    for owner in due:
        owner_row(ctx, owner, key="today")
    if soon:
        st.markdown('<div class="desk-label">COMING UP · NEXT 7 DAYS</div>', unsafe_allow_html=True)
        for owner in soon:
            owner_row(ctx, owner, key="soon")
    waiting = desk.waiting_for_date(owners, ctx.sites)
    if waiting:
        st.markdown(f'<div class="desk-label">HAS A NEXT STEP BUT NO DATE · {len(waiting)}</div>', unsafe_allow_html=True)
        st.caption("Open one and set a date so it shows up above. Best first.")
        for owner in waiting[:15]:
            owner_row(ctx, owner, key="wait")
        if len(waiting) > 15:
            st.caption(f"{len(waiting) - 15} more under **Owners**.")
    quiet = desk.gone_quiet(owners, ctx.today)
    if quiet:
        st.markdown(f'<div class="desk-label">GONE QUIET · 30+ DAYS · {len(quiet)}</div>', unsafe_allow_html=True)
        for owner in quiet[:10]:
            owner_row(ctx, owner, key="quiet")
    fresh = desk.unworked_leads(owners, ctx.history, ctx.links)
    if fresh:
        st.markdown(f'<div class="desk-label">SAVED LEADS NOT YET WORKED · {len(fresh)}</div>', unsafe_allow_html=True)
        st.caption("Leads you saved in Find leads. Start working one to give it a number list, a next step and a history.")
        for target in fresh[:8]:
            name, station = lead_title(ctx.history[target])
            with st.container(border=True):
                a, b = st.columns([5, 1], vertical_alignment="center")
                a.markdown(f"**{html.escape(name)}**" + (f' <span class="desk-sub">· {html.escape(station)}</span>' if station else ""),
                           unsafe_allow_html=True)
                if b.button("Start", key=f"lead-{target}", width="stretch"):
                    oid, saves = desk.owner_from_lead(target, ctx.history[target])
                    save_all(ctx.write_many, saves, f"Started working {name}.", after=lambda oid=oid: open_owner(oid))
        if len(fresh) > 8:
            st.caption(f"{len(fresh) - 8} more saved leads. They stay in Find leads › My calling list.")


# ---------------------------------------------------------------- call queue

def render_queue(ctx, q):
    ids = q["ids"]
    if q["i"] >= len(ids):
        st.success(f"All done. You worked {q['done']} owner{'s' if q['done'] != 1 else ''}.")
        if st.button("Back to Today", type="primary", key="queue-done"):
            st.session_state.pop("desk_queue", None)
            st.rerun()
        return
    owner = ctx.owners.get(ids[q["i"]])
    if owner is None:
        q["i"] += 1
        st.rerun()
    sites = ctx.sites(owner)
    top, stop = st.columns([4, 1], vertical_alignment="center")
    top.caption(f"Owner {q['i'] + 1} of {len(ids)}")
    if stop.button("Stop", key="queue-stop", width="stretch"):
        st.session_state.pop("desk_queue", None)
        st.rerun()
    st.progress(q["i"] / len(ids))
    st.markdown(f"## {html.escape(owner.get('title', ''))} &nbsp; {badge(owner.get('status'))}", unsafe_allow_html=True)
    where = " · ".join(x for x in (owner.get("company"), owner.get("station")) if x)
    if where:
        st.markdown(f'<div class="desk-sub">{html.escape(where)}</div>', unsafe_allow_html=True)
    number = desk.best_phone(owner)
    if number:
        copy_number(desk.pretty(number), "queue_number")  # he dials in Webex: show the number with a one-tap copy
    if line := desk.opening_line(owner, sites, ctx.today):
        st.markdown(f'<div class="desk-line">{html.escape(line)}</div>', unsafe_allow_html=True)
    if owner.get("next_step"):
        st.markdown(f'<div class="desk-next"><b>Next step:</b> {html.escape(owner["next_step"])}</div>', unsafe_allow_html=True)
    why = desk.reason(owner, sites)
    st.caption(f"{desk.last_outcome(owner)} · {owner.get('vm_count') or 0} voicemails" + (f" · {why}" if why else ""))
    if owner["log"] and owner["log"][0].get("notes"):
        st.write("Last note: " + owner["log"][0]["notes"][:300])

    def advance():
        q["i"] += 1
        q["done"] += 1

    log_form(ctx, owner, "q" + owner["id"], on_saved=advance)
    c1, c2 = st.columns(2)
    if c1.button("Skip", key="queue-skip", width="stretch"):
        q["i"] += 1
        st.rerun()
    c2.button("Open full page", key="queue-open", width="stretch", on_click=open_owner, args=(owner["id"],))


# ---------------------------------------------------------------- Owners and Add

def render_owners(ctx):
    owners = ctx.owners
    query = st.text_input("Search owners", placeholder="Name, company, station or phone", key="desk-search")
    counts = {s: sum(1 for o in owners.values() if o.get("status") == s) for s in OWNER_STATUSES}
    st.html("<style>" + "".join(
        f'.st-key-desk-status [data-testid="stButtonGroup"] button:nth-of-type({i}){{border-left:8px solid {desk.STATUS_COLORS[s][0]} !important}}'
        f'.st-key-desk-status [data-testid="stButtonGroup"] button:nth-of-type({i})[aria-checked="true"],'
        f'.st-key-desk-status [data-testid="stButtonGroup"] button:nth-of-type({i})[aria-pressed="true"]'
        f'{{background:{desk.STATUS_COLORS[s][0]} !important;color:{desk.STATUS_COLORS[s][1]} !important;border-color:{desk.STATUS_COLORS[s][0]} !important}}'
        f'.st-key-desk-status [data-testid="stButtonGroup"] button:nth-of-type({i})[aria-checked="true"] p,'
        f'.st-key-desk-status [data-testid="stButtonGroup"] button:nth-of-type({i})[aria-pressed="true"] p{{color:{desk.STATUS_COLORS[s][1]} !important}}'
        for i, s in enumerate(OWNER_STATUSES, 1)) + "</style>")
    picked = st.pills("Status", OWNER_STATUSES, selection_mode="multi", key="desk-status",
                      format_func=lambda s: f"{s} · {counts[s]}")
    found = desk.search(owners, query, tuple(picked or ()))
    st.caption(f"{len(found)} of {len(owners)} owners")
    if not found:
        st.caption("No owners match.")
    else:
        import pandas as pd
        # Colour only shows on read-only cells, so (like the coloured first column of his Excel) the ID cell carries it.
        pmap = desk.pids_by_owner(ctx.props)
        rows = [{"ID": ", ".join(pmap.get(o["id"], [])), "Owner": o.get("title", ""), "Status": o.get("status", ""), "Stage": o.get("stage", ""), "Station": o.get("station", ""),
                 "Phone": desk.pretty(desk.best_phone(o)), "Email": o.get("email", ""), "VMs": int(o.get("vm_count") or 0),
                 "Next step": o.get("next_step", ""),
                 "Next date": date.fromisoformat(o["next_date"]) if o.get("next_date") else None,
                 "Last": desk.last_outcome(o)} for o in found]
        edits = edit_table(ctx, pd.DataFrame(rows), found, key="owners", status_of=lambda r: r["Status"], colored=("ID",),
                           config={"ID": st.column_config.TextColumn(width="small", help="Property ID(s) from his Excel. The colour is the owner's status."),
                                   "Status": st.column_config.SelectboxColumn(options=list(OWNER_STATUSES), required=True),
                                   "Stage": st.column_config.SelectboxColumn(options=list(OWNER_STAGES)),
                                   "VMs": st.column_config.NumberColumn(min_value=0, step=1, format="%d", width="small"),
                                   "Next date": st.column_config.DateColumn(format="MM/DD/YYYY"),
                                   "Next step": st.column_config.TextColumn(width="large")},
                           locked=("ID", "Last"), apply=desk.owner_table_edits, noun="owners")
        pick = st.selectbox("Open an owner's page", [None, *range(len(found))], index=0, key="desk-open-owner",
                            format_func=lambda i: "Choose an owner…" if i is None else f"{found[i].get('title', '')} · {found[i].get('station', '')}")
        if pick is not None and st.button("Open", key="desk-open-owner-go", type="primary"):
            open_owner(found[pick]["id"])
            st.rerun()
    if owners and st.button("Update the Calling Board sheet now", key="board-now"):
        refresh_board(ctx, force=True)


def edit_table(ctx, frame, rows, key, status_of, colored, config, locked, apply, noun):
    """An Excel-like table: change cells in place, then Save. Colour follows his status, as in his sheet.
    Staged edits are tied to the exact rows shown, so changing a filter can never apply them to other rows."""
    import zlib
    version = st.session_state.get("desk_edit_v", 0)
    shown = zlib.crc32("|".join(str(r["id"]) for r in rows).encode())
    widget = f"desk-edit-{key}-{version}-{shown}"

    def paint(row):
        bg, fg = desk.STATUS_COLORS.get(status_of(row), ("#FFFFFF", "#1E2A24"))
        wash = desk.STATUS_TINTS.get(status_of(row), "#FFFFFF")
        return [f"background-color:{bg};color:{fg};font-weight:600" if col in colored
                else f"background-color:{wash};color:#1E2A24" for col in row.index]
    st.data_editor(frame.style.apply(paint, axis=1), hide_index=True, width="stretch", key=widget, num_rows="fixed",
                   height=min(38 + 35 * len(frame), 620), column_config=config, disabled=list(locked))
    st.html('<div style="height:28px"></div>')  # the grid's toolbar makes it draw about 24px taller than the space it is given
    staged = (st.session_state.get(widget) or {}).get("edited_rows", {})
    count = sum(len(cells) for cells in staged.values())
    if not count:
        st.caption("Click a cell to change it, like in Excel. Then press Save changes.")
        return {}
    left, right = st.columns([3, 1], vertical_alignment="center")
    left.caption(f"{count} change{'s' if count != 1 else ''} not saved yet. Save before you change the filters.")
    if right.button(f"Save {count} change{'s' if count != 1 else ''}", key=f"save-{widget}", type="primary", width="stretch"):
        saves, problems = apply(rows, staged)
        for problem in problems:
            st.error(problem)
        if problems:
            return staged
        if saves:
            save_all(ctx.write_many, saves, f"Saved {len(saves)} change{'s' if len(saves) != 1 else ''} to {noun}.",
                     after=lambda: st.session_state.update(desk_edit_v=version + 1))
    return staged


PROPERTY_FIELDS = (("Station / brand", "station"), ("Street", "street"), ("City", "city"), ("State", "state"), ("ZIP", "zip"),
                   ("County", "county"), ("Parcel / APN", "parcel"), ("Occupancy", "occupancy"), ("Lot (acres)", "lot_acres"),
                   ("Building SF", "building_sf"), ("Fuel positions", "fuel_positions"), ("Asking price", "asking_price"),
                   ("Assigned to", "assigned"))


def property_status(ctx, prop):
    """The colour of a station is its owner's status (first owner), as the rows in his Contact Info sheet."""
    owners = desk.owners_of(prop, ctx.owners)
    return owners[0].get("status", "") if owners else ""


def render_properties(ctx):
    from suite_model import STAGES
    props = ctx.props
    if not props:
        st.info("No properties yet. Load Hamza's workbook (Find leads › My calling list › Restore a history backup) "
                "or add one below.")
    query = st.text_input("Search properties", placeholder="Station, street, city, ZIP, Property ID or owner", key="desk-prop-search")
    show = st.segmented_control("Show", ("All", "No owner yet", "Has call notes", "Has a deal"), default="All", key="desk-prop-show",
                                label_visibility="collapsed") or "All"
    pmap = desk.pids_by_owner(props)
    deal_pids = {pid for o in ctx.owners.values() if desk.deals_for(o, ctx.suite.by("deal")) for pid in pmap.get(o["id"], [])}
    q, found = query.strip().lower(), []
    for prop in props.values():
        owners = desk.owners_of(prop, ctx.owners)
        if show == "No owner yet" and owners:
            continue
        if show == "Has call notes" and not any(o["log"] for o in owners):
            continue
        if show == "Has a deal" and prop["pid"] not in deal_pids:
            continue
        if q:
            text = " ".join([prop.get(k, "") for k in ("pid", "station", "street", "city", "zip")] + [o.get("title", "") for o in owners]).lower()
            if q not in text:
                continue
        found.append(prop)
    found.sort(key=lambda p: int(p["pid"]))
    st.caption(f"{len(found)} of {len(props)} properties")
    if found:
        import pandas as pd
        rows = []
        for p in found:
            owners = desk.owners_of(p, ctx.owners)
            rows.append({"ID": int(p["pid"]), "Station": p.get("station", ""), "Street": p.get("street", ""), "City": p.get("city", ""),
                         "ZIP": p.get("zip", ""), "Owner": ", ".join(o.get("title", "") for o in owners), "Status": property_status(ctx, p),
                         "Calls": sum(len(o["log"]) for o in owners), "Stage": p.get("stage", ""), "Asking price": p.get("asking_price", ""),
                         "Occupancy": p.get("occupancy", ""), "Lot acres": p.get("lot_acres", ""), "Building SF": p.get("building_sf", ""),
                         "Fuel positions": p.get("fuel_positions", ""), "Parcel": p.get("parcel", ""), "County": p.get("county", ""),
                         "Assigned to": p.get("assigned", "")})
        edit_table(ctx, pd.DataFrame(rows), found, key="props", status_of=lambda r: r["Status"], colored=("ID", "Status"),
                   config={"Stage": st.column_config.SelectboxColumn(options=list(STAGES)),
                           "ID": st.column_config.NumberColumn(format="%d", width="small")},
                   locked=("ID", "Owner", "Status", "Calls"), apply=desk.property_table_edits, noun="properties")
        pick = st.selectbox("Open a property's page", [None, *range(len(found))], index=0, key="desk-open-prop",
                            format_func=lambda i: "Choose a property…" if i is None
                            else f"{found[i]['pid']} · {found[i].get('station', '')} · {found[i].get('street', '')}")
        if pick is not None and st.button("Open", key="desk-open-prop-go", type="primary"):
            open_property(found[pick]["pid"])
            st.rerun()
    with st.expander("Add a property"), st.form("desk-add-prop", clear_on_submit=True):
        next_id = max((int(p) for p in props), default=0) + 1
        a, b = st.columns([1, 3])
        pid = a.text_input("Property ID", value=str(next_id))
        station = b.text_input("Station / brand")
        street = st.text_input("Street")
        c, d = st.columns(2)
        city, zipcode = c.text_input("City"), d.text_input("ZIP")
        if st.form_submit_button("Save property", type="primary"):
            if pid.strip() in props:
                st.error(f"Property ID {pid.strip()} already exists. Use the next free number.")
                return
            try:
                save = desk.new_property(pid, station=station, street=street, city=city, zip=zipcode, state="Texas")
            except ValueError as exc:
                st.error(str(exc))
                return
            save_all(ctx.write_many, [save], f"Saved property {pid.strip()}.", after=lambda: open_property(pid.strip()))


def render_property(ctx, prop):
    """One station: its details (editable), its owner(s) with their numbers, every call, and its deals."""
    from suite_model import STAGES
    if st.button("‹ Back", key="prop-back"):
        st.session_state.pop("desk_property", None)
        st.rerun()
    owners = desk.owners_of(prop, ctx.owners)
    status = property_status(ctx, prop)
    badge_html = badge(status) if status else ""
    st.markdown(f"## {html.escape(prop.get('station') or 'Property ' + prop['pid'])} &nbsp; {badge_html}", unsafe_allow_html=True)
    st.markdown(f'<div class="desk-sub">Property ID {html.escape(prop["pid"])} · {html.escape(desk.property_address(prop) or "No address yet")}</div>',
                unsafe_allow_html=True)
    top, side = st.columns([3, 2], gap="large")
    with top:
        st.markdown('<div class="desk-label">OWNERS AND CONTACTS</div>', unsafe_allow_html=True)
        if not owners:
            st.caption("No owner linked to this station yet.")
        for owner in owners:
            with st.container(border=True):
                a, b = st.columns([4, 1], vertical_alignment="center")
                a.markdown(f"**{html.escape(owner.get('title', ''))}** &nbsp; {badge(owner.get('status'))}", unsafe_allow_html=True)
                sub = " · ".join(x for x in (owner.get("role"), owner.get("email")) if x)
                if sub:
                    a.markdown(f'<div class="desk-sub">{html.escape(sub)}</div>', unsafe_allow_html=True)
                b.button("Open", key=f"prop-owner-{prop['pid']}-{owner['id']}", on_click=open_owner, args=(owner["id"],), width="stretch")
                for phone in owner["phones"]:
                    if phone.get("state") != "Wrong":
                        copy_number(desk.pretty(phone["number"]), f"pn-{prop['pid']}-{phone['id']}", big=False)
                if owner.get("next_step"):
                    st.markdown(f'<div class="desk-next"><b>Next step:</b> {html.escape(owner["next_step"])}</div>', unsafe_allow_html=True)
        free = [o for o in sorted(ctx.owners.values(), key=lambda o: o.get("title", "").lower())
                if o["id"] not in desk.owner_ids(prop) and not o.get("title", "").startswith("Needs linking")]
        with st.expander("Link another owner to this station"):
            pick = st.selectbox("Owner", [None, *range(len(free))], key=f"prop-link-{prop['pid']}",
                                format_func=lambda i: "Choose an owner…" if i is None else f"{free[i].get('title', '')} · {free[i].get('station', '')}")
            if pick is not None and st.button("Link owner", key=f"prop-link-go-{prop['pid']}"):
                save_all(ctx.write_many, [desk.link_owner(prop, free[pick]["id"])], "Owner linked to this station.")
    with side:
        st.markdown('<div class="desk-label">DETAILS</div>', unsafe_allow_html=True)
        with st.form(f"prop-edit-{prop['pid']}"):
            values = {}
            for label, field in PROPERTY_FIELDS:
                values[field] = st.text_input(label, value=prop.get(field, ""))
            stages = ("", *STAGES)
            values["stage"] = st.selectbox("Opportunity stage", stages, index=stages.index(prop.get("stage", "")) if prop.get("stage", "") in stages else 0)
            values["notes"] = st.text_area("Property notes", value=prop.get("notes", ""), height=80)
            if st.form_submit_button("Save details", type="primary", width="stretch"):
                save_all(ctx.write_many, [("suite_property", prop["id"], desk.property_payload(prop, **values))], "Property saved.")
    deals = [(k, d) for o in owners for k, d in desk.deals_for(o, ctx.suite.by("deal"))]
    if deals:
        st.markdown('<div class="desk-label">DEALS</div>', unsafe_allow_html=True)
        for deal_id, deal in {k: d for k, d in deals}.items():
            a, b = st.columns([4, 1], vertical_alignment="center")
            a.markdown(f"**{html.escape(deal.get('title', 'Deal'))}** &nbsp;·&nbsp; {html.escape(deal.get('stage', ''))}", unsafe_allow_html=True)
            if b.button("Open deal", key=f"prop-deal-{prop['pid']}-{deal_id}", width="stretch"):
                go_deal(deal_id)
                st.rerun()
    st.markdown('<div class="desk-label">CALL AND MEETING HISTORY</div>', unsafe_allow_html=True)
    entries = sorted(((e, o) for o in owners for e in o["log"]), key=lambda x: (x[0].get("logged_on", ""), x[0]["saved_at"]), reverse=True)
    if not entries:
        st.caption("No calls or notes for this station yet.")
    for entry, owner in entries:
        with st.container(border=True):
            head = f"**{html.escape(outcome_word(entry['outcome']))}** · {html.escape(owner.get('title', ''))}"
            if when := desk.us_date(entry.get("logged_on", "")):
                head += f" · {when}"
            st.markdown(head, unsafe_allow_html=True)
            if entry.get("notes"):
                st.write(entry["notes"])
            if entry.get("next_step"):
                st.caption("Next: " + entry["next_step"])


def render_stations(ctx, owner):
    """The owner page's station list: every property this owner is linked to, and a way to link one more."""
    props = desk.properties_of(owner, ctx.props)
    if not (props or ctx.props):
        return
    with st.container(border=True, key=f"owner-stations-{owner['id']}"):
        st.markdown('<div class="desk-label">STATIONS</div>', unsafe_allow_html=True)
        for prop in props:
            a, b = st.columns([4, 1], vertical_alignment="center")
            a.markdown(f"**{html.escape(prop.get('station') or 'Property ' + prop['pid'])}** "
                       f"<span class='desk-sub'>· {html.escape(desk.property_address(prop))} · ID {html.escape(prop['pid'])}</span>",
                       unsafe_allow_html=True)
            b.button("Open", key=f"own-prop-{owner['id']}-{prop['pid']}", on_click=open_property, args=(prop["pid"],), width="stretch")
        if not props:
            st.caption("No station linked yet.")
        free = [p for p in sorted(ctx.props.values(), key=lambda p: int(p["pid"])) if owner["id"] not in desk.owner_ids(p)]
        with st.expander("Link a station to this owner"):
            pick = st.selectbox("Station", [None, *range(len(free))], key=f"own-link-{owner['id']}",
                                format_func=lambda i: "Choose a station…" if i is None
                                else f"{free[i]['pid']} · {free[i].get('station', '')} · {free[i].get('street', '')}")
            if pick is not None and st.button("Link station", key=f"own-link-go-{owner['id']}"):
                save_all(ctx.write_many, [desk.link_owner(free[pick], owner["id"])], "Station linked.")


def render_add(ctx):
    with st.form("desk-add-owner", clear_on_submit=True):
        st.subheader("Add an owner")
        title = st.text_input("Owner name *")
        company = st.text_input("Company")
        station = st.text_input("Station")
        address = st.text_input("Address")
        phone = st.text_input("Phone")
        status = st.selectbox("Status", OWNER_STATUSES)
        if st.form_submit_button("Save owner", type="primary"):
            try:
                oid, saves = desk.new_owner(title, company, station, address, phone, status)
            except ValueError as exc:
                st.error(str(exc))
                return
            save_all(ctx.write_many, saves, f"Saved {title.strip()}.", after=lambda: open_owner(oid))


# ---------------------------------------------------------------- owner page

def render_owner(ctx, owner):
    sites = ctx.sites(owner)
    if st.button("‹ Back", key="desk-back"):
        st.session_state.pop("desk_owner", None)
        st.rerun()
    st.markdown(f"## {html.escape(owner.get('title', ''))} &nbsp; {badge(owner.get('status'))}", unsafe_allow_html=True)
    info, stats = st.columns([3, 2], gap="large")
    with info:
        sub = " · ".join(x for x in (owner.get("company"), owner.get("role"), owner.get("stations")) if x)
        place = " · ".join(x for x in (owner.get("station"), owner.get("address")) if x)
        for text in (sub, place, owner.get("email", "")):
            if text:
                st.markdown(f'<div class="desk-sub">{html.escape(text)}</div>', unsafe_allow_html=True)
        st.markdown(f'<div class="desk-next"><b>Next step:</b> {html.escape(owner.get("next_step") or "Not set")}</div>', unsafe_allow_html=True)
        if line := desk.opening_line(owner, sites, ctx.today):
            st.markdown(f'<div class="desk-line">{html.escape(line)}</div>', unsafe_allow_html=True)
    with stats:
        a, b = st.columns(2)
        a.metric("Voicemails", owner.get("vm_count") or "0")
        b.metric("Next date", desk.short_date(owner.get("next_date"), ctx.today))
        c, d = st.columns(2)
        c.metric("Stage", owner.get("stage") or "New")
        d.metric("Calls logged", len(owner["log"]))

    render_stations(ctx, owner)
    render_owner_deals(ctx, owner)
    left, right = st.columns([1, 1], gap="large")
    with left:
        render_phones(ctx, owner, sites)
    with right:
        st.markdown('<div class="desk-label">LOG A CALL OR NOTE</div>', unsafe_allow_html=True)
        log_form(ctx, owner, owner["id"])
    # On a phone the two columns stack, so these stay below the call form where they are out of the way.
    with st.expander("Change status or stage"):
        cur = owner.get("status") if owner.get("status") in OWNER_STATUSES else OWNER_STATUSES[0]
        status = st.selectbox("Status", OWNER_STATUSES, index=OWNER_STATUSES.index(cur), key=f"st-{owner['id']}")
        stages = ("New", *[s for s in OWNER_STAGES if s != "New"])
        cs = owner.get("stage") if owner.get("stage") in stages else "New"
        stage = st.selectbox("Stage", stages, index=stages.index(cs), key=f"sg-{owner['id']}")
        if st.button("Save", key=f"save-st-{owner['id']}", disabled=(status, stage) == (owner.get("status"), cs)):
            save_all(ctx.write_many, [("suite_owner", owner["id"], desk.card_payload(owner, status=status, stage=stage))],
                     f"Updated {owner.get('title', 'owner')}.")
    with st.expander("Message drafts (copy and paste)"):
        for name, text in desk.templates(owner).items():
            st.caption(name)
            st.code(text, language=None, wrap_lines=True)
    if owner.get("title", "").startswith("Needs linking"):
        render_move_notes(ctx, owner)
    render_history(owner)


def go_deal(deal_id):
    """Open one deal on the Deals & projects page. The owner stays open, so Back on the desk returns here."""
    st.session_state.suite_route = {"suite_page": "Deals & projects", "suite_selected_deal": deal_id, "suite_deal_view": "Overview"}


def render_owner_deals(ctx, owner):
    deals = desk.deals_for(owner, ctx.suite.by("deal"))
    ready = owner.get("stage") in desk.DEAL_READY_STAGES
    with st.container(border=True, key=f"owner-deals-{owner['id']}"):
        st.markdown('<div class="desk-label">DEALS</div>', unsafe_allow_html=True)
        for deal_id, deal in deals:
            text, button = st.columns([4, 1], vertical_alignment="center")
            text.markdown(f"**{html.escape(deal.get('title', 'Deal'))}** &nbsp;·&nbsp; {html.escape(deal.get('stage', ''))}",
                          unsafe_allow_html=True)
            if button.button("Open deal", key=f"open-deal-{owner['id']}-{deal_id}", width="stretch"):
                go_deal(deal_id)
                st.rerun()
        if not deals:
            st.caption("This owner is far enough along to open a deal." if ready else "No deal yet. Start one when this owner is ready.")
        label = "Start another deal" if deals else "Start a deal"
        if st.button(label, key=f"start-deal-{owner['id']}", type="primary" if ready and not deals else "secondary"):
            deal_id, save = desk.deal_from_owner(owner)
            save_all(ctx.write_many, [save], "Deal started. Set its stage and next action here.", after=lambda: go_deal(deal_id))


def render_phones(ctx, owner, sites):
    st.markdown('<div class="desk-label">PHONE NUMBERS</div>', unsafe_allow_html=True)
    if not owner["phones"]:
        st.caption("No numbers yet.")
    for phone in owner["phones"]:
        with st.container(border=True):
            num, state = st.columns([3, 3], vertical_alignment="center")
            wrong = phone.get("state") == "Wrong"
            with num:
                if wrong:  # a wrong number is struck through and not offered for copying
                    st.markdown(f'<div class="desk-num desk-wrong">{html.escape(desk.pretty(phone["number"]))}</div>', unsafe_allow_html=True)
                else:
                    copy_number(desk.pretty(phone["number"]), "pn-" + phone["id"].replace(":", "-"), big=False)
                extra = " · ".join(x for x in (phone.get("type"), phone.get("source"), phone.get("note")) if x)
                if extra:
                    st.caption(extra)
            new_state = state.segmented_control("Number state", PHONE_STATES, default=phone.get("state", "Works"),
                                                key=f"ps-{phone['id']}", label_visibility="collapsed")
            if new_state and new_state != phone.get("state"):
                save_all(ctx.write_many, [("suite_phone", phone["id"], desk.phone_payload(phone, state=new_state))],
                         f"{desk.pretty(phone['number'])} marked {new_state}.")
    extra_numbers = desk.new_numbers_for(owner, sites) if sites else []
    if extra_numbers:
        count = len(extra_numbers)
        if st.button(f"Add {count} public number{'s' if count != 1 else ''} from the saved lead", key=f"lead-nums-{owner['id']}"):
            save_all(ctx.write_many, desk.add_lead_numbers(owner, sites), "Public numbers added, each marked with its source.")
    with st.expander("Add another number"), st.form(f"add-phone-{owner['id']}", clear_on_submit=True):
        n, t = st.columns([2, 1])
        number = n.text_input("Phone number")
        kind = t.selectbox("Type", ("Cell", "Office", "Unknown"))
        note = st.text_input("Note about this number (optional)", placeholder="e.g. ask for Zubair")
        if st.form_submit_button("Add number"):
            try:
                saves = [desk.new_phone(owner["id"], number, kind, note)]
            except ValueError as exc:
                st.error(str(exc))
                return
            save_all(ctx.write_many, saves, "Number added.")


def render_move_notes(ctx, owner):
    with st.expander("Move these notes to the right owner", expanded=True):
        st.caption("These notes did not match an owner for certain. Pick the owner they belong to. Nothing is deleted.")
        choices = {f"{o.get('title', '')} · {o.get('station', '')}": o["id"]
                   for o in sorted(ctx.owners.values(), key=lambda o: o.get("title", "").lower())
                   if o["id"] != owner["id"] and not o.get("title", "").startswith("Needs linking")}
        pick = st.selectbox("Owner", ["(choose)", *choices], key=f"mv-{owner['id']}")
        if pick != "(choose)" and st.button(f"Move {len(owner['log'])} note(s) to {pick.split(' · ')[0]}", key=f"mvgo-{owner['id']}"):
            save_all(ctx.write_many, desk.move_notes(owner["log"], choices[pick]), "Notes moved.")


def render_history(owner):
    st.markdown('<div class="desk-label">HISTORY</div>', unsafe_allow_html=True)
    if not owner["log"]:
        st.caption("No calls or notes yet.")
    for entry in owner["log"]:
        with st.container(border=True):
            head = f"**{html.escape(outcome_word(entry['outcome']))}**"
            if when := desk.us_date(entry.get("logged_on", "")):
                head += f" · {when}"
            if entry.get("number"):
                head += f" · {html.escape(desk.pretty(entry['number']))}"
            if entry.get("stage"):
                head += f" · → {html.escape(entry['stage'])}"
            st.markdown(head, unsafe_allow_html=True)
            if entry.get("notes"):
                st.write(entry["notes"])
            if entry.get("next_step"):
                st.caption("Next: " + entry["next_step"] + (f" ({desk.us_date(entry['next_date'])})" if entry.get("next_date") else ""))


# ---------------------------------------------------------------- results

def delta(now, before):
    return None if not before and not now else now - before


def render_results(ctx):
    res = desk.results(ctx.owners, ctx.today, desk.current_goal(ctx.suite))
    tw, lw, td = res["this_week"], res["last_week"], res["today"]
    st.subheader("How you're doing")
    if not res["any_dated"]:
        st.info("No calls have been logged in the app yet, so there are no weekly numbers. They appear as you log calls. "
                "Your Excel history is shown at the bottom.")
    st.markdown('<div class="desk-label">TODAY</div>', unsafe_allow_html=True)
    queue = desk.call_queue(ctx.owners, ctx.today, ctx.sites)
    a, b = st.columns(2)
    a.metric("Calls made", td["calls"])
    b.metric("Still to call", len(queue))
    st.markdown('<div class="desk-label">THIS WEEK (vs last week)</div>', unsafe_allow_html=True)
    cols = st.columns(3)
    for i, (label, key) in enumerate((("Calls", "calls"), ("Conversations", "conversations"), ("Voicemails", "voicemails"),
                                      ("Meetings set", "meetings"), ("Valuations sent", "valuations"), ("Listings signed", "listings"))):
        cols[i % 3].metric(label, tw[key], delta=delta(tw[key], lw[key]))
    goal = res["goal"]
    if goal:
        st.markdown('<div class="desk-label">YOUR WEEKLY GOALS</div>', unsafe_allow_html=True)
        for label, key in (("Calls", "calls"), ("Conversations", "conversations"), ("Meetings", "meetings")):
            if key in goal:
                st.progress(min(tw[key] / goal[key], 1.0), text=f"{label}: {tw[key]} of {goal[key]}")
    with st.expander("Set weekly goals"):
        with st.form("goals"):
            g1, g2, g3 = st.columns(3)
            calls = g1.number_input("Calls", 0, 500, goal.get("calls", 0))
            talks = g2.number_input("Conversations", 0, 200, goal.get("conversations", 0))
            meets = g3.number_input("Meetings", 0, 50, goal.get("meetings", 0))
            if st.form_submit_button("Save goals"):
                payload = {k: str(v) for k, v in (("calls", calls), ("conversations", talks), ("meetings", meets)) if v}
                if payload:
                    save_all(ctx.write_many, [("suite_goal", desk.week_start(ctx.today).isoformat(), payload)], "Goals saved.")
                else:
                    st.error("Set at least one goal.")
    st.markdown('<div class="desk-label">PIPELINE</div>', unsafe_allow_html=True)
    for stage, members in res["pipeline"].items():
        with st.expander(f"{stage} · {len(members)}", expanded=False):
            for o in sorted(members, key=lambda o: o.get("title", "")):
                st.button(o.get("title", ""), key=f"pipe-{stage}-{o['id']}", on_click=go_owner, args=(o["id"],))
            if not members:
                st.caption("Nobody here yet.")
    st.markdown('<div class="desk-label">LATEST WINS</div>', unsafe_allow_html=True)
    if res["wins"]:
        for day, stage, title, _ in res["wins"]:
            st.markdown(f'<div class="desk-win"><b>{html.escape(stage)}</b> · {html.escape(title)} · {desk.us_date(day)}</div>',
                        unsafe_allow_html=True)
    else:
        st.caption("Wins show up here when you set a meeting, send a valuation or sign a listing.")
    st.markdown('<div class="desk-label">LAST 30 DAYS</div>', unsafe_allow_html=True)
    conv = res["conversion"]
    if conv:
        a, b = st.columns(2)
        a.metric("Calls that became a conversation", f"{conv['talk_rate']:.0%}", help=f"Out of {conv['calls']} calls")
        b.metric("Conversations that led to a meeting", f"{conv['meeting_rate']:.0%}")
    else:
        st.caption(f"Conversion rates appear after 20 calls ({res['month']['calls']} so far in the last 30 days).")
    if res["best_hours"]:
        text = ", ".join(f"{h % 12 or 12}{'am' if h < 12 else 'pm'} ({rate:.0%} of {total} calls)" for h, rate, total in res["best_hours"])
        st.write(f"**Best times to call:** {text}")
    else:
        st.caption("Best time to call appears after 50 timed calls.")
    before = res["before"]
    if before:
        with st.expander("Before the app (from your Excel notes)"):
            st.caption("Your workbook had no dates, so these are totals, not weekly numbers.")
            for outcome in ("Left VM", "Talked", "No answer", "Reached wrong person", "Wrong number", "Note only"):
                if before.get(outcome):
                    st.write(f"{outcome_word(outcome)}: {before[outcome]}")


def render_results_page(suite, write_many, today, now, history, store):
    """The Results page (BLUEPRINT_V3.md 4: reached from the ⋯ menu)."""
    render_results(Ctx(suite, write_many, today, now, history, store))
