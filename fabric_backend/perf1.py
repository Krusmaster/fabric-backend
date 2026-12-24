"""PERF1 (23 December 2026): less repeated work on the workload editor's requests.

The founder asked for the editor and its requests to do less waiting. What a request spends its time on was counted
locally (docs/PERF1.md: invented latencies for Fabric REST, the SQL login and each query; nothing here ran in Fabric):
the same source resolved two or three times, a second SQL login for the table-gap line of a review, and the key counts
of the plan made again by the check. This module holds the parts that remove that, in two groups.

Always on (the answers stay the same; only repeated reads are left out), inside one request of the routes in REUSE:
  - the source item (lakehouse, warehouse, SQL database) is resolved once per workspace, source and sign-in; a copy is
    handed out each time, and a lookup that fails or has no SQL endpoint yet is never kept;
  - one SQL connection per endpoint, database and token: a caller's close() gives it back to the request, the next
    caller in the same request reuses it, and every connection is closed when the request ends. Two callers at the
    same time (the dry run's outputs run in threads) each get their own, as before.

KRUSGRAPH_PERF1 (off by default; 1, on, true or yes turn it on), because it changes what is sent to Fabric:
  - gzip for the hosted editor's files (workload_host.py), compressed once per file and kept in memory;
  - connections kept between requests of the same sign-in for IDLE_SECONDS at most (POOL_MAX in all), instead of a new
    SQL login per request;
  - the plan's reads remembered between requests for MEMO_SECONDS: a review reads afresh and keeps the answers, a build
    step (dry run or Create) made soon after reuses them; with KRUSGRAPH_CREATE_FRESH (round SEC4c) a Create reads
    afresh before it writes and keeps what it read. Only answers made of numbers, or read from
    INFORMATION_SCHEMA (names and types), are kept: never a row value. A DDL statement (create views) forgets them;
  - the check's counting statements sent ahead, at most WORKERS at a time on their own connections, then counted in the
    usual order from what came back (prefetched_validate): the answer is the one the statements give, in the same order.

Nothing is kept on disk; everything is in this process's memory and is gone at a restart. No time is promised: these
remove waits that were counted, they do not set how long a request takes.
"""
from __future__ import annotations

import contextlib
import contextvars
import copy
import gzip
import hashlib
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor

SWITCH = "KRUSGRAPH_PERF1"
REUSE = ("schemas", "review", "check", "build")   # build: a dry run always; a Create only with the switch on
IDLE_SECONDS = 60.0
POOL_MAX = 8
MEMO_SECONDS = 120.0
MEMO_MAX = 32
WORKERS = 4

_SCOPE: contextvars.ContextVar = contextvars.ContextVar("krusgraph_perf1_scope", default=None)
_POOL_LOCK = threading.Lock()
_POOL: dict[tuple, list[tuple[object, float]]] = {}
_MEMO_LOCK = threading.Lock()
_MEMO: dict[tuple, tuple[float, dict]] = {}


def on() -> bool:
    return os.environ.get(SWITCH, "").strip().lower() in {"1", "on", "true", "yes"}


def _digest(token: str) -> str:
    return hashlib.sha256((token or "").encode("utf-8")).hexdigest()


# ------------------------------------------------------------------ the request's scope -----------------------------

@contextlib.contextmanager
def request_scope(where: str, req: dict | None = None):
    """The scope of one workload request. Without the switch only the read-only routes and a build's dry run get one;
    with it a Create's build step too. `memo` says what the plan's reads do between requests (switch on only): a review
    "fills" (reads afresh and keeps), a build "uses" (and keeps what it had to read), anything else does neither."""
    req = req or {}
    dry = req.get("dry_run") is True
    switch = on()
    if where not in REUSE or (where == "build" and not dry and not switch):
        yield None
        return
    memo = None
    if switch and where == "review":                     # a review always reads afresh, a sync's review too
        memo = "fill"
    elif switch and where == "build":
        from . import hardening_c as _hardening          # SEC4c: KRUSGRAPH_CREATE_FRESH, off by default
        memo = "fill" if (not dry and _hardening.create_fresh()) else "use"
    state = {"sources": {}, "idle": {}, "leased": [], "lock": threading.Lock(), "memo": memo, "pool": switch,
             "filled": set()}
    mark = _SCOPE.set(state)
    try:
        yield state
    finally:
        _SCOPE.reset(mark)
        _end(state)


