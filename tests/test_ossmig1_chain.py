"""OSSMIG1 (29 December 2026): old platform's semantic layer -> (Ossie) -> counted against the landed rows -> semantic model
draft, for Snowflake, Databricks and dbt, on one invented shop (tests/ossmig1_shop.py). The three source files and what
Apache Ossie's example converters (ossie-converters, commit fd5dee5) wrote from them are in tests/fixtures/ossmig1; no
converter is imported and nothing reaches Fabric, Snowflake, Databricks or dbt."""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
from ossmig1_shop import FIX, chain, export, fabric, landed

from fabric_backend import migration_tools as mt
from fabric_backend.migrate import plan_migration, semantic, to_model
from fabric_backend.migrate import report as rep

SF, DBX, DBT = "snowflake.semantic_view.yaml", "databricks.metric_view.yaml", "dbt.semantic_manifest.json"
SF_O, DBX_O, DBT_O = "snowflake.converted.ossie.yaml", "databricks.converted.ossie.yaml", "dbt.converted.ossie.yaml"


@pytest.fixture(autouse=True)
def sem_on(monkeypatch):
    monkeypatch.setenv(semantic.ENV, "1")


def _layer(source, *files):
    return chain(source, *files)["report"]["semantic_layer"]


def _yaml(source, text, name="v.yaml"):
    con, execute = fabric(source)
    try:
        return plan_migration({**export(source), name: text}, source, "SALES" if source == "snowflake" else "sales", fabric_schema=landed(source),
                              fabric_execute=execute, fabric_dialect="sqlite")["report"]["semantic_layer"]
    finally:
        con.close()


def _dax(m):
    return {x["metric"]: x["dax"] for x in m["measures"]}


def _why(m):
    return {x["metric"]: x["why"] for x in m["metrics_not_in_it"]}


# ------------------------------------------------------------------ the three platforms ----------------------------

@pytest.mark.parametrize("source,file,links,holds", [
    ("snowflake", SF, ("orders_to_customers", "lines_to_orders", "shipments_to_lines", "lines_to_products"), 8),
    ("snowflake", SF_O, ("orders_to_customers", "lines_to_orders", "shipments_to_lines", "lines_to_products"), 8),
    ("databricks", DBX, ("orders->customers", "source->orders", "source->shipments", "source->products"), 7),
    ("snowflake", DBT, ("orders__customers__customer", "order_lines__orders__order", "shipments__order_lines__order_line", "order_lines__products__product"), 8),
    ("snowflake", DBT_O, ("orders__customers__customer", "order_lines__orders__order", "shipments__order_lines__order_line", "order_lines__products__product"), 8),
])
def test_the_links_are_counted_and_only_what_holds_reaches_the_model(source, file, links, holds):
    sl = _layer(source, file)
    status = {e["relationship"]: e for e in sl["links"]}
    good_a, good_b, two_columns, orphan = links
    assert sl["counts"]["holds"] == holds and sl["counts"]["orphans"] == 1
    assert status[orphan]["declared_status"] == "orphans" and status[orphan]["orphans"] == 1
    assert status[two_columns]["declared_status"] == "holds" and len(status[two_columns]["plan"]["source_cols"]) == 2
    m = sl["model"]
    assert {x["relationship"] for x in m["links"]} == {good_a, good_b}
    out = {x["relationship"]: x["why"] for x in m["links_not_in_it"]}
    assert "pointing at nothing" in out[orphan] and "one column on each side" in out[two_columns]
    tmdl = m["parts"]["definition/relationships.tmdl"].upper()
    assert tmdl.count("TOCOLUMN: ORDERS.ORDER_ID") == 1 and "PRODUCTS" not in tmdl and "SHIPMENTS" not in tmdl


