"""MIGHOST1 (27 December 2026): migration_plan and migration_compare on the hosted server, behind
KRUSGRAPH_MIGRATION_TOOLS (off by default).

Fabric is mocked: server._connected returns the synthetic landed schema of migrate/demo.py on SQLite, the way
tests/test_scan2_repo_hints.py stands in for the read route. Nothing reaches Fabric, Snowflake or Databricks.

- a Snowflake export and a Databricks export, given as {file name: CSV text}, plan as the local plan_migration does,
  with the declared keys and links as candidates marked "declared, not counted";
- an empty, broken or too large export, and a broken before-result, answer bad_input with a hint;
- the comparison with equal counts says kept, with differences counts the planted lost row, and both say that equal
  counts do not prove equal values;
- no access in Fabric answers no_access; a schema without the export's tables answers table_not_found;
- off, the tools are not registered, and the instructions, tool_status and the docs do not name them; on (a fresh
  process, as a switch is read at import), they are listed with a description for every parameter.
"""
from __future__ import annotations

import asyncio
import inspect
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
import requests

from fabric_backend import migration_tools as mt
from fabric_backend.migrate import compare, demo, plan_migration

ROOT = Path(__file__).resolve().parent.parent
FIX = ROOT / "tests" / "fixtures" / "mg1"


def _export(name: str) -> dict:
    return {f.name: f.read_text(encoding="utf-8") for f in sorted((FIX / name).iterdir())}


SNOW, DBX = _export("snowflake"), _export("databricks")


def _csv(result: dict) -> str:
    return "metric,value\n" + "".join(f"{k},{'' if v is None else v}\n" for k, v in result.items())


@pytest.fixture
def server(monkeypatch):
    from fabric_backend import server as srv
    return srv


@pytest.fixture
def landed(monkeypatch, server):
    """The Fabric side: the synthetic landed tables (one order line lost, EVENTS not landed) on SQLite."""
    opened = []

    def connected(workspace, source, schema, ctx, **kw):
        con, execute = demo._db(True)
        opened.append(con)
        return demo.landed_schema(), execute
    monkeypatch.setattr(server, "_connected", connected)
    yield server
    for con in opened:
        con.close()


def _before(landed_rows: bool) -> str:
    """The source's counting query (migration_plan's source_sql) run on the synthetic source rows; landed_rows=True runs
    it on the landed side instead, so both sides are equal."""
    dry = plan_migration(FIX / "snowflake", "snowflake", "SALES", fabric_schema=demo.landed_schema())
    con, execute = demo._db(landed_rows)
    try:
        spec = dry["spec"]
        if landed_rows:
            spec = {"tables": {t: v for t, v in spec["tables"].items() if t != "events"}, "links": spec["links"]}
        return _csv(compare.run(execute, compare.counting_sql(spec, "sqlite", demo.SCHEMA)))
    finally:
        con.close()


# ------------------------------------------------------------------ migration_plan ---------------------------------

def test_a_snowflake_export_plans_as_the_local_tool_does(server):
    out = json.loads(server.migration_plan(SNOW, "snowflake", "SALES"))
    local = plan_migration(FIX / "snowflake", "snowflake", "SALES")["report"]
    assert out["dry_run"] is True and out["source"] == "Snowflake" and out["schema"] == "SALES"
    assert sorted(out["tables"]) == ["CUSTOMERS", "EVENTS", "ORDERS", "ORDER_LINES", "PRODUCTS"]
    assert out["counts"] == local["counts"] and out["not_carried"] == local["manual"]
    assert out["after_landing"]["source_sql"] == local["after_landing"]["source_sql"]
    c = out["candidates"]
    assert c["status"] == mt.DECLARED == "declared, not counted" and c["rule"] == "Snowflake metadata"
    assert {k["table"]: k["columns"] for k in c["keys"]} == {t: v["columns"] for t, v in local["model"]["keys"].items()}
    assert len(c["links"]) == 3 and all(x["status"] == mt.DECLARED for x in c["keys"] + c["links"])
    assert any("VARIANT" in m for m in out["not_carried"]) and any("RLS and CLS" in m for m in out["not_carried"])
    assert any("migration_compare" in s for s in out["next_steps"]) and "fabric_sql" not in out["after_landing"]
    assert "do not prove" in out["note"]
    full = json.loads(server.migration_plan(SNOW, "snowflake", "SALES", detail="full"))
    assert full["after_landing"]["fabric_sql"] and full["views"] == local["views"]


def test_a_databricks_export_plans_with_its_declared_constraints(server):
    out = json.loads(server.migration_plan(DBX, "databricks"))
    assert out["source"] == "Databricks" and out["candidates"]["rule"] == "Databricks metadata"
    assert out["candidates"]["keys"] and out["candidates"]["links"]
    assert any("Unity Catalog" in m for m in out["not_carried"])


