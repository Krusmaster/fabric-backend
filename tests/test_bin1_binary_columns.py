"""BIN1: Direct Lake refuses a binary column on any table ("Column '...' with binary data type is not allowed in Direct
Lake table 'fact_sale'", HTTP 400 from a live create). Every semantic model Krusgraph writes leaves binary, varbinary and
image columns out, on fact and dimension tables alike, drops what relates on one, and says which in the summary, the
README, the MCP app card and the workload's dry run. A model without one is byte for byte as before. Nothing calls Fabric."""
from __future__ import annotations

import copy
import json

import pytest

from fabric_backend import demo, direct_lake_columns as dlc, gold, mcp_apps_words, semantic_model as sm
from fabric_backend.infer import Relationship, plan
from fabric_backend.schema import Column, Schema

INFO = {"item_name": "lh", "item_kind": "Lakehouse", "schema": "dbo"}
ROWS = [("dbo", "stock_item", "stock_item_id", "int", 1), ("dbo", "stock_item", "name", "varchar", 2),
        ("dbo", "stock_item", "photo", "varbinary(max)", 3),
        ("dbo", "fact_sale", "sale_id", "int", 1), ("dbo", "fact_sale", "stock_item_id", "int", 2),
        ("dbo", "fact_sale", "quantity", "int", 3), ("dbo", "fact_sale", "sale_date", "date", 4),
        ("dbo", "fact_sale", "dimension_stock_item_Photo", "binary", 5), ("dbo", "fact_sale", "thumb", "image", 6)]
BINARY = {("stock_item", "photo"), ("fact_sale", "dimension_stock_item_Photo"), ("fact_sale", "thumb")}


def _plan(rows=ROWS):
    return plan(Schema.from_information_schema(rows))


def _tmdl(d: dict) -> dict:
    return {k: v for k, v in d["parts"].items() if k != "README.generated.md"}


def test_binary_columns_are_left_out_of_fact_and_dimension_tables():
    d = sm.draft(_plan(), INFO, "m")
    tmdl = _tmdl(d)
    text = "\n".join(tmdl.values())
    for _, c in BINARY:
        assert f"column {c}\n" not in text and c not in text
    assert "dataType: binary" not in text
    assert "column quantity" in tmdl["definition/tables/fact_sale.tmdl"] and "column name" in tmdl["definition/tables/stock_item.tmdl"]
    assert d["summary"]["relationships_active"] == 1                    # fact_sale.stock_item_id -> stock_item stays


def test_the_draft_equals_the_one_without_the_binary_columns():
    rows = [r for r in ROWS if (r[1], r[2]) not in BINARY]
    with_binary, without = sm.draft(_plan(), INFO, "m"), sm.draft(_plan(rows), INFO, "m")
    assert _tmdl(with_binary) == _tmdl(without)
    s = dict(with_binary["summary"])
    left = s.pop("binary_columns_left_out")
    assert s == without["summary"]
    assert {(c["table"], c["column"]) for c in left["columns"]} == BINARY
    assert {c["data_type"] for c in left["columns"]} == {"varbinary(max)", "binary", "image"}


def test_the_warning_names_every_column_left_out_and_why():
    d = sm.draft(_plan(), INFO, "m")
    said = d["summary"]["binary_columns_left_out"]["said"]
    assert said.startswith("Binary columns are not allowed in a Direct Lake table; Krusgraph left out: ")
    for t, c in BINARY:
        assert f"{t}.{c}" in said
    readme = d["parts"]["README.generated.md"]
    assert said in readme and readme.index(said) > readme.index("## Decisions to check")
    assert dlc.LEARN in readme


def test_spark_and_sql_spellings_of_binary():
    for t in ("binary", "BINARY", "varbinary", "varbinary(8000)", "VARBINARY(MAX)", "image", "binarytype"):
        assert dlc.is_binary(t), t
    for t in ("varchar(100)", "int", "string", "uniqueidentifier", "", None):
        assert not dlc.is_binary(t), t


def test_a_model_without_binary_columns_is_unchanged():
    p = demo.plan(demo.schema("shop"), keys=demo.DEMO_KEYS)
    same, left = dlc.drop(p)
    assert same is p and left is None
    d = sm.draft(p, {"item_name": "shop"}, "shop_model")
    assert "binary_columns_left_out" not in d["summary"]
    assert "Binary columns" not in d["parts"]["README.generated.md"]


