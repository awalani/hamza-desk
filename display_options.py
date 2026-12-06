"""Display choices (light or dark, comfortable or compact). Presentation only: never touches data.

The choice lives in the page address (?theme=dark&density=compact), so it survives a reload and
needs no storage. Tables keep their light look in dark mode so his Excel colours stay exactly right.
"""
import streamlit as st

THEMES = ("Light", "Dark")
DENSITIES = ("Comfortable", "Compact")
MENUS = ("Top tabs", "Left side")

DARK_CSS = """
<style>
:root {
  --m-bg:#0E1621; --m-card:#17212E; --m-ink:#F1F5F9; --m-text:#CBD5E1; --m-mute:#94A3B8; --m-line:#263447; --m-line2:#334155;
  --m-accent:#2DB4A6; --m-accent-d:#25998D; --m-accent-l:#143A3C; --m-warm:#3A2A12; --m-warm-ink:#F5B65A;
  --m-shadow:0 1px 2px rgba(0,0,0,.4); --m-shadow-h:0 4px 14px rgba(0,0,0,.5);
  --suite-brown:#F1F5F9; --suite-brown-hover:#CBD5E1; --suite-gold:#2DB4A6; --suite-tab-edge:#2DB4A6; --suite-active-green:#2DB4A6;
  --suite-champagne:#143A3C; --suite-ivory:#17212E;
  --project-bronze:#2DB4A6; --project-bronze-hover:#25998D; --project-champagne:#17212E; --project-champagne-selected:#143A3C;
  --project-border:#2DB4A6; --project-ivory:#17212E;
  --broker-forest:#F1F5F9; --broker-emerald:#2DB4A6; --broker-gold:#2DB4A6; --broker-ivory:#0E1621; --broker-ink:#F1F5F9; --broker-line:#334155;
}
.stApp, [data-testid="stAppViewContainer"], [data-testid="stHeader"], [data-testid="stSidebar"] {background:#0E1621 !important; color:#CBD5E1 !important;}
.stApp h1, .stApp h2, .stApp h3, .stApp h4, .stApp strong, .stApp [data-testid="stMetricValue"] {color:#F1F5F9 !important;}
.stApp p, .stApp li, .stApp label, .stApp span, .stApp summary, .stApp [data-testid="stMarkdownContainer"] {color:#CBD5E1;}
.stApp [data-testid="stCaptionContainer"] p {color:#94A3B8 !important;}
.stApp [data-testid="stVerticalBlockBorderWrapper"], .stApp [data-testid="stExpander"], .stApp [data-testid="stForm"],
.stApp [data-testid="stMetric"], .stApp [data-testid="stPopoverBody"], .stApp [data-testid="stDialog"] > div, .stApp div[role="dialog"] {
  background:#17212E !important; border-color:#263447 !important;}
.stApp [data-testid="stExpander"] details, .stApp [data-testid="stExpander"] summary {background:#17212E !important;}
.stApp input, .stApp textarea, .stApp [data-baseweb="input"], .stApp [data-baseweb="base-input"], .stApp [data-baseweb="select"] > div,
.stApp [data-baseweb="textarea"] {background:#0E1621 !important; color:#F1F5F9 !important; border-color:#334155 !important;}
.stApp input::placeholder, .stApp textarea::placeholder {color:#64748B !important;}
.stApp button[kind="secondary"], .stApp [data-testid="stBaseButton-secondary"] {background:#17212E !important; color:#E2E8F0 !important; border-color:#334155 !important;}
.stApp button[kind="secondary"] p, .stApp [data-testid="stBaseButton-secondary"] p {background:transparent !important; color:#E2E8F0 !important;}
.stApp button[role="radio"][aria-checked="false"] {background:#17212E !important; color:#CBD5E1 !important;}
.stApp button[role="radio"] p {background:transparent !important;}
.stApp .st-key-suite_page button[role="radio"], .stApp .st-key-suite_page button[role="radio"] * {background-color:transparent !important;}
.stApp .st-key-suite_page button[role="radio"][aria-checked="true"] {color:#2DB4A6 !important; border-bottom-color:#2DB4A6 !important;}
.stApp [data-testid="stButtonGroup"]:not(.st-key-suite_page [data-testid="stButtonGroup"]) button:not([aria-checked="true"]):not([aria-pressed="true"]),
.stApp [data-testid="stButtonGroup"]:not(.st-key-suite_page [data-testid="stButtonGroup"]) button:not([aria-checked="true"]):not([aria-pressed="true"]) * {background-color:#17212E !important; color:#E2E8F0 !important;}
.stApp [data-testid="stElementToolbar"], .stApp [data-testid="stElementToolbar"] button {background:#17212E !important; color:#E2E8F0 !important;}
[data-testid="stPopoverBody"] *, [data-baseweb="popover"] [data-testid="stRadio"] * {color:#E2E8F0 !important;}
[data-testid="stPopoverBody"], [data-baseweb="popover"] > div {background:#17212E !important; color:#E2E8F0 !important;}
[data-baseweb="popover"] ul, [data-baseweb="popover"] li, [data-baseweb="menu"] {background:#17212E !important; color:#E2E8F0 !important;}
.stApp [data-testid="stDataFrame"], .stApp [data-testid="stArrowVegaLiteChart"], .stApp .stVegaLiteChart {border-radius:10px; overflow:hidden;}
.stApp .st-key-calling_desk .desk-sub {color:#94A3B8 !important;}
.stApp .st-key-calling_desk .desk-next, .stApp .st-key-calling_desk .desk-win {background:#143A3C !important; color:#CFF5EF !important;}
.stApp .st-key-calling_desk .desk-next *, .stApp .st-key-calling_desk .desk-win * {color:#CFF5EF !important;}
.stApp .st-key-calling_desk .desk-line {background:#3A2A12 !important; color:#F5D9A8 !important;}
.stApp .st-key-calling_desk .desk-late {color:#FDBA74 !important;} .stApp .st-key-calling_desk .desk-wrong {color:#94A3B8 !important;}
.stApp textarea, .stApp [data-baseweb="textarea"], .stApp [data-baseweb="textarea"] > div {background:#0E1621 !important; color:#F1F5F9 !important;}
html body .stApp [data-testid="stTextArea"] textarea, html body .stApp [data-testid="stTextArea"] > div > div, html body .stApp [data-testid="stTextArea"] div[data-baseweb] {background:#0E1621 !important; color:#F1F5F9 !important; border-color:#334155 !important;}
html body .stApp [data-testid="stSelectbox"] div[data-baseweb="select"] > div, html body .stApp [data-testid="stSelectbox"] [role="combobox"] ~ div, html body .stApp [data-testid="stSelectbox"] [data-baseweb] div {background:#0E1621 !important; color:#F1F5F9 !important;}
html body .stApp [data-testid="stSelectbox"] div:has(> svg), html body .stApp [data-testid="stSelectbox"] div:has(> div > svg) {background:#0E1621 !important;}
html body .stApp [data-testid="stTextArea"] div[data-baseweb]:focus-within {border-color:#2DB4A6 !important;}
html body .stApp [data-testid="stSelectbox"] svg, html body .stApp [data-testid="stDateInput"] svg {fill:#CBD5E1 !important;}
html body .stApp [data-testid="stDateInput"] div, html body .stApp [data-testid="stDateInput"] input, html body .stApp [data-testid="stNumberInput"] div, html body .stApp [data-testid="stNumberInput"] input {background:#0E1621 !important; color:#F1F5F9 !important;}
html body .stApp button[kind="primary"], html body .stApp button[kind="primaryFormSubmit"], html body .stApp [data-testid="stBaseButton-primary"], html body .stApp [data-testid="stBaseButton-primaryFormSubmit"] {background:#0F9488 !important; border-color:#0F9488 !important; color:#FFFFFF !important;}
html body .stApp button[kind="primary"] *, html body .stApp button[kind="primaryFormSubmit"] *, html body .stApp [data-testid="stBaseButton-primaryFormSubmit"] * {color:#FFFFFF !important; background:transparent !important;}
</style>
"""

