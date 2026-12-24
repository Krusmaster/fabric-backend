"""Round ENV1: tools/app_setting.py, the rules behind .github/workflows/app-setting.yml."""
import json
from pathlib import Path

import pytest

from tools import app_setting as a

ENV = [{"name": "KRUSGRAPH_WORKLOAD_ALLOWED_TENANTS", "value": "t1,t2"},
       {"name": "KRUSGRAPH_CHECK_CHIPS", "value": "1"},
       {"name": "KRUSGRAPH_STAGE", "secretRef": "stage-ref"}]


def test_add_keeps_order_and_is_idempotent():
    arg, _ = a.plan("KRUSGRAPH_WORKLOAD_ALLOWED_TENANTS", "add", "t3", ENV)
    assert arg == "KRUSGRAPH_WORKLOAD_ALLOWED_TENANTS=t1,t2,t3"
    arg, summary = a.plan("KRUSGRAPH_WORKLOAD_ALLOWED_TENANTS", "add", "t2", ENV)
    assert arg == "" and "nothing to change" in summary


def test_remove_one_item():
    arg, _ = a.plan("KRUSGRAPH_WORKLOAD_ALLOWED_TENANTS", "remove", "t1", ENV)
    assert arg == "KRUSGRAPH_WORKLOAD_ALLOWED_TENANTS=t2"


def test_set_new_and_unchanged():
    assert a.plan("KRUSGRAPH_STUDIO_VIEW", "set", "1", ENV)[0] == "KRUSGRAPH_STUDIO_VIEW=1"
    assert a.plan("KRUSGRAPH_CHECK_CHIPS", "set", "1", ENV)[0] == ""


@pytest.mark.parametrize("name,mode,value", [
    ("ENTRA_CLIENT_ID", "set", "x"),                       # not KRUSGRAPH_
    ("KRUSGRAPH_METRICS_TOKEN", "set", "x"),               # secret-looking name
    ("KRUSGRAPH_REGISTRATION_KEY", "set", "x"),
    ("KRUSGRAPH_STAGE", "set", "x"),                       # read from a secret reference
    ("KRUSGRAPH_CHECK_CHIPS", "set", "1; rm -rf /"),       # not a plain value
    ("KRUSGRAPH_CHECK_CHIPS", "set", "a\nb"),
    ("KRUSGRAPH_CHECK_CHIPS", "set", "$(id)"),
    ("KRUSGRAPH_WORKLOAD_ALLOWED_TENANTS", "add", "t3,t4"),  # one item only
    ("KRUSGRAPH_WORKLOAD_ALLOWED_TENANTS", "add", ""),
    ("KRUSGRAPH_CHECK_CHIPS", "replace", "1"),
])
def test_refused(name, mode, value):
    with pytest.raises(a.Refused):
        a.plan(name, mode, value, ENV)


def test_cli_prints_the_argument(tmp_path, capsys):
    current = tmp_path / "env.json"
    current.write_text(json.dumps(ENV))
    assert a.main(["plan", "--name", "KRUSGRAPH_WORKLOAD_ALLOWED_TENANTS", "--mode", "add", "--value", "t3",
                   "--current-json", str(current)]) == 0
    assert json.loads(capsys.readouterr().out)["argument"].endswith("t1,t2,t3")
    assert a.main(["plan", "--name", "KRUSGRAPH_METRICS_TOKEN", "--mode", "set", "--value", "x",
                   "--current-json", str(current)]) == 2


def test_workflow_passes_inputs_through_env_only():
    text = (Path(__file__).resolve().parents[1] / ".github/workflows/app-setting.yml").read_text()
    run_lines = [line for line in text.splitlines() if "${{ inputs." in line]
    assert run_lines and all(line.strip().startswith(("NAME:", "MODE:", "VALUE:")) for line in run_lines)
    assert "github.actor == github.repository_owner" in text and "refs/heads/main" in text
    assert "workflow_dispatch" in text and "pull_request" not in text
