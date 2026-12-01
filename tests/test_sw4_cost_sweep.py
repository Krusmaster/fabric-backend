"""SW4: cost_sweep over a workspace as one ranked answer (R1 to R7 by evidence class), R1's lineage condition, R4, R5,
R6 and R7's same-definition branch, the next_steps line and the public page docs/COST-SWEEP.md.

Fabric and Power BI are SW3's fake reader with synthetic items (the shop names of seed.py and invented ids); Query
Insights is a fake `execute` that answers the pattern statement with aggregated rows (no login, an invented program
name). Covered: the ranked order and the shape every finding shares, the same answer twice, what the pass itself ran,
an API for GraphQL that may explain R1 (class B), a definition that could not be read (R1's lineage not checked), an
eventhouse nothing names (R4) and one an eventstream writes to, hours with no run, refresh or statement (R5) and when
R5 is not concluded (an endpoint refused, the endpoint cap), default semantic models (R6), two notebooks with the same
definition (R7), the next_steps line only with the switch on, and that the default listing keeps 16 tools. Nothing
reaches the network."""
from __future__ import annotations

import json
import pathlib
from datetime import datetime, timedelta

from fabric_backend import after_create, sweep_readers as sw, tool_listing
from test_sw3_cost_sweep import (DAILY, EP, LH, NB, NOW, REFRESH_DAILY, FakeReader, nb_def, nightly,  # noqa: E402
                                 refreshes)

ROOT = pathlib.Path(__file__).resolve().parents[1]
DEFAULT_SM = {"id": "cccccccc-0000-0000-0000-000000000009", "type": "SemanticModel", "displayName": "shop_lh"}
SALES = {"id": "cccccccc-0000-0000-0000-000000000003", "type": "SemanticModel", "displayName": "sales_model"}
API = {"id": "eeeeeeee-0000-0000-0000-000000000001", "type": "GraphQLApi", "displayName": "shop_api"}
EH = {"id": "ffffffff-0000-0000-0000-000000000001", "type": "Eventhouse", "displayName": "telemetry_eh"}
KDB = {"id": "ffffffff-0000-0000-0000-000000000002", "type": "KQLDatabase", "displayName": "telemetry_eh"}
ES = {"id": "ffffffff-0000-0000-0000-000000000003", "type": "Eventstream", "displayName": "clicks_stream"}
PREP_A = {"id": "bbbbbbbb-0000-0000-0000-00000000000a", "type": "Notebook", "displayName": "prep_a"}
PREP_B = {"id": "bbbbbbbb-0000-0000-0000-00000000000b", "type": "Notebook", "displayName": "prep_b"}
SAME = {"notebook-content.py": "# Fabric notebook source\nprint('hello')\n", ".platform": "{}"}


def qi_rows(first=datetime(2026, 11, 10), days=20, hours=range(24), weekdays_only=False, program="BackgroundApp"):
    """Query Insights' pattern rows: 2 statements in each given hour of each day, no login."""
    out = []
    for d in range(days):
        day = first + timedelta(days=d)
        if weekdays_only and day.weekday() >= 5:
            continue
        for h in hours:
            at = day.replace(hour=h, minute=7)
            out.append({"day": day.date().isoformat(), "hour": h, "login_name": None, "program_name": program,
                        "statements": 2, "cpu_ms": 240, "elapsed_ms": 600, "first_seen": at,
                        "last_seen": at + timedelta(minutes=1)})
    return out


class FakeSQL:
    """An `execute` on one endpoint: the pattern rows for the first statement, no shapes, no health table."""

    def __init__(self, rows=None, refuse=False):
        self.rows, self.refuse, self.statements, self.closed = rows or [], refuse, [], False

    def __call__(self, sql):
        self.statements.append(sql)
        if self.refuse:
            raise RuntimeError("The SELECT permission was denied on the object 'exec_requests_history'. (229)")
        if "GROUP BY CAST(start_time AS date)" in sql:
            return self.rows
        return []

    def close(self):
        self.closed = True


class Reader(FakeReader):
    """SW3's fake reader with SW4's two reads: sql(item) and kql_databases()."""

    def __init__(self, *a, sql=None, kql=None, **kw):
        super().__init__(*a, **kw)
        self._sql, self._kql = sql or {}, kql

    def sql(self, item):
        v = self._sql.get(item["id"]) or FakeSQL()
        self._sql[item["id"]] = v
        if isinstance(v, Exception):
            raise v
        return v

    def kql_databases(self):
        if isinstance(self._kql, Exception):
            raise self._kql
        return [{"id": KDB["id"], "displayName": KDB["displayName"], "properties": {"parentEventhouseItemId": EH["id"]}}] \
            if self._kql is None else self._kql


