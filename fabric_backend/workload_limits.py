"""Per-user and per-tenant limits on the Fabric editor's API, /workload/v1/* (round SEC4a).

Written 24 December 2026 by round SEC4a. Every request of a signed-in user passes three checks before its body is read:

  - a request rate per user and per tenant (limits.Limiter, the token buckets the MCP tools use);
  - the calls of that user and that tenant being answered at this moment (the route's own work, in the threads the
    server answers requests with);
  - for a request answered in the background (Prefer: respond-async), the operations of that user and that tenant
    that have started and not ended yet (operations.py runs MAX_THREADS of them at once per replica).

A request over a limit runs nothing and is answered 429 with {error, kind: rate_limited, retry_after, hint}, the shape
the MCP tools answer with, and a Retry-After header. A place is given back when the call or the operation ends,
whether it succeeded, failed or ran out of time. The counts are per process (per replica), in memory, under salted
hashes of the ids; nothing is written anywhere.

On by default, with limits the editor's own flow stays far below (docs/OPERATIONS.md has the numbers and why).
Environment: KRUSGRAPH_WORKLOAD_LIMITS "0" (or off/false/no) turns all three off; KRUSGRAPH_WORKLOAD_RATE_USER and
KRUSGRAPH_WORKLOAD_RATE_ORG ("<calls>/<unit>,..." as limits.parse reads it); KRUSGRAPH_WORKLOAD_CALLS_USER,
KRUSGRAPH_WORKLOAD_CALLS_ORG, KRUSGRAPH_WORKLOAD_OPS_USER and KRUSGRAPH_WORKLOAD_OPS_ORG (whole numbers, 1 or more).
"""
from __future__ import annotations

import hashlib
import os
import secrets
import threading

from . import limits as _limits

SWITCH = "KRUSGRAPH_WORKLOAD_LIMITS"
DEFAULT_RATE_USER = "300/minute,6000/hour"
DEFAULT_RATE_ORG = "1200/minute,30000/hour"
DEFAULT_CALLS_USER = 12          # of the 40 threads the server answers requests with
DEFAULT_CALLS_ORG = 24
DEFAULT_OPS_USER = 8             # of operations.MAX_THREADS (24) per replica
DEFAULT_OPS_ORG = 16
BUSY_RETRY = 5                   # seconds: the retry_after of a request refused for what is running now


def enabled() -> bool:
    return os.environ.get(SWITCH, "1").strip().lower() not in {"0", "off", "false", "no"}


def _whole(env: str, default: int) -> int:
    raw = os.environ.get(env, "").strip()
    if not raw:
        return default
    if not raw.isdigit() or int(raw) < 1:
        raise ValueError(f"{env} must be a whole number, 1 or more")
    return int(raw)


class _Counter:
    """How many places each user and each tenant holds now, with a cap for each scope."""

    def __init__(self, per_user: int, per_org: int) -> None:
        self.caps = {"user": per_user, "organisation": per_org}
        self._held: dict[tuple[str, str], int] = {}
        self._lock = threading.Lock()

    def take(self, keys: list[tuple[str, str]]) -> str | None:
        """Takes a place for every key, or none and answers the scope that is full."""
        with self._lock:
            for scope, key in keys:
                if self._held.get((scope, key), 0) >= self.caps[scope]:
                    return scope
            for k in keys:
                self._held[k] = self._held.get(k, 0) + 1
        return None

    def give_back(self, keys: list[tuple[str, str]]) -> None:
        with self._lock:
            for k in keys:
                n = self._held.get(k, 0) - 1
                if n > 0:
                    self._held[k] = n
                else:
                    self._held.pop(k, None)

    def held(self, scope: str, key: str) -> int:
        with self._lock:
            return self._held.get((scope, key), 0)


