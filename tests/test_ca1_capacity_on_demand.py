"""CA1: the demo Fabric capacity on demand (fabric_backend/demo_capacity.py, capacity_idle.py,
docs/DEMO-CAPACITY-ON-DEMAND.md). No test reaches Azure: the identity endpoint and Azure Resource Manager are fakes,
and the shared store is a registration_store.MemoryStore standing in for Table Storage."""
import inspect
import json
import re
from pathlib import Path

import pytest

from fabric_backend import capacity_idle, demo_capacity as dc, registration_store as rs

ROOT = Path(__file__).resolve().parent.parent
# Invented, in the shape of an ARM id; never a real subscription.
CAP = "/subscriptions/sub-demo/resourceGroups/rg-demo/providers/Microsoft.Fabric/capacities/demofabric"
OTHER = "/subscriptions/sub-demo/resourceGroups/rg-demo/providers/Microsoft.Fabric/capacities/customer"


class FakeArm:
    def __init__(self, state="Paused", after_resume="Resuming"):
        self.capacity_id = CAP
        self.s, self.after_resume = state, after_resume
        self.calls = []

    def state(self):
        self.calls.append("state")
        return self.s

    def resume(self):
        self.calls.append("resume")
        self.s = self.after_resume

    def suspend(self):
        self.calls.append("suspend")
        self.s = "Suspending"


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv(dc.ENV_ID, CAP)
    monkeypatch.setenv(dc.ENV_WORKSPACES, "demo, 00000000-0000-0000-0000-00000000d0d0")
    monkeypatch.setenv(dc.ENV_WAIT, "0")
    for name in (dc.ENV_IDLE, dc.ENV_KEEP):
        monkeypatch.delenv(name, raising=False)
    store, arm = rs.MemoryStore(), FakeArm()
    dc.use(store, arm)
    yield store, arm
    dc.use(None, None)


def ok_tool():
    return json.dumps({"tables": ["orders"]})


def test_off_by_default_nothing_is_called(monkeypatch):
    monkeypatch.delenv(dc.ENV_ID, raising=False)
    arm = FakeArm()
    dc.use(rs.MemoryStore(), arm)
    try:
        assert dc.config() is None
        assert dc.around("list_tables", "demo", False, ok_tool) == ok_tool()
        assert arm.calls == []
    finally:
        dc.use(None, None)


def test_a_malformed_id_leaves_it_off(monkeypatch):
    monkeypatch.setenv(dc.ENV_ID, "demofabric")
    assert dc.config() is None


def test_paused_wakes_once_across_two_replicas_and_answers_the_envelope(on):
    store, arm = on
    first = json.loads(dc.around("list_tables", "demo", False, ok_tool))
    assert first == {"error": "Fabric is starting for the demo; try again in about a minute.", "kind": "capacity_starting",
                     "retry_after": 60, "hint": dc.HINT, "capacity_state": "Resuming"}
    # the other replica: its own process cache, the same store, Azure still says Paused for a moment
    arm.s = "Paused"
    dc._cache.update(state=None, at=0.0)
    second = json.loads(dc.around("list_tables", "demo", False, ok_tool))
    assert second["kind"] == "capacity_starting"
    assert arm.calls.count("resume") == 1
    assert store.get(dc.KIND, "resume") and store.get(dc.KIND, "used")


def test_a_wait_that_sees_active_runs_the_tool(on, monkeypatch):
    store, arm = on
    monkeypatch.setenv(dc.ENV_WAIT, "20")
    arm.after_resume = "Resuming"
    slept = []

    def sleep(s):
        slept.append(s)
        if len(slept) == 2:
            arm.s = "Active"
    assert dc.around("list_tables", "demo", False, ok_tool, sleep=sleep) == ok_tool()
    assert arm.calls.count("resume") == 1 and sum(slept) <= 20


def test_a_wait_never_exceeds_its_setting(on, monkeypatch):
    _, arm = on
    monkeypatch.setenv(dc.ENV_WAIT, "20")
    slept = []
    out = json.loads(dc.around("list_tables", "demo", False, ok_tool, sleep=slept.append))
    assert out["kind"] == "capacity_starting" and sum(slept) <= 20


