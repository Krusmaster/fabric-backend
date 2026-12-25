"""2026-12-25, round SWEEP1: the sweep for expired sign-in records on a timer (fabric_backend/token_sweep.py), behind
KRUSGRAPH_TOKEN_SWEEP_TIMER, off by default.

TOKEN2 (tests/test_token2_wording.py) wrote down that the Table Storage sweep starts only at a `put`, takes one batch
and says nothing when it fails. Here: with the switch on a timer sweeps with no `put` at all, in batches up to a cap
per run; a failure is logged by type and count without any content and does not end the loop; with the switch off no
thread is started; and sweeps of several replicas at once delete each expired record once and no live one.

One Azure table as a dict with ETags and If-Match (invented response shapes), a clock the test moves, a `sleep` that
only records: no network, no waiting.
"""
from __future__ import annotations

import json
import re
import threading
from pathlib import Path

import pytest

from fabric_backend import registration as reg, registration_store as rs, token_sweep as ts

ROOT = Path(__file__).resolve().parent.parent
TABLE_URL = "https://acct.table.core.windows.net/krusgraphoauth"
NOW = 1_800_000_000.0
SECRET_KEY = "ROWKEY-that-must-not-be-logged"
SECRET_DATA = "sealed-refresh-token-that-must-not-be-logged"


class _Resp:
    def __init__(self, status, body=None, headers=None):
        self.status_code, self._body, self.headers = status, body, headers or {}

    def json(self):
        return self._body


class _Table:
    """The calls TableStore and token_sweep make, on a dict behind a lock. Every write gives the row a new ETag; a
    DELETE or PUT with If-Match succeeds only for the ETag the row has now (412 otherwise, 404 when it is gone)."""

    def __init__(self):
        self.rows: dict[tuple[str, str], dict] = {}
        self.calls: list[tuple] = []
        self.lock = threading.Lock()
        self.version = 0
        self.fail_listing = 0                # a status to answer every listing with
        self.fail_delete = 0                 # a status to answer every delete with
        self.raise_on_delete = None          # an exception to raise at every delete
        self.after_listing = None            # called once, with the rows a listing returned, before it answers
        self.deleted: list[tuple[str, str]] = []

    def write(self, kind, key, exp, data=SECRET_DATA):
        with self.lock:
            self.version += 1
            self.rows[(kind, key)] = {"PartitionKey": kind, "RowKey": key, "data": json.dumps({"rt": data}),
                                      "exp": str(int(exp)), "etag": f'W/"v{self.version}"'}

    def count(self, kind=None):
        with self.lock:
            return sum(1 for k in self.rows if kind is None or k[0] == kind)

    def __call__(self, method, url, headers=None, data=None, params=None):
        headers = headers or {}
        with self.lock:
            self.calls.append((method, url, dict(params or {})))
        if url.endswith("()"):
            assert method == "GET"
            if self.fail_listing:
                return _Resp(self.fail_listing, {"odata.error": {"code": "AuthorizationPermissionMismatch",
                                                                 "message": {"value": f"denied for {SECRET_KEY}"}}})
            kind, before = re.fullmatch(r"PartitionKey eq '(\w+)' and exp gt 0L and exp lt (\d+)L", params["$filter"]).groups()
            with self.lock:
                hits = [{"PartitionKey": k, "RowKey": key, "exp": row["exp"], "odata.etag": row["etag"]}
                        for (k, key), row in sorted(self.rows.items()) if k == kind and 0 < int(row["exp"]) < int(before)]
            hits = hits[:int(params["$top"])]
            if self.after_listing and hits:
                hook, self.after_listing = self.after_listing, None
                hook(hits)
            return _Resp(200, {"value": hits})
        kind, key = re.search(r"\(PartitionKey='(\w+)',RowKey='([^']+)'\)$", url).groups()
        if method == "DELETE":
            if self.raise_on_delete is not None:
                raise self.raise_on_delete
            if self.fail_delete:
                return _Resp(self.fail_delete)
            with self.lock:
                row = self.rows.get((kind, key))
                if row is None:
                    return _Resp(404)
                if headers.get("If-Match") not in ("*", row["etag"]):
                    return _Resp(412)
                del self.rows[(kind, key)]
                self.deleted.append((kind, key))
            return _Resp(204)
        if method == "PUT":
            body = json.loads(data)
            self.write(kind, key, body["exp"], json.loads(body["data"]).get("rt", ""))
            return _Resp(204)
        raise AssertionError(method)


