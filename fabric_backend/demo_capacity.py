"""Capacity on demand for the hosted service's demo Fabric capacity (round CA1, 29 November 2026).

Why. The demo workspace that Anthropic's connector reviewers use runs on one F2 Fabric capacity, an Azure resource
(Microsoft.Fabric/capacities) billed for every hour it is Active, used or not; Paused costs nothing. Kept Active for a
whole review window it costs about as much as the rest of the service together, yet a reviewer may open the connector
at any hour. So: the capacity sleeps when nobody uses it and wakes on the first call that needs it.

Off unless the operator sets it (app settings on the container app; no id is in this repository):

    KRUSGRAPH_DEMO_CAPACITY_ID               the capacity's ARM resource id, /subscriptions/<sub>/resourceGroups/<rg>/
                                             providers/Microsoft.Fabric/capacities/<name>
    KRUSGRAPH_DEMO_CAPACITY_WORKSPACES       the demo workspaces on that capacity, by id or name, comma-separated: only a
                                             tool call whose `workspace` is one of these ever wakes the capacity
    KRUSGRAPH_DEMO_CAPACITY_IDLE_MINUTES     minutes without use before the idle job suspends it (default 30, at least 10)
    KRUSGRAPH_DEMO_CAPACITY_WAIT_SECONDS     how long a reading call waits for the capacity to become Active after a
                                             wake (default 20, 0 to 30), inside the call's own time budget (budget.py)
    KRUSGRAPH_DEMO_CAPACITY_KEEP_AWAKE_UNTIL an ISO time (2026-12-03T18:00:00+01:00): never suspended before it
    KRUSGRAPH_DEMO_CAPACITY_FABRIC_ID        optional (AUTO3): the same capacity's Fabric id, the GUID that
                                             GET /v1/capacities returns as `id`; see step 3 below

With KRUSGRAPH_DEMO_CAPACITY_ID unset, nothing here runs and every tool behaves as before.

What happens on a call (server._instrumented → around()):
1. The call's workspace is not one of the demo workspaces: nothing here runs. A customer's capacity is never read,
   resumed or suspended; the only resource this module ever calls is the one configured id.
2. Before the call: the capacity's state from Azure Resource Manager (GET properties.state, api-version 2023-11-01,
   with the container app's managed identity), kept 60 s per replica while Active. Paused or Suspended: one resume
   (POST .../resume) for both replicas (a record "resume" added to the shared store only once, kept RESUME_LOCK s), then
   a reading call waits up to WAIT seconds for Active; a creating call (dry_run=false) does not wait. Still not Active:
   the answer is kind capacity_starting with retry_after 60, in the usual error/kind/hint envelope, and the tool did not
   run. The light tools in LIGHT (start, list_workspaces, list_sources) read only Fabric's metadata, which answers on
   a paused capacity, so they run at once while the capacity starts.
3. After the call: an answer without an error is use, written as `used` to the shared store at most once a minute per
   replica (USED_EVERY). An answer `started` (a create Fabric is still working on, server._started) keeps the capacity
   awake for IN_FLIGHT seconds. An answer of kind capacity or timeout reads the state again: paused, it is woken and the
   answer becomes capacity_starting; woken in the last WARMING seconds, the same (Fabric's endpoints answer a little
   after Azure says Active). AUTO2: a capacity answer while the capacity is Active and was not just woken means the
   demo workspace is on another capacity: the answer says so first, and one log line
   (demo_capacity.workspace_on_other_capacity) names the workspace as configured and the capacity id Fabric quoted.
   AUTO3: with KRUSGRAPH_DEMO_CAPACITY_FABRIC_ID set, a capacity answer in which Fabric names a capacity by a GUID
   other than that one says the same at once, before any state is read: no wait for the WARMING minutes after a
   wake, and the demo capacity is not woken for it. Fabric naming that very GUID, or no GUID, goes on as above.
4. Anything that goes wrong here (no identity, no role, Azure unreachable) is logged and the call runs as it would
   without this module: the feature never makes a call fail that would have worked.

What Fabric itself answers for a paused capacity: Fabric's REST error code `CapacityNotActive` (errors.classify_http
and server._consent already read it as kind capacity; seen as "ServerError_CapacityNotActive" in Fabric's community
forum, and in the job failures that run_results.py classifies), and in GET /v1/capacities the capacity's state
"Inactive" (Fabric REST specs, platform/definitions/platform.json, CapacityState: Active, Inactive). Neither names
the Azure resource, so this module asks Azure Resource Manager for the state instead of guessing from Fabric's words.
Azure's states (azure-rest-api-specs, specification/fabric/resource-manager/Microsoft.Fabric/Fabric/stable/2023-11-01/
fabric.json, ResourceState): Active, Provisioning, Failed, Updating, Deleting, Suspending, Suspended, Pausing, Paused,
Resuming, Scaling, Preparing; FabricCapacities_Resume and FabricCapacities_Suspend are POST .../resume and
.../suspend and answer 200 or 202.

The idle side is capacity_idle.py (`python -m fabric_backend.capacity_idle`), run every 10 minutes by an Azure
Container Apps job, because the app itself scales to zero and a timer in it would stop with it. Operator steps:
docs/DEMO-CAPACITY-ON-DEMAND.md.

The shared store is the one flow_state.py and operations.py use (registration_store.py, Azure Table Storage when
KRUSGRAPH_REGISTRATION_STORE is set), records of kind "democap": `used` {at}, `inflight` {until}, `resume` {at} and
`woken` {at}. Times only: no names, no ids, no tokens.
"""
from __future__ import annotations

