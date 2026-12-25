"""Round SWEEP1 (25 December 2026): the sweep for expired sign-in records on a timer. Off unless
KRUSGRAPH_TOKEN_SWEEP_TIMER=1; off, nothing here runs and no thread is started.

Why: registration_store.TableStore deletes expired records only in `_purge`, which a `put` of a new record starts, at
most every PURGE_EVERY seconds per replica, for PURGE_BATCH records of a kind, and which says nothing when it fails
(round TOKEN2 wrote that down). With no new sign-in, an expired encrypted record stays in the table.

With the switch on, each replica also runs a sweep in a daemon thread of its own (the pattern of
billing.start_sweeper): the first between FIRST and FIRST + JITTER seconds after the server starts, then every EVERY
seconds plus up to JITTER more, drawn anew each time so that replicas drift apart. The sweep that a `put` starts is
unchanged and still runs.

One run (`sweep_once`) asks the table for the same rows `_purge` asks for (the kind, an expiry, and the expiry in the
past: `expired_filter`), PURGE_BATCH at a time, and deletes each with the ETag the listing gave (If-Match), so only the
expired version it saw is deleted: a record written again in between has another ETag and answers 412, and one that
another replica's sweep or a request already deleted answers 404. Both are fine and neither is an error, which is what
makes the sweep safe to run on every replica at once. It asks again until a kind has no expired rows left, and stops
for this run once RUN_CAP deletions were tried (the next run goes on), when the listing is refused, or when a whole
batch got nowhere.

Two log lines, each one JSON line on stdout through registration.log: `sweep` with counts per kind when a run deleted
something, and `sweep_failed` with the failures as {exception type or "http_<status>": count} when something failed.
Counts, kinds and type names only: never a record's key or content, a token, a key or an error's text.

With KRUSGRAPH_REGISTRATION_STORE=memory the timer drops the expired records of the MemoryStore the sign-in layer uses.
Nothing here calls Fabric. Not run against the table at krusgraph.com (docs/LIVE-TEST.md).
"""
from __future__ import annotations

import os
import random
import threading
import time

from . import registration_store as rs

FLAG = "KRUSGRAPH_TOKEN_SWEEP_TIMER"
EVERY = rs.PURGE_EVERY                # seconds between two timer sweeps, per replica, before the jitter
JITTER = 120                          # up to this many seconds more before each sweep, drawn anew every time
FIRST = 60                            # the first sweep waits this long (plus the jitter) after the server starts
RUN_CAP = 5000                        # at most this many deletions tried in one run, all kinds together

_timer: threading.Thread | None = None


def enabled() -> bool:
    return os.environ.get(FLAG, "").strip().lower() in {"1", "true", "yes", "on"}


def expired_filter(kind: str, now: float) -> str:
    """The rows TableStore._purge asks for: of this kind, with an expiry, and that expiry before `now`."""
    return f"PartitionKey eq '{kind}' and exp gt 0L and exp lt {int(now)}L"


def _new_result() -> dict:
    return {"deleted": {}, "gone": 0, "changed": 0, "failed": {}, "capped": False}


def _count(into: dict, name: str) -> None:
    into[name] = into.get(name, 0) + 1


def _status(r) -> str:
    code = getattr(r, "status_code", None)
    return f"http_{code}" if isinstance(code, int) else "http_unknown"


