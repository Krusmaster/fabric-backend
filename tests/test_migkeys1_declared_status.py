"""MIGKEYS1 (27 December 2026): declared, then counted. With KRUSGRAPH_MIGRATION_KEYS=1 every key and link a Snowflake or
Databricks export declares gets `declared_status` (holds / duplicates / nulls / orphans / not_counted) from
validate_plan's count of the landed rows, in plan_migration, migration_plan and migration_compare.

Synthetic exports and rows written for this file (invented names such as Alpha AB), not customer data. Fabric is SQLite
in memory, as in tests/test_mighost1_migration_tools.py; nothing reaches Fabric, Snowflake or Databricks.

What is planted, on both sources:
- CUSTOMERS(CUSTOMER_ID) and PRODUCTS(PRODUCT_ID) declared and unique: holds;
- ORDERS(ORDER_ID) declared, O2 twice: duplicates, 1;
- ORDER_LINES(PRODUCT_ID) -> PRODUCTS declared, one line points at P9: orphans, 1 of 3;
- ORDER_LINES(ORDER_ID) -> ORDERS declared, every line finds an order: holds, but ORDERS is not unique (no statement);
- RETURNS declared with a key and a link and not landed: not_counted;
- PRODUCTS(NAME) declared UNIQUE besides the primary key (Snowflake): not_counted, one key per table;
- DEPOTS has no declared key; Krusgraph's rules find DEPOT_ID and ORDER_LINES(DEPOT_ID) -> DEPOTS: undeclared.
"""
from __future__ import annotations

import json
import sqlite3

import pytest

from fabric_backend import key_constraints as kc
from fabric_backend import migration_tools as mt
from fabric_backend.migrate import compare, declared, plan_migration
from fabric_backend.platforms.local import _sqlite_execute
from fabric_backend.schema import Schema

TABLES = {
    "CUSTOMERS": (["CUSTOMER_ID", "NAME"], ["TEXT", "TEXT"], [("A1", "Alpha AB"), ("A2", "Beta AB"), ("A3", "Gamma AB")]),
    "ORDERS": (["ORDER_ID", "CUSTOMER_ID", "AMOUNT"], ["TEXT", "TEXT", "NUMBER"], [("O1", "A1", 10), ("O2", "A2", 20), ("O2", "A3", 30)]),
    "PRODUCTS": (["PRODUCT_ID", "NAME"], ["TEXT", "TEXT"], [("P1", "Pump"), ("P2", "Valve")]),
    "DEPOTS": (["DEPOT_ID", "NAME"], ["TEXT", "TEXT"], [("D1", "North"), ("D2", "South")]),
    "ORDER_LINES": (["ORDER_ID", "LINE_NO", "PRODUCT_ID", "DEPOT_ID", "QTY"], ["TEXT", "NUMBER", "TEXT", "TEXT", "NUMBER"],
                    [("O1", 1, "P1", "D1", 1), ("O1", 2, "P2", "D1", 2), ("O2", 1, "P9", "D2", 3)]),
    "RETURNS": (["RETURN_ID", "ORDER_ID"], ["TEXT", "TEXT"], [("R1", "O1")]),
}
PKS = {"CUSTOMERS": ["CUSTOMER_ID"], "ORDERS": ["ORDER_ID"], "PRODUCTS": ["PRODUCT_ID"], "ORDER_LINES": ["ORDER_ID", "LINE_NO"],
       "RETURNS": ["RETURN_ID"]}
FKS = [("FK_ORDERS_CUSTOMER", "ORDERS", "CUSTOMER_ID", "CUSTOMERS"), ("FK_LINES_ORDER", "ORDER_LINES", "ORDER_ID", "ORDERS"),
       ("FK_LINES_PRODUCT", "ORDER_LINES", "PRODUCT_ID", "PRODUCTS"), ("FK_RETURNS_ORDER", "RETURNS", "ORDER_ID", "ORDERS")]
NOT_LANDED = ("RETURNS",)