@pytest.mark.parametrize("source,file,dax,listed", [
    ("snowflake", SF, {"total_amount": "SUM('ORDERS'[AMOUNT])", "orders_with_paid_flag": "COUNTA('ORDERS'[IS_PAID])", "total_quantity": "SUM('ORDER_LINES'[QUANTITY])",
                       "line_count": "COUNTROWS('ORDER_LINES')", "buying_customers": "DISTINCTCOUNTNOBLANK('ORDERS'[CUSTOMER_ID])"},
     {"emails": "personal data", "latest_paid_flag": "DAX MAX does not support", "median_amount": "more than one", "amount_per_order": "more than one"}),
    ("snowflake", SF_O, {"total_amount": "SUM('ORDERS'[AMOUNT])", "orders_with_paid_flag": "COUNTA('ORDERS'[IS_PAID])", "total_quantity": "SUM('ORDER_LINES'[QUANTITY])",
                         "buying_customers": "DISTINCTCOUNTNOBLANK('ORDERS'[CUSTOMER_ID])"},
     {"emails": "personal data", "latest_paid_flag": "DAX MAX does not support", "median_amount": "more than one", "amount_per_order": "more than one",
      "line_count": "names no dataset"}),
    ("databricks", DBX, {"Total quantity": "SUM('order_lines'[quantity])", "Total units": "SUM('order_lines'[quantity])", "Lines": "COUNTROWS('order_lines')"},
     {"Orders with a paid flag": "joined table orders", "Latest paid flag": "joined table orders", "Buying customers": "joined table orders", "Order amount": "joined table orders",
      "Shipments": "joined table shipments", "Lines per order": "more than one", "Median quantity": "more than one"}),
    ("snowflake", DBT, {"total_amount": "SUM('ORDERS'[AMOUNT])", "order_count": "COUNTROWS('ORDERS')", "orders_with_paid_flag": "COUNTA('ORDERS'[IS_PAID])",
                        "buying_customers": "DISTINCTCOUNTNOBLANK('ORDERS'[CUSTOMER_ID])", "total_quantity": "SUM('ORDER_LINES'[QUANTITY])"},
     {"latest_paid_flag": "DAX MAX does not support", "paid_orders": "with a condition", "median_amount": "median", "emails": "personal data",
      "amount_sweden": "filter on its rows", "amount_per_order": "ratio of two metrics", "amount_running": "running total"}),
])
def test_every_metric_is_a_measure_or_is_listed_with_its_reason(source, file, dax, listed):
    sl = _layer(source, file)
    m = sl["model"]
    assert _dax(m) == dax
    why = _why(m)
    assert set(why) == set(listed) and all(part in why[k] for k, part in listed.items()), why
    assert len(dax) + len(listed) == sl["defines"]["counts"]["measures"]                  # nothing in between
    text = "\n".join(v for k, v in m["parts"].items() if k.startswith("definition/tables/"))
    assert text.count("\tmeasure ") == len(dax)                                          # and nothing suggested beside them
    assert all(f"= {x}\n" in text for x in dax.values())


def test_a_measure_reads_the_same_rows_as_the_metric_and_a_joined_one_does_not():
    """The metrics' SQL run on the landed rows, against what the measures' DAX functions are defined to do with them: SUM of
    the numbers, COUNTA and DISTINCTCOUNTNOBLANK without blanks, COUNTROWS every row (learn.microsoft.com/en-us/dax)."""
    con, _ = fabric("databricks")
    one = lambda q: con.execute(q).fetchone()[0]   # noqa: E731
    try:
        def dax(text):
            fn, table, col = re.match(r"(\w+)\('(\w+)'(?:\[(\w+)\])?\)$", text.lower()).groups()
            v = [r[0] for r in con.execute(f"SELECT {'[' + col + ']' if col else 1} FROM [sales].[{table}]")]
            kept = [x for x in v if x is not None]
            return {"sum": sum(kept), "counta": len(kept), "distinctcountnoblank": len(set(kept)), "countrows": len(v)}[fn]
        sql = {"total_amount": "SUM(amount) FROM sales.orders", "orders_with_paid_flag": "COUNT(is_paid) FROM sales.orders", "total_quantity": "SUM(quantity) FROM sales.order_lines",
               "line_count": "COUNT(*) FROM sales.order_lines", "buying_customers": "COUNT(DISTINCT customer_id) FROM sales.orders"}
        measures = _dax(_layer("snowflake", SF)["model"])
        assert {k: dax(v) for k, v in measures.items()} == {k: one(f"SELECT {q}") for k, q in sql.items()}
        assert measures["orders_with_paid_flag"].startswith("COUNTA(") and dax(measures["orders_with_paid_flag"]) == 2     # the blank is not counted
        joined = one("SELECT SUM(o.amount) FROM sales.order_lines l JOIN sales.orders o ON o.order_id = l.order_id")
        assert (joined, one("SELECT SUM(amount) FROM sales.orders")) == (230, 180)                                        # why Order amount is listed
    finally:
        con.close()


