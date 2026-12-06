"""Champagne and bronze accents scoped to deal and project work."""

PROJECT_CSS = """
<style>
:root {
  --project-bronze: #70511D;
  --project-bronze-hover: #5B4116;
  --project-champagne: #F8F0DD;
  --project-champagne-selected: #EEDDB6;
  --project-border: #A98646;
  --project-ivory: #FFFCF3;
}
.st-key-suite_deal_view [role="radio"] {
  background: var(--project-champagne);
  color: var(--broker-forest);
  border: 1px solid var(--project-border);
  min-height: 44px;
}
.st-key-suite_deal_view [role="radio"]:is(:hover, [aria-checked="true"]) {
  background: var(--project-champagne-selected);
}
.st-key-suite_deal_view [role="radio"][aria-checked="true"] {
  box-shadow: inset 0 -3px var(--project-border);
  font-weight: 700;
}
.st-key-project_workspace button:is([kind="primary"], [kind="primaryFormSubmit"]):enabled,
.st-key-project_prospect_editor button[kind="primaryFormSubmit"]:enabled,
.st-key-deals-new label:has([role="switch"]) {
  background: var(--project-bronze);
  border: 1.5px solid var(--project-bronze);
  color: var(--project-ivory);
}
.st-key-project_workspace button:is([kind="primary"], [kind="primaryFormSubmit"]):enabled:hover,
.st-key-project_prospect_editor button[kind="primaryFormSubmit"]:enabled:hover,
.st-key-deals-new label:has([role="switch"]):hover {
  background: var(--project-bronze-hover);
  border-color: var(--project-bronze-hover);
}
.st-key-project_workspace button:is([kind="secondary"], [kind="secondaryFormSubmit"]):enabled,
.st-key-project_workspace [data-testid="stLinkButton"] a,
.st-key-project_workspace [class*="st-key-deal-task-"] label:has([role="switch"]),
.st-key-project_workspace [class*="st-key-deal-call-"] label:has([role="switch"]) {
  background: var(--project-champagne);
  border: 1.5px solid var(--project-border);
  color: var(--broker-forest);
}
.st-key-project_workspace button:is([kind="secondary"], [kind="secondaryFormSubmit"]):enabled:hover,
.st-key-project_workspace [data-testid="stLinkButton"] a:hover,
.st-key-project_workspace [class*="st-key-deal-task-"] label:has([role="switch"]):hover,
.st-key-project_workspace [class*="st-key-deal-call-"] label:has([role="switch"]):hover {
  background: var(--project-champagne-selected);
}
.st-key-project_workspace label:has([role="switch"]) {
  width: fit-content;
  min-height: 44px;
  padding: .5rem .75rem;
  border-radius: 9px;
}
.st-key-project_workspace label:has([role="switch"]:focus-visible) {
  outline: 3px solid var(--project-border);
  outline-offset: 3px;
}
.st-key-deals-new label [data-testid="stWidgetLabel"] p {
  color: var(--project-ivory);
}
.broker-deal-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: .5rem .75rem;
  color: #53635D;
  font-size: .87rem;
}
.broker-stage {
  background: var(--project-champagne);
  border: 1px solid var(--project-border);
  border-radius: 999px;
  color: var(--project-bronze-hover);
  font-weight: 700;
  padding: .2rem .65rem;
}
.broker-stage[data-stage="Under contract"], .broker-stage[data-stage="Closing"] {
  background: var(--project-champagne-selected);
}
.broker-stage[data-stage="Closed"] {
  background: #EAF0EB;
  border-color: #829589;
  color: var(--broker-forest);
}
.broker-stage:is([data-stage="On hold"], [data-stage="Lost"]) {
  background: #F0EEEA;
  border-color: #B4BDB7;
  color: #46534E;
}
</style>
"""
