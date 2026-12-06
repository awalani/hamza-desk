"""The brokerage workbench and the shortcuts shared with Station Leads."""
from datetime import date, datetime, time, timedelta
from html import escape
import calendar
from urllib.parse import urlencode
from uuid import uuid4

import pandas as pd
import streamlit as st
import table_tools

from suite_calendar import apple_shortcut, google_ready, ics, sync_google
from suite_model import (
    BASE_URL, BUYER_STAGES, CHANNELS, CHECKLISTS, INACTIVE, OFFSETS, REPEATS, ROLES,
    STAGES, ZONE, advance_task, date_for, now, stable_id,
)
from date_display import US_DATE, display_dates


def select(ui, label, choices, selected=None, **kwargs):
    choices = list(choices)
    return ui.selectbox(label, choices, index=choices.index(selected) if selected in choices else 0, **kwargs)


def focus(page, **selection):
    st.session_state.suite_route = {"suite_page": page, **selection}
    st.session_state.pop("suite_today_open", None)
    st.session_state.pop("record_dialog_prefix", None)
    st.session_state.pop("record_research_prefix", None)
    st.rerun()


def prospect_name(suite, gid):
    from grid import saved_snapshot
    sites = saved_snapshot(suite.prospects.get(gid, {}))
    if not sites:
        return suite.prospect_labels.get(gid, ("Saved prospect", ""))[0]
    site = sites[0]
    return " · ".join(filter(None, (site.get("station"), site.get("address")))) or gid


def related(kind, suite, value):
    if kind == "prospect":
        return prospect_name(suite, value)
    return suite.by(kind).get(value, {}).get("title", value)


def relationship(ui, label, kind, suite, selected, key):
    values = list(dict.fromkeys([*suite.prospects, *suite.prospect_labels])) if kind == "prospect" else list(suite.by(kind))
    if selected and selected not in values:
        values.insert(0, selected)
    return select(ui, label, ["", *values], selected, key=key,
                  format_func=lambda value: related(kind, suite, value) if value else "None")


def sync_pending(suite, task_id):
    task = suite.by("task")[task_id]
    record = suite.by("sync").get(task_id, {})
    wanted = "Synced" if task["channel"] == "Google Calendar" and task["status"] == "Open" else "Cleared"
    if wanted == "Cleared" and record.get("status") != "Synced":
        # A calendar write could have succeeded before the app confirmed it.
        was_google = any(event["payload"]["channel"] == "Google Calendar"
                         for event in suite.history[("suite_task", task_id)])
        if not was_google or record.get("status") == "Cleared":
            return ""
    return wanted if record.get("revision") != suite.revision("task", task_id) else ""


def deliver(suite, task_id, write, config):
    wanted = sync_pending(suite, task_id)
    if not wanted:
        return
    if not google_ready(config):
        st.warning("Saved in the suite. Google Calendar needs to be connected for phone alerts.")
        return
    try:
        sync_google(config, task_id, suite.by("task")[task_id], wanted == "Synced")
    except Exception:
        st.warning("Saved in the suite. The Google Calendar update is pending. Retry from Today.")
        return
    if write("suite_sync", task_id, {"revision": suite.revision("task", task_id), "status": wanted}):
        suite.by("sync")[task_id] = {"revision": suite.revision("task", task_id), "status": wanted}
        return True


def save_task(suite, task_id, task, write, config, reset_key=""):
    event = write("suite_task", task_id, task)
    if not event:
        return
    if reset_key:
        st.session_state.pop(reset_key, None)
    suite.by("task")[task_id] = task
    suite.history.setdefault(("suite_task", task_id), []).append(event)
    deliver(suite, task_id, write, config)
    if task["channel"] == "Apple Reminders":
        st.session_state.suite_message = "Saved. Open the task to send the reminder to Apple."
    else:
        st.session_state.suite_message = "Task saved."
    # The saved task is visible after switching views or using a record link.
    st.session_state.suite_selected_task = task_id
    st.session_state.pop("suite_quick", None)
    if task["status"] == "Open" and task["channel"] == "Apple Reminders":
        focus("Tasks & calendar", suite_selected_task=task_id, suite_task_view="Tasks")
    st.rerun()