import json
import os
import re
import sys
import threading
import time
from datetime import datetime, timezone

from .errors import WORKSPACE_TYPE_PATH, _GUID

ENV_ID = "KRUSGRAPH_DEMO_CAPACITY_ID"
ENV_WORKSPACES = "KRUSGRAPH_DEMO_CAPACITY_WORKSPACES"
ENV_IDLE = "KRUSGRAPH_DEMO_CAPACITY_IDLE_MINUTES"
ENV_WAIT = "KRUSGRAPH_DEMO_CAPACITY_WAIT_SECONDS"
ENV_KEEP = "KRUSGRAPH_DEMO_CAPACITY_KEEP_AWAKE_UNTIL"
# AUTO3: optional, the demo capacity's Fabric id. AUTO4: in SETTINGS like the others, so deploy/azure_containerapp.py's
# OPERATOR_VALUES carries it across a full deploy run (tests/test_ca1_capacity_on_demand.py checks the two agree).
ENV_FABRIC_ID = "KRUSGRAPH_DEMO_CAPACITY_FABRIC_ID"
SETTINGS = (ENV_ID, ENV_WORKSPACES, ENV_IDLE, ENV_WAIT, ENV_KEEP, ENV_FABRIC_ID)

ARM = "https://management.azure.com"
ARM_RESOURCE = "https://management.azure.com/"
API_VERSION = "2023-11-01"
IDENTITY_API_VERSION = "2019-08-01"
ARM_ID = re.compile(r"^/subscriptions/[^/\s]+/resourceGroups/[^/\s]+/providers/Microsoft\.Fabric/capacities/[^/\s]+$", re.I)

KIND = "democap"
IDLE_MINUTES, MIN_IDLE_MINUTES = 30, 10
WAIT_SECONDS, MAX_WAIT_SECONDS = 20, 30
POLL_SECONDS = 5
BUDGET_LEFT = 15                # seconds of the call's budget a wait always leaves for the tool itself
RETRY_AFTER = 60
USED_EVERY = 60                 # seconds between two writes of `used` per replica
USED_TTL = 14 * 24 * 3600
RESUME_LOCK = 180               # seconds in which a second resume is not sent, by either replica
WARMING = 300                   # seconds after a wake in which a capacity or timeout answer still means "starting"
IN_FLIGHT = 600                 # like server.RECENT_SECONDS: how long a create that answered `started` is waited for
ACTIVE_CACHE, OTHER_CACHE = 60, 5

