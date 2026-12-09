"""MR1: switching on match_records in the hosted service, prepared, and its first live test on two lakehouses
(docs/LIVE-TEST-MATCH-RECORDS.md). Nothing here talks to Fabric or Azure: the notebooks are run against a fake Spark,
the live code path against a fake workspace whose SQL endpoint is SQLite, and the deployment against the faked `az` of
tests/test_deploy_from_azure.py. Every row is seed.RECORDS, synthetic."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from deploy import azure_containerapp as d
from fabric_backend import record_match as rm
from fabric_backend import record_match_live as live
from fabric_backend import server, tool_listing
from fabric_backend.seed import RECORDS
from tests import test_deploy_from_azure as fa
from tests.test_n159_operator_flags import BASE, Cloud, existing_app, manifest_env

ROOT = Path(__file__).resolve().parent.parent
FOLDER = ROOT / "examples" / "match_records_live"
PLAN = ROOT / "docs" / "LIVE-TEST-MATCH-RECORDS.md"


# ------------------------------------------------------------------------------------------------ the notebooks
class _Frame:
    def __init__(self, spark, rows, ddl):
        self.spark, self.rows, self.ddl = spark, rows, ddl
        self.mode_ = self.format_ = None

    @property
    def write(self):
        return self

    def mode(self, m):
        self.mode_ = m
        return self

    def format(self, f):
        self.format_ = f
        return self

    def option(self, *_):
        return self

    def saveAsTable(self, name):
        assert self.mode_ == "overwrite" and self.format_ == "delta"
        self.spark.tables[name] = (self.ddl, self.rows)

    def count(self):
        return len(self.rows)


class _Spark:
    """Enough of a SparkSession for the notebook: SHOW SCHEMAS, CREATE SCHEMA, createDataFrame, saveAsTable."""

    def __init__(self, schemas_enabled=True):
        self.schemas = ["dbo"] if schemas_enabled else ["default"]
        self.tables, self.sql_seen = {}, []

    def sql(self, text):
        self.sql_seen.append(text)
        spark = self

        class _R:
            def collect(self):
                return [(s,) for s in spark.schemas]
        return _R()

    def createDataFrame(self, rows, ddl):
        return _Frame(self, rows, ddl)


def _run(lakehouse, spark):
    exec(compile(live.notebook(lakehouse), f"load_{lakehouse}.py", "exec"), {"spark": spark, "print": lambda *a, **k: None})  # noqa: S102 (the generated notebook, against a fake Spark)


def test_the_committed_notebooks_are_the_generated_ones():
    for lakehouse in live.LAKEHOUSES:
        committed = (FOLDER / f"load_{lakehouse}.py").read_text(encoding="utf-8")
        assert committed == live.notebook(lakehouse), "regenerate: python -m fabric_backend.record_match_live examples/match_records_live"
        assert live.LABEL in committed.splitlines()[0]
    assert sorted(p.name for p in FOLDER.iterdir()) == ["load_crm_lh.py", "load_erp_lh.py"]


def test_the_two_lakehouses_together_hold_exactly_the_sample_set_in_its_order():
    written = {}
    for lakehouse in live.LAKEHOUSES:
        spark = _Spark()
        _run(lakehouse, spark)
        assert {s.split()[-1] for s in spark.sql_seen if s.startswith("CREATE SCHEMA")} == set(live.LAKEHOUSES[lakehouse])
        written.update(spark.tables)
    want = {f"{schema}.{name}": (ddl, list(rows)) for schema, tables in RECORDS.items() for name, (ddl, rows) in tables.items()}
    assert written == want
    assert live.notebook("crm_lh") == live.notebook("crm_lh")                  # deterministic: no clock, no randomness


def test_a_lakehouse_without_schemas_is_refused_before_anything_is_written():
    spark = _Spark(schemas_enabled=False)
    with pytest.raises(SystemExit, match="Lakehouse schemas"):
        _run("erp_lh", spark)
    assert spark.tables == {}


def test_the_generator_writes_the_two_files(tmp_path):
    assert live.main([str(tmp_path)]) == 0
    assert sorted(p.name for p in tmp_path.iterdir()) == ["load_crm_lh.py", "load_erp_lh.py"]
    assert live.main([]) == 2


# ------------------------------------------------------------------------------------------------ the expected counts
def _sample(sides):
    return json.loads(server.match_records(sides=[{**s, "source": "sample"} for s in sides], sample=True))


def _got(out):
    c = out["counts"]
    got = {"per_side": {s["side"]: {k: v for k, v in s.items() if k != "side"} for s in c["per_side"]},
           "pairs": {f"{p['a']} + {p['b']}": p["counts"] for p in c["pairs"]},
           "candidates": {f"{p['a']} + {p['b']}": p["candidates_for_a_person"]["count"] for p in c["pairs"]}}
    if "all_sides" in c:
        got["all_sides"] = c["all_sides"]
    crm_erp = next(p for p in c["pairs"] if (p["a"], p["b"]) == ("CRM", "ERP"))
    got["examples"] = {"CRM + ERP": {k: crm_erp["examples"][k] for k in live.EXPECTED["examples"]["CRM + ERP"]}}
    return got


def test_expected_is_what_the_engine_counts_on_the_sample_set():
    got = _got(_sample(live.THREE_SIDES))
    assert got == live.EXPECTED
    two = _got(_sample(live.TWO_SIDES))                                      # the two-side call: the same CRM + ERP line
    assert two["pairs"] == {"CRM + ERP": live.EXPECTED["pairs"]["CRM + ERP"]} and "all_sides" not in two
    assert two["per_side"] == {k: live.EXPECTED["per_side"][k] for k in ("CRM", "ERP")}


def test_the_plan_carries_the_expected_tables_verbatim_and_the_exact_calls():
    text = PLAN.read_text(encoding="utf-8")
    assert live.expected_md() in text
    for side in live.THREE_SIDES:
        assert json.dumps({k: v for k, v in side.items()}, ensure_ascii=False) in text
    for words in ("KRUSGRAPH_MATCH_RECORDS=0", "--update --dry-run", "--doctor", '"match_records": true', "cross_workspace",
                  "shortcut", "examples/match_records_live/load_crm_lh.py", "examples/match_records_live/load_erp_lh.py",
                  "tool_status.py"):
        assert words in text, words


# ------------------------------------------------------------------------------------------------ the live code path
class _Workspace:
    """One fake workspace with crm_lh and erp_lh on one SQL endpoint host; a connection opened to one lakehouse reads
    the sample's SQLite with the lakehouse part of a three-part name removed (SQLite has no third part)."""

    def __init__(self, monkeypatch, other_workspace=None):
        self.opened, self.queries = [], []
        items = {name: {"id": f"id-{name}", "displayName": name, "type": "Lakehouse", "sql_host": "ws.example",
                        "sql_db": name} for name in live.LAKEHOUSES}
        ids = {"live_ws": "w-live", **({other_workspace: "w-other"} if other_workspace else {})}
        monkeypatch.setattr(server, "_headers", lambda ctx: {})
        monkeypatch.setattr(server, "_workspace_id", lambda w, h: ids[w])
        monkeypatch.setattr(server, "_resolve_source", lambda w, s, h: items[s])
        monkeypatch.setattr(server.auth, "sql", lambda ctx: "token")
        monkeypatch.setattr(server._fabric.PLATFORM, "read_schema",
                            lambda execute, schema: __import__("fabric_backend.seed", fromlist=["x"]).records_schema(schema))
        monkeypatch.setattr(server, "_execute_factory", self.factory)

    def factory(self, item, token):
        inner = rm.sample_db()
        self.opened.append(item["displayName"])
        n = len(self.opened)

        def execute(sql, *a, **k):
            self.queries.append((item["displayName"], n, sql))
            for name in live.LAKEHOUSES:
                sql = sql.replace(f"[{name}].", "")
            return inner(sql)
        execute.close = inner.close
        return execute


