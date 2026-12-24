"""Round DESC1: data_dictionary(comments=true), a Fabric notebook draft that puts the dictionary's rule-based texts on the
lakehouse's tables and columns as comments (fabric_backend/descriptions.py).

The notebook's own code is run here against a stand-in `spark` that answers DESCRIBE TABLE EXTENDED from a dict and
records every statement: it changes nothing while WRITE is False, keeps every existing comment, quotes names and
texts, caps each text at 1 024 characters and reads no row. The hosted listing grows by the one parameter only, under
the read-only listing cap; the declared column texts reach create_data_agent's data source instructions."""
from __future__ import annotations

import json
import re

import pytest

from fabric_backend import agent_context, descriptions, notebook, sap_demo36, seed, server
from fabric_backend.infer import plan
from fabric_backend.schema import Column, Schema, Table


class Row(tuple):
    pass


class Spark:
    """DESCRIBE TABLE EXTENDED from {name: (table comment, {column: comment})}; every other statement is recorded."""

    def __init__(self, tables: dict):
        self.tables, self.ran, self.described = tables, [], []

    def sql(self, text):
        m = re.fullmatch(r"DESCRIBE TABLE EXTENDED (.+)", text)
        if m:
            name = m.group(1)
            self.described.append(name)
            if name not in self.tables:
                raise LookupError(name)
            comment, cols = self.tables[name]
            rows = [Row((c, "string", v)) for c, v in cols.items()]
            rows += [Row(("", "", "")), Row(("# Detailed Table Information", "", "")), Row(("Name", name, "")),
                     Row(("Comment", comment, "")) if comment is not None else Row(("Type", "MANAGED", ""))]
            return type("Df", (), {"collect": lambda self_: rows})()
        self.ran.append(text)
        return None


def _run(nb_text: str, spark: Spark, **params) -> dict:
    env = {"spark": spark, "print": lambda *a, **k: None}
    for kind, code in notebook.parse(nb_text):
        if kind == "parameters":
            exec(code, env)
            env.update(params)
        elif kind == "code":
            exec(code, env)
    return env


def _shop():
    return plan(seed.schema("shop"))


def _empty_tables(p, schema="shop") -> dict:
    return {f"`{schema}`.`{t.name}`": ("", {c: "" for c in t.column_names}) for t in p.schema}


def test_the_draft_is_deterministic_and_names_the_rule_behind_each_text():
    a, b = descriptions.notebook(_shop(), "shop_lh", "shop"), descriptions.notebook(_shop(), "shop_lh", "shop")
    assert a == b and a["notebook"].startswith(notebook.HEADER)
    assert a["counts"]["tables"] == 7 and not a["left_out_tables"]
    assert all(e["rules"] for e in a["descriptions"])
    by = {(e["table"], e["column"]): e for e in a["descriptions"]}
    assert by[("orders", "order_id")]["text"] == "Key of orders (rule K2)."
    assert by[("order_items", "line_no")]["text"] == "Part of the key order_id+line_no of order_items (rule K5)."
    assert by[("orders", None)]["text"].startswith("Key: order_id (rule K2). Role: fact")
    assert descriptions.SOURCE_NOTE in by[("orders", None)]["text"]


def test_write_false_changes_nothing_and_write_true_sets_every_empty_comment():
    p = _shop()
    d = descriptions.notebook(p, "shop_lh", "shop")
    spark = Spark(_empty_tables(p))
    env = _run(d["notebook"], spark)
    assert spark.ran == [] and env["counts"]["would set"] == len(d["descriptions"])
    spark = Spark(_empty_tables(p))
    env = _run(d["notebook"], spark, WRITE=True)
    assert len(spark.ran) == len(d["descriptions"]) == env["counts"]["set"]
    assert "ALTER TABLE `shop`.`orders` SET TBLPROPERTIES ('comment' = 'Key: order_id (rule K2)." in "\n".join(spark.ran)
    assert "ALTER TABLE `shop`.`orders` ALTER COLUMN `order_id` COMMENT 'Key of orders (rule K2).'" in spark.ran
    assert set(spark.described) == set(_empty_tables(p))          # one DESCRIBE per table, not one per column