def task_form(suite, write, config, prefix, *, task_id="", task=None, prospect="", deal="", title="", day=None):
    task = task or {}
    if not task_id:
        task_id = st.session_state.setdefault(prefix + "-new-id", uuid4().hex)
    initial = datetime.fromisoformat(task["due"]).astimezone(ZONE) if task.get("due") else None
    default_channel = suite.by("pref").get("reminders", {}).get("channel", "In app")
    with st.form(prefix + "-task"):
        title = st.text_input("Task", value=task.get("title", title), max_chars=180)
        left, right = st.columns(2)
        when = left.date_input("Due date", value=initial.date() if initial else day or now().date(),
                              min_value=date(1900, 1, 1), max_value=date(2199, 12, 31), format=US_DATE)
        hour = right.time_input("Time · Arizona (MST)", value=initial.time() if initial else time(9), step=900)
        channel = select(st, "Reminder", CHANNELS, task.get("channel", default_channel))
        with st.expander("More options"):
            offset = select(st, "Alert timing", OFFSETS, next(
                (label for label, value in OFFSETS.items() if str(value) == task.get("offset")), None))
            repeat = select(st, "Repeat", REPEATS, task.get("repeat"))
            link_prospect = relationship(st, "Prospect", "prospect", suite, task.get("prospect", prospect), prefix + "-prospect")
            link_contact = relationship(st, "Contact", "contact", suite, task.get("contact"), prefix + "-contact")
            link_deal = relationship(st, "Deal or project", "deal", suite, task.get("deal", deal), prefix + "-deal")
            notes = st.text_area("Task notes", value=task.get("notes", ""), max_chars=3500)
        if st.form_submit_button("Save task", type="primary"):
            if when is None or hour is None:
                st.error("Choose a due date and time.")
                return
            payload = {
                "title": title.strip(), "due": datetime.combine(when, hour, ZONE).isoformat(),
                "status": "Open", "channel": channel, "offset": str(OFFSETS[offset]), "repeat": repeat,
                "repeat_day": (task.get("repeat_day") or str(when.day)) if initial and initial.date() == when else str(when.day),
                "notes": notes.strip(), "prospect": link_prospect, "contact": link_contact, "deal": link_deal,
                "legacy_date": task.get("legacy_date", ""), "action": "Scheduled" if not task else "Rescheduled",
            }
            save_task(suite, task_id, payload, write, config, reset_key=prefix + "-new-id")


def call_form(suite, write, prefix, *, prospect="", deal="", contact="", title=""):
    call_id = st.session_state.setdefault(prefix + "-call-id", uuid4().hex)
    with st.form(prefix + "-call"):
        subject = st.text_input("Call subject", value=title or "Outbound call", max_chars=180)
        outcome = st.selectbox("Outcome", ("Reached", "Left voicemail", "No answer", "Wrong number", "Other"))
        notes = st.text_area("Call notes", max_chars=3500)
        with st.expander("Link to a record"):
            linked_prospect = relationship(st, "Prospect", "prospect", suite, prospect, prefix + "-call-prospect")
            linked_contact = relationship(st, "Contact", "contact", suite, contact, prefix + "-call-contact")
            linked_deal = relationship(st, "Deal or project", "deal", suite, deal, prefix + "-call-deal")
        if st.form_submit_button("Save call", type="primary") and write("suite_call", call_id, {
            "title": subject.strip(), "outcome": outcome, "notes": notes.strip(),
            "prospect": linked_prospect, "contact": linked_contact, "deal": linked_deal,
        }):
            st.session_state.pop(prefix + "-call-id", None)
            st.session_state.pop("suite_quick", None)
            st.session_state.suite_message = "Call logged."
            st.rerun()


def task_detail(suite, task_id, write, config, prefix):
    task = suite.by("task")[task_id]
    due = datetime.fromisoformat(task["due"]).astimezone(ZONE)
    st.subheader(task["title"])
    st.caption(f"{task['status']} · {due:%a, %m/%d/%Y at %I:%M %p} Arizona · {task['channel']}")
    for kind in ("prospect", "contact", "deal"):
        if task.get(kind):
            if kind == "prospect":
                show_prospect_link(suite, task[kind])
            else:
                st.text(related(kind, suite, task[kind]))
    if task.get("notes"):
        st.text(task["notes"])
    if task["status"] == "Open":
        done, snooze, change = st.columns(3)
        if done.button("Complete", key=prefix + "-done", type="primary"):
            save_task(suite, task_id, advance_task(task, now()), write, config)
        if snooze.button("Snooze 1 day", key=prefix + "-snooze"):
            moved = max(due, now().replace(second=0, microsecond=0)) + timedelta(days=1)
            save_task(suite, task_id, {**task, "due": moved.isoformat(), "action": "Snoozed"}, write, config)
        edit = change.toggle("Edit / reschedule", key=prefix + "-edit")
    else:
        edit = st.toggle("Reopen / reschedule", key=prefix + "-edit")
    if edit:
        task_form(suite, write, config, prefix + "-edit-form", task_id=task_id, task=task)
    if sync_pending(suite, task_id):
        if st.button("Retry Google Calendar", key=prefix + "-retry") and deliver(suite, task_id, write, config):
            st.session_state.suite_message = "Google Calendar updated."
            st.rerun()
    elif task["channel"] == "Google Calendar" and task["status"] == "Open":
        st.caption("Google Calendar synced. Check notifications on your phone.")
    if task["status"] == "Open":
        if task["channel"] == "Apple Reminders":
            href = escape(apple_shortcut(task_id, task), quote=True)
            st.markdown(f'<a href="{href}" target="_self">Open Apple Reminders shortcut</a>', unsafe_allow_html=True)
            st.caption("Run the shortcut once for this task. Update the Apple copy separately if the task changes.")
        st.download_button("Add to calendar (.ics)", ics(task_id, task), "brokerage-task.ics", "text/calendar",
                           key=prefix + "-ics")
    with st.expander("Task history"):
        for event in reversed(suite.history[("suite_task", task_id)][-15:]):
            version = event["payload"]
            st.text(f"{date_for(event['created_at']):%m/%d/%Y} · {version.get('action', 'Saved')} · Due {date_for(version['due']):%m/%d/%Y}")