ASLEEP = ("Paused", "Suspended")
WAKING = ("Resuming", "Preparing")
FALLING_ASLEEP = ("Pausing", "Suspending")
LIGHT = ("start", "list_workspaces", "list_sources")

STARTING = "Fabric is starting for the demo; try again in about a minute."
HINT = ("The demo workspace's Fabric capacity sleeps when nobody uses it and was started by this call. Wait the "
        "seconds in retry_after and call the same tool again; nothing was read or changed.")


class Config:
    def __init__(self, capacity_id: str, workspaces: frozenset, idle_minutes: int, wait_seconds: float, keep_until,
                 fabric_id: str = ""):
        self.capacity_id, self.workspaces = capacity_id, workspaces
        self.idle_minutes, self.wait_seconds, self.keep_until = idle_minutes, wait_seconds, keep_until
        self.fabric_id = fabric_id                          # "" unless KRUSGRAPH_DEMO_CAPACITY_FABRIC_ID is a GUID


def _log(event: str, **fields) -> None:
    """One JSON line on stderr (the container's log), never a token."""
    print(json.dumps({"event": f"demo_capacity.{event}", **fields}, default=str), file=sys.stderr, flush=True)


def _number(name: str, default, low, high, kind=float):
    try:
        v = kind(os.environ.get(name, "").strip() or default)
    except ValueError:
        return default
    return min(max(v, low), high)


def keep_awake_until(raw: str | None = None) -> datetime | None:
    raw = (os.environ.get(ENV_KEEP, "") if raw is None else raw).strip()
    if not raw:
        return None
    try:
        t = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        _log("bad_setting", setting=ENV_KEEP)
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def config() -> Config | None:
    """The settings, or None when the feature is off (no id, or an id that is not a Fabric capacity's ARM id)."""
    raw = os.environ.get(ENV_ID, "").strip().rstrip("/")
    if not raw:
        return None
    if not ARM_ID.match(raw):
        _log("bad_setting", setting=ENV_ID, note="not /subscriptions/.../providers/Microsoft.Fabric/capacities/<name>")
        return None
    names = frozenset(w.strip().lower() for w in os.environ.get(ENV_WORKSPACES, "").split(",") if w.strip())
    return Config(raw, names, _number(ENV_IDLE, IDLE_MINUTES, MIN_IDLE_MINUTES, 24 * 60, int),
                  _number(ENV_WAIT, WAIT_SECONDS, 0, MAX_WAIT_SECONDS), keep_awake_until(), fabric_id())


def fabric_id(raw: str | None = None) -> str:
    """AUTO3: the demo capacity's Fabric id (lower case), or "" when unset or not a GUID (logged, then ignored)."""
    raw = (os.environ.get(ENV_FABRIC_ID, "") if raw is None else raw).strip()
    if not raw:
        return ""
    if not _GUID.fullmatch(raw):
        _log("bad_setting", setting=ENV_FABRIC_ID, note="not the capacity's GUID from GET /v1/capacities")
        return ""
    return raw.lower()


# Fabric names a capacity by its GUID right after the word ("Capacity <id> is not active"); a GUID elsewhere in the
# answer (a workspace or an item) is never taken for one.
_NAMED_CAPACITY = re.compile(r"capacity(?:\s*id)?\W{0,3}(" + _GUID.pattern + r")", re.I)


def named_capacity(error: str) -> str:
    """The capacity GUID Fabric's error names (lower case), or ""."""
    m = _NAMED_CAPACITY.search(error or "")
    return m.group(1).lower() if m else ""


# ------------------------------------------------------------------ Azure Resource Manager -----------------------

class ArmError(RuntimeError):
    """Azure Resource Manager or the managed identity endpoint did not answer as expected."""


