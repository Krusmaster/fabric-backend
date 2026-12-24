"""LS1 (B-12, C-14): a lakehouse created without schemas, read, planned and built from as one created with schemas.

The fixture (tests/fixtures/shop_flat_lakehouse.py) is the synthetic shop in `dbo` of a lakehouse whose REST answer has
no `defaultSchema`, and its twin that has one. Only the outer seams are fakes; the product's own resolve_source decides
whether the lakehouse has schemas. Each test runs the same call on both and checks that the plan, the counts and the
drafts are the same, with the addresses each kind of lakehouse needs: no `schemaName` in a Direct Lake partition and no
schema part in Spark on the one without schemas (docs/LAKEHOUSE-SCHEMAS.md)."""
import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent / "fixtures"))
import shop_flat_lakehouse as F  # noqa: E402
from fabric_backend import server  # noqa: E402

W, S = F.WORKSPACE, F.LAKEHOUSE
SCHEMA_LINE = re.compile(r"^\t+schemaName: .*\n", re.M)


def _run(monkeypatch, schemas: bool, tool: str, **kw) -> dict:
    F.install(monkeypatch, schemas=schemas)
    out = json.loads(getattr(server, tool)(**kw))
    assert F.WRITES == []
    return out


def both(monkeypatch, tool: str, **kw) -> tuple[dict, dict]:
    """(without schemas, with schemas)."""
    return _run(monkeypatch, False, tool, **kw), _run(monkeypatch, True, tool, **kw)


def test_the_fixture_is_read_as_a_lakehouse_without_schemas(monkeypatch):
    F.install(monkeypatch, schemas=False)
    item = server._resolve_source(F.WORKSPACE_ID, S, {})
    assert item["type"] == "Lakehouse" and item["schemas_enabled"] is False and item["sql_host"] == F.SQL_HOST
    F.install(monkeypatch, schemas=True)
    assert server._resolve_source(F.WORKSPACE_ID, S, {})["schemas_enabled"] is True


def test_list_sources_and_start_find_the_lakehouse_and_its_one_schema(monkeypatch):
    flat, _ = both(monkeypatch, "list_sources", workspace=W)
    assert {"name": S, "id": F.LAKEHOUSE_ID, "type": "Lakehouse"} in flat["sources"]
    F.install(monkeypatch, schemas=False)
    first = json.loads(server.start())                     # one workspace, one source, one schema: chosen on their own
    assert first["chosen"] == {"workspace": W, "source": S, "schema": "dbo"} and "error" not in first


def test_plan_counts_and_sample_rows_are_the_same(monkeypatch):
    flat, twin = both(monkeypatch, "plan_backend", workspace=W, source=S)
    assert flat["keys"] == twin["keys"] and flat["relationships"] == twin["relationships"]
    assert flat["schema_chosen"] == "dbo" and flat["summary"] == twin["summary"]
    flat, twin = both(monkeypatch, "validate_plan", workspace=W, source=S, schema="dbo")
    assert flat == twin and flat["summary"].startswith("Keys: 6 of 6 hold. Links: 7 of 7 hold.")
    flat, twin = both(monkeypatch, "sample_rows", workspace=W, source=S, table="orders", schema="dbo")
    assert flat == twin and flat["rows"]
    execute = F.install(monkeypatch, schemas=False)            # the SQL endpoint shows the tables in dbo either way
    server.sample_rows(workspace=W, source=S, table="orders", schema="dbo")
    assert any("[dbo].[orders]" in q for q in execute.queries)


def test_the_semantic_model_has_no_schema_name_without_schemas_and_is_otherwise_the_same(monkeypatch):
    flat, twin = both(monkeypatch, "semantic_model_draft", workspace=W, source=S, schema="dbo")
    orders_flat, orders_twin = flat["parts"]["definition/tables/orders.tmdl"], twin["parts"]["definition/tables/orders.tmdl"]
    assert "entityName: orders" in orders_flat and "schemaName" not in orders_flat
    assert "\t\t\tschemaName: dbo\n" in orders_twin
    for path, text in flat["parts"].items():
        if path.startswith("definition/tables/"):
            assert text == SCHEMA_LINE.sub("", twin["parts"][path]), path
    assert flat["summary"] == twin["summary"]