def show_prospect_link(suite, gid):
    from grid import saved_snapshot
    snapshots = saved_snapshot(suite.prospects.get(gid, {}))
    label = prospect_name(suite, gid)
    state = snapshots[0]["state"] if snapshots else suite.prospect_labels.get(gid, ("", ""))[1]
    st.caption("Linked prospect · " + label)
    st.link_button("Open in Station Leads", BASE_URL + "?" + urlencode({"prospect": gid, "state": state}))


def today_items(suite):
    items = [(date_for(task["due"]), "Task", task["title"], task_id)
             for task_id, task in suite.by("task").items() if task["status"] == "Open"]
    items += [(date_for(item["due"]), "Critical date", item["title"], item["deal"])
              for item in suite.by("deadline").values() if item["status"] == "Open"]
    items += [(date_for(day), "Prospect follow-up", prospect_name(suite, gid), gid)
              for gid, day in suite.legacy()]
    return sorted(items)


def dismiss_today_popup():
    st.session_state.pop("suite_today_open", None)


@st.dialog("Today", width="small", on_dismiss=dismiss_today_popup)
def show_today_popup(suite, write, config):
    day = now().date()
    st.caption(f"{day:%A, %m/%d/%Y}")
    st.write("Good to see you, Hamza.")
    items = today_items(suite)
    due_items = [item for item in items if item[0] <= day]
    upcoming = [item for item in items if day < item[0] <= day + timedelta(days=7)]
    pending = [task_id for task_id in suite.by("task") if sync_pending(suite, task_id)]
    active = {key: deal for key, deal in suite.by("deal").items() if deal["stage"] not in INACTIVE}
    with_next = {task.get("deal") for task in suite.by("task").values() if task["status"] == "Open"}
    needs_next = {key: deal for key, deal in active.items() if key not in with_next}
    if st.button("Skip to Station Leads", type="primary", width="stretch", key="today-skip"):
        focus("Station Leads")
    left, right = st.columns(2)
    if left.button("＋ New task", width="stretch", key="today-add"):
        focus("Tasks & calendar", suite_task_view="Tasks", **{"tasks-new": True})
    if right.button("Log a call", width="stretch", key="today-call"):
        focus("Dashboard", suite_quick="call")
    if due_items or upcoming:
        overdue = sum(item[0] < day for item in due_items)
        st.caption(f"{overdue} overdue · {len(due_items) - overdue} due today · {len(upcoming)} in the next 7 days")
        show_items((due_items + upcoming)[:3], "today")
        if len(due_items) + len(upcoming) > 3 and st.button("Open tasks and calendar", key="today-all"):
            focus("Tasks & calendar", suite_task_view="Calendar")
    else:
        st.caption("You’re caught up. There’s nothing due in the next 7 days.")
    if needs_next:
        with st.expander(f"Needs a next action · {len(needs_next)}"):
            for key, deal in list(needs_next.items())[:5]:
                if st.button(deal["title"], key="needs-next-" + key):
                    focus("Deals & projects", suite_selected_deal=key, suite_deal_view="Overview")
            if len(needs_next) > 5 and st.button("Open deals & projects", key="today-deals"):
                focus("Deals & projects")
    if pending:
        with st.expander(f"Google Calendar updates pending · {len(pending)}"):
            if not google_ready(config):
                st.caption("Connect Google Calendar in Reminder settings. Your tasks are saved in the suite.")
            for key in pending[:5]:
                left, right = st.columns([3, 1])
                left.text(suite.by("task")[key]["title"])
                if right.button("Retry", key="today-sync-" + key) and deliver(suite, key, write, config):
                    st.session_state.suite_message = "Google Calendar updated."
                    st.rerun()
            if len(pending) > 5 and st.button("Open all tasks", key="today-sync-all"):
                focus("Tasks & calendar", suite_task_view="Tasks")


def show_items(items, prefix):
    if not items:
        st.caption("No items.")
        return
    for i, (day, kind, title, target) in enumerate(items):
        left, right = st.columns([5, 1])
        left.text(f"{day:%a %m/%d/%Y} · {kind} · {title}")
        if right.button("Open", key=f"{prefix}-{i}-{target}"):
            if kind == "Task":
                focus("Tasks & calendar", suite_selected_task=target, suite_task_view="Tasks")
            if kind == "Critical date":
                focus("Deals & projects", suite_selected_deal=target, suite_deal_view="Critical dates")
            focus("Tasks & calendar", suite_legacy=target, suite_task_view="Tasks")


def render_legacy(suite, gid, day, write, config):
    st.subheader("Saved prospect follow-up")
    title = "Follow up with " + prospect_name(suite, gid)
    st.caption(f"{display_dates(day)} · From your calling list")
    task_id = stable_id("legacy", gid, day)
    draft = {"legacy_date": day}
    if st.button("Mark done", key="legacy-done-" + task_id):
        save_task(suite, task_id, {
            "title": title[:180], "prospect": gid, "legacy_date": day,
            "due": datetime.combine(date.fromisoformat(day), time(9), ZONE).isoformat(),
            "status": "Done", "channel": "In app", "repeat": "Never", "offset": "0", "action": "Completed",
        }, write, config)
    with st.expander("Set a time or reschedule", expanded=True):
        task_form(suite, write, config, "legacy-" + task_id, task_id=task_id, task=draft,
                  prospect=gid, title=title[:180], day=date.fromisoformat(day))


