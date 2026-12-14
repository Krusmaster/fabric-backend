"""AUTO2: "What is missing?" in the start path, the capacity error with content, and a demo workspace on another
capacity said at once. Synthetic HTTP answers and stubbed reads only: no test reaches Fabric or Azure. Ids are invented."""
import json

import pytest

from fabric_backend import demo_capacity as dc, errors, missing, registration_store as rs, server

WS = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
CAPID = "11111111-2222-3333-4444-555555555555"
NOT_ACTIVE = json.dumps({"errorCode": "CapacityNotActive", "message": f"Capacity {CAPID} is not active"})
NOT_ON = json.dumps({"errorCode": "WorkspaceNotOnCapacity", "message": "The workspace is not assigned to a capacity"})


def _no_token(text: str) -> None:
    assert "Bearer" not in text and "eyJ" not in text and "Authorization" not in text


# ------------------------------------------------------------------ the capacity answer --------------------------

def test_an_inactive_capacity_says_the_workspace_is_on_one_and_names_both_fixes():
    a = errors.classify_http(400, NOT_ACTIVE, f"workspace '{WS}', source 'lh'")
    assert a["kind"] == "capacity" and a["capacity_case"] == "not_active"
    assert a["error"].startswith("The workspace is assigned to a Fabric capacity that is not active")
    assert "Another capacity in your organisation may well be active" in a["error"]
    assert f"Fabric said: CapacityNotActive. Capacity {CAPID} is not active." in a["error"]
    assert a["hint"].startswith("Two fixes: resume that capacity") and "trial" in a["hint"]
    assert a["hint"].endswith(errors.docs_url("first-time-errors"))
    resume, assign = a["fixes"]
    assert resume["learn"] == errors.LEARN_PAUSE_RESUME and "Resume" in resume["click_path"]
    assert "billing" in resume["note"]
    call = assign["call"]
    assert call["method"] == "POST" and call["url"] == f"https://api.fabric.microsoft.com/v1/workspaces/{WS}/assignToCapacity"
    assert call["body"] == {"capacityId": "<the id of an active capacity>"} and call["learn"] == errors.LEARN_ASSIGN_CALL
    assert "GET https://api.fabric.microsoft.com/v1/capacities" in call["find_capacity"]
    assert "does not send it" in call["note"]
    _no_token(json.dumps(a))


def test_a_workspace_named_by_name_gets_the_placeholder_not_a_guess():
    a = errors.classify_http(400, NOT_ACTIVE, "workspace 'demo'")
    assert "/v1/workspaces/{workspaceId}/assignToCapacity" in a["fixes"][1]["call"]["url"]


def test_no_capacity_at_all_offers_assignment_and_a_trial():
    a = errors.classify_http(403, NOT_ON)
    assert a["capacity_case"] == "no_capacity" and "not assigned to any Fabric capacity" in a["error"]
    assert [f["fix"] for f in a["fixes"]] == ["Assign the workspace to a capacity that is active",
                                              "No capacity at all: start a Fabric trial"]


@pytest.mark.parametrize("body,case", [(NOT_ACTIVE, "not_active"), (NOT_ON, "no_capacity"),
                                       ('{"message": "The capacity is paused"}', "not_active"),
                                       ("capacity unavailable", "unknown")])
def test_the_case_is_read_from_the_code_or_the_words(body, case):
    assert errors.classify_http(400, body)["capacity_case"] == case


def test_a_create_refused_for_capacity_carries_the_same_content():
    out = server._consent({"http": 403, "body": NOT_ACTIVE}, "Item.ReadWrite.All", "creating the semantic model 'm'")
    assert out["kind"] == "capacity" and out["capacity_case"] == "not_active" and out["fabric_error_code"] == "CapacityNotActive"
    assert out["error"].startswith("Fabric refused creating the semantic model 'm' (HTTP 403). The workspace is assigned")
    assert len(out["fixes"]) == 2


# ------------------------------------------------------------------ the demo workspace on another capacity --------

class Arm:
    capacity_id = "/subscriptions/sub-demo/resourceGroups/rg-demo/providers/Microsoft.Fabric/capacities/demofabric"

    def __init__(self, s):
        self.s, self.calls = s, []

    def state(self):
        self.calls.append("state")
        return self.s

    def resume(self):
        self.calls.append("resume")


@pytest.fixture
def demo(monkeypatch):
    monkeypatch.setenv(dc.ENV_ID, Arm.capacity_id)
    monkeypatch.setenv(dc.ENV_WORKSPACES, "demo")
    monkeypatch.setenv(dc.ENV_WAIT, "0")
    arm = Arm("Active")
    dc.use(rs.MemoryStore(), arm)
    yield arm
    dc.use(None, None)


def test_a_demo_workspace_on_another_inactive_capacity_is_said_first_and_logged(demo, capsys):
    failing = lambda: json.dumps(errors.classify_http(400, NOT_ACTIVE, "workspace 'demo'"))   # noqa: E731
    out = json.loads(dc.around("list_tables", "demo", False, failing))
    assert out["kind"] == "capacity" and out["error"].startswith("This demo workspace is not on the demo capacity")
    assert out["demo_capacity"] == {"state": "Active", "workspace_on_other_capacity": True}
    assert "Assign the demo workspace to the demo capacity again" in out["hint"] and len(out["fixes"]) == 2
    assert "resume" not in demo.calls                                  # waking the demo capacity would not help
    line = [json.loads(x) for x in capsys.readouterr().err.splitlines() if "workspace_on_other_capacity" in x][0]
    assert line["workspace"] == "demo" and line["fabric_capacity"] == CAPID and line["tool"] == "list_tables"