def _snowflake() -> dict:
    tables = [{"TABLE_CATALOG": "DEMO", "TABLE_SCHEMA": "SALES", "TABLE_NAME": t, "TABLE_TYPE": "BASE TABLE", "IS_TRANSIENT": "NO",
               "IS_ICEBERG": "NO", "IS_DYNAMIC": "NO", "ROW_COUNT": str(len(rows)), "COMMENT": ""} for t, (_, _, rows) in TABLES.items()]
    columns = [{"TABLE_CATALOG": "DEMO", "TABLE_SCHEMA": "SALES", "TABLE_NAME": t, "COLUMN_NAME": c, "ORDINAL_POSITION": str(i + 1),
                "DATA_TYPE": ty, "IS_NULLABLE": "YES", "COMMENT": ""} for t, (cols, types, _) in TABLES.items()
               for i, (c, ty) in enumerate(zip(cols, types))]
    pks = [{"database_name": "DEMO", "schema_name": "SALES", "table_name": t, "column_name": c, "key_sequence": str(i + 1),
            "constraint_name": f"PK_{t}"} for t, cols in PKS.items() for i, c in enumerate(cols)]
    uks = [{"database_name": "DEMO", "schema_name": "SALES", "table_name": "PRODUCTS", "column_name": "NAME", "key_sequence": "1",
            "constraint_name": "UQ_PRODUCTS_NAME"}]
    fks = [{"pk_database_name": "DEMO", "pk_schema_name": "SALES", "pk_table_name": ref, "pk_column_name": PKS[ref][0],
            "fk_database_name": "DEMO", "fk_schema_name": "SALES", "fk_table_name": t, "fk_column_name": c, "key_sequence": "1",
            "fk_name": name, "pk_name": f"PK_{ref}"} for name, t, c, ref in FKS]
    return {"tables": tables, "columns": columns, "primary_keys": pks, "unique_keys": uks, "imported_keys": fks}


def _databricks() -> dict:
    low = str.lower
    tables = [{"table_catalog": "demo", "table_schema": "sales", "table_name": low(t), "table_type": "MANAGED",
               "data_source_format": "DELTA", "comment": ""} for t in TABLES]
    columns = [{"table_catalog": "demo", "table_schema": "sales", "table_name": low(t), "column_name": low(c),
                "ordinal_position": str(i + 1), "data_type": "STRING" if ty == "TEXT" else "BIGINT",
                "full_data_type": "STRING" if ty == "TEXT" else "BIGINT", "is_nullable": "YES", "comment": ""}
               for t, (cols, types, _) in TABLES.items() for i, (c, ty) in enumerate(zip(cols, types))]
    cons = [{"table_schema": "sales", "table_name": low(t), "constraint_name": f"{low(t)}_pk", "constraint_type": "PRIMARY KEY",
             "column_name": low(c), "ordinal_position": str(i + 1), "ref_schema": "", "ref_table": "", "ref_column": ""}
            for t, cols in PKS.items() for i, c in enumerate(cols)]
    cons += [{"table_schema": "sales", "table_name": low(t), "constraint_name": low(name), "constraint_type": "FOREIGN KEY",
              "column_name": low(c), "ordinal_position": "1", "ref_schema": "sales", "ref_table": low(ref),
              "ref_column": low(PKS[ref][0])} for name, t, c, ref in FKS]
    return {"tables": tables, "columns": columns, "constraints": cons}


SOURCES = {"snowflake": (_snowflake, "SALES", str.upper), "databricks": (_databricks, "sales", str.lower)}


def _db(names, landed: bool):
    con = sqlite3.connect(":memory:", check_same_thread=False)
    schema = "SALES" if names is str.upper else "sales"
    con.execute(f"ATTACH DATABASE ':memory:' AS [{schema}]")
    for t, (cols, types, rows) in TABLES.items():
        if landed and t in NOT_LANDED:
            continue
        con.execute(f"CREATE TABLE [{schema}].[{names(t)}] ({', '.join(f'[{names(c)}] {ty}' for c, ty in zip(cols, types))})")
        con.executemany(f"INSERT INTO [{schema}].[{names(t)}] VALUES ({','.join('?' * len(cols))})", rows)
    return con, _sqlite_execute(con)