def render_tasks(suite, write, config):
    st.header("Tasks & calendar")
    st.session_state.setdefault("suite_task_view", "Tasks")
    view = st.segmented_control("Task view", ("Tasks", "Calendar", "Reminder settings"),
                                required=True, key="suite_task_view", label_visibility="collapsed") or "Tasks"
    if view == "Reminder settings":
        render_reminder_settings(suite, write, config)
        return
    if view == "Calendar":
        render_calendar(suite)
        return
    if st.toggle("＋ New task", key="tasks-new"):
        task_form(suite, write, config, "tasks-new")
    legacy = dict(suite.legacy())
    if legacy:
        with st.expander(f"Calling list follow-ups · {len(legacy)}", expanded=st.session_state.get("suite_legacy") in legacy):
            gid = select(st, "Follow-up from the calling list", ["", *legacy], key="suite_legacy",
                         format_func=lambda value: f"{display_dates(legacy[value])} · {prospect_name(suite, value)}" if value else "Choose a follow-up")
            if gid:
                render_legacy(suite, gid, legacy[gid], write, config)
    tasks = suite.by("task")
    if not tasks:
        st.caption("New tasks will appear here.")
        return
    selected = st.session_state.get("suite_selected_task")
    show_done = st.checkbox("Show completed", value=tasks.get(selected, {}).get("status") == "Done")
    choices = sorted((key for key, task in tasks.items() if show_done or task["status"] == "Open"),
                     key=lambda key: tasks[key]["due"])
    if not choices:
        st.caption("No open tasks.")
        return
    selected = select(st, "Open a task", choices, selected, key="suite-task-picker",
                      format_func=lambda key: f"{date_for(tasks[key]['due']):%m/%d/%Y} · {tasks[key]['title']}")
    task_detail(suite, selected, write, config, "task-" + selected)


def render_calendar(suite):
    a, b = st.columns(2)
    view = a.radio("Calendar view", ("Week", "Month"), horizontal=True)
    anchor = b.date_input("Go to date", value=now().date(), format=US_DATE)
    if anchor is None:
        return
    start = anchor - timedelta(days=anchor.weekday())
    if view == "Week":
        days = [start + timedelta(days=n) for n in range(7)]
    else:
        days = list(calendar.Calendar().itermonthdates(anchor.year, anchor.month))
    items = today_items(suite)
    included = [item for item in items if item[0] in days and (view == "Week" or item[0].month == anchor.month)]
    st.caption((f"{anchor:%B %Y}" if view == "Month" else f"{days[0]:%m/%d/%Y} – {days[-1]:%m/%d/%Y}") + " · Arizona time")
    daily = {day: [] for day in days}
    for day, _, title, _ in included:
        daily[day].append(title)
    rows = []
    for start_index in range(0, len(days), 7):
        week = days[start_index:start_index + 7]
        rows.append({day.strftime("%a"): (
            day.strftime("%d") + (f" · {len(daily[day])} scheduled" if daily[day] else "")
        ) if view == "Week" or day.month == anchor.month else "" for day in week})
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    show_items(included, "calendar")


def render_reminder_settings(suite, write, config):
    st.subheader("Choose your default reminder")
    with st.form("reminder-pref"):
        channel = select(st, "Default for new tasks", CHANNELS,
                         suite.by("pref").get("reminders", {}).get("channel"))
        if st.form_submit_button("Save preference") and write("suite_pref", "reminders", {"channel": channel}):
            st.success("Preference saved.")
    st.write("**In app** shows your due and overdue work in Today.")
    st.write("**Google Calendar** " + ("is connected." if google_ready(config) else
             "needs Hamza’s account connected in the app’s private settings."))
    st.write("**Apple Reminders** uses a Shortcut you run from the saved task.")
    with st.expander("Set up the iPhone shortcut"):
        st.write("In Shortcuts, create a shortcut named **Brokerage Reminder**. Split Shortcut Input by New Lines. "
                 "Use line 1 as the date and time, line 2 as the reminder title, and line 3 as the task link in Notes. "
                 "Use Add New Reminder with a time alert. Then tap the shortcut link from a saved task on your iPhone.")
    st.caption("Calendar files work with Apple Calendar and Google Calendar. Import one from the task after saving.")


def render_call_history(suite, *, deal="", contact="", prospect=""):
    calls = suite.by("call")
    keys = [key for key in reversed(calls) if (not deal or calls[key].get("deal") == deal)
            and (not contact or calls[key].get("contact") == contact)
            and (not prospect or calls[key].get("prospect") == prospect)]
    if keys:
        with st.expander("Recent calls"):
            for key in keys[:15]:
                call = calls[key]
                stamp = date_for(suite.history[("suite_call", key)][-1]["created_at"])
                st.text(f"{stamp:%m/%d/%Y} · {call['outcome']} · {call['title']}")
                if call.get("notes"):
                    st.text(call["notes"])


def save_and_open(write, kind, target, payload, page, **selection):
    if write("suite_" + kind, target, payload):
        st.session_state.suite_message = "Saved."
        focus(page, **selection)


