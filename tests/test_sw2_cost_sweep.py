"""SW2 (Krusgraph Sweep, first build): cost_sweep, who reads a SQL endpoint, from Query Insights. Read-only.

Query Insights is faked with SQLite: an attached database named `queryinsights` holds `exec_requests_history` with
synthetic rows (invented logins on example.com and invented program names), and the module's T-SQL runs on it after
four textual swaps (the date and hour functions, TOP and LEFT). Covered: a steady background reader without a login,
a user pattern, both together, an empty window, a refused read (no permission), Krusgraph's own rows, the masking of
literals in command texts, and that the tool is registered only with KRUSGRAPH_SWEEP=1 and never in the default
listing. Nothing reaches the
network."""
from __future__ import annotations

import json
import os
import re
import sqlite3
import subprocess
import sys
from datetime import datetime, timedelta, timezone

import pytest

from fabric_backend import server, sweep_readers as sw, tool_listing, tool_status

NOW = datetime(2026, 12, 1, 9, 30, tzinfo=timezone.utc)
ITEM = {"id": "11111111-2222-3333-4444-555555555555", "type": "Lakehouse", "displayName": "shop_lh",
        "sql_host": "x.datawarehouse.fabric.microsoft.com", "sql_db": "shop_lh"}
COLUMNS = ("distributed_statement_id", "start_time", "end_time", "login_name", "program_name", "query_hash", "label",
           "allocated_cpu_time_ms", "total_elapsed_time_ms", "command", "status")


def for_sqlite(sql: str) -> str:
    """The module's T-SQL as SQLite runs it: the date and hour functions, and TOP and LEFT, swapped; nothing else."""
    sql = sql.replace("CAST(start_time AS date)", "date(start_time)")
    sql = sql.replace("DATEPART(hour, start_time)", "CAST(strftime('%H', start_time) AS integer)")
    sql = re.sub(r"TOP \(\d+\) ", "", sql)
    return re.sub(r"CAST\(LEFT\(command, (\d+)\) AS varchar\(\d+\)\)", r"substr(command, 1, \1)", sql)


class FakeQueryInsights:
    """A DB-API-like `execute` over SQLite, as platforms/fabric.connect returns: one statement in, a list of dicts out."""

    def __init__(self, rows):
        self.con = sqlite3.connect(":memory:")
        self.con.execute("ATTACH DATABASE ':memory:' AS queryinsights")
        self.con.execute(f"CREATE TABLE queryinsights.exec_requests_history ({', '.join(COLUMNS)})")
        self.con.executemany(f"INSERT INTO queryinsights.exec_requests_history VALUES ({','.join('?' * len(COLUMNS))})", rows)
        self.statements: list[str] = []
        self.closed = False

    def __call__(self, sql: str):
        self.statements.append(sql)
        cur = self.con.execute(for_sqlite(sql))
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]

    def close(self):
        self.closed = True


def _row(n, at: datetime, login, program, qhash, cpu, elapsed, command, label=None):
    end = at + timedelta(milliseconds=elapsed)
    return (f"stmt-{n}", at.strftime("%Y-%m-%dT%H:%M:%S"), end.strftime("%Y-%m-%dT%H:%M:%S"), login, program, qhash, label,
            cpu, elapsed, command, "Succeeded")


def background(first: datetime, days: int, per_hour: int = 2, login=None, program="BackgroundApp"):
    """A steady reader: per_hour statements in every hour of every day, weekends included, no login by default."""
    rows, n = [], 0
    for d in range(days):
        for h in range(24):
            for k in range(per_hour):
                at = first.replace(tzinfo=None) + timedelta(days=d, hours=h, minutes=7 + 20 * k)
                rows.append(_row(f"bg{n}", at, login, program, "0xBACK01", 120, 300,
                                 "SELECT COUNT(*) FROM dbo.orders WHERE order_date >= '2026-11-08' AND status = 7"))
                n += 1
    return rows


def user(first: datetime, login="alice@example.com", program="Microsoft SQL Server Management Studio - Query"):
    """A person: a few statements in office hours on three weekdays."""
    rows, n = [], 0
    for d in (0, 1, 3):
        for h in (9, 10, 14):
            at = first.replace(tzinfo=None) + timedelta(days=d, hours=h, minutes=12)
            rows.append(_row(f"u{login}{n}", at, login, program, "0xUSER01", 900, 2500,
                             "SELECT TOP 100 * FROM dbo.customers WHERE name = N'Alpha AB'", label="adhoc"))
            n += 1
    return rows


MONDAY = datetime(2026, 11, 16, tzinfo=timezone.utc)          # a Monday inside the 30-day window before NOW


# ------------------------------------------------------------------ the rule -------------------------------------------