COMPACT_CSS = """
<style>
.stApp .block-container {padding-top:2.6rem !important;}
.stApp [data-testid="stVerticalBlock"] {gap:.45rem !important;}
.stApp [data-testid="stVerticalBlockBorderWrapper"] > div {padding:.5rem .7rem !important;}
.stApp button[kind], .stApp [data-testid^="stBaseButton"] {min-height:32px !important; padding-top:.1rem !important; padding-bottom:.1rem !important;}
.stApp input, .stApp textarea {padding-top:.3rem !important; padding-bottom:.3rem !important;}
.stApp [data-testid="stExpander"] summary {padding:.35rem .7rem !important;}
.stApp h1 {font-size:1.35rem !important;} .stApp h2 {font-size:1.2rem !important;} .stApp h3 {font-size:1.02rem !important;}
</style>
"""


SIDE_CSS = """
<style>
[data-testid="stSidebar"] {min-width:210px !important; max-width:230px !important; background:var(--m-card) !important; border-right:1px solid var(--m-line);}
[data-testid="stSidebar"] .side-brand {display:flex; align-items:center; gap:.55rem; font-weight:700; font-size:1.02rem; line-height:1.2; color:var(--m-ink); padding:.2rem 0 .6rem;}
[data-testid="stSidebar"] .side-logo {flex:0 0 auto; width:30px; height:30px; border-radius:9px; background:var(--m-accent);}
[data-testid="stSidebar"] [data-testid="stSidebarContent"] {padding-top:.4rem;}
[data-testid="stSidebar"] .st-key-suite_today_entry {margin-bottom:.4rem;}
[data-testid="stSidebar"] [data-testid="stPopover"] {margin-top:1rem;}
[data-testid="stSidebar"] .st-key-suite_page [role="radiogroup"] {display:flex !important; flex-direction:column !important; align-items:stretch !important;
  border:0 !important; gap:.2rem !important; margin:.4rem 0 !important;}
[data-testid="stSidebar"] .st-key-suite_page button[role="radio"] {width:100% !important; justify-content:flex-start !important; height:42px !important;
  border:0 !important; border-left:3px solid transparent !important; border-radius:8px !important; padding:0 .9rem !important; text-align:left !important;}
[data-testid="stSidebar"] .st-key-suite_page button[role="radio"][aria-checked="true"] {background:var(--m-accent-l) !important; border-left-color:var(--m-accent) !important; color:var(--m-accent) !important;}
[data-testid="stSidebar"] .st-key-suite_page button[role="radio"] p {text-align:left !important; width:100%;}
[data-testid="stSidebar"] .st-key-suite_page button[role="radio"] > div, [data-testid="stSidebar"] .st-key-suite_page button[role="radio"] [data-testid="stMarkdownContainer"] {justify-content:flex-start !important; width:100%;}
.stApp [data-testid="stSidebar"], .stApp [data-testid="stSidebar"] > div {background:linear-gradient(180deg,#0B4F4A 0%,#0F766E 100%) !important; border-right:0 !important;}
.stApp [data-testid="stSidebar"] .side-brand {color:#FFFFFF !important;}
.stApp [data-testid="stSidebar"] .side-logo {background:#F5B65A !important;}
.stApp [data-testid="stSidebar"] .st-key-suite_page button[role="radio"], .stApp [data-testid="stSidebar"] .st-key-suite_page button[role="radio"] p {color:rgba(255,255,255,.86) !important; background-color:transparent !important;}
.stApp [data-testid="stSidebar"] .st-key-suite_page button[role="radio"]:hover {background-color:rgba(255,255,255,.12) !important;}
.stApp [data-testid="stSidebar"] .st-key-suite_page button[role="radio"][aria-checked="true"] {background-color:rgba(255,255,255,.2) !important; border-left-color:#F5B65A !important;}
.stApp [data-testid="stSidebar"] .st-key-suite_page button[role="radio"][aria-checked="true"] p {color:#FFFFFF !important;}
.stApp [data-testid="stSidebar"] .st-key-suite_today_entry button {background:#F5B65A !important; border-color:#F5B65A !important;}
.stApp [data-testid="stSidebar"] .st-key-suite_today_entry button, .stApp [data-testid="stSidebar"] .st-key-suite_today_entry button * {color:#3B2A05 !important; font-weight:700 !important; background-color:transparent;}
.stApp [data-testid="stSidebar"] .st-key-suite_today_entry button {background-color:#F5B65A !important;}
.stApp [data-testid="stSidebar"] [data-testid="stPopover"] button, .stApp [data-testid="stSidebar"] [data-testid="stPopover"] button * {background:transparent !important; color:#FFFFFF !important;}
.stApp [data-testid="stSidebar"] [data-testid="stPopover"] button {background:rgba(255,255,255,.12) !important; border-color:rgba(255,255,255,.35) !important;}
.stApp [data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] button, .stApp [data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] * {color:#FFFFFF !important; background:transparent !important;}
</style>
"""