def _store(table, now=None):
    now = now if now is not None else [NOW]
    return rs.TableStore(TABLE_URL, http=table, token=lambda: "bearer-that-must-not-be-logged", clock=lambda: now[0])


def _fill(table, expired=0, live=0, kind="family", prefix=""):
    for i in range(expired):
        table.write(kind, f"{prefix}old-{i:05d}", NOW - 60 - i)
    for i in range(live):
        table.write(kind, f"{prefix}live-{i:05d}", NOW + 3600)


class _Log:
    def __init__(self):
        self.lines = []

    def __call__(self, event, **fields):
        self.lines.append((event, {k: v for k, v in fields.items() if v is not None}))


@pytest.fixture(autouse=True)
def _no_timer_left_behind(monkeypatch):
    monkeypatch.delenv(ts.FLAG, raising=False)
    monkeypatch.setattr(ts, "_timer", None)


# ------------------------------------------------------------------ the timer sweeps with no put ----------------

def test_the_timer_sweeps_expired_records_with_no_put():
    table, now = _Table(), [NOW]
    store = _store(table, now)
    _fill(table, expired=3, live=2)
    table.write("consent", "kept-for-good", 0)                               # no expiry: never swept
    table.write("txn", "old-txn", NOW - 1)
    table.write("op", "old-op", NOW - 1)
    slept, log = [], _Log()
    ts.loop(store, sleep=slept.append, uniform=lambda a, b: b, rounds=2, log=log)
    assert sorted(table.rows) == [("consent", "kept-for-good"), ("family", "live-00000"), ("family", "live-00001")]
    assert {m for m, _, _ in table.calls} == {"GET", "DELETE"}               # no put, no insert: nothing started it but the timer
    assert slept == [ts.FIRST + ts.JITTER, ts.EVERY + ts.JITTER]
    assert log.lines == [("sweep", {"deleted": 5, "kinds": {"family": 3, "op": 1, "txn": 1}})]   # the second run found nothing


def test_the_waits_are_the_interval_plus_a_jitter_drawn_each_time():
    draws = iter([0.0, 17.5, 120.0, 3.0])
    asked, slept = [], []

    def uniform(a, b):
        asked.append((a, b))
        return next(draws)

    ts.loop(_store(_Table()), sleep=slept.append, uniform=uniform, rounds=3, log=_Log())
    assert slept == [ts.FIRST, ts.EVERY + 17.5, ts.EVERY + 120.0]
    assert set(asked) == {(0, ts.JITTER)} and len(asked) == 4
    assert ts.EVERY == rs.PURGE_EVERY and 0 < ts.JITTER < ts.EVERY and ts.FIRST >= 60


def test_it_asks_for_the_rows_the_put_sweep_asks_for_and_deletes_by_etag():
    table = _Table()
    store = _store(table)
    _fill(table, expired=1)
    etag = table.rows[("family", "old-00000")]["etag"]
    seen = []
    inner = table.__call__

    def http(method, url, headers=None, data=None, params=None):
        seen.append((method, url, dict(headers or {}), dict(params or {})))
        return inner(method, url, headers=headers, data=data, params=params)

    store._http = http
    out = ts.sweep_once(store)
    assert out == {"deleted": {"family": 1}, "gone": 0, "changed": 0, "failed": {}, "capped": False}
    listings = [p for m, u, _, p in seen if u.endswith("()")]
    assert [p["$filter"] for p in listings] == [ts.expired_filter(k, NOW) for k in rs.KINDS]
    assert all(p["$top"] == str(rs.PURGE_BATCH) and p["$select"] == "PartitionKey,RowKey,exp" for p in listings)
    deletes = [(u, h) for m, u, h, _ in seen if m == "DELETE"]
    assert len(deletes) == 1 and deletes[0][1]["If-Match"] == etag           # the version it saw, never "*"
    # the same filter TableStore._purge sends: one source of truth would be a change to a protected file, so it is pinned
    del seen[:]
    table.write("family", "again", NOW - 5)
    store._purge(NOW)
    assert [p["$filter"] for m, u, _, p in seen if u.endswith("()")] == [ts.expired_filter(k, NOW) for k in rs.KINDS]