def test_a_steady_background_pattern_without_a_login_is_r1():
    fake = FakeQueryInsights(background(datetime(2026, 11, 8, tzinfo=timezone.utc), 23))
    out = sw.sweep(fake, ITEM, 30, now=NOW)
    assert out["window"] == {"from": "2026-11-01T09:30:00Z", "to": "2026-12-01T09:30:00Z", "days": 30}
    assert out["read"]["statements_run"] == 2 == len(fake.statements)
    for sql in fake.statements:                                  # read-only: one SELECT on the one view
        assert sql.startswith("SELECT TOP (") and "FROM queryinsights.exec_requests_history WHERE" in sql
        assert not re.search(r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|EXEC|MERGE|TRUNCATE)\b", sql, re.I)
    [r] = out["readers"]
    assert (r["login_name"], r["program_name"], r["kind"], r["pattern"]) == ("(no login)", "BackgroundApp", "no_login", "steady")
    assert r["statements"] == 23 * 48 and r["statements_per_day"] == 48.0 and r["days_with_statements"] == 23
    assert r["cpu_seconds"] == round(23 * 48 * 0.12, 1) and r["cpu_seconds_per_day"] == 5.8
    assert r["elapsed_seconds"] == round(23 * 48 * 0.3, 1)
    assert r["first_seen"] == "2026-11-08T00:07:00" and r["last_seen"] == "2026-11-30T23:27:00"
    assert r["hours_of_day_with_statements"] == 24 and r["weekend_days_with_statements"] == 7
    assert r["statements_by_hour_utc"] == [46] * 24
    assert r["per_day"][0] == {"day": "2026-11-08", "statements": 48, "cpu_seconds": 5.8, "elapsed_seconds": 14.4}
    [f] = out["findings"]
    assert (f["rule"], f["title"], f["class"], f["basis"]) == ("R1", "Background load with no users", "A", "counted")
    assert f["evidence"]["share_of_statements"] == 1.0 and f["evidence"]["other_user_readers"] == 0
    assert f["frees"]["statements_per_day"] == 48.0 and f["frees"]["money"] == sw.NO_MONEY
    assert "connects without a login, program BackgroundApp, then" in f["next_step"] and "changes nothing" in f["next_step"]
    assert f["not_checked"] and f["cannot_see"]
    [s] = f["evidence"]["heaviest_shapes"]
    assert s["query_hash"] == "0xBACK01" and s["statements"] == 23 * 48
    assert s["command_shape"] == "SELECT COUNT(*) FROM dbo.orders WHERE order_date >= ? AND status = ?"
    assert out["summary"]["no_login_readers"] == 1 and out["summary"]["user_readers"] == 0
    assert any("Run by System" in c for c in out["cannot_see"]) and any("not CU" in c for c in out["cannot_see"])
    assert any("program_name Krusgraph" in c for c in out["cannot_see"])        # none of Krusgraph's own in this window
    assert sw.sweep(FakeQueryInsights(background(datetime(2026, 11, 8, tzinfo=timezone.utc), 23)), ITEM, 30, now=NOW) == out


def test_a_user_pattern_is_not_r1_and_keeps_its_login():
    fake = FakeQueryInsights(user(MONDAY))
    out = sw.sweep(fake, ITEM, 30, now=NOW)
    assert out["findings"] == []
    [r] = out["readers"]
    assert (r["login_name"], r["kind"], r["pattern"]) == ("alice@example.com", "user", "occasional")
    assert r["statements"] == 9 and r["days_with_statements"] == 3 and r["hours_of_day_with_statements"] == 3
    assert r["weekend_days_with_statements"] == 0 and r["cpu_seconds"] == 8.1
    [s] = out["shapes"]
    assert s["label"] == "adhoc" and s["command_shape"] == "SELECT TOP ? * FROM dbo.customers WHERE name = ?"
    assert "Alpha AB" not in json.dumps(out)                                    # never a value from a command


def test_background_next_to_a_user_is_still_r1_and_counts_the_user():
    rows = background(datetime(2026, 11, 8, tzinfo=timezone.utc), 23) + user(MONDAY)
    out = sw.sweep(FakeQueryInsights(rows), ITEM, 30, now=NOW)
    assert [r["kind"] for r in out["readers"]] == ["no_login", "user"]        # heaviest CPU first
    [f] = out["findings"]
    assert f["evidence"]["other_user_readers"] == 1 and f["evidence"]["share_of_statements"] == round(1104 / 1113, 3)
    assert [x["program_name"] for x in f["readers"]] == ["BackgroundApp"]
    assert out["summary"] == {"statements": 1113, "cpu_seconds": 140.6, "elapsed_seconds": 353.7, "readers": 2,
                              "user_readers": 1, "no_login_readers": 1, "krusgraph_statements": 0, "steady_readers": 1}