def test_the_export_may_be_json_text_and_rows():
    rows = {"tables": [{"TABLE_SCHEMA": "S", "TABLE_NAME": "T", "TABLE_TYPE": "BASE TABLE"}],
            "columns": [{"TABLE_SCHEMA": "S", "TABLE_NAME": "T", "COLUMN_NAME": "ID", "DATA_TYPE": "NUMBER", "ORDINAL_POSITION": 1}]}
    out = mt.plan_answer(json.dumps(rows), "snowflake")
    assert out["tables"] == ["T"] and out["candidates"]["keys"] == []


@pytest.mark.parametrize("export, words", [
    ({}, "export"),
    ("not json", "export"),
    ({"tables.csv": "TABLE_SCHEMA,TABLE_NAME\nSALES,T\n"}, "no columns"),
    ({"tables.csv": 42, "columns.csv": ""}, "CSV text"),
    (SNOW, "2 schemas"),                                           # SALES and STAGING without source_schema
])
def test_an_empty_or_broken_export_answers_bad_input(server, export, words):
    out = json.loads(server.migration_plan(export, "snowflake"))
    assert out["kind"] == "bad_input" and words in out["error"] and out["hint"]


def test_a_wrong_source_system_and_a_too_large_export_are_refused_unread(server, monkeypatch):
    out = json.loads(server.migration_plan(SNOW, "oracle", "SALES"))
    assert out["kind"] == "bad_input" and "source_system" in out["error"]
    monkeypatch.setattr(mt, "MAX_EXPORT_BYTES", 1000)
    seen = []
    monkeypatch.setattr(mt, "_plan", lambda *a, **k: seen.append(a))
    out = json.loads(server.migration_plan(SNOW, "snowflake", "SALES"))
    assert out["kind"] == "bad_input" and "over 1000 bytes" in out["error"] and not seen


# ------------------------------------------------------------------ migration_compare ------------------------------

def test_comparison_with_differences_counts_the_planted_lost_row(landed):
    out = json.loads(landed.migration_compare("ws", "lh", SNOW, "snowflake", _before(False), schema="SALES",
                                              source_schema="SALES"))
    assert out["kept"] is False and out["verdict"] == "4 difference(s)"
    assert "order_lines: rows 6 before, 5 after (-1)" in out["differences"]
    assert any(d.startswith("order_lines.line_amount: total 2100") and "(-300" in d for d in out["differences"])
    assert any(d.startswith("events: no count after") for d in out["differences"])
    assert out["not_on_fabric_side"] == ["events"] and out["fabric_checks"]["summary"]
    assert out["candidates"]["status"] == mt.DECLARED and "do not prove" in out["note"]
    text = json.dumps(out)
    assert "Demo Customer" not in text and "Pump" not in text                    # no row value, only counts and sums


def test_comparison_with_equal_counts_says_kept_and_what_that_does_not_prove(landed):
    out = json.loads(landed.migration_compare("ws", "lh", SNOW, "snowflake", _before(True), schema="SALES",
                                              source_schema="SALES"))
    real = [d for d in out["differences"] if not d.startswith("events:")]       # EVENTS is not landed on purpose
    assert real == [] and "do not prove" in out["note"]
    full = json.loads(landed.migration_compare("ws", "lh", SNOW, "snowflake", _before(True), schema="SALES",
                                               source_schema="SALES", detail="full"))
    assert "do not prove" in full["report_markdown"] and full["fabric_sql"]


def test_equal_counts_on_every_table_are_kept(landed):
    export = {k: v for k, v in SNOW.items()}
    export["tables.csv"] = "\n".join(l for l in SNOW["tables.csv"].splitlines() if ",EVENTS," not in l) + "\n"
    out = json.loads(landed.migration_compare("ws", "lh", export, "snowflake", _before(True), schema="SALES",
                                              source_schema="SALES"))
    assert out["kept"] is True and out["differences"] == [] and out["verdict"].startswith("kept")
    assert "do not prove" in out["note"]


def test_no_access_in_fabric_answers_no_access(server, monkeypatch):
    def refused(workspace, source, schema, ctx, **kw):
        r = requests.Response()
        r.status_code = 403
        r._content = b'{"errorCode": "InsufficientPrivileges", "message": "no access"}'
        raise requests.HTTPError("403 Client Error", response=r)
    monkeypatch.setattr(server, "_connected", refused)
    out = json.loads(server.migration_compare("ws", "lh", SNOW, "snowflake", _before(False), schema="SALES",
                                              source_schema="SALES"))
    assert out["kind"] == "no_access" and out["hint"]