def _landed_schema(names) -> Schema:
    schema = "SALES" if names is str.upper else "sales"
    rows = [(schema, names(t), names(c), "varchar" if ty == "TEXT" else "bigint", i + 1) for t, (cols, types, _) in TABLES.items()
            if t not in NOT_LANDED for i, (c, ty) in enumerate(zip(cols, types))]
    return Schema.from_information_schema(rows, schema=schema)


@pytest.fixture
def keys_on(monkeypatch):
    monkeypatch.setenv(declared.ENV, "1")
    monkeypatch.delenv(kc.SWITCH, raising=False)


def _counted(source: str, before: bool = False, execute_wrap=None) -> dict:
    make, schema, names = SOURCES[source]
    fab = _landed_schema(names)
    con, execute = _db(names, True)
    kw = {}
    try:
        if before:
            dry = plan_migration(make(), source, schema, fabric_schema=fab)
            scon, sex = _db(names, False)
            kw["before"] = compare.run(sex, compare.counting_sql(dry["spec"], "sqlite", schema))
            scon.close()
        out = plan_migration(make(), source, schema, fabric_schema=fab, fabric_execute=execute_wrap(execute) if execute_wrap else execute,
                             fabric_dialect="sqlite", **kw)
    finally:
        con.close()
    return out["report"]["declared_status"]


def _by(ds: dict, kind: str) -> dict:
    if kind == "keys":
        return {(e["table"].upper(), e["declared"]): e for e in ds["keys"]}
    return {(e["source"].upper(), e["target"].upper()): e for e in ds["links"]}


@pytest.mark.parametrize("source", ["snowflake", "databricks"])
def test_each_declared_key_and_link_gets_its_status_from_fabrics_count(keys_on, source):
    ds = _counted(source)
    keys, links = _by(ds, "keys"), _by(ds, "links")
    assert keys[("CUSTOMERS", "PRIMARY KEY")]["declared_status"] == "holds"
    assert keys[("PRODUCTS", "PRIMARY KEY")]["declared_status"] == "holds"
    assert keys[("ORDER_LINES", "PRIMARY KEY")]["declared_status"] == "holds"
    o = keys[("ORDERS", "PRIMARY KEY")]
    assert o["declared_status"] == "duplicates" and o["duplicates"] == 1 and o["fabric_counted"] == {"rows": 3, "nulls": 0, "distinct": 2}
    r = keys[("RETURNS", "PRIMARY KEY")]
    assert r["declared_status"] == "not_counted" and "not in the Fabric schema" in r["reason"]
    p = links[("ORDER_LINES", "PRODUCTS")]
    assert p["declared_status"] == "orphans" and p["orphans"] == 1 and p["share"] == pytest.approx(1 / 3, abs=1e-4)
    lo = links[("ORDER_LINES", "ORDERS")]
    assert lo["declared_status"] == "holds" and "not unique" in lo["note"]
    assert links[("ORDERS", "CUSTOMERS")]["declared_status"] == "holds"
    rr = links[("RETURNS", "ORDERS")]
    assert rr["declared_status"] == "not_counted" and "RETURNS" in rr["reason"].upper()
    label = "Snowflake" if source == "snowflake" else "Databricks"
    for e in ds["keys"] + ds["links"]:
        assert e["declared_in"] == f"declared in {label}, not enforced"
        assert e["rule"] in ("K0", "R0") and e["plan_rule"] == f"{label} metadata"
        assert e["declared_status"] in declared.STATUSES
        assert e["declared_status"] != "not_counted" or e["reason"].startswith("not counted")
    if source == "snowflake":
        u = keys[("PRODUCTS", "UNIQUE")]
        assert u["declared_status"] == "not_counted" and "one key per table" in u["reason"]
    assert ds["counts"]["holds"] == 5 and ds["counts"]["duplicates"] == 1 and ds["counts"]["orphans"] == 1


@pytest.mark.parametrize("source", ["snowflake", "databricks"])
def test_only_what_holds_is_offered_and_the_rest_are_findings(keys_on, source):
    ds = _counted(source)
    offered = {t.upper() for t in ds["offered"]["keys"]}
    assert offered == {"CUSTOMERS", "PRODUCTS", "ORDER_LINES"}
    assert "ORDERS" not in offered and not any("PRODUCTS" in x.upper() and "ORDER_LINES" in x.upper() for x in ds["offered"]["links"])
    assert len(ds["offered"]["links"]) == 2
    assert len(ds["findings"]) == 2
    assert all("Not offered" in f and "Fabric counted" in f and "not enforced" in f for f in ds["findings"])