def _end(state: dict) -> None:
    """Every connection of the request: back to the pool (switch on, given back by its caller) or closed."""
    with state["lock"]:
        idle = [(key, base) for key, bases in state["idle"].items() for base in bases]
        leased = list(state["leased"])
        state["idle"], state["leased"] = {}, []
    for key, base in idle:
        if state["pool"]:
            _pool_put(key, base)
        else:
            _close(base)
    for base in leased:                                 # never given back by its caller: closed, never pooled
        _close(base)


def _close(base) -> None:
    try:
        getattr(base, "close", lambda: None)()
    except Exception:  # noqa: BLE001 - the link may be gone already
        pass


# ------------------------------------------------------------------ the source, once per request --------------------

def source(workspace: str, name: str, headers: dict, resolve):
    """resolve(workspace, name, headers), once per request for the same arguments and sign-in; each caller gets its
    own copy. An error is raised again on the next try (nothing kept), and an item without an SQL endpoint yet is not
    kept, so a lakehouse still being provisioned is read again."""
    state = _SCOPE.get()
    if state is None:
        return resolve(workspace, name, headers)
    key = (workspace, name, _digest(str((headers or {}).get("Authorization", ""))))
    with state["lock"]:
        hit = state["sources"].get(key)
    if hit is not None:
        return copy.deepcopy(hit)
    item = resolve(workspace, name, headers)
    if isinstance(item, dict) and item.get("sql_host"):
        with state["lock"]:
            state["sources"][key] = copy.deepcopy(item)
    return item


# ------------------------------------------------------------------ connections -----------------------------------

def connection(item: dict, token: str, opener):
    """opener() is the platform's connect; inside a request scope the connection is leased: given back on close(),
    reused by the next caller of the same request (and, with the switch on, of a later request of the same sign-in)."""
    state = _SCOPE.get()
    if state is None:
        return opener()
    key = (str(item.get("sql_host") or ""), str(item.get("sql_db") or ""), _digest(token))
    with state["lock"]:
        bases = state["idle"].get(key) or []
        base = bases.pop() if bases else None
    if base is None and state["pool"]:
        base = _pool_take(key)
    if base is None:
        base = opener()
    with state["lock"]:
        state["leased"].append(base)
    return _lease(base, key, state, opener)


def _lease(base, key: tuple, state: dict, opener):
    """A connection that looks like the platform's (dialect, statement, close, retries) and runs on `base`."""
    start = getattr(base, "retries", 0)
    held = [True]

    def give_back() -> None:
        if not held[0]:
            return
        held[0] = False
        with state["lock"]:
            if base in state["leased"]:
                state["leased"].remove(base)
                state["idle"].setdefault(key, []).append(base)

    def again():
        """Used after close(): the platform's connection was used as it stood; here one is leased again (the same one if
        no other caller of the request took it meanwhile)."""
        nonlocal base, start
        with state["lock"]:
            bases = state["idle"].get(key) or []
            if base in bases:
                bases.remove(base)
                got = base
            else:
                got = bases.pop() if bases else None
        if got is None and state["pool"]:
            got = _pool_take(key)
        if got is None:
            got = opener()
        with state["lock"]:
            state["leased"].append(got)
        base, start = got, getattr(got, "retries", 0)
        held[0] = True

    def run(sql, *a, **k):
        if not held[0]:
            again()
        if a or k:
            return base(sql, *a, **k)
        memo = state.get("memo")
        if memo == "fill" and key not in state["filled"]:     # a review reads afresh: what was kept for it is dropped
            state["filled"].add(key)
            _memo_forget(key)
        if memo == "use":
            hit = _memo_get(key, sql)
            if hit is not None:
                return copy.deepcopy(hit)
        try:
            rows = base(sql)
        finally:
            run.retries = getattr(base, "retries", 0) - start
        if memo in ("fill", "use"):
            _memo_put(key, sql, rows)
        return rows

    def statement(sql: str) -> None:
        if not held[0]:
            again()
        _memo_forget(key)                               # DDL: what was remembered may no longer hold
        state["memo"] = None
        return base.statement(sql)

    run.dialect = getattr(base, "dialect", None)
    if hasattr(base, "statement"):
        run.statement = statement
    run.close = give_back
    run.retries = 0
    return run