def test_the_put_sweep_still_runs_with_the_timer_on(monkeypatch):
    monkeypatch.setenv(ts.FLAG, "1")
    table, now = _Table(), [NOW]
    store = _store(table, now)
    _fill(table, expired=2)
    started = []

    class _Thread:
        def __init__(self, target, args=(), **kw):
            self.target, self.args, self.kw = target, args, kw

        def start(self):
            started.append(self.kw.get("name"))
            self.target(*self.args)

    monkeypatch.setattr(rs.threading, "Thread", _Thread)
    now[0] += rs.PURGE_EVERY
    table.write("family", "old-00000", NOW - 60), table.write("family", "old-00001", NOW - 61)
    store.put("txn", "a-new-sign-in", {"req": {}}, ttl=reg.TXN_TTL)
    assert started == ["registration-purge"] and table.count("family") == 0


def test_in_memory_the_timer_drops_expired_records_that_nothing_looked_up():
    now = [NOW]
    store = rs.MemoryStore(clock=lambda: now[0])
    store.put("family", "line-1", {"rt": "sealed"}, ttl=reg.FAMILY_TTL)
    store.put("family", "line-2", {"rt": "sealed"}, ttl=reg.FAMILY_TTL + 3600)
    store.put("consent", "c", {})
    now[0] += reg.FAMILY_TTL + 1
    log = _Log()
    out = ts.run(store, log=log)
    assert out["deleted"] == {"family": 1} and not out["failed"]
    assert sorted(store._rows) == [("consent", "c"), ("family", "line-2")]
    assert log.lines == [("sweep", {"deleted": 1, "kinds": {"family": 1}})]
    assert ts.sweep_once(object()) == {"deleted": {}, "gone": 0, "changed": 0, "failed": {}, "capped": False}


# ------------------------------------------------------------------ failures: logged by type, the loop goes on ---

def _no_content(text: str) -> None:
    for secret in (SECRET_KEY, SECRET_DATA, "bearer-that-must-not-be-logged", "AuthorizationPermissionMismatch",
                   "denied for", "acct.table.core.windows.net", "W/\"v"):
        assert secret not in text, secret


def test_a_refused_listing_is_logged_by_status_and_count_without_content(capsys):
    table = _Table()
    store = _store(table)
    table.write("family", SECRET_KEY, NOW - 60)
    table.fail_listing = 403
    out = ts.run(store)                                                    # the real log: one JSON line on stdout
    assert out["failed"] == {"http_403": 1} and not out["deleted"]
    assert len([c for c in table.calls if c[1].endswith("()")]) == 1       # refused once: the other kinds are not asked
    printed = capsys.readouterr()
    lines = [json.loads(line) for line in printed.out.splitlines()]
    assert lines == [{"event": "krusgraph.client_registration.sweep_failed", "count": 1, "errors": {"http_403": 1}}]
    _no_content(printed.out + printed.err)
    assert ("family", SECRET_KEY) in table.rows                            # left for the next run


def test_an_exception_is_logged_by_its_type_only_and_the_loop_goes_on(capsys):
    table = _Table()
    store = _store(table)
    table.write("family", SECRET_KEY, NOW - 60)
    table.write("family", "old-2", NOW - 60)
    table.raise_on_delete = rs.StoreError(f"could not delete {SECRET_KEY} holding {SECRET_DATA}")
    slept = []

    def sleep(seconds):
        slept.append(seconds)
        if len(slept) == 3:                                                # the table answers again before the third run
            table.raise_on_delete = None

    ts.loop(store, sleep=sleep, uniform=lambda a, b: 0.0, rounds=3)
    assert len(slept) == 3 and table.count("family") == 0                  # two failed runs did not end the loop
    printed = capsys.readouterr()
    lines = [json.loads(line) for line in printed.out.splitlines()]
    failed = {"event": "krusgraph.client_registration.sweep_failed", "count": 2, "errors": {"StoreError": 2}}
    assert lines == [failed, failed, {"event": "krusgraph.client_registration.sweep", "deleted": 2, "kinds": {"family": 2}}]
    _no_content(printed.out + printed.err)


