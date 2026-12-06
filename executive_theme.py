"""Presentation only: executive brokerage colors, type, borders and grid styling."""

APP_CSS = '''<style>
:root {--broker-forest:#153D35; --broker-emerald:#176B52; --broker-ink:#202B29;
  --broker-ivory:#F5F3EE; --broker-line:#B4BDB7; --broker-gold:#C5AA73;}
[data-testid="stAppViewContainer"], [data-testid="stHeader"] {background:#F5F3EE; color:#202B29;}
[data-testid="stAppViewContainer"] {font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;}
.block-container {padding:2.5rem 2.25rem 3rem; max-width:1600px;}
[data-testid="stHeadingWithActionElements"] h1 {font-family:Georgia,"Times New Roman",serif !important; color:#153D35;
  font-weight:600; letter-spacing:-.045em; line-height:1.15; padding-bottom:.7rem !important;}
[data-testid="stHeadingWithActionElements"] h1::before {content:""; display:inline-block; width:36px; height:36px;
  margin-right:.65rem; vertical-align:-.15em; border-radius:9px; background:#153D35 center/24px no-repeat
  url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%23E4D3AE' stroke-width='1.6' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M3 21h18M5 21V8l7-4v17m0-11h7v11M8 11h1m-1 4h1m6-2h1m-1 4h1'/%3E%3C/svg%3E");}
h2,h3 {color:#153D35; font-weight:650; letter-spacing:-.025em;}
[data-testid="stCaptionContainer"] p {color:#53635D; font-size:.87rem; line-height:1.55;}
[data-testid="stWidgetLabel"] p {color:#243F36; font-weight:650; font-size:.9rem;}
[data-testid="stTextInput"] [data-baseweb="input"],
[data-testid="stTextInputRootElement"],
[data-testid="stNumberInput"] [data-baseweb="input"],
[data-testid="stTextArea"] textarea,
[data-testid="stSelectbox"] [data-baseweb="select"] > div,
[data-testid="stMultiSelect"] [data-baseweb="select"] > div,
[data-testid="stSelectbox"] [role="group"],
[data-testid="stMultiSelect"] [role="group"] {
  background:#FFF; color:#202B29; border:1.5px solid #829589; border-radius:9px;
  box-shadow:0 1px 2px #153D3506; transition:border-color .12s,box-shadow .12s;}
[data-testid="stTextInput"] input,[data-testid="stNumberInput"] input {
  min-height:44px !important; color:#202B29; font-size:.95rem;}
[data-testid="stTextInput"] input::placeholder,[data-testid="stTextArea"] textarea::placeholder {color:#63726B; opacity:1;}
[data-testid="stTextInput"] [data-baseweb="input"]:focus-within,
[data-testid="stTextInputRootElement"]:focus-within,
[data-testid="stNumberInput"] [data-baseweb="input"]:focus-within,
[data-testid="stTextArea"] textarea:focus,
[data-testid="stSelectbox"] [role="group"]:focus-within,
[data-testid="stMultiSelect"] [role="group"]:focus-within {
  border-color:#176B52; box-shadow:0 0 0 3px #176B5222;}
button[kind="primary"],[data-testid="stFormSubmitButton"] button {
  background:#176B52; color:#FFF; border:1.5px solid #176B52; border-radius:9px;
  min-height:44px; font-weight:650; box-shadow:0 2px 4px #153D3512;}
button[kind="secondary"],[data-testid="stDownloadButton"] button,[data-testid="stLinkButton"] a {
  background:#FFF; color:#153D35; border:1.5px solid #A5B3AA; border-radius:9px; min-height:44px;}
button[kind="primary"]:hover,[data-testid="stFormSubmitButton"] button:hover {background:#12543F; border-color:#12543F; color:#FFF;}
button[kind="secondary"]:hover,[data-testid="stDownloadButton"] button:hover,[data-testid="stLinkButton"] a:hover {
  background:#EAF0EB; color:#153D35; border-color:#176B52;}
button:focus-visible,a:focus-visible,[role="tab"]:focus-visible {outline:3px solid #9C7836 !important; outline-offset:3px;}
button:disabled {background:#E9ECE7 !important; color:#647269 !important; border-color:#B7C0B8 !important; box-shadow:none !important;}
[role="tablist"] {background:#153D35; border:1px solid #153D35; border-radius:12px; padding:6px; gap:5px; margin-bottom:.5rem;}
[role="tab"],[role="tab"] p {color:#FFF; font-weight:550;}
[role="tab"] {padding:10px 18px; border-radius:8px; min-height:44px; border-bottom:3px solid transparent;}
[role="tab"]:hover {background:#245347;}
[role="tab"][aria-selected="true"] {background:#FFF; border-bottom-color:#C5AA73;}
[role="tab"][aria-selected="true"],[role="tab"][aria-selected="true"] p {color:#153D35; font-weight:700;}
[data-baseweb="tab-highlight"] {background:#C5AA73;}
[data-testid="stForm"] {background:#FFF; border:1px solid #B4BDB7; border-top:3px solid #C5AA73;
  border-radius:12px; padding:24px; box-shadow:0 4px 18px #153D3506;}
[data-testid="stExpander"] details {background:#FFF; border:1px solid #B4BDB7; border-radius:10px;}
[data-testid="stExpander"] summary {color:#243F36; font-weight:550;}
[data-testid="stExpander"] summary:hover {background:#EAF0EB; border-radius:9px;}
[data-testid="stDataFrame"] {border:1px solid #B4BDB7; border-radius:10px;}
[role="dialog"] {background:#FAF9F6; color:#202B29; border:1px solid #B4BDB7; border-top:4px solid #153D35; border-radius:14px;}
[data-testid="stPopoverBody"] {background:#FFF; color:#202B29; border:1px solid #B4BDB7; border-radius:10px;}
[data-testid="stCheckbox"] label,[data-testid="stRadio"] label {color:#243F36;}
[data-testid="stSidebar"] {background:#153D35; color:#FFF;}
@media (max-width:760px) {
  .block-container {padding:1.6rem 1rem 2rem;}
  [data-testid="stHeadingWithActionElements"] h1 {font-size:2.15rem !important;}
  [data-testid="stHeadingWithActionElements"] h1::before {width:31px; height:31px; background-size:21px;}
  [role="tab"] {padding:9px 11px; font-size:.86rem;}
  [role="tablist"] {gap:3px;}
  [data-testid="stForm"] {padding:18px;}
}
@media (prefers-reduced-motion:reduce) {* {transition:none !important;}}
</style>'''

