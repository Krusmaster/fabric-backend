"""Suspend the demo Fabric capacity after a quiet spell (round CA1): `python -m fabric_backend.capacity_idle`.

Run every 10 minutes by an Azure Container Apps job with the container app's image and managed identity
(deploy/demo-capacity-job.sh, docs/DEMO-CAPACITY-ON-DEMAND.md), because the app scales to zero and a timer inside it
would stop with it. One run reads and decides once, prints one JSON line and ends:

- KRUSGRAPH_DEMO_CAPACITY_ID unset (or not a Fabric capacity's ARM id): nothing, "off".
- No shared store (KRUSGRAPH_REGISTRATION_STORE missing or `memory`): nothing. Without the app's own record of when
  the demo was last used, a suspend could stop a reviewer in the middle of a call.
- KRUSGRAPH_DEMO_CAPACITY_KEEP_AWAKE_UNTIL in the future: nothing (a demo is on).
- The capacity is not Active (already paused, starting, scaling...): nothing.
- A create that answered `started` is still within its time (record `inflight`), or a wake was sent in the last
  RESUME_LOCK seconds: nothing.
- No record of use yet: the record is written now and nothing is suspended; the idle time counts from this run.
- Last use less than KRUSGRAPH_DEMO_CAPACITY_IDLE_MINUTES ago (default 30): nothing.
- Otherwise: POST .../suspend on that one capacity.

Suspending stops everything on the capacity, also what someone runs directly in the Fabric portal there (a notebook,
a pipeline, a refresh): Krusgraph only sees its own calls. KEEP_AWAKE_UNTIL is the override for a demo.

Exit code 0 for every decision, 1 when Azure or the store could not be read or the suspend was refused, so the job's
run shows as failed in the portal.
"""
from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime, timezone

from . import demo_capacity as dc


def _shared() -> bool:
    raw = os.environ.get("KRUSGRAPH_REGISTRATION_STORE", "").strip().lower()
    return bool(raw) and raw != "memory"


def decide(now: float | None = None, require_shared: bool = True) -> dict:
    """Read, decide and (when idle) suspend. The answer: {action: none | suspended, reason, ...}."""
    now = time.time() if now is None else now
    cfg = dc.config()
    if cfg is None:
        return {"action": "none", "reason": f"off: {dc.ENV_ID} is not set to a Fabric capacity's ARM resource id"}
    if require_shared and not _shared():
        return {"action": "none", "reason": "no shared store (KRUSGRAPH_REGISTRATION_STORE): the last use is not known"}
    keep = cfg.keep_until
    if keep and keep > datetime.fromtimestamp(now, timezone.utc):
        return {"action": "none", "reason": f"kept awake until {keep.isoformat()}"}
    state = dc.state(cfg, fresh=True)
    if state != "Active":
        return {"action": "none", "reason": f"the capacity is {state or 'in an unknown state'}", "state": state}
    store = dc.store()
    until = dc._at("inflight", "until")
    if until > now:
        return {"action": "none", "reason": "a create Krusgraph started is still in flight", "until": int(until)}
    if store.get(dc.KIND, "resume"):
        return {"action": "none", "reason": "a wake was sent a moment ago"}
    used = dc._at("used")
    if not used:
        store.put(dc.KIND, "used", {"at": now}, ttl=dc.USED_TTL)
        return {"action": "none", "reason": "no record of use yet; the idle time counts from now"}
    idle = now - used
    if idle < cfg.idle_minutes * 60:
        return {"action": "none", "reason": "used recently", "idle_minutes": round(idle / 60, 1),
                "limit_minutes": cfg.idle_minutes}
    dc.arm(cfg).suspend()
    store.delete(dc.KIND, "woken")
    return {"action": "suspended", "reason": "idle", "idle_minutes": round(idle / 60, 1), "limit_minutes": cfg.idle_minutes}


def main(argv=None) -> int:
    try:
        out = decide()
        code = 0
    except Exception as exc:  # noqa: BLE001 — one line in the job's log, never a token
        out, code = {"action": "error", "error": type(exc).__name__, "note": str(exc)[:300]}, 1
    print(json.dumps({"event": "demo_capacity.idle", **out}, default=str), flush=True)
    return code


if __name__ == "__main__":
    sys.exit(main())