# ------------------------------------------------------------------ nothing is lost in silence ----------------------

def test_a_dataset_that_is_no_landed_table_is_named():
    """An Ossie file whose one dataset is a view that was not landed. Before: the answer said nothing of it."""
    sl = _layer("databricks", DBX_O)
    assert sl["keys"] == [] and sl["links"] == []
    assert [d["dataset"] for d in sl["datasets"] if "why" in d] == ["shop_metrics"]
    assert "1 of 1 datasets match no table" in sl["says"] and "Fabric counted: nothing" in sl["says"]
    assert sl["model"]["tables"] == [] and "parts" not in sl["model"] and len(sl["model"]["metrics_not_in_it"]) == 10


def test_two_metrics_with_the_same_dax_are_pointed_out():
    """A file written by another tool can hold two metrics alike that were not; the manifest itself says which one is a running total."""
    m = _layer("snowflake", DBT_O)["model"]
    hit = next(x for x in m["measures"] if x["metric"] == "amount_running")
    assert hit["dax"] == "SUM('ORDERS'[AMOUNT])" and "the same DAX as total_amount" in hit["note"]
    assert "running total" in _why(_layer("snowflake", DBT)["model"])["amount_running"]


def test_what_the_reader_does_not_use_is_counted_per_property():
    text = (FIX / SF).read_text(encoding="utf-8").replace("      - {name: total_amount, expr: SUM(order_amount)}",
                                                          "      - {name: total_amount, expr: SUM(order_amount), synonyms: [a], tags: [{name: x}]}")
    text += "verified_queries:\n  - {name: q, sql: SELECT 1}\n"
    items = {(x["of"], x["property"]): x["count"] for x in _yaml("snowflake", text)["not_used"]["items"]}
    assert items == {("metrics", "synonyms"): 1, ("metrics", "tags"): 1, ("view", "verified_queries"): 1}


def test_a_semantic_file_beside_a_database_export_is_read_too(monkeypatch):
    """Before: with SQL Server or PostgreSQL the file was taken out of the export and never mentioned."""
    monkeypatch.setenv("KRUSGRAPH_DB_EXPORT", "1")
    doc = json.loads((Path(__file__).parent / "fixtures" / "dbexp1" / "sqlserver.json").read_text(encoding="utf-8"))
    y = "name: s\ntables:\n  - name: c\n    base_table: {schema: sales, table: Customers}\n    primary_key: {columns: [CustomerId]}\n"
    ans = mt.plan_answer({"krusgraph-export.json": doc, "v.yaml": y}, "sqlserver", "sales")
    assert [(k["table"], k["declared_status"]) for k in ans["semantic_layer"]["keys"]] == [("Customers", "not_counted")]


def test_a_manifest_in_a_folder_is_read_and_not_also_ignored(tmp_path):
    for k, v in export("snowflake", DBT).items():
        (tmp_path / k).write_text(v, encoding="utf-8")
    r = plan_migration(tmp_path, "snowflake", "SALES")["report"]
    assert len(r["semantic_layer"]["keys"]) == 6 and r["ignored"] == []
    assert "model" not in r["semantic_layer"]                                              # nothing counted: no draft


# ------------------------------------------------------------------ metrics whose number would change ---------------

@pytest.mark.parametrize("line,why", [
    ("{name: m, expr: SUM(order_amount), non_additive_dimensions: [{table: orders, dimension: ordered_on}]}", "not added up over ordered_on"),
    ("{name: m, expr: SUM(order_amount), using_relationships: [orders_to_customers]}", "which relationships to use"),
    ("{name: m, expr: SUM(order_amount), access_modifier: private_access}", "private"),
    ("{name: m, expr: SUM(order_amount * 2)}", "more than one aggregation"),
    ("{name: m, expr: SUM(nothing)}", "its column is not in ORDERS"),
])
def test_a_snowflake_metric_with_more_to_it_is_listed(line, why):
    text = (FIX / SF).read_text(encoding="utf-8").replace("{name: total_amount, expr: SUM(order_amount)}", line)
    m = _yaml("snowflake", text)["model"]
    assert why in _why(m)["m"] and "m" not in _dax(m)