def _pool_take(key: tuple):
    now = time.monotonic()
    stale = []
    with _POOL_LOCK:
        bases = _POOL.get(key) or []
        found = None
        while bases:
            base, since = bases.pop()
            if now - since <= IDLE_SECONDS:
                found = base
                break
            stale.append(base)
        if not bases:
            _POOL.pop(key, None)
    for base in stale:
        _close(base)
    return found


def _pool_put(key: tuple, base) -> None:
    now = time.monotonic()
    drop = []
    with _POOL_LOCK:
        for k in list(_POOL):                            # the idle ones past IDLE_SECONDS go first
            keep = [(b, t) for b, t in _POOL[k] if now - t <= IDLE_SECONDS]
            drop += [b for b, t in _POOL[k] if now - t > IDLE_SECONDS]
            if keep:
                _POOL[k] = keep
            else:
                _POOL.pop(k)
        if sum(len(v) for v in _POOL.values()) >= POOL_MAX:
            drop.append(base)
        else:
            _POOL.setdefault(key, []).append((base, now))
    for b in drop:
        _close(b)


def pool_clear() -> None:
    """Close every pooled connection (tests; a process that stops)."""
    with _POOL_LOCK:
        bases = [b for v in _POOL.values() for b, _ in v]
        _POOL.clear()
    for b in bases:
        _close(b)
    with _MEMO_LOCK:
        _MEMO.clear()


def pool_size() -> int:
    with _POOL_LOCK:
        return sum(len(v) for v in _POOL.values())


# ------------------------------------------------------------------ the plan's reads between requests ---------------

_FROM = re.compile(r"\b(?:FROM|JOIN)\s+(\S+)", re.I)
_META = re.compile(r"^\[?INFORMATION_SCHEMA\]?\.\[?[A-Z_]+\]?$", re.I)


def metadata_only(sql: str) -> bool:
    """SEC4b: one SELECT whose every FROM and JOIN reads an INFORMATION_SCHEMA view (names and types), and nothing
    else: not merely a statement that mentions the word."""
    text = sql.strip().rstrip(";")
    if not re.match(r"(?is)^select\b", text) or ";" in text:
        return False
    sources = _FROM.findall(text)
    return bool(sources) and all(_META.match(x) for x in sources)


def keepable(sql: str, rows) -> bool:
    """Only metadata (metadata_only: INFORMATION_SCHEMA, names and types) or answers made only of numbers are kept:
    never a row value."""
    if not isinstance(rows, list):
        return False
    if metadata_only(sql):
        return True
    for r in rows:
        if not isinstance(r, dict):
            return False
        for v in r.values():
            if v is not None and (isinstance(v, bool) or not isinstance(v, (int, float))):
                if type(v).__name__ != "Decimal":
                    return False
    return True


def _memo_get(key: tuple, sql: str):
    now = time.monotonic()
    with _MEMO_LOCK:
        got = _MEMO.get(key)
        if got is None:
            return None
        at, answers = got
        if now - at > MEMO_SECONDS:
            _MEMO.pop(key, None)
            return None
        return answers.get(sql)


