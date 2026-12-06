"""Append-only history: remote Sheets for deployment; SQLite for local preview only."""
import json
import sqlite3
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from core import STATUSES, public_source, validate_import
from comp_records import validate_comp
from suite_model import FIELDS as SUITE_FIELDS, validate_suite

def validate_prospect(payload):
    if not isinstance(payload,dict) or payload.get('status') not in STATUSES or any(not isinstance(v,str) for v in payload.values()):raise ValueError('Invalid prospect status or notes.')
    if len(payload.get('notes',''))>12000 or len(payload.get('confirmed_phone',''))>100:raise ValueError('Prospect text is too long.')
    if payload.get('follow_up'):
        from datetime import date
        value=payload['follow_up']
        if date.fromisoformat(value).isoformat()!=value:raise ValueError('Follow-up dates must be YYYY-MM-DD.')

def missing_backup_events(backup, existing):
    """Validate the entire backup before any writes; preserve event IDs for safe retries."""
    if not isinstance(backup, list) or len(backup) > 50000:
        raise ValueError("Invalid backup size.")
    known = {e['event_id']: e for e in existing}
    missing = []
    for event in backup:
        if not isinstance(event, dict) or set(event) != {'event_id','created_at','kind','target','payload'}:
            raise ValueError("Invalid history event.")
        if any(not isinstance(event[k], str) or not event[k] for k in ['event_id','created_at','kind','target']):
            raise ValueError("Invalid history fields.")
        if datetime.fromisoformat(event['created_at']).tzinfo is None:
            raise ValueError("History timestamps require a timezone.")
        payload = event['payload']
        if not isinstance(payload, dict) or len(json.dumps(payload, ensure_ascii=False)) > 40000:
            raise ValueError("Invalid history payload.")
        kind = event['kind']
        if kind == 'prospect':
            validate_prospect(payload)
        elif kind=='prospect_batch':
            changes=payload.get('changes')
            if not isinstance(changes,list) or not changes:raise ValueError('Invalid prospect batch.')
            targets=set()
            for change in changes:
                if not isinstance(change,dict) or not isinstance(change.get('target'),str) or not change['target'] or change['target'] in targets:raise ValueError('Invalid batch target.')
                targets.add(change['target']);validate_prospect(change.get('payload'))
        elif kind == 'person':
            from person_evidence import validate_person
            validate_person(payload)
            if ':' not in event['target']:raise ValueError('Person evidence needs a state and facility ID.')
        elif kind == 'source':
            if any(not isinstance(payload.get(k),str) or not payload[k] for k in ['code','name','agency','fuel_url']) or not public_source(payload['fuel_url']):
                raise ValueError("Invalid source.")
            if len(payload['code']) != 2 or not payload['code'].isupper() or not payload['code'].isalpha():
                raise ValueError("Invalid state.")
            if event['target']!=payload['code']:raise ValueError('Source state and target differ.')
        elif kind == 'import':
            rows = validate_import(payload.get('records'))
            if not rows or any(r['state'] != event['target'] for r in rows):
                raise ValueError("Invalid import state.")
        elif kind=='correction':
            allowed={'property_owner','operator','phone','email','ownership_match','common_control_reviewed','corporate_chain'}
            if not payload or not set(payload).issubset(allowed):raise ValueError('Invalid correction fields.')
            for key,value in payload.items():
                if key in {'common_control_reviewed','corporate_chain'}:
                    if value is not None and type(value) is not bool:raise ValueError('Invalid correction flag.')
                elif not isinstance(value,str):raise ValueError('Invalid correction text.')
            if payload.get('ownership_match') not in [None,'strong','likely','unconfirmed']:raise ValueError('Invalid correction evidence label.')
        elif kind=='enrichment':
            if not isinstance(payload.get('updates'),list) or not payload['updates'] or len(payload['updates'])>150 or len(event['target'])!=2 or not event['target'].isalpha():
                raise ValueError('Invalid public-source match batch.')
            seen=set()
            allowed={'property_owner','operator','registered_permittee','ownership_match','business_match','source_match_confidence','property_source','business_source','property_account','business_account','phone','phone_role'}
            for item in payload['updates']:
                if not isinstance(item,dict) or not isinstance(item.get('facility_id'),str) or not item['facility_id'] or item['facility_id'] in seen:
                    raise ValueError('Invalid or repeated facility in public-source match batch.')
                seen.add(item['facility_id'])
                fields=item.get('fields')
                if not isinstance(fields,dict) or not fields or not set(fields).issubset(allowed) or fields.get('ownership_match',fields.get('business_match'))!='likely':
                    raise ValueError('Invalid public-source match fields.')
                if any(not isinstance(v,str) for v in fields.values()):raise ValueError('Public-source match values must be text.')
                for key in ['property_source','business_source']:
                    if key in fields and not public_source(fields[key]):raise ValueError('Public-source matches require official HTTPS source pages.')
                if not isinstance(fields.get('source_match_confidence'),str) or not fields['source_match_confidence']:
                    raise ValueError('Public-source matches require their address match confidence.')
        elif kind == "comp_review":
            validate_comp(payload)
            if ':' not in event['target']:
                raise ValueError("A comp needs a state and facility ID.")
        elif kind in SUITE_FIELDS:
            validate_suite(kind, payload)
        else:
            raise ValueError("Unsupported history event; retain the backup for assisted recovery.")
        previous = known.get(event['event_id'])
        if previous is not None:
            if previous != event:
                raise ValueError("Conflicting history event ID.")
            continue
        known[event['event_id']] = event
        missing.append(event)
    return missing

