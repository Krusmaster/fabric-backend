"""DBEXP1 (27 December 2026): a SQL Server or PostgreSQL database outside a data platform, read from the metadata export
the customer runs, behind KRUSGRAPH_DB_EXPORT (off by default).

The export files are synthetic (tests/fixtures/dbexp1/, invented names for an invented Alpha AB). No SQL is run against
any database: the two export scripts are parsed with sqlglot and checked to read catalog views only; the counting
query the plan writes is run on empty SQLite tables of the same shape.

- off: plan_migration, migration_plan's source check, the CLI and the hosted listing are as before (sha256 of the
  Snowflake and Databricks answers and of the tools listing, switch off and on, in fresh processes);
- the reader: tables, columns, declared PRIMARY KEY / UNIQUE / unique index / FOREIGN KEY with their status
  (disabled, not trusted, NOT VALID, filtered or partial), estimated rows; a parse error or a field the script does not
  write is refused with the reason;
- the plan: a missing primary key, a foreign key to a column with no key, the I4 / I5 landing per table, declared and
  inferred side by side, the counting query in the engine's spelling; the hosted migration_plan with both switches.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
import sqlglot
from sqlglot import exp

from fabric_backend import migration_tools as mt
from fabric_backend.migrate import dbexport as dbx
from fabric_backend.migrate import plan_migration

ROOT = Path(__file__).resolve().parent.parent
FIX = ROOT / "tests" / "fixtures" / "dbexp1"
SQLSERVER, POSTGRES = FIX / "sqlserver.json", FIX / "postgres.json"


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv(dbx.ENV, "1")


def _doc(path=SQLSERVER) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _by(entries, **kw):
    hits = [e for e in entries if all(e.get(k) == v for k, v in kw.items())]
    assert len(hits) == 1, (kw, hits)
    return hits[0]


# ------------------------------------------------------------------ off ---------------------------------------------

def test_off_by_default_and_nothing_takes_an_engine(monkeypatch):
    monkeypatch.delenv(dbx.ENV, raising=False)
    assert not dbx.on() and dbx.on({dbx.ENV: "1"}) and not dbx.on({dbx.ENV: "0"})
    assert dbx.sources() == ("snowflake", "databricks")
    with pytest.raises(ValueError, match=r"^source must be one of snowflake, databricks, not 'sqlserver'$"):
        plan_migration(SQLSERVER, "sqlserver")
    with pytest.raises(Exception, match=r"^source_system: snowflake or databricks, not 'postgres'$"):
        mt.check_source("postgres")


_SHA_RUN = r"""
import hashlib, json, sys
from pathlib import Path
from fabric_backend import migration_tools as mt
from fabric_backend.migrate import plan_migration
FIX = Path("tests/fixtures/mg1")
def sha(x):
    return hashlib.sha256(json.dumps(x, sort_keys=True, default=str, ensure_ascii=False).encode("utf-8")).hexdigest()
files = lambda n: {f.name: f.read_text(encoding="utf-8") for f in sorted((FIX / n).iterdir())}
out = {}
for src, schema in (("snowflake", "SALES"), ("databricks", None)):
    out[src + " plan_migration"] = sha(plan_migration(FIX / src, src, schema)["report"])
    out[src + " migration_plan"] = sha(mt.plan_answer(files(src), src, schema))
    out[src + " migration_plan full"] = sha(mt.plan_answer(files(src), src, schema, detail="full"))
    out[src + " migration report"] = sha(mt.plan_answer(files(src), src, schema, report={"date": "2026-12-27"}))
try:
    mt.check_source("oracle")
except Exception as e:
    out["bad source"] = str(e)
print(json.dumps(out))
"""

_LIST_RUN = r"""
import asyncio, hashlib, inspect, json
from fabric_backend import server
def dump(tools):
    return [t.model_dump(by_alias=True, exclude_none=True, mode="json") for t in tools]