TOP_CSS = """
<style>
.stApp [data-testid="stHorizontalBlock"]:has(.st-key-suite_today_entry) {background:linear-gradient(100deg,#0B4F4A 0%,#0F766E 60%,#14958A 100%);
  border-radius:16px; padding:.7rem 1.1rem; box-shadow:0 6px 18px rgba(15,118,110,.25); margin-bottom:1.1rem;}
.stApp [data-testid="stHorizontalBlock"]:has(.st-key-suite_today_entry) h1 {color:#FFFFFF !important;}
.stApp [data-testid="stHorizontalBlock"]:has(.st-key-suite_today_entry) h1::before {background-color:#F5B65A !important;}
.stApp [data-testid="stHorizontalBlock"]:has(.st-key-suite_today_entry) .st-key-suite_today_entry button {background:#F5B65A !important; border-color:#F5B65A !important;}
.stApp [data-testid="stHorizontalBlock"]:has(.st-key-suite_today_entry) .st-key-suite_today_entry button, .stApp [data-testid="stHorizontalBlock"]:has(.st-key-suite_today_entry) .st-key-suite_today_entry button * {color:#3B2A05 !important; font-weight:700 !important;}
.stApp [data-testid="stHorizontalBlock"]:has(.st-key-suite_today_entry) [data-testid="stPopover"] button, .stApp [data-testid="stHorizontalBlock"]:has(.st-key-suite_today_entry) [data-testid="stPopover"] button * {background:transparent !important; color:#FFFFFF !important;}
.stApp [data-testid="stHorizontalBlock"]:has(.st-key-suite_today_entry) [data-testid="stPopover"] button {background:rgba(255,255,255,.14) !important; border-color:rgba(255,255,255,.4) !important;}
.stApp [data-testid="stHorizontalBlock"]:has(.st-key-suite_today_entry) h1, .stApp [data-testid="stHorizontalBlock"]:has(.st-key-suite_today_entry) [data-testid="stHeadingWithActionElements"] {display:flex !important; align-items:center !important; gap:.75rem !important; padding-left:0 !important; text-indent:0 !important; white-space:nowrap; overflow:visible;}
.stApp [data-testid="stHorizontalBlock"]:has(.st-key-suite_today_entry) h1::before {position:static !important; display:inline-block !important; flex:0 0 auto !important; margin:0 !important; width:34px !important; height:34px !important; transform:none !important;}
.stApp [data-testid="stHorizontalBlock"]:has(.st-key-suite_today_entry) .st-key-suite_today_entry button {white-space:nowrap !important; border-radius:12px !important; min-height:42px !important; padding:0 1rem !important;}
.stApp [data-testid="stHorizontalBlock"]:has(.st-key-suite_today_entry) .st-key-suite_today_entry button p {white-space:nowrap !important; font-size:.95rem !important;}
.stApp [data-testid="stHorizontalBlock"]:has(.st-key-suite_today_entry) [data-testid="stPopover"] button {border-radius:12px !important; min-height:42px !important;}
@media (max-width:640px){
.stApp [data-testid="stHorizontalBlock"]:has(.st-key-suite_today_entry) {flex-direction:row !important; flex-wrap:wrap !important; gap:.6rem .45rem !important; padding:.6rem .7rem; align-items:flex-start !important;}
.stApp [data-testid="stHorizontalBlock"]:has(.st-key-suite_today_entry) > div {height:auto !important; min-height:0 !important;}
.stApp [data-testid="stHorizontalBlock"]:has(.st-key-suite_today_entry) h1 {padding:0 !important; margin:0 !important; line-height:1.3 !important;}
.stApp [data-testid="stHorizontalBlock"]:has(.st-key-suite_today_entry) > div:nth-child(1) {flex:1 1 100% !important; min-width:100% !important; min-height:38px !important;}
.stApp [data-testid="stHorizontalBlock"]:has(.st-key-suite_today_entry) > div:nth-child(n+2) {flex:1 1 calc(50% - .3rem) !important; min-width:0 !important; width:auto !important;}
.stApp [data-testid="stHorizontalBlock"]:has(.st-key-suite_today_entry) h1 {font-size:1.15rem !important;}
}
</style>
"""
SIDE_COMPACT_CSS = """
<style>
[data-testid="stSidebar"] {min-width:140px !important; max-width:160px !important;}
[data-testid="stSidebar"] .st-key-suite_page button[role="radio"] {height:34px !important; min-height:34px !important; padding:0 .55rem !important;}
[data-testid="stSidebar"] .st-key-suite_page button[role="radio"] p {font-size:.84rem !important;}
[data-testid="stSidebar"] .st-key-suite_page [role="radiogroup"] {gap:.1rem !important;}
</style>
"""