def _memo_put(key: tuple, sql: str, rows) -> None:
    if not keepable(sql, rows):
        return
    now = time.monotonic()
    with _MEMO_LOCK:
        at, answers = _MEMO.get(key, (now, {}))
        if now - at > MEMO_SECONDS:
            at, answers = now, {}
        answers[sql] = copy.deepcopy(rows)
        _MEMO[key] = (at, answers)
        while len(_MEMO) > MEMO_MAX:
            _MEMO.pop(min(_MEMO, key=lambda k: _MEMO[k][0]))


def _memo_forget(key: tuple) -> None:
    with _MEMO_LOCK:
        _MEMO.pop(key, None)


def memo_fresh(key_item: dict, token: str) -> bool:
    """True when the plan's reads of this endpoint and sign-in are remembered (tests and the harness)."""
    key = (str(key_item.get("sql_host") or ""), str(key_item.get("sql_db") or ""), _digest(token))
    with _MEMO_LOCK:
        got = _MEMO.get(key)
    return bool(got) and time.monotonic() - got[0] <= MEMO_SECONDS


# ------------------------------------------------------------------ the check's statements, sent ahead --------------

class _Row(dict):
    """The answer of a statement in the dry pass: every key unique and every link holding (n = distinct = 1, nulls
    and orphans 0), so the dry pass names the statements the usual run will most likely send."""

    def get(self, k, default=None):
        name = str(k).lower()
        if any(w in name for w in ("null", "orphan", "duplicate", "unmatched", "missing", "bad", "failed")):
            return 0
        return 1

    def __getitem__(self, k):
        return self.get(k)


def predicted(validate, plan, execute, **kw) -> list[str]:
    """The statements `validate` would send, in order, if every key were unique and every link held. Runs nothing."""
    sent: list[str] = []

    def record(sql, *a, **k):
        sent.append(sql)
        return [_Row()]
    for name in ("dialect", "source_item"):
        if hasattr(execute, name):
            setattr(record, name, getattr(execute, name))
    try:
        validate(plan, record, **{k: v for k, v in kw.items() if k != "on_step"})
    except Exception:  # noqa: BLE001 - a dry pass that cannot finish predicts what it saw so far
        pass
    out, seen = [], set()
    for sql in sent:
        if sql not in seen:
            seen.add(sql)
            out.append(sql)
    return out


def prefetched_validate(validate, plan, execute, opener=None, workers: int = WORKERS, **kw):
    """validate(plan, execute, **kw), with the switch on: the statements it will most likely send are sent first, at
    most `workers` at a time (this connection and workers-1 more from opener()), then validate runs in its usual order
    and takes each answer from what came back (a statement that failed fails there, as it would have), or sends what was
    not predicted. Past the call's time budget no statement is started (budget.py); validate then says "not checked
    (time)" where it always did. Without the switch, or with no opener, it is validate(plan, execute, **kw)."""
    if not on() or opener is None or workers < 2:
        return validate(plan, execute, **kw)
    from . import budget as _budget
    known = getattr(execute, "remembers", None)                # server._within_call: already answered in this call
    todo = [sql for sql in predicted(validate, plan, execute, **kw) if not (known and known(sql))]
    if len(todo) < 2:
        return validate(plan, execute, **kw)
    results: dict[str, tuple[bool, object]] = {}
    lock = threading.Lock()
    queue = list(todo)

    def take():
        with lock:
            return queue.pop(0) if queue else None

    def worker(run):
        while True:
            if _budget.expired():
                return
            sql = take()
            if sql is None:
                return
            try:
                got = (True, run(sql))
            except Exception as e:  # noqa: BLE001 - kept, raised again where validate asks for it
                got = (False, e)
            with lock:
                results[sql] = got

    def extra_worker():
        try:
            run = opener()
        except Exception:  # noqa: BLE001 - one connection fewer: the others do the work
            return
        try:
            worker(run)
        finally:
            getattr(run, "close", lambda: None)()
    n = min(workers, len(todo))
    with ThreadPoolExecutor(max_workers=n, thread_name_prefix="perf1") as pool:
        futures = [pool.submit(contextvars.copy_context().run, worker, execute)]
        futures += [pool.submit(contextvars.copy_context().run, extra_worker) for _ in range(n - 1)]
        for f in futures:
            f.result()

    def replay(sql, *a, **k):
        if not a and not k:
            with lock:
                got = results.pop(sql, None)
            if got is not None:
                ok, value = got
                if ok:
                    return value
                raise value
        return execute(sql, *a, **k)
    for name in ("dialect", "source_item", "close", "statement"):
        if hasattr(execute, name):
            setattr(replay, name, getattr(execute, name))
    return validate(plan, replay, **kw)


