"""DBPATH1 (27 December 2026): the declared keys and links of a SQL Server or PostgreSQL export, counted in the customer's
own database before the move, behind KRUSGRAPH_DB_EXPORT (off by default; off and the tools listing unchanged is tested
in test_dbexp1_db_export.py, which runs the same answers with the switch off and on).

tests/fixtures/dbpath1/count16.sql is an invented schema with planted orphans, duplicates and NULLs; count16.json is what
the export script printed for it and counts16.txt what the counting script printed, both on PostgreSQL 16.16. The tests
run no SQL against a server. counts16.txt was recorded again by round DBRUN3, which changed the script's text; what SQL
Server 2022 printed is in test_dbrun3_count.py.
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
import sqlglot
from sqlglot import exp

from fabric_backend import mcp_server, migration_tools as mt
from fabric_backend.migrate import dbcount as dc
from fabric_backend.migrate import dbexport as dbx
from fabric_backend.migrate import plan_migration

ROOT = Path(__file__).resolve().parent.parent
FIX = ROOT / "tests" / "fixtures" / "dbpath1"
EXPORT, COUNTS = FIX / "count16.json", FIX / "counts16.txt"
MS = ROOT / "tests" / "fixtures" / "dbexp1" / "sqlserver2022.json"
SCRIPT_SHA = "db7d5b72449bc867a77d986d5accde5296e07762ef1d6bc3e96b1a97bd81f755"     # the script that was run
# What count16.sql plants: (rows, NULLs, repeated rows) per key and (rows with a value, orphans) per link.
KEYS = {"customers": (100, 0, 0), "orders": (520, 0, 0), "order_lines": (1500, 0, 0), "shipments": (200, 0, 0), "payments": (300, 2, 5),
        "suppliers": (40, 4, 0), "employees": (60, 0, 0), "Kund's Rader": (80, 0, 0)}
LINKS = {("orders", "customer_id"): (500, 7), ("order_lines", "order_id"): (1500, 0), ("shipments", "order_id,line_no"): (190, 3),
         ("shipments", "order_id"): (195, 0), ("payments", "order_id"): (300, 0), ("employees", "manager_id"): (59, 0),
         ("Kund's Rader", "Kund Nr"): (80, 0)}


@pytest.fixture(autouse=True)
def on(monkeypatch):
    monkeypatch.setenv(dbx.ENV, "1")


def _doc(path=EXPORT) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _text() -> str:
    return COUNTS.read_text(encoding="utf-8")


def _plan(doc=None, counts=None, source="postgres", schema="shop", **kw) -> dict:
    return plan_migration(json.dumps(doc if doc is not None else _doc()), source, schema, counts=counts, **kw)["report"]


def _count(**kw) -> dict:
    return _plan(**kw)["count_before_move"]


def _part(c: dict, part: str) -> dict:
    return next(e for e in c["keys"] + c["links"] if e["part"] == part)


def _line(part: str) -> str:
    return next(x for x in _text().splitlines() if f"|{part}|" in x)


# ------------------------------------------------------------------ against the planted truth ----------------------

def test_the_recorded_result_against_the_planted_truth():
    c = _count(counts=_text())
    assert c["result"] == "read" and c["findings"] == []
    for table, (rows, nulls, repeated) in KEYS.items():
        e = next(x for x in c["keys"] if x["table"] == table)
        assert e["counted"] == {"rows": rows, "nulls": nulls, "distinct": rows - nulls - repeated, "duplicates": repeated}, table
        assert e["status"] == ("broken" if nulls + repeated else "holds"), table
        assert e.get("rows_broken") == (nulls + repeated or None)
    for (table, cols), (filled, orphans) in LINKS.items():
        e = next(x for x in c["links"] if (x["source"], ",".join(x["source_cols"])) == (table, cols))
        assert e["counted"] == {"rows_with_value": filled, "orphans": orphans} and e["status"] == ("broken" if orphans else "holds"), table
    assert c["counts"] == {"holds": 11, "broken": 4, "not_counted": 3}
    assert {(e.get("table") or e.get("source")) for e in c["keys"] + c["links"] if e["status"] == "not_counted"} == {"notes", "secrets"}
    assert "7 rows of 500 with a value find no row in customers" in _part(c, "l5")["says"]
    assert "5 rows that repeat a key another row already has and 2 rows without a value in the key, of 300 rows" in _part(c, "t7")["says"]


def test_a_broken_link_reaches_the_manual_list_and_the_declared_status():
    before, after = _plan(), _plan(counts=_text())
    new = [x for x in after["manual"] if x not in before["manual"]]
    assert len(new) == 4 and any(x.startswith("orders(customer_id) -> customers: counted and broken: 7 rows") for x in new)
    assert before["count_before_move"]["result"] == "none" and before["count_before_move"]["counts"]["not_counted"] == 18
    assert before["count_before_move"]["broken"] == []


def test_estimates_are_never_given_as_counts():
    for counts in (None, _text()):
        c = _count(counts=counts)
        for t in c["tables"]:
            assert t["estimated_rows"] == {"order_lines": 1500, "orders": 520}.get(t["table"], t["estimated_rows"])
            if "not_counted" in t:
                assert t["counted_rows"] is None
        if counts is None:
            assert all(t["counted_rows"] is None and t["not_counted"] for t in c["tables"])
            assert not any("counted" in e for e in c["keys"] + c["links"])
    doc = _doc()                                                     # another estimate changes no count and no binding
    for t in doc["tables"]:
        t["row_count"] = 7
    c = _count(doc=doc, counts=_text())
    assert c["result"] == "read" and next(t for t in c["tables"] if t["table"] == "orders") == {
        "table": "orders", "counted_rows": 520, "estimated_rows": 7}


# ------------------------------------------------------------------ the script -------------------------------------

def test_the_postgres_script_is_the_one_that_was_run():
    s = _count()["script"]
    assert hashlib.sha256(s["sql"].encode("utf-8")).hexdigest() == SCRIPT_SHA
    assert SCRIPT_SHA[:12] in (ROOT / "docs" / "DB-EXPORT.md").read_text(encoding="utf-8")
    assert s["run_by_krusgraph"].startswith("on PostgreSQL 16") and s["run"] in s["sql"]


def _statements(engine: str, sql: str) -> list[str]:
    if engine == "postgres":
        assert sql.count("BEGIN TRANSACTION READ ONLY;") == sql.count("COMMIT;")
        body = re.sub(r"^(BEGIN TRANSACTION READ ONLY;|COMMIT;)$", "", sql, flags=re.M)
        return [s.sql(dialect="postgres") for s in sqlglot.parse(body, read="postgres") if s and not isinstance(s, (exp.Set, exp.Command))]
    out = []
    for batch in re.split(r"^GO$", sql, flags=re.M):
        if not batch.strip():
            continue
        g = re.fullmatch(r"\s*(?:(?:--[^\n]*)?\n)*SET NOCOUNT ON; SET LOCK_TIMEOUT 5000; SET DEADLOCK_PRIORITY LOW;\nBEGIN TRY\n"
                         r"EXEC sys\.sp_executesql N'((?:[^']|'')*);';\nEND TRY\nBEGIN CATCH\n(.*);\nEND CATCH;\s*", batch, flags=re.S)
        assert g, batch
        out += [g.group(1).replace("''", "'"), g.group(2)]
    return out


@pytest.mark.parametrize("engine, path, schema", [("postgres", EXPORT, "shop"), ("sqlserver", MS, "sales")])
def test_each_part_is_one_select_that_returns_numbers_only(engine, path, schema):
    s = _count(doc=_doc(path), source=engine, schema=schema, count_options={"max_rows": None})["script"]
    dialect = {"postgres": "postgres", "sqlserver": "tsql"}[engine]
    text = _statements(engine, s["sql"])
    assert len(text) >= len(s["parts"]) + 1 and not s["apart"]
    for t in text:
        tree = sqlglot.parse_one(t, read=dialect)
        assert isinstance(tree, exp.Select)
        assert not list(tree.find_all(exp.Insert, exp.Update, exp.Delete, exp.Create, exp.Drop, exp.Into, exp.Command))
        assert len(tree.expressions) == 1 and tree.expressions[0].alias == "krusgraph_count"
        # the one text column: fixed text and numbers. A table's own column never reaches it, only c.n, c.nn, c.d and c.o.
        own = {c.name for c in tree.expressions[0].find_all(exp.Column) if c.table == "c"} - {"name", "max_length", "precision", "scale", "object_id"}
        assert own <= {"n", "nn", "d", "o"}
    if engine == "sqlserver":
        assert "on SQL Server 2022 only" in s["sql"] and s["run_by_krusgraph"].startswith("on SQL Server 2022")
        for x in ("SET LOCK_TIMEOUT 5000;", "SET DEADLOCK_PRIORITY LOW;", "OPTION (MAXDOP 1, MAX_GRANT_PERCENT = 10)", "COUNT_BIG(*)"):
            assert x in s["sql"]
        assert "COUNT(*) AS n" not in s["sql"] and "NOLOCK" not in s["sql"]
    else:
        n = len(s["parts"]) + 1
        assert s["sql"].count("SET LOCAL statement_timeout = '5min'") == s["sql"].count("SET LOCAL row_security = off") == n


def test_every_part_says_what_it_reads_and_that_the_size_is_an_estimate():
    s = _count()["script"]
    assert len(s["parts"]) == 18 and all("reads " in p["cost"] and "estimate, not a count" in p["cost"] for p in s["parts"])
    assert "READS THE TABLES" in s["sql"] and "quiet hour" in s["sql"]
    assert "twice and joins it to itself" in next(p for p in s["parts"] if p["part"] == "l1")["cost"]


def test_large_tables_are_apart_and_a_table_can_be_skipped():
    doc = _doc()
    next(t for t in doc["tables"] if t["table_name"] == "order_lines")["row_count"] = 50_000_000
    s = _count(doc=doc)["script"]
    apart = {x["of"] for x in s["apart"]}
    assert apart == {"order_lines(order_id, line_no)", "order_lines(order_id) -> orders", "shipments(order_id, line_no) -> order_lines"}
    assert all(x["sql"].count("BEGIN TRANSACTION READ ONLY;") == 1 and '"order_lines"' in x["sql"] for x in s["apart"])
    assert '"shop"."order_lines"' not in s["sql"] and "order_lines" not in " ".join(x["of"] for x in s["parts"])
    assert not _count(doc=doc, count_options={"max_rows": None})["script"]["apart"]
    s = _count(count_options={"skip": ["Order_Lines"]})["script"]
    assert {x["of"] for x in s["left_out"]} == apart and all(x["why"] == "left out on request" for x in s["left_out"])
    with pytest.raises(dc.CountError, match="tables to skip that the export does not have: nope"):
        _count(count_options={"skip": ["nope"]})


def test_the_parts_keep_their_numbers_whatever_is_left_out():
    whole = {p["part"]: p["of"] for p in _count()["script"]["parts"]}
    some = {p["part"]: p["of"] for p in _count(count_options={"skip": ["orders"]})["script"]["parts"]}
    assert some and all(whole[k] == v for k, v in some.items())


def test_skip_enforced_keeps_what_the_engine_does_not_enforce_for_every_row():
    s = _count(count_options={"skip_enforced": True})["script"]
    kept = {x["of"] for x in s["parts"]}
    assert "orders(customer_id) -> customers" in kept and "customers(customer_id)" not in kept
    assert "suppliers(supplier_code)" in kept                         # UNIQUE is enforced, but it lets NULL in


def test_quotes_are_escaped_and_a_name_a_script_cannot_carry_is_left_out():
    sql = _count()["script"]["sql"]
    assert '"Kund\'s Rader"' in sql and "to_regclass('\"shop\".\"Kund''s Rader\"')" in sql
    for bad, why in (("or\nders", "control character"), ("or$(x)", "sqlcmd")):
        doc = json.loads(json.dumps(_doc()).replace('"payments"', json.dumps(bad)))
        s = _count(doc=doc)["script"]
        assert any(why in x["why"] for x in s["left_out"]) and bad not in s["sql"]
    doc = json.loads(json.dumps(_doc()).replace('"payments"', json.dumps('x"; DROP TABLE y; --')))
    s = _count(doc=doc)["script"]
    assert '"x""; DROP TABLE y; --"' in s["sql"]
    assert len(_statements("postgres", s["sql"])) == len(s["parts"]) + 1


# ------------------------------------------------------------------ the reader -------------------------------------

@pytest.mark.parametrize("text, why", [
    ("customer 8812 Alpha AB\n" * 2, "line 1: not a line"),
    (_text() + "SE556677-8899\n", "line 17: not a line"),
    (_text().replace("orphans=7", "orphans=7|name=Alpha"), "not a line"),
    (_text().replace("orphans=7", "orphans=-7"), "not a line"),
    (_text().replace("|filled=500|orphans=7|end=1", "|filled=500|end=1"), "does not have the numbers"),
    (_text().replace("filled=500", "filled=5"), "more rows without a parent than rows with a value"),
    (_text().replace("rows=40|nulls=4", "rows=30|nulls=4"), "more NULLs and distinct values than rows"),
    (_text().replace("shape=1|rows=40", "shape=9|rows=40"), "not 1, 0 or 2"),
    (_text() + _text().replace("orphans=7", "orphans=8"), "twice with different numbers"),
    ("krusgraph_count\n---\n", "no result line"),
    ("", "no result line"),
    ("krusgraph-count-2|" + "x" * dc.MAX_BYTES, "over"),
])
def test_anything_else_than_the_result_is_refused_and_never_quoted(text, why):
    with pytest.raises(dc.CountError, match=why) as e:
        dc.read(text)
    for word in ("8812", "Alpha", "556677"):
        assert word not in str(e.value)


def test_what_a_client_prints_around_the_lines_is_read():
    want = dc.read(_text()).lines
    lines = _text().splitlines()
    for text in ("krusgraph_count\n-----\n" + _text() + "(1 row)\n\n(1 rows affected)\nCOMMIT\n", "\ufeff" + _text(), "\r\n".join(lines),
                 "\n".join(f'"{x}"' for x in lines), "\n".join(f"| {x} |" for x in lines),
                 _text() + _text(), "Msg 229, Level 14, State 5, Server x, Line 3\nThe SELECT permission was denied\n" + _text()):
        assert dc.read(text).lines == want
    assert dc.read("Msg 229, Level 14, State 5, Server x, Line 3\nThe SELECT permission was denied\n" + _text()).errors == 1


def test_a_saved_file_is_read_in_utf8_and_utf16_and_text_is_never_a_path(tmp_path):
    for enc in ("utf-8", "utf-8-sig", "utf-16"):
        f = tmp_path / enc
        f.write_bytes(_text().encode(enc))
        assert dc.read(f).lines == dc.read(_text()).lines
    with pytest.raises(dc.CountError, match="no such file"):
        dc.read(tmp_path / "none.txt")
    secret = tmp_path / "secret.txt"
    secret.write_text(_text(), encoding="utf-8")
    with pytest.raises(dc.CountError, match="line 1: not a line"):       # hosted: the caller's text must not open a file
        dc.read(str(secret))
    with pytest.raises(Exception, match="line 1: not a line"):
        mt.plan_answer({"e.json": json.dumps(_doc()), "counts.txt": str(secret)}, "postgres")


# ------------------------------------------------------------------ stale, other, missing --------------------------

def test_a_changed_schema_makes_an_old_result_stale():
    doc = _doc()
    next(c for c in doc["columns"] if c["column_name"] == "name" and c["table_name"] == "customers")["column_name"] = "full_name"
    c = _count(doc=doc, counts=_text())
    assert c["result"] == "stale" and c["counts"] == {"holds": 0, "broken": 0, "not_counted": 18}
    assert "have changed since" in c["findings"][0] and not any("counted" in e for e in c["keys"] + c["links"])


def test_a_result_of_another_database_counts_nothing():
    c = _count(doc={**_doc(), "database": "beta_ab"}, counts=_text())
    assert c["result"] == "other_database" and c["counts"]["not_counted"] == 18 and "another database" in c["findings"][0]
    c = _count(counts=_text().replace("|db=1|", "|db=0|"))             # the right script, run in the wrong database
    assert c["result"] == "other_database" and c["counts"]["not_counted"] == 18
    c = _count(counts=_text().replace(_line("l5"), _line("l5").replace("|db=1|", "|db=0|")))
    assert _part(c, "l5")["status"] == "not_counted" and c["counts"]["holds"] == 11


def test_a_table_changed_after_the_export_is_not_counted_and_the_rest_is():
    text = _text().replace(_line("l5"), _line("l5").replace("shape=1", "shape=0")).replace("layout=1", "layout=0")
    c = _count(counts=text)
    assert "have changed since the export" in _part(c, "l5")["says"] and c["counts"] == {"holds": 11, "broken": 3, "not_counted": 4}
    assert any("export again before you land" in f for f in c["findings"])
    c = _count(counts=_text().replace("tables=10", "tables=12"))
    assert any("12 tables and views, and the export 10" in f for f in c["findings"])
    c = _count(counts=_text().replace("version=160016", "version=170001"))
    assert any("another version (17) than in the export (16)" in f for f in c["findings"])


def test_missing_parts_are_not_counted_and_said():
    text = "\n".join(x for x in _text().splitlines() if "|l5|" not in x and "|h|" not in x)
    c = _count(counts=text)
    assert _part(c, "l5")["status"] == "not_counted" and "no line in the result" in _part(c, "l5")["says"]
    assert any(f.startswith("part h ") for f in c["findings"]) and c["counts"]["holds"] == 11


def test_an_empty_table_and_a_link_without_values_prove_nothing():
    a, b = _line("t10"), _line("l1")
    text = _text().replace(a, a.split("|rows=")[0] + "|rows=0|nulls=0|distinct=0|end=1").replace(b, b.replace("filled=59", "filled=0"))
    c = _count(counts=text)
    for part in ("t10", "l1"):
        assert _part(c, part)["status"] == "not_counted" and "nothing shows whether" in _part(c, part)["says"]


def test_sql_server_errors_are_a_line_of_their_own():
    doc = _doc(MS)
    c = _count(doc=doc, source="sqlserver", schema="sales")
    tag = re.search(r"krusgraph-count-2\|([0-9a-f]{8}-[0-9a-f]{12})\|", c["script"]["sql"]).group(1)
    c = _count(doc=doc, source="sqlserver", schema="sales",
               counts=f"{dc.MARK}|{tag}|t1|error=1222\n{dc.MARK}|{tag}|l1|error=229\n{dc.MARK}|{tag}|t2|error=8115\n")
    says = {e["part"]: e["says"] for e in c["keys"] + c["links"]}
    assert "locked for more than five seconds" in json.dumps(says) and "may not read the table" in says["l1"]
    assert c["counts"]["holds"] == c["counts"]["broken"] == 0


# ------------------------------------------------------------------ the doors --------------------------------------

def test_hosted_plan_takes_the_result_as_a_second_file(monkeypatch):
    monkeypatch.setenv(mt.ENV, "1")
    files = {"krusgraph-export.json": EXPORT.read_text(encoding="utf-8")}
    a = mt.plan_answer(files, "postgres")
    assert a["count_before_move"]["result"] == "none"
    assert a["next_steps"][0].startswith("Before the move, count in the source")
    b = mt.plan_answer({**files, "krusgraph-counts.txt": _text()}, "postgres")
    assert b["count_before_move"]["counts"] == {"holds": 11, "broken": 4, "not_counted": 3}
    link = next(e for e in b["candidates"]["links"] if e["source"] == "orders")
    assert link["status"] == "declared, counted in the source: broken"
    r = mt.plan_answer({**files, "krusgraph-counts.txt": _text()}, "postgres", report={"date": "2026-12-27"})
    assert r["report_json"]["counted_in_source"]["counts"]["broken"] == 4 and "orders(customer_id) -> customers" in r["report"]
    with pytest.raises(Exception, match="the comparison also needs the totals"):
        mt.check_before(_text())


def test_the_hosted_answer_makes_room_for_the_script_when_it_is_asked_for(monkeypatch):
    files = {"e.json": EXPORT.read_text(encoding="utf-8")}
    size = lambda a: len(json.dumps(a, indent=2, default=str))
    short, full = mt.plan_answer(files, "postgres"), mt.plan_answer(files, "postgres", detail="full")
    s = short["count_before_move"]["script"]
    assert s["sql"] is None and s["parts"] == 18 and 'detail="full" returns it' in s["why_no_sql"] and short["objects"]
    assert hashlib.sha256(full["count_before_move"]["script"]["sql"].encode("utf-8")).hexdigest() == SCRIPT_SHA
    assert size(full) < 60_000 and "declared_status" in full["left_out"]
    counted = mt.plan_answer({**files, "krusgraph-counts.txt": _text()}, "postgres")
    assert len(counted["count_before_move"]["keys"]) == 10 and size(counted) < 70_000
    monkeypatch.setattr(mt, "COUNT_ROOM", 20_000)
    full = mt.plan_answer(files, "postgres", detail="full")
    assert "--count-sql" in full["count_before_move"]["script"]["why_no_sql"] and full["objects"] and "left_out" not in full


def test_the_cli_writes_the_script_and_reads_the_result(tmp_path):
    import os
    env = {k: v for k, v in os.environ.items() if not k.startswith("KRUSGRAPH_")} | {"PYTHONPATH": str(ROOT)}
    cmd = [sys.executable, "-m", "fabric_backend.cli", "migrate", str(EXPORT), "--source", "postgres", "--schema", "shop"]
    off = subprocess.run(cmd[:5] + ["--source", "snowflake", "--count-sql", str(tmp_path)], env=env, cwd=ROOT, capture_output=True, text=True, check=False)
    assert off.returncode == 2 and "--count-sql" in off.stderr
    r = subprocess.run(cmd + ["--count-sql", str(tmp_path), "--count-max-rows", "1000", "--counts", str(COUNTS)], env=env | {dbx.ENV: "1"},
                       cwd=ROOT, capture_output=True, text=True, check=True)
    names = {f.name for f in tmp_path.iterdir()}
    assert names == {"krusgraph-count-postgres.sql", "krusgraph-count-postgres-t5.sql", "krusgraph-count-postgres-l4.sql",
                     "krusgraph-count-postgres-l8.sql"}
    assert "11 of 18 keys and links hold, 4 are broken, 3 are not counted" in r.stdout


def test_the_local_tool_takes_the_result_where_it_takes_a_before_result():
    r = json.loads(mcp_server.plan_migration(str(EXPORT), "postgres", schema="shop", before=str(COUNTS)))
    assert r["count_before_move"]["counts"]["broken"] == 4 and r["count_before_move"]["script"]["sql"].startswith('detail="full"')