def test_create_semantic_model_dry_run_sends_the_address_without_schema(monkeypatch):
    flat, twin = both(monkeypatch, "create_semantic_model", workspace=W, source=S, schema="dbo", name="shop_model")
    assert flat["dry_run"] is True and "error" not in flat
    assert "schemaName" not in flat["parts"]["definition/tables/orders.tmdl"]
    assert "schemaName: dbo" in twin["parts"]["definition/tables/orders.tmdl"]


def test_the_ontology_binds_to_tables_directly_under_tables_without_schemas(monkeypatch):
    """Before LS1 the ontology's Direct Lake on OneLake partitions said `schemaName: dbo` on every lakehouse."""
    flat, twin = both(monkeypatch, "ontology_draft", workspace=W, source=S, schema="dbo", name="shop_onto")
    t_flat, t_twin = flat["definition_parts"]["tables/Orders.tmdl"], twin["definition_parts"]["tables/Orders.tmdl"]
    assert "AzureStorage.DataLake" in flat["definition_parts"]["expressions.tmdl"]
    assert "\t\t\tentityName: orders\n\t\t\texpressionSource:" in t_flat and "schemaName" not in t_flat
    assert "\t\t\tentityName: orders\n\t\t\tschemaName: dbo\n" in t_twin
    for path, text in flat["definition_parts"].items():
        assert text == SCHEMA_LINE.sub("", twin["definition_parts"][path]), path
    assert {b["entity_type"]: b["table"] for b in flat["bindings"]}["Orders"] == "orders"
    assert {b["entity_type"]: b["table"] for b in twin["bindings"]}["Orders"] == "dbo.orders"
    assert flat["summary"] == twin["summary"]
    created = _run(monkeypatch, False, "create_ontology", workspace=W, source=S, schema="dbo", name="shop_onto")
    assert created["dry_run"] is True and "error" not in created


def test_the_silver_notebook_reads_bare_names_and_writes_prefixed_tables(monkeypatch):
    flat, twin = both(monkeypatch, "silver_notebook_draft", workspace=W, source=S, schema="dbo")
    assert [s["writes"] for s in flat["steps"]] == [w.replace("silver.", "silver_") for w in (s["writes"] for s in twin["steps"])]
    assert "SOURCE_SCHEMA = None" in flat["notebook"]["content"] and "SCHEMAS_ENABLED = False" in flat["notebook"]["content"]
    assert "SCHEMAS_ENABLED = True" in twin["notebook"]["content"]
    made = _run(monkeypatch, False, "create_silver_notebook", workspace=W, source=S, schema="dbo", name="shop_silver")
    assert made["dry_run"] is True and "error" not in made


def test_gold_views_are_refused_with_the_reason_and_the_rest_builds(monkeypatch):
    flat, twin = both(monkeypatch, "gold_views_draft", workspace=W, source=S, schema="dbo")
    assert flat["kind"] == "unsupported" and "created with schemas" in flat["error"] and "error" not in twin
    for tool, kw in (("create_backend", {"name": "shop_api"}), ("create_views", {}), ("create_data_agent", {"name": "shop_agent"}),
                     ("create_drift_monitor", {"name": "shop_drift"})):
        flat, twin = both(monkeypatch, tool, workspace=W, source=S, schema="dbo", **kw)
        assert "error" not in flat and flat["dry_run"] is True, tool
    drift = _run(monkeypatch, False, "create_drift_monitor", workspace=W, source=S, schema="dbo", name="shop_drift")
    assert drift["plans_table"] == "krusgraph_plans"


