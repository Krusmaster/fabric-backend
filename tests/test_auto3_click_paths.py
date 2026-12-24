"""AUTO3: one click path for putting a workspace on a capacity (Learn's "Workspace settings → Workspace type → Edit"),
and the demo capacity's optional Fabric id, so that a demo workspace on another capacity is said at once. Synthetic
answers and stubbed reads only: no test reaches Fabric or Azure. Ids are invented."""
import json
import pathlib

import pytest

from fabric_backend import admin_steps, demo_capacity as dc, errors, missing, registration_store as rs, start_guide

ROOT = pathlib.Path(__file__).resolve().parents[1]
PATH = "Workspace settings → Workspace type → Edit"


# ------------------------------------------------------------------ the click path -------------------------------

def test_the_shared_path_is_learns():
    assert errors.WORKSPACE_TYPE_PATH == PATH and errors.WORKSPACE_TYPE_STEPS[-1] == "Edit"
    assert errors.LEARN_REASSIGN.endswith("#reassign-a-workspace-to-a-different-capacity")


def test_every_capacity_answer_names_the_shared_path():
    for case in ("not_active", "no_capacity"):
        assign = next(f for f in errors.capacity_fixes(case) if f["fix"].startswith("Assign"))
        assert f"the workspace → {PATH} → a Fabric type" in assign["click_path"]          # AUTO4: Learn's path only
        assert "License info" not in assign["click_path"] and "older screens" not in assign["click_path"]
    na = errors.classify_http(400, json.dumps({"errorCode": "CapacityNotActive", "message": "x"}))
    no = errors.classify_http(400, json.dumps({"errorCode": "WorkspaceNotOnCapacity", "message": "x"}))
    assert PATH in na["hint"] and PATH in no["hint"]
    row = next(r for r in missing.block(workspace={"id": "w", "name": "w", "capacity_id": None}, sources=[{"name": "lh"}])["rows"]
               if r["need"] == "capacity")
    assert "Workspace type" in row["click_path"] and "License info" not in row["click_path"]
    assert PATH in dc.OTHER_CAPACITY_HINT


def test_the_admin_step_and_the_start_trouble_list_use_it():
    step = next(s for s in admin_steps.steps() if s.id == "capacity")
    assert step.setting == "Workspace type" and step.path[-3:] == errors.WORKSPACE_TYPE_STEPS
    assert ("Learn: Reassign a workspace to a different capacity", errors.LEARN_REASSIGN) in step.links
    trouble = dict((k, do) for k, _see, do in start_guide.troubles())["capacity"]
    assert f"<strong>{PATH}</strong>" in trouble and "License info" not in trouble


TEXT = {".py", ".md", ".html", ".ts", ".tsx", ".js", ".json", ".txt"}


def _files():
    for top in ("fabric_backend", "workload/Workload", "site", "docs"):
        base = ROOT / top
        if not base.exists():
            continue
        for p in base.rglob("*"):
            if p.is_file() and p.suffix in TEXT and "node_modules" not in p.parts and "__pycache__" not in p.parts:
                yield p


def test_license_info_is_no_longer_named():
    """AUTO4: Learn names only Workspace settings → Workspace type → Edit; no page, answer or doc gives the older name."""
    stale = []
    for p in _files():
        rel = p.relative_to(ROOT).as_posix()
        if rel == "docs/PROSE-TRIAL.md":            # n142's record of a past prose trial, quoted as it was then
            continue
        text = p.read_text(encoding="utf-8", errors="ignore")
        for line in text.splitlines():
            if "License info" in line or "WORKSPACE_TYPE_OLDER" in line:
                stale.append(f"{rel}: {line.strip()[:120]}")
    assert not stale, stale


def test_the_docs_and_the_support_page_name_the_path():
    docs = (ROOT / "fabric_backend" / "page_templates" / "DOCS.md").read_text(encoding="utf-8")
    support = (ROOT / "fabric_backend" / "page_templates" / "support.html").read_text(encoding="utf-8")
    assert docs.count(PATH) >= 2 and PATH in support


# ------------------------------------------------------------------ the demo capacity's Fabric id ---------------

ARM_ID = "/subscriptions/sub-demo/resourceGroups/rg-demo/providers/Microsoft.Fabric/capacities/demofabric"
DEMO_FABRIC = "99999999-8888-7777-6666-555555555555"
OTHER = "11111111-2222-3333-4444-555555555555"
WS = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"


def _not_active(cap):
    return json.dumps(errors.classify_http(400, json.dumps({"errorCode": "CapacityNotActive",
                                                            "message": f"Capacity {cap} is not active"}),
                                           f"workspace '{WS}'"))


class Arm:
    capacity_id = ARM_ID

    def __init__(self, s):
        self.s, self.calls = s, []

    def state(self):
        self.calls.append("state")
        return self.s

    def resume(self):
        self.calls.append("resume")


@pytest.fixture
def demo(monkeypatch):
    monkeypatch.setenv(dc.ENV_ID, ARM_ID)
    monkeypatch.setenv(dc.ENV_WORKSPACES, "demo")
    monkeypatch.setenv(dc.ENV_WAIT, "0")
    monkeypatch.setenv(dc.ENV_FABRIC_ID, DEMO_FABRIC.upper())          # case-blind
    store = rs.MemoryStore()
    arm = Arm("Active")
    dc.use(store, arm)
    arm.store = store
    yield arm
    dc.use(None, None)