def _busy(scope: str, cap: int, what: str) -> dict:
    who = "your account" if scope == "user" else "your organisation"
    return {"error": f"Too many {what} from {who} at once: the limit is {cap} at a time for {who} on this server.",
            "kind": "rate_limited", "retry_after": BUSY_RETRY,
            "hint": f"Try again in {BUSY_RETRY} seconds. Nothing was run for this request."}


class Limits:
    def __init__(self) -> None:
        self.rate = _limits.Limiter(_limits.parse(os.environ.get("KRUSGRAPH_WORKLOAD_RATE_USER") or DEFAULT_RATE_USER),
                                    _limits.parse(os.environ.get("KRUSGRAPH_WORKLOAD_RATE_ORG") or DEFAULT_RATE_ORG))
        self.calls = _Counter(_whole("KRUSGRAPH_WORKLOAD_CALLS_USER", DEFAULT_CALLS_USER),
                              _whole("KRUSGRAPH_WORKLOAD_CALLS_ORG", DEFAULT_CALLS_ORG))
        self.ops = _Counter(_whole("KRUSGRAPH_WORKLOAD_OPS_USER", DEFAULT_OPS_USER),
                            _whole("KRUSGRAPH_WORKLOAD_OPS_ORG", DEFAULT_OPS_ORG))
        self._salt = secrets.token_bytes(16)

    def _keys(self, user: str | None, tenant: str | None) -> list[tuple[str, str]]:
        h = lambda v: hashlib.sha256(self._salt + str(v).lower().encode()).hexdigest()[:32]   # noqa: E731
        return [(scope, h(f"{scope}:{v}")) for scope, v in (("user", user), ("organisation", tenant)) if v]

    def admit(self, claims: dict) -> "Ticket":
        tenant = str(claims.get("tid") or "") or None
        user = claims.get("oid") or claims.get("sub")
        user = f"{tenant}:{user}" if user else None
        hit = self.rate.check(user, tenant)
        if hit:
            return Ticket(self, [], _limits.answer(hit))
        keys = self._keys(user, tenant)
        full = self.calls.take(keys)
        if full:
            return Ticket(self, [], _busy(full, self.calls.caps[full], "requests are being answered"))
        return Ticket(self, keys, None)


class Ticket:
    """One request's places: `answer` is the 429 answer when it was refused (it holds nothing then). `leave` gives the
    call's place back; `start_operation` takes an operation's place and returns the work wrapped so that it gives the
    place back when it ends, or the 429 answer."""

    def __init__(self, owner: Limits | None, keys: list, answer: dict | None) -> None:
        self.owner, self.keys, self.answer = owner, keys, answer
        self._left = False

    def leave(self) -> None:
        if self.owner is not None and not self._left and self.keys:
            self._left = True
            self.owner.calls.give_back(self.keys)

    def start_operation(self, work):
        """(wrapped work, None), or (None, the 429 answer) when the user or tenant has too many operations running."""
        if self.owner is None or not self.keys:
            return work, None
        full = self.owner.ops.take(self.keys)
        if full:
            return None, _busy(full, self.owner.ops.caps[full], "steps running in the background")
        keys, ops, done = self.keys, self.owner.ops, threading.Event()

        def release() -> None:
            if not done.is_set():
                done.set()
                ops.give_back(keys)

        def wrapped():
            try:
                return work()
            finally:
                release()
        wrapped.release = release            # the operation was never started: give the place back
        return wrapped, None


_OFF = Ticket(None, [], None)
_state: dict = {}
_state_lock = threading.Lock()


def current() -> Limits | None:
    """The process's limits (made on first use from the environment), or None when the switch is off."""
    if not enabled():
        return None
    with _state_lock:
        if "limits" not in _state:
            _state["limits"] = Limits()
        return _state["limits"]


def reset() -> None:
    """Tests: read the environment again on the next request."""
    with _state_lock:
        _state.clear()


def admit(claims: dict) -> Ticket:
    got = current()
    return _OFF if got is None else got.admit(claims)