class Arm:
    """GET state, POST resume and POST suspend on the ONE configured capacity, with the managed identity's token.
    `http(method, url, headers, params)` is requests.request in production; the tests pass a fake."""

    def __init__(self, capacity_id: str, http=None, clock=time.time):
        if not ARM_ID.match(capacity_id or ""):
            raise ArmError("not a Fabric capacity's ARM resource id")
        self.capacity_id = capacity_id
        self._http = http
        self.clock = clock
        self._token = ("", 0.0)
        self._lock = threading.Lock()

    def _request(self, method: str, url: str, headers: dict, params: dict | None = None):
        if self._http is not None:
            return self._http(method, url, headers=headers, params=params)
        import requests
        return requests.request(method, url, headers=headers, params=params, timeout=15)

    def token(self) -> str:
        with self._lock:
            tok, exp = self._token
            if tok and exp - 300 > self.clock():
                return tok
        endpoint, header = os.environ.get("IDENTITY_ENDPOINT"), os.environ.get("IDENTITY_HEADER")
        if not endpoint or not header:
            raise ArmError("no managed identity on this container (IDENTITY_ENDPOINT is not set)")
        params = {"resource": ARM_RESOURCE, "api-version": IDENTITY_API_VERSION}
        if os.environ.get("AZURE_CLIENT_ID"):
            params["client_id"] = os.environ["AZURE_CLIENT_ID"]
        r = self._request("GET", endpoint, {"X-IDENTITY-HEADER": header}, params)
        body = r.json() if getattr(r, "status_code", 0) == 200 else {}
        if not (body or {}).get("access_token"):
            raise ArmError(f"the managed identity endpoint answered HTTP {getattr(r, 'status_code', '?')}")
        try:
            exp = float(body.get("expires_on") or 0) or self.clock() + 3000
        except (TypeError, ValueError):
            exp = self.clock() + 3000
        with self._lock:
            self._token = (body["access_token"], exp)
        return body["access_token"]

    def _call(self, method: str, suffix: str = ""):
        r = self._request(method, f"{ARM}{self.capacity_id}{suffix}", {"Authorization": f"Bearer {self.token()}"},
                          {"api-version": API_VERSION})
        status = getattr(r, "status_code", 0)
        if status not in (200, 202):
            raise ArmError(f"Azure Resource Manager answered HTTP {status} for {method} {suffix or 'the capacity'}")
        return r

    def state(self) -> str:
        body = self._call("GET").json() or {}
        return str((body.get("properties") or {}).get("state") or "")

    def resume(self) -> None:
        self._call("POST", "/resume")

    def suspend(self) -> None:
        self._call("POST", "/suspend")


# ------------------------------------------------------------------ the shared store ----------------------------

_store = None
_arm: Arm | None = None
_lock = threading.Lock()
_cache = {"state": None, "at": 0.0}
_used_written = [0.0]


def store():
    """The registration store when KRUSGRAPH_REGISTRATION_STORE names one (both replicas and the idle job see the same
    records), else a process-wide MemoryStore (one replica, tests)."""
    global _store
    with _lock:
        if _store is None:
            from . import registration_store as rs
            raw = os.environ.get("KRUSGRAPH_REGISTRATION_STORE", "").strip()
            _store = rs.from_env() if raw else rs.MemoryStore()
        return _store


def arm(cfg: Config) -> Arm:
    global _arm
    with _lock:
        if _arm is None or _arm.capacity_id != cfg.capacity_id:
            _arm = Arm(cfg.capacity_id)
        return _arm


def use(store_=None, arm_=None) -> None:
    """Tests: this store and this ARM client (None: the defaults again); the caches are emptied."""
    global _store, _arm
    with _lock:
        _store, _arm = store_, arm_
        _cache.update(state=None, at=0.0)
        _used_written[0] = 0.0


def _now() -> float:
    return time.time()


def _at(kind_key: str, field: str = "at") -> float:
    got = store().get(KIND, kind_key)
    try:
        return float((got[0] if got else {}).get(field) or 0)
    except (TypeError, ValueError):
        return 0.0


def state(cfg: Config, fresh: bool = False) -> str:
    """The capacity's state, kept ACTIVE_CACHE s while Active and OTHER_CACHE s otherwise, per replica."""
    now = time.monotonic()
    with _lock:
        s, at = _cache["state"], _cache["at"]
    if not fresh and s and now - at < (ACTIVE_CACHE if s == "Active" else OTHER_CACHE):
        return s
    s = arm(cfg).state()
    with _lock:
        _cache.update(state=s, at=time.monotonic())
    return s


