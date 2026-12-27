"""HARDEN1, names with control characters are refused: such a table or column is left out where names enter, the rest is
planned and built, and the answer says what was left out. Ordinary unusual names keep working in every writer. Invented
names, no network, no Fabric."""
from __future__ import annotations

import ast
import inspect
import json
import re
import xml.etree.ElementTree as ET

import pytest
import requests

from fabric_backend import (compact, connect_files, dbt, dictionary, gold, infer, multi_schema, notebook, ontology,
                            refused_names, semantic_model, server, silver, table_gap, views)
from fabric_backend.schema import Column, Schema, Table

MARK = "Marker77"
ENDS = ["\n", "\r", "\r\n", "\t", "\x00", "\x0b", "\x0c", "\x1c", "\x1f", "\x7f", "\x85", "\x9f", "\u2028", "\u2029"]
TYPES = {"id": "int", "amount": "decimal", "order_date": "date"}
CLEAN = {"customers": ["customer_id", "segment"], "orders": ["order_id", "customer_id", "order_date", "amount"],
         "order_items": ["order_id", "line_no", "product_id", "amount"], "products": ["product_id", "colour"]}
INFO = dict(workspace_id="11111111-1111-1111-1111-111111111111", item_id="22222222-2222-2222-2222-222222222222",
            item_name="alpha_lh", item_kind="Lakehouse", schema="dbo", sql_endpoint="x.example", sql_db="alpha_lh", schemas_enabled=True)


def rows(tables: dict[str, list[str]], schema: str = "dbo") -> list[tuple]:
    return [(schema, t, c, TYPES.get(c, "decimal" if "amount" in c else "int" if c.endswith(("_id", "_no")) else "varchar"), i + 1)
            for t, cols in tables.items() for i, c in enumerate(cols)]


def with_refused(end: str) -> dict[str, list[str]]:
    out = {t: list(c) for t, c in CLEAN.items()}
    out["orders"].insert(2, f"note{end}{MARK} = 1")
    out["products"].append(f"size{end}")                         # the character last, where a pattern's $ still matches
    out[f"extra{end}{MARK}"] = ["extra_id", "order_id"]
    return out


def clean() -> Schema:
    return Schema.from_information_schema(rows(CLEAN))


def without(s: Schema) -> dict:
    return {t.name: [(c.name, c.data_type) for c in t.columns] for t in s}


# ------------------------------------------------------------------ where names enter -----------------------------

@pytest.mark.parametrize("end", ENDS, ids=ascii)
def test_the_reader_leaves_the_name_out_and_keeps_the_rest(end):
    s = Schema.from_information_schema(rows(with_refused(end)))
    assert without(s) == without(clean())
    assert [(x["table"], x.get("column", "")[:4]) for x in s.left_out if "extra" not in x["table"]] == [("orders", "note"), ("products", "size")]
    assert len(s.left_out) == 3 and all(x["why"] == refused_names.WHY for x in s.left_out)
    assert json.dumps(s.left_out, ensure_ascii=False).isprintable()
    p, q = infer.plan(s), infer.plan(clean())
    assert p.keys == q.keys and p.relationships == q.relationships
    assert "1 table and 2 columns left out, not planned and not built" in p.summary() and "left out" not in q.summary()


def test_an_ordinary_schema_is_not_touched():
    s = clean()
    assert s.left_out is None and refused_names.leave_out(s) is s and s.left_out is None


def test_a_declared_key_with_a_column_left_out_is_not_shortened():
    tables = {"a": ["x", "y\n"], "b": ["z", "x", "y\n"], "c": ["x", "k"], "d": ["k"]}
    keys = [("a", "PRIMARY KEY", "x", 1, "pk_a", None, None, None), ("a", "PRIMARY KEY", "y\n", 2, "pk_a", None, None, None),
            ("d", "PRIMARY KEY", "k", 1, "pk_d", None, None, None), ("c", "FOREIGN KEY", "k", 1, "fk_d", "d", "k", None),
            ("b", "FOREIGN KEY", "x", 1, "fk_a", "a", "x", None), ("b", "FOREIGN KEY", "y\n", 2, "fk_a", "a", "y\n", None)]
    s = Schema.from_information_schema(rows(tables), keys)
    assert s["a"].keys == [] and s["b"].foreign_keys == [] and s["d"].keys == ["k"]
    assert s["c"].foreign_keys == [(["k"], "d", ["k"])]
    assert {"table": "a", "declared_key": True, "why": "a column of it was left out"} in s.left_out
    assert any(x.get("declared_foreign_key") == "a" and x["table"] == "b" for x in s.left_out)


def test_a_table_with_no_column_left_is_left_out():
    s = Schema.from_information_schema(rows({**CLEAN, "only": ["a\n", "b\r"]}))
    assert "only" not in s and {"table": "only", "why": "no column of it is left"} in s.left_out