def _sweep_table(store, now: float, cap: int) -> dict:
    out, left = _new_result(), max(0, int(cap))
    for kind in rs.KINDS:
        while left > 0:
            top = min(rs.PURGE_BATCH, left)
            try:
                r = store._request("GET", f"{store.base}()", store._headers(Accept="application/json;odata=minimalmetadata"),
                                   params={"$filter": expired_filter(kind, now), "$select": "PartitionKey,RowKey,exp",
                                           "$top": str(top)})
                rows = ((r.json() or {}).get("value") or [])[:top] if r.status_code == 200 else None
            except Exception as e:  # noqa: BLE001 — counted by type; the next run tries again
                _count(out["failed"], type(e).__name__)
                return out
            if rows is None:                                 # the listing was refused: no point in asking for the next kind
                _count(out["failed"], _status(r))
                return out
            moved = 0
            for row in rows:
                if not (isinstance(row, dict) and row.get("RowKey") and row.get("odata.etag")):
                    continue
                left -= 1
                try:                                         # only the expired version the listing saw, never a newer one
                    d = store._request("DELETE", store._url(kind, row["RowKey"]),
                                       store._headers(**{"If-Match": row["odata.etag"]}))
                    code = d.status_code
                except Exception as e:  # noqa: BLE001
                    _count(out["failed"], type(e).__name__)
                    continue
                if code == 204:
                    _count(out["deleted"], kind)
                elif code == 404:                            # another replica's sweep, or a request, deleted it first
                    out["gone"] += 1
                elif code == 412:                            # written again since the listing: no longer the expired version
                    out["changed"] += 1
                else:
                    _count(out["failed"], _status(d))
                    continue
                moved += 1
            if len(rows) < top:                              # this kind is drained
                break
            if not moved:                                    # a full batch and none of it went: stop, the next run tries again
                return out
    out["capped"] = left <= 0
    return out


def _sweep_memory(store, now: float, cap: int) -> dict:
    out = _new_result()
    with store._lock:
        expired = [k for k, row in store._rows.items() if row[1] and row[1] <= now]
        for k in expired[:max(0, int(cap))]:
            del store._rows[k]
            _count(out["deleted"], k[0])
        out["capped"] = len(expired) > max(0, int(cap))
    return out


def sweep_once(store, now: float | None = None, cap: int | None = None) -> dict:
    """One run over `store`: {"deleted": {kind: count}, "gone", "changed", "failed": {type: count}, "capped"}.
    `capped` says the run stopped at `cap` (RUN_CAP unless given) with expired records possibly left."""
    if not isinstance(store, (rs.TableStore, rs.MemoryStore)):
        return _new_result()
    now = store.clock() if now is None else now
    cap = RUN_CAP if cap is None else cap
    return _sweep_table(store, now, cap) if isinstance(store, rs.TableStore) else _sweep_memory(store, now, cap)


def run(store, log=None) -> dict | None:
    """One run with its log lines; never raises, so the timer's loop goes on whatever a run meets."""
    if log is None:
        from .registration import log
    try:
        out = sweep_once(store)
    except Exception as e:  # noqa: BLE001 — logged by type; the next run tries again
        out = None
        failed = {type(e).__name__: 1}
    else:
        failed = out["failed"]
        deleted = sum(out["deleted"].values())
        if deleted:
            log("sweep", deleted=deleted, kinds=dict(sorted(out["deleted"].items())), gone=out["gone"] or None,
                changed=out["changed"] or None, capped=True if out["capped"] else None)
    if failed:
        try:
            log("sweep_failed", count=sum(failed.values()), errors=dict(sorted(failed.items())))
        except Exception:  # noqa: BLE001 — a log line that cannot be written must not stop the timer
            pass
    return out


def loop(store, sleep=time.sleep, uniform=random.uniform, rounds: int | None = None, log=None) -> None:
    """Wait, sweep, wait, sweep. `rounds` ends it after that many sweeps (tests); None runs for the process's life."""
    wait = FIRST + uniform(0, JITTER)
    done = 0
    while rounds is None or done < rounds:
        sleep(wait)
        run(store, log=log)
        done += 1
        wait = EVERY + uniform(0, JITTER)


def _store_from_env():
    """The table KRUSGRAPH_REGISTRATION_STORE names, when the sign-in layer handed over no store of its own (the
    table also holds the editor's operations and the guided chat's decisions). None for `memory`, unset or malformed."""
    raw = os.environ.get("KRUSGRAPH_REGISTRATION_STORE", "").strip()
    if not raw or raw.lower() == "memory":
        return None
    try:
        return rs.TableStore(raw)
    except ValueError:
        return None


def start(store=None) -> bool:
    """Start the timer's daemon thread, once per process. False, and nothing started, when the switch is off, when
    there is no store to sweep, or when the thread already runs. Called by server.build_app."""
    global _timer
    if not enabled():
        return False
    if _timer is not None and _timer.is_alive():
        return False
    store = store if store is not None else _store_from_env()
    if store is None:
        return False
    _timer = threading.Thread(target=loop, args=(store,), name="krusgraph-token-sweep", daemon=True)
    _timer.start()
    return True