HEADERS = ["event_id", "created_at", "kind", "target", "payload_json"]

def ensure_sheet_header(sheet):
    values = sheet.get_all_values()
    if not any(any(cell not in ('', None) for cell in row) for row in values):
        sheet.update(range_name='A1:E1', values=[HEADERS], value_input_option='RAW')
    elif values[0] != HEADERS:
        raise ValueError("The Activity sheet has unexpected columns. Use a new empty sheet or restore the original header.")

def make_event(kind, target, payload):
    encoded = json.dumps(payload, ensure_ascii=False)
    if len(encoded) > 40000:
        raise ValueError("This note or import is too large to save in one event.")
    return dict(event_id=str(uuid.uuid4()), created_at=datetime.now(timezone.utc).isoformat(), kind=kind, target=target, payload=payload)

def plan_batch(existing, events):
    """Events not yet saved. An existing ID with different content is an error; repeats inside the batch collapse."""
    known = {e['event_id']: e for e in existing}
    new = []
    for event in events:
        old = known.get(event['event_id'])
        if old is not None:
            if old != event:
                raise ValueError('Conflicting history event ID.')
            continue
        known[event['event_id']] = event
        new.append(event)
    return new

class LocalStore:
    def __init__(self, path):
        self.path = str(path)
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as db:
            db.execute("CREATE TABLE IF NOT EXISTS events (seq INTEGER PRIMARY KEY AUTOINCREMENT, event_id TEXT UNIQUE, created_at TEXT, kind TEXT, target TEXT, payload_json TEXT)")

    def read(self):
        with sqlite3.connect(self.path) as db:
            rows = db.execute("SELECT event_id,created_at,kind,target,payload_json FROM events ORDER BY seq").fetchall()
        return [dict(zip(HEADERS[:4], r[:4]), payload=json.loads(r[4])) for r in rows]

    def append(self, event):
        with sqlite3.connect(self.path) as db:
            existing=db.execute('SELECT created_at,kind,target,payload_json FROM events WHERE event_id=?',(event['event_id'],)).fetchone()
            if existing:
                if existing[:3]!=(event['created_at'],event['kind'],event['target']) or json.loads(existing[3])!=event['payload']:raise ValueError('Conflicting history event ID.')
                return
            db.execute("INSERT OR IGNORE INTO events(event_id,created_at,kind,target,payload_json) VALUES(?,?,?,?,?)", (*[event[k] for k in HEADERS[:4]], json.dumps(event["payload"])))

