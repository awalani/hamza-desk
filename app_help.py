"""Help (BLUEPRINT_V3.md 5.8): how the Calling desk works, what the note box understands, and the Find leads topics with pictures.

"What can I type?" is built from shorthand.py's own word lists, so it can never disagree with what the note box does.
"""
import html

import streamlit as st

import shorthand
import theme
from suite_model import OWNER_STATUSES

FIRST_DAY_NOTES = 3
FIRST_DAY_LINE = "New desk: pick a name · type what happened · Save and next. Help is in ⋯."
STEPS = (
    "The list is today's calls. The top one is next.",
    "Click a name (or search for one).",
    "Click the number to copy it, then call in Webex.",
    "Type what happened your own way, like `left vm, call tomorrow`.",
    "Press **Save and next**.",
)


# The colour key (owner request 2026-12-06: "where is the legend"). Each status, what it means, and the Excel colour it came from.
STATUS_MEANINGS = {
    "Lead": ("Not reached yet. Keep calling: these are your cold calls.", "Green name cell"),
    "Gold contact": ("Your best people: interested or very helpful.", "Gold cell or gold note"),
    "Contact soon": ("Good talk. Call back soon.", "Green note"),
    "Might be institutional": ("Maybe a big company or fund, not one owner.", "Yellow name cell"),
    "Check database": ("Check the number or owner before calling.", "Red note"),
    "Wrong number": ("The number is not this person, or not working.", "Red name cell"),
    "Don't call again": ("Asked not to be called. Stays off the call list.", "Purple, anywhere"),
}


def key_statuses():
    return [s for s in OWNER_STATUSES if s in theme.STATUS]


def color_key_html():
    """One short line under the top bar: a colour square and the status name; hovering shows what it means."""
    parts = [f'<span title="{html.escape(STATUS_MEANINGS.get(s, ("", ""))[0])}"><i style="background:{theme.STATUS[s][0]}"></i>{html.escape(s)}</span>'
             for s in key_statuses()]
    return '<div class="d3-key" aria-label="Colour key">' + "".join(parts) + "</div>"


def color_key_rows():
    """(colour, status, meaning, from Excel) for the Help page."""
    return [(theme.STATUS[s][0], s, *STATUS_MEANINGS.get(s, ("", ""))) for s in key_statuses()]


def render_color_key():
    st.markdown("The colour bar beside each name is the person's status. Change it with the box beside the name on the card, "
                "or type `gold`, `contact soon`, `check db`, `institutional` or `dnc` in a note.")
    body = "".join(f'<tr><td><i class="d3-sw" style="background:{c}"></i>{html.escape(s)}</td><td>{html.escape(m)}</td><td>{html.escape(x)}</td></tr>'
                   for c, s, m, x in color_key_rows())
    st.html(f'<table class="d3-help"><tr><th>Colour</th><th>What it means</th><th>In your Excel</th></tr>{body}</table>')


def first_day_visible(suite):
    """True until 3 notes have been saved on the new desk: notes logged since the first daily list was built (only the new desk builds one)."""
    firsts = [e["created_at"] for (kind, _), events in suite.history.items() if kind == "suite_daylist" for e in events[:1]]
    if not firsts:
        return True
    start, saved = min(firsts), 0
    for (kind, _), events in suite.history.items():
        if kind != "suite_owner_log" or events[0]["created_at"] < start:
            continue
        last = events[-1]["payload"]
        if last.get("void") == "1" or str(last.get("notes", "")).startswith("Called via"):
            continue
        saved += 1
    return saved < FIRST_DAY_NOTES


def typing_tables():
    """Three small tables (outcomes, dates, status words) as (title, header, rows), straight from shorthand.py."""
    def saves_as(outcome, channel):
        if outcome == "Note only":
            return f"{channel} noted"
        return "Met in person" if channel == "Meeting" else outcome
    outcomes = [(saves_as(o, c), ", ".join(words)) for (o, c), words in shorthand.OUTCOME_EXAMPLES.items()]
    dates = list(shorthand.DATE_EXAMPLES.values())
    weekdays = ", ".join(w for w in shorthand.WEEKDAYS if len(w) == 3)
    months = ", ".join(m for m in shorthand.MONTHS if len(m) == 3)
    dates += [(weekdays, "a weekday"), (months + " + a day number", "a month and day")]
    status = [(s, ", ".join(words)) for s, words in shorthand.STATUS_EXAMPLES.items()]
    status.append(("Not interested", "sets the stage to Not now and the next call 6 months out"))
    return (("What happened", ("Type something like", "It saves as"), [(w, o) for o, w in outcomes]),
            ("When to call next", ("Type something like", "It means"), dates),
            ("Change the status", ("Type something like", "Status becomes"), [(w, s) for s, w in status]))


