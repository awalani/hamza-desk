"""Shared navigation and dashboard presentation."""

WORKSPACE_CSS = """
<style>
:root {
  --suite-brown: #462E23;
  --suite-brown-hover: #5B3C2D;
  --suite-gold: #B79252;
  --suite-tab-edge: #3E8666;
  --suite-active-green: #226848;
  --suite-champagne: #F0E0BF;
  --suite-ivory: #FFFAEE;
}
.block-container:has(.st-key-suite_page) {padding-top: 1.35rem;}
:is(.st-key-suite_page [role="radiogroup"], [role="radiogroup"][aria-label="Prospect actions"]) {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  width: 100%;
  gap: .375rem;
  padding: .375rem;
  background: var(--suite-brown);
  border-radius: 12px;
}
.st-key-suite_page [role="radiogroup"],
[role="radiogroup"][aria-label="Prospect actions"],
.st-key-station_leads [role="tablist"] {
  border: 2px solid var(--suite-tab-edge);
}
:is(.st-key-suite_page, [aria-label="Prospect actions"]) button[role="radio"],
.st-key-station_leads [role="tab"] {
  display: flex;
  justify-content: center;
  align-items: center;
  width: 100%;
  height: 52px;
  min-height: 52px;
  min-width: 0;
  margin: 0;
  padding: .3rem .55rem;
  border: 1px solid #876848;
  border-radius: 7px;
  background: var(--suite-brown);
  color: var(--suite-ivory);
  text-align: center;
  box-shadow: none;
}
:is(.st-key-suite_page, [aria-label="Prospect actions"]) button[role="radio"]:hover,
.st-key-station_leads [role="tab"]:hover {
  background: var(--suite-brown-hover);
  color: var(--suite-ivory);
}
:is(.st-key-suite_page [role="radiogroup"], [role="radiogroup"][aria-label="Prospect actions"]) button[role="radio"][aria-checked="true"],
.st-key-station_leads [role="tab"][aria-selected="true"],
.st-key-station_leads [role="tab"][aria-selected="true"]:hover {
  background: var(--suite-champagne);
  color: var(--suite-brown);
  border-color: var(--suite-gold);
  box-shadow: inset 0 -3px var(--suite-active-green);
}
:is(.st-key-suite_page [role="radiogroup"], [role="radiogroup"][aria-label="Prospect actions"]) button[role="radio"][aria-checked="true"] p {
  color: var(--suite-brown);
}
:is(.st-key-suite_page, [aria-label="Prospect actions"]) button[role="radio"] p,
.st-key-station_leads [role="tab"] p {
  color: inherit;
  font-size: 1rem;
  font-weight: 750;
  line-height: 1.15;
  white-space: normal;
}
.st-key-station_leads [role="tablist"] {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  background: var(--suite-brown);
}
.st-key-station_leads [data-baseweb="tab-highlight"] {display: none;}
.st-key-broker_research_panel details > summary {
  background: var(--suite-champagne);
  border-left: 3px solid var(--suite-active-green);
  border-radius: 8px;
  color: var(--suite-brown);
  font-weight: 700;
}
.st-key-broker_research_panel details > summary:hover {background: #F7EBD0;}
.st-key-find_prospects_action button[kind="primary"]:enabled {
  background: var(--suite-brown);
  border-color: var(--suite-gold);
  box-shadow: inset 0 -3px var(--suite-active-green);
  color: var(--suite-ivory);
  font-weight: 750;
  min-width: 10.5rem;
}
.st-key-find_prospects_action button[kind="primary"]:enabled:hover {
  background: var(--suite-brown-hover);
  border-color: var(--suite-gold);
}
.st-key-suite_today_entry button {
  background: var(--suite-ivory);
  border-color: var(--suite-gold);
  color: var(--suite-brown);
  font-weight: 700;
}
.st-key-suite_today_entry button:hover {background: var(--suite-champagne); border-color: var(--suite-gold);}
.st-key-broker_dashboard {gap: .8rem;}
.st-key-broker_dashboard button[kind="primary"] {
  background: var(--suite-brown);
  border-color: var(--suite-brown);
  color: var(--suite-ivory);
}
.st-key-broker_dashboard button[kind="primary"]:hover {background: var(--suite-brown-hover);}
.st-key-dashboard-period [role="radiogroup"] button[role="radio"] {min-height: 40px; font-weight: 700;}
.st-key-dashboard-period [role="radiogroup"] button[role="radio"][aria-checked="true"] {
  background: var(--suite-champagne);
  border-color: var(--suite-gold);
  color: var(--suite-brown);
}
.st-key-broker_dashboard [data-testid="stMetric"] {
  border-color: #CDB994;
  border-top: 3px solid var(--suite-gold);
  background: #FFFDF8;
  border-radius: 12px;
}
.st-key-broker_dashboard [data-testid="stMetricValue"] {color: var(--suite-brown); font-weight: 750;}
.st-key-broker_dashboard [data-testid="stHeadingWithActionElements"] h2,
.st-key-broker_dashboard [data-testid="stHeadingWithActionElements"] h3 {color: var(--suite-brown);}
@media (max-width: 680px) {
  :is(.st-key-suite_page [role="radiogroup"], [role="radiogroup"][aria-label="Prospect actions"]) {grid-template-columns: repeat(3, minmax(0, 1fr));}
  :is(.st-key-suite_page, [aria-label="Prospect actions"]) button[role="radio"] p,
  .st-key-station_leads [role="tab"] p {font-size: .88rem;}
}
@media (max-width: 360px) {
  :is(.st-key-suite_page [role="radiogroup"], [role="radiogroup"][aria-label="Prospect actions"]) {grid-template-columns: repeat(2, minmax(0, 1fr));}
}
</style>
"""
