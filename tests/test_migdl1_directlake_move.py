"""Round MIGDL1 (round 1 of 2): what blocks moving an Import model to Direct Lake (fabric_backend/directlake_move.py,
docs/DIRECT-LAKE-MOVE.md). The synthetic fixture tests/fixtures/directlake_move/ is an Import model over the shop
schema with one table for each blocker kind; the tool is tried with Fabric mocked, and its switch in a fresh
interpreter."""
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
import requests

from fabric_backend import directlake_move as dlm, seed, semantic_model, server, tool_listing, tool_status
from fabric_backend.infer import plan
from fabric_backend.schema import Schema

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = Path(__file__).parent / "fixtures" / "directlake_move"
WS = "11111111-1111-1111-1111-111111111111"
INFO = dict(workspace_id="ws", item_id="lh-1", item_name="shop_lh", item_kind="Lakehouse", schema="shop",
            sql_endpoint="x.datawarehouse.fabric.microsoft.com", sql_db="shop_lh")


def parts() -> dict[str, str]:
    return {str(p.relative_to(FIXTURE)).replace("\\", "/"): p.read_text(encoding="utf-8") for p in FIXTURE.rglob("*.tmdl")}


def shop_plan():
    return plan(seed.schema("shop"), None, None)


@pytest.fixture(scope="module")
def out() -> dict:
    return dlm.report(shop_plan(), parts())


def _table(out, name):
    return next(t for t in out["tables"] if t["table"] == name)


def _kinds(out, name):
    return [(r["rule"], r["kind"]) for r in _table(out, name)["reasons"]]


# ------------------------------------------------------------------ each blocker kind ---------------------------------

def test_the_summary_counts_each_verdict(out):
    assert out["summary"] == {"tables": 11, "straight_over": 5, "to_redo": 5, "missing_from_lakehouse": 1,
                              "relationships_listed": 5, "measures": 6, "measures_flagged": 3}
    assert {t["verdict"] for t in out["tables"]} == {"straight_over", "to_redo", "missing_from_lakehouse"}


def test_a_plain_navigation_moves_straight_over(out):
    for name, source in (("orders", "orders"), ("Order Lines", "order_items"), ("addresses", "addresses")):
        t = _table(out, name)
        assert t["verdict"] == "straight_over" and t["plan_table"] == source and t["reasons"] == []
        assert t["partition"] == {"kind": ["m"], "mode": ["import"]}


def test_a_calculated_column_is_to_redo(out):
    assert ("DL1", "calculated_column") in _kinds(out, "products")
    assert next(r for r in _table(out, "products")["reasons"] if r["rule"] == "DL1")["object"] == "products[Price band]"


def test_a_calculated_table_that_reads_model_tables_is_to_redo_and_one_that_reads_none_stays(out):
    t = _table(out, "Top customers")
    assert t["verdict"] == "to_redo" and _kinds(out, "Top customers") == [("DL2", "calculated_table")]
    assert t["reasons"][0]["reads"] == ["Customer", "orders"]
    what_if = _table(out, "Discount")
    assert what_if["verdict"] == "straight_over" and what_if["reasons"] == [] and what_if["notes"][0]["rule"] == "DL2"


def test_a_calculation_group_stays_as_it_is(out):
    t = _table(out, "Time intelligence")
    assert t["verdict"] == "straight_over" and t["notes"] == [{"rule": "DL2", "what": "A calculation group: it stays as it is."}]


def test_a_power_query_filter_is_to_redo_and_a_rename_is_shape_only(out):
    (r,) = _table(out, "Customer")["reasons"]
    assert (r["rule"], r["kind"], r["steps"], r["shape_only"]) == ("DL3", "power_query", ["Table.SelectRows"], False)
    assert _table(out, "Customer")["verdict"] == "to_redo" and _table(out, "Customer")["plan_table"] == "customers"
    rename = next(r for r in _table(out, "products")["reasons"] if r["rule"] == "DL3")
    assert rename["steps"] == ["Table.RenameColumns"] and rename["shape_only"] is True
    renamed = next(r for r in _table(out, "products")["reasons"] if r["rule"] == "DL9")       # the renamed column is not in the lakehouse
    assert renamed["object"] == "products[Product name]" and renamed["source_column"] == "Product name"