def test_the_steady_test_needs_weekends_most_days_and_most_hours():
    first = datetime(2026, 11, 9, tzinfo=timezone.utc)                    # Monday
    weekdays = [r for r in background(first, 14) if datetime.fromisoformat(r[1]).weekday() < 5]
    out = sw.sweep(FakeQueryInsights(weekdays), ITEM, 30, now=NOW)
    assert out["readers"][0]["pattern"] == "occasional" and out["findings"] == []
    office = [r for r in background(first, 14) if 6 <= datetime.fromisoformat(r[1]).hour < 22]   # 16 of 24 hours
    assert sw.sweep(FakeQueryInsights(office), ITEM, 30, now=NOW)["findings"] == []
    two_days = background(first, 2)                                       # fewer than STEADY_MIN_DAYS
    assert sw.sweep(FakeQueryInsights(two_days), ITEM, 30, now=NOW)["findings"] == []


def test_many_logins_from_many_programs_are_not_r1_but_two_logins_are():
    first = datetime(2026, 11, 8, tzinfo=timezone.utc)
    three = sum((background(first, 10, 1, login=f"app{i}@example.com", program=f"App{i}") for i in range(3)), [])
    assert sw.sweep(FakeQueryInsights(three), ITEM, 30, now=NOW)["findings"] == []
    two = sum((background(first, 10, 1, login=f"app{i}@example.com", program=f"App{i}") for i in range(2)), [])
    [f] = sw.sweep(FakeQueryInsights(two), ITEM, 30, now=NOW)["findings"]
    assert len(f["readers"]) == 2
    one_program = sum((background(first, 10, 1, login=f"app{i}@example.com", program="Sync") for i in range(3)), [])
    assert len(sw.sweep(FakeQueryInsights(one_program), ITEM, 30, now=NOW)["findings"]) == 1


def test_krusgraph_s_own_statements_are_told_apart():
    rows = user(MONDAY, login="gustav@example.com", program="Krusgraph")
    out = sw.sweep(FakeQueryInsights(rows), ITEM, 30, now=NOW)
    assert out["readers"][0]["kind"] == "krusgraph" and out["summary"]["krusgraph_statements"] == 9
    assert not any("program_name Krusgraph" in c for c in out["cannot_see"])
    steady = background(datetime(2026, 11, 8, tzinfo=timezone.utc), 10, 1, login="svc@example.com", program="Krusgraph")
    [f] = sw.sweep(FakeQueryInsights(steady), ITEM, 30, now=NOW)["findings"]
    assert f["next_step"].startswith("These are Krusgraph's own statements")


def test_an_empty_window_says_so_and_states_nothing():
    old = background(datetime(2026, 10, 1, tzinfo=timezone.utc), 5)          # before the window
    out = sw.sweep(FakeQueryInsights(old), ITEM, 30, now=NOW)
    assert out["readers"] == [] and out["findings"] == [] and out["shapes"] == []
    assert out["summary"]["statements"] == 0 and out["summary"]["readers"] == 0
    assert "No statement in Query Insights" in out["empty"] and "System load" in out["empty"]
    assert out["read"]["statements_run"] == 2 and out["cannot_see"][:len(sw.CANNOT_SEE)] == list(sw.CANNOT_SEE)
    short = sw.sweep(FakeQueryInsights(background(datetime(2026, 11, 1, tzinfo=timezone.utc), 23)), ITEM, 3, now=NOW)
    assert short["window"]["days"] == 3 and short["readers"] == []          # the rows end on 23 November
    assert sw.window(0, NOW)[2] == 1 and sw.window(90, NOW)[2] == 30


def test_command_shapes_mask_every_literal():
    assert sw.command_shape("SELECT * FROM t WHERE a = 'it''s' AND b = N'x' AND c = -1.5 AND d IN (1, 2)\n  AND e = "
                            "'0f8fad5b-d9cb-469f-a165-70867728950e' AND t2.col3 = 4") == (
        "SELECT * FROM t WHERE a = ? AND b = ? AND c = ? AND d IN (?, ?) AND e = ? AND t2.col3 = ?")
    assert sw.command_shape(None) == "" and len(sw.command_shape("SELECT " + "x, " * 200)) == 201


def test_command_shape_masks_a_literal_cut_off_by_the_command_limit():
    # REV: Query Insights' command is read as LEFT(command, COMMAND_CHARS), so a literal can be cut before its closing
    # quote; the rest of the statement after its opening quote is a value and is masked too
    cut = ("SELECT * FROM dbo.customers WHERE name = 'Alpha AB Holding" )
    assert sw.command_shape(cut) == "SELECT * FROM dbo.customers WHERE name = ?"
    assert sw.command_shape("SELECT 1 WHERE a = 'x' AND b = N'Beta AB") == "SELECT ? WHERE a = ? AND b = ?"
    assert "Alpha" not in sw.command_shape("SELECT 1\n WHERE a = 'it''s Alpha\n AB")


