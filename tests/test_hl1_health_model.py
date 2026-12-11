"""Round HL1 (11 December 2026, backlog P-30 step 1): the health model and report, create_drift_monitor(health_model=true).

The TMDL is written from a fixed list of the health table's columns, holds no column named like personal data and no
row value, and reads back with model_compare.from_tmdl; the report's PBIR parts pass Microsoft's published schemas and
name only the model's own fields; the dry run lists both items; the create makes the model, then the report bound to
it; a missing permission answers kind consent naming the scope of the step Fabric refused. The default tool listing
is unchanged (the option is on a tool outside it)."""
import base64
import json
import re

import pytest
import requests

from fabric_backend import health, health_model as hm, model_compare, privacy, report, server, tool_listing
from test_create_report import schema_errors
from test_drift_monitor import WS, Resp, lakehouse  # noqa: F401 - the fixture

PLAN = "plan-0123456789ab"
INFO = {"sql_endpoint": "x.datawarehouse.fabric.microsoft.com", "sql_db": "shop_lh", "schemas_enabled": True}


def _health_columns() -> tuple[str, ...]:
    """The health table's columns as the notebooks write them (health.ALERT_CODE, verbatim)."""
    found = re.search(r"^HEALTH_COLUMNS = (\(.*?\))$", health.ALERT_CODE, re.M)
    return eval(found.group(1))  # noqa: S307 - a tuple literal from this repository's own source


def test_the_model_reads_only_the_health_tables_own_columns_and_none_looks_personal():
    assert {c for c, _ in hm.COLUMNS} <= set(_health_columns())
    for c, _ in hm.COLUMNS:
        assert privacy.classify("health", c) is None, c
    tmdl = hm.draft(INFO, "shop_health", "Sales", PLAN)["parts"]["definition/tables/health.tmdl"]
    cols = re.findall(r"^\tcolumn (\S+)$", tmdl, re.M)
    assert cols == [c for c, _ in hm.COLUMNS]
    assert "schema_fingerprint" not in tmdl


def test_no_row_value_in_the_definition_only_krusgraphs_words_and_the_plan_id():
    parts = hm.draft(INFO, "shop_health", "Sales", PLAN)["parts"]
    text = "\n".join(parts.values())
    literals = set(re.findall(r'"([^"]*)"', parts["definition/tables/health.tmdl"]))
    assert literals <= set(hm.WORDS) | {PLAN}, literals - set(hm.WORDS)
    assert "SELECT" not in text and "sample" not in text.lower()


def test_the_tmdl_reads_back_with_its_measures_and_the_direct_lake_partition():
    d = hm.draft(INFO, "shop_health", "Sales", PLAN)
    parts = d["parts"]
    assert set(parts) == {"definition/database.tmdl", "definition/model.tmdl", "definition/expressions.tmdl",
                          "definition/tables/health.tmdl", "definition.pbism"}
    model = model_compare.from_tmdl(parts)
    t = model["tables"]["health"]
    assert set(t["measures"]) == {"Rules holding", "Rules broken", "Rules checked", "Orphan rows", "Doubled totals",
                                  "Gold sums that differ", "Last check", "Change since previous check"}
    tmdl = parts["definition/tables/health.tmdl"]
    assert "mode: directLake" in tmdl and "entityName: health" in tmdl and "schemaName: krusgraph" in tmdl
    assert 'Sql.Database("x.datawarehouse.fabric.microsoft.com", "shop_lh")' in parts["definition/expressions.tmdl"]
    assert f"annotation Krusgraph_PlanId = {PLAN}" in parts["definition/model.tmdl"]
    # every measure keeps to one data product
    for m in hm.measures(PLAN):
        assert f"'health'[plan_id] = \"{PLAN}\"" in m["expression"], m["name"]
    # on a lakehouse without schemas: krusgraph_health in dbo, no schemaName
    flat = hm.draft(dict(INFO, schemas_enabled=False), "shop_health", "Sales", PLAN)["parts"]["definition/tables/health.tmdl"]
    assert "entityName: krusgraph_health" in flat and "schemaName" not in flat


@pytest.mark.parametrize("bad", ["", "plan-XYZ", 'plan-0123456789ab" || 1', "x"])
def test_a_plan_id_that_is_not_one_is_refused(bad):
    with pytest.raises(ValueError):
        hm.draft(INFO, "m", "Sales", bad)


def test_the_report_page_passes_the_schemas_and_names_only_the_models_fields():
    d = hm.draft(INFO, "shop_health", "Sales", PLAN)
    model = model_compare.from_tmdl(d["parts"])
    drawn = hm.report_parts("11111111-2222-3333-4444-555555555555", "shop_health", PLAN, "Sales", "11 December 2026")
    kinds = [v["type"] for v in drawn["visuals"]]
    assert kinds.count("card") == 5 and "lineChart" in kinds and "clusteredBarChart" in kinds
    for path, text in drawn["parts"].items():
        doc = json.loads(text)
        if path.startswith("StaticResources/"):
            continue
        assert schema_errors(doc) == [], path
        if path.endswith("/visual.json"):
            pos = doc["position"]
            assert pos["x"] + pos["width"] <= report.PAGE_W and pos["y"] + pos["height"] <= report.PAGE_H
            q = doc["visual"].get("query")
            for role in (q or {}).get("queryState", {}).values():
                for pr in role["projections"]:
                    f = pr["field"]
                    kind = next(iter(f))
                    where = model["tables"][f[kind]["Expression"]["SourceRef"]["Entity"]]["measures" if kind == "Measure" else "columns"]
                    assert f[kind]["Property"] in where
    for v in hm.page_visuals(PLAN, "Sales"):
        assert report.text_problems(v, v["pos"]) == [], v["title"]
    line = next(v for v in drawn["visuals"] if v["type"] == "lineChart")
    assert line["fields"] == ["checked_at", "Rules holding"]
    bars = next(v for v in drawn["visuals"] if v["type"] == "clusteredBarChart")
    assert bars["fields"] == ["object", "Orphan rows"]