def test_two_lakehouses_of_one_workspace_count_as_expected_over_one_connection(monkeypatch):
    ws = _Workspace(monkeypatch)
    out = json.loads(server.match_records(sides=live.THREE_SIDES, workspace="live_ws"))
    assert _got(out) == live.EXPECTED
    assert out["where"] == {"connection": "one SQL connection to crm_lh",
                            "names": "three-part names [item].[schema].[table], one item per side"}
    assert ws.opened[0] == "crm_lh" and set(ws.opened) == {"crm_lh", "erp_lh"}   # erp_lh: its metadata only, closed at once
    assert {(name, n) for name, n, _ in ws.queries} == {("crm_lh", 1)}       # every count on the one connection to crm_lh
    sql = [q for _, _, q in ws.queries]
    assert any("[erp_lh].[erp].[KNA1]" in q for q in sql) and any("[crm_lh].[crm].[accounts]" in q for q in sql)
    assert any("[erp_lh].[mdm].[customer]" in q for q in sql)
    assert all(q.lstrip().upper().startswith(("WITH", "SELECT")) for q in sql)


def test_a_side_in_another_workspace_is_refused_before_anything_is_read(monkeypatch):
    ws = _Workspace(monkeypatch, other_workspace="other_ws")
    sides = [live.CRM, live.ERP, {**live.MDM, "workspace": "other_ws"}]
    out = json.loads(server.match_records(sides=sides, workspace="live_ws"))
    assert out["kind"] == "cross_workspace" and "OneLake shortcut" in out["hint"]
    assert ws.opened == [] and ws.queries == []