def test_a_creating_call_never_waits(on, monkeypatch):
    monkeypatch.setenv(dc.ENV_WAIT, "20")
    slept = []
    out = json.loads(dc.around("create_backend", "demo", True, ok_tool, sleep=slept.append))
    assert out["kind"] == "capacity_starting" and slept == []


def test_light_tools_run_while_it_starts(on):
    _, arm = on
    assert dc.around("list_sources", "demo", False, ok_tool) == ok_tool()
    assert arm.calls.count("resume") == 1


def test_active_sends_no_resume(on):
    _, arm = on
    arm.s = "Active"
    assert dc.around("list_tables", "demo", False, ok_tool) == ok_tool()
    assert dc.around("list_tables", "demo", False, ok_tool) == ok_tool()
    assert arm.calls == ["state"]                                 # the second call read the replica's cache


def test_another_workspace_is_never_touched(on):
    store, arm = on
    assert dc.around("list_tables", "customer-ws", False, ok_tool) == ok_tool()
    assert dc.around("list_tables", None, False, ok_tool) == ok_tool()
    assert arm.calls == [] and store.get(dc.KIND, "used") is None


def test_the_workspace_matches_by_id_or_name_case_blind(on):
    cfg = dc.config()
    assert dc.applies(cfg, "DEMO") and dc.applies(cfg, "00000000-0000-0000-0000-00000000D0D0")
    assert not dc.applies(cfg, "demo2")


def test_only_the_configured_capacity_is_called(monkeypatch):
    calls = []

    def http(method, url, headers=None, params=None):
        calls.append((method, url, dict(params or {})))

        class R:
            status_code = 200

            def json(self):
                return {"access_token": "tok", "expires_on": "9999999999"} if "identity" in url else \
                    {"properties": {"state": "Paused"}}
        return R()
    monkeypatch.setenv("IDENTITY_ENDPOINT", "http://identity.local/msi/token")
    monkeypatch.setenv("IDENTITY_HEADER", "h")
    monkeypatch.setenv("AZURE_CLIENT_ID", "client-of-the-app")
    arm = dc.Arm(CAP, http=http)
    assert arm.state() == "Paused"
    arm.resume()
    arm.suspend()
    ident = [c for c in calls if "identity" in c[1]]
    assert len(ident) == 1 and ident[0][2]["resource"] == "https://management.azure.com/" \
        and ident[0][2]["client_id"] == "client-of-the-app"
    arm_calls = [c for c in calls if "identity" not in c[1]]
    assert [(m, u) for m, u, _ in arm_calls] == [("GET", "https://management.azure.com" + CAP),
                                                 ("POST", "https://management.azure.com" + CAP + "/resume"),
                                                 ("POST", "https://management.azure.com" + CAP + "/suspend")]
    assert all(p == {"api-version": "2023-11-01"} for _, _, p in arm_calls)
    assert OTHER not in json.dumps(calls)
    with pytest.raises(dc.ArmError):
        dc.Arm("/subscriptions/x/resourceGroups/y/providers/Microsoft.Storage/storageAccounts/z")


def test_a_failing_azure_leaves_the_call_as_it_was(on):
    _, arm = on

    def broken():
        raise dc.ArmError("Azure Resource Manager answered HTTP 403 for GET the capacity")
    arm.state = broken
    assert dc.around("list_tables", "demo", False, ok_tool) == ok_tool()


def test_a_failed_resume_can_be_tried_again(on):
    store, arm = on

    def refused():
        raise dc.ArmError("HTTP 403")
    arm.resume = refused
    with pytest.raises(dc.ArmError):
        dc.wake(dc.config())
    assert store.get(dc.KIND, "resume") is None


def test_a_capacity_error_after_the_call_wakes_it(on):
    _, arm = on
    arm.s = "Active"
    failing = lambda: json.dumps({"error": "The workspace has no active Fabric capacity: CapacityNotActive.",   # noqa: E731
                                  "kind": "capacity", "hint": "..."})
    dc.state(dc.config())                                         # cached Active
    arm.s = "Paused"                                              # paused since
    out = json.loads(dc.around("list_tables", "demo", False, failing))
    assert out["kind"] == "capacity_starting" and arm.calls.count("resume") == 1