def _local_append_many(self, events):
    new = plan_batch(self.read(), events)
    with sqlite3.connect(self.path) as db:
        db.executemany('INSERT OR IGNORE INTO events(event_id,created_at,kind,target,payload_json) VALUES(?,?,?,?,?)',
                       [(*[e[k] for k in HEADERS[:4]], json.dumps(e['payload'])) for e in new])
    return len(new)
LocalStore.append_many = _local_append_many
LocalStore.write_board = lambda self, headers, rows, colors, late_color=None, accents=None: None  # the board is a Google Sheet tab only
LocalStore.write_sheet_copy = lambda self, tabs, colors, late_color=None, accents=None: {}      # so are the Stations, People and Notes tabs
LocalStore.copies_to_sheet = False

def _rgb(hexcolor):
    h = hexcolor.lstrip("#")
    return {"red": int(h[0:2], 16) / 255, "green": int(h[2:4], 16) / 255, "blue": int(h[4:6], 16) / 255}


def _status_cell(colors, accents, status, col):
    """His Excel look: first column in the strong status colour, the rest of the row a light wash."""
    if accents and col == 0 and status in accents:
        h = accents[status].lstrip("#")
        dark = (int(h[0:2], 16) * 299 + int(h[2:4], 16) * 587 + int(h[4:6], 16) * 114) / 1000 < 140
        return {"userEnteredFormat": {"backgroundColor": _rgb(accents[status]),
                                      "textFormat": {"bold": True, "foregroundColor": _rgb("#FFFFFF" if dark else "#000000")}}}
    return {"userEnteredFormat": {"backgroundColor": _rgb(colors.get(status, "#FFFFFF"))}}


def is_transient(error):
    """Google said "slow down" (429) or had a problem of its own (5xx), or the network dropped: worth trying again later."""
    code = getattr(getattr(error, "response", None), "status_code", None)
    if isinstance(code, int):
        return code == 429 or 500 <= code < 600
    return isinstance(error, (ConnectionError, TimeoutError))


_sleep = time.sleep
RETRY_PAUSES = (1.0, 3.0)    # a save that meets 429/5xx waits this long, then tries again (twice at most)


