"""Round SEC4a (24 December 2026): per-user and per-tenant limits on the Fabric editor's API (fabric_backend/
workload_limits.py, docs/OPERATIONS.md). The routes run with the token doubles of test_workload_api.py and the route
work replaced by small functions this file controls; nothing reaches Fabric."""
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

jwt = pytest.importorskip("jwt")
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

from fabric_backend import limits, operations, registration_store, server, workload_api, workload_limits  # noqa: E402
from fabric_backend.entra import Validator, WorkloadConfig  # noqa: E402

TID = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
OTHER_TID = "bbbbbbbb-cccc-dddd-eeee-ffffffffffff"
WL_URI = f"api://localdevinstance/{TID}/Org.Krusgraph/Ab"
WL = WorkloadConfig("99999999-8888-7777-6666-555555555555", "wl-secret", WL_URI)
WS = "11111111-1111-1111-1111-111111111111"
BODY = {"workspace": WS, "source": "demo_lh", "source_name": "demo_lh", "schema": "shop"}
ROOT = Path(__file__).resolve().parent.parent
ENGINE_CLIENT = ROOT / "workload" / "Workload" / "app" / "items" / "ModelItem" / "engineClient.ts"
BUILD_WORDS = ROOT / "workload" / "Workload" / "app" / "items" / "ModelItem" / "buildWords.ts"


class FakeJWKS:
    def __init__(self, key):
        self.key = key

    def get_signing_key_from_jwt(self, token):
        return type("K", (), {"key": self.key})()


class FakeOBO:
    def token(self, user_token, tenant, scope):
        return f"obo:{scope}"


@pytest.fixture(scope="module")
def keys():
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return priv, priv.public_key()


def tok(priv, oid="user-1", tid=TID):
    claims = {"aud": WL_URI, "iss": f"https://login.microsoftonline.com/{tid}/v2.0", "tid": tid,
              "exp": int(time.time()) + 600, "scp": "user_impersonation", "oid": oid}
    return jwt.encode(claims, priv, algorithm="RS256")


class Gate:
    """The route's work: waits for `go` when told to, then answers, raises or times out."""

    def __init__(self):
        self.go = threading.Event()
        self.go.set()
        self.entered = threading.Semaphore(0)
        self.mode = "ok"

    def __call__(self, req):
        self.entered.release()
        assert self.go.wait(10), "the test never let the call go on"
        if self.mode == "error":
            raise RuntimeError("boom")
        if self.mode == "timeout":
            raise TimeoutError("the source did not answer")
        return {"summary": "ok"}


@pytest.fixture
def api(keys, monkeypatch):
    from starlette.applications import Starlette
    priv, pub = keys
    for name in [n for n in list(__import__("os").environ) if n.startswith("KRUSGRAPH_WORKLOAD_") and n.endswith(("_USER", "_ORG", "LIMITS"))]:
        monkeypatch.delenv(name)
    monkeypatch.setattr(server, "limiter", None)
    gate = Gate()
    monkeypatch.setattr(workload_api, "review_request", lambda body: {**BODY, "dry_run": True})
    monkeypatch.setattr(workload_api, "check_request", lambda body: {**BODY, "dry_run": True})
    monkeypatch.setattr(workload_api, "build_request", lambda body: {**BODY, "dry_run": bool(body.get("dry_run", True)),
                                                                     "only": [body.get("kind", "graphql")]})
    monkeypatch.setattr(workload_api, "run_review", gate)
    monkeypatch.setattr(workload_api, "run_check", gate)
    monkeypatch.setattr(workload_api, "run_build", gate)
    monkeypatch.setattr(workload_api, "run_build_background", gate)
    operations.use_store(registration_store.MemoryStore())
    workload_limits.reset()
    client = TestClient(Starlette(routes=workload_api.routes(WL, Validator(WL, FakeJWKS(pub)), FakeOBO())))
    yield client, gate, priv, monkeypatch
    gate.go.set()
    workload_limits.reset()
    operations.use_store(None)


def post(client, priv, route, body=None, oid="user-1", tid=TID, background=False):
    headers = {"Authorization": f"Bearer {tok(priv, oid, tid)}"}
    if background:
        headers["Prefer"] = "respond-async"
    return client.post(f"/workload/v1/{route}", json=body or {}, headers=headers)


def wait_done(client, priv, op_id, oid="user-1"):
    for _ in range(400):
        got = post(client, priv, "operation", {"operation_id": op_id}, oid=oid).json()
        if got.get("status") == "done":
            return got
        time.sleep(0.02)
    raise AssertionError("the operation did not end")


def limited(r):
    body = r.json()
    assert r.status_code == 429 and body["kind"] == "rate_limited", (r.status_code, body)
    assert isinstance(body["retry_after"], int) and body["retry_after"] >= 1
    assert r.headers["Retry-After"] == str(body["retry_after"]) and "Nothing was run" in body["hint"]
    return body