def test_start_offers_the_silver_notebook_in_place_of_the_pipeline_without_schemas(monkeypatch):
    """XA1 of the 13 November findings: the first dry run on Start was create_pipeline, which cannot work here."""
    args = dict(workspace=W, source=S, schema="dbo", step="dry_run")
    flat, twin = both(monkeypatch, "start", **args)
    runs = [r["tool"] for r in flat["actions"][0]["runs"]]
    assert runs == ["create_silver_notebook", "create_semantic_model", "create_data_agent"] and "no_gold" in flat
    assert [r["tool"] for r in twin["actions"][0]["runs"]][0] == "create_pipeline" and "no_gold" not in twin
    assert "create_pipeline" not in json.dumps(flat["actions"])
    for r in flat["actions"][0]["runs"]:                        # every button the dry run offers works here
        out = _run(monkeypatch, False, r["tool"], **r["arguments"])
        assert "error" not in out, (r["tool"], out.get("error"))
    create = _run(monkeypatch, False, "start", **{**args, "step": "create"})
    assert create["suggested"][0] == "shop_flat_lh_silver"


# ------------------------------------------------------------------ the workload engine ------------------------------

jwt = pytest.importorskip("jwt")
from test_workload_api import FABRIC_ORIGIN, WL, FakeJWKS, keys, tok  # noqa: E402,F401
from test_workload_build import ScopedOBO  # noqa: E402

OUTPUTS = [{"kind": "silver_notebook", "name": "shop_silver"}, {"kind": "gold_views", "name": "shop_gold"},
           {"kind": "pipeline", "name": "shop_flow"}, {"kind": "semantic_model", "name": "shop_sales"},
           {"kind": "report", "name": "shop_report"}, {"kind": "graphql", "name": "shop_api"},
           {"kind": "ontology", "name": "shop_onto"}, {"kind": "data_agent", "name": "shop_agent"}]


def _build(monkeypatch, keys, schemas: bool) -> dict:
    from starlette.applications import Starlette
    from starlette.testclient import TestClient
    from fabric_backend import workload_api
    from fabric_backend.entra import Validator
    priv, pub = keys
    F.install(monkeypatch, schemas=schemas)
    client = TestClient(Starlette(routes=workload_api.routes(WL, Validator(WL, FakeJWKS(pub)), ScopedOBO(None))))
    src = {"workspace": F.WORKSPACE_ID, "source": F.LAKEHOUSE_ID, "source_name": S, "schema": "dbo"}

    def post(path, body):
        return client.post(workload_api.PREFIX + path, json=body, headers={"Authorization": f"Bearer {tok(priv)}", "Origin": FABRIC_ORIGIN})
    review = post("/review", {**src, "decisions": []}).json()["review"]
    r = post("/build", {**src, "review": review, "outputs": OUTPUTS})
    assert r.status_code == 200, r.text
    assert F.WRITES == []
    return {c["output"]: c for c in r.json()["outputs"]}


def test_the_workload_build_makes_the_model_on_the_source_when_gold_cannot_exist(monkeypatch, keys):
    """Before LS1 the model and its report failed with the gold views' refusal on a lakehouse without schemas."""
    flat, twin = _build(monkeypatch, keys, False), _build(monkeypatch, keys, True)
    refused = {k for k, c in flat.items() if c.get("refusal") or (c.get("answer") or {}).get("error")}
    assert refused == {"gold_views", "pipeline"}
    assert not {k for k, c in twin.items() if c.get("refusal") or (c.get("answer") or {}).get("error")}
    model = flat["semantic_model"]["answer"]
    assert "without schemas" in model["gold_left_out"] and "reads the source tables" in model["gold_left_out"]
    assert not any("schemaName:" in t for p, t in (model.get("parts") or {}).items() if p.startswith("definition/tables/"))
    assert "gold_left_out" not in twin["semantic_model"]["answer"]
    assert "error" not in flat["report"]["answer"]