def deal_form(suite, write, prefix, deal_id="", *, prospect="", title="", properties=""):
    item = suite.by("deal").get(deal_id, {})
    record_id = deal_id or st.session_state.setdefault(prefix + "-id", uuid4().hex)
    with st.form(prefix + "-form"):
        name = st.text_input("Deal or project name", value=item.get("title", title), max_chars=180)
        left, right = st.columns(2)
        kind = select(left, "Type", ("Deal", "Outreach project"), item.get("type"))
        stage = select(right, "Pipeline stage", STAGES, item.get("stage"))
        addresses = st.text_area("Sites or markets", value=item.get("properties", properties), max_chars=3000)
        notes = st.text_area("Project notes", value=item.get("notes", ""), max_chars=3500)
        linked = relationship(st, "Prospect", "prospect", suite, item.get("prospect", prospect), prefix + "-prospect")
        if st.form_submit_button("Save deal or project", type="primary"):
            payload = {"title": name.strip(), "type": kind, "stage": stage, "properties": addresses.strip(),
                       "notes": notes.strip(), "prospect": linked}
            if item.get("owner"):  # editing a deal must not drop its Calling desk owner
                payload["owner"] = item["owner"]
            if write("suite_deal", record_id, payload):
                st.session_state.pop(prefix + "-id", None)
                st.session_state.suite_message = "Deal or project saved."
                focus("Deals & projects", suite_selected_deal=record_id, suite_deal_view="Overview")


def render_deals(suite, write, config):
    st.header("Deals & projects")
    deals = suite.by("deal")
    if st.toggle("＋ New deal or project", key="deals-new"):
        deal_form(suite, write, "new-deal")
    if not deals:
        st.caption("Start a deal here or from any prospect in Station Leads.")
        return
    mode = st.radio("Pipeline layout", ("List", "Board"), horizontal=True, key="suite-board")
    closed = st.checkbox("Show on-hold and finished work")
    selected = st.session_state.get("suite_selected_deal")
    current = {key: item for key, item in deals.items() if closed or item["stage"] not in INACTIVE or key == selected}
    if not current:
        st.caption("No active deals or projects.")
        return
    tasks = [task for task in suite.by("task").values() if task["status"] == "Open"]
    next_by_deal = {}
    for task in sorted(tasks, key=lambda item: item["due"]):
        next_by_deal.setdefault(task.get("deal"), task["title"])
    if mode == "Board":
        for stage in STAGES:
            matching = [(key, item) for key, item in current.items() if item["stage"] == stage]
            if matching:
                with st.expander(f"{stage} · {len(matching)}", expanded=True):
                    for key, item in matching:
                        if st.button(item["title"], key="board-" + key):
                            st.session_state.suite_selected_deal = key
                            st.session_state.pop("suite-deal-picker", None)
                            st.rerun()
    else:
        def open_deal(key):
            st.session_state["suite-deal-picker"] = key
            st.session_state.suite_selected_deal = key
            st.session_state.suite_deal_view = "Overview"

        st.caption("Double-click a row or choose Open to work on that deal.")
        table_tools.read_only_grid([{"_detail_id": key, "Name": item["title"], "Type": item["type"], "Stage": item["stage"],
                                     "Next action": next_by_deal.get(key, "")} for key, item in current.items()],
                                   "suite-deal-list", open_row=open_deal)
    deal_id = select(st, "Open a deal or project", current, selected, key="suite-deal-picker",
                     format_func=lambda key: current[key]["title"])
    deal = deals[deal_id]
    st.subheader(deal["title"])
    stage = escape(deal["stage"])
    st.html(f'<div class="broker-deal-meta"><span class="broker-stage" data-stage="{stage}">{stage}</span>'
            f'<span>{escape(deal["type"])}</span></div>')
    st.session_state.setdefault("suite_deal_view", "Overview")
    view = st.segmented_control("Deal workspace", ("Overview", "People", "Offers", "Critical dates", "Documents", "Seller update"),
                                required=True, key="suite_deal_view", label_visibility="collapsed") or "Overview"
    if view == "Overview":
        deal_overview(suite, deal_id, write, config, tasks)
    elif view == "People":
        deal_people(suite, deal_id, write)
    elif view == "Offers":
        deal_offers(suite, deal_id, write)
    elif view == "Critical dates":
        deal_deadlines(suite, deal_id, write)
    elif view == "Documents":
        deal_documents(suite, deal_id, write)
    else:
        seller_update(suite, deal_id)


def deal_overview(suite, deal_id, write, config, tasks):
    deal = suite.by("deal")[deal_id]
    if deal.get("properties"):
        st.text(deal["properties"])
    if deal.get("notes"):
        st.text(deal["notes"])
    if deal.get("prospect"):
        show_prospect_link(suite, deal["prospect"])
    if deal.get("owner"):
        card = suite.by("owner").get(deal["owner"], {})
        st.caption("Linked owner · " + (card.get("title") or "Calling desk owner"))
        if st.button("Open on Calling desk", key="deal-owner-" + deal_id):
            st.session_state.suite_route = {"suite_page": "Calling desk", "desk_owner": deal["owner"], "desk_tab": "Today"}
            st.rerun()
    with st.expander("Edit deal or change stage"):
        deal_form(suite, write, "edit-deal-" + deal_id, deal_id)
    left, right = st.columns(2)
    follow = left.toggle("＋ Next action", key="deal-task-" + deal_id)
    log = right.toggle("Log a call", key="deal-call-" + deal_id)
    if follow:
        task_form(suite, write, config, "deal-task-" + deal_id, deal=deal_id,
                  prospect=deal.get("prospect", ""))
    if log:
        call_form(suite, write, "deal-call-" + deal_id, deal=deal_id,
                  prospect=deal.get("prospect", ""))
    actions = [key for key, task in suite.by("task").items()
               if task.get("deal") == deal_id and task["status"] == "Open"]
    st.write("**Next actions**")
    show_items(sorted((date_for(suite.by("task")[key]["due"]), "Task", suite.by("task")[key]["title"], key)
                      for key in actions), "deal-action")
    for title in CHECKLISTS.get(deal["stage"], ()):
        key = stable_id("check", deal_id, deal["stage"], title)
        checked = suite.by("check").get(key, {}).get("status") == "Done"
        value = st.checkbox(title, value=checked, key=key)
        if checked != value and write("suite_check", key, {"deal": deal_id, "title": title, "status": "Done" if value else "Open"}):
            st.rerun()
    render_call_history(suite, deal=deal_id)
    changes = suite.history[("suite_deal", deal_id)]
    if len(changes) > 1:
        with st.expander("Stage history"):
            prior = ""
            for event in changes:
                stage = event["payload"]["stage"]
                if stage != prior:
                    st.text(f"{date_for(event['created_at']):%m/%d/%Y} · {stage}")
                    prior = stage


