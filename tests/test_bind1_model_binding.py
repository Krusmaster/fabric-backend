"""BIND1: does the model point where you think? (fabric_backend/model_binding.py, behind KRUSGRAPH_BIND1).

No network: the definitions are invented shapes of the forms Microsoft Learn documents (Direct Lake on OneLake with ids
or text parameters, Direct Lake on SQL with a workspace's SQL endpoint, a report's definition.pbir byConnection and
byPath). verify_build and plan_drift run on the test doubles of test_n229_verify_build and test_dax_refs.
"""
import json

import pytest

from fabric_backend import model_binding as mb, seed, server
from fabric_backend.graphql import definition
from fabric_backend.infer import plan
from fabric_backend.schema import Schema
from test_n229_verify_build import ALL, INFO, MODEL_ID, WS, fabric, rows, verify  # noqa: F401  (the verifier's test doubles)

DEV = "d0000000-0000-0000-0000-00000000000d"
TEST = "70000000-0000-0000-0000-000000000007"
LH_DEV = "1d000000-0000-0000-0000-0000000000d1"
LH_TEST = "17000000-0000-0000-0000-000000000071"
NAMES = {DEV: "Dev", TEST: "Test"}


def onelake(ws: str, item: str) -> dict:
    return {"definition/expressions.tmdl": "\n".join([
        "expression 'DirectLake - Sales' =", "\t\tlet",
        f'\t\t    Source = AzureStorage.DataLake("https://onelake.dfs.fabric.microsoft.com/{ws}/{item}", [HierarchicalNavigation = true])',
        "\t\tin", "\t\t    Source", ""])}


def onelake_params(ws: str, item: str) -> dict:
    return {"definition/expressions.tmdl": "\n".join([
        "expression 'DirectLake - Sales' =", "\t\tlet",
        '\t\t    Source = AzureStorage.DataLake("https://onelake.dfs.fabric.microsoft.com/" & WorkspaceId & "/" & LakehouseId, '
        "[HierarchicalNavigation = true])", "\t\tin", "\t\t    Source", "",
        f'expression WorkspaceId = "{ws}" meta [IsParameterQuery = true, IsParameterQueryRequired = true, Type = "Text"]', "",
        f'expression LakehouseId = "{item}" meta [IsParameterQuery = true, IsParameterQueryRequired = true, Type = "Text"]', ""])}


def sql(host: str, db: str) -> dict:
    return {"definition/expressions.tmdl": "\n".join([
        "expression DatabaseQuery =", "\t\tlet", f'\t\t    database = Sql.Database("{host}", "{db}")', "\t\tin", "\t\t    database", ""])}


def pbir(conn: str | None = None, path: str | None = None) -> dict:
    ref = {"byPath": {"path": path}} if path else {"byConnection": {"connectionString": conn}}
    return {"definition.pbir": json.dumps({"version": "4.0", "datasetReference": ref})}


# ------------------------------------------------------------------ the switch ----------------------------------------

def test_the_switch_is_off_by_default():
    assert not mb.enabled({}) and not mb.enabled({"KRUSGRAPH_BIND1": "0"}) and mb.enabled({"KRUSGRAPH_BIND1": "1"})


# ------------------------------------------------------------------ the model against its workspace --------------------

def test_a_model_in_test_reading_dev_by_onelake_ids_gives_the_sentence():
    out = mb.check_model("sales_model", TEST, onelake(DEV, LH_DEV), NAMES)
    assert [x["state"] for x in out] == ["differs"]
    assert out[0]["said"] == f"The semantic model sales_model in workspace Test reads from workspace Dev (item {LH_DEV})."
    assert out[0]["reads"]["workspace"] == DEV and out[0]["reads"]["connector"] == "onelake"


def test_the_text_parameters_deployment_pipelines_use_are_resolved():
    out = mb.check_model("sales_model", TEST, onelake_params(DEV, LH_DEV), NAMES)
    assert out[0]["said"] == f"The semantic model sales_model in workspace Test reads from workspace Dev (item {LH_DEV})."
    assert mb.check_model("sales_model", TEST, onelake_params(TEST, LH_TEST), NAMES) == []


def test_ids_are_shown_when_the_names_are_not_known():
    out = mb.check_model("sales_model", TEST, onelake(DEV, LH_DEV))
    assert out[0]["said"] == f"The semantic model sales_model in workspace {TEST} reads from workspace {DEV} (item {LH_DEV})."