def test_a_paused_demo_capacity_is_still_woken_as_before(demo):
    demo.s = "Paused"
    failing = lambda: json.dumps(errors.classify_http(400, NOT_ACTIVE))   # noqa: E731
    assert json.loads(dc.around("list_tables", "demo", False, failing))["kind"] == "capacity_starting"


def test_another_workspace_is_never_rewritten(demo):
    failing = lambda: json.dumps(errors.classify_http(400, NOT_ACTIVE))   # noqa: E731
    out = json.loads(dc.around("list_tables", "customer", False, failing))
    assert "demo_capacity" not in out and demo.calls == []


# ------------------------------------------------------------------ What is missing? (pure) ----------------------

def _row(block, need):
    return next(r for r in block["rows"] if r["need"] == need)


def test_a_workspace_without_capacity_blocks_with_who_the_path_and_the_call():
    b = missing.block(workspace={"id": WS, "name": "ws", "capacity_id": None}, sources=[{"name": "lh"}])
    r = _row(b, "capacity")
    assert r["state"] == "missing" and b["blocking"] == ["capacity"] and b["say"].startswith("Before I read any table")
    assert r["call"]["url"].endswith(f"/v1/workspaces/{WS}/assignToCapacity") and "Workspace type" in r["click_path"]
    assert r["also"]["learn"] == errors.LEARN_TRIAL
    assert b["changes_nothing"] is True


def test_an_assigned_capacity_is_ok_and_whether_it_is_active_is_not_verified():
    b = missing.block(workspace={"id": WS, "name": "ws", "capacity_id": CAPID}, sources=[{"name": "lh"}])
    assert _row(b, "capacity")["state"] == "ok" and _row(b, "capacity_active")["state"] == "not verified"
    assert _row(b, "consent")["state"] == "ok" and b["blocking"] == []
    assert "Capacity.Read.All" in _row(b, "capacity_active")["why"]


def test_a_capacity_answer_on_the_step_makes_the_capacity_inactive_row_missing():
    failed = {"kind": "capacity", "capacity_case": "not_active", "error": "x"}
    b = missing.block(workspace={"id": WS, "name": "ws", "capacity_id": CAPID}, failed=failed, source="lh")
    r = _row(b, "capacity_active")
    assert r["state"] == "missing" and "Another capacity may well be active" in r["why"]
    assert r["call"]["url"].endswith("/assignToCapacity") and "Resume" in r["click_path"]


def test_no_lakehouse_and_a_lakehouse_without_schemas():
    b = missing.block(workspace={"id": WS, "capacity_id": CAPID}, sources=[])
    r = _row(b, "source")
    assert r["state"] == "missing" and r["call"]["body"]["creationPayload"] == {"enableSchemas": True}
    b = missing.block(workspace={"id": WS, "capacity_id": CAPID}, item={"type": "Lakehouse", "schemas_enabled": False},
                      source="lh")
    r = _row(b, "schemas")
    assert r["state"] == "missing" and r["blocks"] == "gold views only" and b["blocking"] == []
    assert r["learn"] == missing.LEARN_SCHEMAS


def test_missing_consent_names_the_entra_administrator():
    b = missing.block(failed={"kind": "consent", "error": "AADSTS65001"})
    r = _row(b, "consent")
    assert r["state"] == "missing" and "Entra administrator" in r["who"] and b["blocking"][0] == "consent"
    assert r["learn"] == missing.LEARN_CONSENT
    _no_token(json.dumps(b))


# ------------------------------------------------------------------ in the start tool ---------------------------

def _start(**kw):
    return json.loads(server.start(**kw))


def test_start_says_what_blocks_before_any_table_is_read(monkeypatch):
    monkeypatch.setattr(server, "_missing_reads",
                        lambda w, s, ctx: ({"id": WS, "name": "ws", "capacity_id": None}, None))
    monkeypatch.setattr(server, "list_sources", lambda workspace, ctx=None: json.dumps(
        {"sources": [{"name": "lh", "type": "Lakehouse"}, {"name": "wh", "type": "Warehouse"}], "graphql_apis": []}))
    a = _start(workspace="ws")
    assert a["stage"] == "source" and a["missing"]["title"] == "What is missing?"
    assert a["missing"]["blocking"] == ["capacity"]
    assert a["say"].startswith("Before I read any table: a Fabric capacity for the workspace is missing.")


def test_start_with_everything_in_place_adds_the_block_but_keeps_its_words(monkeypatch):
    monkeypatch.setattr(server, "_missing_reads",
                        lambda w, s, ctx: ({"id": WS, "name": "ws", "capacity_id": CAPID},
                                           {"type": "Lakehouse", "schemas_enabled": True}))
    monkeypatch.setattr(server, "list_sources", lambda workspace, ctx=None: json.dumps(
        {"sources": [{"name": "lh", "type": "Lakehouse"}, {"name": "wh", "type": "Warehouse"}], "graphql_apis": []}))
    a = _start(workspace="ws")
    assert a["missing"]["blocking"] == [] and not a["say"].startswith("Before I read")


def test_a_capacity_error_on_the_schema_step_is_said_with_the_fixes(monkeypatch):
    monkeypatch.setattr(server, "_missing_reads", lambda w, s, ctx: ({"id": WS, "name": "ws", "capacity_id": CAPID}, None))

    def paused(w, s, ctx):
        import requests
        resp = requests.Response()
        resp.status_code, resp._content = 400, NOT_ACTIVE.encode()
        raise requests.exceptions.HTTPError(response=resp)
    monkeypatch.setattr(server, "_source_schemas", paused)
    a = _start(workspace="ws", source="lh")
    assert a["stage"] == "schema" and a["missing"]["blocking"] == ["capacity_active"]
    assert "an active capacity for the workspace is missing" in a["say"]


def test_the_sample_has_no_block():
    assert "missing" not in _start(sample=True)