def test_a_field_named_as_another_column_is_not_guessed():
    text = (FIX / SF).read_text(encoding="utf-8").replace("{name: order_amount, expr: amount, data_type: NUMBER}",
                                                          "{name: amount, expr: customer_id, data_type: NUMBER}").replace("SUM(order_amount)", "SUM(amount)")
    assert "both a field and another column" in _why(_yaml("snowflake", text)["model"])["total_amount"]


def test_a_filter_or_a_window_on_a_metric_view_stops_its_measures():
    text = (FIX / DBX).read_text(encoding="utf-8")
    m = _yaml("databricks", text + "filter: quantity > 1\n")["model"]
    assert m["measures"] == [] and all("filter on its rows (quantity > 1)" in w for w in _why(m).values())
    m = _yaml("databricks", text.replace("{name: Lines, expr: COUNT(*)}", "{name: Lines, expr: COUNT(*), window: [{order: Units}]}"))["model"]
    assert "over a window" in _why(m)["Lines"] and "Total quantity" in _dax(m)


def test_names_that_a_model_cannot_have_twice():
    text = (FIX / SF).read_text(encoding="utf-8").replace("name: total_quantity,", "name: quantity,")
    m = _yaml("snowflake", text)["model"]
    assert next(x for x in m["measures"] if x["metric"] == "quantity")["name"] == "quantity (metric)"
    both = _layer("snowflake", SF, DBT)["model"]
    assert "the same measure is in" in _why(both)["total_amount"]
    names = [x["name"].lower() for x in both["measures"]]
    assert len(names) == len(set(names))


# ------------------------------------------------------------------ dbt --------------------------------------------

def _manifest(change) -> dict:
    d = json.loads((FIX / DBT).read_text(encoding="utf-8"))
    change(d)
    return _yaml("snowflake", json.dumps(d), "semantic_manifest.json")


def test_dbt_metric_with_its_own_aggregation_and_a_measure_that_is_made_a_metric():
    def change(d):
        d["metrics"] = [{"name": "t", "type": "simple", "type_params": {"expr": "amount", "metric_aggregation_params": {"semantic_model": "orders", "agg": "sum"}}},
                        {"name": "f", "type": "simple", "type_params": {"measure": {"name": "order_amount", "fill_nulls_with": 0}}},
                        {"name": "gone", "type": "simple", "type_params": {"measure": {"name": "no_such"}}}]
        orders = next(m for m in d["semantic_models"] if m["name"] == "orders")
        next(x for x in orders["measures"] if x["name"] == "buying_customers")["create_metric"] = True
        next(x for x in orders["measures"] if x["name"] == "order_count")["non_additive_dimension"] = {"name": "ordered_on"}
    sl = _manifest(change)
    m = sl["model"]
    assert _dax(m) == {"t": "SUM('ORDERS'[AMOUNT])", "buying_customers": "DISTINCTCOUNTNOBLANK('ORDERS'[CUSTOMER_ID])"}
    assert "fill_nulls_with" in _why(m)["f"] and "not in the file" in _why(m)["gone"]
    assert {(x["of"], x["property"]) for x in sl["not_used"]["items"]} >= {("measures", "used by no metric")}


def test_dbt_entities_that_are_not_columns_are_listed():
    def change(d):
        lines = next(m for m in d["semantic_models"] if m["name"] == "order_lines")
        next(e for e in lines["entities"] if e["name"] == "order_line")["expr"] = "md5(order_id)"
        next(e for e in lines["entities"] if e["name"] == "product")["name"] = "nobody"
        next(m for m in d["semantic_models"] if m["name"] == "customers")["entities"][0]["type"] = "natural"
    sl = _manifest(change)
    keys = {(k["dataset"], k["reason"]) for k in sl["keys"] if k["declared_status"] == "not_counted"}
    assert any(d == "order_lines" and "md5(order_id)" in w for d, w in keys) and any(d == "customers" and "period of time" in w for d, w in keys)
    why = {e["relationship"]: e.get("reason", "") for e in sl["links"]}
    assert "is computed in order_lines" in why["shipments__order_lines__order_line"]
    assert "no semantic model has the entity nobody" in why["order_lines__nobody"] and "no semantic model has the entity customer" in why["orders__customer"]


def test_a_dbt_projects_own_yaml_is_answered_with_the_file_to_give():
    f = _yaml("snowflake", "semantic_models:\n  - name: orders\n    model: ref('orders')\n")["files"][0]
    assert f["read"] is False and "target/semantic_manifest.json" in f["why"]