def render_contacts(suite, write, config):
    st.header("Contacts")
    contacts = suite.by("contact")
    if st.toggle("＋ New contact", key="contacts-new"):
        contact_form(suite, write, "new-contact")
    if not contacts:
        st.caption("Save a contact to use them across multiple deals.")
        return
    term = st.text_input("Search people or companies").casefold().strip()
    shown = {key: item for key, item in contacts.items()
             if term in " ".join(item.get(k, "") for k in ("title", "company", "phone", "email")).casefold()}
    if not shown:
        st.caption("No contacts match.")
        return
    key = select(st, "Open a contact", shown, st.session_state.get("suite_selected_contact"),
                 key="suite-contact-picker", format_func=lambda value: contact_label(suite, value))
    contact = shown[key]
    st.subheader(contact["title"])
    st.text(" · ".join(contact[field] for field in ("company", "phone", "email") if contact.get(field)))
    if contact.get("prospect"):
        show_prospect_link(suite, contact["prospect"])
    for party in suite.by("party").values():
        if party["contact"] == key:
            if st.button(f"{party['role']} · {related('deal', suite, party['deal'])}",
                         key="contact-link-" + stable_id(party["role"], party["deal"])):
                focus("Deals & projects", suite_selected_deal=party["deal"], suite_deal_view="People")
    with st.expander("Edit contact"):
        contact_form(suite, write, "edit-contact-" + key, key)
    if st.toggle("Log a call", key="contact-call-" + key):
        call_form(suite, write, "contact-call-" + key, contact=key, title="Call " + contact["title"])
    render_call_history(suite, contact=key)


def contact_label(suite, contact):
    item = suite.by("contact").get(contact, {})
    return " · ".join(filter(None, (item.get("title", contact), item.get("company"))))


def contact_form(suite, write, prefix, contact_id="", *, prospect="", company_name=""):
    item = suite.by("contact").get(contact_id, {})
    record_id = contact_id or st.session_state.setdefault(prefix + "-id", uuid4().hex)
    with st.form(prefix + "-form"):
        title = st.text_input("Name", value=item.get("title", ""), max_chars=180)
        company = st.text_input("Company", value=item.get("company", company_name[:180]), max_chars=180)
        left, right = st.columns(2)
        phone = left.text_input("Phone", value=item.get("phone", ""), max_chars=100)
        email = right.text_input("Email", value=item.get("email", ""), max_chars=180)
        criteria = st.text_area("Buyer criteria · market, price range, property or business", value=item.get("criteria", ""), max_chars=2000)
        notes = st.text_area("Contact notes", value=item.get("notes", ""), max_chars=3500)
        prospect = relationship(st, "Prospect", "prospect", suite, item.get("prospect", prospect), prefix + "-prospect")
        confirm = st.checkbox("Save separately if a possible duplicate is found")
        if not st.form_submit_button("Save contact", type="primary"):
            return
        digits = "".join(filter(str.isdigit, phone))
        matches = [contact_label(suite, key) for key, record in suite.by("contact").items()
                   if key != contact_id and (
                       record["title"].casefold() == title.strip().casefold()
                       or (email.strip() and record.get("email", "").casefold() == email.strip().casefold())
                       or (len(digits) >= 7 and "".join(filter(str.isdigit, record.get("phone", ""))) == digits))]
        if matches and not confirm:
            st.warning("Possible existing contact: " + ", ".join(matches[:5]) + ". Open that record or confirm a separate entry.")
            return
        payload = {"title": title.strip(), "company": company.strip(), "phone": phone.strip(), "email": email.strip(),
                   "criteria": criteria.strip(), "notes": notes.strip(), "prospect": prospect}
        if write("suite_contact", record_id, payload):
            st.session_state.pop(prefix + "-id", None)
            st.session_state.suite_message = "Contact saved."
            focus("Contacts", suite_selected_contact=record_id)