def note_used(force: bool = False) -> bool:
    """Record use: at most once every USED_EVERY s per replica. True when written."""
    now = _now()
    with _lock:
        if not force and now - _used_written[0] < USED_EVERY:
            return False
        _used_written[0] = now
    store().put(KIND, "used", {"at": now}, ttl=USED_TTL)
    return True


def note_in_flight(seconds: float = IN_FLIGHT) -> None:
    """A create Fabric is still working on: the idle job leaves the capacity on until `until`."""
    until = max(_now() + seconds, _at("inflight", "until"))
    store().put(KIND, "inflight", {"until": until}, ttl=int(seconds) + 60)


def wake(cfg: Config) -> bool:
    """One resume for both replicas: True when this call sent it. The idle clock starts again at the wake."""
    s = store()
    if not s.add(KIND, "resume", {"at": _now()}, ttl=RESUME_LOCK):
        return False
    try:
        arm(cfg).resume()
    except Exception:
        s.delete(KIND, "resume")                            # the next call may try again
        raise
    s.put(KIND, "woken", {"at": _now()}, ttl=WARMING)
    note_used(force=True)
    with _lock:
        _cache.update(state="Resuming", at=time.monotonic())
    _log("resume_sent")
    return True


def starting(state_: str = "Resuming", tool: str = "") -> dict:
    out = {"error": STARTING, "kind": "capacity_starting", "retry_after": RETRY_AFTER, "hint": HINT,
           "capacity_state": state_}
    if state_ in FALLING_ASLEEP:
        out["hint"] = ("The demo workspace's Fabric capacity is being suspended after a quiet spell; the next call after it "
                       "has stopped starts it again. Wait the seconds in retry_after and call the same tool again; nothing "
                       "was read or changed.")
    return out


def applies(cfg: Config | None, workspace) -> bool:
    return bool(cfg and cfg.workspaces and isinstance(workspace, str) and workspace.strip().lower() in cfg.workspaces)


def _wait(cfg: Config, seconds: float, sleep=time.sleep) -> str:
    from . import budget
    end = time.monotonic() + seconds
    s, waited = "", 0.0
    while waited < seconds:                                 # counted as well as timed: a fake sleep ends too
        d = budget.current()
        left = min(end - time.monotonic(), seconds - waited)
        if d is not None:
            left = min(left, d.remaining() - BUDGET_LEFT)
        if left <= 0:
            return s
        step = min(POLL_SECONDS, left)
        sleep(step)
        waited += step
        try:
            s = state(cfg, fresh=True)
        except Exception as exc:  # noqa: BLE001
            _log("state_failed", error=type(exc).__name__)
            return s
        if s == "Active":
            return s
    return s


def before(cfg: Config, tool: str, creating: bool, sleep=time.sleep) -> dict | None:
    """None: run the call. A dict: the answer instead (the capacity is starting)."""
    s = state(cfg)
    if s == "Active" or not s:
        return None
    if s in ASLEEP:
        wake(cfg)
        s = "Resuming"
    if s not in WAKING and s not in FALLING_ASLEEP:
        return None                                         # Updating, Scaling, Failed...: as without this module
    if tool in LIGHT:
        return None
    if s in WAKING and not creating and cfg.wait_seconds > 0:
        if _wait(cfg, cfg.wait_seconds, sleep) == "Active":
            return None
    return starting(s, tool)


OTHER_CAPACITY = ("This demo workspace is not on the demo capacity: the configured demo capacity is Active, yet Fabric says "
                  "the workspace's own capacity is not active. The workspace was moved to (or created on) another "
                  "capacity, which is paused or has none. ")
OTHER_CAPACITY_BY_ID = ("This demo workspace is not on the demo capacity: Fabric names capacity {quoted}, which is not "
                        "the configured demo capacity. The workspace was moved to (or created on) another capacity, which "
                        "is not active. ")
