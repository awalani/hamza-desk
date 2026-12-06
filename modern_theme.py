"""Presentation only: one modern look laid over the older executive / project / workspace styles.

Loaded last so it wins. It changes colours, type, spacing, menus and hover states, never behaviour.
System fonts only (no font download), so nothing is fetched from outside.
"""

MODERN_CSS = """
<style>
:root {
  --m-bg:#F4F6F8; --m-card:#FFFFFF; --m-ink:#0F172A; --m-text:#334155; --m-mute:#475569; --m-line:#E2E8F0; --m-line2:#CBD5E1;
  --m-accent:#0F766E; --m-accent-d:#0B5C56; --m-accent-l:#E6F4F1; --m-warm:#FFF4E5; --m-warm-ink:#9A5B00;
  --m-radius:12px; --m-shadow:0 1px 2px rgba(15,23,42,.05), 0 1px 3px rgba(15,23,42,.04);
  --m-shadow-h:0 4px 14px rgba(15,23,42,.09);
  --m-font:ui-sans-serif,-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;
  /* the older screens (Dashboard, Deals, Tasks) read these names; point them at the new palette */
  --suite-brown:#0F172A; --suite-brown-hover:#1E293B; --suite-gold:#0F766E; --suite-tab-edge:#0F766E; --suite-active-green:#0F766E;
  --suite-champagne:#E6F4F1; --suite-ivory:#FFFFFF;
  --project-bronze:#0F766E; --project-bronze-hover:#0B5C56; --project-champagne:#FFFFFF; --project-champagne-selected:#E6F4F1;
  --project-border:#0F766E; --project-ivory:#FFFFFF;
  --broker-forest:#0F172A; --broker-emerald:#0F766E; --broker-gold:#0F766E; --broker-ivory:#F4F6F8; --broker-ink:#0F172A; --broker-line:#CBD5E1;
}
.stApp .st-key-broker_dashboard [data-testid="stMetric"] {border:1px solid var(--m-line); border-top:3px solid var(--m-accent); background:var(--m-card);
  border-radius:var(--m-radius); box-shadow:var(--m-shadow);}
.stApp .st-key-broker_dashboard [data-testid="stMetricValue"] {color:var(--m-ink);}
.stApp .st-key-broker_dashboard h2, .stApp .st-key-broker_dashboard h3 {color:var(--m-ink) !important;}
.stApp .st-key-dashboard-period button[role="radio"] {border:1px solid var(--m-line2) !important; border-radius:9px !important; background:#fff !important; min-height:38px !important;}
.stApp .st-key-dashboard-period button[role="radio"][aria-checked="true"] {background:var(--m-accent) !important; border-color:var(--m-accent) !important; color:#fff !important;}
.stApp .st-key-dashboard-period button[role="radio"][aria-checked="true"] p {color:#fff !important;}
.stApp .st-key-dashboard-period [role="radiogroup"] {background:transparent !important; border:0 !important; display:flex !important; gap:.35rem !important; flex-wrap:wrap;}
.stApp [data-testid="stArrowVegaLiteChart"], .stApp .stVegaLiteChart {background:var(--m-card); border-radius:var(--m-radius);}
.stApp .vega-embed, .stApp [data-testid="stVegaLiteChart"] {background:transparent !important;}
/* ---- page, width, type ---- */
.stApp, [data-testid="stAppViewContainer"], [data-testid="stHeader"] {background:var(--m-bg) !important; color:var(--m-text);
  font-family:var(--m-font) !important; -webkit-font-smoothing:antialiased;}
[data-testid="stHeader"] {background:transparent !important;}
.stApp .block-container {max-width:1240px; padding:1.4rem 2rem 3rem;}
.stApp p, .stApp li, .stApp label, .stApp input, .stApp textarea, .stApp button, .stApp summary {font-family:var(--m-font);}
.stApp [data-testid="stHeadingWithActionElements"] h1, .stApp h1 {font-family:var(--m-font) !important; color:var(--m-ink);
  font-size:1.6rem; font-weight:700; letter-spacing:-.02em; line-height:1.2; padding:.1rem 0 .2rem !important;}
.stApp [data-testid="stHeadingWithActionElements"] h1::before {width:34px; height:34px; border-radius:10px; margin-right:.6rem;
  background-color:var(--m-accent) !important; vertical-align:-.2em;}
.stApp h2, .stApp h3 {font-family:var(--m-font); color:var(--m-ink); font-weight:650; letter-spacing:-.015em;}
.stApp h2 {font-size:1.45rem;} .stApp h3 {font-size:1.15rem;}
.stApp [data-testid="stCaptionContainer"], .stApp [data-testid="stCaptionContainer"] * {opacity:1 !important;}
.stApp [data-testid="stCaptionContainer"] p {color:var(--m-mute) !important; font-size:.9rem;}
.stApp .st-key-calling_desk {--desk-mute:var(--m-mute);}
.stApp .st-key-calling_desk .desk-sub, .stApp .st-key-calling_desk .desk-label {color:var(--m-mute); opacity:1;}
.stApp [data-testid="stWidgetLabel"] p {color:var(--m-text); font-weight:600; font-size:.88rem;}

/* ---- main menu: light underline tabs, sized to their labels ---- */
.stApp .st-key-suite_page [role="radiogroup"], .stApp [role="radiogroup"][aria-label="Prospect actions"],
.stApp .st-key-station_leads [role="tablist"], .stApp [role="tablist"] {
  display:flex !important; flex-wrap:wrap; width:100% !important; gap:.25rem !important; padding:0 !important;
  background:transparent !important; border:0 !important; border-bottom:1px solid var(--m-line) !important; border-radius:0 !important;
  margin:.2rem 0 1rem !important;}
.stApp .st-key-suite_page button[role="radio"], .stApp [aria-label="Prospect actions"] button[role="radio"],
.stApp .st-key-station_leads [role="tab"], .stApp [role="tab"] {
  flex:0 0 auto !important; width:auto !important; height:44px !important; min-height:44px !important; padding:0 1.1rem !important;
  background:transparent !important; border:0 !important; border-bottom:2px solid transparent !important; border-radius:8px 8px 0 0 !important;
  color:var(--m-mute) !important; box-shadow:none !important; transition:background .15s, color .15s, border-color .15s;}
.stApp .st-key-suite_page button[role="radio"] p, .stApp [aria-label="Prospect actions"] button[role="radio"] p,
.stApp .st-key-station_leads [role="tab"] p, .stApp [role="tab"] p {color:inherit !important; font-size:.95rem !important; font-weight:600 !important;
  white-space:nowrap !important;}
.stApp .st-key-suite_page button[role="radio"]:hover, .stApp [aria-label="Prospect actions"] button[role="radio"]:hover,
.stApp .st-key-station_leads [role="tab"]:hover, .stApp [role="tab"]:hover {background:#E9EEF3 !important; color:var(--m-ink) !important;}
.stApp .st-key-suite_page button[role="radio"][aria-checked="true"], .stApp [aria-label="Prospect actions"] button[role="radio"][aria-checked="true"],
.stApp .st-key-station_leads [role="tab"][aria-selected="true"], .stApp [role="tab"][aria-selected="true"] {
  background:transparent !important; color:var(--m-accent) !important; border-bottom:2px solid var(--m-accent) !important; box-shadow:none !important;}
.stApp [data-baseweb="tab-highlight"] {display:none !important;} .stApp [data-baseweb="tab-border"] {display:none !important;}

/* ---- second menu (More): quiet pills ---- */
.stApp .st-key-suite_more [role="radiogroup"] {border-bottom:0 !important; margin:-.4rem 0 1rem !important; gap:.4rem !important;}
.stApp .st-key-suite_more button[role="radio"] {height:34px !important; min-height:34px !important; padding:0 .95rem !important;
  background:var(--m-card) !important; border:1px solid var(--m-line2) !important; border-radius:999px !important; color:var(--m-text) !important;}
.stApp .st-key-suite_more button[role="radio"] p {font-size:.88rem !important;}
.stApp .st-key-suite_more button[role="radio"]:hover {border-color:var(--m-accent) !important; background:var(--m-accent-l) !important; color:var(--m-accent) !important;}
.stApp .st-key-suite_more button[role="radio"][aria-checked="true"] {background:var(--m-accent) !important; border-color:var(--m-accent) !important; color:#fff !important;}

/* ---- the "Today" button beside the title ---- */
.stApp .st-key-suite_today_entry button[kind] {background:var(--m-warm) !important; border:1px solid #F5D9A8 !important; color:var(--m-warm-ink) !important;
  border-radius:999px !important; font-weight:650 !important; min-height:38px !important; transition:box-shadow .15s, transform .15s;}
.stApp .st-key-suite_today_entry button[kind]:hover {box-shadow:var(--m-shadow-h); transform:translateY(-1px); background:#FFEBCC !important; color:var(--m-warm-ink) !important;}
.stApp .st-key-suite_today_entry button[kind] p {color:inherit !important;}

/* ---- buttons ---- */
.stApp button[kind="primary"], .stApp [data-testid="stFormSubmitButton"] button {background:var(--m-accent) !important; border:1px solid var(--m-accent) !important;
  color:#fff !important; border-radius:10px !important; min-height:42px; font-weight:650; box-shadow:var(--m-shadow);
  transition:background .15s, box-shadow .15s, transform .15s;}
.stApp button[kind="primary"]:hover, .stApp [data-testid="stFormSubmitButton"] button:hover {background:var(--m-accent-d) !important; border-color:var(--m-accent-d) !important;
  box-shadow:var(--m-shadow-h); transform:translateY(-1px);}
.stApp button[kind="secondary"], .stApp [data-testid="stDownloadButton"] button, .stApp [data-testid="stLinkButton"] a {background:var(--m-card) !important;
  color:var(--m-ink) !important; border:1px solid var(--m-line2) !important; border-radius:10px !important; min-height:42px; font-weight:600;
  transition:border-color .15s, background .15s, box-shadow .15s, transform .15s;}
.stApp button[kind="secondary"]:hover, .stApp [data-testid="stDownloadButton"] button:hover, .stApp [data-testid="stLinkButton"] a:hover {
  background:var(--m-accent-l) !important; border-color:var(--m-accent) !important; color:var(--m-accent-d) !important; box-shadow:var(--m-shadow); transform:translateY(-1px);}
.stApp button:disabled {background:#EEF1F4 !important; color:#94A3B8 !important; border-color:var(--m-line) !important; box-shadow:none !important; transform:none !important;}
.stApp button:focus-visible, .stApp a:focus-visible, .stApp [role="tab"]:focus-visible {outline:3px solid #99D5CF !important; outline-offset:2px;}

/* ---- inputs ---- */
.stApp [data-testid="stTextInput"] [data-baseweb="input"], .stApp [data-testid="stTextInputRootElement"], .stApp [data-testid="stNumberInput"] [data-baseweb="input"],
.stApp [data-testid="stTextArea"] textarea, .stApp [data-testid="stSelectbox"] [data-baseweb="select"] > div, .stApp [data-testid="stMultiSelect"] [data-baseweb="select"] > div,
.stApp [data-testid="stSelectbox"] [role="group"], .stApp [data-testid="stMultiSelect"] [role="group"], .stApp [data-testid="stDateInput"] [data-baseweb="input"] {
  background:#fff !important; border:1px solid var(--m-line2) !important; border-radius:10px !important; box-shadow:none !important; transition:border-color .15s, box-shadow .15s;}
.stApp [data-testid="stTextInput"] input, .stApp [data-testid="stNumberInput"] input {min-height:42px !important; font-size:.95rem;}
.stApp [data-testid="stTextInput"] [data-baseweb="input"]:focus-within, .stApp [data-testid="stTextInputRootElement"]:focus-within,
.stApp [data-testid="stNumberInput"] [data-baseweb="input"]:focus-within, .stApp [data-testid="stTextArea"] textarea:focus,
.stApp [data-testid="stSelectbox"] [role="group"]:focus-within, .stApp [data-testid="stMultiSelect"] [role="group"]:focus-within {
  border-color:var(--m-accent) !important; box-shadow:0 0 0 3px rgba(15,118,110,.16) !important;}

/* ---- cards, forms, expanders, tables ---- */
.stApp [data-testid="stForm"] {background:var(--m-card); border:1px solid var(--m-line); border-top:1px solid var(--m-line); border-radius:var(--m-radius);
  padding:22px; box-shadow:var(--m-shadow);}
.stApp [data-testid="stExpander"] details {background:var(--m-card); border:1px solid var(--m-line); border-radius:var(--m-radius); box-shadow:var(--m-shadow);
  transition:box-shadow .15s, border-color .15s;}
.stApp [data-testid="stExpander"] details:hover {box-shadow:var(--m-shadow-h); border-color:var(--m-line2);}
.stApp [data-testid="stExpander"] summary {color:var(--m-ink); font-weight:600;}
.stApp [data-testid="stExpander"] summary:hover {background:var(--m-accent-l); border-radius:var(--m-radius);}
.stApp [data-testid="stVerticalBlockBorderWrapper"] {border-radius:var(--m-radius);}
.stApp [data-testid="stVerticalBlockBorderWrapper"]:has(> div > [data-testid="stVerticalBlock"]) {border-color:var(--m-line) !important; background:var(--m-card);
  box-shadow:var(--m-shadow); transition:box-shadow .15s, border-color .15s;}
.stApp [data-testid="stVerticalBlockBorderWrapper"]:has(> div > [data-testid="stVerticalBlock"]):hover {box-shadow:var(--m-shadow-h); border-color:var(--m-line2) !important;}
.stApp [data-testid="stDataFrame"] {border:1px solid var(--m-line); border-radius:var(--m-radius); overflow:hidden; box-shadow:var(--m-shadow);}
.stApp [data-testid="stElementToolbarButtonContainer"] {background:#fff !important; border:1px solid var(--m-line); box-shadow:var(--m-shadow) !important;}
.stApp [data-testid="stElementToolbar"] {background:transparent !important; border:1px solid var(--m-line) !important; border-radius:10px !important; box-shadow:var(--m-shadow) !important;}
.stApp [data-testid="stElementToolbar"] button, .stApp [data-testid="stElementToolbar"] svg {color:var(--m-text) !important; fill:currentColor;}
.stApp [data-testid="stMetric"] {background:transparent;}
.stApp [data-testid="stMetricLabel"] p {color:var(--m-mute); font-size:.78rem; font-weight:650; letter-spacing:.03em; text-transform:uppercase;}
.stApp [data-testid="stMetricValue"] {color:var(--m-ink); font-weight:650; font-size:1.6rem;}
.stApp [role="dialog"] {background:#fff; border:1px solid var(--m-line); border-top:1px solid var(--m-line); border-radius:16px; box-shadow:0 20px 50px rgba(15,23,42,.18);}
.stApp [data-testid="stAlert"] {border-radius:var(--m-radius);}

/* ---- sign-in and welcome ---- */
.stApp .broker-login-quote p, .stApp .broker-welcome-quote p {font-family:var(--m-font) !important; font-style:normal !important; font-weight:500;}
.stApp .broker-welcome-dialog h2 {font-family:var(--m-font) !important; color:var(--m-ink); letter-spacing:-.02em;}
.stApp .broker-login-quote, .stApp .broker-welcome-quote {background:linear-gradient(135deg,#0F3D3A,#0F766E) !important; border-radius:14px !important; border:0 !important;}
.stApp .broker-login-quote a, .stApp .broker-welcome-quote a {color:#CFF5EF !important;}

/* ---- small screens ---- */
@media (max-width:760px) {
  .stApp .block-container {padding:1rem 1rem 2.5rem;}
  .stApp h1, .stApp [data-testid="stHeadingWithActionElements"] h1 {font-size:1.3rem !important;}
  .stApp [data-testid="stHeadingWithActionElements"] h1::before {width:28px; height:28px; margin-right:.45rem;}
  .stApp .st-key-suite_page [role="radiogroup"], .stApp [role="tablist"] {flex-wrap:nowrap; overflow-x:auto; scrollbar-width:none;}
  .stApp .st-key-suite_page button[role="radio"], .stApp [role="tab"] {padding:0 .8rem !important;}
  .stApp .st-key-suite_more [role="radiogroup"] {flex-wrap:wrap; overflow:visible;}
}
</style>
"""