LOGIN_CSS = '''<style>
[data-testid="stAppViewContainer"]:has(input[type="password"]) .block-container {max-width:620px; padding-top:clamp(2.25rem,6vh,3.5rem);}
[data-testid="stForm"] [data-testid="stTextInput"] label p {font-size:1.1rem; font-weight:700; color:#153D35;}
[data-testid="stForm"] [data-testid="stTextInput"] input {min-height:56px !important; font-size:1.1rem; color:#202B29; background:#FFF;}
[data-testid="stForm"] [data-testid="stTextInputRootElement"],
[data-testid="stForm"] [data-testid="stTextInput"] [data-baseweb="input"] {border:2px solid #648C77; background:#FFF; border-radius:9px;}
[data-testid="stFormSubmitButton"] button {min-height:50px; font-size:1rem;}
.broker-login-quote,.broker-welcome-quote {background:#153D35; border:1px solid #153D35; border-left:5px solid #C5AA73;
  border-radius:12px; padding:clamp(1rem,3.5vw,1.5rem); color:#FFFCF3; box-shadow:0 4px 12px #153D3518;}
.broker-login-quote::before,.broker-welcome-quote::before {content:"A THOUGHT TO START WITH"; display:block; margin-bottom:.65rem;
  font:700 .73rem/1.3 system-ui,sans-serif; letter-spacing:.12em; color:#F0D9A4;}
.broker-login-quote blockquote,.broker-welcome-quote blockquote {padding:0; margin:0; border:0;}
.broker-login-quote p,.broker-welcome-quote p {margin:0 0 .7rem; color:#FFFCF3; font:italic clamp(1.15rem,3.4vw,1.43rem)/1.42 Georgia,serif;}
.broker-login-quote a,.broker-welcome-quote a {font-size:.9rem; font-weight:600; color:#F0D9A4; text-underline-offset:3px;}
.broker-login-quote a:hover,.broker-login-quote a:focus-visible,.broker-welcome-quote a:hover,.broker-welcome-quote a:focus-visible {color:#FFF;}
.broker-welcome-dialog {width:min(32rem,calc(100% - 2rem)); max-height:calc(100dvh - 2rem); overflow:auto;
  padding:clamp(1.15rem,4vw,2rem); background:#FFFCF3; color:#202B29; border:1px solid #B4BDB7;
  border-top:4px solid #C5AA73; border-radius:16px; box-shadow:0 18px 56px #102B2766;}
.broker-welcome-dialog::backdrop {background:#122D29A6;}
.broker-welcome-dialog h2 {margin:0 0 .45rem; padding:0; color:#153D35; font:700 clamp(1.7rem,5vw,2.3rem)/1.15 Georgia,serif;}
.broker-welcome-dialog .broker-welcome-greeting {margin:0 0 1.1rem; color:#354A42; line-height:1.5;}
.broker-welcome-dialog button {margin-top:1.2rem; width:100%; min-height:46px; padding:.65rem 1rem;
  color:#FFF; background:#176B52; border:1px solid #176B52; border-radius:9px; font-weight:650; cursor:pointer;}
.broker-welcome-dialog button:hover {background:#12543F;}
</style>'''