def test_the_dry_run_lists_the_model_and_the_report_and_creates_nothing(lakehouse, monkeypatch):  # noqa: F811
    monkeypatch.setattr(requests, "post", lambda *a, **k: pytest.fail("a dry run never posts"))
    out = json.loads(server.create_drift_monitor("Sales", "shop_lh", name="shop", schema="shop", health_model=True,
                                                 product="Sales", plan_id=PLAN))
    assert out["dry_run"] is True and out["health_model"] is True and out["plan_id"] == PLAN and out["plan_id_from"] == "given"
    assert out["semantic_model"]["name"] == "shop_health" and out["report"]["name"] == "shop_health_report"
    assert "definition/tables/health.tmdl" in out["semantic_model"]["parts"] and out["report"]["parts"]
    assert [r["step"] for r in out["rest"]] == ["semantic_model", "report"]
    assert "Built, not run in Fabric" in out["status"]
    assert "notebook" not in out and "pipeline" not in out


def test_without_a_plan_id_the_plan_of_the_schema_gives_it(lakehouse, monkeypatch):  # noqa: F811
    out = json.loads(server.create_drift_monitor("Sales", "shop_lh", name="shop", schema="shop", health_model=True))
    from fabric_backend import pipeline, seed
    from fabric_backend.infer import plan
    assert out["plan_id"] == pipeline.plan_mark_of(plan(seed.schema("shop")))["plan_id"]
    assert out["product"] == "shop" and "without keys or confirmed" in out["plan_id_from"]
    bad = json.loads(server.create_drift_monitor("Sales", "shop_lh", name="shop", schema="shop", health_model=True, plan_id="nope"))
    assert bad["kind"] == "bad_input" and "plan-<hex>" in bad["error"]


def test_a_warehouse_is_refused(lakehouse, monkeypatch):  # noqa: F811
    lakehouse["type"] = "Warehouse"
    out = json.loads(server.create_drift_monitor("Sales", "wh", name="shop", health_model=True, plan_id=PLAN))
    assert out["kind"] == "unsupported"


def test_the_create_makes_the_model_then_the_report_bound_to_it(lakehouse, monkeypatch):  # noqa: F811
    calls = []
    monkeypatch.setattr(requests, "get", lambda url, **k: Resp(200, {"value": []}))

    def post(url, **k):
        calls.append((url, k.get("json")))
        if url.endswith("/semanticModels"):
            return Resp(201, {"id": "sm-1"})
        if url.endswith("/reports"):
            return Resp(201, {"id": "rp-1"})
        return Resp(200, None)
    monkeypatch.setattr(requests, "post", post)
    out = json.loads(server.create_drift_monitor("Sales", "shop_lh", name="shop", health_model=True, plan_id=PLAN, dry_run=False))
    assert out["result"]["status"] == "Succeeded" and "error" not in out
    assert out["result"]["semantic_model"]["id"] == "sm-1" and out["result"]["report"]["id"] == "rp-1"
    assert [u.rsplit("/", 1)[-1] for u, _ in calls] == ["semanticModels", "reports"]
    body = calls[1][1]
    pbir = next(p for p in body["definition"]["parts"] if p["path"] == "definition.pbir")
    assert "semanticmodelid=sm-1" in base64.b64decode(pbir["payload"]).decode()
    tmdl = next(p for p in calls[0][1]["definition"]["parts"] if p["path"] == "definition/tables/health.tmdl")
    assert PLAN in base64.b64decode(tmdl["payload"]).decode()


@pytest.mark.parametrize("refused,scope", [("semanticModels", "SemanticModel.ReadWrite.All"), ("reports", "Report.ReadWrite.All")])
def test_a_missing_permission_answers_consent_naming_the_steps_scope(lakehouse, monkeypatch, refused, scope):  # noqa: F811
    monkeypatch.setattr(requests, "get", lambda url, **k: Resp(200, {"value": []}))

    def post(url, **k):
        if url.endswith("/" + refused):
            return Resp(403, {"errorCode": "InsufficientScopes", "message": "missing scope"})
        return Resp(201, {"id": "sm-1"})
    monkeypatch.setattr(requests, "post", post)
    out = json.loads(server.create_drift_monitor("Sales", "shop_lh", name="shop", health_model=True, plan_id=PLAN, dry_run=False))
    assert out["kind"] == "consent" and out["scope"].startswith(scope) and scope in out["hint"]
    if refused == "reports":
        assert out["result"]["semantic_model"]["status"] == "Succeeded"
    assert "fabric-token" not in json.dumps(out)


def test_the_default_listing_is_unchanged():
    assert "create_drift_monitor" not in tool_listing.DEFAULT and len(tool_listing.DEFAULT) == 16