def shop(**extra) -> Reader:
    """A synthetic workspace with one finding of each kind: a steady reader on shop_lh's endpoint (R1), a notebook on a
    schedule for nothing downstream (R3), a refreshed model nothing uses (R2), an idle eventhouse (R4), two notebooks
    with the same definition (R7) and the lakehouse's default model (R6)."""
    kw = dict(items=[LH, EP, DEFAULT_SM, NB, SALES, EH, KDB, PREP_A, PREP_B],
              schedules={NB["id"]: DAILY}, runs={NB["id"]: nightly()},
              rschedules={SALES["id"]: REFRESH_DAILY}, rhistory={SALES["id"]: refreshes()},
              defs={NB["id"]: nb_def(LH["id"]), PREP_A["id"]: SAME, PREP_B["id"]: dict(SAME, **{".platform": "{\"x\": 1}"})},
              sql={LH["id"]: FakeSQL(qi_rows())})
    kw.update(extra)
    return Reader(**kw)


def rules(out):
    return [f["rule"] for f in out["findings"]]


def test_one_ranked_answer_over_the_workspace():
    reader = shop()
    out = sw.workspace_sweep(reader, "shop_ws", 30, now=NOW)
    assert rules(out) == ["R1", "R3", "R2", "R4", "R7", "R6"]
    assert [f["class"] for f in out["findings"]] == ["A", "B", "C", "C", "D", "D"]
    assert [f["rank"] for f in out["findings"]] == [1, 2, 3, 4, 5, 6]
    for f in out["findings"]:                                         # one evidence format
        assert {"rank", "rule", "title", "class", "basis", "condition", "evidence", "frees", "next_step", "cannot_see",
                "says", "load"} <= set(f), f["rule"]
        assert f["frees"]["money"] == sw.NO_MONEY and f["cannot_see"] and f["says"]
    r1, r3, r2 = out["findings"][:3]
    assert r1["item"] == {"name": "shop_lh", "type": "Lakehouse", "id": LH["id"]}
    assert r1["lineage"] == {"checked": True, "explained_by": "nothing in this workspace: no API for GraphQL, semantic "
                                                               "model or data agent names the endpoint"}
    assert "not_checked" not in r1
    assert r1["load"] == {"minutes_per_30_days": 2.9, "of": "CPU time of SQL statements"}   # 5.76 CPU s a day x 30 / 60
    assert r3["load"] == {"minutes_per_30_days": 800.0, "of": "run time"}
    assert r2["load"] == {"minutes_per_30_days": 120.0, "of": "refresh time"}
    assert r1["says"].startswith("shop_lh: about 48 statements and 5.8 CPU seconds a day")
    assert "nothing else in this workspace uses" in r3["says"]
    assert out["ranking"]["classes"]["A"].startswith("Load counted with no user")
    # what the pass itself cost, at the top
    assert out["read"]["statements_run"] == 3 and out["read"]["endpoints_queried"] == ["shop_lh"]
    assert "billable" in out["read"]["note"] and reader._sql[LH["id"]].closed
    assert out["covered"]["sql_endpoints"] == {"found": 1, "read": 1} and out["covered"]["eventhouses"] == 1
    assert out["sql"][0]["name"] == "shop_lh" and out["sql"][0]["statements_run"] == 3 and out["sql"][0]["steady_readers"] == 1
    text = json.dumps(out, default=str).lower()
    assert "kill" not in text
    assert sw.workspace_sweep(shop(), "shop_ws", 30, now=NOW) == out          # same reads, same answer


def test_every_statement_the_pass_sends_is_a_select():
    reader = shop()
    sw.workspace_sweep(reader, "shop_ws", 30, now=NOW)
    sent = reader._sql[LH["id"]].statements
    assert len(sent) == 3 and all(s.lstrip().upper().startswith("SELECT ") for s in sent)
    assert not any(w in s.upper() for s in sent for w in (" INSERT ", " UPDATE ", " DELETE ", " DROP ", " ALTER "))


# ------------------------------------------------------------------ R1's lineage condition ---------------------------------