def test_an_existing_comment_is_never_overwritten():
    p = _shop()
    d = descriptions.notebook(p, "shop_lh", "shop")
    tables = _empty_tables(p)
    tables["`shop`.`orders`"] = ("Owned by the order team", {c: ("" if c != "order_id" else "the order number")
                                                            for c in p.schema["orders"].column_names})
    spark = Spark(tables)
    env = _run(d["notebook"], spark, WRITE=True)
    assert not any(s.startswith("ALTER TABLE `shop`.`orders` SET") for s in spark.ran)
    assert not any("COMMENT" in s and "`order_id` COMMENT" in s and "`orders`" in s for s in spark.ran)
    assert env["counts"]["kept (already has a comment)"] == 2
    # a second run over what the first one set keeps everything: the notebook is idempotent
    done = {n: ("x", {c: "x" for c in cols}) for n, (_, cols) in tables.items()}
    spark2 = Spark(done)
    env2 = _run(d["notebook"], spark2, WRITE=True)
    assert spark2.ran == [] and env2["counts"]["set"] == 0


def test_a_missing_table_or_column_is_skipped_not_created():
    p = _shop()
    d = descriptions.notebook(p, "shop_lh", "shop")
    tables = _empty_tables(p)
    del tables["`shop`.`audit_log`"]
    tables["`shop`.`orders`"] = ("", {})
    spark = Spark(tables)
    env = _run(d["notebook"], spark, WRITE=True)
    assert not any("`audit_log`" in s or "`orders` ALTER COLUMN" in s for s in spark.ran)
    assert env["counts"]["not found"] >= 2


def test_use_schema_false_names_the_table_alone():
    p = _shop()
    d = descriptions.notebook(p, "shop_lh", "shop")
    spark = Spark({f"`{t.name}`": ("", {c: "" for c in t.column_names}) for t in p.schema})
    _run(d["notebook"], spark, WRITE=True, USE_SCHEMA=False)
    assert spark.ran and all(s.startswith("ALTER TABLE `") and "`shop`." not in s for s in spark.ran)


def test_every_text_is_capped_at_1024_characters():
    assert descriptions.MAX_CHARS == 1024
    long = descriptions.clean("word " * 400)
    assert len(long) == 1024 and long.endswith(descriptions.ELLIPSIS)
    assert descriptions.clean("short\ntext\t here") == "short text here"
    s = Schema(schema="dbo")
    many = [f"t{i:03d}_with_a_rather_long_table_name" for i in range(60)]
    s.tables["hub"] = Table("hub", [Column("hub_id", "int")], schema="dbo")
    for n in many:
        s.tables[n] = Table(n, [Column(f"{n}_id", "int"), Column("hub_id", "int")], schema="dbo")
    d = descriptions.notebook(plan(s), "lh", "dbo")
    hub = next(e for e in d["descriptions"] if e["table"] == "hub" and e["column"] is None)
    assert len(hub["text"]) == 1024 and hub["text"].endswith(descriptions.ELLIPSIS) and d["counts"]["cut_to_max_chars"] >= 1
    spark = Spark({f"`dbo`.`{t.name}`": ("", {c: "" for c in t.column_names}) for t in plan(s).schema})
    _run(d["notebook"], spark, WRITE=True)
    hub_sql = next(x for x in spark.ran if x.startswith("ALTER TABLE `dbo`.`hub` SET"))
    assert len(re.search(r"= '(.*)'\)$", hub_sql).group(1)) == 1024


def test_names_and_texts_with_quotes_backticks_and_newlines_are_escaped():
    s = Schema(schema="o'k")
    s.tables["we`ird"] = Table("we`ird", [Column("we`ird_id", "int"), Column("it's", "varchar")], schema="o'k")
    s.tables["kid"] = Table("kid", [Column("kid_id", "int"), Column("we`ird_id", "int")], schema="o'k")
    p = plan(s)
    d = descriptions.notebook(p, "lh", "o'k")
    compile(d["notebook"], "notebook-content.py", "exec")         # the generated Python is valid
    spark = Spark({"`o'k`.`we``ird`": ("", {c: "" for c in p.schema["we`ird"].column_names}),
                   "`o'k`.`kid`": ("", {c: "" for c in p.schema["kid"].column_names})})
    env = _run(d["notebook"], spark, WRITE=True)
    assert "ALTER TABLE `o'k`.`we``ird` ALTER COLUMN `we``ird_id` COMMENT 'Key of we`ird (rule K2).'" in spark.ran
    assert env["lit"]("a 'quoted'\nline \\ end") == "'a \\'quoted\\' line \\\\ end'"
    assert env["q"]("a`b", None, "c") == "`a``b`.`c`"


