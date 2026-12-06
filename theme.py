"""The look of the whole app (BLUEPRINT_V3.md section 8): colour tokens, status colours, one short stylesheet.

Streamlit's own theme (.streamlit/config.toml, light and dark blocks) colours every native widget. This file adds the few things
Streamlit cannot do by itself: the top bar, status pills, phone numbers, the desk's small pieces. Everything reads CSS variables,
so the same sheet works in both modes. Presentation only: nothing here touches saved data.
"""
import re

TOKENS = {  # name: (light, dark)
    "bg": ("#F4F6F5", "#0E1513"), "card": ("#FFFFFF", "#16201D"), "raised": ("#FAFBFA", "#1D2925"), "line": ("#E2E7E5", "#283632"),
    "ink": ("#14201D", "#ECF2F0"), "text": ("#34413D", "#C5D0CC"), "muted": ("#5F6B67", "#8D9A96"),
    "primary": ("#0E7C6B", "#34C3AE"), "on-primary": ("#FFFFFF", "#04241F"), "primary-hover": ("#0A6457", "#4FD3BF"),
    "sun": ("#FDEFD3", "#3A2E0A"), "sun-text": ("#5C3D00", "#F7D27A"), "select": ("#E6F4F1", "#1D2925"),
}

# status: (dot / Sheet cell, pill light bg, pill light text, pill dark bg, pill dark text)   (section 8.2)
STATUS = {
    "Cold call": ("#557089", "#E6ECF1", "#2D3E4D", "#232E38", "#B8C8D6"),
    "Gold contact": ("#E0A100", "#FFF3CC", "#5C3D00", "#3A2E0A", "#F7D27A"),
    "Contact soon": ("#7CB342", "#EEF7E1", "#33521A", "#24331A", "#BCE08F"),
    "Might be institutional": ("#D4C200", "#FFFBD1", "#574F00", "#33300C", "#EDE27A"),
    "Check database": ("#E57373", "#FCEDED", "#7A2E2E", "#3A1E1E", "#F2B8B8"),
    "Wrong number": ("#D93025", "#FDE7E5", "#7A1A12", "#3A1714", "#F6A49B"),
    "Don't call again": ("#7E3FB0", "#F1E6F8", "#4A1D6B", "#2C1B38", "#D3B0EE"),
}
BANDS = {"High": ("#FDE7D3", "#7A3A00", "#3A2410", "#F5C28F"), "Medium": ("#FFF3CC", "#5C3D00", "#3A2E0A", "#F7D27A"),
         "Low": ("#E8ECEB", "#34413D", "#222E2A", "#C5D0CC")}


def slug(text):
    return re.sub(r"[^a-z]+", "-", (text or "none").lower()).strip("-")


def mode():
    """'light' or 'dark', from the browser (Streamlit lags one rerun after a switch). Light when unknown."""
    import streamlit as st
    try:
        return "dark" if st.context.theme.type == "dark" else "light"
    except Exception:
        return "light"


def token(name, which=None):
    return TOKENS[name][1 if (which or mode()) == "dark" else 0]


def _vars(i):
    out = [f"--{k}:{v[i]}" for k, v in TOKENS.items()]
    for status, v in STATUS.items():
        out += [f"--sp-{slug(status)}-bg:{v[1 + 2 * i]}", f"--sp-{slug(status)}-fg:{v[2 + 2 * i]}"]
    for band, v in BANDS.items():
        out += [f"--band-{band.lower()}-bg:{v[2 * i]}", f"--band-{band.lower()}-fg:{v[2 * i + 1]}"]
    return ";".join(out)


