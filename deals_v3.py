"""Deals, laid out like the Calling desk (BLUEPRINT_V3.md section 9): the deals on the left, the open deal on the right.

Nothing about the data changes: the card calls the same functions the old six tabs called (suite_ui.deal_people, deal_offers,
deal_deadlines, deal_documents, seller_update) and the same deal form.
"""
import html

import pandas as pd
import streamlit as st

import suite_ui
from suite_model import INACTIVE, STAGES

SHOW = ("Active", "All")


@st.dialog("New deal or project")
def new_deal_dialog(suite, write):
    suite_ui.deal_form(suite, write, "new-deal")


def deal_rows(suite, show):
    """(key, deal) pairs in the order shown. Finished and on-hold work only under All, and the open one always."""
    selected = st.session_state.get("suite_selected_deal")
    deals = suite.by("deal")
    return [(key, item) for key, item in deals.items() if show == "All" or item["stage"] not in INACTIVE or key == selected]


def list_frame(suite, rows):
    tasks = sorted((t for t in suite.by("task").values() if t["status"] == "Open"), key=lambda t: t["due"])
    next_by_deal = {}
    for task in tasks:
        next_by_deal.setdefault(task.get("deal"), task["title"])
    owners = suite.by("owner")
    return pd.DataFrame([{"Name": item["title"], "Stage": item["stage"],
                          "Owner": (owners.get(item.get("owner"), {}).get("title") or "") if item.get("owner") else "",
                          "Next action": next_by_deal.get(key, "")} for key, item in rows],
                        columns=["Name", "Stage", "Owner", "Next action"])


def render_deals(suite, write, config):
    st.subheader("Deals")
    deals = suite.by("deal")
    top, new = st.columns([5, 1.6], vertical_alignment="center")
    show = top.segmented_control("Show", SHOW, default="Active", key="deals-show", label_visibility="collapsed") or "Active"
    if new.button("+ New deal", key="deals-new", type="primary", width="stretch"):
        new_deal_dialog(suite, write)
    if not deals:
        st.caption("Start a deal here or from any person on the Calling desk.")
        return
    rows = deal_rows(suite, show)
    if not rows:
        st.caption("No active deals or projects. Switch Show to All to see finished work.")
        return
    keys = [k for k, _ in rows]
    if st.session_state.get("suite_selected_deal") not in keys:
        st.session_state.suite_selected_deal = keys[0]
    selected = st.session_state.suite_selected_deal
    list_col, card_col = st.columns([2, 3], gap="large")
    with list_col:
        def paint(row):
            return ["background-color:rgba(14,124,107,.22)"] * len(row) if keys[row.name] == selected else [""] * len(row)
        event = st.dataframe(list_frame(suite, rows).style.apply(paint, axis=1), hide_index=True, width="stretch", height=420,
                             on_select="rerun", selection_mode="single-row", key=f"deals-list-{st.session_state.get('deals_ver', 0)}")
        picked = event.selection.rows if event and event.selection else []
        if picked and keys[picked[0]] != selected:
            st.session_state.suite_selected_deal = keys[picked[0]]
            st.session_state.deals_ver = st.session_state.get("deals_ver", 0) + 1
            st.rerun()
    with card_col:
        card(suite, selected, write, config)


def card(suite, deal_id, write, config):
    deal = suite.by("deal")[deal_id]
    stage = deal["stage"]
    st.markdown(f'<span class="d3-name">{html.escape(deal["title"])}</span>'
                f'<span class="d3-muted">{html.escape(deal["type"])}</span>', unsafe_allow_html=True)
    new_stage = st.selectbox("Stage", STAGES, index=STAGES.index(stage) if stage in STAGES else 0, key=f"deal-stage-{deal_id}")
    if new_stage != stage:     # a new saved version of the same deal: nothing is overwritten
        if write("suite_deal", deal_id, {**deal, "stage": new_stage}):
            st.session_state.suite_message = f"{deal['title']} is now {new_stage}."
            st.rerun()
    tasks = [task for task in suite.by("task").values() if task["status"] == "Open"]
    with st.expander("Overview", expanded=True):
        suite_ui.deal_overview(suite, deal_id, write, config, tasks)
    for label, fn in (("People", suite_ui.deal_people), ("Offers", suite_ui.deal_offers), ("Critical dates", suite_ui.deal_deadlines),
                      ("Documents", suite_ui.deal_documents)):
        with st.expander(label):
            fn(suite, deal_id, write)
    with st.expander("Seller update"):
        suite_ui.seller_update(suite, deal_id)