def deal_people(suite, deal_id, write):
    parties = [p for p in suite.by("party").values() if p["deal"] == deal_id]
    for label, is_buyer in (("Sellers & other parties", False), ("Buyers", True)):
        st.write("**" + label + "**")
        items = [p for p in parties if p["role"].startswith("Buyer") == is_buyer]
        for party in items:
            progress = " · " + party["progress"] if party.get("progress") else ""
            st.text(f"{contact_label(suite, party['contact'])} · {party['role']}{progress}")
        if not items:
            st.caption("No contacts linked yet.")
    if not suite.by("contact"):
        if st.button("Create a contact"):
            focus("Contacts")
        return
    with st.form("link-party-" + deal_id):
        contact = select(st, "Contact", suite.by("contact"), format_func=lambda key: contact_label(suite, key))
        role = select(st, "Role on this deal", ROLES)
        stage = select(st, "Buyer progress (for buyer roles)", ("", *BUYER_STAGES), format_func=lambda s: s or "Choose status")
        if st.form_submit_button("Link contact / update buyer status"):
            progress = (stage or "Contacted") if role.startswith("Buyer") else ""
            payload = {"deal": deal_id, "contact": contact, "role": role, "progress": progress}
            save_and_open(write, "party", stable_id(deal_id, contact, role), payload, "Deals & projects",
                          suite_selected_deal=deal_id)


def deal_offers(suite, deal_id, write):
    offers = {key: item for key, item in suite.by("offer").items() if item["deal"] == deal_id}
    buyers = list(dict.fromkeys(p["contact"] for p in suite.by("party").values()
                               if p["deal"] == deal_id and p["role"].startswith("Buyer")))
    if offers:
        st.caption("Double-click a row or choose Open to view or edit that offer.")
        table_tools.read_only_grid([{
            "_detail_id": key, "Buyer": contact_label(suite, item["contact"]), "Price": int(item["price"]),
            "Deposit": int(item["deposit"]) if item.get("deposit") else None,
            "Financing": item.get("financing"), "Contingencies": item.get("contingencies"),
            "Close": display_dates(item.get("close") or ""),
            "Scope": item["scope"], "Status": item["status"],
        } for key, item in offers.items()], "offer-list-" + deal_id,
            money=("Price", "Deposit"), dates=("Close",),
            open_row=lambda key: st.session_state.__setitem__("offer-picker-" + deal_id, key))
    if not buyers:
        st.caption("Link a buyer under People to record their offer.")
        return
    selected = select(st, "Offer to edit", ["", *offers], key="offer-picker-" + deal_id,
                      format_func=lambda key: f"{contact_label(suite, offers[key]['contact'])} · ${int(offers[key]['price']):,}" if key else "New offer")
    item = offers.get(selected, {})
    record_id = selected or st.session_state.setdefault("new-offer-" + deal_id, uuid4().hex)
    with st.form("offer-form-" + record_id):
        contact = select(st, "Buyer", buyers, item.get("contact"), format_func=lambda key: contact_label(suite, key))
        a, b = st.columns(2)
        price = a.text_input("Price ($)", value=item.get("price", ""), max_chars=20)
        deposit = b.text_input("Earnest money / deposit ($)", value=item.get("deposit", ""), max_chars=20)
        scope = select(st, "Sale scope", ("Property and business", "Property only", "Business only"), item.get("scope"))
        financing = st.text_input("Financing", value=item.get("financing", ""), max_chars=400)
        contingencies = st.text_area("Contingencies", value=item.get("contingencies", ""), max_chars=1800)
        close = st.date_input("Proposed close", value=date.fromisoformat(item["close"]) if item.get("close") else None,
                              format=US_DATE)
        status = select(st, "Offer status", ("Received", "Countered", "Accepted", "Declined", "Withdrawn"), item.get("status"))
        notes = st.text_area("Offer notes", value=item.get("notes", ""), max_chars=2000)
        if st.form_submit_button("Save offer", type="primary"):
            payload = {"deal": deal_id, "contact": contact, "price": price.strip().replace(",", ""),
                       "deposit": deposit.strip().replace(",", ""), "scope": scope, "financing": financing.strip(),
                       "contingencies": contingencies.strip(), "close": close.isoformat() if close else "",
                       "status": status, "notes": notes.strip()}
            if write("suite_offer", record_id, payload):
                st.session_state.pop("new-offer-" + deal_id, None)
                st.session_state.suite_message = "Offer saved."
                st.rerun()


def deal_deadlines(suite, deal_id, write):
    items = {key: item for key, item in suite.by("deadline").items() if item["deal"] == deal_id}
    st.caption("Enter dates from the signed documents and record the document or section.")
    selected = select(st, "Critical date", ["", *items], key="deadline-picker-" + deal_id,
                      format_func=lambda key: f"{display_dates(items[key]['due'])} · {items[key]['title']} · {items[key]['status']}" if key else "New critical date")
    item = items.get(selected, {})
    record_id = selected or st.session_state.setdefault("new-deadline-" + deal_id, uuid4().hex)
    with st.form("deadline-form-" + record_id):
        title = st.text_input("Deadline", value=item.get("title", ""), max_chars=180)
        day = st.date_input("Due date", value=date.fromisoformat(item["due"]) if item else now().date(), format=US_DATE)
        source = st.text_input("Source document, link or section", value=item.get("source", ""), max_chars=500)
        status = select(st, "Deadline status", ("Open", "Done"), item.get("status"))
        notes = st.text_area("Notes or reason for change", value=item.get("notes", ""), max_chars=2000)
        if st.form_submit_button("Save critical date", type="primary"):
            payload = {"deal": deal_id, "title": title.strip(), "due": day.isoformat() if day else "",
                       "source": source.strip(), "status": status, "notes": notes.strip()}
            if write("suite_deadline", record_id, payload):
                st.session_state.pop("new-deadline-" + deal_id, None)
                st.session_state.suite_message = "Critical date saved."
                st.rerun()
    if selected:
        with st.expander("Date and source history"):
            for event in reversed(suite.history[("suite_deadline", selected)]):
                version = event["payload"]
                st.text(f"Edited {date_for(event['created_at']):%m/%d/%Y} · Due {display_dates(version['due'])} · {version['status']}")
                st.text(version["source"])
                if version.get("notes"):
                    st.text(version["notes"])