GRID_CSS = {
    '#gridContainer': {'box-sizing':'border-box','padding-top':'48px','background':'#F5F3EE'},
    '.ag-root-wrapper': {'border':'1px solid #A5B3AA','border-radius':'10px','font-family':'-apple-system, BlinkMacSystemFont, Segoe UI, sans-serif','font-size':'14px'},
    '.ag-header': {'background-color':'#153D35','color':'#FFFFFF','font-weight':'650','border-bottom':'2px solid #C5AA73'},
    '.ag-header-cell-text': {'color':'#FFFFFF','line-height':'1.2'},
    '.ag-header-cell': {'border-right':'1px solid #355A4E'},
    '.ag-header-icon': {'color':'#FFFFFF'},
    '.ag-icon': {'color':'inherit'},
    '.ag-floating-filter': {'background-color':'#E9EDE6','color':'#202B29'},
    '.ag-floating-filter .ag-input-field-input': {'background':'#FFFFFF','color':'#202B29','border':'1px solid #8D9F93','border-radius':'5px'},
    '.ag-floating-filter .ag-icon': {'color':'#244A3B'},
    '.ag-row': {'background-color':'#FFFFFF','border-bottom':'1px solid #E1E5DD'},
    '.ag-row-odd': {'background-color':'#F5F6F1'},
    '.ag-cell': {'color':'#202B29','border-right':'1px solid #E8EAE4','line-height':'42px'},
    '.ag-row-hover': {'background-color':'#E4EEE6 !important'},
    '.ag-cell-focus': {'border':'2px solid #176B52 !important'},
    '.ag-cell-inline-editing': {'background':'#FFFFFF !important','color':'#202B29','box-shadow':'0 0 0 2px #176B52'},
    '.ag-pinned-left-header': {'border-right':'2px solid #C5AA73'},
    '.ag-pinned-left-cols-container': {'border-right':'1px solid #B4BDB7'},
    '.ag-overlay-loading-center': {'background':'#FFFFFF','color':'#202B29'},
    '#gridContainer:fullscreen': {'width':'100vw !important','height':'100vh !important','background':'#F5F3EE'},
}
