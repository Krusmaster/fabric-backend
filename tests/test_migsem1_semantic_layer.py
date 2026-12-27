"""MIGSEM1 (27 December 2026): the source's semantic layer as declared candidates. With KRUSGRAPH_MIGRATION_SEMANTIC=1 a
semantic-layer file in the migration export (an Ossie document, a Snowflake semantic view or a Databricks metric view)
is read; its keys and relationships become candidates with a rule of their own, counted by the same validate_plan call
as MIGKEYS1's declared_status; measures and dimensions are listed as text. Off, every answer is as before.

Synthetic files and rows written for this file (tests/fixtures/migsem1/, invented names), not customer data. Fabric is
SQLite in memory, as in tests/test_migkeys1_declared_status.py; nothing reaches Fabric, Snowflake or Databricks.

What is planted (the rows of test_migkeys1_declared_status.TABLES): CUSTOMERS and PRODUCTS unique; ORDERS has O2 twice
(duplicates); one ORDER_LINES row points at product P9 (orphans); every order line finds an order, but ORDERS is not
unique, so a many_to_one join onto it does not hold.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import pytest

from fabric_backend import migration_tools as mt
from fabric_backend.migrate import compare, declared, plan_migration, report as rep, semantic
from test_migkeys1_declared_status import SOURCES, _db, _landed_schema

FIX = Path(__file__).resolve().parent / "fixtures" / "migsem1"
OSSIE, DBX, SNOW = "sales.ossie.yaml", "lines.metric_view.yaml", "sales.semantic_view.yaml"


@pytest.fixture
def sem_on(monkeypatch):
    monkeypatch.setenv(semantic.ENV, "1")
    monkeypatch.delenv(declared.ENV, raising=False)


def _files(source: str, *names: str, keys: bool = False) -> dict:
    make, _, _ = SOURCES[source]
    exp = make()
    if not keys:                                     # only the tables and columns: the semantic layer declares the keys
        exp = {k: v for k, v in exp.items() if k in ("tables", "columns")}
    out = {f"{k}.json": json.dumps(v) for k, v in exp.items()}
    for n in names:
        out[n] = (FIX / n).read_text(encoding="utf-8")
    return out


def _counted(source: str, *names: str, keys: bool = False) -> dict:
    _, schema, names_of = SOURCES[source]
    con, execute = _db(names_of, True)
    try:
        out = plan_migration(_files(source, *names, keys=keys), source, schema, fabric_schema=_landed_schema(names_of),
                             fabric_execute=execute, fabric_dialect="sqlite")
    finally:
        con.close()
    return out["report"]["semantic_layer"]


def _keys(sl: dict) -> dict:
    return {(e["dataset"], e["declared"].split(" ")[0]): e for e in sl["keys"]}


def _links(sl: dict) -> dict:
    return {e["relationship"]: e for e in sl["links"]}


# ------------------------------------------------------------------ the three formats, counted ----------------------

@pytest.mark.parametrize("source", ["snowflake", "databricks"])
def test_ossie_0_1_1_from_snowflakes_export_holds_duplicates_and_orphans(sem_on, source):
    sl = _counted(source, OSSIE)
    assert sl["files"][0]["format"] == "ossie" and sl["files"][0]["version"] == "0.1.1" and sl["files"][0]["version_known"]
    k, ln = _keys(sl), _links(sl)
    assert k[("customers", "primary_key")]["declared_status"] == "holds"
    assert k[("orders", "primary_key")]["declared_status"] == "duplicates" and k[("orders", "primary_key")]["duplicates"] == 1
    assert ln["orders_to_customers"]["declared_status"] == "holds"
    assert ln["lines_to_products"]["declared_status"] == "orphans" and ln["lines_to_products"]["orphans"] == 1
    assert all(e["rule"] == "semantic layer, Ossie" for e in sl["keys"] + sl["links"])
    assert sl["counts"] == {"holds": 3, "duplicates": 2, "nulls": 0, "orphans": 1, "not_counted": 0}


@pytest.mark.parametrize("source", ["snowflake", "databricks"])
def test_a_many_to_one_join_that_does_not_hold_is_never_offered(sem_on, source):
    sl = _counted(source, DBX)
    ln = _links(sl)
    bad = ln["source->orders"]
    assert bad["cardinality"] == "ManyToOne" and bad["declared_cardinality"] == "many_to_one (the default)"
    assert bad["declared_status"] == "duplicates" and "ManyToOne does not hold" in bad["says"]
    assert ln["source->products"]["declared_status"] == "orphans"
    assert ln["source->depots"]["declared_status"] == "holds"
    offered = " ".join(sl["offered"]["links"]).lower()
    assert "depots" in offered and "orders" not in offered and "products" not in offered
    assert [k.lower() for k in sl["offered"]["keys"]] == ["products", "depots"]
    assert any("source->orders" in f and "Not offered" in f for f in sl["findings"])
    assert _keys(sl)[("orders", "implied")]["declared"] == "implied by the cardinality of source->orders"
    assert all(e["rule"] == "semantic layer, Databricks metric view" for e in sl["keys"] + sl["links"])


def test_snowflakes_own_yaml_counted_and_what_it_cannot_be_is_not_counted(sem_on):
    sl = _counted("snowflake", SNOW)
    k, ln = _keys(sl), _links(sl)
    assert k[("orders", "primary_key")]["declared_status"] == "duplicates"
    assert k[("products", "unique_keys")]["declared_status"] == "not_counted"
    assert "one key per table" in k[("products", "unique_keys")]["reason"]
    assert ln["lines_to_orders"]["declared_status"] == "duplicates"
    assert ln["lines_to_products"]["declared_status"] == "orphans"
    assert "ASOF join is not an equality join" in ln["orders_to_customers_asof"]["reason"]
    assert "SQL query, not a table" in ln["returns_to_orders"]["reason"]
    assert sl["offered"]["links"] == ["ORDERS(CUSTOMER_ID) -> CUSTOMERS"]


def test_measures_and_dimensions_are_listed_as_text_with_paths_and_no_dax(sem_on):
    sl = _counted("snowflake", DBX, OSSIE)
    d = sl["defines"]
    assert d["what"] == "what the semantic layer defines"
    by = {(m["file"], m["name"]): m for m in d["measures"]}
    assert by[(DBX, "Lines per order")]["expression"] == "COUNT(*)\n  / COUNT(DISTINCT order_id)"   # a | block, kept
    assert by[(OSSIE, "total_amount")] == {"file": OSSIE, "name": "total_amount", "dataset": None, "kind": "metric",
                                           "expression": "SUM(orders.amount)", "dialect": "SNOWFLAKE"}
    assert {x["name"] for x in d["dimensions"] if x["file"] == OSSIE} >= {"customer_name", "depot_code"}
    assert "translates no expression" in d["paths_note"] and len(d["paths"]) == 2
    assert all(x["source"].startswith("https://") and x["read"] for x in d["paths"])
    text = re.sub(r"https://[^\"]+", "", json.dumps(sl))          # the words, not the pages' addresses
    assert "DAX" not in json.dumps(d["measures"])                 # nothing translated
    for word in ("verified", "official", "compatible", "integrated with", "partner"):
        assert word not in text.lower(), word


def test_the_metadata_key_wins_and_the_same_declaration_is_counted_once(sem_on):
    sl = _counted("snowflake", OSSIE, keys=True)
    k = _keys(sl)
    assert k[("orders", "primary_key")]["also"] == "the same key is declared in Snowflake's metadata"
    assert k[("orders", "primary_key")]["declared_status"] == "duplicates"
    _, schema, names_of = SOURCES["snowflake"]
    files = _files("snowflake", keys=True)
    files["x.yaml"] = ("version: 0.3.0.dev0\nname: m\ndatasets:\n  - name: products\n    source: DEMO.SALES.PRODUCTS\n"
                       "    primary_key: [name]\n    fields:\n      - name: name\n        expression:\n          sql: name\n")
    sl = plan_migration(files, "snowflake", schema)["report"]["semantic_layer"]
    assert "Snowflake's metadata declares PRODUCTS (PRODUCT_ID)" in sl["keys"][0]["reason"]


# ------------------------------------------------------------------ what is not read --------------------------------

def test_a_broken_yaml_is_not_read_with_its_line_and_the_plan_goes_on(sem_on):
    sl = _counted("snowflake", "broken.ossie.yaml", OSSIE)
    f = {x["file"]: x for x in sl["files"]}
    assert f["broken.ossie.yaml"]["read"] is False and "line 4" in f["broken.ossie.yaml"]["why"]
    assert "anchors, aliases and tags" in f["broken.ossie.yaml"]["why"]
    assert f[OSSIE]["read"] is True and sl["counts"]["holds"] == 3


def test_an_unknown_version_is_listed_and_never_counted(sem_on):
    sl = _counted("snowflake", "unknown_version.ossie.yaml")
    f = sl["files"][0]
    assert f["read"] is True and f["version"] == "0.9.0" and f["version_known"] is False
    assert sl["keys"] and sl["links"]
    for e in sl["keys"] + sl["links"]:
        assert e["declared_status"] == "not_counted"
        assert "version 0.9.0 is not one the Ossie sources show (0.1.1, 0.2.0.dev0, 0.3.0.dev0)" in e["reason"]
    assert sl["offered"] == {"keys": [], "links": []}
    assert sl["defines"]["measures"][0]["name"] == "customer_count"


def test_a_file_that_is_too_large_is_not_opened(sem_on):
    big = "version: 0.3.0.dev0\nname: big\n# " + "x" * semantic.MAX_FILE_BYTES + "\n"
    files = _files("snowflake")
    files["big.yaml"] = big
    sl = plan_migration(files, "snowflake", "SALES")["report"]["semantic_layer"]
    assert sl["files"] == [{"file": "big.yaml", "bytes": len(big.encode()), "read": False,
                            "why": f"not read: {len(big.encode())} bytes, over {semantic.MAX_FILE_BYTES} bytes for one semantic file"}]
    assert sl["keys"] == [] and sl["links"] == []
    many = {f"f{i}.yaml": "version: 0.3.0.dev0\nname: m\ndatasets: []\n" for i in range(semantic.MAX_FILES + 1)}
    _, got = semantic.split(many)
    assert sum("refused" in g for g in got) == 1 and "more than 20" in got[-1]["refused"]


def test_recognised_by_name_or_content_and_csv_or_json_never(sem_on):
    rest, got = semantic.split({"tables.csv": "TABLE_NAME\nA\n", "x.json": "[]", "model": "# c\nversion: 1.1\nsource: a.b.c\n",
                                "notes.yml": "name: n\n", "plain": "TABLE_NAME,COLUMN_NAME\n"})
    assert sorted(g["name"] for g in got) == ["model", "notes.yml"]
    assert sorted(rest) == ["plain", "tables.csv", "x.json"]
    same = {"tables.csv": "x"}
    assert semantic.split(same)[0] is same                         # nothing semantic: the export object itself


def test_a_local_folder_reads_its_yaml_files(sem_on, tmp_path):
    for k, v in _files("snowflake").items():
        (tmp_path / k).write_text(v, encoding="utf-8")
    (tmp_path / OSSIE).write_text((FIX / OSSIE).read_text(encoding="utf-8"), encoding="utf-8")
    sl = plan_migration(tmp_path, "snowflake", "SALES")["report"]["semantic_layer"]
    assert sl["files"][0]["file"] == OSSIE and sl["counts"]["not_counted"] == 6
    assert all(e["reason"] == declared.NOT_LANDED for e in sl["keys"] + sl["links"])


def test_the_semantic_rule_never_reaches_review_arguments_or_undeclared(sem_on, monkeypatch):
    monkeypatch.setenv(declared.ENV, "1")
    _, schema, names_of = SOURCES["snowflake"]
    con, execute = _db(names_of, True)
    try:
        out = plan_migration(_files("snowflake", DBX), "snowflake", schema, fabric_schema=_landed_schema(names_of),
                             fabric_execute=execute, fabric_dialect="sqlite")
    finally:
        con.close()
    p = out["plan"]
    assert {r for _, r in p.keys.values()} & {"semantic layer, Databricks metric view"}
    assert not any(semantic.is_rule(u["rule"]) for u in out["report"]["declared_status"]["undeclared"])
    r = rep.build(out, _files("snowflake"), date="2026-12-27")
    assert r["review_arguments"] == {"keys": {}, "confirmed": []}


# ------------------------------------------------------------------ hosted and the report --------------------------

def test_hosted_migration_plan_reads_the_file_in_the_export_and_counts_nothing(sem_on):
    ans = mt.plan_answer(_files("databricks", DBX), "databricks", "sales")
    sl = ans["semantic_layer"]
    assert {e["declared_status"] for e in sl["keys"] + sl["links"]} == {"not_counted"}
    assert all(e["reason"] == declared.HOSTED_NOT_LANDED for e in sl["keys"] + sl["links"])
    assert not any(i["what"].endswith(DBX) for i in ans["ignored"])                       # taken out of the export


def test_hosted_migration_compare_counts_the_semantic_layer(sem_on):
    _, schema, names_of = SOURCES["snowflake"]
    files = _files("snowflake", OSSIE)
    fab = _landed_schema(names_of)
    dry = plan_migration(files, "snowflake", schema, fabric_schema=fab)
    scon, sex = _db(names_of, False)
    before = compare.run(sex, compare.counting_sql(dry["spec"], "sqlite", schema))
    scon.close()
    con, execute = _db(names_of, True)
    seen = []
    try:
        ans = mt.compare_answer(files, "snowflake", before, fab, lambda sql: seen.append(sql) or execute(sql), schema)
    finally:
        con.close()
    ln = _links(ans["semantic_layer"])
    assert ln["lines_to_products"]["declared_status"] == "orphans"
    assert ln["lines_to_orders"]["declared_status"] == "duplicates"
    assert all(sql.lstrip().upper().startswith(("SELECT", "WITH")) for sql in seen)


def test_the_migration_report_has_the_semantic_section(sem_on):
    _, schema, names_of = SOURCES["snowflake"]
    con, execute = _db(names_of, True)
    files = _files("snowflake", DBX)
    try:
        out = plan_migration(files, "snowflake", schema, fabric_schema=_landed_schema(names_of), fabric_execute=execute,
                             fabric_dialect="sqlite")
    finally:
        con.close()
    r = rep.build(out, {k: v for k, v in files.items() if k != DBX}, date="2026-12-27")
    keys = list(r)
    assert keys.index("semantic_layer") == keys.index("declared") + 1
    s = r["semantic_layer"]
    assert {x["status"] for x in s["links"]} == {"duplicates", "orphans", "holds"}
    md = rep.markdown(r)
    assert "## 4b. The semantic layer against what was counted" in md
    assert md.index("## 4b.") < md.index("## 5. Decisions")
    assert "| source->orders: source.order_id → orders.order_id (ManyToOne) | semantic layer, Databricks metric view | duplicates |" in md
    assert rep.dumps(r) == rep.dumps(rep.build(out, {k: v for k, v in files.items() if k != DBX}, date="2026-12-27"))


# ------------------------------------------------------------------ off ---------------------------------------------

def _digest(x) -> str:
    return hashlib.sha256(json.dumps(x, sort_keys=True, default=str).encode()).hexdigest()


@pytest.mark.parametrize("source", ["snowflake", "databricks"])
def test_off_is_byte_identical_to_main(monkeypatch, source):
    """The switch off: the same export with a semantic file in it answers exactly what main answers (sha256)."""
    monkeypatch.delenv(declared.ENV, raising=False)
    _, schema, _ = SOURCES[source]
    files = _files(source, OSSIE, DBX, keys=True)
    monkeypatch.delenv(semantic.ENV, raising=False)
    assert not semantic.on() and semantic.on({semantic.ENV: "1"}) and not semantic.on({semantic.ENV: "0"})
    off = mt.plan_answer(files, source, schema)
    off_rep = mt.plan_answer(files, source, schema, report={"date": "2026-12-27"})
    assert "semantic_layer" not in off and "semantic_layer" not in off_rep["report_json"]
    # main's answer: the same code path with the module's split never taking a file (what main does)
    monkeypatch.setattr(semantic, "split", lambda e: (_ for _ in ()).throw(AssertionError("split called while off")))
    again = mt.plan_answer(files, source, schema)
    assert _digest(off) == _digest(again)
    assert hashlib.sha256(off_rep["report"].encode()).hexdigest() == hashlib.sha256(
        mt.plan_answer(files, source, schema, report={"date": "2026-12-27"})["report"].encode()).hexdigest()
    # and without the semantic files at all, the plan part is the same as before (they are only ignored files there)
    plain = mt.plan_answer({k: v for k, v in files.items() if not k.endswith(".yaml")}, source, schema)
    assert {k: v for k, v in off.items() if k != "ignored"} == {k: v for k, v in plain.items() if k != "ignored"}
