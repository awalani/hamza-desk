"""Activity reporting derived from the brokerage event history."""
import calendar
from collections import Counter
from datetime import date, datetime, timedelta

import altair as alt
import pandas as pd
import streamlit as st

from suite_model import STAGES, ZONE, now
from date_display import US_DATE, display_dates

SERIES = ("Calls logged", "Prospects added", "Tasks completed", "Deals opened")
COLORS = ("#0F766E", "#2563EB", "#D97706", "#7C3AED")
WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
TIME_BLOCKS = ("Midnight–4 AM", "4–8 AM", "8 AM–noon", "Noon–4 PM", "4–8 PM", "8 PM–midnight")
INK = "#334155"


def period_dates(period, selected, today):
    if period == "Day":
        return selected, selected
    if period == "Week":
        start = selected - timedelta(days=selected.weekday())
        return start, min(start + timedelta(days=6), today)
    start = selected.replace(day=1)
    end = selected.replace(day=calendar.monthrange(selected.year, selected.month)[1])
    return start, min(end, today)


def dashboard_data(events, start, end):
    """Read changes once. A prospect's first save and a deal's creation count once."""
    activity = []
    outcomes = Counter()
    stages = {}
    saved = set()
    calls = set()
    for event in events:
        stamp = datetime.fromisoformat(event["created_at"]).astimezone(ZONE)
        day = stamp.date()
        if day > end:
            break
        in_range = day >= start
        kind, target, payload = event["kind"], event["target"], event["payload"]
        if kind == "suite_call" and target not in calls:
            calls.add(target)
            if in_range:
                activity.append((stamp, "Calls logged"))
                outcomes[payload["outcome"]] += 1
        elif kind in ("prospect", "prospect_batch"):
            changes = payload["changes"] if kind == "prospect_batch" else [event]
            for change in changes:
                if change["target"] not in saved and change["payload"]["status"] != "New":
                    saved.add(change["target"])
                    if in_range:
                        activity.append((stamp, "Prospects added"))
        elif kind == "suite_task" and in_range and payload.get("action") in ("Completed", "Completed occurrence"):
            activity.append((stamp, "Tasks completed"))
        elif kind == "suite_deal":
            if target not in stages and in_range:
                activity.append((stamp, "Deals opened"))
            stages[target] = payload["stage"]
    return activity, outcomes, Counter(stages.values())


