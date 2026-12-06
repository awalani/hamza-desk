"""Visible compact tools for native tables and the editable prospect grid."""
from pathlib import Path
from hashlib import sha256
from html import escape
from urllib.parse import urlsplit

import pandas as pd
import streamlit as st
from st_aggrid import AgGrid, DataReturnMode, GridOptionsBuilder, JsCode
from executive_theme import GRID_CSS

NATIVE_TOOLBAR_CSS = '''
<style>
.broker-detail-list {margin:0; border-top:1px solid #E2D9C6;}
.broker-detail-field {display:grid; grid-template-columns:minmax(6rem, 40%) minmax(0, 1fr);
  gap:.35rem .8rem; padding:.42rem .15rem; border-bottom:1px solid #E2D9C6;}
.broker-detail-field dt {color:#5F4B3C; font-size:.88rem; font-weight:650;}
.broker-detail-field dd {margin:0; overflow-wrap:anywhere; white-space:pre-wrap; font-size:.92rem;}
.broker-detail-field a {color:#176B52; font-weight:650;}
[data-testid="stDataFrame"] {overflow:visible !important; margin-top:2.5rem;}
[data-testid="stElementToolbar"] {opacity:1 !important; visibility:visible !important; z-index:20;}
[data-testid="stElementToolbarButtonContainer"] {background:#153D35 !important; border-radius:10px; padding:3px 6px; box-shadow:0 2px 6px #0002;}
[data-testid="stElementToolbar"] button {color:#fff !important; background:transparent !important; border:0 !important; min-height:30px !important; width:30px; padding:4px !important;}
</style>
'''

COPY_SCRIPT = (Path(__file__).parent/'assets/grid-copy.js').read_text(encoding='utf8')

COLUMN_TOOL = JsCode('''function(params) {
    __GRID_COPY__
    const install = () => {
        const toolbar = document.querySelector('.grid-toolbar');
        if (!toolbar || toolbar.querySelector('.column-tool')) return;
        const details = document.createElement('details');
        details.className = 'column-tool';
        const toggle = document.createElement('summary');
        toggle.setAttribute('aria-label', 'Choose columns');
        toggle.title = 'Choose visible columns';
        toggle.innerHTML = '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/></svg>';
        const panel = document.createElement('div');
        panel.className = 'column-tool-panel';
        const title = document.createElement('strong');
        title.textContent = 'Visible columns';
        panel.appendChild(title);
        params.api.getColumns().forEach(column => {
            const field = column.getColId();
            if (field.startsWith('_') || ['Save', 'Details', 'Company'].includes(field)) return;
            const label = document.createElement('label');
            const input = document.createElement('input');
            input.type = 'checkbox';
            input.checked = column.isVisible();
            input.addEventListener('change', () => params.api.setColumnsVisible([field], input.checked));
            label.append(input, document.createTextNode(column.getColDef().headerName || field));
            panel.appendChild(label);
        });
        details.append(toggle, panel);
        toolbar.prepend(details);
        installGridCopy(params.api, toolbar);
        const full = toolbar.querySelector('.fullscreen-button');
        if (full) full.setAttribute('aria-label', 'Full screen');
        const download = toolbar.querySelector('.download-button');
        if (download) {
            download.setAttribute('aria-label', 'Download CSV');
            download.addEventListener('click', () => {
                const settings = params.api.getGridOption('defaultCsvExportParams') || {};
                params.api.setGridOption('defaultCsvExportParams', {...settings, columnKeys:params.api.getAllDisplayedColumns().map(c => c.getColId()).filter(k => !['Save', 'Details'].includes(k) && !k.startsWith('_'))});
            }, true);
        }
    };
    requestAnimationFrame(install);
}'''.replace('__GRID_COPY__', COPY_SCRIPT))

CSV_CELL = JsCode('''function(params) {
    const value = params.value == null ? '' : String(params.value);
    return /^[\\s]*[=+@-]/.test(value) ? "'" + value : value;
}''')

