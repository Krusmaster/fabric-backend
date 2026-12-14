"""OPS1 (14 December 2026): tools/fabric_ops.sh, the maintainer's Fabric capacity and workspace chores.

The script runs with a fake `az` first on PATH: a small Python program that records every call (argv as JSON lines)
and answers with canned JSON from a scenario file. Names and ids here are placeholders, never real ones.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "tools" / "fabric_ops.sh"
FABRIC = "https://api.fabric.microsoft.com"

pytestmark = pytest.mark.skipif(shutil.which("bash") is None or shutil.which("jq") is None,
                                reason="needs bash and jq (both are in Azure Cloud Shell and on the CI runner)")

FAKE_AZ = r'''#!PYTHON
import json, os, sys
argv = sys.argv[1:]
scenario = json.load(open(os.environ["FAKE_AZ_SCENARIO"]))
state_path = os.environ["FAKE_AZ_STATE"]
state = json.load(open(state_path)) if os.path.exists(state_path) else {}
with open(os.environ["FAKE_AZ_LOG"], "a") as log:
    log.write(json.dumps(argv) + "\n")

def opt(name):
    return argv[argv.index(name) + 1] if name in argv else None

def answer(value):
    if isinstance(value, dict) and "seq" in value:      # a sequence: one entry per call, the last one repeats
        key = json.dumps(value)
        i = state.get(key, 0)
        state[key] = i + 1
        json.dump(state, open(state_path, "w"))
        value = value["seq"][min(i, len(value["seq"]) - 1)]
    if isinstance(value, dict) and "fail" in value:
        sys.stderr.write(value["fail"] + "\n")
        sys.exit(1)
    if value is not None and opt("--output") != "none":
        print(json.dumps(value))
    sys.exit(0)

words = [a for a in argv if not a.startswith("-")]
if words[:2] == ["account", "show"]:
    answer({"id": "sub-a", "name": "Placeholder A"})
if words[:2] == ["account", "list"]:
    answer(scenario["accounts"])
if words[:2] == ["resource", "list"]:
    answer(scenario["arm"].get(opt("--subscription"), []))
if words[:2] == ["resource", "show"]:
    value = scenario["arm_state"][opt("--ids")]
    if isinstance(value, dict) and "seq" in value:
        key = "state:" + opt("--ids")
        i = state.get(key, 0)
        state[key] = i + 1
        json.dump(state, open(state_path, "w"))
        value = value["seq"][min(i, len(value["seq"]) - 1)]
    answer({"id": opt("--ids"), "properties": {"state": value}})
if words[:2] == ["resource", "invoke-action"]:
    answer(scenario.get("invoke", {}).get(opt("--action")))
if words[:1] == ["rest"]:
    url = opt("--url")
    path = url[len("https://api.fabric.microsoft.com"):]
    table = scenario["get"] if opt("--method") == "get" else scenario.get("post", {})
    if path not in table and opt("--method") == "post":
        answer(None)
    if path not in table:
        sys.stderr.write("fake az: no answer for " + path + "\n")
        sys.exit(3)
    answer(table[path])
sys.stderr.write("fake az: unexpected call " + json.dumps(argv) + "\n")
sys.exit(2)
'''

ARM_DEMO = "/subscriptions/sub-b/resourceGroups/rg-demo/providers/Microsoft.Fabric/capacities/capdemo"
ARM_OTHER = "/subscriptions/sub-a/resourceGroups/rg-other/providers/Microsoft.Fabric/capacities/capother"


def scenario(**over):
    """Two subscriptions; the demo capacity is in the second, not the default one. The demo workspace sits on the
    other, paused capacity (what happened on 14 December 2026)."""
    base = {
        "accounts": [{"id": "sub-a", "name": "Placeholder A", "state": "Enabled", "isDefault": True},
                     {"id": "sub-b", "name": "Placeholder B", "state": "Enabled", "isDefault": False},
                     {"id": "sub-c", "name": "Placeholder C", "state": "Disabled", "isDefault": False}],
        "arm": {"sub-a": [{"id": ARM_OTHER, "name": "capother", "resourceGroup": "rg-other", "sku": {"name": "F2"}}],
                "sub-b": [{"id": ARM_DEMO, "name": "capdemo", "resourceGroup": "rg-demo", "sku": {"name": "F2"}}]},
        "arm_state": {ARM_DEMO: "Paused", ARM_OTHER: "Paused"},
        "get": {
            "/v1/capacities": {"value": [
                {"id": "fab-cap-demo", "displayName": "capdemo", "sku": "F2", "state": "Inactive"},
                {"id": "fab-cap-other", "displayName": "capother", "sku": "F2", "state": "Inactive"}]},
            "/v1/workspaces": {"value": [
                {"id": "ws-demo", "displayName": "Demo workspace", "capacityId": "fab-cap-other"},
                {"id": "ws-plain", "displayName": "Plain", "type": "Workspace"}],
                "continuationUri": FABRIC + "/v1/workspaces?continuationToken=t1"},
            "/v1/workspaces?continuationToken=t1": {"value": [
                {"id": "ws-hidden", "displayName": "Elsewhere", "capacityId": "fab-cap-unseen"}]},
            "/v1/workspaces/ws-demo": {"id": "ws-demo", "displayName": "Demo workspace", "capacityId": "fab-cap-demo"},
            "/v1/workspaces/ws-demo/lakehouses": {"value": [
                {"id": "lh-1", "displayName": "shop", "properties": {"sqlEndpointProperties": {"provisioningStatus": "Success"}}}]},
        },
    }
    base.update(over)
    return base


def run(tmp_path, args, scen, extra_env=None):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    fake = bin_dir / "az"
    fake.write_text(FAKE_AZ.replace("#!PYTHON", "#!" + sys.executable))
    fake.chmod(0o755)
    (tmp_path / "scenario.json").write_text(json.dumps(scen))
    log = tmp_path / "calls.jsonl"
    if log.exists():
        log.unlink()
    env = os.environ | {"PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
                        "FAKE_AZ_SCENARIO": str(tmp_path / "scenario.json"), "FAKE_AZ_LOG": str(log),
                        "FAKE_AZ_STATE": str(tmp_path / "state.json"), "FABRIC_OPS_POLL": "0"} | (extra_env or {})
    p = subprocess.run(["bash", str(SCRIPT), *args], env=env, capture_output=True, text=True, timeout=60)
    calls = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
    return p, calls


def changing(calls):
    """The calls that change something: an ARM action or a Fabric POST."""
    return [c for c in calls if c[:2] == ["resource", "invoke-action"]
            or (c[:1] == ["rest"] and c[c.index("--method") + 1] != "get")]


# ---- name resolution across subscriptions --------------------------------------------------------------------------

def test_start_finds_the_capacity_in_a_second_subscription_and_dry_run_changes_nothing(tmp_path):
    p, calls = run(tmp_path, ["start", "capdemo"], scenario())
    assert p.returncode == 0, p.stderr
    listed = [c[c.index("--subscription") + 1] for c in calls if c[:2] == ["resource", "list"]]
    assert listed == ["sub-a", "sub-b"]                                   # every enabled subscription, not the disabled
    assert "subscription Placeholder B, resource group rg-demo): Paused" in p.stdout
    assert f"+ az resource invoke-action --action resume --api-version 2023-11-01 --ids {ARM_DEMO}" in p.stdout
    assert "Nothing was changed" in p.stdout
    assert changing(calls) == []


def test_capacity_by_fabric_id_and_explicit_arm_id(tmp_path):
    p, calls = run(tmp_path, ["stop", "fab-cap-demo"], scenario(arm_state={ARM_DEMO: "Active", ARM_OTHER: "Paused"}))
    assert p.returncode == 0, p.stderr
    assert f"--action suspend --api-version 2023-11-01 --ids {ARM_DEMO}" in p.stdout
    p, calls = run(tmp_path, ["stop", "anything", "--capacity-id", ARM_DEMO], scenario(arm_state={ARM_DEMO: "Active"}))
    assert p.returncode == 0, p.stderr
    assert not any(c[:2] == ["account", "list"] for c in calls)           # no search with an explicit id
    assert f"--ids {ARM_DEMO}" in p.stdout


def test_capacity_not_found_is_a_clear_error(tmp_path):
    p, calls = run(tmp_path, ["start", "nosuchcap", "--apply"], scenario())
    assert p.returncode == 1
    assert "no Azure resource of type Microsoft.Fabric/capacities named 'nosuchcap'" in p.stderr
    assert "found capother, capdemo" in p.stderr and "--capacity-id" in p.stderr
    assert changing(calls) == []


def test_same_name_in_two_subscriptions_asks_for_the_id(tmp_path):
    twin = "/subscriptions/sub-a/resourceGroups/rg-x/providers/Microsoft.Fabric/capacities/capdemo"
    scen = scenario()
    scen["arm"]["sub-a"].append({"id": twin, "name": "capdemo", "resourceGroup": "rg-x"})
    p, calls = run(tmp_path, ["start", "capdemo", "--apply"], scen)
    assert p.returncode == 1 and "more than one capacity is named 'capdemo'" in p.stderr
    assert twin in p.stderr and ARM_DEMO in p.stderr and changing(calls) == []


# ---- --apply and the wait ------------------------------------------------------------------------------------------

def test_start_apply_resumes_and_waits_until_active(tmp_path):
    scen = scenario(arm_state={ARM_DEMO: {"seq": ["Paused", "Resuming", "Resuming", "Active"]}})
    p, calls = run(tmp_path, ["start", "capdemo", "--apply"], scen)
    assert p.returncode == 0, p.stderr
    assert changing(calls) == [["resource", "invoke-action", "--action", "resume", "--api-version", "2023-11-01",
                                "--ids", ARM_DEMO]]
    assert p.stdout.count("... Resuming") == 2
    assert p.stdout.rstrip().endswith("Capacity is Active.")
    assert "Nothing was changed" not in p.stdout


def test_stop_apply_waits_for_paused_and_times_out_clearly(tmp_path):
    scen = scenario(arm_state={ARM_DEMO: {"seq": ["Active", "Pausing", "Paused"]}})
    p, calls = run(tmp_path, ["after-demo", "capdemo", "--apply"], scen)
    assert p.returncode == 0, p.stderr
    assert [c[3] for c in changing(calls)] == ["suspend"] and "Capacity is Paused." in p.stdout
    scen = scenario(arm_state={ARM_DEMO: {"seq": ["Active", "Pausing"]}})
    p, calls = run(tmp_path, ["stop", "capdemo", "--apply", "--timeout", "0"], scen)
    assert p.returncode == 1 and "still Pausing after 0s" in p.stderr


def test_already_in_state_does_nothing(tmp_path):
    p, calls = run(tmp_path, ["start", "capdemo", "--apply"], scenario(arm_state={ARM_DEMO: "Active"}))
    assert p.returncode == 0 and "Already Active; nothing to do." in p.stdout and changing(calls) == []


def test_resume_without_permission_says_what_to_do(tmp_path):
    scen = scenario(invoke={"resume": {"fail": "ERROR: (AuthorizationFailed) The client does not have authorization "
                                               "to perform action. Bearer eyJhbGciOiJSUzI1NiJ9.eyJzdWIiOiJ4In0.sig"}})
    p, calls = run(tmp_path, ["start", "capdemo", "--apply"], scen)
    assert p.returncode == 1
    assert "Microsoft.Fabric/capacities/resume/action" in p.stderr and "Contributor" in p.stderr
    assert "eyJhbGci" not in p.stderr + p.stdout and "<redacted>" in p.stderr     # nothing token-like is printed


# ---- assign, demo-ready, status ------------------------------------------------------------------------------------

def test_assign_dry_run_prints_the_post_and_apply_calls_it(tmp_path):
    body = '{"capacityId":"fab-cap-demo"}'
    p, calls = run(tmp_path, ["assign", "Demo workspace", "capdemo"], scenario())
    assert p.returncode == 0, p.stderr
    assert (f"+ az rest --method post --resource {FABRIC} --url {FABRIC}/v1/workspaces/ws-demo/assignToCapacity "
            f"--body '{body}'") in p.stdout
    assert changing(calls) == [] and "Nothing was changed" in p.stdout
    p, calls = run(tmp_path, ["assign", "ws-demo", "fab-cap-demo", "--apply"], scenario())
    assert p.returncode == 0, p.stderr
    assert changing(calls) == [["rest", "--method", "post", "--resource", FABRIC, "--url",
                                f"{FABRIC}/v1/workspaces/ws-demo/assignToCapacity", "--body", body]]
    assert "Workspace is now on capdemo." in p.stdout


def test_assign_without_workspace_admin_says_what_to_do(tmp_path):
    scen = scenario(post={"/v1/workspaces/ws-demo/assignToCapacity": {
        "fail": 'Forbidden({"errorCode":"InsufficientPrivileges","message":"The caller does not have sufficient permissions"})'}})
    p, calls = run(tmp_path, ["assign", "Demo workspace", "capdemo", "--apply"], scen)
    assert p.returncode == 1
    assert "Admin role on the workspace" in p.stderr and "InsufficientPrivileges" in p.stderr


def test_demo_ready_apply_starts_assigns_and_lists_lakehouses(tmp_path):
    active = {"value": [{"id": "fab-cap-demo", "displayName": "capdemo", "sku": "F2", "state": "Active"},
                        {"id": "fab-cap-other", "displayName": "capother", "sku": "F2", "state": "Inactive"}]}
    scen = scenario(arm_state={ARM_DEMO: {"seq": ["Paused", "Resuming", "Active"]}})
    inactive = scen["get"]["/v1/capacities"]
    scen["get"]["/v1/capacities"] = {"seq": [inactive, inactive, active]}
    moved = [{"id": "ws-demo", "displayName": "Demo workspace", "capacityId": "fab-cap-demo"}]
    scen["get"]["/v1/workspaces"] = {"seq": [scen["get"]["/v1/workspaces"], scen["get"]["/v1/workspaces"],
                                             {"value": moved}]}
    p, calls = run(tmp_path, ["demo-ready", "Demo workspace", "capdemo", "--apply"], scen)
    assert p.returncode == 0, p.stderr + p.stdout
    assert [c[1] if c[0] == "resource" else c[c.index("--url") + 1] for c in changing(calls)] == [
        "invoke-action", f"{FABRIC}/v1/workspaces/ws-demo/assignToCapacity"]
    assert "Fabric sees the capacity as Active." in p.stdout
    assert "1 lakehouse(s)" in p.stdout and "shop (SQL endpoint Success)" in p.stdout and "Ready:" in p.stdout


def test_demo_ready_dry_run_changes_nothing(tmp_path):
    p, calls = run(tmp_path, ["demo-ready", "Demo workspace", "capdemo"], scenario())
    assert p.returncode == 0, p.stderr
    assert "--action resume" in p.stdout and "assignToCapacity" in p.stdout and "Skipped until" in p.stdout
    assert changing(calls) == [] and not any("lakehouses" in " ".join(c) for c in calls)


def test_status_flags_a_workspace_on_an_inactive_capacity(tmp_path):
    p, calls = run(tmp_path, ["status"], scenario())
    assert p.returncode == 0, p.stderr
    lines = p.stdout.splitlines()
    cap = next(line for line in lines if line.strip().startswith("capdemo"))
    assert "F2" in cap and "Inactive" in cap and "Placeholder B" in cap and "rg-demo" in cap
    ws = next(line for line in lines if line.strip().startswith("Demo workspace"))
    assert "capother" in ws and "INACTIVE CAPACITY (Inactive)" in ws
    assert "no Fabric capacity" in next(line for line in lines if line.strip().startswith("Plain"))
    assert "not visible to you" in next(line for line in lines if line.strip().startswith("Elsewhere"))   # page 2
    assert "bash tools/fabric_ops.sh start capother --apply" in p.stdout
    assert changing(calls) == []
    p, _ = run(tmp_path, ["status", "--workspace", "ws-demo"], scenario())
    assert "Demo workspace" in p.stdout and "Plain" not in p.stdout


def test_status_apply_is_still_read_only_and_usage_errors(tmp_path):
    p, calls = run(tmp_path, ["status", "--apply"], scenario())
    assert p.returncode == 0 and changing(calls) == []
    p, calls = run(tmp_path, ["assign", "only-one"], scenario())
    assert p.returncode == 1 and "assign takes WORKSPACE CAPACITY" in p.stderr and calls == []
    p, calls = run(tmp_path, ["delete", "x"], scenario())
    assert p.returncode == 1 and "unknown command" in p.stderr


def test_the_script_names_no_real_ids_and_fetches_no_token():
    text = SCRIPT.read_text()
    assert "get-access-token" not in text and "client-secret" not in text and "service-principal" not in text
    import re
    assert not re.search(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", text, re.I)