def trend_rows(activity, start, end):
    duration = (end - start).days
    if duration == 0:
        labels = list(TIME_BLOCKS)
        bucket = lambda stamp: TIME_BLOCKS[stamp.hour // 4]
    elif duration <= 31:
        labels = [(start + timedelta(days=i)).isoformat() for i in range(duration + 1)]
        bucket = lambda stamp: stamp.date().isoformat()
    elif duration <= 120:
        monday = start - timedelta(days=start.weekday())
        labels = [(monday + timedelta(days=i)).isoformat() for i in range(0, (end - monday).days + 1, 7)]
        bucket = lambda stamp: (stamp.date() - timedelta(days=stamp.weekday())).isoformat()
    else:
        labels = [f"{year:04d}-{month:02d}" for year in range(start.year, end.year + 1)
                  for month in range(1, 13) if start <= date(year, month, calendar.monthrange(year, month)[1])
                  and date(year, month, 1) <= end]
        bucket = lambda stamp: stamp.strftime("%Y-%m")
    counts = Counter((bucket(stamp), kind) for stamp, kind in activity)
    return pd.DataFrame([{"Period": display_dates(label), "Activity": kind, "Count": counts[label, kind]}
                         for label in labels for kind in SERIES]), [display_dates(label) for label in labels]


def heat_rows(activity, calls_only):
    counts = Counter((stamp.weekday(), stamp.hour // 4) for stamp, kind in activity
                     if not calls_only or kind == "Calls logged")
    return pd.DataFrame([{"Day": day, "Arizona time": window, "Count": counts[i, j]}
                         for i, day in enumerate(WEEKDAYS) for j, window in enumerate(TIME_BLOCKS)])


def style(chart):
    return (chart.configure(background="#FFFFFF").configure_view(stroke=None)
            .configure_axis(labelColor=INK, titleColor=INK, gridColor="#E2E8F0", domainColor="#CBD5E1")
            .configure_legend(labelColor=INK, titleColor=INK))


def trend_chart(activity, start, end):
    rows, labels = trend_rows(activity, start, end)
    chart = alt.Chart(rows).mark_line(point=len(labels) <= 31, strokeWidth=2.8).encode(
        x=alt.X("Period:O", sort=labels, title=None, axis=alt.Axis(labelAngle=-35, labelOverlap=True)),
        y=alt.Y("Count:Q", title="Recorded activity", axis=alt.Axis(tickMinStep=1, format="d"),
                scale=alt.Scale(domain=[0, max(4, int(rows["Count"].max()))], nice=False)),
        color=alt.Color("Activity:N", scale=alt.Scale(domain=list(SERIES), range=list(COLORS)),
                        legend=alt.Legend(orient="bottom", title=None, columns=2)),
        tooltip=["Period", "Activity", "Count"],
    ).properties(height=228)
    st.altair_chart(style(chart), width="stretch", theme=None)


def activity_heatmap(activity):
    st.subheader("Activity heat map")
    choices = ("Calls logged", "All tracked activity")
    default = 0 if any(kind == "Calls logged" for _, kind in activity) else 1
    metric = st.radio("Heat map activity", choices, index=default, horizontal=True, key="dashboard-heat")
    rows = heat_rows(activity, metric == choices[0])
    base = alt.Chart(rows).encode(
        x=alt.X("Arizona time:O", title="Time saved · Arizona", sort=list(TIME_BLOCKS), axis=alt.Axis(labelAngle=-24)),
        y=alt.Y("Day:O", title=None, sort=list(WEEKDAYS)),
        tooltip=["Day", "Arizona time", "Count"],
    )
    cells = base.mark_rect(cornerRadius=5, stroke="#FFFFFF", strokeWidth=3).encode(
        color=alt.Color("Count:Q", legend=None, scale=alt.Scale(domain=[0, max(1, int(rows["Count"].max()))],
                                                                range=["#E8EDF3", "#0F766E"])),
    )
    labels = base.transform_filter(alt.datum.Count > 0).mark_text(fontWeight="bold").encode(
        text="Count:Q", color=alt.condition(alt.datum.Count > rows["Count"].max() * .55,
                                           alt.value("#FFFFFF"), alt.value(INK)),
    )
    st.altair_chart(style((cells + labels).properties(height=210)), width="stretch", theme=None)
    st.caption("Each square totals saved activity for that weekday and time window during the selected period.")


def breakdown(title, counts, order=None, color="#0F766E"):
    st.subheader(title)
    if not counts:
        st.caption("No records for this view.")
        return
    rows = pd.DataFrame([{"Category": label, "Count": count} for label, count in counts.items()])
    chart = alt.Chart(rows).mark_bar(color=color, cornerRadiusEnd=4, size=16).encode(
        x=alt.X("Count:Q", title=None, axis=alt.Axis(tickMinStep=1)),
        y=alt.Y("Category:N", title=None, sort=order or "-x"),
        tooltip=["Category", "Count"],
    ).properties(height=max(85, 28 * len(rows)))
    st.altair_chart(style(chart), width="stretch", theme=None)


def render_dashboard(suite, events, write):
    from suite_ui import call_form

    title, action = st.columns([4, 1], vertical_alignment="center")
    title.header("Dashboard")
    if action.button("Log a call", type="primary", width="stretch", key="dashboard-log"):
        st.session_state.suite_quick = "call"
    if st.session_state.get("suite_quick") == "call":
        with st.container(border=True):
            call_form(suite, write, "dashboard-call")
    today = now().date()
    period_col, dates_col = st.columns([1, 1], vertical_alignment="bottom")
    period = period_col.segmented_control("Period", ("Day", "Week", "Month", "Custom"),
                                          default="Month", required=True, key="dashboard-period")
    if period == "Custom":
        selected = dates_col.date_input("Date range", (today - timedelta(days=29), today),
                                        min_value=date(2000, 1, 1), max_value=today, key="dashboard-custom", format=US_DATE)
        if not isinstance(selected, (tuple, list)) or len(selected) != 2:
            st.info("Choose a start and end date to show activity.")
            return
        start, end = selected
    else:
        selected = dates_col.date_input("Date in period", today, min_value=date(2000, 1, 1),
                                        max_value=today, key="dashboard-anchor", format=US_DATE)
        if not selected:
            return
        start, end = period_dates(period, selected, today)
    st.caption(f"{start:%m/%d/%Y} – {end:%m/%d/%Y} · Arizona time")
    activity, outcomes, pipeline = dashboard_data(events, start, end)
    totals = Counter(kind for _, kind in activity)
    for col, kind in zip(st.columns(4), SERIES):
        col.metric(kind, f"{totals[kind]:,}", border=True)
    if not activity:
        st.info("No activity was saved in this period. Log a call or choose another date range.")
    trends, timing = st.columns(2)
    with trends.container(border=True):
        st.subheader("Activity over time")
        st.caption("Calls, new prospects, completed tasks, and opened deals.")
        trend_chart(activity, start, end)
    with timing.container(border=True):
        activity_heatmap(activity)
    calls, deals = st.columns(2)
    with calls.container(border=True):
        breakdown("Call outcomes", outcomes)
    with deals.container(border=True):
        st.caption(f"Pipeline as of {end:%m/%d/%Y}")
        breakdown("Deals and projects by stage", pipeline, list(STAGES), "#0F766E")