# ------------------------------------------------------------------------------------------------ the switch
_PROBE = (
    "import asyncio, json\n"
    "from fabric_backend import server, pages, tool_listing, tool_status as ts\n"
    "every = asyncio.run(server._list_every_tool())\n"
    "listed = asyncio.run(server.mcp.list_tools())\n"
    "md = pages.docs_md()\n"
    "print(json.dumps({'every': len(every), 'ro': sum(1 for t in every if t.annotations.read_only_hint),\n"
    "  'listed': [t.name for t in listed], 'default': list(tool_listing.default_names()), 'status': 'match_records' in ts.STATUS,\n"
    "  'on': 'Switched on in the hosted service' in md, 'off': 'Not yet switched on' in md, 'left': '{{#IF' in md,\n"
    "  'row': any(l.startswith('| `match_records` | ') and 'counting queries' in l for l in md.splitlines()),\n"
    "  'count': pages._vars()['DEFAULT_TOOL_COUNT']}))\n")


def _probe(on: bool) -> dict:
    """The server, its listing and /docs in a fresh interpreter, because registration and tool_status are read at
    import; the switch set or removed, so the test does not depend on the environment it runs in."""
    env = {k: v for k, v in os.environ.items() if k not in ("KRUSGRAPH_ADVANCED_TOOLS", rm.FLAG)}
    if on:
        env[rm.FLAG] = "1"
    out = subprocess.run([sys.executable, "-c", _PROBE], cwd=ROOT, env=env, capture_output=True, text=True, check=True)
    return json.loads(out.stdout.strip().splitlines()[-1])


@pytest.fixture(scope="module")
def probes():
    return _probe(False), _probe(True)


def test_off_by_default_nothing_changes(probes):
    off, _ = probes
    assert not rm.on({}) and "match_records" not in tool_listing.default_names({})
    assert not off["status"] and "match_records" not in off["listed"] and "match_records" not in off["default"]
    assert off["off"] and not off["on"] and not off["row"] and not off["left"]


def test_on_it_is_registered_listed_and_the_docs_say_so(probes):
    off, on = probes
    assert on["every"] == off["every"] + 1 and on["ro"] == off["ro"] + 1
    assert "match_records" in on["listed"] and on["default"][-1] == "match_records" and on["status"]
    assert on["on"] and not on["off"] and on["row"] and not on["left"]
    assert int(on["count"]) == int(off["count"]) + 1


# ------------------------------------------------------------------------------------------------ deploy/
def test_the_example_has_the_switch_off_and_true_sets_it():
    assert BASE["match_records"] is False and d.OPERATOR_FLAGS["match_records"] == rm.FLAG
    assert "KRUSGRAPH_MATCH_RECORDS" not in manifest_env(BASE, existing_app())
    assert manifest_env(BASE | {"match_records": True}, existing_app())["KRUSGRAPH_MATCH_RECORDS"] == "1"
    assert d.plain_env(BASE | {"match_records": True})["KRUSGRAPH_MATCH_RECORDS"] == "1"