def test_a_relationship_on_a_binary_key_is_dropped_with_the_reason():
    rows = [("dbo", "doc", "doc_hash", "varbinary(32)", 1), ("dbo", "doc", "title", "varchar", 2),
            ("dbo", "doc_line", "line_id", "int", 1), ("dbo", "doc_line", "doc_hash", "varbinary(32)", 2),
            ("dbo", "doc_line", "amount", "decimal(18,2)", 3)]
    p = plan(Schema.from_information_schema(rows), keys={"doc": ["doc_hash"], "doc_line": ["line_id"]})
    p.relationships = [r for r in p.relationships if r.target != "doc"] + [Relationship("doc_line", ["doc_hash"], "doc", ["doc_hash"], "confirmed")]
    d = sm.draft(p, INFO, "m")
    left = d["summary"]["binary_columns_left_out"]
    assert [(r["source"], r["target"]) for r in left["relationships"]] == [("doc_line", "doc")]
    assert "relates on a binary column (doc_line.doc_hash, doc.doc_hash)" in left["relationships"][0]["why"]
    assert [k["table"] for k in left["keys"]] == ["doc"]
    assert "definition/relationships.tmdl" not in d["parts"] or "doc_hash" not in d["parts"]["definition/relationships.tmdl"]
    assert "doc_hash" not in "\n".join(_tmdl(d).values())
    assert "doc" in d["summary"]["keyless"]
    readme = d["parts"]["README.generated.md"]
    assert "`doc_line.doc_hash -> doc.doc_hash` is not in the model: it relates on a binary column" in readme
    # the original plan is not changed
    assert any(c.name == "doc_hash" for c in p.schema["doc"].columns) and p.keys["doc"][0] == ["doc_hash"]


def test_the_photo_carried_onto_a_fact_view_on_gold():
    """The live case: the dimension's photo is carried onto the fact view as <dimension>_<column>."""
    s = copy.deepcopy(demo.schema("shop"))
    s["products"].columns.append(Column("photo", "varbinary(max)"))
    p = demo.plan(s, keys=demo.DEMO_KEYS)
    g = gold.spec(p, demo.FLOW_INFO, "silver", "gold", dimensions=True)
    d = sm.draft_on_gold(p, demo.FLOW_INFO, g, "shop_model", validation=demo.demo_validation())
    left = d["summary"]["binary_columns_left_out"]
    assert {(c["table"], c["column"]) for c in left["columns"]} == {("order_items", "products_photo"), ("products", "photo")}
    assert "photo" not in "\n".join(_tmdl(d).values())
    plain = sm.draft_on_gold(demo.plan(demo.schema("shop"), keys=demo.DEMO_KEYS), demo.FLOW_INFO,
                             gold.spec(demo.plan(demo.schema("shop"), keys=demo.DEMO_KEYS), demo.FLOW_INFO, "silver", "gold", dimensions=True),
                             "shop_model", validation=demo.demo_validation())
    assert _tmdl(d) == _tmdl(plain)


def test_the_mcp_app_card_says_it():
    d = sm.draft(_plan(), INFO, "m")
    card = mcp_apps_words.model_card(d["summary"])
    note = next(n for n in card["notes"] if "binary" in n["line"])
    assert note["line"] == "3 binary columns are left out: Direct Lake does not allow binary columns."
    assert set(note["items"]) == {f"{t}.{c}" for t, c in BINARY}
    json.dumps(d["summary"])                                         # the summary stays JSON


# ------------------------------------------------------------------ create_semantic_model's dry run (no network) --------

@pytest.fixture
def shop_with_photo(monkeypatch):
    import requests
    from fabric_backend import seed, server
    deploy = __import__("importlib").import_module("fabric_backend.deploy")

    def schema(cls, execute, schema="dbo", with_keys=True):
        s = copy.deepcopy(seed.schema(schema))
        s["products"].columns.append(Column("photo", "varbinary(max)"))
        return s
    monkeypatch.setattr(server, "_headers", lambda ctx: {"Authorization": "Bearer test-only"})
    monkeypatch.setattr(server, "_workspace_id", lambda workspace, headers: "11111111-1111-1111-1111-111111111111")
    monkeypatch.setattr(server.auth, "sql", lambda ctx: "sql-token")
    monkeypatch.setattr(server.auth, "fabric", lambda ctx: "fabric-token")
    monkeypatch.setattr(server, "_resolve_source", lambda ws, src, headers: {"type": "Lakehouse", "id": "lh-1", "displayName": src,
                                                                             "sql_host": "x.datawarehouse.fabric.microsoft.com", "sql_db": src})
    monkeypatch.setattr(server, "_execute_factory", lambda item, tok: (lambda sql: []))
    monkeypatch.setattr(Schema, "from_sql", classmethod(schema))
    monkeypatch.setattr(deploy.time, "sleep", lambda s: None)
    posted = []
    monkeypatch.setattr(requests, "post", lambda url, **k: posted.append(url) or pytest.fail("the dry run posted"))
    return server, posted


def test_the_create_dry_run_says_which_columns_it_left_out(shop_with_photo, no_live_model, no_workspace_items):
    server, posted = shop_with_photo
    out = json.loads(server.create_semantic_model("Sales", "shop_lh", name="shop_model", schema="shop"))
    assert out["dry_run"] is True and posted == [] and "error" not in out
    left = out["summary"]["binary_columns_left_out"]
    assert left["said"] == "Binary columns are not allowed in a Direct Lake table; Krusgraph left out: products.photo."
    assert "photo" not in "\n".join(v for k, v in out["parts"].items() if k != "README.generated.md")
    draft = json.loads(server.semantic_model_draft("Sales", "shop_lh", name="shop_model", schema="shop"))
    assert draft["summary"]["binary_columns_left_out"] == left