def test_a_run_that_cannot_even_start_is_logged_and_does_not_raise(capsys):
    def no_token():
        raise RuntimeError(f"identity endpoint said {SECRET_DATA}")

    store = rs.TableStore(TABLE_URL, http=_Table(), token=no_token, clock=lambda: NOW)
    out = ts.run(store)
    assert out["failed"] == {"RuntimeError": 1}
    printed = capsys.readouterr()
    assert json.loads(printed.out) == {"event": "krusgraph.client_registration.sweep_failed", "count": 1,
                                       "errors": {"RuntimeError": 1}}
    _no_content(printed.out + printed.err)

    class Broken:                                                          # not even a clock: run() still answers
        pass

    def boom(*a, **k):
        raise ValueError(SECRET_KEY)

    import fabric_backend.token_sweep as mod
    original = mod.sweep_once
    mod.sweep_once = boom
    try:
        assert ts.run(Broken()) is None
    finally:
        mod.sweep_once = original
    printed = capsys.readouterr()
    assert json.loads(printed.out)["errors"] == {"ValueError": 1}
    _no_content(printed.out + printed.err)

    def broken_log(event, **fields):
        raise OSError("stdout is closed")

    table = _Table()
    table.fail_listing = 500
    assert ts.run(_store(table), log=broken_log)["failed"] == {"http_500": 1}      # a log that fails does not stop it either


def test_deletes_that_are_refused_are_counted_and_stop_the_run_after_one_batch():
    table = _Table()
    store = _store(table)
    _fill(table, expired=rs.PURGE_BATCH + 50)
    table.fail_delete = 403
    log = _Log()
    out = ts.run(store, log=log)
    assert out["failed"] == {"http_403": rs.PURGE_BATCH} and not out["deleted"] and not out["capped"]
    listings = [c[2]["$filter"] for c in table.calls if c[1].endswith("()")]
    assert sum("'family'" in f for f in listings) == 1                     # a whole batch got nowhere: it does not spin
    assert listings[-1] == ts.expired_filter("family", NOW)                # nor does it go on to the kinds after it
    assert log.lines == [("sweep_failed", {"count": rs.PURGE_BATCH, "errors": {"http_403": rs.PURGE_BATCH}})]
    assert table.count("family") == rs.PURGE_BATCH + 50


def test_the_log_fields_are_counts_kinds_and_type_names_only():
    table = _Table()
    store = _store(table)
    _fill(table, expired=3, prefix=SECRET_KEY)
    log = _Log()
    ts.run(store, log=log)
    assert log.lines == [("sweep", {"deleted": 3, "kinds": {"family": 3}})]
    fields = log.lines[0][1]
    assert set(fields["kinds"]) <= set(rs.KINDS) and all(isinstance(v, int) for v in fields["kinds"].values())
    _no_content(json.dumps(log.lines))


# ------------------------------------------------------------------ the switch ----------------------------------

class _FakeThread:
    made: list = []

    def __init__(self, target=None, args=(), name=None, daemon=None):
        self.target, self.args, self.name, self.daemon, self.started = target, args, name, daemon, False
        _FakeThread.made.append(self)

    def start(self):
        self.started = True

    def is_alive(self):
        return self.started


@pytest.fixture
def threads(monkeypatch):
    _FakeThread.made = []
    monkeypatch.setattr(ts.threading, "Thread", _FakeThread)
    return _FakeThread.made