@pytest.mark.parametrize("source", ["snowflake", "databricks"])
def test_undeclared_candidates_stay_apart_and_are_labelled(keys_on, source):
    ds = _counted(source)
    und = ds["undeclared"]
    key = [u for u in und if u["kind"] == "key" and u["table"].upper() == "DEPOTS"]
    link = [u for u in und if u["kind"] == "link" and u["target"].upper() == "DEPOTS"]
    assert key and link
    for u in key + link:
        assert "declared_status" not in u and u["counted_status"] == "holds"
        assert u["rule"][0] in "KR" and u["rule"] not in ("K0", "R0") and "not declared in" in u["declared_in"]
    declared_tables = {e["table"].upper() for e in ds["keys"]}
    assert "DEPOTS" not in declared_tables and "ORDER_LINES" in declared_tables     # next to a declared one


def test_the_source_s_own_count_is_shown_next_to_fabric_s(keys_on):
    ds = _counted("snowflake", before=True)
    keys, links = _by(ds, "keys"), _by(ds, "links")
    assert keys[("ORDERS", "PRIMARY KEY")]["source_counted"] == {"rows": 3, "duplicates": 1, "nulls": 0}
    assert links[("ORDER_LINES", "PRODUCTS")]["source_counted"] == {"orphans": 1}
    assert any("the source's own count: 1 duplicate rows" in f for f in ds["findings"])


def test_a_count_that_failed_is_not_counted_with_the_reason(keys_on):
    def wrap(execute):
        def ex(sql):
            if "distinct_keys" in sql and "[PRODUCTS]" in sql:
                raise RuntimeError("synthetic failure")
            return execute(sql)
        return ex
    ds = _counted("snowflake", execute_wrap=wrap)
    p = _by(ds, "keys")[("PRODUCTS", "PRIMARY KEY")]
    assert p["declared_status"] == "not_counted" and p["reason"].startswith("not counted") and "PRODUCTS" not in ds["offered"]["keys"]


def test_a_key_with_nulls_is_its_own_finding():
    out = declared._key_status({"rows": 4, "nulls": 1, "distinct": 3})
    assert out["declared_status"] == "nulls" and out["nulls"] == 1
    assert declared._key_status({"rows": 0, "nulls": 0, "distinct": 0})["declared_status"] == "not_counted"
    assert declared._rel_status({"rows_with_value": 0, "orphans": 0})["declared_status"] == "not_counted"


@pytest.mark.parametrize("source", ["snowflake", "databricks"])
def test_fk1_statements_only_for_declared_keys_and_links_that_hold(keys_on, monkeypatch, source):
    monkeypatch.setenv(kc.SWITCH, "1")
    ds = _counted(source)
    ddl = ds["ddl"]
    assert ddl["drafted"] is True and "Krusgraph runs none" in ddl["runs"]
    pk = {s["table"].upper() for s in ddl["statements"] if s["kind"] == "primary_key"}
    fk = [(s["table"].upper(), s["sql"]) for s in ddl["statements"] if s["kind"] == "foreign_key"]
    assert pk == {"CUSTOMERS", "PRODUCTS", "ORDER_LINES"}
    assert [t for t, _ in fk] == ["ORDERS"] and all("NOT ENFORCED" in s["sql"] for s in ddl["statements"])
    assert "DEPOTS" not in ddl["script"].upper()
    keys, links = _by(ds, "keys"), _by(ds, "links")
    assert keys[("CUSTOMERS", "PRIMARY KEY")]["ddl"] and keys[("ORDERS", "PRIMARY KEY")]["ddl"] is None
    lo = links[("ORDER_LINES", "ORDERS")]
    assert lo["declared_status"] == "holds" and lo["ddl"] is None and "not unique" in lo["ddl_left_out"]
    assert links[("ORDER_LINES", "PRODUCTS")]["ddl"] is None