def _after(arm, text):
    """The hook's after-step on its own: the state before the call was Active, so only after() can call Azure."""
    return json.loads(dc.after(dc.config(), text, "demo", "list_tables"))


def test_another_guid_is_said_at_once_without_reading_the_state(demo, capsys):
    demo.store.put(dc.KIND, "woken", {"at": dc._now()}, ttl=dc.WARMING)    # just woken: AUTO2 would say "starting"
    out = _after(demo, _not_active(OTHER))
    assert out["kind"] == "capacity"
    assert out["error"].startswith(f"This demo workspace is not on the demo capacity: Fabric names capacity {OTHER}")
    assert out["demo_capacity"] == {"state": "not read", "workspace_on_other_capacity": True, "by": "capacity id"}
    assert PATH in out["hint"] and len(out["fixes"]) == 2
    assert demo.calls == []                                              # no state read, no resume
    assert DEMO_FABRIC not in json.dumps(out) and DEMO_FABRIC.upper() not in json.dumps(out)
    line = [json.loads(x) for x in capsys.readouterr().err.splitlines() if "workspace_on_other_capacity" in x][0]
    assert line["fabric_capacity"] == OTHER and line["by"] == "fabric_id" and line["demo_capacity_state"] == "not read"


def test_a_paused_demo_capacity_is_not_woken_for_another_capacitys_error(demo):
    demo.s = "Paused"
    out = _after(demo, _not_active(OTHER))
    assert out["demo_capacity"]["workspace_on_other_capacity"] is True and demo.calls == []


def test_the_demo_capacitys_own_guid_goes_on_as_before(demo):
    demo.s = "Paused"
    assert _after(demo, _not_active(DEMO_FABRIC))["kind"] == "capacity_starting"
    assert demo.calls == ["state", "resume"]


def test_no_guid_goes_on_as_before(demo):
    out = _after(demo, json.dumps(errors.classify_http(400, '{"errorCode": "CapacityNotActive", "message": "paused"}')))
    assert out["demo_capacity"] == {"state": "Active", "workspace_on_other_capacity": True} and demo.calls == ["state"]


def test_the_workspace_guid_is_never_taken_for_a_capacity(demo):
    text = json.dumps(errors.classify_http(400, '{"errorCode": "CapacityNotActive", "message": "paused"}',
                                           f"workspace '{WS}'"))
    assert WS in text and dc.named_capacity(json.loads(text)["error"]) == ""
    assert _after(demo, text)["demo_capacity"]["state"] == "Active"     # AUTO2's path, the state was read


@pytest.mark.parametrize("value", ["", "not-a-guid", ARM_ID])
def test_unset_or_malformed_behaves_as_auto2_left_it(demo, monkeypatch, value, capsys):
    monkeypatch.setenv(dc.ENV_FABRIC_ID, value)
    assert dc.config().fabric_id == ""
    demo.store.put(dc.KIND, "woken", {"at": dc._now()}, ttl=dc.WARMING)
    assert _after(demo, _not_active(OTHER))["kind"] == "capacity_starting" and demo.calls == ["state"]
    assert ("bad_setting" in capsys.readouterr().err) == bool(value)


def test_a_timeout_is_not_read_for_a_guid(demo):
    t = json.dumps({"error": f"Capacity {OTHER} timed out", "kind": "timeout", "hint": "x"})
    _after(demo, t)
    assert demo.calls == ["state"]


def test_the_whole_hook_with_the_setting(demo):
    out = json.loads(dc.around("list_tables", "demo", False, lambda: _not_active(OTHER)))
    assert out["demo_capacity"]["by"] == "capacity id" and demo.calls == ["state"]    # only before()'s read


def test_the_setting_is_documented_and_carried_by_a_full_deploy():
    """AUTO4: in SETTINGS and in deploy/'s OPERATOR_VALUES, so a full deploy run keeps it; the doc no longer says it
    must be set again by hand after one."""
    import importlib.util
    doc = (ROOT / "docs" / "DEMO-CAPACITY-ON-DEMAND.md").read_text(encoding="utf-8")
    assert dc.ENV_FABRIC_ID in doc and "adds it as an app setting by hand once" in doc
    assert "sets it again after a full deploy run" not in doc and "not in `OPERATOR_VALUES`" not in doc
    assert dc.ENV_FABRIC_ID in dc.SETTINGS
    spec = importlib.util.spec_from_file_location("azure_containerapp", ROOT / "deploy" / "azure_containerapp.py")
    d = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(d)
    assert d.OPERATOR_VALUES["demo_capacity_fabric_id"] == dc.ENV_FABRIC_ID
    carried = d.carried_flags({}, {dc.ENV_FABRIC_ID: " " + DEMO_FABRIC + " "})
    assert carried == {dc.ENV_FABRIC_ID: DEMO_FABRIC}
    assert d.carried_flags({"demo_capacity_fabric_id": DEMO_FABRIC}, {dc.ENV_FABRIC_ID: OTHER}) == {}