# ------------------------------------------------------------------ calls answered at once ------------------------------

def test_a_user_at_the_cap_gets_429_and_another_user_does_not(api):
    client, gate, priv, mp = api
    mp.setenv("KRUSGRAPH_WORKLOAD_CALLS_USER", "1")
    workload_limits.reset()
    gate.go.clear()
    with ThreadPoolExecutor(1) as pool:
        first = pool.submit(post, client, priv, "review", {})
        assert gate.entered.acquire(timeout=10)
        body = limited(post(client, priv, "review", {}))
        assert "your account" in body["error"] and "1 at a time" in body["error"]
        other = pool.submit(post, client, priv, "review", {}, "user-2")     # the pool has one thread: queued after the first
        gate.go.set()
        assert first.result().status_code == 200
        assert other.result().status_code == 200
    assert post(client, priv, "review", {}).status_code == 200              # the place was given back


def test_a_tenant_at_its_cap_leaves_other_tenants_alone(api):
    client, gate, priv, mp = api
    mp.setenv("KRUSGRAPH_WORKLOAD_CALLS_ORG", "1")
    workload_limits.reset()
    gate.go.clear()
    with ThreadPoolExecutor(2) as pool:
        first = pool.submit(post, client, priv, "review", {})
        assert gate.entered.acquire(timeout=10)
        assert "your organisation" in limited(post(client, priv, "review", {}, "user-2"))["error"]
        elsewhere = pool.submit(post, client, priv, "review", {}, "user-9", OTHER_TID)
        assert gate.entered.acquire(timeout=10)                             # running beside the first tenant's call
        gate.go.set()
        assert first.result().status_code == 200 and elsewhere.result().status_code == 200


@pytest.mark.parametrize("mode,kind", [("ok", None), ("error", "fabric_error"), ("timeout", "timeout")])
def test_the_place_is_given_back_on_success_error_and_timeout(api, mode, kind):
    client, gate, priv, mp = api
    mp.setenv("KRUSGRAPH_WORKLOAD_CALLS_USER", "1")
    workload_limits.reset()
    gate.mode = mode
    for _ in range(3):
        r = post(client, priv, "review", {})
        assert r.status_code != 429 and r.json().get("kind") == kind
    lim = workload_limits.current()
    assert lim.calls._held == {}


def test_the_request_rate_answers_like_the_mcp_tools(api):
    client, gate, priv, mp = api
    mp.setenv("KRUSGRAPH_WORKLOAD_RATE_USER", "2/minute")
    workload_limits.reset()
    assert [post(client, priv, "review", {}).status_code for _ in range(2)] == [200, 200]
    body = limited(post(client, priv, "review", {}))
    assert body == {**limits.answer({"scope": "user", "limit": "2 calls per minute", "retry_after": body["retry_after"]}),
                    **({"correlation_id": body["correlation_id"]} if "correlation_id" in body else {})}
    assert post(client, priv, "review", {}, "user-2").status_code == 200


# ------------------------------------------------------------------ operations started in the background ----------------

@pytest.mark.parametrize("mode", ["ok", "error", "timeout"])
def test_started_operations_are_capped_and_given_back_when_they_end(api, mode):
    client, gate, priv, mp = api
    mp.setenv("KRUSGRAPH_WORKLOAD_OPS_USER", "1")
    workload_limits.reset()
    gate.mode = mode
    gate.go.clear()
    r = post(client, priv, "build", {"dry_run": False}, background=True)
    assert r.status_code == 202
    assert gate.entered.acquire(timeout=10)
    body = limited(post(client, priv, "build", {"dry_run": False}, background=True))
    assert "in the background" in body["error"]
    other = post(client, priv, "build", {"dry_run": False}, "user-2", background=True)
    assert other.status_code == 202
    gate.go.set()
    done = wait_done(client, priv, r.json()["operation_id"])
    assert done["http"] == 200 if mode == "ok" else done["http"] >= 400
    wait_done(client, priv, other.json()["operation_id"], "user-2")
    assert workload_limits.current().ops._held == {}                        # given back before the operation says done
    again = post(client, priv, "build", {"dry_run": False}, background=True)
    assert again.status_code == 202
    wait_done(client, priv, again.json()["operation_id"])


def test_an_operation_that_cannot_start_gives_its_place_back(api):
    client, gate, priv, mp = api
    mp.setenv("KRUSGRAPH_WORKLOAD_OPS_USER", "1")
    workload_limits.reset()
    mp.setattr(operations, "start", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("no store")))
    for _ in range(3):
        assert post(client, priv, "review", {}, background=True).status_code == 200   # answered at once, as before n197
    assert workload_limits.current().ops._held == {}


