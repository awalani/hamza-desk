"""Phase 1 (speed): CachedStore and the column-A duplicate check. Made-up data only."""
import json
import threading

import pytest

from storage import CachedStore, LocalStore, SheetStore, make_event


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class CountingStore:
    """A real LocalStore that counts reads and can be told to fail."""
    def __init__(self, path):
        self.inner = LocalStore(path)
        self.reads = 0
        self.fail = False

    def read(self):
        self.reads += 1
        return self.inner.read()

    def append(self, event):
        if self.fail:
            raise RuntimeError("network down")
        return self.inner.append(event)

    def append_many(self, events, **kwargs):
        if self.fail:
            raise RuntimeError("network down")
        return self.inner.append_many(events)

    def write_board(self, *a, **k):
        return "board"


def ev(n, note="x"):
    return make_event("suite_owner", f"o{n}", {"name": f"Owner {n}", "note": note})


@pytest.fixture
def parts(tmp_path):
    clock = Clock()
    raw = CountingStore(tmp_path / "a.sqlite")
    return raw, CachedStore(raw, ttl=120, clock=clock), clock


def test_reads_come_from_memory_within_ttl_then_refresh(parts):
    raw, cached, clock = parts
    raw.inner.append(ev(1))
    assert len(cached.read()) == 1 and len(cached.read()) == 1
    assert raw.reads == 1
    raw.inner.append(ev(2))          # changed behind our back
    clock.now += 119
    assert len(cached.read()) == 1 and raw.reads == 1
    clock.now += 2                   # past 120 s
    assert len(cached.read()) == 2 and raw.reads == 2


def test_own_appends_are_visible_at_once_without_a_read(parts):
    raw, cached, _ = parts
    cached.read()
    cached.append(ev(1))
    assert cached.append_many([ev(2), ev(3)]) == 2
    assert {e["target"] for e in cached.read()} == {"o1", "o2", "o3"}
    assert raw.reads == 1
    assert len(raw.inner.read()) == 3         # and they really were saved


def test_repeating_a_save_does_not_double_the_copy(parts):
    _, cached, _ = parts
    cached.read()
    e = ev(1)
    cached.append(e)
    cached.append(e)
    cached.append_many([e])
    assert len(cached.read()) == 1


def test_failed_append_clears_the_cache(parts):
    raw, cached, _ = parts
    cached.read()
    raw.fail = True
    with pytest.raises(RuntimeError):
        cached.append(ev(1))
    raw.fail = False
    raw.inner.append(ev(9))
    assert len(cached.read()) == 1 and raw.reads == 2   # re-read, saw the outside change
    raw.fail = True
    with pytest.raises(RuntimeError):
        cached.append_many([ev(2)])
    raw.fail = False
    cached.read()
    assert raw.reads == 3


def test_clear_forces_a_fresh_read(parts):
    raw, cached, _ = parts
    cached.read()
    raw.inner.append(ev(1))
    cached.clear()
    assert len(cached.read()) == 1 and raw.reads == 2


def test_conflicting_id_is_still_an_error_and_clears(parts):
    raw, cached, _ = parts
    e = ev(1, "first")
    cached.append(e)
    changed = dict(e, payload={**e["payload"], "note": "other"})
    with pytest.raises(ValueError):
        cached.append(changed)
    with pytest.raises(ValueError):
        cached.append_many([changed])
    assert [x["payload"]["note"] for x in cached.read()] == ["first"]


def test_callers_cannot_change_the_cache(parts):
    _, cached, _ = parts
    cached.append(ev(1, "keep"))
    first = cached.read()
    first[0]["payload"]["note"] = "tampered"
    first.append("junk")
    assert [x["payload"]["note"] for x in cached.read()] == ["keep"]


def test_other_methods_pass_through(parts):
    _, cached, _ = parts
    assert cached.write_board([], [], {}) == "board"


def test_threads_share_one_read(parts):
    raw, cached, _ = parts
    raw.inner.append(ev(1))
    results = []
    threads = [threading.Thread(target=lambda: results.append(len(cached.read()))) for _ in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert results == [1] * 8 and raw.reads == 1


# ---------------------------------------------------------------- Sheet: column A only

class FakeSheet:
    def __init__(self):
        self.rows, self.full_reads, self.col_reads, self.row_reads, self.writes = [], 0, 0, 0, 0

    def get_all_values(self):
        self.full_reads += 1
        return [["event_id", "created_at", "kind", "target", "payload_json"], *self.rows]

    def col_values(self, col):
        self.col_reads += 1
        return ["event_id", *[r[col - 1] for r in self.rows]]

    def row_values(self, number):
        self.row_reads += 1
        return list(self.rows[number - 2])

    def append_rows(self, rows, value_input_option=None):
        self.writes += 1
        self.rows += [list(r) for r in rows]

    def append_row(self, row, value_input_option=None):
        self.writes += 1
        self.rows.append(list(row))


def sheet_store():
    s = SheetStore.__new__(SheetStore)
    s.sheet = FakeSheet()
    return s


def test_new_ids_read_only_column_a():
    s = sheet_store()
    s.append(ev(1))
    assert s.append_many([ev(2), ev(3)]) == 2
    assert s.sheet.full_reads == 0 and s.sheet.row_reads == 0
    assert s.sheet.col_reads == 2 and len(s.sheet.rows) == 3


def test_same_event_again_is_skipped_by_reading_just_its_row():
    s = sheet_store()
    e = ev(1)
    s.append(e)
    s.append(e)
    assert s.append_many([e]) == 0
    assert len(s.sheet.rows) == 1
    assert s.sheet.full_reads == 0 and s.sheet.row_reads == 2


def test_same_id_different_content_is_an_error_and_nothing_is_written():
    s = sheet_store()
    e = ev(1, "first")
    s.append(e)
    changed = dict(e, payload={**e["payload"], "note": "other"})
    with pytest.raises(ValueError):
        s.append(changed)
    with pytest.raises(ValueError):
        s.append_many([ev(2), changed])
    assert len(s.sheet.rows) == 1 and json.loads(s.sheet.rows[0][4])["note"] == "first"


def test_big_restore_falls_back_to_one_full_read():
    s = sheet_store()
    events = [ev(i) for i in range(30)]
    s.append_many(events)
    assert s.append_many(events + [ev(99)]) == 1
    assert s.sheet.full_reads == 1 and len(s.sheet.rows) == 31