def test_a_model_reading_its_own_workspace_gives_no_line():
    assert mb.check_model("sales_model", TEST, onelake(TEST, LH_TEST), NAMES) == []
    assert mb.check_model("sales_model", TEST, sql("test-ws.datawarehouse.fabric.microsoft.com", "sales"), NAMES,
                          hosts={"test-ws.datawarehouse.fabric.microsoft.com": TEST}) == []
    assert mb.check_model("sales_model", TEST, onelake("Test", "sales.Lakehouse"), NAMES) == []


def test_direct_lake_on_sql_another_workspace_s_endpoint_is_caught():
    hosts = {"dev-ws.datawarehouse.fabric.microsoft.com": DEV, "test-ws.datawarehouse.fabric.microsoft.com": TEST}
    out = mb.check_model("sales_model", TEST, sql("DEV-WS.datawarehouse.fabric.microsoft.com", "sales"), NAMES, hosts)
    assert out[0]["said"] == "The semantic model sales_model in workspace Test reads from workspace Dev (item sales)."
    # only the model's own endpoint is known: another host is still another workspace (a connection string is per workspace)
    out = mb.check_model("sales_model", TEST, sql("dev-ws.datawarehouse.fabric.microsoft.com", "sales"), NAMES,
                         {"test-ws.datawarehouse.fabric.microsoft.com": TEST})
    assert out[0]["state"] == "differs" and out[0]["said"].startswith(
        "The semantic model sales_model in workspace Test reads from another workspace (item sales)")


def test_an_unknown_endpoint_or_expression_is_not_checked_never_guessed():
    out = mb.check_model("sales_model", TEST, sql("dev-ws.datawarehouse.fabric.microsoft.com", "sales"), NAMES)
    assert [x["state"] for x in out] == ["not checked"]
    odd = {"definition/expressions.tmdl": 'expression DatabaseQuery =\n\t\tlet\n\t\t    database = Sql.Database(Host(), "sales")\n'}
    assert [x["state"] for x in mb.check_model("m", TEST, odd, NAMES)] == ["not checked"]


def test_a_build_reading_the_source_workspace_on_purpose_is_allowed():
    assert mb.check_model("sales_model", TEST, onelake(DEV, LH_DEV), NAMES, allowed={DEV}) == []


# ------------------------------------------------------------------ the report against its model -----------------------

def test_a_report_bound_to_a_model_in_another_workspace_is_caught():
    model_dev = "5d000000-0000-0000-0000-0000000000d5"
    conn = (f'Data Source="powerbi://api.powerbi.com/v1.0/myorg/Dev";initial catalog=sales_model;access mode=readonly;'
            f"integrated security=ClaimsToken;semanticmodelid={model_dev}")
    out = mb.check_report("sales_report", TEST, pbir(conn), {}, NAMES)
    assert out[0]["said"] == "The report sales_report in workspace Test is bound to the semantic model sales_model in workspace Dev."
    # only the id, as the REST API writes it: the model is not one of the report's workspace
    out = mb.check_report("sales_report", TEST, pbir(f"semanticmodelid={model_dev}"), {"5e000000-0000-0000-0000-0000000000e5": TEST}, NAMES)
    assert out[0]["state"] == "differs" and out[0]["said"] == (
        f"The report sales_report in workspace Test is bound to the semantic model {model_dev}, which is not in workspace Test.")
    # known to sit in Dev
    out = mb.check_report("sales_report", TEST, pbir(f"semanticmodelid={model_dev}"), {model_dev: DEV}, NAMES, {model_dev: "sales_model"})
    assert out[0]["said"] == "The report sales_report in workspace Test is bound to the semantic model sales_model in workspace Dev."


def test_a_report_bound_in_its_own_workspace_or_by_path_gives_no_line():
    mid = "5e000000-0000-0000-0000-0000000000e5"
    assert mb.check_report("r", TEST, pbir(f"semanticmodelid={mid}"), {mid: TEST}, NAMES) == []
    assert mb.check_report("r", TEST, pbir(path="../Sales.SemanticModel"), {}, NAMES) == []


# ------------------------------------------------------------------ in verify_build ------------------------------------

def test_verify_build_is_unchanged_with_the_switch_off(fabric, monkeypatch):
    monkeypatch.delenv("KRUSGRAPH_BIND1", raising=False)
    fabric.model_parts = {**fabric.model_parts, **onelake(DEV, LH_DEV)}
    off = verify()
    assert "bindings" not in off
    monkeypatch.setenv("KRUSGRAPH_BIND1", "0")
    assert json.dumps(verify(), sort_keys=True) == json.dumps(off, sort_keys=True)