def test_the_other_readers_leave_it_out_too(tmp_path):
    meta = {"schemas": [{"schemaName": "dbo", "tables": [{"tableName": t, "columns": [{"columnName": c, "dataType": "int"} for c in cols]}
                                                         for t, cols in with_refused("\n").items()]}]}
    s = Schema.from_rayfin_metadata(meta)
    assert {t: [c for c, _ in v] for t, v in without(s).items()} == CLEAN and len(s.left_out) == 3

    class Catalog:
        def listTables(self, db):
            return [type("T", (), {"name": t, "tableType": "MANAGED"})() for t in with_refused("\n")]

        def listColumns(self, name, db=None):
            return [type("C", (), {"name": c, "dataType": "int"})() for t, cols in with_refused("\n").items() if name == f"`lh`.`{t}`" for c in cols]
    s = Schema.from_spark(type("S", (), {"catalog": Catalog()})(), "dbo", "lh")
    assert {t: [c for c, _ in v] for t, v in without(s).items()} == CLEAN and len(s.left_out) == 3

    folder = tmp_path / "orders"
    folder.mkdir()
    (folder / "a.csv").write_text('order_id,"free\ntext",amount\n1,x,2\n', encoding="utf-8")
    s, _, notes = connect_files.schema_from_files(tmp_path)
    if s.left_out:                                                # the reader kept the quoted line break in the header
        assert s["orders"].column_names == ["order_id", "amount"] and any("left out" in n for n in notes)
    assert not any(refused_names.refused(c) for t in s for c in t.column_names)


def test_what_was_left_out_follows_the_schema_through_a_combined_and_a_narrowed_plan():
    a, b = Schema.from_information_schema(rows(with_refused("\n"), "a"), schema="a"), Schema.from_information_schema(rows(CLEAN, "b"), schema="b")
    p = infer.plan(multi_schema.combine([a, b]))
    assert len(p.schema.left_out) == 3 and len(multi_schema.flatten(p).schema.left_out) == 3
    assert "left out" in compact.sub_plan(p, {"a.orders"}).summary()


def test_a_nested_type_is_one_line():
    s = Schema.from_information_schema([("dbo", "t", "id", "int", 1), ("dbo", "t", "x", "struct<a\nb:int>", 2)])
    assert s["t"].columns[1].data_type == "struct<a b:int>"


def test_the_endpoint_comparison_does_not_call_it_a_table_that_waits_for_a_sync(monkeypatch):
    listed = {"state": "listed", "tables": [{"name": "orders", "format": "delta"}, {"name": "extra\nx", "format": "delta"}]}
    monkeypatch.setattr(table_gap, "fabric_tables", lambda *a, **k: listed)
    monkeypatch.setattr(table_gap, "shortcuts", lambda *a, **k: [])
    out = table_gap.compare({"type": "Lakehouse", "id": "x"}, ["orders"], requests=object(), workspace_id="w")
    assert out["state"] == "no_gap" and "missing" not in out


# ------------------------------------------------------------------ every tool that reads a source ----------------

class Nothing:
    """An empty workspace: every listing answers with no items."""
    status_code, headers, text = 200, {}, '{"value": []}'

    def json(self):
        return {"value": [], "properties": {"sqlEndpointProperties": {"connectionString": "x.example", "id": "e1", "provisioningStatus": "Success"}}}

    def raise_for_status(self):
        return None


@pytest.fixture
def source(monkeypatch, no_live_model, no_workspace_items):
    monkeypatch.setattr(requests, "get", lambda *a, **k: Nothing())
    monkeypatch.setattr(requests, "post", lambda *a, **k: Nothing())
    monkeypatch.setattr(server.auth, "fabric", lambda ctx: "fabric-token")
    monkeypatch.setattr(server, "_headers", lambda ctx: {"Authorization": "Bearer test-only"})
    monkeypatch.setattr(server, "_workspace_id", lambda workspace, headers: workspace)
    monkeypatch.setattr(server.auth, "sql", lambda ctx: "sql-token")
    monkeypatch.setattr(server, "_resolve_source", lambda ws, src, headers: {
        "type": "Lakehouse", "id": "lh-1", "displayName": src, "sql_host": "x.example", "sql_db": src, "schemas_enabled": True})

    def use(tables):
        def execute(sql):
            return rows(tables) if "INFORMATION_SCHEMA.COLUMNS" in sql else []
        monkeypatch.setattr(server, "_execute_factory", lambda item, tok: execute)
    return use


MORE = {"answer_query_draft": {"question": "total amount per customer", "tables": ["orders", "customers"]},
        "join_path": {"source_table": "orders", "target_table": "customers"}, "sample_rows": {"table": "orders"},
        "analysis_notebook_draft": {"analysis": "rfm"}, "requirements_draft": {"text": "Revenue per customer and month"}}