OTHER_CAPACITY_HINT = (f"Assign the demo workspace to the demo capacity again ({WORKSPACE_TYPE_PATH}, "
                       "or the call in fixes), or resume the capacity it is on now. Waking the demo capacity does not "
                       "help here; nothing was read or changed.")


def other_capacity(data: dict, workspace=None, tool: str = "", by_id: str = "") -> dict:
    """AUTO2: a capacity answer for a demo workspace while the demo capacity is Active: the workspace is on another
    capacity. Said first in the answer, and in one log line with the workspace as configured and the capacity id Fabric
    quoted (if it quoted one), so the operator sees it without opening Fabric. AUTO3: `by_id` is the GUID Fabric named
    when it differs from KRUSGRAPH_DEMO_CAPACITY_FABRIC_ID; the demo capacity's state was then not read."""
    quoted = _GUID.findall(str(data.get("error") or ""))
    state_ = "not read" if by_id else "Active"
    _log("workspace_on_other_capacity", tool=tool, workspace=str(workspace or ""), demo_capacity_state=state_,
         fabric_capacity=by_id or (quoted[0] if quoted else ""), capacity_case=str(data.get("capacity_case") or ""),
         by="fabric_id" if by_id else "state")
    out = dict(data)
    out["error"] = (OTHER_CAPACITY_BY_ID.format(quoted=by_id) if by_id else OTHER_CAPACITY) + str(data.get("error") or "")
    out["hint"] = OTHER_CAPACITY_HINT
    out["demo_capacity"] = {"state": state_, "workspace_on_other_capacity": True}
    if by_id:
        out["demo_capacity"]["by"] = "capacity id"
    return out


def after(cfg: Config, text, workspace=None, tool: str = "") -> str:
    """The answer, recorded as use, as a create in flight, or turned into capacity_starting. AUTO2: a capacity answer
    while the demo capacity is Active (and was not just woken) says that the workspace is on another capacity."""
    if not isinstance(text, str) or not text.lstrip().startswith("{"):
        return text
    try:
        data = json.loads(text)
    except ValueError:
        return text
    if not isinstance(data, dict):
        return text
    if isinstance(data.get("started"), dict):
        note_in_flight()
        note_used()
        return text
    kind = data.get("kind") if data.get("error") else None
    if not kind:
        note_used()
        return text
    if kind not in ("capacity", "timeout"):
        return text
    if kind == "capacity" and cfg.fabric_id:                # AUTO3: Fabric named another capacity: said at once
        named = named_capacity(str(data.get("error") or ""))
        if named and named != cfg.fabric_id:
            return json.dumps(other_capacity(data, workspace, tool, by_id=named), indent=2)
    s = state(cfg, fresh=True)
    if s in ASLEEP:
        wake(cfg)
        return json.dumps(starting("Resuming"), indent=2)
    if s in WAKING or s in FALLING_ASLEEP:
        return json.dumps(starting(s), indent=2)
    if s == "Active" and _now() - _at("woken") < WARMING:
        return json.dumps(starting("Active"), indent=2)
    if s == "Active" and kind == "capacity":
        return json.dumps(other_capacity(data, workspace, tool), indent=2)
    return text


def around(tool: str, workspace, creating: bool, call, sleep=time.sleep):
    """server._instrumented's hook. `call()` runs the tool. Off, or another workspace: exactly call()."""
    try:
        cfg = config()
        if not applies(cfg, workspace):
            cfg = None
    except Exception:  # noqa: BLE001
        cfg = None
    if cfg is None:
        return call()
    from . import budget
    with budget.call(bounded=not creating):                 # the wait counts against the call's one time budget
        try:
            early = before(cfg, tool, creating, sleep)
        except Exception as exc:  # noqa: BLE001 — never make a call fail that would have worked
            _log("check_failed", error=type(exc).__name__, note=str(exc)[:200])
            early = None
        if early is not None:
            return json.dumps(early, indent=2)
        text = call()
    try:
        return after(cfg, text, workspace, tool)
    except Exception as exc:  # noqa: BLE001
        _log("record_failed", error=type(exc).__name__, note=str(exc)[:200])
        return text
