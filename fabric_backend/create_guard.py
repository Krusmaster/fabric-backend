"""2026-12-24, round DUP1: the engine refuses a second Create of an item while a step of an earlier Create of the same
item is still running. Behind the operator switch KRUSGRAPH_DUP1 (off by default; off, every answer is as before).

Why. Round POL2 put this check in the editor: before Create it reads the item's operations and, while a step of an
earlier Create still runs, sends nothing and offers Check and Continue (workload/Workload/app/items/ModelItem/
earlierCreate.ts). That does not help when the same Create reaches the engine from somewhere else: a second browser tab,
an editor older than POL2, or a direct caller of POST /workload/v1/build. The engine starts every step it is sent
(operations.start does not look at the item's other operations), and an item Fabric has not finished making is not yet
found by the "already built" check, so the step was sent to Fabric a second time.

The rule, for POST /workload/v1/build with dry_run false and an item_id (refresh_only and select_tables are not a
Create and are left alone):

- The item's latest Create is read from the operation store (operations.of_item, the same records the editor reads).
  A step of it is running when its state is running, waiting_capacity or pending_fabric (not done, not lost) and it
  started less than WINDOW seconds ago. A step past the window, or lost (no heartbeat for operations.LOST_AFTER), does
  not block: a crashed run never holds an item for good.
- Nothing running: the request goes on as before.
- The request belongs to that same Create (its create_id is the latest Create's) and none of the outputs it builds is
  running: it goes on. That is what POL2's Continue sends (the earlier create id; its running steps are read, never
  sent again), and what one Create's steps sent side by side look like.
- Otherwise (another Create, no create_id, or the same output again): nothing is sent to Fabric. The answer is kind
  earlier_create_running (HTTP 409) with plain words naming the step and when it started, a hint, and `earlier` (the
  latest Create's id and its running steps with their operation ids), which the editor turns into POL2's prompt.
- continue_create: true asks for POL2's Continue from a caller that does not know the earlier create id: the request is
  taken as a step of the earlier Create (its create_id becomes the earlier one, so the item's list is not replaced).
  When the output it builds is the one still running, nothing is sent and the answer is that step's operation
  (`continued`, `operation_id`, `status`; HTTP 202), to be read with POST /workload/v1/operation: never a second item of
  the same name.

Two requests at nearly the same moment: the check and a claim on the item are made under one lock per sign-in and item,
and the claim stays until the step's operation is recorded (background requests) or its answer is given (synchronous
requests), so of two requests only one goes on. That holds within one engine process. Across several replicas the
check reads the shared operation store, but the moment between the check and the record is not locked: two requests
landing on two replicas within that moment can both go on (the operation store has no compare-and-set on the item's
list for a new Create). The records are per sign-in (operations.owner_of), so two different people creating the same
item are not stopped by this either.
"""
from __future__ import annotations

import calendar
import os
import threading
import time

SWITCH = "KRUSGRAPH_DUP1"
KIND = "earlier_create_running"
WINDOW = 2 * 3600          # seconds: longer than one step can run (capacity waits about 20 min, two 20-min Fabric follows)
RUNNING = ("running", "waiting_capacity", "pending_fabric")
_ON = {"1", "true", "yes", "on"}

_lock = threading.Lock()
_item_locks: dict[str, threading.Lock] = {}
_lock_users: dict[str, int] = {}          # SEC4b: admissions holding or waiting on an item's lock
_claims: dict[str, list[dict]] = {}       # in-flight requests of this process, per sign-in and item


def enabled() -> bool:
    return os.environ.get(SWITCH, "").strip().lower() in _ON


def applies(where: str, req: dict) -> bool:
    """A Create step of a Krusgraph item, with the switch on."""
    return (where == "build" and enabled() and isinstance(req, dict) and not req.get("dry_run", True)
            and bool(req.get("item_id")) and not req.get("refresh_only") and not req.get("select_tables"))


def continue_flag(body: dict) -> dict:
    """build_request's continue_create, read only with the switch on (off: the key is ignored, as before)."""
    if not enabled() or not isinstance(body, dict) or body.get("continue_create") is None:
        return {}
    v = body["continue_create"]
    if not isinstance(v, bool):
        from .workload_api import BadRequest
        raise BadRequest("'continue_create' must be true or false (default false)")
    return {"continue_create": v} if v else {}


def _key(owner: str, item: str) -> str:
    return f"{owner}|{item}"


def _seconds(iso: str | None) -> float | None:
    try:
        return float(calendar.timegm(time.strptime(iso or "", "%Y-%m-%dT%H:%M:%SZ")))
    except ValueError:
        return None


def _outputs_of(req: dict) -> list[str]:
    if req.get("only"):
        return list(req["only"])
    if req.get("finish"):
        return []
    return [o["kind"] if isinstance(o, dict) else str(o) for o in req.get("outputs") or []]