class SheetStore:
    def __init__(self, secrets):
        import gspread
        from google.oauth2.service_account import Credentials
        creds = Credentials.from_service_account_info(dict(secrets["gcp_service_account"]), scopes=["https://www.googleapis.com/auth/spreadsheets"])
        book = gspread.authorize(creds).open_by_key(secrets["spreadsheet_id"])
        try:
            self.sheet = book.worksheet("Activity")
        except gspread.WorksheetNotFound:
            self.sheet = book.add_worksheet(title="Activity", rows=1000, cols=5)
        ensure_sheet_header(self.sheet)

    def read(self):
        values = self.sheet.get_all_values()
        events = []
        for r in values[1:]:
            if not any(r):
                continue
            if len(r) != 5:
                raise ValueError("An Activity row is incomplete. Restore it before editing prospects.")
            events.append(dict(zip(HEADERS[:4], r[:4]), payload=json.loads(r[4])))
        return events

    @staticmethod
    def _row_event(row):
        if len(row) != 5:
            raise ValueError("An Activity row is incomplete. Restore it before editing prospects.")
        return dict(zip(HEADERS[:4], row[:4]), payload=json.loads(row[4]))

    def _plan_new(self, events):
        """Events not yet saved, reading only column A. A full read happens only when many ids already exist
        (a restore); a few matches read just their own rows. Same conflict rule as plan_batch()."""
        rows_by_id = {}
        for number, event_id in enumerate(self.sheet.col_values(1), start=1):
            rows_by_id.setdefault(event_id, number)
        hits = {e['event_id'] for e in events if e['event_id'] in rows_by_id}
        if not hits:
            return plan_batch([], events)
        if len(hits) > 20:
            return plan_batch(self.read(), events)
        known = [self._row_event(self.sheet.row_values(rows_by_id[i])) for i in sorted(hits)]
        return plan_batch(known, events)

    @staticmethod
    def _with_retry(attempt):
        """Run a save. On 429/5xx wait a moment and run it again from the start (it re-checks which ids already landed, so
        nothing is saved twice). Any other error, and a third failure, goes to the caller as before."""
        for pause in (*RETRY_PAUSES, None):
            try:
                return attempt()
            except Exception as error:
                if pause is None or not is_transient(error):
                    raise
                _sleep(pause)

    def append(self, event):
        # Same event ID makes a retry safe even when the first response timed out.
        def attempt():
            if not self._plan_new([event]):
                return
            self.sheet.append_row([*[event[k] for k in HEADERS[:4]], json.dumps(event["payload"], ensure_ascii=False)], value_input_option="RAW")
        self._with_retry(attempt)

    def append_many(self, events, chunk=200):
        """Save many events with one read and a few writes. Same duplicate/conflict rules as append()."""
        total = []

        def attempt():
            new = self._plan_new(events)
            total[:] = total or [len(new)]
            for i in range(0, len(new), chunk):
                rows = [[*[e[k] for k in HEADERS[:4]], json.dumps(e['payload'], ensure_ascii=False)] for e in new[i:i + chunk]]
                self.sheet.append_rows(rows, value_input_option='RAW')
        self._with_retry(attempt)
        return total[0]

    copies_to_sheet = True
    _stamp = (None, 0.0)

    def backup_stamp(self, ttl=300):
        """The time of the last automatic backup, as written by scripts/nightly-sheet-backup.gs into the `Backup` tab (cell B1),
        or None when the tab or the cell is missing. Remembered for `ttl` seconds so the desk never waits on it."""
        value, taken = self._stamp
        if time.monotonic() - taken < ttl and taken:
            return value
        import gspread
        try:
            cell = self.sheet.spreadsheet.worksheet("Backup").acell("B1").value
        except gspread.WorksheetNotFound:
            cell = None
        self._stamp = (cell or None, time.monotonic())
        return self._stamp[0]

    def write_board(self, headers, rows, colors, late_color="#FFD9B8", accents=None):
        """Rewrite the read-only "Calling Board" tab (one colored row per owner). Never touches Activity."""
        return self._write_tab("Calling Board", headers, rows, colors, late_color, accents, late_col=8)

    def write_sheet_copy(self, tabs, colors, late_color="#FFD9B8", accents=None):
        """Rewrite the Stations, People and Notes tabs (BLUEPRINT_V3.md 7.7): {tab: (headers, rows)}. Never touches Activity
        or the old Calling Board. Returns {tab: row count}. An overdue follow-up date is painted on Stations and People.

        Kept to the fewest Google writes so a save always has quota left: one values call for all tabs (leftover old rows are
        blanked in the same call), one formatting batch for all tabs, a resize only when a tab is too small, and protection
        only when a tab is created. One read lists the tabs."""
        import gspread
        book = self.sheet.spreadsheet
        existing = {w.title: w for w in book.worksheets()}
        late_cols = {"Stations": 11, "People": 10}
        values, formats, counts = [], [], {}
        for name, (headers, rows) in tabs.items():
            created = name not in existing
            ws = existing.get(name) or book.add_worksheet(title=name, rows=max(len(rows) + 50, 100), cols=len(headers))
            sid, wide = ws.id, len(headers)
            have = 0 if created else max(ws.row_count, 0)
            if not created and (ws.row_count < len(rows) + 1 or ws.col_count < wide):          # grow, never shrink
                formats.append({"updateSheetProperties": {"properties": {"sheetId": sid, "gridProperties": {
                    "rowCount": max(ws.row_count, len(rows) + 50), "columnCount": max(ws.col_count, wide)}},
                    "fields": "gridProperties(rowCount,columnCount)"}})
            body = [headers] + [r["values"] for r in rows]
            body += [[""] * wide for _ in range(max(0, have - len(body)))]                      # blank what the last rebuild left behind
            values.append({"range": f"'{name}'!A1", "values": body})
            formats.append({"repeatCell": {"range": {"sheetId": sid, "startRowIndex": 0, "endRowIndex": 1},
                                           "cell": {"userEnteredFormat": {"backgroundColor": _rgb("#1F5C46"), "textFormat": {"bold": True, "foregroundColor": _rgb("#FFFFFF")}}},
                                           "fields": "userEnteredFormat(backgroundColor,textFormat)"}})
            formats.append({"updateSheetProperties": {"properties": {"sheetId": sid, "gridProperties": {"frozenRowCount": 1}}, "fields": "gridProperties.frozenRowCount"}})
            if rows:
                formats.append({"updateCells": {"range": {"sheetId": sid, "startRowIndex": 1, "endRowIndex": len(rows) + 1, "startColumnIndex": 0, "endColumnIndex": wide},
                                                "rows": [{"values": [_status_cell(colors, accents, r["status"], c) for c in range(wide)]} for r in rows],
                                                "fields": "userEnteredFormat(backgroundColor,textFormat)"}})
            if have > len(rows) + 1:                                                           # old colours under rows that are gone
                formats.append({"repeatCell": {"range": {"sheetId": sid, "startRowIndex": len(rows) + 1, "endRowIndex": have, "startColumnIndex": 0, "endColumnIndex": wide},
                                               "cell": {"userEnteredFormat": {}}, "fields": "userEnteredFormat(backgroundColor,textFormat)"}})
            late = late_cols.get(name)
            for i, row in enumerate(rows, start=1):
                if late is not None and row.get("late"):
                    formats.append({"repeatCell": {"range": {"sheetId": sid, "startRowIndex": i, "endRowIndex": i + 1, "startColumnIndex": late, "endColumnIndex": late + 1},
                                                   "cell": {"userEnteredFormat": {"backgroundColor": _rgb(late_color), "textFormat": {"bold": True}}},
                                                   "fields": "userEnteredFormat(backgroundColor,textFormat)"}})
            if created:
                formats.append({"addProtectedRange": {"protectedRange": {"range": {"sheetId": sid}, "description": "Filled in by the app. Edit in the app.", "warningOnly": True}}})
            counts[name] = len(rows)
        book.batch_update({"requests": formats})          # sizes and looks first, so the values land inside the grid
        book.values_batch_update({"valueInputOption": "RAW", "data": values})
        return counts

    def _write_tab(self, name, headers, rows, colors, late_color, accents, late_col=None):
        import gspread
        book = self.sheet.spreadsheet
        try:
            ws = book.worksheet(name)
        except gspread.WorksheetNotFound:
            ws = book.add_worksheet(title=name, rows=max(len(rows) + 5, 50), cols=len(headers))
        ws.clear()
        ws.resize(rows=max(len(rows) + 2, 50), cols=len(headers))
        ws.update(range_name="A1", values=[headers] + [r["values"] for r in rows], value_input_option="RAW")

        def rgb(hexcolor):
            h = hexcolor.lstrip("#")
            return {"red": int(h[0:2], 16) / 255, "green": int(h[2:4], 16) / 255, "blue": int(h[4:6], 16) / 255}

        def cell(status, col):  # his Excel look: first column in the strong colour, the rest of the row a light wash
            if accents and col == 0 and status in accents:
                h = accents[status].lstrip("#")
                dark = (int(h[0:2], 16) * 299 + int(h[2:4], 16) * 587 + int(h[4:6], 16) * 114) / 1000 < 140
                return {"userEnteredFormat": {"backgroundColor": rgb(accents[status]),
                                              "textFormat": {"bold": True, "foregroundColor": rgb("#FFFFFF" if dark else "#000000")}}}
            return {"userEnteredFormat": {"backgroundColor": rgb(colors.get(status, "#FFFFFF"))}}

        sid = ws.id
        requests = [{"repeatCell": {"range": {"sheetId": sid, "startRowIndex": 0, "endRowIndex": 1},
                                    "cell": {"userEnteredFormat": {"backgroundColor": rgb("#1F5C46"), "textFormat": {"bold": True, "foregroundColor": rgb("#FFFFFF")}}},
                                    "fields": "userEnteredFormat(backgroundColor,textFormat)"}},
                    {"updateSheetProperties": {"properties": {"sheetId": sid, "gridProperties": {"frozenRowCount": 1}}, "fields": "gridProperties.frozenRowCount"}},
                    ]
        protect = {"addProtectedRange": {"protectedRange": {"range": {"sheetId": sid}, "description": "Filled in by the app. Edit in the app.", "warningOnly": True}}}
        if rows:  # one request paints every row, so a large board stays inside Google's limits
            requests.append({"updateCells": {
                "range": {"sheetId": sid, "startRowIndex": 1, "endRowIndex": len(rows) + 1,
                          "startColumnIndex": 0, "endColumnIndex": len(headers)},
                "rows": [{"values": [cell(r["status"], c) for c in range(len(headers))]} for r in rows],
                "fields": "userEnteredFormat(backgroundColor,textFormat)"}})
        for i, row in enumerate(rows, start=1):
            if late_col is not None and row.get("late"):  # follow-up date is overdue: highlight just that cell
                requests.append({"repeatCell": {"range": {"sheetId": sid, "startRowIndex": i, "endRowIndex": i + 1, "startColumnIndex": late_col, "endColumnIndex": late_col + 1},
                                                "cell": {"userEnteredFormat": {"backgroundColor": rgb(late_color), "textFormat": {"bold": True}}},
                                                "fields": "userEnteredFormat(backgroundColor,textFormat)"}})
        for i in range(0, len(requests), 400):
            book.batch_update({"requests": requests[i:i + 400]})
        try:  # the tab keeps its warning-only protection; Google rejects a second one, which is fine
            book.batch_update({"requests": [protect]})
        except gspread.exceptions.APIError as error:
            if "already has sheet protection" not in str(error):
                raise
        return len(rows)