@pytest.mark.parametrize("expr,cols", [
    ("a", ["a"]), ("a || '-' || b", ["a", "b"]), ("CONCAT(a, '-', b)", ["a", "b"]), ("CAST(a AS VARCHAR(9)) || b::text", ["a", "b"]), ('"A b" || c', ["A b", "c"]),
    ("a || a", []), ("a + b", []), ("md5(a || b)", []), ("a || lower(b)", []), ("a ||", []), ("CONCAT(a)", []), ("'x' || a", []), ("", []),
])
def test_columns_joined_to_one_text(expr, cols):
    assert semantic.joined(expr)[0] == cols


# ------------------------------------------------------------------ the answer, the report, the switch --------------

def _compare(detail, item=None):
    files = export("snowflake", SF)
    dry = plan_migration(files, "snowflake", "SALES", fabric_schema=landed("snowflake"))
    con, execute = fabric("snowflake")
    if item:
        execute.source_item = item
    try:
        before = {k: "0" for k in ("rows|orders",)}
        assert dry["spec"]["tables"]
        return mt.compare_answer(files, "snowflake", before, landed("snowflake"), execute, "SALES", detail)
    finally:
        con.close()


def test_migration_compare_gives_the_files_only_in_full_and_names_the_item(monkeypatch):
    item = {"displayName": "Lake", "type": "Lakehouse", "sql_host": "host.example", "sql_db": "Lake", "schemas_enabled": True}
    m = _compare("summary")["semantic_layer"]["model"]
    assert "parts" not in m and "definition/tables/ORDERS.tmdl" in m["files"]["names"] and m["files"]["note"] == to_model.HOW
    full = _compare("full", item)
    m = full["semantic_layer"]["model"]
    assert 'Sql.Database("host.example", "Lake")' in m["parts"]["definition/expressions.tmdl"]
    monkeypatch.setattr(mt, "COUNT_ROOM", 5_000)
    m = _compare("full", item)["semantic_layer"]["model"]
    assert "parts" not in m and "do not fit" in m["files"]["note"]


def test_the_use_part_is_what_create_semantic_model_takes():
    from fabric_backend.infer import check_input
    m = _layer("snowflake", DBT)["model"]
    check_input(landed("snowflake"), m["use"]["keys"], m["use"]["confirmed"])
    assert len(m["use"]["confirmed"]) == 2 and m["use"]["keys"]["ORDER_LINES"] == ["ORDER_ID", "LINE_NO"]


def test_the_report_says_what_reaches_the_model():
    r = rep.build(chain("snowflake", SF), export("snowflake"), date="2026-12-29")
    md = rep.markdown(r)
    assert "| total_amount | yes | `SUM('ORDERS'[AMOUNT])` |" in md and "| relationship lines_to_products | no |" in md
    assert "Not in a semantic layer's file, so not moved by it: the rows, permissions" in md
    assert "parts" not in r["semantic_layer"]["model"]


def test_off_the_files_change_nothing(monkeypatch):
    monkeypatch.delenv(semantic.ENV)
    monkeypatch.setattr(semantic, "split", lambda e: pytest.fail("split called while off"))
    r = chain("snowflake", DBT)["report"]
    assert "semantic_layer" not in r and [x["what"] for x in r["ignored"]] == [f"file {DBT.removesuffix('.json')}"]


def test_no_yaml_library_is_needed():
    """The reader is safe_yaml.py: with PyYAML made impossible to import, all six files are read as before."""
    code = ("import sys, os\nsys.modules['yaml'] = None\nos.environ['KRUSGRAPH_MIGRATION_SEMANTIC'] = '1'\nsys.path[:0] = ['tests', '.']\n"
            "from ossmig1_shop import chain\n"
            f"for s, f in {[('snowflake', SF), ('snowflake', SF_O), ('databricks', DBX), ('databricks', DBX_O), ('snowflake', DBT), ('snowflake', DBT_O)]!r}:\n"
            "    sl = chain(s, f)['report']['semantic_layer']\n    assert sl['files'][0]['read'], sl['files']\n    print(sl['counts']['holds'])\n")
    p = subprocess.run([sys.executable, "-c", code], cwd=Path(__file__).resolve().parent.parent, capture_output=True, text=True, timeout=120)
    assert p.returncode == 0, p.stderr
    assert p.stdout.split() == ["8", "8", "7", "0", "8", "8"]