DRAFTS = ("list_tables", "plan_backend", "validate_plan", "sample_rows", "semantic_model_draft", "ontology_draft", "data_dictionary",
          "dbt_schema", "gold_views_draft", "silver_notebook_draft", "drift_monitor_draft", "export_item_definitions", "analyze_schema",
          "suggest_relationships", "review_plan", "answer_query_draft", "domain_draft", "rayfin_connector", "semantic_view_draft",
          "create_backend", "create_semantic_model", "create_ontology", "create_views", "create_data_agent", "create_silver_notebook",
          "create_gold_views", "create_pipeline", "create_drift_monitor", "analysis_plan", "sap_pack_draft")


def call(tool: str) -> dict:
    fn = getattr(server, tool)
    have = inspect.signature(fn).parameters
    args = {"workspace": "ws", "source": "alpha_lh", "schema": "dbo", "name": "alpha", **MORE.get(tool, {})}
    return json.loads(fn(**{k: v for k, v in args.items() if k in have}))


def strings(x):
    if isinstance(x, dict):
        for k, v in x.items():
            yield str(k)
            yield from strings(v)
    elif isinstance(x, list):
        for v in x:
            yield from strings(v)
    elif isinstance(x, str):
        yield x
        if x[:1] in "{[" and x[-1:] in "}]":
            try:
                yield from strings(json.loads(x))
            except ValueError:
                pass


@pytest.mark.parametrize("tool", DRAFTS)
def test_every_tool_answers_without_the_name_and_says_so(source, tool):
    source(CLEAN)
    before = call(tool)
    assert "error" not in before, before
    for end in ("\n", "\u2028"):
        source(with_refused(end))
        after = call(tool)
        said = after.pop("names_left_out")
        assert said["count"] == 3 and "left out, not planned and not built" in said["note"], tool
        assert "error" not in after, (tool, after["error"])
        for text in strings(after):                               # only inside the plan's summary, and there as an escape
            assert not re.search(f"[\\x00-\\x1f\\x7f-\\x9f\\u2028\\u2029][^\\n]*{MARK}", text) or "left out" in text, (tool, text[:300])
            for line in re.split("[\r\n\x85\u2028\u2029]", text):
                assert MARK not in line or "left out" in line, (tool, line[:200])
    assert "names_left_out" not in before, tool


def test_a_schema_where_every_name_is_refused_says_why(source):
    source({"a\n": ["x"], "b\r": ["y"]})
    out = call("plan_backend")
    assert "error" in out and "2 tables left out" in out["names_left_out"]["note"]


# ------------------------------------------------------------------ a plan made by hand ---------------------------

def by_hand(end: str = "\n", table: bool = False) -> infer.Plan:
    s = clean()
    if table:
        s.tables[f"extra{end}{MARK}"] = Table(f"extra{end}{MARK}", [Column("extra_id", "int")])
    else:
        s["orders"].columns.append(Column(f"note{end}", "varchar"))
    return infer.plan(s)


@pytest.mark.parametrize("end", ENDS, ids=ascii)
@pytest.mark.parametrize("table", [False, True], ids=["column", "table"])
def test_a_model_or_an_ontology_from_a_plan_made_by_hand_is_refused_with_the_table_named(end, table):
    p = by_hand(end, table)
    ids = {k: INFO[k] for k in ("workspace_id", "item_id", "item_name", "item_kind")}
    for write in (lambda: semantic_model.draft(p, INFO, "alpha"), lambda: ontology.ontology_ttl(p, "alpha"),
                  lambda: ontology.ontology_parts(p, "alpha", **ids)):
        with pytest.raises(infer.PlanInputError, match="table extra" if table else "table orders: column note") as e:
            write()
        assert str(e.value).isprintable()
    ET.fromstring(ontology.ontology_rdfxml(p, "alpha"))            # escaped there, so written


def test_a_name_that_ends_with_a_line_break_is_not_taken_for_a_plain_one():
    for quote in (semantic_model.tmdl_name, ontology._tmdl):
        assert quote("amount") == "amount" and quote("it's") == "'it''s'"
        with pytest.raises(infer.PlanInputError):
            quote("amount\n")
    from fabric_backend.qlik import script
    assert script.column_name("amount\n") == "amount"
    assert not multi_schema.NAME.match("sales\n") and multi_schema.NAME.match("sales")


def test_a_field_name_given_with_a_control_character_is_refused():
    with pytest.raises(infer.PlanInputError, match="field_name"):
        infer.plan(clean(), confirmed=[{"source": "orders", "source_cols": ["customer_id"], "target": "customers", "field_name": "a\nb"}])