class CachedStore:
    """Wraps a real store. read() serves an in-memory copy for `ttl` seconds; saves write through and
    add their events to the copy; any failed save or clear() drops it. The history itself is never touched."""

    def __init__(self, store, ttl=120, clock=time.monotonic):
        self._store, self._ttl, self._clock = store, ttl, clock
        self._lock = threading.RLock()
        self._events, self._stamp = None, 0.0

    def __getattr__(self, name):  # write_board, sheet, ... go straight to the real store
        return getattr(self._store, name)

    def clear(self):
        with self._lock:
            self._events = None

    def read(self):
        with self._lock:
            if self._events is None or self._clock() - self._stamp >= self._ttl:
                self._events = self._store.read()
                self._stamp = self._clock()
            # copies, so a caller changing a payload cannot change what we keep
            return [dict(e, payload=dict(e['payload'])) for e in self._events]

    def _remember(self, events):
        if self._events is None:
            return
        try:
            self._events.extend(plan_batch(self._events, events))
        except ValueError:
            self._events = None

    def append(self, event):
        with self._lock:
            try:
                self._store.append(event)
            except BaseException:
                self._events = None
                raise
            self._remember([event])

    def append_many(self, events, **kwargs):
        with self._lock:
            try:
                count = self._store.append_many(events, **kwargs)
            except BaseException:
                self._events = None
                raise
            self._remember(list(events))
            return count