GRID_TOOLBAR_CSS = {
    '.grid-toolbar': {'opacity':'1 !important','visibility':'visible !important','z-index':'1000','background':'#153D35','border':'1px solid #355A4E','padding':'3px 6px','border-radius':'10px'},
    '.grid-toolbar .toggle-button': {'display':'none'},
    '.grid-toolbar .toolbar-button': {'width':'30px !important','height':'30px !important','color':'#fff','background':'transparent','border':'0'},
    '.grid-toolbar svg [stroke]': {'stroke':'#fff !important'},
    '.grid-toolbar .fullscreen-button svg path': {'fill':'#fff !important'},
    '.grid-toolbar .toolbar-search svg': {'fill':'#fff !important','color':'#fff !important'},
    '.grid-toolbar .fullscreen-button': {'order':'4'},
    '.grid-toolbar .download-button': {'order':'2'},
    '.grid-toolbar .toolbar-search': {'order':'3'},
    '.fullscreen-button::after': {'content':'none'},
    '.column-tool': {'position':'relative','color':'#fff','order':'-1'},
    '.column-tool summary': {'cursor':'pointer','list-style':'none','width':'30px','height':'30px','display':'grid','place-items':'center','font-size':'21px'},
    '.column-tool-panel': {'position':'absolute','top':'34px','right':'0','width':'250px','max-height':'340px','overflow-y':'auto','background':'#fff','color':'#123f38','padding':'12px','box-shadow':'0 3px 12px #0004','border':'1px solid #9ac4b5','border-radius':'8px'},
    '.column-tool-panel label': {'display':'flex','gap':'8px','align-items':'center','padding':'4px 0','font-size':'13px'},
    '.column-tool-panel input': {'accent-color':'#176B52'},
    '.grid-toolbar .broker-copy-button': {'width':'auto !important','padding':'0 8px','order':'1','font-weight':'600'},
    '.broker-copy-status:not(:empty)': {'position':'absolute','right':'calc(100% + 6px)','top':'3px','white-space':'nowrap','background':'#153D35','color':'#fff','padding':'4px 8px','border-radius':'5px','pointer-events':'none'},
    '.ag-cell.broker-copy-selected': {'background':'#D6E9DD !important','box-shadow':'inset 0 0 0 2px #176B52'},
    '.broker-copy-fallback': {'position':'absolute','top':'0','left':'0','width':'1px','height':'1px','opacity':'0'},
    '.broker-copy-fallback-visible': {'top':'48px','left':'8px','width':'min(94%, 420px)','height':'100px','opacity':'1','z-index':'2000','padding':'8px','color':'#202B29','background':'#fff','border':'2px solid #176B52'},
}

REQUEST_DETAIL = """
    if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
    params.node.setDataValue('_detail_token', String(Date.now()) + '-' + Math.random());
"""

DETAIL_DOUBLE_CLICK = JsCode("""
function(params) {
    const event = params.event;
    const editable = params.colDef.editable;
    if (!params.data || event?.ctrlKey || event?.metaKey || event?.shiftKey ||
        event?.target?.closest?.('a, button, input, textarea') ||
        editable === true || (typeof editable === 'function' && editable(params))) return;
    __REQUEST_DETAIL__
}
""".replace("__REQUEST_DETAIL__", REQUEST_DETAIL))

OPEN_DETAIL_CELL = JsCode("""
class OpenDetail {
    init(params) {
        this.button = document.createElement('button');
        this.button.type = 'button';
        this.button.textContent = 'Open';
        this.button.setAttribute('aria-label', 'Open record details');
        this.button.style.cssText = 'padding:3px 10px;border:1px solid #a98646;border-radius:6px;background:#f8f0dd;color:#462e23;cursor:pointer;font-weight:650;';
        this.button.addEventListener('click', event => {
            event.stopPropagation();
            __REQUEST_DETAIL__
        });
    }
    getGui() { return this.button; }
}
""".replace("__REQUEST_DETAIL__", REQUEST_DETAIL))

DETAIL_RESPONSE = JsCode("""({eventData}) => ({
    row: eventData?.data?._detail_id,
    token: eventData?.newValue
})""")

LINK_CELL = JsCode("""
class RecordLink {
    init(params) {
        this.element = document.createElement('span');
        let url;
        try { url = new URL(params.value); } catch (error) { return; }
        if (url.protocol !== 'https:' || url.username || url.password) return;
        const link = document.createElement('a');
        link.href = url.href;
        link.target = '_blank';
        link.rel = 'noopener noreferrer';
        link.textContent = params.colDef.field === 'Map' ? 'Map' : 'Open source';
        link.style.cssText = 'color:#176B52;text-decoration:underline;';
        this.element.appendChild(link);
    }
    getGui() { return this.element; }
}
""")

DOLLARS = JsCode("""({value}) => value == null || value === '' ? '' :
    new Intl.NumberFormat('en-US', {style:'currency',currency:'USD',maximumFractionDigits:2}).format(value)""")

US_DATE_SORT = JsCode(r"""(a, b) => {
    const sortKey = (value) => {
        const text = String(value ?? '');
        const date = /^(\d{2})\/(?:(\d{2})\/)?(\d{4})$/.exec(text);
        return date ? date[3] + date[1] + (date[2] ?? '00') : text;
    };
    return sortKey(a).localeCompare(sortKey(b));
}""")