@pytest.mark.parametrize("value", [None, "", "0", "off", "false", "no", "2", "timer"])
def test_switch_off_starts_no_task(monkeypatch, threads, value):
    if value is not None:
        monkeypatch.setenv(ts.FLAG, value)
    monkeypatch.setenv("KRUSGRAPH_REGISTRATION_STORE", TABLE_URL)
    table = _Table()
    assert ts.enabled() is False
    assert ts.start(_store(table)) is False and ts.start() is False
    assert threads == [] and ts._timer is None and table.calls == []


def test_switch_on_starts_one_daemon_thread_per_process(monkeypatch, threads):
    monkeypatch.setenv(ts.FLAG, "1")
    store = _store(_Table())
    assert ts.enabled() and ts.start(store) is True
    (thread,) = threads
    assert thread.daemon is True and thread.started and thread.name == "krusgraph-token-sweep"
    assert thread.target is ts.loop and thread.args == (store,)
    assert ts.start(store) is False and len(threads) == 1                  # already running: not a second one


def test_switch_on_without_a_layer_sweeps_the_table_the_setting_names_or_nothing(monkeypatch, threads):
    monkeypatch.setenv(ts.FLAG, "on")
    monkeypatch.delenv("KRUSGRAPH_REGISTRATION_STORE", raising=False)
    assert ts.start() is False
    monkeypatch.setenv("KRUSGRAPH_REGISTRATION_STORE", "memory")           # a new MemoryStore would hold nothing to sweep
    assert ts.start() is False
    monkeypatch.setenv("KRUSGRAPH_REGISTRATION_STORE", "/var/lib/tokens.json")
    assert ts.start() is False and threads == []
    monkeypatch.setenv("KRUSGRAPH_REGISTRATION_STORE", TABLE_URL)
    assert ts.start() is True
    assert isinstance(threads[0].args[0], rs.TableStore) and threads[0].args[0].base == TABLE_URL


def test_the_server_starts_it_once_next_to_the_sign_in_layer_and_nowhere_else():
    src = (ROOT / "fabric_backend" / "server.py").read_text(encoding="utf-8")
    assert src.count("_token_sweep.start(") == 1 and src.count("import token_sweep") == 1
    assert "_token_sweep.start(layer.store if layer is not None else None)" in src
    assert src.index("layer = _registration.install(cfg, auth.validator)") < src.index("_token_sweep.start(")
    store_src = (ROOT / "fabric_backend" / "registration_store.py").read_text(encoding="utf-8")
    assert "token_sweep" not in store_src and "KRUSGRAPH_TOKEN_SWEEP_TIMER" not in store_src   # the put sweep is as it was


# ------------------------------------------------------------------ batches and the cap -------------------------

def test_one_run_drains_more_than_a_batch():
    table = _Table()
    store = _store(table)
    _fill(table, expired=2 * rs.PURGE_BATCH + 7, live=4)
    _fill(table, expired=rs.PURGE_BATCH, kind="txn")
    out = ts.sweep_once(store)
    assert out["deleted"] == {"family": 2 * rs.PURGE_BATCH + 7, "txn": rs.PURGE_BATCH} and not out["capped"]
    assert table.count() == 4 and not out["failed"]
    family = [c for c in table.calls if c[1].endswith("()") and "'family'" in c[2]["$filter"]]
    assert len(family) == 3                                                  # 200, 200, 7: the short batch ends the kind


def test_the_batch_loop_stops_at_the_cap_and_the_next_run_goes_on():
    table = _Table()
    store = _store(table)
    total, cap = 2 * rs.PURGE_BATCH + 50, rs.PURGE_BATCH + 10
    _fill(table, expired=total)
    log = _Log()
    out = ts.sweep_once(store, cap=cap)
    assert out["deleted"] == {"family": cap} and out["capped"] is True
    assert table.count("family") == total - cap and len(table.deleted) == cap
    tops = [c[2]["$top"] for c in table.calls if c[1].endswith("()")]
    assert tops[-2:] == [str(rs.PURGE_BATCH), "10"]                         # the last batch asks only for what the cap leaves
    assert not any("'consent'" in c[2]["$filter"] for c in table.calls if c[1].endswith("()"))   # no later kind after the cap
    out = ts.sweep_once(store, cap=cap)
    assert out["capped"] is True and table.count("family") == total - 2 * cap
    assert ts.sweep_once(store, cap=cap)["capped"] is False and table.count("family") == 0
    assert ts.sweep_once(store, cap=0) == {"deleted": {}, "gone": 0, "changed": 0, "failed": {}, "capped": True}
    assert ts.RUN_CAP >= 10 * rs.PURGE_BATCH
    monkey = pytest.MonkeyPatch()
    try:
        monkey.setattr(ts, "RUN_CAP", 3)                                     # run() logs that it stopped at the cap
        _fill(table, expired=5)
        ts.run(store, log=log)
        ts.run(store, log=log)
    finally:
        monkey.undo()
    assert log.lines == [("sweep", {"deleted": 3, "kinds": {"family": 3}, "capped": True}),
                         ("sweep", {"deleted": 2, "kinds": {"family": 2}})]