def test_a_timeout_just_after_a_wake_still_says_starting(on):
    store, arm = on
    arm.s = "Active"
    store.put(dc.KIND, "woken", {"at": dc._now()}, ttl=dc.WARMING)
    timeout = lambda: json.dumps({"error": "x", "kind": "timeout", "hint": "y"})   # noqa: E731
    assert json.loads(dc.around("list_tables", "demo", False, timeout))["kind"] == "capacity_starting"
    store.delete(dc.KIND, "woken")
    assert json.loads(dc.around("list_tables", "demo", False, timeout))["kind"] == "timeout"


def test_other_errors_pass_through(on):
    _, arm = on
    arm.s = "Active"
    no_access = json.dumps({"error": "x", "kind": "no_access", "hint": "y"})
    assert dc.around("list_tables", "demo", False, lambda: no_access) == no_access


def test_used_is_written_at_most_once_a_minute(on, monkeypatch):
    store, arm = on
    arm.s = "Active"
    t = [1_000_000.0]
    monkeypatch.setattr(dc, "_now", lambda: t[0])
    writes = []
    real = store.put
    monkeypatch.setattr(store, "put", lambda *a, **k: (writes.append(a[1]), real(*a, **k)))
    for step in (0, 10, 30, 59):
        t[0] = 1_000_000.0 + step
        dc.around("list_tables", "demo", False, ok_tool)
    assert writes.count("used") == 1
    t[0] = 1_000_000.0 + 61
    dc.around("list_tables", "demo", False, ok_tool)
    assert writes.count("used") == 2 and store.get(dc.KIND, "used")[0]["at"] == 1_000_061.0


def test_a_started_create_is_kept_in_flight(on):
    store, arm = on
    arm.s = "Active"
    started = json.dumps({"error": "Fabric is still working", "kind": "timeout",
                          "started": {"name": "shop_api", "operation": None, "check": "name"}, "hint": "..."})
    assert dc.around("create_backend", "demo", True, lambda: started) == started
    assert store.get(dc.KIND, "inflight")[0]["until"] > dc._now() + dc.IN_FLIGHT - 5


# ------------------------------------------------------------------ the idle job ---------------------------------

@pytest.fixture
def job(on, monkeypatch):
    store, arm = on
    arm.s = "Active"
    monkeypatch.setenv("KRUSGRAPH_REGISTRATION_STORE", "https://acct.table.core.windows.net/t")   # only read as "shared"
    return store, arm


NOW = 2_000_000_000.0


def test_the_job_suspends_only_when_idle(job):
    store, arm = job
    store.put(dc.KIND, "used", {"at": NOW - 29 * 60})
    assert capacity_idle.decide(NOW)["action"] == "none" and "suspend" not in arm.calls
    store.put(dc.KIND, "used", {"at": NOW - 31 * 60})
    out = capacity_idle.decide(NOW)
    assert out["action"] == "suspended" and arm.calls.count("suspend") == 1


def test_the_job_respects_the_idle_setting(job, monkeypatch):
    store, arm = job
    monkeypatch.setenv(dc.ENV_IDLE, "60")
    store.put(dc.KIND, "used", {"at": NOW - 45 * 60})
    assert capacity_idle.decide(NOW)["action"] == "none"
    monkeypatch.setenv(dc.ENV_IDLE, "1")                          # below the floor of 10 minutes
    store.put(dc.KIND, "used", {"at": NOW - 5 * 60})
    assert capacity_idle.decide(NOW)["action"] == "none" and "suspend" not in arm.calls


def test_the_job_never_suspends_with_a_create_in_flight(job):
    store, arm = job
    store.put(dc.KIND, "used", {"at": NOW - 3600})
    store.put(dc.KIND, "inflight", {"until": NOW + 120})
    out = capacity_idle.decide(NOW)
    assert out["action"] == "none" and "in flight" in out["reason"] and "suspend" not in arm.calls


def test_the_job_waits_after_a_wake(job):
    store, arm = job
    store.put(dc.KIND, "used", {"at": NOW - 3600})
    store.put(dc.KIND, "resume", {"at": NOW - 10}, ttl=dc.RESUME_LOCK)
    assert capacity_idle.decide(NOW)["action"] == "none" and "suspend" not in arm.calls