def test_an_api_that_names_the_endpoint_may_explain_r1_and_drops_it_to_class_b():
    api_def = {"graphql-definition.json": json.dumps({"datasources": [{"sourceItemId": EP["id"]}]})}
    out = sw.workspace_sweep(shop(items=[LH, EP, API], defs={API["id"]: api_def}, schedules={}, runs={}), "ws", 30, now=NOW)
    [r1] = [f for f in out["findings"] if f["rule"] == "R1"]
    assert r1["class"] == "B" and r1["basis"] == "counted"
    assert r1["lineage"] == {"checked": True, "may_be_explained_by": [{"name": "shop_api", "type": "GraphQLApi", "id": API["id"]}]}
    assert r1["next_step"].startswith("These items in the workspace read the endpoint over SQL: shop_api (GraphQLApi).")


def test_a_reader_definition_that_cannot_be_read_leaves_the_lineage_unchecked():
    out = sw.workspace_sweep(shop(items=[LH, EP, API], defs={API["id"]: RuntimeError("HTTP 403")}, schedules={}, runs={}),
                             "ws", 30, now=NOW)
    [r1] = [f for f in out["findings"] if f["rule"] == "R1"]
    assert r1["class"] == "A" and r1["lineage"] == {"checked": False, "why": "definitions not read: shop_api"}
    assert {"rule": "R1", "why": "shop_lh: definitions not read: shop_api"} in out["not_checked"]


def test_the_default_model_is_not_taken_for_a_reader():
    tmdl = {"definition/expressions.tmdl": f'Sql.Database("x", "{EP["id"]}")'}
    out = sw.workspace_sweep(shop(items=[LH, EP, DEFAULT_SM], defs={DEFAULT_SM["id"]: tmdl}, schedules={}, runs={}),
                             "ws", 30, now=NOW)
    [r1] = [f for f in out["findings"] if f["rule"] == "R1"]
    assert r1["class"] == "A" and r1["lineage"]["checked"] is True
    assert [f["rule"] for f in out["findings"]][-1] == "R6"


# ------------------------------------------------------------------ R4 ---------------------------------------------------

def test_an_eventhouse_nothing_names_is_r4_and_one_an_eventstream_feeds_is_not():
    only = shop(items=[EH, KDB], schedules={}, runs={}, sql={})
    [r4] = [f for f in sw.workspace_sweep(only, "ws", 30, now=NOW)["findings"] if f["rule"] == "R4"]
    assert (r4["class"], r4["basis"], r4["item"]["name"]) == ("C", "indication", "telemetry_eh")
    assert r4["evidence"]["kql_databases"] == ["telemetry_eh"] and "Always-On" in r4["next_step"]
    assert "never deletes" in r4["next_step"] and r4["load"] is None
    fed = shop(items=[EH, KDB, ES], defs={ES["id"]: {"eventstream.json": json.dumps({"destinations": [
        {"type": "Eventhouse", "properties": {"itemId": KDB["id"]}}]})}}, schedules={}, runs={}, sql={})
    assert "R4" not in rules(sw.workspace_sweep(fed, "ws", 30, now=NOW))


def test_r4_is_not_checked_when_the_kql_databases_cannot_be_read():
    out = sw.workspace_sweep(shop(items=[EH, KDB], kql=RuntimeError("HTTP 403"), schedules={}, runs={}, sql={}),
                             "ws", 30, now=NOW)
    assert "R4" not in rules(out)
    assert {"rule": "R4", "why": "which KQL databases belong to which eventhouse could not be read."} in out["not_checked"]
    assert out["not_read"][0]["read"] == "kql_databases"


# ------------------------------------------------------------------ R5 ---------------------------------------------------

def test_hours_with_no_run_refresh_or_statement_are_r5():
    office = FakeSQL(qi_rows(hours=range(8, 18), weekdays_only=True, program="Microsoft SQL Server Management Studio"))
    r = shop(items=[LH, EP, NB], sql={LH["id"]: office})                       # a nightly run at 02:00 and office hours
    [r5] = [f for f in sw.workspace_sweep(r, "ws", 30, now=NOW)["findings"] if f["rule"] == "R5"]
    assert (r5["class"], r5["basis"]) == ("C", "indication")
    assert r5["evidence"]["idle_hours_utc"] == ["03:00-08:00", "18:00-02:00"]
    assert r5["evidence"]["hours_a_week_without_activity"] == 13 * 7 and r5["frees"]["hours_a_week"] == 91
    assert "Capacity.Read.All" in r5["not_checked"] and "pauses nothing" in r5["next_step"]
    assert r5["frees"]["money"] == sw.NO_MONEY and "77 of 168 hours" in r5["frees"]["arithmetic"]