def test_an_auto_date_time_table_and_its_date_part_relationship(out):
    t = _table(out, "LocalDateTable_5d3c1f0e")
    assert t["verdict"] == "to_redo" and _kinds(out, "LocalDateTable_5d3c1f0e") == [("DL4", "auto_date_time_table")]
    assert t["notes"] == []                                                    # its own hierarchy goes with it
    assert {"rule": "DL4", "what": "orders[order_date] uses the auto date/time table LocalDateTable_5d3c1f0e."} in _table(out, "orders")["notes"]
    rel = next(r for r in out["relationships"] if r["to"] == "LocalDateTable_5d3c1f0e[Date]")
    assert rel["why"][0]["rule"] == "DL4" and "datePartOnly" in rel["why"][0]["what"]
    assert rel["ends_not_straight_over"] == [{"table": "LocalDateTable_5d3c1f0e", "verdict": "to_redo"}]


def test_a_binary_column_is_to_redo(out):
    assert _kinds(out, "categories") == [("DL5", "binary_column")]


def test_a_table_from_outside_the_lakehouse_is_missing(out):
    t = _table(out, "Budget")
    assert t["verdict"] == "missing_from_lakehouse" and t["plan_table"] is None
    assert [r["rule"] for r in t["reasons"]] == ["DL3", "DL8"]                # its type step is listed too


def test_hierarchies_are_notes_and_relationship_types_must_match(out):
    assert any(n["rule"] == "DL7" and "Product hierarchy" in n["what"] for n in _table(out, "products")["notes"])
    rel = next(r for r in out["relationships"] if r["from"] == "addresses[customer_id]")
    assert rel["why"] == [{"rule": "DL6", "what": "The data types differ (string and int64)."}]


def test_measures_are_listed_unchanged_and_flagged_when_they_use_a_table_being_redone(out):
    m = {(x["table"], x["measure"]): x for x in out["measures"]}
    assert all(x["moves"] == "unchanged" for x in m.values()) and len(m) == 6
    assert m[("orders", "Order count")]["flags"] == [] and m[("Order Lines", "Total quantity")]["flags"] == []
    assert m[("orders", "Budget total")]["flags"] == [{"table": "Budget", "why": "uses Budget (missing from lakehouse)",
                                                        "path": ["Budget", "[Budget total]"]}]
    assert m[("orders", "Swedish customers")]["flags"][0]["why"] == "uses Customer (to redo)"
    assert m[("orders", "Top share")]["flags"][0]["table"] == "Top customers"


def test_every_rule_cites_a_learn_page_and_onelake_is_stated(out):
    assert sorted(out["rules"]) == [f"DL{i}" for i in range(1, 10)]
    for rule in dlm.RULES.values():
        assert rule["learn"].startswith("https://learn.microsoft.com/en-us/") and rule["rule"] and rule["onelake"]
    assert "does not say" in dlm.RULES["DL1"]["onelake"] and "MDX clients only" in dlm.RULES["DL7"]["rule"]
    assert any("keep_fresh.py" in x["how"] for x in out["not_checked"]) and "Round 2" in out["next"]


