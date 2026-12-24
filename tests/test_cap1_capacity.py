"""CAP1 (14 December 2026): .github/workflows/capacity.yml starts, pauses or reads one Fabric capacity. Nothing here
calls Azure: the tests read the workflow and its doc."""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
TEXT = (ROOT / ".github" / "workflows" / "capacity.yml").read_text()
WF = yaml.safe_load(TEXT)
ON = WF.get("on", WF.get(True))


def test_triggers_are_a_choice_by_hand_and_an_evening_schedule():
    inputs = ON["workflow_dispatch"]["inputs"]["action"]
    assert inputs["options"] == ["status", "resume", "suspend"]
    assert inputs["default"] == "status"
    assert len(ON["schedule"]) == 1
    assert set(ON) == {"workflow_dispatch", "schedule"}


def test_only_the_capacity_job_gets_an_oidc_token():
    assert WF["permissions"] == {"contents": "read"}
    assert WF["jobs"]["gate"]["permissions"] == {"contents": "read"}
    assert WF["jobs"]["capacity"]["permissions"] == {"contents": "read", "id-token": "write"}
    assert WF["jobs"]["capacity"]["if"] == "needs.gate.outputs.go == 'true'"


def test_gate_is_dormant_without_the_variable_and_off_main():
    run = WF["jobs"]["gate"]["steps"][0]["run"]
    assert '[ -n "$CAPACITY_ID" ]' in run
    assert "refs/heads/main" in run
    assert "Microsoft.Fabric/capacities/" in run
    assert '[ "$AUTOSTOP" = on ]' in run and "action=suspend" in run


def test_no_secret_and_the_id_is_masked_before_login():
    assert "secrets." not in TEXT
    steps = WF["jobs"]["capacity"]["steps"]
    assert steps[0]["run"] == 'echo "::add-mask::$CAPACITY_ID"'
    assert steps[1]["uses"].startswith("azure/login@")
    assert "client-secret" not in steps[1]["with"]


def test_only_read_resume_and_suspend():
    run = WF["jobs"]["capacity"]["steps"][2]["run"]
    assert 'invoke-action --action "$ACTION"' in run
    for word in ("delete", "az resource update", "--set", "sku.name="):
        assert word not in run
    assert "echo \"$CAPACITY_ID\"" not in run


def test_doc_gives_a_role_limited_to_the_three_actions():
    doc = (ROOT / "docs" / "CAPACITY-START-STOP.md").read_text()
    for action in ("capacities/read", "capacities/resume/action", "capacities/suspend/action"):
        assert action in doc
    assert '"AssignableScopes": ["$CAP"]' in doc
    assert "KRUSGRAPH_CAPACITY_ID" in doc and "KRUSGRAPH_CAPACITY_AUTOSTOP" in doc
