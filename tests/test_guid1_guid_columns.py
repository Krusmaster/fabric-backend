"""GUID1: a uniqueidentifier column on every path into a Direct Lake semantic model. Direct Lake takes no GUID column
(Direct Lake overview), and a warehouse stores a uniqueidentifier as binary in Delta (Data types in Fabric Data
Warehouse), so a model that reads the source tables leaves such a column out, with its keys and relationships, like
BIN1 (a fix, always on). With KRUSGRAPH_GUID1 on, the silver notebook reads it as its 36-character text, the model on
the silver tables or the gold views keeps it as a string, and create_views casts it to varchar(36). Off, the silver
notebook and the views are byte for byte as before. Nothing calls Fabric; the Spark run is in test_spark_notebooks.py."""
from __future__ import annotations

import pytest

from fabric_backend import demo, guid_columns as gc, mcp_apps_words, semantic_model as sm, silver, views
from fabric_backend.infer import plan
from fabric_backend.schema import Schema

WH = {"item_name": "wh", "item_kind": "Warehouse", "schema": "dbo"}
LH = {"item_name": "lh", "item_kind": "Lakehouse", "schema": "shop", "schemas_enabled": True}
ROWS = [("dbo", "customers", "customer_id", "uniqueidentifier", 1), ("dbo", "customers", "name", "varchar", 2),
        ("dbo", "orders", "order_id", "int", 1), ("dbo", "orders", "customer_id", "uniqueidentifier", 2),
        ("dbo", "orders", "amount", "decimal(10,2)", 3), ("dbo", "orders", "order_date", "date", 4)]
GUIDS = {("customers", "customer_id"), ("orders", "customer_id")}
KEYS = {"customers": ["customer_id"], "orders": ["order_id"]}


@pytest.fixture(autouse=True)
def _off(monkeypatch):
    monkeypatch.delenv(gc.SWITCH, raising=False)


def _plan(rows=ROWS, schema="dbo"):
    return plan(Schema.from_information_schema([(schema, *r[1:]) for r in rows], schema=schema), KEYS)


def _tmdl(d: dict) -> dict:
    return {k: v for k, v in d["parts"].items() if k != "README.generated.md"}


def test_the_plan_relates_on_the_guid_columns():
    p = _plan()
    assert [(r.source, r.source_cols, r.target) for r in p.relationships] == [("orders", ["customer_id"], "customers")]
    assert gc.found(p) == {"customers": ["customer_id"], "orders": ["customer_id"]}


def test_a_model_on_warehouse_tables_leaves_the_guid_columns_out_with_the_key_and_the_relationship():
    d = sm.draft(_plan(), WH, "m")
    text = "\n".join(_tmdl(d).values())
    assert "customer_id" not in text and "fromColumn" not in text
    assert "column order_id" in text and "column name" in text
    left = d["summary"]["guid_columns_left_out"]
    assert {(c["table"], c["column"]) for c in left["columns"]} == GUIDS
    assert left["said"] == ("GUID (uniqueidentifier) columns are not allowed in a Direct Lake table; Krusgraph left out: "
                            "customers.customer_id, orders.customer_id.")
    assert [k["table"] for k in left["keys"]] == ["customers"]
    assert left["keys"][0]["why"].startswith("the key customers.customer_id has a GUID column (customer_id): GUID columns")
    assert [(r["source"], r["target"]) for r in left["relationships"]] == [("orders", "customers")]
    assert left["source"] == "https://learn.microsoft.com/en-us/fabric/fundamentals/direct-lake-overview"
    assert left["stored_as"] == gc.WAREHOUSE_TYPES
    readme = d["parts"]["README.generated.md"]
    assert left["said"] in readme and readme.index(left["said"]) > readme.index("## Decisions to check")
    assert "CAST(<column> AS varchar(36))" in readme and "KRUSGRAPH_GUID1" in readme


def test_the_draft_equals_the_one_without_the_guid_columns():
    rows = [r for r in ROWS if (r[1], r[2]) not in GUIDS]
    with_guid = sm.draft(_plan(), WH, "m")
    without = sm.draft(plan(Schema.from_information_schema(rows), {"orders": ["order_id"]}), WH, "m")
    assert _tmdl(with_guid) == _tmdl(without)


def test_the_switch_does_not_keep_them_on_the_source_tables(monkeypatch):
    monkeypatch.setenv(gc.SWITCH, "1")
    d = sm.draft(_plan(), WH, "m")
    assert "guid_columns_left_out" in d["summary"] and "guid_columns_as_text" not in d["summary"]
    d = sm.draft(_plan(), WH, "m", on_silver=True)                   # a warehouse has no silver layer of the pipeline
    assert "guid_columns_left_out" in d["summary"]