def test_field_parameters_and_calendarauto_and_an_already_direct_lake_model():
    base = {"definition/tables/orders.tmdl": "table orders\n\tcolumn order_id\n\t\tdataType: int64\n\t\tsourceColumn: order_id\n"}
    field = {"definition/tables/Pick.tmdl": "table Pick\n\tpartition Pick = calculated\n\t\tmode: import\n\t\tsource =\n"
                                            "\t\t\t{\n\t\t\t    (\"Orders\", NAMEOF('orders'[order_id]), 0)\n\t\t\t}\n"}
    auto = {"definition/tables/Cal.tmdl": "table Cal\n\tpartition Cal = calculated\n\t\tmode: import\n\t\tsource = CALENDARAUTO()\n"}
    r = dlm.report(shop_plan(), base | field | auto)
    assert _table(r, "Pick")["verdict"] == "straight_over" and _table(r, "Cal")["verdict"] == "to_redo"
    assert "CALENDARAUTO" in _table(r, "Cal")["reasons"][0]["what"]
    drafted = dlm.report(shop_plan(), semantic_model.draft(shop_plan(), INFO, "m")["parts"])
    assert drafted["summary"] == {**drafted["summary"], "to_redo": 0, "missing_from_lakehouse": 0, "relationships_listed": 0}
    assert _table(drafted, "Calendar")["notes"][0]["rule"] == "DL2"        # Krusgraph's own Calendar: fixed dates, names no table
    assert all(any(n["what"] == "Already a Direct Lake partition." for n in t["notes"]) for t in drafted["tables"] if t["plan_table"])


# ------------------------------------------------------------------ deterministic, and no row values ------------------

def test_the_report_is_deterministic_whatever_the_file_order(out):
    p = parts()
    again = dlm.report(shop_plan(), dict(reversed(list(p.items()))))
    assert json.dumps(again, sort_keys=False) == json.dumps(out, sort_keys=False)
    assert [t["table"] for t in out["tables"]] == sorted(t["table"] for t in out["tables"])


def test_no_row_value_and_no_expression_text_is_copied(out):
    text = json.dumps(out)
    for literal in ("Sweden", "home market", "High", "Low", "100", "0.05", "budget-2027", "plans",
                    "example.datawarehouse", "shop_lh", "TOPN", "COUNTROWS", "GENERATESERIES", "Calendar(", "{{"):
        assert literal not in text, literal
    assert dlm.m_steps('let a = Table.SelectRows(x, each [c] = "Table.AddColumn(") in a')["transformations"] == ["Table.SelectRows"]


# ------------------------------------------------------------------ the tool, Fabric mocked ----------------------------

@pytest.fixture
def shop(monkeypatch):
    monkeypatch.setattr(server, "_headers", lambda ctx: {"Authorization": "Bearer test-only"})
    monkeypatch.setattr(server, "_workspace_id", lambda workspace, headers: WS)
    monkeypatch.setattr(server.auth, "sql", lambda ctx: "sql-token")
    monkeypatch.setattr(server, "_resolve_source", lambda ws, src, headers: {"type": "Lakehouse", "id": "lh-1", "displayName": src,
                                                                             "sql_host": "x", "sql_db": src, "schemas_enabled": True})
    monkeypatch.setattr(Schema, "from_sql", classmethod(lambda cls, execute, schema="dbo", with_keys=True: seed.schema(schema)))
    monkeypatch.setattr(server, "_execute_factory", lambda item, tok: (lambda sql: []))
    monkeypatch.setattr(server, "find_item_by_name", lambda ws, name, headers, types=(): {"id": "sm-1", "displayName": name, "type": "SemanticModel"}
                        if name == "Shop import" else None)
    for verb in ("post", "put", "patch", "delete"):
        monkeypatch.setattr(requests, verb, lambda *a, **k: pytest.fail("the report writes nothing"))
    return monkeypatch


def test_the_tool_takes_tmdl_without_reading_the_model(shop):
    shop.setattr(server, "_item_definition_parts", lambda *a, **k: pytest.fail("tmdl given: the model is not read"))
    res = json.loads(server.directlake_move_draft("Sales", "shop_lh", tmdl=parts(), schema="shop"))
    assert res["summary"]["to_redo"] == 5 and res["model"]["read_with"].startswith("TMDL files given")
    assert res["source"] == {"workspace": "Sales", "source": "shop_lh", "schema": "shop"} and "no rows" in res["note"]