def test_the_cap_in_memory():
    now = [NOW]
    store = rs.MemoryStore(clock=lambda: now[0])
    for i in range(6):
        store.put("txn", f"t{i}", {}, ttl=10)
    now[0] += 11
    out = ts.sweep_once(store, cap=4)
    assert out["deleted"] == {"txn": 4} and out["capped"] is True and len(store._rows) == 2
    assert ts.sweep_once(store, cap=4)["capped"] is False and not store._rows


# ------------------------------------------------------------------ several replicas at once --------------------

def test_concurrent_sweeps_delete_each_expired_record_once_and_no_live_one():
    table = _Table()
    expired, live, replicas = 3 * rs.PURGE_BATCH + 33, 25, 4
    _fill(table, expired=expired, live=live)
    _fill(table, expired=40, kind="code")
    stores = [_store(table) for _ in range(replicas)]                       # one TableStore per replica, one table
    gate, results, errors = threading.Barrier(replicas), [], []

    def work(store):
        try:
            gate.wait(timeout=10)
            results.append(ts.sweep_once(store))
        except Exception as e:  # noqa: BLE001
            errors.append(e)

    workers = [threading.Thread(target=work, args=(s,)) for s in stores]
    [w.start() for w in workers]
    [w.join(timeout=60) for w in workers]
    assert not errors and len(results) == replicas
    assert sorted(table.rows) == [("family", f"live-{i:05d}") for i in range(live)]
    assert len(table.deleted) == len(set(table.deleted)) == expired + 40     # each one deleted exactly once
    assert sum(sum(r["deleted"].values()) for r in results) == expired + 40  # and counted once
    assert all(r["failed"] == {} and r["changed"] == 0 for r in results)     # a 404 from the other replica is not a failure
    deletes = sum(1 for c in table.calls if c[0] == "DELETE")
    assert sum(r["gone"] for r in results) == deletes - (expired + 40)


def test_a_record_written_again_after_the_listing_is_not_deleted():
    table = _Table()
    store = _store(table)
    _fill(table, expired=3)

    def renew(hits):                                                       # between the listing and the delete
        table.write("family", "old-00001", NOW + 3600, "the-new-line")

    table.after_listing = renew
    log = _Log()
    out = ts.run(store, log=log)
    assert out["deleted"] == {"family": 2} and out["changed"] == 1 and not out["failed"]
    assert list(table.rows) == [("family", "old-00001")] and "the-new-line" in table.rows[("family", "old-00001")]["data"]
    assert log.lines == [("sweep", {"deleted": 2, "kinds": {"family": 2}, "changed": 1})]


def test_a_record_another_replica_deleted_first_counts_as_gone():
    table = _Table()
    store = _store(table)
    _fill(table, expired=2)

    def other_replica(hits):
        with table.lock:
            del table.rows[("family", "old-00000")]

    table.after_listing = other_replica
    out = ts.sweep_once(store)
    assert out == {"deleted": {"family": 1}, "gone": 1, "changed": 0, "failed": {}, "capped": False}
    assert ts.sweep_once(store) == {"deleted": {}, "gone": 0, "changed": 0, "failed": {}, "capped": False}   # idempotent


# ------------------------------------------------------------------ the texts -----------------------------------