def consume_detail(key, row_id, token, valid_ids):
    if not isinstance(row_id, str) or row_id not in valid_ids or not isinstance(token, str) or not token:
        return None
    handled = st.session_state.setdefault("handled_grid_details", {})
    if handled.get(key) == token:
        return None
    handled[key] = token
    return row_id


def detail_fields(record, *, money=()):
    fields = []
    for field, value in record.items():
        if field.startswith("_") or value is None or value == "" or pd.isna(value):
            continue
        text = escape(f"${value:,.2f}" if field in money and isinstance(value, (int, float)) else str(value))
        if isinstance(value, str) and value.startswith("https://"):
            try:
                url = urlsplit(value)
            except ValueError:
                url = None
            if url and url.hostname and not url.username and not url.password:
                text = f'<a href="{escape(value, quote=True)}" target="_blank" rel="noopener noreferrer">Open {escape(field.lower())}</a>'
        fields.append(f'<div class="broker-detail-field"><dt>{escape(field)}</dt><dd>{text}</dd></div>')
    if fields:
        st.html('<dl class="broker-detail-list">' + "".join(fields) + "</dl>")
    else:
        st.caption("No additional fields are available.")


def read_only_grid(data, key, *, open_row=None, inline_details=True, links=(), money=(), dates=()):
    """Use the same four controls even in dialogs, where native fullscreen is disabled."""
    frame=pd.DataFrame(data)
    if frame.empty:
        st.caption("No records to show.")
        return None
    if "_detail_id" not in frame:
        frame["_detail_id"] = [str(index) for index in range(len(frame))]
    records = frame.set_index("_detail_id").to_dict("index")
    fingerprint = sha256(frame.to_json(date_format="iso").encode()).hexdigest()[:12]
    grid_key = f"{key}-{fingerprint}"
    frame.insert(0, "Details", "Open")
    frame["_detail_token"] = ""
    details = st.empty() if inline_details and open_row is None else None
    builder=GridOptionsBuilder.from_dataframe(frame)
    builder.configure_default_column(editable=False,sortable=True,filter=True,resizable=True,minWidth=140,wrapHeaderText=True,autoHeaderHeight=True)
    for field in ("_detail_id", "_detail_token"):
        builder.configure_column(field, hide=True, suppressColumnsToolPanel=True)
    builder.configure_column("Details", pinned="left", minWidth=90, width=90, sortable=False,
                             filter=False, cellRenderer=OPEN_DETAIL_CELL)
    for field in links:
        if field in frame:
            builder.configure_column(field, minWidth=105, width=110, cellRenderer=LINK_CELL)
    for field in money:
        if field in frame:
            builder.configure_column(field, valueFormatter=DOLLARS)
    for field in dates:
        if field in frame:
            builder.configure_column(field, comparator=US_DATE_SORT)
    options=builder.build()
    options.update(onGridReady=COLUMN_TOOL,onCellDoubleClicked=DETAIL_DOUBLE_CLICK,
                   defaultCsvExportParams={'fileName':key+'.csv','processCellCallback':CSV_CELL,
                                           'columnKeys': [field for field in frame if field != "Details" and not field.startswith("_")]},rowHeight=38)
    style=dict(GRID_TOOLBAR_CSS)
    style.update(GRID_CSS)
    style['.ag-cell']={**GRID_CSS['.ag-cell'],'line-height':'38px'}
    response = AgGrid(frame,gridOptions=options,key=grid_key,height=48+min(450,max(180,100+len(frame)*38)),
                      theme='streamlit',custom_css=style,show_toolbar=True,show_search=True,show_download_button=True,
                      enable_enterprise_modules=False,allow_unsafe_jscode=True,update_on=["cellValueChanged"],
                      data_return_mode=DataReturnMode.CUSTOM,custom_jscode_for_grid_return=DETAIL_RESPONSE,
                      use_json_serialization=True)
    selected = consume_detail(grid_key, response.get("row"), response.get("token"), records)
    if selected is not None and open_row:
        open_row(selected)
    if details is not None:
        detail_key = key + "-detail"
        if selected is not None:
            st.session_state[detail_key] = (fingerprint, selected)
        revision, active = st.session_state.get(detail_key, (None, None))
        if revision == fingerprint and active in records:
            with details.container(border=True):
                title, close = st.columns([3, 1])
                title.markdown("**Record details**")
                close.button("Close details", key=detail_key + "-close", on_click=st.session_state.pop, args=(detail_key, None))
                detail_fields(records[active])
    return selected