def test_the_tool_reads_the_definition_with_compare_semantic_models_permission(shop):
    asked = []
    shop.setattr(server, "_item_definition_parts", lambda ws, route, item_id, headers, fmt=None: asked.append((route, item_id, fmt)) or parts())
    res = json.loads(server.directlake_move_draft("Sales", "shop_lh", "Shop import", schema="shop"))
    assert asked == [("semanticModels", "sm-1", "TMDL")]
    assert res["model"]["read_with"] == "Fabric getDefinition (TMDL)" and res["model"]["delegated_scope"] == server.MODEL_READ_SCOPE


def test_the_tool_answers_consent_not_found_and_bad_input(shop):
    def refuse(ws, route, item_id, headers, fmt=None):
        resp = requests.Response()
        resp.status_code = 403
        raise requests.HTTPError("403", response=resp)
    shop.setattr(server, "_item_definition_parts", refuse)
    res = json.loads(server.directlake_move_draft("Sales", "shop_lh", "Shop import", schema="shop"))
    assert res["kind"] == "consent" and res["scope"] == server.MODEL_READ_SCOPE and "`tmdl`" in res["hint"]
    assert "test-only" not in json.dumps(res)
    assert json.loads(server.directlake_move_draft("Sales", "shop_lh", "Ghost", schema="shop"))["kind"] == "not_found"
    assert json.loads(server.directlake_move_draft("Sales", "shop_lh", schema="shop"))["kind"] == "bad_input"


# ------------------------------------------------------------------ the switch, and the docs ---------------------------

def _listed(env: dict) -> dict:
    """tools/list in a fresh interpreter (registration is decided at import): name -> read_only."""
    code = ("import asyncio, json; from fabric_backend import server; print(json.dumps({t.name: t.annotations.read_only_hint "
            "for t in asyncio.run(server.mcp.list_tools())}))")
    full = {k: v for k, v in os.environ.items() if k not in (dlm.FLAG, tool_listing.ADVANCED)} | env
    run = subprocess.run([sys.executable, "-c", code], env=full, capture_output=True, text=True, check=True, cwd=ROOT)
    return json.loads(run.stdout.strip().splitlines()[-1])


def test_registered_only_with_the_switch_and_never_in_the_default_listing():
    assert "directlake_move_draft" not in tool_listing.DEFAULT and len(tool_listing.DEFAULT) == 16
    assert "directlake_move_draft" not in _listed({tool_listing.ADVANCED: "1"})      # off by default: every count stays
    assert "directlake_move_draft" not in _listed({dlm.FLAG: "1"})                   # on: still not in the default listing
    assert _listed({dlm.FLAG: "1", tool_listing.ADVANCED: "1"})["directlake_move_draft"] is True
    assert "directlake_move_draft" not in tool_status.STATUS and dlm.on({dlm.FLAG: "yes"}) and not dlm.on({})


def test_the_docs_pass_the_lint():
    if "docs_lint" not in sys.modules:                                       # as tests/test_docs3_examples.py loads it
        spec = importlib.util.spec_from_file_location("docs_lint", ROOT / "tools" / "docs_lint.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules["docs_lint"] = mod
        spec.loader.exec_module(mod)
    lint = sys.modules["docs_lint"]
    code = lint.code_text()
    registry = lint.tool_registry()
    assert "directlake_move_draft" in registry
    found = (lint.check_tools(registry, lint.identifiers(code)) + lint.check_env(code) + lint.check_kinds(lint.error_kinds())
             + lint.check_status(registry) + lint.check_doc_links(None))
    mine = [f for f in found if f.file in ("docs/DIRECT-LAKE-MOVE.md", "changelog.d/2026-12-22-migdl1.md")]
    assert mine == []
    text = (ROOT / "docs" / "DIRECT-LAKE-MOVE.md").read_text(encoding="utf-8")
    for url in {r["learn"].split("#")[0] for r in dlm.RULES.values()}:
        assert url in text