def test_r5_is_not_concluded_when_an_endpoint_refuses_or_the_cap_cuts():
    refused = sw.workspace_sweep(shop(items=[LH, EP, NB], sql={LH["id"]: FakeSQL(refuse=True)}), "ws", 30, now=NOW)
    assert "R5" not in rules(refused) and "R1" not in rules(refused)
    assert [n["read"] for n in refused["not_read"]] == ["query_insights"] and refused["not_read"][0]["reason"] == "no_access"
    assert any(n.get("rule") == "R5" and "not every SQL endpoint" in n["why"] for n in refused["not_checked"] if isinstance(n, dict))
    assert refused["read"]["statements_run"] == 1                              # the refused statement was sent
    many = [{"id": f"aaaaaaaa-0000-0000-0000-0000000001{k:02d}", "type": "Lakehouse", "displayName": f"lh_{k}"}
            for k in range(sw.MAX_ENDPOINTS + 1)]
    cut = sw.workspace_sweep(shop(items=many, schedules={}, runs={}, sql={}), "ws", 30, now=NOW)
    assert cut["read"]["endpoints_queried"] == [f"lh_{k}" for k in range(sw.MAX_ENDPOINTS)]
    assert any(f"{sw.MAX_ENDPOINTS} by type and name were read" in c for c in cut["cannot_see"]) and "R5" not in rules(cut)


# ------------------------------------------------------------------ R6, R7 -------------------------------------------------

def test_two_notebooks_with_the_same_definition_are_r7():
    [r7] = [f for f in sw.workspace_sweep(shop(), "ws", 30, now=NOW)["findings"] if f["rule"] == "R7"]
    assert r7["items"] == [] and r7["same_definition"] == [{"type": "Notebook", "items": [
        {"name": "prep_a", "id": PREP_A["id"], "schedule": "none enabled"},
        {"name": "prep_b", "id": PREP_B["id"], "schedule": "none enabled"}]}]
    assert r7["evidence"]["compared"]["not_compared"] == 0
    both_on = shop(schedules={NB["id"]: DAILY, PREP_A["id"]: DAILY, PREP_B["id"]: DAILY})
    assert "R7" not in rules(sw.workspace_sweep(both_on, "ws", 30, now=NOW))


def test_default_models_are_r6_to_check_and_last():
    out = sw.workspace_sweep(shop(), "ws", 30, now=NOW)
    r6 = out["findings"][-1]
    assert (r6["rule"], r6["class"], r6["basis"]) == ("R6", "D", "to check")
    assert r6["items"] == [{"name": "shop_lh", "type": "SemanticModel", "id": DEFAULT_SM["id"],
                            "of": {"name": "shop_lh", "type": "Lakehouse"}}]
    assert "Sync the default Power BI semantic model" in r6["next_step"]


# ------------------------------------------------------------------ the way there, the page, the listing --------------------

def test_the_next_steps_name_cost_sweep_only_with_the_switch_on(monkeypatch):
    args = {"workspace": "shop_ws", "source": "shop_lh", "schema": "shop"}
    monkeypatch.delenv(sw.FLAG, raising=False)
    assert [m["step"] for m in after_create.next_steps("semantic_model", args, {}, "shop_model")["more"]] == ["dbt"]
    monkeypatch.setenv(sw.FLAG, "1")
    more = after_create.next_steps("semantic_model", args, {}, "shop_model")["more"]
    assert [m["step"] for m in more] == ["dbt", "cost"]
    assert 'cost_sweep with workspace="shop_ws"' in more[1]["ask"] and "tool" not in more[1]


def test_the_public_page_and_the_listing():
    page = (ROOT / "docs" / "COST-SWEEP.md").read_text(encoding="utf-8")
    assert page.startswith("# ") and "cost_sweep" in page and "KRUSGRAPH_SWEEP=1" in page
    for rule in ("R1", "R2", "R3", "R4", "R5", "R6", "R7"):
        assert f"| {rule}" in page, rule
    code = (ROOT / "fabric_backend" / "sweep_readers.py").read_text(encoding="utf-8")
    for text in (page, code):
        assert "kill" not in text.lower()
    assert "Krusgraph Sweep" not in page                    # no brand before the trademark search (SW1-6)
    assert "COST-SWEEP.md" in (ROOT / "docs" / "CAPACITY-COST.md").read_text(encoding="utf-8")
    assert "cost_sweep" not in tool_listing.DEFAULT and len(tool_listing.DEFAULT) == 16
