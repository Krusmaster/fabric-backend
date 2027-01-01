"""Round COPREAD1, 1 January 2027: who can ask AI about a semantic model (fabric_backend/ai_reach.py).

Behind KRUSGRAPH_AI_REACH, off by default. The shop sample and invented Power BI answers; no network."""
from __future__ import annotations

import importlib
import json

import pytest

from fabric_backend import ai_reach as ar, mcp_apps_build, seed, semantic_model, server, verify_build as vb
from fabric_backend.infer import plan
from fabric_backend.schema import Schema

DEPLOY = importlib.import_module("fabric_backend.deploy")      # the module: the package exports a function of that name
WS = "11111111-1111-1111-1111-111111111111"
MODEL = "44444444-4444-4444-4444-444444444444"
INFO = {"workspace_id": WS, "item_id": "33333333-3333-3333-3333-333333333333", "item_name": "demo_lh", "item_kind": "Lakehouse",
        "schema": "shop", "sql_endpoint": "h", "sql_db": "demo_lh", "schemas_enabled": True, "onelake_tables_path": ""}


@pytest.fixture
def fabric(monkeypatch, no_live_model, no_workspace_items):
    p = plan(seed.schema("shop"))
    monkeypatch.delenv(ar.SWITCH, raising=False)
    monkeypatch.setattr(server, "_source_inputs", lambda workspace, source, sch, keys, confirmed, ctx: (p, dict(INFO)))
    monkeypatch.setattr(server, "_headers", lambda ctx: {"Authorization": "Bearer test-only"})
    monkeypatch.setattr(server, "_workspace_id", lambda workspace, headers: WS)
    monkeypatch.setattr(server, "_list_items", lambda ws, headers: [])
    monkeypatch.setattr(server, "_model_reads", lambda *a, **k: {"date_range": None, "whole": set(), "said": []})
    monkeypatch.setattr(server, "_model_replacement", lambda *a, **k: None)
    monkeypatch.setattr(server, "_source_schemas", lambda workspace, source, ctx: [{"schema": "shop", "tables": 7}])
    monkeypatch.setattr(server, "_create_semantic_model", lambda body, ws, token_provider=None: {"status": "Succeeded", "id": MODEL})
    return p


def _model(**kw):
    return server.create_semantic_model("demo", "demo_lh", "shop_model", schema="shop", **kw)


# ---------------------------------------------------------------------------------------------- create and the draft ----
@pytest.mark.parametrize("call", [lambda: _model(), lambda: _model(dry_run=False),
                                  lambda: server.semantic_model_draft("demo", "demo_lh", "shop_model", schema="shop")])
def test_off_every_answer_is_byte_for_byte_as_before(fabric, monkeypatch, call):
    off = call()
    monkeypatch.setenv(ar.SWITCH, "0")
    assert call() == off and "ai_reach" not in off
    monkeypatch.setenv(ar.SWITCH, "1")
    on = json.loads(call())
    reach = on.pop("ai_reach")
    if "after_creation" in on:
        assert on["after_creation"].pop() == ar.line(reach)
    assert on == json.loads(off)                                                # nothing else in the answer moves


def test_the_dry_run_says_who_where_and_how_to_turn_it_off(fabric, monkeypatch):
    monkeypatch.setenv(ar.SWITCH, "1")
    r = json.loads(_model())["ai_reach"]
    assert r["said"].startswith("From the start, people with only read permission on shop_model can ask AI about it.")
    assert len(r["where"]) == 4 and "does not take over the choice" in r["built_on_top"]
    call = r["turn_it_off"]["or_by_rest"]
    assert call["method"] == "PATCH" and call["url"].endswith(f"/groups/{WS}/datasets/{ar.MODEL_ID}")
    assert json.loads(call["body"]) == {"copilotSettings": {"allowCopilotForReaders": "Disabled"}} and "does not send it" in call["run_by"]
    assert ar.NAME in r["turn_it_off"]["in_fabric"][-1]
    assert all(s["url"].startswith("https://learn.microsoft.com/") and s["read"] for s in r["sources"])


def test_after_create_the_call_has_the_models_id(fabric, monkeypatch):
    monkeypatch.setenv(ar.SWITCH, "1")
    r = json.loads(_model(dry_run=False))["ai_reach"]
    assert r["turn_it_off"]["or_by_rest"]["url"].endswith("/datasets/" + MODEL) and r["who"].startswith("From the start")


def test_a_model_that_exists_is_not_said_to_be_open(fabric, monkeypatch):
    """Someone may have turned the setting off: the dry run of an update does not claim otherwise."""
    monkeypatch.setenv(ar.SWITCH, "1")
    monkeypatch.setattr(server, "_model_replacement", lambda *a, **k: {"id": MODEL, "said": "replaces"})
    r = json.loads(_model())["ai_reach"]
    assert r["who"].startswith("Unless someone has turned it off for shop_model") and MODEL in r["turn_it_off"]["or_by_rest"]["url"]


def test_krusgraph_sends_nothing_to_the_setting(fabric, monkeypatch):
    monkeypatch.setenv(ar.SWITCH, "1")
    monkeypatch.setattr(DEPLOY, "send", lambda *a, **k: pytest.fail("no call is made for this"))
    _model(), _model(dry_run=False)