def flat(path: str) -> str:
    return re.sub(r"\s+", " ", (ROOT / path).read_text(encoding="utf-8"))


def test_the_texts_give_both_modes_with_the_modules_figures():
    low, high = ts.EVERY // 60, (ts.EVERY + ts.JITTER) // 60
    assert (low, high, ts.RUN_CAP) == (10, 12, 5000)
    for path in ("SECURITY.md", "docs/SECURITY.md", "docs/TRUST.md"):
        text = flat(path)
        assert "`KRUSGRAPH_TOKEN_SWEEP_TIMER=1`" in text, path
        assert f"every {low} to {high} minutes" in text, path
        assert "off by default" in text, path
        assert f"at most once every {rs.PURGE_EVERY // 60} minutes per replica" in text, path      # the mode without it, as before
    security = flat("docs/SECURITY.md")
    assert f"{ts.RUN_CAP:,}".replace(",", " ") + " deletions a run" in security and "`token_sweep.py`" in security
    assert "is not built" not in security
    ops = flat("docs/OPERATIONS.md")
    assert "| `KRUSGRAPH_TOKEN_SWEEP_TIMER` | `0` |" in ops and "sweep_failed" in ops
    assert "SWEEP1" in flat("docs/LIVE-TEST.md")


def _privacy(monkeypatch, timer: bool, registration: bool = True) -> str:
    from fabric_backend import pages
    monkeypatch.setenv("MCP_PUBLIC_URL", "https://mcp.example.com/mcp")
    monkeypatch.setenv("KRUSGRAPH_CLIENT_REGISTRATION", "1" if registration else "0")
    if timer:
        monkeypatch.setenv(ts.FLAG, "1")
    else:
        monkeypatch.delenv(ts.FLAG, raising=False)
    reg.set_installed(None)
    return re.sub(r"\s+", " ", pages.privacy_md())


PUT_ONLY = ("The record is deleted by a sweep for expired records, which runs when someone signs in at "
            "mcp.example.com/mcp/connect and not on a timer; until it has run, the record can stay, encrypted and unused, "
            "past the 90 days. In the table below,")
ON_TIMER = ("The record is deleted by a sweep for expired records, which runs on a timer, every 10 to 12 minutes, and "
            "when someone signs in at mcp.example.com/mcp/connect; until one has run, the record can stay, encrypted and "
            "unused, past the 90 days. In the table below,")


def test_the_privacy_page_follows_the_switch(monkeypatch):
    off = _privacy(monkeypatch, timer=False)
    assert PUT_ONLY in off and "runs on a timer" not in off                # as before this round
    on = _privacy(monkeypatch, timer=True)
    assert ON_TIMER in on and "and not on a timer" not in on
    assert on.replace(ON_TIMER, PUT_ONLY) == off                           # that sentence is the only difference
    none = _privacy(monkeypatch, timer=True, registration=False)           # no sign-in records, so no sweep to describe
    assert "sweep for expired records" not in none
    assert none == _privacy(monkeypatch, timer=False, registration=False)
    assert "{{" not in on + off + none


def test_the_trust_page_follows_the_switch(monkeypatch):
    from fabric_backend import pages
    monkeypatch.setenv("MCP_PUBLIC_URL", "https://mcp.example.com/mcp")
    put_only = "deleted by a sweep after that, which starts when a new sign-in record is written and not on a timer. A Claude"
    on_timer = ("deleted by a sweep after that, which runs on a timer, every 10 to 12 minutes, and when a new sign-in record "
                "is written. A Claude")
    monkeypatch.delenv(ts.FLAG, raising=False)
    off = pages.trust_md()
    monkeypatch.setenv(ts.FLAG, "1")
    on = pages.trust_md()
    assert put_only in off and on_timer in on and on.replace(on_timer, put_only) == off and "{{" not in on + off
    assert ("which starts when a new sign-in record is written and, only with `KRUSGRAPH_TOKEN_SWEEP_TIMER=1` (off by default), "
            "also on a timer, every 10 to 12 minutes per replica |") in flat("docs/TRUST-PACK.md")