default, every = dump(asyncio.run(server.mcp.list_tools())), dump(asyncio.run(server._list_every_tool()))
ro = [dict(t, description=inspect.cleandoc(t.get("description", ""))) for t in default if (t.get("annotations") or {}).get("readOnlyHint")]
sha = lambda x: hashlib.sha256(json.dumps(x, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
mp = [t for t in every if t["name"] == "migration_plan"]
print(json.dumps({"default": sha({"tools": default, "instructions": server.mcp.instructions}), "every": sha(every),
                  "every_size": len(json.dumps(every, sort_keys=True, ensure_ascii=False)),
                  "ro_size": len(json.dumps({"tools": ro}, separators=(",", ":"), ensure_ascii=False)),
                  "names": sorted(t["name"] for t in every),
                  "source_system": mp[0]["inputSchema"]["properties"]["source_system"] if mp else None}))
"""


def _run(code: str, **switches) -> dict:
    env = {k: v for k, v in os.environ.items() if not k.startswith("KRUSGRAPH_")}
    env.update({"PYTHONPATH": str(ROOT), **switches})
    run = subprocess.run([sys.executable, "-c", code], env=env, cwd=ROOT, capture_output=True, text=True, check=True, timeout=600)
    return json.loads(run.stdout.strip().splitlines()[-1])


def test_off_and_on_the_snowflake_and_databricks_answers_are_byte_identical():
    """sha256 of every MG1 answer, in a fresh process with the switch off and with it on (KRUSGRAPH_MIGRATION_KEYS and
    KRUSGRAPH_MIGRATION_TOOLS on in both, so the declared status and the report are in it): equal."""
    base = {"KRUSGRAPH_MIGRATION_TOOLS": "1", "KRUSGRAPH_MIGRATION_KEYS": "1"}
    off, on_ = _run(_SHA_RUN, **base), _run(_SHA_RUN, **base, KRUSGRAPH_DB_EXPORT="1")
    assert set(off) == set(on_) and len(off) == 9
    assert {k: v for k, v in off.items() if k != "bad source"} == {k: v for k, v in on_.items() if k != "bad source"}
    assert off["bad source"] == "source_system: snowflake or databricks, not 'oracle'"
    assert on_["bad source"] == "source_system: snowflake, databricks, sqlserver or postgres, not 'oracle'"


def test_the_tools_listing_is_unchanged():
    """No new tool. With the default switches the listing (tools and instructions) has the same sha256 with
    KRUSGRAPH_DB_EXPORT on; with KRUSGRAPH_MIGRATION_TOOLS on, the only change is migration_plan's and
    migration_compare's source_system, which names the two engines too."""
    assert _run(_LIST_RUN) == _run(_LIST_RUN, KRUSGRAPH_DB_EXPORT="1")            # the fewer-doors listing (SM4)
    adv = {"KRUSGRAPH_ADVANCED_TOOLS": "1"}                                          # the listing the 86 250 cap measures
    off, on_ = _run(_LIST_RUN, **adv), _run(_LIST_RUN, **adv, KRUSGRAPH_DB_EXPORT="1")
    assert off == on_ and off["source_system"] is None and off["ro_size"] <= 86_250
    mig = _run(_LIST_RUN, **adv, KRUSGRAPH_MIGRATION_TOOLS="1")
    both = _run(_LIST_RUN, **adv, KRUSGRAPH_MIGRATION_TOOLS="1", KRUSGRAPH_DB_EXPORT="1")
    assert mig["names"] == both["names"] == sorted(off["names"] + ["migration_compare", "migration_plan"])
    assert both["ro_size"] - mig["ro_size"] == 2 * len(',"sqlserver","postgres"')
    assert mig["source_system"]["enum"] == ["snowflake", "databricks"]
    assert both["source_system"]["enum"] == ["snowflake", "databricks", "sqlserver", "postgres"]
    assert both["every_size"] - mig["every_size"] == 2 * len(', "sqlserver", "postgres"')


def test_the_cli_takes_an_engine_only_when_on(tmp_path):
    env = {k: v for k, v in os.environ.items() if not k.startswith("KRUSGRAPH_")} | {"PYTHONPATH": str(ROOT)}
    cmd = [sys.executable, "-m", "fabric_backend.cli", "migrate", str(SQLSERVER), "--source", "sqlserver", "--json", str(tmp_path / "p.json")]
    off = subprocess.run(cmd, env=env, cwd=ROOT, capture_output=True, text=True, check=False)
    assert off.returncode == 2 and "invalid choice: 'sqlserver'" in off.stderr
    on_ = subprocess.run(cmd, env=env | {dbx.ENV: "1"}, cwd=ROOT, capture_output=True, text=True, check=True)
    assert on_.stdout.startswith("SQL Server schema sales: 7 table(s), 1 view(s)")
    assert json.loads((tmp_path / "p.json").read_text())["source_status"]["engine"] == "SQL Server"
    sql = subprocess.run([sys.executable, "-m", "fabric_backend.cli", "db-export-sql", "postgres"], env=env | {dbx.ENV: "1"},
                         cwd=ROOT, capture_output=True, text=True, check=True)
    assert sql.stdout == dbx.POSTGRES_SQL


# ------------------------------------------------------------------ the scripts -------------------------------------

@pytest.mark.parametrize("engine,dialect,kinds", [("sqlserver", "tsql", ["Set", "Declare", "Declare", "Select"]),
                                                  ("postgres", "postgres", ["Select"])])
def test_the_scripts_parse_and_read_catalog_views_only(engine, dialect, kinds):
    """Not run against a database: parsed as the engine's SQL (sqlglot), each statement a SET, DECLARE or SELECT, every
    table it names one of READS (or its own CTEs), nothing that writes, and no count that reads the rows."""
    text = dbx.script(engine)
    statements = [s for s in sqlglot.parse(text, read=dialect) if s is not None]
    assert [type(s).__name__ for s in statements] == kinds
    ctes = {c.alias for s in statements for c in s.find_all(exp.CTE)}
    named = {".".join(p for p in (t.db, t.name) if p) for s in statements for t in s.find_all(exp.Table)}
    assert named - ctes == set(dbx.READS[engine])
    for s in statements:
        assert not list(s.find_all(exp.Insert, exp.Update, exp.Delete, exp.Create, exp.Drop, exp.Alter, exp.Merge, exp.Command))
    code = "\n".join(line.split("--")[0] for line in text.splitlines())
    assert "COUNT(" not in code.upper() and "EXEC" not in code.upper() and "INTO" not in code.upper()
    assert "format', 'krusgraph-db-export'" in text or "'krusgraph-db-export' AS [format]" in text


def test_the_doc_shows_each_script_as_it_is():
    doc = (ROOT / "docs" / "DB-EXPORT.md").read_text(encoding="utf-8")
    for engine in dbx.ENGINES:
        assert dbx.script(engine) in doc, engine
        assert dbx.FILE_NAMES[engine] in doc
    assert "KRUSGRAPH_DB_EXPORT" in doc and "Not yet tried live" in (ROOT / "docs" / "LIVE-TEST.md").read_text(encoding="utf-8")


# ------------------------------------------------------------------ the reader --------------------------------------

def test_sqlserver_export_is_read_with_each_constraints_status(on):
    m = dbx.read(SQLSERVER, "sqlserver")
    assert (m.schema, m.database, m.server_version, m.server_edition) == ("sales", "alpha_erp", 16, 3)
    assert m.table("Orders").row_count == 54000 and m.table("vOpenOrders").kind == "view"
    assert m.table("CustomersHistory").flags == ["temporal history"]
    assert [c.data_type for c in m.table("Payments").columns] == ["INT", "INT", "DECIMAL(18,2)", "DATETIMEOFFSET(7)"]
    assert m.table("Orders").columns[-1].data_type == "NVARCHAR(MAX)" and m.computed == {"OrderLines": ["LineTotal"]}
    assert m.table("OrderLines").primary_key == ["OrderId", "LineNo"] and m.table("Payments").primary_key == []
    assert m.table("Products").uniques == [["ProductCode"]] and m.table("Warehouses").uniques == []
    states = {(c["table"], c["constraint"]): c["state"] for c in m.constraints}
    assert states[("Payments", "FK_Payments_Orders")] == "disabled"
    assert states[("OrderLines", "FK_OrderLines_Orders")] == "not trusted"
    assert states[("Orders", "FK_Orders_Customers")] == "enforced"
    assert states[("Warehouses", "UX_Warehouses_Code")] == "filtered"
    assert any("UX_Warehouses_Code" in x["what"] and "filtered" in x["why"] for x in m.ignored)


def test_postgres_export_is_read_with_not_valid_and_partial_indexes(on):
    m = dbx.read(POSTGRES, "postgres")
    assert (m.schema, m.server_version) == ("public", 160004)
    assert m.table("tags").row_count is None and m.table("events").row_count == 250000
    assert m.table("events").flags == ["partitioned"] and m.table("mv_daily").kind == "materialized view"
    assert [c.data_type for c in m.table("products").columns] == ["BIGINT", "TEXT", "NUMERIC", "TEXT[]"]
    assert m.table("customers").columns[2].data_type == "CHARACTER(2)" and m.table("customers").columns[2].nullable is True
    states = {(c["table"], c["constraint"]): c for c in m.constraints}
    assert states[("orders", "orders_customer_id_fkey")]["state"] == "NOT VALID"
    assert states[("order_lines", "order_lines_order_id_fkey")]["state"] == "enforced"
    assert states[("products", "products_code_active_key")]["state"] == "filtered"
    assert "partial unique index" in states[("products", "products_code_active_key")]["says"]
    assert m.table("tags").uniques == [["label"]] and m.computed == {"order_lines": ["amount_with_vat"]}


def test_round_b2s_csv_export_is_read_too(on):
    from fabric_backend import connect_export as ce
    rows = [{"kind": "column", "table_schema": "dbo", "table_name": "Alpha", "column_name": "AlphaId", "data_type": "int", "ordinal_position": 1},
            {"kind": "column", "table_schema": "dbo", "table_name": "Beta", "column_name": "BetaId", "data_type": "int", "ordinal_position": 1},
            {"kind": "column", "table_schema": "dbo", "table_name": "Beta", "column_name": "AlphaId", "data_type": "int", "ordinal_position": 2},
            {"kind": "key", "table_schema": "dbo", "table_name": "Alpha", "column_name": "AlphaId", "ordinal_position": 1,
             "constraint_type": "PRIMARY KEY", "constraint_name": "PK_Alpha"},
            {"kind": "key", "table_schema": "dbo", "table_name": "Beta", "column_name": "AlphaId", "ordinal_position": 1,
             "constraint_type": "FOREIGN KEY", "constraint_name": "FK_Beta_Alpha", "ref_schema": "dbo", "ref_table": "Alpha",
             "ref_column": "AlphaId"}]
    m = dbx.read(ce.to_csv(rows), "sqlserver")
    assert m.table("Alpha").primary_key == ["AlphaId"] and m.table("Beta").foreign_keys[0]["ref_table"] == "Alpha"
    assert m.table("Alpha").row_count is None and any("round B2" in f for f in m.findings)
    assert {c["state"] for c in m.constraints} == {"enforced", "status not exported"}
    with pytest.raises(dbx.ExportError, match="not a Krusgraph database export"):
        dbx.read(ce.to_csv(rows), "postgres")


def _with(**changes) -> str:
    d = _doc()
    for k, v in changes.items():
        if v is None:
            d.pop(k)
        else:
            d[k] = v
    return json.dumps(d)


def _row_with(kind: str, i: int, **fields) -> str:
    d = _doc()
    d[kind][i] = {**d[kind][i], **fields}
    return json.dumps(d)


@pytest.mark.parametrize("text,why", [
    ("", "the file is empty"),
    ('{"format": "krusgraph-db-export", "version": 1,', "not valid JSON .* at line 1"),
    ("[1, 2]", "the export is one JSON object"),
    ('{"tables": []}', "not a Krusgraph database export"),
    (_with(version=2), "export version 2; this reader reads version 1"),
    (_with(engine="postgres"), "is a 'postgres' export, not sqlserver"),
    (_with(rows=[{"OrderId": 1}]), r"entries the script does not write: \['rows'\]"),
    (_with(tables=[]), "no tables"),
    (_with(tables="Orders"), "tables must be a list of objects"),
    (_row_with("columns", 0, value="Alpha AB"), r"columns row 1 has field\(s\) the script does not write: \['value'\]"),
    (_row_with("tables", 0, row_count="many"), "row_count: 'many' is not a number"),
    (_row_with("tables", 0, table_type="SYNONYM"), "table_type 'SYNONYM'"),
    (_row_with("constraints", 0, constraint_type="CHECK"), "constraint_type 'CHECK'"),
    (_row_with("constraints", 0, is_enabled="perhaps"), "is_enabled: 'perhaps' is not true or false"),
    (_row_with("tables", 0, table_schema="staging"), r"holds 2 schemas \(sales, staging\); say which one"),
])
def test_a_file_that_is_not_an_export_is_refused_with_the_reason(on, text, why):
    with pytest.raises(dbx.ExportError, match=why):
        dbx.read({"krusgraph-export.json": text}, "sqlserver")


def test_schema_choice_and_limits(on, tmp_path, monkeypatch):
    text = _row_with("tables", 0, table_schema="staging")
    m = dbx.read(text, "sqlserver", "SALES")
    assert m.schema == "sales" and m.other_schemas == 1 and m.table("Customers") is None
    assert any(x["what"].startswith("column Customers.") for x in m.ignored)
    with pytest.raises(dbx.ExportError, match="schema 'hr' is not in the export"):
        dbx.read(SQLSERVER, "sqlserver", "hr")
    with pytest.raises(ValueError, match="engine must be one of sqlserver, postgres"):
        dbx.read(SQLSERVER, "oracle")
    monkeypatch.setattr(mt, "MAX_EXPORT_BYTES", 1000)            # the migration tools' limit, refused unread
    with pytest.raises(dbx.ExportError, match="over 1000 bytes"):
        dbx.read(SQLSERVER, "sqlserver")
    with pytest.raises(dbx.ExportError, match="over 1000 bytes"):
        dbx.read({"x.json": SQLSERVER.read_text()}, "sqlserver")
    with pytest.raises(dbx.ExportError, match="no such file"):
        dbx.read(tmp_path / "missing.json", "sqlserver")


# ------------------------------------------------------------------ the plan ----------------------------------------

@pytest.fixture
def sqlserver_plan(on):
    return plan_migration(SQLSERVER, "sqlserver")


def test_landing_by_i4_and_i5_from_the_pages(sqlserver_plan):
    r = sqlserver_plan["report"]
    land = {o["object"]: o["landing"] for o in r["objects"]}
    assert land["Customers"]["how"] == "Mirroring (I4; SQL Server)" and land["Customers"]["rule"] == "I4"
    assert land["Payments"]["how"].startswith("Copy job (I5") and "no primary key (SQL Server 2016-2022)" in land["Payments"]["mirroring"]
    assert "temporal history table" in land["CustomersHistory"]["mirroring"]
    assert land["vOpenOrders"]["how"].startswith("rebuild as a Fabric view (manual")
    assert all(x["source"].startswith("https://learn.microsoft.com/") and x["read"] == "2026-12-27" for x in land.values())
    found = {(o["object"], c["column"]): c["finding"] for o in r["objects"] for c in o["column_findings"]}
    assert "computed column" in found[("OrderLines", "LineTotal")] and "XML" in found[("Products", "Spec")]
    assert "seventh is trimmed and the offset is lost" in found[("Payments", "PaidAt")]
    assert "truncated to 1 MB" in found[("Orders", "Notes")]
    assert r["landing_counts"] == {"Mirroring": 5, "Copy job": 2, "rebuild as a Fabric view": 1}
    assert set(r["docs"]) >= {"mirror_sqlserver", "mirror_sqlserver_limits", "copy_job_db", "sys_foreign_keys", "decision_guide"}
    assert "mirror_snowflake" not in r["docs"] and r["not_done"] == dbx.NOT_DONE


def test_declared_and_inferred_side_by_side_with_the_engines_status(sqlserver_plan):
    r, p = sqlserver_plan["report"], sqlserver_plan["plan"]
    ds = r["declared_status"]                         # on with KRUSGRAPH_DB_EXPORT, whether or not KRUSGRAPH_MIGRATION_KEYS is
    assert ds["says"].startswith("SQL Server declared 6 keys and 5 links; it enforces 9 of them (enabled and trusted), 2 not")
    disabled = _by(ds["links"], source="Payments", target="Orders")
    assert disabled["source_state"] == "disabled" and "is_disabled" in disabled["declared_in"]
    untrusted = _by(ds["links"], source="OrderLines", target="Orders")
    assert untrusted["source_state"] == "not trusted" and "is_not_trusted" in untrusted["declared_in"]
    assert all(e["declared_status"] == "not_counted" for e in ds["keys"] + ds["links"])     # nothing counted without Fabric
    # a declared foreign key to a column that is no key: not a link, with the reason and a finding
    wh = _by(ds["links"], source="OrderLines", target="Warehouses")
    assert "it references Code, not Warehouses's declared key (WarehouseId)" in wh["reason"]
    assert any("Warehouses(Code): the export shows no enforced PRIMARY KEY or UNIQUE" in f for f in r["source_status"]["findings"])
    # a table with no primary key: Krusgraph's own rule proposes one, listed apart as not declared
    assert _by(ds["undeclared"], table="Payments")["rule"] == "K2"
    assert p.keys["Payments"] == (["PaymentId"], "K2") and p.keys["Orders"] == (["OrderId"], "SQL Server metadata")
    notes = {(x.source, x.target): x.note for x in p.relationships if x.rule == "SQL Server metadata"}
    assert notes[("Orders", "Customers")].endswith("(SQL Server: enforced (enabled and trusted))")
    assert notes[("Payments", "Orders")].endswith("(SQL Server: disabled (is_disabled): not enforced; rows may break it)")
    used = {(c["table"], c["constraint"]): c["used"] for c in r["source_status"]["constraints"]}
    assert used[("Orders", "FK_Orders_Customers")].startswith("as a declared link")
    assert used[("Products", "UX_Products_ProductCode")].startswith("no: the plan takes one key per table")
    assert used[("Warehouses", "UX_Warehouses_Code")].startswith("no: a filtered unique index")


def test_postgres_plan(on):
    out = plan_migration(POSTGRES, "postgres")
    r = out["report"]
    land = {o["object"]: o["landing"] for o in r["objects"]}
    assert land["events"]["how"].startswith("Copy job (I5; PostgreSQL") and land["events"]["mirroring"] == "not supported (partitioned table)"
    assert land["orders"]["how"].startswith("Mirroring (I4; Azure Database for PostgreSQL flexible server), or Copy job")
    assert land["v_sales"]["mirroring"] == "not supported (views)"
    found = {(o["object"], c["column"]) for o in r["objects"] for c in o["column_findings"]}
    assert {("orders", "meta"), ("products", "price")} <= found
    nv = _by(r["declared_status"]["links"], source="orders", target="customers")
    assert nv["source_state"] == "NOT VALID" and "convalidated false" in nv["declared_in"]
    assert any("products(code): the export shows no enforced" in f and "partial or invalid" in f for f in r["source_status"]["findings"])
    assert r["source_status"]["tables"][-2]["table"] == "tags" and r["source_status"]["tables"][-2]["estimated_rows"] is None


@pytest.mark.parametrize("engine,path,schema", [("sqlserver", SQLSERVER, "sales"), ("postgres", POSTGRES, "public")])
def test_the_counting_query_runs_in_the_engines_spelling(on, engine, path, schema):
    """after_landing.source_sql, in T-SQL brackets or PostgreSQL double quotes, run on empty SQLite tables of the same
    names (SQLite reads both spellings): every count answers."""
    out = plan_migration(path, engine)
    sql, m = out["report"]["after_landing"]["source_sql"], dbx.read(path, engine)
    assert ('[' + schema + '].' if engine == "sqlserver" else '"' + schema + '".') in sql
    con = sqlite3.connect(":memory:")
    con.execute(f"ATTACH ':memory:' AS {schema}")
    for t in m.tables.values():
        if t.kind != "view" and t.columns:
            con.execute(f'CREATE TABLE {schema}."{t.name}" ({", ".join(chr(34) + c.name + chr(34) for c in t.columns)})')
    rows = con.execute(sql).fetchall()
    assert rows and all(v in ("0", None) for _, v in rows)
    assert {k.split("|")[0] for k, _ in rows} >= {"rows", "key_distinct", "key_null", "orphans"}


def test_hosted_migration_plan_with_both_switches(on, monkeypatch):
    monkeypatch.setenv(mt.ENV, "1")
    text = SQLSERVER.read_text(encoding="utf-8")
    a = mt.plan_answer({"krusgraph-export.json": text}, "sqlserver")
    assert a["dry_run"] is True and a["source"] == "SQL Server" and a["source_status"]["database"] == "alpha_erp"
    assert a["summary"].startswith("7 tables and 1 views in SQL Server schema sales; 5 declared keys and 3 declared links")
    assert a["next_steps"][1] == "Run after_landing.source_sql in SQL Server and save the result as CSV (metric,value)."
    assert a == mt.plan_answer(text, "sqlserver")                      # the file's text itself reads the same
    rep = mt.plan_answer({"krusgraph-export.json": text}, "sqlserver", report={"date": "2026-12-27"})
    assert rep["report_json"]["source"]["system"] == "SQL Server"
    assert "the source enforces those it reports enabled and trusted" in rep["report"]
    assert rep["report_json"]["source"]["export"] == "sha256:" + hashlib.sha256(
        json.dumps(_doc(), sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()
    with pytest.raises(Exception, match="export: .*columns row 1 has field"):
        mt.plan_answer({"x.json": _row_with("columns", 0, value="Alpha AB")}, "sqlserver")
    with pytest.raises(Exception, match="export: .*is a 'sqlserver' export, not postgres"):
        mt.plan_answer({"x.json": text}, "postgres")


def test_demo_numbers_in_the_doc(on):
    """The numbers docs/DB-EXPORT.md quotes from the synthetic SQL Server export."""
    r = dbx.demo("sqlserver")["report"]
    doc = (ROOT / "docs" / "DB-EXPORT.md").read_text(encoding="utf-8")
    assert r["declared_status"]["says"].split(". ")[0] + "." in doc
    assert r["plan_summary"].splitlines()[0] in doc