__all__ = ["on", "SWITCH", "request_scope", "source", "connection", "keepable", "predicted", "prefetched_validate",
           "pool_clear", "pool_size", "memo_fresh"]


# ------------------------------------------------------------------ gzip (switch on) ----------------------------------

GZIP_TYPES = ("text/", "application/json", "application/javascript", "image/svg+xml")
GZIP_MIN = 1024
_GZ_LOCK = threading.Lock()
_GZ: dict[tuple, bytes] = {}
_GZ_MAX = 256


def accepts_gzip(accept_encoding: str) -> bool:
    """True when Accept-Encoding names gzip (or *) without q=0."""
    for part in (accept_encoding or "").lower().split(","):
        name, _, params = part.strip().partition(";")
        if name.strip() in ("gzip", "*"):
            q = params.replace(" ", "")
            if q.startswith("q="):
                try:
                    return float(q[2:]) > 0
                except ValueError:
                    return False
            return True
    return False


def compressible(content_type: str, size: int) -> bool:
    return size >= GZIP_MIN and any(str(content_type or "").startswith(t) for t in GZIP_TYPES)


def gzip_file(path, body: bytes) -> bytes:
    """The editor's file gzipped once (level 9) and kept in memory while it is unchanged (path, size, mtime)."""
    try:
        st = path.stat()
        key = (str(path), st.st_size, st.st_mtime_ns)
    except OSError:
        return gzip.compress(body, compresslevel=9, mtime=0)
    with _GZ_LOCK:
        hit = _GZ.get(key)
    if hit is not None:
        return hit
    out = gzip.compress(body, compresslevel=9, mtime=0)
    with _GZ_LOCK:
        if len(_GZ) >= _GZ_MAX:
            _GZ.clear()
        _GZ[key] = out
    return out


def vary(headers: dict, word: str = "Accept-Encoding") -> None:
    have = [v.strip() for v in str(headers.get("Vary", "")).split(",") if v.strip()]
    if word.lower() not in {v.lower() for v in have}:
        headers["Vary"] = ", ".join(have + [word])


def gzip_response(response, accept_encoding: str) -> None:
    """An engine answer (JSON) gzipped in place when the switch is on, the client takes gzip and it is worth it."""
    if not on() or not accepts_gzip(accept_encoding) or "content-encoding" in response.headers:
        return
    body = getattr(response, "body", None)
    if not isinstance(body, (bytes, bytearray)) or not compressible(response.headers.get("content-type", ""), len(body)):
        return
    packed = gzip.compress(bytes(body), compresslevel=6, mtime=0)
    response.body = packed
    response.headers["content-length"] = str(len(packed))
    response.headers["content-encoding"] = "gzip"
    have = [v.strip() for v in response.headers.get("vary", "").split(",") if v.strip()]
    if "accept-encoding" not in {v.lower() for v in have}:
        response.headers["vary"] = ", ".join(have + ["Accept-Encoding"])