def test_a_model_on_the_silver_tables_keeps_them_as_strings_only_with_the_switch(monkeypatch):
    off = sm.draft(_plan(schema="shop"), LH, "m", on_silver=True)
    assert "guid_columns_left_out" in off["summary"]
    monkeypatch.setenv(gc.SWITCH, "1")
    on = sm.draft(_plan(schema="shop"), LH, "m", on_silver=True)
    s = on["summary"]
    assert "guid_columns_left_out" not in s
    assert {(c["table"], c["column"]) for c in s["guid_columns_as_text"]["columns"]} == GUIDS
    assert "36-character text" in s["guid_columns_as_text"]["said"]
    tmdl = _tmdl(on)
    assert "column customer_id\n\t\tdataType: string" in tmdl["definition/tables/customers.tmdl"]
    assert "fromColumn: orders.customer_id" in tmdl["definition/relationships.tmdl"]
    assert s["guid_columns_as_text"]["said"] in on["parts"]["README.generated.md"]


def test_a_model_without_guid_columns_is_unchanged(monkeypatch):
    p = demo.plan(demo.schema("shop"), keys=demo.DEMO_KEYS)
    assert gc.drop(p) == (p, None) and gc.drop(p)[0] is p
    before = sm.draft(p, {"item_name": "shop"}, "shop_model")
    monkeypatch.setenv(gc.SWITCH, "1")
    after = sm.draft(p, {"item_name": "shop"}, "shop_model")
    assert before == after and "guid_columns_left_out" not in before["summary"]


def test_spellings():
    for t in ("uniqueidentifier", "UNIQUEIDENTIFIER", " uniqueidentifier "):
        assert gc.is_guid(t), t
    for t in ("varchar(36)", "string", "binary(16)", "uuid", "", None):
        assert not gc.is_guid(t), t
    assert not gc.on({}) and not gc.on({gc.SWITCH: "0"}) and all(gc.on({gc.SWITCH: v}) for v in ("1", "true", "YES", "on"))


def test_the_silver_notebook_reads_guid_columns_as_text_only_with_the_switch(monkeypatch):
    p = _plan(schema="shop")
    s_off = silver.spec(p, LH)
    off = silver.cells(s_off)
    assert "guid_columns" not in s_off and not any("read_source" in c for _, c in off)
    monkeypatch.setenv(gc.SWITCH, "1")
    s_on = silver.spec(p, LH)
    assert s_on["guid_columns"] == {"customers": ["customer_id"], "orders": ["customer_id"]}
    on = silver.cells(s_on)
    code = "\n".join(c for k, c in on if k == "code")
    assert code.count("spark.read.table(source(") == 1                    # in read_source itself
    assert 'df = read_source("customers")' in code and 'read_source("orders")' in code
    assert "GUID_COLUMNS = {" in code and "def guid_text(df, columns):" in code
    assert len(on) == len(off)
    # the same cells otherwise: only the reads and the helpers differ
    for (k1, a), (k2, b) in zip(off, on):
        assert k1 == k2
        if "def read_source" not in b:
            assert gc._READ.sub(r"read_source(\1)", a) == b


def test_the_silver_helpers_compile():
    code = gc.SPARK_HELPERS.replace("__GUIDS__", "{}")
    compile(code, "<helpers>", "exec")


def test_create_views_casts_guid_columns_only_with_the_switch(monkeypatch):
    rows = ROWS + [("dbo", "products", "product_id", "int", 1), ("dbo", "orders", "product_id", "int", 5)]
    p = plan(Schema.from_information_schema(rows), {**KEYS, "products": ["product_id"]})
    off = views.statements(p, "krusgraph")
    assert off["views"] and not any("CAST(" in v["sql"] for v in off["views"])
    monkeypatch.setenv(gc.SWITCH, "1")
    on = views.statements(p, "krusgraph")
    sql = on["views"][0]["sql"]
    assert "CAST(f.[customer_id] AS varchar(36)) AS [customer_id]" in sql
    assert "CAST(" in sql and "ON f.[customer_id] = " in sql                # the join stays on the columns as they are
    assert [v["name"] for v in on["views"]] == [v["name"] for v in off["views"]]


def test_the_mcp_app_card_names_the_guid_columns():
    card = mcp_apps_words.model_card(sm.draft(_plan(), WH, "m")["summary"])
    note = next(n for n in card["notes"] if "GUID" in n["line"])
    assert note["line"] == "2 GUID columns are left out: Direct Lake does not allow GUID columns."
    assert set(note["items"]) == {"customers.customer_id", "orders.customer_id", "orders.customer_id → customers: not related"}