def test_without_fk1_no_statement_is_drafted(keys_on):
    ds = _counted("snowflake")
    assert ds["ddl"] == {"drafted": False, "why": f"{kc.SWITCH} is off: no statements are drafted"}
    assert all(e["ddl"] is None for e in ds["keys"] + ds["links"])


@pytest.mark.parametrize("source", ["snowflake", "databricks"])
def test_the_text_keeps_declared_and_counted_apart_and_never_says_verified(keys_on, monkeypatch, source):
    monkeypatch.setenv(kc.SWITCH, "1")
    ds = _counted(source, before=source == "snowflake")
    text = json.dumps(ds)
    assert "verified" not in text.lower() and "validated" not in text.lower()
    assert "declared" in ds["says"] and "Fabric counted" in ds["says"]
    for e in ds["keys"] + ds["links"]:
        if e["declared_status"] != "not_counted":
            assert e["says"].startswith("Fabric counted")


def test_without_a_fabric_side_everything_is_not_counted(keys_on):
    ds = plan_migration(_snowflake(), "snowflake", "SALES")["report"]["declared_status"]
    assert {e["declared_status"] for e in ds["keys"] + ds["links"]} == {"not_counted"}
    assert all(e["reason"] in (declared.NOT_LANDED,) or "one key per table" in e["reason"] for e in ds["keys"] + ds["links"])
    assert ds["offered"] == {"keys": [], "links": []} and ds["findings"] == []
    assert ds["undeclared"] and all("counted_status" not in u for u in ds["undeclared"])


@pytest.mark.parametrize("source", ["snowflake", "databricks"])
def test_hosted_migration_plan_says_not_counted_yet(keys_on, source):
    make, schema, _ = SOURCES[source]
    files = {f"{k}.json": json.dumps(v) for k, v in make().items()}
    ans = mt.plan_answer(files, source, schema)
    ds = ans["declared_status"]
    assert {e["declared_status"] for e in ds["keys"] + ds["links"]} == {"not_counted"}
    assert any(e["reason"] == declared.HOSTED_NOT_LANDED for e in ds["keys"])


@pytest.mark.parametrize("source", ["snowflake", "databricks"])
def test_hosted_migration_compare_counts_through_validate_plans_path(keys_on, source):
    make, schema, names = SOURCES[source]
    files = {f"{k}.json": json.dumps(v) for k, v in make().items()}
    fab = _landed_schema(names)
    dry = plan_migration(make(), source, schema, fabric_schema=fab)
    scon, sex = _db(names, False)
    before = compare.run(sex, compare.counting_sql(dry["spec"], "sqlite", schema))
    scon.close()
    con, execute = _db(names, True)
    seen = []

    def ex(sql):
        seen.append(sql)
        return execute(sql)
    try:
        ans = mt.compare_answer(files, source, before, fab, ex, schema)
    finally:
        con.close()
    ds = ans["declared_status"]
    assert _by(ds, "keys")[("ORDERS", "PRIMARY KEY")]["declared_status"] == "duplicates"
    assert _by(ds, "links")[("ORDER_LINES", "PRODUCTS")]["declared_status"] == "orphans"
    assert all(sql.lstrip().upper().startswith(("SELECT", "WITH")) for sql in seen)       # counts only, nothing written
    assert ans["fabric_checks"]["summary"]                                                 # the same validate_plan call


def test_off_no_declared_status_anywhere(monkeypatch):
    monkeypatch.delenv(declared.ENV, raising=False)
    assert not declared.on() and declared.on({declared.ENV: "1"}) and not declared.on({declared.ENV: "0"})
    make, schema, names = SOURCES["snowflake"]
    fab = _landed_schema(names)
    con, execute = _db(names, True)
    try:
        r = plan_migration(make(), "snowflake", schema, fabric_schema=fab, fabric_execute=execute, fabric_dialect="sqlite")["report"]
    finally:
        con.close()
    assert "declared_status" not in r
    files = {f"{k}.json": json.dumps(v) for k, v in make().items()}
    assert "declared_status" not in mt.plan_answer(files, "snowflake", schema)