def current():
    theme = st.query_params.get("theme", "light")
    density = st.query_params.get("density", "comfortable")
    return ("Dark" if theme == "dark" else "Light"), ("Compact" if density == "compact" else "Comfortable")


def side_menu():
    return st.query_params.get("menu", "top") == "side"


def css():
    theme, density = current()
    return (DARK_CSS if theme == "Dark" else "") + (COMPACT_CSS if density == "Compact" else "") + (SIDE_CSS + (SIDE_COMPACT_CSS if density == "Compact" else "") if side_menu() else TOP_CSS)


def menu():
    """A small Display menu. Changing it rewrites the page address and redraws."""
    theme, density = current()
    with st.popover("Display", width="stretch"):
        new_theme = st.radio("Colours", THEMES, index=THEMES.index(theme), horizontal=True, key="display_theme")
        new_density = st.radio("Spacing", DENSITIES, index=DENSITIES.index(density), horizontal=True, key="display_density")
        new_menu = st.radio("Menu", MENUS, index=1 if side_menu() else 0, horizontal=True, key="display_menu")
        st.caption("Tables keep their light look so the Excel colours stay exact.")
    if (new_theme, new_density, new_menu == MENUS[1]) != (theme, density, side_menu()):
        st.query_params["theme"] = new_theme.lower()
        st.query_params["density"] = new_density.lower()
        st.query_params["menu"] = "side" if new_menu == MENUS[1] else "top"
        st.rerun()