def test_text_from_the_rows_stays_on_its_line_in_a_description():
    p = infer.plan(clean())
    p.sap_terms = None
    real = semantic_model._sap_terms.describe
    semantic_model._sap_terms.describe = lambda plan, t, c: f"First\n\tmeasure {MARK} = 1\u2028end" if c == "segment" else ""
    try:
        text = semantic_model.draft(p, INFO, "alpha")["parts"]["definition/tables/customers.tmdl"]
    finally:
        semantic_model._sap_terms.describe = real
    assert f"\t/// First measure {MARK} = 1 end.\n" in text


# ------------------------------------------------------------------ ordinary unusual names ------------------------

UNUSUAL = ["Kund nr", "it's", 'a"b', "x]y", "[z]", "Ångström", "p|q", "a#b", "c: d", "{e}", "back`tick", "back\\slash", "100%", "東京",
           "naïve – dash", "a.b", "a/b", "$x", "- lead", "@at", "a\u00a0b", "a\u200cb"]


def unusual() -> Schema:
    t = {**CLEAN, "Kund's \"stora\" [lista]": ["Kund's \"stora\" [lista]_id", "customer_id"]}
    t["orders"] = [*CLEAN["orders"], *UNUSUAL]
    return Schema.from_information_schema(rows(t))


def test_ordinary_unusual_names_are_kept_and_every_writer_still_reads_back():
    import sqlglot
    import yaml

    from fabric_backend import model_compare
    s = unusual()
    assert s.left_out is None and s["orders"].column_names == [*CLEAN["orders"], *UNUSUAL]
    p = infer.plan(s)
    parts = semantic_model.draft(p, INFO, "alpha")["parts"]
    model = model_compare.from_tmdl(parts)
    assert set(model["tables"]["orders"]["columns"]) >= {*CLEAN["orders"], *UNUSUAL}
    assert "Kund's \"stora\" [lista]" in model["tables"]
    doc = yaml.safe_load(dbt.schema_yml(p, "alpha", "dbo"))
    assert "Kund's \"stora\" [lista]" in {t["name"] for t in doc["sources"][0]["tables"]}
    for src in (silver.notebook_source(silver.spec(p, INFO)), gold.notebook_source(gold.spec(p, INFO))):
        for kind, text in notebook.parse(src):
            if kind != "markdown":
                ast.parse(text)
    assert ontology.ontology_ttl(p, "alpha").count("owl:Class") >= 5
    ET.fromstring(ontology.ontology_rdfxml(p, "alpha"))
    table = [x for x in dictionary.data_dictionary(p, "alpha", "dbo").splitlines() if x.startswith("| ") and "p\\|q" in x]
    assert table
    sql = [v["sql"] for v in views.statements(p, "krusgraph")["views"]]
    assert sql and any("[x]]y]" in x and "[Kund nr]" in x for x in sql)
    for x in sql:
        sqlglot.parse_one(x, read="tsql")


def test_a_quote_in_a_link_column_does_not_end_the_diagrams_label():
    s = Schema.from_information_schema(rows({"a": ["id"], "b": ["id", 'the "a"_id']}))
    p = infer.plan(s, confirmed=[{"source": "b", "source_cols": ['the "a"_id'], "target": "a", "target_cols": ["id"]}])
    line = next(x for x in p.mermaid().splitlines() if "||--o{" in x)
    assert line.count('"') == 2 and "the #quot;a#quot;_id" in line


def test_the_local_server_says_it_too(monkeypatch):
    from contextlib import nullcontext

    from fabric_backend import mcp_server

    def execute(sql):
        return rows(with_refused("\n")) if "INFORMATION_SCHEMA.COLUMNS" in sql else []
    monkeypatch.setattr(mcp_server, "_connection", lambda s: nullcontext(execute))
    for tool in ("list_tables", "plan_backend", "semantic_model_draft", "silver_notebook_draft"):
        out = json.loads(getattr(mcp_server, tool)(schema="dbo"))
        assert "error" not in out and out["names_left_out"]["count"] == 3, tool


def test_a_review_file_written_before_is_read_without_the_name():
    from fabric_backend import studio_state, workload_api
    review = {"snapshot": {"schema": "dbo", "tables": {
        "customers": {"columns": {"customer_id": "int"}, "key": ["customer_id"]},
        "orders": {"columns": {"order_id\n": "int", "customer_id": "int"}, "key": ["order_id\n"]}},
        "relationships": [{"source": "orders", "columns": ["customer_id"], "target": "customers", "target_columns": ["customer_id"]}]}}
    p = studio_state.plan_of_review(review)
    assert p.keys == {"customers": (["customer_id"], "K3")} and p.keyless == ["orders"] and len(p.relationships) == 1
    assert p.schema["orders"].column_names == ["customer_id"] == workload_api._snapshot_schema(review)["orders"].column_names