def deal_documents(suite, deal_id, write):
    for key, doc in suite.by("document").items():
        if doc["deal"] == deal_id:
            st.link_button(doc["title"], doc["url"], key="doc-" + key)
    record_id = st.session_state.setdefault("document-id-" + deal_id, uuid4().hex)
    with st.form("document-" + deal_id):
        name = st.text_input("Document name", max_chars=180)
        url = st.text_input("Private Drive or document link", max_chars=1500)
        if st.form_submit_button("Save document link") and write(
            "suite_document", record_id, {"deal": deal_id, "title": name.strip(), "url": url.strip()}
        ):
            st.session_state.pop("document-id-" + deal_id, None)
            st.rerun()


def seller_update(suite, deal_id):
    deal = suite.by("deal")[deal_id]
    current = now().date()
    start = current - timedelta(days=6)
    calls = [event["payload"] for (kind, _), events in suite.history.items() if kind == "suite_call"
             for event in events[-1:] if event["payload"].get("deal") == deal_id
             and start <= date_for(event["created_at"]) <= current]
    buyers = [p for p in suite.by("party").values() if p["deal"] == deal_id and p["role"] == "Buyer"]
    offers = [p for p in suite.by("offer").values() if p["deal"] == deal_id]
    next_actions = sorted((t["due"], t["title"]) for t in suite.by("task").values()
                          if t.get("deal") == deal_id and t["status"] == "Open")
    draft = [f"Weekly update for {deal['title']}", f"{start:%m/%d/%Y} – {current:%m/%d/%Y}",
             f"Current stage: {deal['stage']}", f"Calls logged this week: {len(calls)}",
             f"Buyers tracked: {len(buyers)} · Offers on file: {len(offers)}"]
    draft.extend(f"Next step ({date_for(due):%m/%d/%Y}): {title}" for due, title in next_actions[:5])
    st.caption("Copy and review this draft before sharing with the seller.")
    st.code("\n".join(draft), language=None, wrap_lines=True)


def prospect_actions(suite, prospect_id, row, sites, write, config, prefix):
    choice = st.segmented_control("Prospect actions", ("Set follow-up", "Log call", "Create deal", "Add contact", "Copy brief"),
                                  key=prefix + "-actions", width="stretch")
    title = row["Company"]
    base_write = write

    def write(kind, target, payload):
        if payload.get("prospect") == prospect_id:
            payload = {**payload, "prospect_label": title[:250], "prospect_state": sites[0]["state"]}
        return base_write(kind, target, payload)

    suite.prospect_labels[prospect_id] = (title, sites[0]["state"])
    if choice == "Set follow-up":
        legacy_date = dict(suite.legacy()).get(prospect_id)
        if legacy_date:
            render_legacy(suite, prospect_id, legacy_date, write, config)
        else:
            linked = {key: task for key, task in suite.by("task").items()
                      if task.get("prospect") == prospect_id}
            if linked:
                selected = select(st, "Open follow-up", ["", *linked], key=prefix + "-follow-up",
                                  format_func=lambda key: f"{linked[key]['title']} · {linked[key]['status']}" if key else "New follow-up")
                if selected:
                    task_detail(suite, selected, write, config, prefix + "-linked-task")
                    return
            task_form(suite, write, config, prefix + "-quick-follow", prospect=prospect_id,
                      title=("Follow up with " + title)[:180])
    if choice == "Log call":
        call_form(suite, write, prefix + "-quick-call", prospect=prospect_id, title=("Call " + title)[:180])
        render_call_history(suite, prospect=prospect_id)
    if choice == "Create deal":
        with st.container(key="project_prospect_editor"):
            deal_form(suite, write, prefix + "-quick-deal", prospect=prospect_id,
                      title=title[:180], properties=row["Addresses"][:3000])
    if choice == "Add contact":
        contact_form(suite, write, prefix + "-quick-contact", prospect=prospect_id, company_name=title)
    if choice == "Copy brief":
        lines = [title, row["Addresses"], "Phone: " + (row["Confirmed phone"] or row["Phone"])]
        for site in sites:
            lines.append(site.get("station", ""))
            for label, key in (("Property owner", "property_owner"), ("Operator", "operator"),
                               ("Tank owner", "tank_owner"), ("Fuel source", "fuel_source"),
                               ("Business source", "business_source"), ("Property source", "property_source")):
                if site.get(key):
                    lines.append(label + ": " + site[key])
        lines.append(BASE_URL + "?" + urlencode({"prospect": prospect_id, "state": sites[0]["state"]}))
        st.caption("Use the copy icon to paste into Apple Notes.")
        st.code("\n".join(lines), language=None, wrap_lines=True)