# ------------------------------------------------------------------ the tool ---------------------------------------------

@pytest.fixture()
def hosted(monkeypatch):
    """server.cost_sweep against a fake Query Insights; the rows are relative to the real clock."""
    state = {"item": dict(ITEM), "fake": None}
    monkeypatch.setattr(server, "_headers", lambda ctx: {"Authorization": "Bearer x"})
    monkeypatch.setattr(server, "_workspace_id", lambda workspace, headers: workspace)
    monkeypatch.setattr(server, "_resolve_source", lambda workspace, source, headers: state["item"])
    monkeypatch.setattr(server.auth, "sql", lambda ctx: "sql-token")
    monkeypatch.setattr(server, "_execute_factory", lambda item, token: state["fake"])
    return state


def test_the_tool_answers_by_name_and_closes_its_connection(hosted):
    today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    hosted["fake"] = FakeQueryInsights(background(today - timedelta(days=12), 10) + user(today - timedelta(days=9)))
    out = json.loads(server.cost_sweep("ws-1", "shop_lh"))
    assert out["source"] == {"name": "shop_lh", "type": "Lakehouse"} and out["findings"][0]["rule"] == "R1"
    assert "nothing was changed" in out["note"] and hosted["fake"].closed
    hosted["fake"] = FakeQueryInsights([])
    out = json.loads(server.cost_sweep("ws-1", "shop_lh", days=7))
    assert out["window"]["days"] == 7 and out["readers"] == [] and "empty" in out


def test_no_permission_is_said_in_words(hosted):
    class ProgrammingError(Exception):
        pass

    class Refused(FakeQueryInsights):
        def __call__(self, sql):
            raise ProgrammingError("('42000', \"[42000] [Microsoft][ODBC Driver 18 for SQL Server][SQL Server]The SELECT "
                                   "permission was denied on the object 'exec_requests_history', database 'shop_lh', schema "
                                   "'queryinsights'. (229) (SQLExecDirectW)\")")
    hosted["fake"] = Refused([])
    out = json.loads(server.cost_sweep("ws-1", "shop_lh"))
    assert out["kind"] == "no_access" and "Nothing was read" in out["error"] and "Contributor" in out["hint"]
    assert out["cannot_see"] and hosted["fake"].closed

    class Other(FakeQueryInsights):
        def __call__(self, sql):
            raise ProgrammingError("[SQL Server] Login failed for user '<token-identified principal>'. (18456)")
    hosted["fake"] = Other([])
    out = json.loads(server.cost_sweep("ws-1", "shop_lh"))
    assert out["kind"] == "sql_sign_in"                                        # the usual answer for every other error


def test_a_fabric_sql_database_has_no_query_insights(hosted):
    hosted["item"] = {**ITEM, "type": "SQLDatabase", "displayName": "orders_db"}
    out = json.loads(server.cost_sweep("ws-1", "orders_db"))
    assert out["kind"] == "unsupported" and "no Query Insights" in out["error"]


def _listed(env: dict) -> dict:
    """tools/list in a fresh interpreter (registration is decided at import): name -> (read_only, properties)."""
    code = ("import asyncio, json; from fabric_backend import server; print(json.dumps({t.name: [t.annotations.read_only_hint, "
            "sorted(t.input_schema['properties'])] for t in asyncio.run(server.mcp.list_tools())}))")
    full = {k: v for k, v in os.environ.items() if k not in (sw.FLAG, tool_listing.ADVANCED)} | env
    out = subprocess.run([sys.executable, "-c", code], env=full, capture_output=True, text=True, check=True)
    return json.loads(out.stdout.strip().splitlines()[-1])


def test_registered_only_when_the_operator_switches_it_on_and_never_in_the_default_listing():
    assert "cost_sweep" not in tool_listing.DEFAULT and len(tool_listing.DEFAULT) == 16
    assert "cost_sweep" not in _listed({tool_listing.ADVANCED: "1"})         # off by default: every count stays
    assert "cost_sweep" not in _listed({sw.FLAG: "1"})                       # on: still not in the default listing
    on = _listed({sw.FLAG: "1", tool_listing.ADVANCED: "1"})
    assert on["cost_sweep"] == [True, ["days", "source", "workspace"]]
    assert "cost_sweep" not in tool_status.STATUS and tool_status.experimental("cost_sweep")   # the docs' table stays as it is
    assert sw.on({sw.FLAG: "yes"}) and not sw.on({})
