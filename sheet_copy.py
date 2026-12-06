"""The Sheet copy (BLUEPRINT_V3.md 7.7) and the automatic-backup status line (7.9).

After a save the app asks for the Stations, People and Notes tabs to be rebuilt. The rebuild runs in a background thread so the
screen never waits. If a rebuild is already running, exactly one more runs after it (two saves during a rebuild still make one
more). A failure is remembered and shown as "Sheet copy is behind — Retry" in the ⋯ menu. Activity is only ever read here.
"""
import threading
import time
from datetime import date, datetime, timedelta

import owner_desk as desk
from core import latest
from storage import is_transient
from suite_model import Suite

STALE_AFTER = timedelta(days=2)
QUIET = 60.0       # rebuild only after this many seconds with no new save...
MIN_GAP = 180.0    # ...and never more often than this, however many saves keep coming (BLUEPRINT_V3.md 7.7)
RETRY_FROM, RETRY_TO = 120.0, 900.0


class Rebuilder:
    """One timer per store. request() only notes "something changed" and returns at once; a background thread waits until the
    saves have been quiet for `quiet` seconds (and `min_gap` has passed since the last rebuild), then rebuilds once. Google's
    write quota is shared with the real save, so the copy is slow on purpose and backs off when Google says 429 or 5xx."""

    def __init__(self, store, build=None, run=True, quiet=QUIET, min_gap=MIN_GAP, clock=time.monotonic, sleep=time.sleep):
        self.store, self._lock = store, threading.Lock()
        self.quiet, self.min_gap, self._clock, self._sleep = quiet, min_gap, clock, sleep
        self.running = self.pending = False      # running: a rebuild is being written; pending: a save came since it began
        self.dirty = self.force = self.alive = False
        self.error = None
        self.rebuilds = self.fails = 0
        self.last_request = self.retry_at = 0.0
        self.last_start = None
        self.today = None
        self._build = build or self._build_tabs
        self._run_in_thread = run
        self.idle = threading.Event()
        self.idle.set()

    def request(self, today=None, now=False):
        """Something was saved (or Retry was pressed: now=True skips the waiting). Never waits, never raises."""
        with self._lock:
            if today:
                self.today = today
            self.dirty, self.last_request = True, self._clock()
            self.pending = self.running
            self.force = self.force or now
            self.idle.clear()
            start = self._run_in_thread and not self.alive
            self.alive = self.alive or start
        if start:
            threading.Thread(target=self._loop, name="sheet-copy", daemon=True).start()

    def seconds_until_due(self):
        """None when nothing is waiting; otherwise how long until the next rebuild may start."""
        with self._lock:
            if not self.dirty:
                return None
            if self.force:
                return 0.0
            due = max(self.last_request + self.quiet, self.retry_at,
                      0.0 if self.last_start is None else self.last_start + self.min_gap)
            return max(0.0, due - self._clock())

    def pump(self):
        """One step: rebuild if it is due. Returns True if it did. The thread calls this; tests call it with a fake clock."""
        if self.seconds_until_due() != 0.0:
            return False
        with self._lock:
            self.dirty = self.force = self.pending = False
            self.running, self.last_start = True, self._clock()
        try:
            tabs = self._build()
            self.store.write_sheet_copy(tabs, desk.STATUS_TINTS, accents={k: v[0] for k, v in desk.STATUS_COLORS.items()})
            self.error, self.fails, self.retry_at = None, 0, 0.0
        except Exception as exc:        # the history is already saved; only the copy is behind
            self.error = f"{type(exc).__name__}: {str(exc)[:200]}"
            with self._lock:
                self.dirty = True
                if is_transient(exc):    # Google is busy: wait and try again later, on its own
                    self.fails += 1
                    self.retry_at = self._clock() + min(RETRY_TO, RETRY_FROM * 2 ** (self.fails - 1))
                else:                    # something else is wrong: leave "Retry" in the menu rather than hammering Google
                    self.dirty = False
        self.rebuilds += 1
        with self._lock:
            self.running = False
        return True

    def _loop(self):
        while True:
            wait = self.seconds_until_due()
            if wait is None:
                with self._lock:
                    if not self.dirty:
                        self.alive = False
                        self.idle.set()
                        return
                continue
            if wait > 0:
                self._sleep(min(wait, 1.0))
                continue
            self.pump()

    def _build_tabs(self):
        events = sorted(self.store.read(), key=lambda e: datetime.fromisoformat(e["created_at"]))
        suite = Suite(events, latest(events))
        return desk.sheet_copy_tabs(suite, self.today or date.today())

    @property
    def behind(self):
        return self.error is not None

_by_store = {}
_guard = threading.Lock()


def rebuilder_for(store):
    with _guard:
        found = _by_store.get(id(store))
        if found is None or found.store is not store:
            found = _by_store[id(store)] = Rebuilder(store)
        return found


def request(store, today=None, now=False):
    """Called after every save. A local preview has no Sheet, so nothing runs."""
    if getattr(store, "copies_to_sheet", False):
        rebuilder_for(store).request(today, now)


def is_behind(store):
    return bool(getattr(store, "copies_to_sheet", False)) and rebuilder_for(store).behind


# ---------------------------------------------------------------- automatic backup status (7.9)

def parse_stamp(text):
    """The time the nightly script wrote, or None when the cell is empty or not a time."""
    text = (text or "").strip()
    for chunk in (text[:19], text):
        try:
            return datetime.fromisoformat(chunk.replace("Z", ""))
        except ValueError:
            pass
    for fmt in ("%m/%d/%Y %H:%M:%S", "%m/%d/%Y %H:%M", "%m/%d/%Y"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            pass
    return None


def backup_line(store, now):
    """('ok'|'warn'|None, text). None for a local preview (no automatic backup there). `now` is a naive local time."""
    if not getattr(store, "copies_to_sheet", False):
        return None, ""
    try:
        stamp = parse_stamp(store.backup_stamp())
    except Exception:
        stamp = None
    if stamp is None or now.replace(tzinfo=None) - stamp.replace(tzinfo=None) > STALE_AFTER:
        return "warn", "Automatic backup is not running — see SETUP.md"
    return "ok", f"Last automatic backup: {stamp.strftime('%b')} {stamp.day}, {stamp.year}"