STATIC = """
.stApp{background:var(--bg);color:var(--text)}
.stApp h1,.stApp h2,.stApp h3,.stApp h4{color:var(--ink)}
.stApp a{color:var(--primary)}
.stApp [data-testid="stCaptionContainer"],.stApp [data-testid="stCaptionContainer"] *{color:var(--muted)}
.stApp .block-container{padding-top:2.4rem;max-width:1500px}
.stApp button[kind="primary"],.stApp button[kind="primaryFormSubmit"]{background:var(--primary);border-color:var(--primary);color:var(--on-primary)}
.stApp button[kind="primary"] *,.stApp button[kind="primaryFormSubmit"] *{color:var(--on-primary)}
.stApp button[kind="primary"]:hover,.stApp button[kind="primaryFormSubmit"]:hover{background:var(--primary-hover);border-color:var(--primary-hover)}
.stApp button[kind="secondary"],.stApp button[kind="secondaryFormSubmit"]{background:transparent;border:1px solid var(--line);color:var(--text)}
.stApp button[kind="secondary"] *,.stApp button[kind="secondaryFormSubmit"] *{color:var(--text)}
.stApp button[kind="tertiary"],.stApp button[kind="tertiary"] *{color:var(--primary)}
.stApp [data-testid="stMultiSelect"] [role="group"] *{color:var(--on-primary)!important;fill:var(--on-primary)}
.stApp [data-testid="stForm"]{border-color:var(--line)}
.stApp [data-testid="stButtonGroup"]:not(.st-key-topnav [data-testid="stButtonGroup"]) button[aria-checked="true"]{background:var(--select);border-color:var(--primary)}
.stApp [data-testid="stButtonGroup"]:not(.st-key-topnav [data-testid="stButtonGroup"]) button[aria-checked="true"] *{color:var(--primary-hover)}
.stApp [data-testid="stFileUploader"] small,.stApp [data-testid="stFileUploader"] small *,.stApp [data-testid="stFileUploaderDropzoneInstructions"] *,.stApp .react-aria-DateField span{color:var(--muted);opacity:1}
.stApp [data-testid="stMetricDelta"]:has([data-testid="stMetricDeltaIcon-Up"]),.stApp [data-testid="stMetricDelta"]:has([data-testid="stMetricDeltaIcon-Up"]) *{background:var(--sp-lead-bg);color:var(--sp-lead-fg)}
.stApp [data-testid="stMetricDelta"]:has([data-testid="stMetricDeltaIcon-Down"]),.stApp [data-testid="stMetricDelta"]:has([data-testid="stMetricDeltaIcon-Down"]) *{background:var(--sp-wrong-number-bg);color:var(--sp-wrong-number-fg)}
.stApp [data-testid="stExpander"]{border:1px solid var(--line);border-radius:12px;background:var(--card)}
.stApp [data-testid="stExpander"] summary{color:var(--ink)}
.stApp [data-testid="stMetric"]{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:.6rem .8rem}
.stApp [data-testid="stMetricLabel"] *{color:var(--muted)}
.stApp [data-testid="stMetricValue"] *{color:var(--ink)}
.st-key-topbar{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:.35rem .8rem;margin-bottom:.8rem}
.st-key-topbar [data-testid="stHorizontalBlock"]{align-items:center;gap:.5rem}
.tb-brand{display:flex;align-items:center;gap:.5rem;font-weight:650;color:var(--ink);white-space:nowrap}
.tb-mark{width:22px;height:22px;border-radius:7px;background:var(--primary);display:inline-block}
.st-key-topnav [data-testid="stButtonGroup"]{gap:.25rem;flex-wrap:nowrap}
.st-key-topnav button{background:transparent!important;border:0!important;border-bottom:2px solid transparent!important;border-radius:0!important;box-shadow:none!important}
.st-key-topnav button p,.st-key-topnav button span{color:var(--text)!important;font-weight:600}
.st-key-topnav button[aria-checked="true"]{border-bottom-color:var(--primary)!important}
.st-key-topnav button[aria-checked="true"] p,.st-key-topnav button[aria-checked="true"] span{color:var(--primary)!important}
.st-key-topmenu [data-testid="stPopover"] button{min-width:44px}
.st-key-topmenu [data-testid="stIconMaterial"],.st-key-desk3_note [data-testid="stIconMaterial"],.st-key-desk3_saved [data-testid="stIconMaterial"]{display:none}
.st-key-desk3 .d3-pill,.st-key-deals3 .d3-pill{display:inline-block;padding:3px 10px;border-radius:999px;font-size:.85rem;font-weight:700;white-space:nowrap;background:var(--raised);color:var(--text)}
.st-key-desk3 .d3-name,.st-key-deals3 .d3-name{font-size:1.25rem;font-weight:650;margin-right:.5rem;color:var(--ink)}
.st-key-desk3 .d3-muted,.st-key-deals3 .d3-muted{color:var(--muted);font-size:.9rem}
.st-key-desk3 .d3-progress{color:var(--muted);font-size:.9rem;margin:.1rem 0 .6rem}
.st-key-desk3 .d3-phone{color:var(--ink);font:600 1.4rem ui-monospace,Menlo,Consolas,monospace;cursor:pointer;display:inline-block;padding:2px 6px;border-radius:8px}
.st-key-desk3 .d3-phone:hover{background:var(--select)}
.st-key-desk3 .d3-wrong{text-decoration:line-through;color:var(--muted);font:1.2rem ui-monospace,Menlo,Consolas,monospace}

.st-key-desk3 .d3-band{display:inline-block;padding:2px 9px;border-radius:8px;font-weight:700;font-size:.85rem}
.st-key-desk3 .d3-flag{display:inline-block;color:var(--muted);border:1px solid var(--line);border-radius:6px;padding:0 6px;font-size:.8rem;margin-right:4px}
.st-key-desk3 .d3-key{display:flex;flex-wrap:wrap;gap:.2rem .9rem;color:var(--muted);font-size:.82rem;margin:-.3rem 0 .6rem}
.st-key-desk3 .d3-key span{white-space:nowrap;cursor:help}
.st-key-desk3 .d3-key i,.d3-help i.d3-sw{display:inline-block;width:.75rem;height:.75rem;border-radius:3px;margin-right:.3rem;vertical-align:-1px}
.st-key-desk3 .d3-first{background:var(--sun);color:var(--sun-text);border-radius:10px;padding:.4rem .8rem;margin:.2rem 0 .5rem;font-size:.9rem}
.st-key-desk3 .d3-back{display:none;margin:.2rem 0 .4rem}
.st-key-desk3_saved{background:var(--select);border-radius:10px;padding:.2rem .6rem;margin:.3rem 0}
.st-key-desk3_saved .d3-savedtext{color:var(--ink);font-size:.92rem;line-height:1.35;padding:.25rem 0}
.st-key-desk3_saved [data-testid="stHorizontalBlock"]{gap:.3rem;flex-wrap:nowrap!important;align-items:center}
.st-key-desk3_saved [data-testid="stColumn"]{width:auto!important;flex:0 0 auto!important;min-width:0!important}
.st-key-desk3_saved [data-testid="stColumn"]:first-child{flex:1 1 0!important}
.st-key-desk3_saved button{min-height:32px;padding:0 .4rem;border:0;background:transparent}
.st-key-desk3_saved button,.st-key-desk3_saved button *{color:var(--primary)!important;font-weight:600}
.st-key-desk3_head [data-testid="stHorizontalBlock"]{flex-wrap:nowrap!important;align-items:center;gap:.5rem}
.st-key-desk3_head [data-testid="stColumn"]:first-child{flex:1 1 auto!important;width:auto!important;min-width:0!important}
.st-key-desk3_head [data-testid="stColumn"]:last-child{flex:0 0 10rem!important;width:10rem!important;min-width:0!important}
.st-key-desk3_note [data-testid="stHorizontalBlock"]{flex-wrap:nowrap!important;gap:.4rem;align-items:flex-start}
.st-key-desk3_note [data-testid="stColumn"]:first-child{flex:1 1 auto!important;width:auto!important;min-width:0!important}
.st-key-desk3_note [data-testid="stColumn"]:last-child{flex:0 0 2.8rem!important;width:2.8rem!important;min-width:0!important}.broker-login-quote,.broker-welcome-quote{background:var(--card);border:1px solid var(--line);border-left:4px solid var(--primary);border-radius:12px;padding:.9rem 1.2rem;margin:.6rem 0}
.broker-login-quote p,.broker-welcome-quote p,.broker-login-quote blockquote,.broker-welcome-quote blockquote{color:var(--ink);font-style:italic;margin:0 0 .4rem;padding:0;border:0}
.broker-login-quote a,.broker-welcome-quote a{color:var(--primary);font-weight:600}
.broker-welcome-dialog{border:1px solid var(--line);border-radius:12px;background:var(--card);color:var(--text);padding:1.4rem;width:min(32rem,calc(100% - 2rem))}
.broker-welcome-dialog::backdrop{background:rgba(0,0,0,.55)}
.broker-welcome-dialog h2{color:var(--ink);margin:0 0 .4rem}
.broker-welcome-dialog a{color:var(--primary)}
.broker-welcome-dialog button{margin-top:1rem;width:100%;min-height:44px;border-radius:8px;border:0;background:var(--primary);color:var(--on-primary);font-weight:650;cursor:pointer}
.desk-label{color:var(--muted);font-size:.8rem;font-weight:700;letter-spacing:.04em;margin:.8rem 0 .2rem}
.desk-win{background:var(--select);color:var(--ink);border-radius:10px;padding:.4rem .7rem;margin:.2rem 0}
.st-key-desk3 table.d3-help,.d3-help{border-collapse:collapse;width:100%}
.d3-help th,.d3-help td{border-bottom:1px solid var(--line);padding:.25rem .5rem;text-align:left;color:var(--text);vertical-align:top}
.d3-help th{color:var(--ink)}
@media (max-width:900px){
.tb-name{display:none}
.st-key-topbar [data-testid="stHorizontalBlock"]{flex-wrap:nowrap!important}
.st-key-topbar [data-testid="stColumn"]{min-width:0!important;width:auto!important}
.st-key-topbar [data-testid="stColumn"]:nth-child(2){flex:1 1 auto!important}
.st-key-topbar [data-testid="stColumn"]:nth-child(1),.st-key-topbar [data-testid="stColumn"]:nth-child(3){flex:0 0 auto!important}
.st-key-desk3 .st-key-desk3_bar [data-testid="stHorizontalBlock"]{flex-direction:row!important;flex-wrap:wrap!important;gap:.4rem!important}
.st-key-desk3 .st-key-desk3_bar [data-testid="stColumn"]{flex:1 1 auto!important;width:auto!important;min-width:70px!important}
.st-key-desk3 .st-key-desk3_bar [data-testid="stColumn"]:first-child{flex:1 1 100%!important}
}
@media (max-width:640px){
.tb-name{display:none}
.stApp .block-container{padding-left:.7rem;padding-right:.7rem}
.st-key-topbar [data-testid="stHorizontalBlock"]{flex-wrap:nowrap!important;flex-direction:row!important;gap:.2rem}
.st-key-topbar [data-testid="stColumn"]{min-width:0!important}
.st-key-topnav button{padding:0 .35rem!important}
.st-key-topnav button p{font-size:.85rem}
.st-key-desk3_cols_open [data-testid="stHorizontalBlock"]:not([data-testid="stColumn"] *)>[data-testid="stColumn"]:nth-child(2){order:-1}
.st-key-desk3 .d3-phone{font-size:1.5rem;padding:8px 6px}
.st-key-desk3 .d3-back{display:block}
}
"""


def status_classes():
    return "".join(f".sp-{slug(s)}{{background:var(--sp-{slug(s)}-bg)!important;color:var(--sp-{slug(s)}-fg)!important}}" for s in STATUS)


def band_classes():
    return "".join(f".bd-{b.lower()}{{background:var(--band-{b.lower()}-bg)!important;color:var(--band-{b.lower()}-fg)!important}}" for b in BANDS)


def css(which=None):
    """The one stylesheet, injected once per page. Both modes are in it; the dark block wins when the mode is dark."""
    which = which or mode()
    return f"<style>:root{{{_vars(1 if which == 'dark' else 0)}}}{status_classes()}{band_classes()}{STATIC}</style>"