def test_switched_off_nothing_is_limited(api):
    client, gate, priv, mp = api
    mp.setenv("KRUSGRAPH_WORKLOAD_LIMITS", "0")
    mp.setenv("KRUSGRAPH_WORKLOAD_RATE_USER", "1/minute")
    workload_limits.reset()
    assert workload_limits.current() is None
    assert [post(client, priv, "review", {}).status_code for _ in range(5)] == [200] * 5


def test_a_bad_setting_stops_with_its_name(monkeypatch):
    monkeypatch.setenv("KRUSGRAPH_WORKLOAD_OPS_USER", "lots")
    workload_limits.reset()
    with pytest.raises(ValueError, match="KRUSGRAPH_WORKLOAD_OPS_USER"):
        workload_limits.current()
    workload_limits.reset()


# ------------------------------------------------------------------ the editor's own flow stays far below ---------------

def _editor_numbers():
    poll = [int(x.replace("_", "")) for x in re.search(r"OPERATION_POLL_MS = \[([^\]]+)\]", ENGINE_CLIENT.read_text()).group(1).split(",")]
    at_once = int(re.search(r"CREATE_AT_ONCE = (\d+)", BUILD_WORDS.read_text()).group(1))
    return poll, at_once


def test_the_defaults_leave_room_above_the_editors_own_numbers():
    from fabric_backend import perf1
    poll, at_once = _editor_numbers()
    assert at_once == 4 and poll[0] >= 300 and perf1.WORKERS == 4
    # a Create's steps at once plus a review and a check in the background, twice over
    assert workload_limits.DEFAULT_OPS_USER >= 2 * (at_once)
    assert workload_limits.DEFAULT_OPS_ORG < operations.MAX_THREADS                   # one tenant never takes every thread
    assert workload_limits.DEFAULT_CALLS_ORG < 40 and workload_limits.DEFAULT_CALLS_USER >= 2 * (at_once + 2)


def test_an_hour_of_polling_a_create_never_meets_the_rate():
    """A Create of four steps at once, each read on the editor's schedule for an hour, with a review, a check and a dry
    run first and a page's reads every minute: no call is refused (a clock of the test's own, no waiting)."""
    poll, at_once = _editor_numbers()
    now = [0.0]
    lim = limits.Limiter(limits.parse(workload_limits.DEFAULT_RATE_USER), limits.parse(workload_limits.DEFAULT_RATE_ORG),
                         clock=lambda: now[0])
    events = []
    for start in (0.0, 5.0, 10.0):                     # review, check and dry run, each started and read for 30 s
        events.append(start)
        t = start
        for n in range(40):
            t += poll[min(n, len(poll) - 1)] / 1000
            if t > start + 30:
                break
            events.append(t)
    for step in range(at_once):                        # the Create: its steps at once, read for an hour
        t = 60.0 + step * 0.05
        events.append(t)
        for n in range(10_000):
            t += poll[min(n, len(poll) - 1)] / 1000
            if t > 3660:
                break
            events.append(t)
    events += [60.0 * m + k for m in range(61) for k in (0.1, 0.2, 0.3)]   # access, product and health each minute
    refused = 0
    for t in sorted(events):
        now[0] = t
        refused += lim.check(f"{TID}:user-1", TID) is not None
    assert refused == 0 and len(events) > 2500


def test_a_normal_editor_sequence_is_never_refused(api):
    """Open, review, check, dry run, then a Create with its four steps running at once, every operation read until it
    ends, all with the default limits."""
    client, gate, priv, mp = api
    poll, at_once = _editor_numbers()
    statuses = []

    def step(route, body):
        r = post(client, priv, route, body, background=True)
        statuses.append(r.status_code)
        op = r.json()["operation_id"]
        for n in range(200):
            got = post(client, priv, "operation", {"operation_id": op})
            statuses.append(got.status_code)
            if got.json().get("status") == "done":
                return got.json()
            time.sleep(min(poll[min(n, len(poll) - 1)], 300) / 10_000)    # the schedule, sped up
        raise AssertionError("not done")

    for route in ("review", "check", "build"):
        assert step(route, {})["http"] == 200
    gate.entered = threading.Semaphore(0)
    gate.go.clear()
    with ThreadPoolExecutor(at_once) as pool:
        running = [pool.submit(step, "build", {"dry_run": False, "kind": k}) for k in ("silver_notebook", "graphql", "ontology", "data_agent")]
        for _ in range(at_once):
            assert gate.entered.acquire(timeout=10)
        time.sleep(0.2)                                         # the steps run while the editor reads them
        gate.go.set()
        assert all(f.result()["http"] == 200 for f in running)
    assert 429 not in statuses and len(statuses) > 20