def _running(owner: str, item: str, now: float) -> tuple[str | None, list[dict]]:
    """(the item's latest create id, its steps still running within the window), this process's claims included."""
    from . import operations
    listed = operations.of_item(item, owner)
    steps = []
    for op in listed.get("operations", []):
        if op.get("route") != "build" or op.get("status") not in RUNNING:
            continue
        at = _seconds(op.get("started"))
        if at is None or now - at > WINDOW:
            continue
        steps.append({"output": op.get("output"), "operation_id": op.get("operation_id") or op.get("id"),
                      "status": op.get("status"), "started": op.get("started"), "create": op.get("create")})
    create = listed.get("create")
    for c in _claims.get(_key(owner, item), []):
        create = c.get("create")                  # a claim is a step admitted after the list was read: the latest Create
        if c.get("operation_id") and any(s["operation_id"] == c["operation_id"] for s in steps):
            continue
        steps += [{"output": k, "operation_id": c.get("operation_id"), "status": "running", "started": c["started"],
                   "create": c.get("create")} for k in c["outputs"]]
    return create, steps


def _label(kind: str | None) -> str:
    from .workload_api import KINDS
    return KINDS.get(kind or "", {}).get("label", kind or "a step")


def refusal(create: str | None, steps: list[dict]) -> dict:
    first = min(steps, key=lambda s: s.get("started") or "")
    names = ", ".join(_label(s.get("output")) for s in steps)
    return {
        "error": (f"An earlier Create of this item is still running: {names} (started {first.get('started')} UTC, "
                  f"{first.get('status')}). Nothing was sent to Fabric, so no second item of the same name is made."),
        "kind": KIND,
        "hint": ("Read how it goes (POST /workload/v1/operation with the item_id, or the operation_id below), then send the "
                 "Create again once it has ended. To go on with the earlier Create instead, send its create_id, or "
                 "continue_create: true; a step still running is read, never sent again. A step that started more than "
                 f"{WINDOW // 3600} hours ago no longer holds the item."),
        "earlier": {"create_id": create,
                    "steps": [{k: s.get(k) for k in ("output", "operation_id", "status", "started")} for s in steps]},
    }


def _continued(step: dict) -> dict:
    return {"continued": True, "operation_id": step.get("operation_id"), "id": step.get("operation_id"),
            "route": "build", "status": step.get("status"), "started": step.get("started"), "output": step.get("output"),
            "create": step.get("create"),
            "words": (f"The earlier Create's {_label(step.get('output'))} step is still running; nothing was sent again. "
                      "Read it with POST /workload/v1/operation and this operation_id.")}


class Admission:
    """The guard's decision for one request: `answer` and `status` when it stops here, else a claim to release."""

    def __init__(self, owner: str, item: str, answer: dict | None = None, status: int = 200, claim: dict | None = None):
        self.owner, self.item, self.answer, self.status, self.claim = owner, item, answer, status, claim

    def started(self, op: dict | None) -> None:
        """A background step's operation is recorded: the claim now points at it."""
        if self.claim is not None and isinstance(op, dict):
            self.claim["operation_id"] = op.get("operation_id") or op.get("id")

    def release(self) -> None:
        if self.claim is None:
            return
        with _lock:
            left = [c for c in _claims.get(_key(self.owner, self.item), []) if c is not self.claim]
            if left:
                _claims[_key(self.owner, self.item)] = left
            else:
                _claims.pop(_key(self.owner, self.item), None)
        self.claim = None


def admit(owner: str, req: dict, now: float | None = None) -> Admission:
    """Check and claim under the item's lock. May set req["create_id"] (continue_create)."""
    item = req["item_id"]
    key = _key(owner, item)
    with _lock:
        lock = _item_locks.setdefault(key, threading.Lock())
        _lock_users[key] = _lock_users.get(key, 0) + 1
    try:
        with lock:
            return _admit(owner, item, req, now)
    finally:
        with _lock:                               # SEC4b: an item's lock lives while someone uses it, not forever
            left = _lock_users.get(key, 1) - 1
            if left > 0:
                _lock_users[key] = left
            else:
                _lock_users.pop(key, None)
                _item_locks.pop(key, None)        # the claims say what runs; the lock only orders admissions


def _admit(owner: str, item: str, req: dict, now: float | None) -> Admission:
    """admit's check and claim, under the item's lock."""
    t = time.time() if now is None else now
    create, steps = _running(owner, item, t)
    mine = _outputs_of(req)
    if steps:
        same_create = bool(create) and req.get("create_id") == create
        if not same_create and req.get("continue_create"):
            if create:
                req["create_id"] = create
            same_create = True
        clash = [s for s in steps if s.get("output") in mine] if mine else []
        if not same_create:
            return Admission(owner, item, refusal(create, steps), 409)
        if clash:
            if req.get("continue_create"):
                return Admission(owner, item, _continued(clash[0]), 202)
            return Admission(owner, item, refusal(create, clash), 409)
    claim = None
    if mine:
        claim = {"outputs": mine, "operation_id": None,
                 "started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t)), "create": req.get("create_id")}
        with _lock:
            _claims.setdefault(_key(owner, item), []).append(claim)
    return Admission(owner, item, claim=claim)


def reset() -> None:
    """Tests: forget this process's claims and locks."""
    with _lock:
        _claims.clear()
        _item_locks.clear()
        _lock_users.clear()
