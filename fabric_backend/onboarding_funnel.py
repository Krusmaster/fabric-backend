"""ONB1 (18 December 2026): an onboarding funnel per organisation, for the admin page /app/admin/tenants.

Off unless KRUSGRAPH_ONBOARDING_FUNNEL=1. With the switch off nothing here is called by the server, nothing is read or
written, and the admin page and its API answer exactly as before (tests/test_onb1_onboarding.py locks that).

What is kept, per organisation (the Microsoft Entra tenant id, `tid`, of a validated token), and nothing else:

  first_sign_in_at        the day (YYYY-MM-DD, UTC) a sign-in of the tenant was first seen: the hosted MCP server's
                          sign-in callback (registration_flow.py), the /app sign-in (guided_app.py), the Krusgraph
                          item's first call (workload_api.py), or a tool call with a signed-in token (server.py)
  first_tool_ok_at        the day of the first tool call that answered without an error
  first_validate_plan_at  the day of the first `validate_plan` that answered without an error

Days only. Never a time of day, a user id, a name, an e-mail address, a workspace, item, table or column name, a row
value, or what was checked. A later step implies the earlier ones, so a missing earlier day is filled with the same
day: the funnel never counts more organisations at a later step than at an earlier one.

Where: the table the trials, the Marketplace rows and TENANT1's access rows already use (tenant_access.raw_store(),
KRUSGRAPH_ENTITLEMENTS_TABLE), under its own PartitionKey "onboarding", one row per tenant id (the RowKey, as in the
"trial" and "access" partitions). No row of any other partition is read or changed here.

Cheap: each replica remembers which (tenant, step) it has handled, so a tenant costs at most one read and one write
per step and replica; the write runs in a background thread, and a failure is logged by its type, never with the
tenant id, and never breaks the call it came from. Nothing is sent to anyone.
"""
from __future__ import annotations

import logging
import os
import re
import threading
import time

FLAG = "KRUSGRAPH_ONBOARDING_FUNNEL"
PARTITION = "onboarding"
# (step, field, label): in funnel order
STEPS = (("sign_in", "first_sign_in_at", "First sign-in seen"),
         ("tool_ok", "first_tool_ok_at", "First successful tool call"),
         ("validate_plan", "first_validate_plan_at", "First validate_plan"))
FIELDS = tuple(f for _, f, _ in STEPS)
CHECK_TOOL = "validate_plan"
MAX_REMEMBERED = 20000
_ON = {"1", "true", "yes", "on"}
_GUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")

log = logging.getLogger("krusgraph.onboarding")
_done: set[tuple[str, str]] = set()
_lock = threading.Lock()


def enabled(environ=None) -> bool:
    return (os.environ if environ is None else environ).get(FLAG, "").strip().lower() in _ON


def day_of(t: float) -> str:
    return time.strftime("%Y-%m-%d", time.gmtime(t))


def forget() -> None:
    """Tests: this replica has handled nothing yet."""
    with _lock:
        _done.clear()


def _store():
    from . import tenant_access
    return tenant_access.raw_store()


def _clean(row: dict | None) -> dict:
    return {k: v for k, v in (row or {}).items() if not str(k).startswith("_")}


def record(store, tid: str, step: str, now: float) -> bool:
    """Write the day of `step` (and of any earlier step not yet written) for one tenant. True when something was
    written, False when the row already had that day."""
    idx = [s for s, _, _ in STEPS].index(step)
    day = day_of(now)
    for _ in range(5):
        row, etag = store.get(PARTITION, tid)
        cur = _clean(row)
        missing = [f for _, f, _ in STEPS[:idx + 1] if not cur.get(f)]
        if not missing:
            return False
        new = {**cur, "PartitionKey": PARTITION, "RowKey": tid, **{f: day for f in missing}}
        if store.put(new, etag if row is not None else ""):
            return True
    raise RuntimeError("the onboarding row kept changing while it was written")


def _background(fn) -> None:
    threading.Thread(target=fn, daemon=True, name="krusgraph-onboarding").start()


def note(tid, step: str, clock=time.time) -> None:
    """One step seen for the tenant of a validated token. Does nothing with the switch off, without a tenant id, or
    when this replica already handled the tenant and step; else the row is read and written in a background thread.
    Never raises."""
    try:
        if not enabled() or step not in FIELDS_BY_STEP:
            return
        t = str(tid or "").strip().lower()
        if not _GUID.match(t):
            return
        with _lock:
            if (t, step) in _done:
                return
            if len(_done) >= MAX_REMEMBERED:
                _done.clear()
            _done.add((t, step))
        now = clock()

        def run():
            try:
                record(_store(), t, step, now)
            except Exception as e:  # noqa: BLE001 — logged by type only; the call it came from has already answered
                with _lock:
                    _done.discard((t, step))
                log.warning("onboarding day not written (%s)", type(e).__name__)
        _background(run)
    except Exception as e:  # noqa: BLE001 — counting never breaks a call
        log.warning("onboarding day not written (%s)", type(e).__name__)


FIELDS_BY_STEP = {s: f for s, f, _ in STEPS}


def after_call(tid, tool: str, ok: bool) -> None:
    """server.py, after a tool call with a signed-in tenant: the sign-in, and when it answered without an error the
    first successful call and, for validate_plan, the first check."""
    if not tid:
        return
    if ok and tool == CHECK_TOOL:
        note(tid, "validate_plan")
    elif ok:
        note(tid, "tool_ok")
    else:
        note(tid, "sign_in")


def report(store) -> dict:
    """The funnel for the admin page: how many organisations reached each step, and each organisation's days."""
    rows = []
    for r in store.query(PARTITION):
        tid = str(r.get("RowKey") or "").lower()
        if not _GUID.match(tid):
            continue
        rows.append({"tenant": tid, **{f: str(r.get(f) or "") for f in FIELDS}})
    rows.sort(key=lambda x: (x["first_sign_in_at"] or "9999", x["tenant"]))
    counts = [{"step": s, "label": label, "tenants": sum(1 for x in rows if x[f])} for s, f, label in STEPS]
    return {"steps": counts, "tenants": rows}