# ---- BLUEPRINT_V3.md 8.4: the Display menu keeps Spacing and Menu; colours follow the Mac (theme.py). The older sheets above stay, unused.
LAYOUT_COMPACT = """
<style>
.stApp .block-container{padding-top:1.6rem}
.stApp [data-testid="stVerticalBlock"]{gap:.45rem}
.stApp button[kind],.stApp [data-testid^="stBaseButton"]{min-height:32px}
.stApp h1{font-size:1.35rem}.stApp h2{font-size:1.2rem}.stApp h3{font-size:1.02rem}
</style>
"""
LAYOUT_SIDE = """
<style>
[data-testid="stSidebar"]{min-width:210px;max-width:230px;background:var(--card);border-right:1px solid var(--line)}
[data-testid="stSidebar"] .st-key-topnav [role="radiogroup"],[data-testid="stSidebar"] .st-key-topnav [data-testid="stButtonGroup"]{flex-direction:column;align-items:stretch}
[data-testid="stSidebar"] .st-key-topnav button{justify-content:flex-start!important;text-align:left}
</style>
"""


def layout_css():
    """Spacing and the left-side menu only. Colours come from theme.css()."""
    theme, density = current()
    return (LAYOUT_COMPACT if density == "Compact" else "") + (LAYOUT_SIDE if side_menu() else "")


def controls():
    """Spacing and Menu choices (inside the ⋯ menu). Changing one rewrites the page address and redraws."""
    theme, density = current()
    new_density = st.radio("Spacing", DENSITIES, index=DENSITIES.index(density), horizontal=True, key="display_density")
    new_menu = st.radio("Menu", MENUS, index=1 if side_menu() else 0, horizontal=True, key="display_menu")
    st.caption("Colours follow your Mac (Light or Dark). Streamlit's ⋮ › Settings can force one.")
    if (new_density, new_menu == MENUS[1]) != (density, side_menu()):
        st.query_params["density"] = new_density.lower()
        st.query_params["menu"] = "side" if new_menu == MENUS[1] else "top"
        st.rerun()