def test_no_row_values_reach_the_notebook_and_personal_columns_get_a_neutral_text():
    p = _shop()
    d = descriptions.notebook(p, "shop_lh", "shop")
    by = {(e["table"], e["column"]): e for e in d["descriptions"]}
    assert by[("customers", "name")]["text"] == "Looks like personal data by name: a person's name (rule P1)."
    assert by[("customers", "name")]["personal"] == "P1" and d["counts"]["personal_data_columns"] >= 2
    code = "\n".join(c for k, c in notebook.parse(d["notebook"]) if k == "code")
    assert not re.search(r"\bSELECT\b|spark\.table|spark\.read|\.show\(|\bFROM\b", code)
    values = {v for rows in seed.rows().values() for r in rows for v in r if isinstance(v, str) and len(v) > 3}
    assert values and not any(repr(v) in d["notebook"] or v in json.dumps(d["descriptions"]) for v in values)


def test_declared_texts_are_used_but_never_for_personal_columns():
    s, ex = sap_demo36.rules_sqlite()
    p = plan(s, declared=ex)
    d = descriptions.notebook(p, "lh", "sap")
    declared = [e for e in d["descriptions"] if "declared" in e["rules"]]
    assert declared and not any(e["personal"] for e in declared)
    lines = descriptions.declared(p)
    assert lines and all(line.startswith("- ") for line in lines)
    personal = {("sap_t001", "BUKRS"): {"rule": "P1", "what": "a person's name"}}
    assert any(line.startswith("- sap_t001.BUKRS:") for line in lines)
    assert not any(line.startswith("- sap_t001.BUKRS:") for line in descriptions.declared(p, personal))


def test_the_data_agent_gets_the_declared_column_texts_and_nothing_changes_without_them():
    s, ex = sap_demo36.rules_sqlite()
    p = plan(s, declared=ex)
    ds = agent_context.build(p, "lh", "sap")["datasource_instructions"]
    assert "## Column descriptions (declared)" in ds and descriptions.declared(p)[0] in ds
    shop = agent_context.build(_shop(), "shop_lh", "shop")["datasource_instructions"]
    assert "Column descriptions" not in shop


@pytest.fixture
def remote(monkeypatch):
    monkeypatch.setattr(server, "_headers", lambda ctx: {"Authorization": "Bearer test-only"})
    monkeypatch.setattr(server, "_workspace_id", lambda workspace, headers: workspace)
    monkeypatch.setattr(server.auth, "sql", lambda ctx: "sql-token")
    monkeypatch.setattr(server, "_resolve_source", lambda ws, src, headers: {"type": "Lakehouse", "id": "lh-1", "displayName": src,
                                                                             "sql_host": "x.datawarehouse.fabric.microsoft.com", "sql_db": src})
    monkeypatch.setattr(server, "_execute_factory", lambda item, tok: (lambda sql: []))
    monkeypatch.setattr(Schema, "from_sql", classmethod(lambda cls, execute, schema_name="dbo", with_keys=True, **k: seed.schema("shop")))


def test_the_hosted_tool_answers_the_notebook_with_comments_true_and_markdown_without(remote):
    md = json.loads(server.data_dictionary("ws", "shop_lh", schema="shop"))
    assert "markdown" in md and "notebook" not in md
    out = json.loads(server.data_dictionary("ws", "shop_lh", schema="shop", comments=True))
    assert out["notebook"].startswith(notebook.HEADER) and out["path"].endswith("notebook-content.py")
    assert out["counts"]["tables"] == 7 and "never overwrites" in out["summary"] and "DESCRIPTIONS.md" in out["next"]
    one = json.loads(server.data_dictionary("ws", "shop_lh", schema="shop", comments=True, tables=["orders"]))
    assert {e["table"] for e in one["descriptions"]} == {"orders"}
    assert out == json.loads(server.data_dictionary("ws", "shop_lh", schema="shop", comments=True))