def test_keep_awake_overrides(job, monkeypatch):
    store, arm = job
    store.put(dc.KIND, "used", {"at": NOW - 3600})
    monkeypatch.setenv(dc.ENV_KEEP, "2033-05-18T05:00:00+00:00")   # after NOW
    out = capacity_idle.decide(NOW)
    assert out["action"] == "none" and "kept awake" in out["reason"] and "suspend" not in arm.calls
    monkeypatch.setenv(dc.ENV_KEEP, "2033-05-18T03:00:00Z")        # before NOW
    assert capacity_idle.decide(NOW)["action"] == "suspended"


def test_the_job_does_nothing_unless_active(job):
    store, arm = job
    store.put(dc.KIND, "used", {"at": NOW - 3600})
    for s in ("Paused", "Resuming", "Suspending", "Scaling"):
        arm.s = s
        assert capacity_idle.decide(NOW)["action"] == "none"
    assert "suspend" not in arm.calls


def test_the_job_starts_counting_without_a_record(job):
    store, arm = job
    out = capacity_idle.decide(NOW)
    assert out["action"] == "none" and store.get(dc.KIND, "used")[0]["at"] == NOW and "suspend" not in arm.calls


def test_the_job_needs_the_shared_store(job, monkeypatch):
    store, arm = job
    store.put(dc.KIND, "used", {"at": NOW - 3600})
    monkeypatch.delenv("KRUSGRAPH_REGISTRATION_STORE")
    assert capacity_idle.decide(NOW)["action"] == "none" and arm.calls == []
    monkeypatch.setenv("KRUSGRAPH_REGISTRATION_STORE", "memory")
    assert capacity_idle.decide(NOW)["action"] == "none" and arm.calls == []


def test_the_job_is_off_by_default(monkeypatch, capsys):
    monkeypatch.delenv(dc.ENV_ID, raising=False)
    assert capacity_idle.main() == 0
    line = json.loads(capsys.readouterr().out)
    assert line["event"] == "demo_capacity.idle" and line["action"] == "none" and line["reason"].startswith("off")


def test_the_job_fails_visibly_when_azure_fails(job, capsys):
    import time
    store, arm = job
    store.put(dc.KIND, "used", {"at": time.time() - 3600})        # main() reads the clock

    def refused():
        raise dc.ArmError("Azure Resource Manager answered HTTP 403 for POST /suspend")
    arm.suspend = refused
    assert capacity_idle.main() == 1
    assert json.loads(capsys.readouterr().out)["action"] == "error"


# ------------------------------------------------------------------ the server's wiring --------------------------

def test_every_tool_call_goes_through_the_hook(on, monkeypatch):
    from fabric_backend import server
    _, arm = on
    seen = []

    def list_tables(workspace: str, source: str = "", ctx=None) -> str:
        seen.append(workspace)
        return ok_tool()
    wrapped = server._instrumented(list_tables, "list_tables")
    out = json.loads(wrapped(workspace="demo", source="demo_lh"))
    assert out["kind"] == "capacity_starting" and seen == [] and arm.calls.count("resume") == 1
    assert wrapped(workspace="elsewhere") == ok_tool() and seen == ["elsewhere"]
    monkeypatch.delenv(dc.ENV_ID)
    arm.calls.clear()
    assert wrapped(workspace="demo") == ok_tool() and arm.calls == []


def test_the_kind_is_known_to_the_error_layer():
    from fabric_backend import errors
    assert "capacity_starting" in errors.HINTS and "capacity_starting" in inspect.getdoc(errors)
    assert "democap" in rs.KINDS


def test_a_full_deploy_run_keeps_the_settings():
    import importlib.util
    spec = importlib.util.spec_from_file_location("azure_containerapp", ROOT / "deploy" / "azure_containerapp.py")
    d = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(d)
    assert set(dc.SETTINGS) <= set(d.OPERATOR_VALUES.values())


def test_the_reviewer_is_told_about_the_first_minute():
    text = (ROOT / "deploy" / "SUBMISSION.md").read_text(encoding="utf-8")
    assert "about a minute" in text and "DEMO-CAPACITY-ON-DEMAND.md" in text


GUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)


@pytest.mark.parametrize("rel", ["fabric_backend/demo_capacity.py", "fabric_backend/capacity_idle.py",
                                 "deploy/demo-capacity-job.sh", "docs/DEMO-CAPACITY-ON-DEMAND.md"])
def test_no_ids_in_the_new_files(rel):
    text = (ROOT / rel).read_text(encoding="utf-8")
    assert not GUID.search(text), rel                             # a tenant, subscription, workspace or item id