def test_verify_build_with_the_switch_on_says_where_the_model_and_report_point(fabric, monkeypatch):
    monkeypatch.setenv("KRUSGRAPH_BIND1", "1")
    ok = verify({"semantic_model": "shop_model", "report": "shop_model_report"})
    assert ok["bindings"]["lines"] == [] and ok["bindings"]["switch"] == "KRUSGRAPH_BIND1"
    assert "fix" not in ok["bindings"]
    # the model now reads another workspace's SQL endpoint, the report a model that is not in this workspace
    other = "99999999-9999-9999-9999-999999999999"
    fabric.model_parts = {**fabric.model_parts, **sql("other-ws.datawarehouse.fabric.microsoft.com", "demo_lh")}
    fabric.report_parts = {**fabric.report_parts, **pbir(f"semanticmodelid={other}")}
    out = json.loads(server.verify_build("Test", "demo_lh", {"semantic_model": "shop_model", "report": "shop_model_report"}, schema="shop"))
    said = [x["said"] for x in out["bindings"]["lines"]]
    assert said[0].startswith("The semantic model shop_model in workspace Test reads from another workspace (item demo_lh)")
    assert said[1] == f"The report shop_model_report in workspace Test is bound to the semantic model {other}, which is not in workspace Test."
    assert out["result_lines"][-2:] == said and out["bindings"]["fix"].endswith("Krusgraph changes no binding.")


# ------------------------------------------------------------------ in plan_drift --------------------------------------

def test_plan_drift_names_the_krusgraph_model_that_reads_another_workspace(monkeypatch):
    from test_dax_refs import _source_without
    p = plan(seed.schema("shop"))
    body = json.loads(__import__("base64").b64decode(next(x for x in definition(p, "shop_api", WS, "lh-1", "SqlAnalyticsEndpoint")
                                                          ["definition"]["parts"] if x["path"] == "graphql-definition.json")["payload"]))
    from fabric_backend import semantic_model
    ours = semantic_model.draft(p, {**INFO, "sql_endpoint": "dev-ws.datawarehouse.fabric.microsoft.com"}, "shop_model")["parts"]
    fine = semantic_model.draft(p, {**INFO, "sql_endpoint": "test-ws.datawarehouse.fabric.microsoft.com"}, "fine_model")["parts"]
    not_ours = sql("dev-ws.datawarehouse.fabric.microsoft.com", "x")
    items = [{"id": "api-1", "displayName": "shop_api", "type": "GraphQLApi"},
             {"id": "sm-1", "displayName": "shop_model", "type": "SemanticModel"},
             {"id": "sm-2", "displayName": "fine_model", "type": "SemanticModel"},
             {"id": "sm-3", "displayName": "hand_made", "type": "SemanticModel"}]
    by = {"sm-1": ours, "sm-2": fine, "sm-3": not_ours}
    monkeypatch.setattr(server, "_headers", lambda ctx: {"Authorization": "Bearer test-only"})
    monkeypatch.setattr(server, "_workspace_id", lambda workspace, headers: TEST)
    monkeypatch.setattr(server.auth, "sql", lambda ctx: "sql-token")
    monkeypatch.setattr(server, "_resolve_source", lambda ws, src, headers: {"type": "Lakehouse", "id": "lh-1", "displayName": src,
                                                                             "sql_host": "test-ws.datawarehouse.fabric.microsoft.com",
                                                                             "sql_db": src, "schemas_enabled": True})
    monkeypatch.setattr(server, "_execute_factory", lambda item, tok: (lambda q: []))
    monkeypatch.setattr(server, "_workspace_items", lambda ws, headers: items)
    monkeypatch.setattr(server, "_graphql_definition", lambda ws, api_id, headers: body)
    monkeypatch.setattr(server, "_item_definition_parts", lambda ws, route, item_id, headers, fmt=None: by[item_id])
    monkeypatch.setattr(server, "find_item_by_name", lambda ws, name, headers, types=None: {"id": "api-1"})
    monkeypatch.setattr(server, "source_for", lambda ws, item, headers: ("lh-1", "SqlAnalyticsEndpoint"))
    monkeypatch.setattr(Schema, "from_sql", _source_without(set()))
    monkeypatch.delenv("KRUSGRAPH_BIND1", raising=False)
    off = server.plan_drift("Test", "shop_lh", api="shop_api", schema="shop")
    assert "bindings" not in json.loads(off)
    monkeypatch.setenv("KRUSGRAPH_BIND1", "1")
    out = json.loads(server.plan_drift("Test", "shop_lh", api="shop_api", schema="shop"))
    lines = out["bindings"]["lines"]
    assert [x["item"] for x in lines] == ["shop_model"]              # the hand-made model is not Krusgraph's; fine_model is fine
    assert lines[0]["said"].startswith("The semantic model shop_model in workspace Test reads from another workspace (item demo_lh)")
    assert {k: v for k, v in out.items() if k != "bindings"} == json.loads(off)