# -------------------------------------------------------------------------------------------------- personal data ----
def _people():
    cols = [("customers", "customer_id", "int"), ("customers", "email", "nvarchar"), ("customers", "phone", "nvarchar"),
            ("orders", "order_id", "int"), ("orders", "customer_id", "int"), ("orders", "amount", "decimal")]
    return plan(Schema.from_information_schema([("shop", t, c, k, i) for i, (t, c, k) in enumerate(cols, 1)], schema="shop"))


def test_columns_that_look_like_personal_data_are_counted_and_named():
    p = _people()
    r = ar.part(p, semantic_model.draft(p, INFO, "m")["parts"], "m", WS)
    assert r["personal_data"]["tables"] == {"customers": ["email", "phone"]} and r["personal_data"]["columns"] == 2
    assert "2 columns look like personal data by name, in 1 table: customers." in r["said"] and "customers" in ar.line(r)


def test_only_the_columns_the_model_holds_count():
    p = _people()
    r = ar.part(p, semantic_model.draft(p, INFO, "m", ["orders"])["parts"], "m", WS)
    assert "personal_data" not in r and "personal data" not in r["said"]


# ------------------------------------------------------------------------------------------------------- read back ----
@pytest.mark.parametrize("value, state, words", [
    ("Disabled", "off", "is turned off for m"), ("Enabled", "on", "the setting is on"),
    ("Default", "on", "nobody has changed the setting"), (None, "not_read", "only to people with write permission")])
def test_the_read_back_says_what_the_setting_says(value, state, words):
    r = ar.read_back({"id": MODEL, **({"copilotSettings": {"allowCopilotForReaders": value}} if value else {})}, "m")
    assert r["state"] == state and words in r["said"] and r["setting"] == value


class _Answer:
    status_code = 200

    def __init__(self, body, status=200):
        self.body, self.status_code = body, status

    def raise_for_status(self):
        if self.status_code >= 400:
            import requests
            raise requests.HTTPError(f"HTTP {self.status_code}", response=self)

    def json(self):
        return self.body


def test_the_read_is_one_get_with_the_permission_verify_build_has(monkeypatch):
    sent = []
    monkeypatch.setattr(server, "_powerbi_headers", lambda ctx: {"Authorization": "Bearer test-only"})
    monkeypatch.setattr(DEPLOY, "send", lambda method, url, headers, **kw: sent.append((method, url, kw["write"])) or
                        _Answer({"copilotSettings": {"allowCopilotForReaders": "Disabled"}}))
    assert server._powerbi_ai_reach(WS, MODEL, "m", None)["state"] == "off"
    assert sent == [("get", f"{server.POWERBI}/groups/{WS}/datasets/{MODEL}", False)]
    monkeypatch.setattr(DEPLOY, "send", lambda *a, **kw: _Answer({}, 403))
    r = server._powerbi_ai_reach(WS, MODEL, "m", None)
    assert r["state"] == "not_read" and "HTTP 403" in r["said"]


def test_verify_build_adds_the_note_and_never_changes_the_state(fabric, monkeypatch):
    p = fabric
    parts = semantic_model.draft(p, INFO, "shop_model")["parts"]
    item = {"id": MODEL, "displayName": "shop_model", "type": "SemanticModel"}
    monkeypatch.setattr(server, "_workspace_items", lambda ws, headers: [item])
    monkeypatch.setattr(server, "_item_definition_parts", lambda *a, **k: parts)
    monkeypatch.setattr(server, "_powerbi_refreshes", lambda *a, **k: [{"status": "Completed"}])
    monkeypatch.setattr(server, "_powerbi_dax", lambda *a, **k: [])
    monkeypatch.setattr(vb, "figures", lambda *a, **k: [])
    monkeypatch.setattr(vb, "doubled", lambda *a, **k: [])
    asked = []
    monkeypatch.setattr(server, "_powerbi_ai_reach", lambda ws, mid, name, ctx: asked.append(mid) or ar.read_back({}, name))
    call = lambda: json.loads(server.verify_build("demo", "demo_lh", {"semantic_model": "shop_model"}, schema="shop"))
    off = call()
    assert asked == [] and "ai_reach" not in off["lines"][0]
    monkeypatch.setenv(ar.SWITCH, "1")
    on = call()
    line = on["lines"][0]
    assert asked == [MODEL] and line.pop("ai_reach")["state"] == "not_read" and "was not read" in line["notes"].pop()
    assert json.dumps(on["lines"]) == json.dumps(off["lines"]) and on["summary"] == off["summary"]


# ------------------------------------------------------------------------------------------------------- the card ----
def test_the_cards_create_button_has_the_line_beside_it(monkeypatch):
    reach = ar.part(_people(), {}, "m", WS)

    def create_semantic_model(workspace, source, name, dry_run=True, ctx=None):
        return json.dumps({"dry_run": True, "ai_reach": reach} if name == "m" else {"dry_run": True})
    fn = mcp_apps_build.with_actions("create_semantic_model", create_semantic_model, lambda ws, ctx: [], lambda ws, ctx: WS)
    created = [a for a in json.loads(fn("demo", "lh", "m"))["actions"] if a["kind"] == "create"]
    assert created[0]["why"] == ar.line(reach)
    assert "why" not in json.loads(fn("demo", "lh", "other"))["actions"][0]