def test_update_with_true_switches_it_on(monkeypatch, tmp_path, capsys):
    cloud = Cloud()
    (tmp_path / "krusgraph.json").write_text(json.dumps(fa.EXPECTED | {"match_records": True}), encoding="utf-8")
    fa.run_main(monkeypatch, tmp_path, cloud, "--update")
    assert cloud.env()["KRUSGRAPH_MATCH_RECORDS"] == "1"
    assert "Operatörsbrytare på: match_records." in capsys.readouterr().out


def test_update_dry_run_shows_the_variable_and_changes_nothing(monkeypatch, tmp_path, capsys):
    cloud = Cloud()
    (tmp_path / "krusgraph.json").write_text(json.dumps(fa.EXPECTED | {"match_records": True}), encoding="utf-8")
    fa.run_main(monkeypatch, tmp_path, cloud, "--update", "--dry-run")
    assert "  KRUSGRAPH_MATCH_RECORDS=1" in capsys.readouterr().out
    assert "KRUSGRAPH_MATCH_RECORDS" not in cloud.env()
    assert not any(a[:2] == ("containerapp", "update") for a, _ in cloud.calls)


def test_update_with_false_switches_it_off_where_the_app_has_it_on(monkeypatch, tmp_path, capsys):
    cloud = Cloud(KRUSGRAPH_MATCH_RECORDS="1")
    (tmp_path / "krusgraph.json").write_text(json.dumps(fa.EXPECTED), encoding="utf-8")       # "match_records": false
    fa.run_main(monkeypatch, tmp_path, cloud, "--update")
    assert cloud.env()["KRUSGRAPH_MATCH_RECORDS"] == "0" and not rm.on(cloud.env())
    out = capsys.readouterr().out
    assert 'Stänger av KRUSGRAPH_MATCH_RECORDS ("match_records": false' in out and "Operatörsbrytare på: inga." in out


def test_update_without_the_key_keeps_a_hand_set_switch(monkeypatch, tmp_path, capsys):
    cloud = Cloud(KRUSGRAPH_MATCH_RECORDS="1")
    legacy = {k: v for k, v in fa.EXPECTED.items() if k != "match_records"}
    (tmp_path / "krusgraph.json").write_text(json.dumps(legacy), encoding="utf-8")
    fa.run_main(monkeypatch, tmp_path, cloud, "--update")
    assert cloud.env()["KRUSGRAPH_MATCH_RECORDS"] == "1"
    assert 'lägg till "match_records": true' in capsys.readouterr().out


def test_from_azure_reads_the_switch_back():
    cloud = Cloud(KRUSGRAPH_MATCH_RECORDS="1")
    assert d.app_env(cloud.app)["KRUSGRAPH_MATCH_RECORDS"] == "1"
    assert {k: d.flag_on(v, d.app_env(cloud.app).get(v)) for k, v in d.OPERATOR_FLAGS.items()}["match_records"] is True


@pytest.mark.parametrize("config,env,want", [
    (False, "", []),
    (True, "1", [("Brytare match_records", "OK")]),
    (False, "1", [("Brytare match_records", "VARNING")]),
    (True, "", [("Brytare match_records", "VARNING")]),
    (True, "0", [("Brytare match_records", "VARNING")]),
])
def test_doctor_shows_the_switch_only_when_it_is_on_somewhere(config, env, want):
    rows = d.switch_rows({"match_records": config}, {"KRUSGRAPH_MATCH_RECORDS": env} if env else {})
    assert [(c, s) for c, s, _ in rows] == want


def test_status_line_names_the_switches_that_are_on():
    assert d.switches_line({}) == "Operatörsbrytare på: inga."
    assert d.switches_line({"KRUSGRAPH_MATCH_RECORDS": "1", "KRUSGRAPH_MCP_APPS": "true"}) == "Operatörsbrytare på: match_records."