def render_typing():
    st.markdown("Type it the way you write it. Words can be in any order. If you type no date, the app suggests one.")
    for title, (a, b), rows in typing_tables():
        body = "".join(f"<tr><td>{html.escape(x)}</td><td>{html.escape(y)}</td></tr>" for x, y in rows)
        st.markdown(f"**{title}**")
        st.html(f'<table class="d3-help"><tr><th>{a}</th><th>{b}</th></tr>{body}</table>')


def render_desk_help():
    st.subheader("The Calling desk")
    for i, step in enumerate(STEPS, 1):
        st.markdown(f"{i}. {step}")
    st.caption("Made a mistake? Press Undo or Change on the saved line.")
    st.caption("Table + Filter = your Excel.")
    st.subheader("What the colours mean")
    render_color_key()
    st.subheader("What can I type?")
    render_typing()
    st.subheader("Why is this person first?")
    st.markdown("1. Follow-ups that are due come first.  \n2. Then the best sell chance.  \n3. Then the fewest tries.  \n"
                "The reasons are on the person's card, under Details.")


def render_find_help(root):
    topic = st.radio('Help topic', ['1. Find prospects', '2. Table tools', '3. Work on one record', '4. Come back later'], horizontal=True, key='help-topic')
    images = root / 'assets' / 'help'
    st.caption('Screenshots show example public records in a local preview. Your counts and saved records will vary.')
    if topic == '1. Find prospects':
        st.write('Choose a **State**, choose **City** or **County**, then select the location.')
        st.image(str(images / 'find-prospects.png'), caption='Start with the location selectors.', width='stretch')
        st.write('Keep **Only source-classified retail facilities** checked to hide non-retail and unclassified facilities. Use **Known registered sites**, **Ownership evidence**, or **Only rows with a usable phone** to narrow the list, then click **Find prospects**.')
        st.caption('A zero count can mean the state source does not classify retail status. Unchecking retail-only includes unclassified fuel facilities. A registered-site count is a lower bound; related LLCs may be missing. Leads are not confirmed willing sellers.')
        st.image(str(images / 'filters.png'), caption='Filters above the results apply to the selected location.', width='stretch')
    elif topic == '2. Table tools':
        st.write('Every grid has a compact toolbar at its top-right: **eye / columns**, **download**, **search**, and **full screen**. Click the full-screen icon to pop out the table. Click the same button to return. The toolbar also has page search. Open **Filters** to search this page, show or hide the filter boxes, or clear table filters. Use **View columns** to choose Calling, Ownership, Source details, or your own columns.')
        st.write('Click a column heading to sort. Drag its edge to resize. Use **Map** to open the property in Google Maps. **Download all results** exports the full result set; **Download displayed page** exports that page before column filters.')
        st.image(str(images / 'results-grid.png'), caption='The Table tools bar sits immediately above the grid.', width='stretch')
        st.image(str(images / 'full-screen.png'), caption='Full-screen mode keeps the grid, filters, maps, and row Save buttons available.', width='stretch')
    elif topic == '3. Work on one record':
        st.write('Click **Open one record**, then choose the prospect on this page. Review its addresses, owners and source evidence. Set its **Status**, add **Notes**, a **Follow-up** date, or a **Confirmed phone**, then click **Save this record**. Save before selecting a different prospect.')
        st.write('The table shows **Person / company role**, **Cell number**, **Activity**, and **UST installation dates** when supplied. In the record editor, open **Add or update a person and public phone** to save sourced company roles and phone numbers. An agent or regulatory contact is not necessarily an owner; active/in-use records do not confirm current operation. Imports currently focus on active facilities, so this is not a complete inactive-site search.')
        st.write('You can also edit the pale green cells directly in the table and click that row’s **Save** button. Clicking Save on a new row adds it to your calling list. Wait for the saved confirmation before leaving.')
        image = images / 'one-record.png'
        if image.exists():
            st.image(str(image), caption='The single-prospect form saves only the selected prospect.', width='stretch')
        st.caption('Changes you type without saving can be lost when you close the browser. A prospect may contain multiple station addresses; its calling notes apply to that prospect.')
    else:
        st.write('Open **My calling list** to return to saved work. Use **Show statuses** to choose Saved, Contacted, Interested, Follow up, or another status. Edit the row or open a single record and save your changes.')
        st.image(str(images / 'calling-list.png'), caption='Saved prospects return in My calling list.', width='stretch')
        st.write('With **New prospects only** checked in Find prospects, saved records leave the new-results list. They remain in My calling list under their saved status. Use **Backup and restore** in ⋯ for a backup of saved activity.')
        st.caption('Coverage & setup shows source availability. Its official-source search finds agency pages; connect compatible property or business files using the upload section there.')


def render_help(root):
    """The Help page (⋯ › Help)."""
    st.header("Help")
    topic = st.segmented_control("Help", ("Calling desk", "Find leads"), default="Calling desk", key="help-main", label_visibility="collapsed") or "Calling desk"
    if topic == "Calling desk":
        render_desk_help()
    else:
        render_find_help(root)