def test_the_inputs_are_checked_before_fabric_is_called(server, monkeypatch):
    called = []
    monkeypatch.setattr(server, "_connected", lambda *a, **k: called.append(a))
    for before in ("", "a,b\n1,2\n", "metric,value\n"):
        out = json.loads(server.migration_compare("ws", "lh", SNOW, "snowflake", before, schema="SALES"))
        assert out["kind"] == "bad_input" and "before" in out["error"]
    monkeypatch.setattr(mt, "MAX_BEFORE_BYTES", 10)
    out = json.loads(server.migration_compare("ws", "lh", SNOW, "snowflake", "metric,value\nrows|t,1\n", schema="SALES"))
    assert out["kind"] == "bad_input" and "over 10 bytes" in out["error"]
    out = json.loads(server.migration_compare("ws", "lh", {}, "snowflake", "metric,value\nrows|t,1\n"))
    assert out["kind"] == "bad_input" and not called


def test_a_schema_without_the_export_s_tables_answers_table_not_found(landed):
    rows = {"tables": [{"TABLE_SCHEMA": "S", "TABLE_NAME": "INVOICES", "TABLE_TYPE": "BASE TABLE"}],
            "columns": [{"TABLE_SCHEMA": "S", "TABLE_NAME": "INVOICES", "COLUMN_NAME": "ID", "DATA_TYPE": "NUMBER"}]}
    out = json.loads(landed.migration_compare("ws", "lh", rows, "snowflake", "metric,value\nrows|invoices,1\n", schema="SALES"))
    assert out["kind"] == "table_not_found" and out["hint"]


# ------------------------------------------------------------------ the switch -------------------------------------

def test_off_nothing_names_the_tools(server):
    from fabric_backend import pages, tool_status
    assert not mt.on({}) and mt.on({mt.ENV: "1"})
    names = {t.name for t in asyncio.run(server._list_every_tool())}
    assert not names & set(mt.TOOLS)
    assert not set(mt.TOOLS) & set(tool_status.STATUS) and not set(mt.TOOLS) & set(tool_status.SWITCHED)
    assert mt.SENTENCE not in (server.mcp.instructions or "") and "migration_plan" not in (server.mcp.instructions or "")
    assert "migration_plan" not in pages.docs_md() and pages._match_records_vars()["MIGRATION_TOOLS_ON"] == ""


_ON_RUN = r"""
import asyncio, inspect, json
from fabric_backend import server, tool_status, pages
listed = {t.name: t.model_dump(by_alias=False, exclude_none=True, mode="json") for t in asyncio.run(server.mcp.list_tools())}
ro = [t for t in listed.values() if (t.get("annotations") or {}).get("read_only_hint")]
for t in ro:
    t["description"] = inspect.cleandoc(t.get("description", ""))
print(json.dumps({"tools": {n: listed[n] for n in ("migration_plan", "migration_compare") if n in listed},
                  "instructions": server.mcp.instructions,
                  "status": {n: tool_status.label(n) for n in ("migration_plan", "migration_compare") if n in tool_status.STATUS},
                  "switched": {n: f for n, f in tool_status.SWITCHED.items() if n.startswith("migration_")},
                  "docs": "migration_compare" in pages.docs_md(),
                  "ro_size": len(json.dumps({"tools": ro}, separators=(",", ":"), ensure_ascii=False))}))
"""


def test_on_the_tools_are_listed_described_and_named():
    env = {k: v for k, v in os.environ.items() if not k.startswith("KRUSGRAPH_")}
    env.update({"KRUSGRAPH_ADVANCED_TOOLS": "1", mt.ENV: "1", "PYTHONPATH": str(ROOT)})
    run = subprocess.run([sys.executable, "-c", _ON_RUN], env=env, cwd=ROOT, capture_output=True, text=True, check=True)
    got = json.loads(run.stdout.strip().splitlines()[-1])
    assert set(got["tools"]) == set(mt.TOOLS)
    for name, t in got["tools"].items():
        assert t["annotations"]["read_only_hint"] is True, name
        assert all(p.get("description") for p in t["input_schema"]["properties"].values()), name
        assert "Errors: {error, kind, hint}" in " ".join(inspect.cleandoc(t["description"]).split()), name
    assert set(got["tools"]["migration_compare"]["input_schema"]["required"]) == {"workspace", "source", "export",
                                                                                 "source_system", "before"}
    assert mt.SENTENCE in got["instructions"] and set(got["status"]) == set(mt.TOOLS)
    assert got["switched"] == {n: mt.ENV for n in mt.TOOLS} and got["docs"] is True
    assert got["ro_size"] <= 86_250 + 4_000        # the read-only listing cap with the switch off (n123), plus these two tools (about 3 800)
