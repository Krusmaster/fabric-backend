"""DBRUN3 (27 December 2026): the counting script of DBPATH1 against what SQL Server 2022 printed for it.

tests/fixtures/dbrun3/count2022.sql is an invented schema with planted orphans, duplicates, NULLs and text values that SQL
Server takes as equal; the files next to it are what the export and the counting script printed on SQL Server 2022
(16.0.4335.5). The tests run no SQL against a server.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import pytest

from fabric_backend import cli
from fabric_backend import migration_tools as mt
from fabric_backend.migrate import dbcount as dc
from fabric_backend.migrate import dbexport as dbx
from fabric_backend.migrate import plan_migration

ROOT = Path(__file__).resolve().parent.parent
FIX = ROOT / "tests" / "fixtures" / "dbrun3"
ERP = ROOT / "tests" / "fixtures" / "dbexp1" / "sqlserver2022.json"
# The scripts that were run. Changed the text? Run it again (count2022.sql says how) and record the results.
SCRIPTS = {
    FIX / "count2022.json": ("shop", "7790c6982aa4d3e2106f1aa84425502caa920ee69a6c9ef6e25640baeaa19a63"),
    FIX / "count2022cs.json": ("shop", "54e2baa065c744cc4645c214ff5b1d867563a0d6b6229bb39613a80b80be95e7"),
    FIX / "count2022big.json": ("shop", "3ee0092e8da5ad170e9291bf82d8545279741b749f19cd52e29f094be1d01ec6"),
    ERP: ("sales", "fa9aa083f752c81e7b51a6f73ba309fa73556afe7e1b25b94ae4dac5ef4cfcb8"),
}
# What count2022.sql plants: (rows, NULLs, repeated rows) per key and (rows with a value, orphans) per link.
KEYS = {"articles": (10, 1, 3), "calls": (30, 0, 0), "contacts": (50, 1, 3), "currencies": (3, 0, 0), "customers": (100, 0, 0),
        "employees": (60, 0, 0), "invoices": (3, 0, 0), "Kund's [x] Rader": (80, 0, 0), "offices": (5, 0, 0), "order_lines": (1500, 0, 0),
        "orders": (520, 0, 0), "payments": (300, 2, 5), "prices": (10, 0, 0), "regions": (3, 0, 0), "shipments": (200, 0, 0),
        "suppliers": (40, 1, 0)}
LINKS = {("calls", "contact_no"): (30, 2), ("employees", "manager_id"): (59, 0), ("Kund's [x] Rader", "Kund Nr"): (80, 0),
         ("offices", "region_code"): (4, 0), ("order_lines", "order_id"): (1500, 0), ("orders", "customer_id"): (500, 7),
         ("payments", "order_id"): (300, 0), ("prices", "article_code"): (9, 2), ("shipments", "order_id"): (195, 0),
         ("shipments", "order_id,line_no"): (190, 3)}


@pytest.fixture(autouse=True)
def on(monkeypatch):
    monkeypatch.setenv(dbx.ENV, "1")


def _text(name: str) -> str:
    return (FIX / name).read_text(encoding="utf-8")


def _count(export="count2022.json", counts=None, schema="shop", **kw) -> dict:
    path = export if isinstance(export, Path) else FIX / export
    return plan_migration(path.read_text(encoding="utf-8"), "sqlserver", schema, counts=counts, **kw)["report"]["count_before_move"]


def _by_name(c: dict) -> dict:
    return {(e["table"] if "table" in e else (e["source"], ",".join(e["source_cols"]))): e for e in c["keys"] + c["links"]}


# ------------------------------------------------------------------ what was run -----------------------------------

@pytest.mark.parametrize("path", SCRIPTS, ids=lambda p: p.stem)
def test_the_script_is_the_one_that_was_run(path):
    schema, sha = SCRIPTS[path]
    s = _count(path, schema=schema)["script"]
    assert hashlib.sha256(s["sql"].encode("utf-8")).hexdigest() == sha
    assert s["run_by_krusgraph"] == "on SQL Server 2022 (round DBRUN3)" and "NOT YET RUN" not in s["sql"]
    if path.name == "count2022.json":
        assert sha[:12] in (ROOT / "docs" / "DB-EXPORT.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("result", ["counts2022.txt", "counts2022select.txt"])
def test_the_recorded_result_against_the_planted_truth(result):
    c = _count(counts=_text(result))
    got = _by_name(c)
    assert c["result"] == "read"
    for table, (rows, nulls, repeated) in KEYS.items():
        e = got[table]
        assert e["counted"] == {"rows": rows, "nulls": nulls, "distinct": rows - nulls - repeated, "duplicates": repeated}, table
        assert e["status"] == ("broken" if nulls + repeated else "holds"), table
    for link, (filled, orphans) in LINKS.items():
        assert got[link]["counted"] == {"rows_with_value": filled, "orphans": orphans}, link
        assert got[link]["status"] == ("broken" if orphans else "holds"), link
    assert set(got) - set(KEYS) - set(LINKS) == {"notes", "secrets", "returns", ("notes", "customer_id"), ("invoices", "currency_code")}
    assert c["counts"] == {"holds": 18, "broken": 8, "not_counted": 5}
    assert "error 229 (the login may not read the table)" in got["secrets"]["says"] and "empty" in got["returns"]["says"]
    assert "different collations" in got[("invoices", "currency_code")]["says"]


def test_the_case_sensitive_database():
    c = _count("count2022cs.json", counts=_text("counts2022cs.txt"))
    got = _by_name(c)
    assert got["articles"]["counted"] == {"rows": 3, "nulls": 0, "distinct": 3, "duplicates": 0}
    assert got[("prices", "article_code")]["counted"] == {"rows_with_value": 4, "orphans": 1}
    assert c["counts"] == {"holds": 5, "broken": 1, "not_counted": 0} and c["findings"] == []


def test_dbexp1s_schema_with_columnstore_in_memory_partitioned_and_temporal_tables():
    c = _count(ERP, counts=_text("counts2022erp.txt"), schema="sales")
    got = _by_name(c)
    assert c["result"] == "read" and got[("Payments", "OrderId")]["counted"] == {"rows_with_value": 301, "orphans": 1}
    assert c["counts"]["broken"] == 1 and got["Sessions"]["counted"]["rows"] == 40 and got["Events"]["counted"]["rows"] == 1000
    assert next(t for t in c["tables"] if t["table"] == "PaymentsArchive")["counted_rows"] == 60


# ------------------------------------------------------------------ what was wrong ---------------------------------

def test_the_hosted_answer_has_room_for_the_script():
    a = mt.plan_answer({"e.json": ERP.read_text(encoding="utf-8")}, "sqlserver", "sales", detail="full")      # 15 tables, 26 parts
    assert a["count_before_move"]["script"]["sql"] == _count(ERP, schema="sales")["script"]["sql"]


@pytest.mark.parametrize("result, why", [("counts2022.txt", "the schema has row-level security"), ("counts2022select.txt", "VIEW DEFINITION")])
def test_rows_hidden_by_row_level_security_are_never_a_count(result, why):
    """SQL Server gave 10 of 30 rows without an error, and hid the policy from a login without VIEW DEFINITION: the key was
    said to hold in all 10 rows, with no word about it."""
    c = _count(counts=_text(result))
    for name in ("notes", ("notes", "customer_id")):
        e = _by_name(c)[name]
        assert e["status"] == "not_counted" and why in e["says"] and "counted" not in e
    t = next(t for t in c["tables"] if t["table"] == "notes")
    assert t["counted_rows"] is None and why in t["not_counted"]


def test_a_link_counts_when_its_tables_were_seen_whole_even_if_the_policy_cannot_be_seen():
    text = _text("counts2022select.txt")
    assert "|sees=0|" in text and "|kept=30|rows=10|" in text
    assert _by_name(_count(counts=text))[("orders", "customer_id")]["status"] == "broken"
    alone = "\n".join(x for x in text.splitlines() if "|rows=520|" not in x)
    e = _by_name(_count(counts=alone))[("orders", "customer_id")]
    assert e["status"] == "not_counted" and "every row of orders" in e["says"]
    without = re.sub(r"\|kept=\d+", "", text)                         # a line that does not say it is not trusted either
    assert _count(counts=without)["counts"]["holds"] == 0


def test_without_a_policy_rows_that_come_and_go_do_not_stop_the_count():
    """sys.partitions and the count are read a moment apart: a login that sees there is no policy needs no equal numbers."""
    text = _text("counts2022cs.txt").replace("kept=25|rows=25", "kept=26|rows=25")
    assert "|rls=0|sees=1|" in text and _count("count2022cs.json", counts=text)["counts"]["not_counted"] == 0
    c = _count("count2022cs.json", counts=text.replace("sees=1", "sees=0"))
    assert _by_name(c)["lines"]["status"] == "not_counted" and _by_name(c)["articles"]["status"] == "holds"


def test_an_error_that_stops_the_select_from_compiling_is_a_line_too():
    """CATCH does not see a missing table, a missing column or two collations at its own level: the part had no line, and
    sqlcmd's message stood in the file instead. The SELECT is now one level down."""
    sql = _count()["script"]["sql"]
    assert sql.count("\nBEGIN TRY\nEXEC sys.sp_executesql N'SELECT ") == sql.count("BEGIN TRY") == 32
    c = _count(counts=_text("counts2022changed.txt"))
    says = {k: e["says"] for k, e in _by_name(c).items()}
    assert "error 208" in says["calls"] and "error 207" in says["suppliers"] and "error 230" in says["articles"]
    assert "columns of orders have changed" in says["orders"] and _by_name(c)["shipments"]["status"] == "holds"
    assert c["counts"] == {"holds": 13, "broken": 3, "not_counted": 15} and any("now has 18 tables" in f for f in c["findings"])


def test_a_part_that_is_run_alone_keeps_its_limits():
    """The lock limit stood once at the top, so a large part's own file waited for a lock as long as sqlcmd let it."""
    s = _count("count2022big.json", count_options={"max_rows": 2_500_000})["script"]
    assert [x["part"] for x in s["apart"]] == ["t2", "t4", "t5", "l1", "l3"]
    for x in s["apart"]:
        for limit in ("SET LOCK_TIMEOUT 5000;", "SET DEADLOCK_PRIORITY LOW;", "MAXDOP 1", "MAX_GRANT_PERCENT = 10"):
            assert limit in x["sql"]
        assert x["file"] in x["run"] and f"krusgraph-counts-{x['part']}.txt" in x["run"]      # never over the first result


def test_a_line_cut_inside_its_last_number_is_refused():
    text = _text("counts2022big.txt")
    at = text.index("|orphans=20")
    for cut in ("|orphans=2", "|orphans=20", "|orphans=20|end=", "|or"):
        with pytest.raises(dc.CountError, match="cut|not a line"):
            dc.read(text[:at] + cut)
    with pytest.raises(dc.CountError, match="line 1: made by an earlier version"):
        dc.read("krusgraph-count-1|b320ee2b-fb4335069a92|l5|db=1|at=1798401907|shape=1|filled=500|orphans=7")


def test_parts_stopped_by_the_time_limit_and_the_large_tables():
    c = _count("count2022big.json", counts=_text("counts2022big.txt"))
    got = _by_name(c)
    assert got["order_lines"]["counted"]["rows"] == 6_000_000 and got["order_lines"]["status"] == "holds"
    assert {k for k, e in got.items() if e["status"] == "not_counted"} == {
        "vouchers", "payments", ("payments", "order_id"), ("order_lines", "order_id")}
    assert any("reported 4 error(s)" in f for f in c["findings"])


def test_an_enforced_key_is_not_said_to_be_grouped():
    cost = {p["of"]: p["cost"] for p in _count()["script"]["parts"]}      # the plans: one ordered or unordered scan, no grouping
    assert "groups" not in cost["orders(order_id)"] and "groups it by the key" in cost["payments(payment_id)"]
    assert "groups" in cost["suppliers(supplier_code)"]


# ------------------------------------------------------------------ the reader and the doors -----------------------

@pytest.mark.parametrize("message", [
    "Msg 468, Level 16, State 9, Server x, Line 9\nCannot resolve the collation conflict",
    "Meddelande 468, nivå 16, tillstånd 9, Server x, Rad 9\nEn mening",
    "Meldung 468, Ebene 16, Status 9, Server x, Zeile 9\nEin Satz",
    "Timeout expired", "Sqlcmd: Error: Microsoft ODBC Driver 18 for SQL Server : Login timeout expired."])
def test_a_clients_own_message_does_not_stop_the_reading(message):
    text = _text("counts2022.txt")
    r = dc.read(message + "\n" + text)
    assert r.errors == 1 and r.lines == dc.read(text).lines


def test_utf16_and_blank_lines_between(tmp_path):
    text = _text("counts2022.txt")
    f = tmp_path / "c.txt"
    f.write_bytes(text.replace("\n", "\r\n\r\n").encode("utf-16"))         # sqlcmd -u; the Go version's blank lines
    assert dc.read(f).lines == dc.read(text).lines


def test_results_of_parts_run_apart_are_read_together(tmp_path, capsys, monkeypatch):
    lines = _text("counts2022.txt").splitlines(True)
    a, b = tmp_path / "a.txt", tmp_path / "b.txt"
    a.write_text("".join(lines[:20]), encoding="utf-8")
    b.write_bytes("".join(lines[20:]).encode("utf-16"))
    assert dc.read([a, b]).lines == dc.read(_text("counts2022.txt")).lines
    assert dc.read("".join(lines[:20]) + "\ufeff" + "".join(lines[20:])).lines == dc.read([a, b]).lines      # pasted together
    monkeypatch.setattr("sys.argv", ["fabric-backend", "migrate", str(FIX / "count2022.json"), "--source", "sqlserver", "--schema", "shop",
                                     "--counts", str(a), "--counts", str(b)])
    assert not cli.main()
    assert "18 of 31 keys and links hold, 8 are broken, 5 are not counted" in capsys.readouterr().out
    b.write_text(next(x for x in lines if "orphans=7" in x).replace("orphans=7", "orphans=8"), encoding="utf-8")
    a.write_text("".join(lines), encoding="utf-8")
    with pytest.raises(dc.CountError, match="twice with different numbers"):
        dc.read([a, b])


def test_a_text_key_says_what_changes_after_landing_also_when_it_is_broken():
    c = _count(counts=_text("counts2022.txt"))
    got = _by_name(c)
    for name in ("articles", "regions", ("prices", "article_code"), ("offices", "region_code")):
        assert "differ by case" in got[name]["after_landing"] and "spaces at the end" in got[name]["after_landing"]
    assert "after_landing" not in got["orders"]


def test_the_hosted_tool_takes_the_recorded_files():
    files = {"krusgraph-export.json": _text("count2022.json"), "krusgraph-counts.txt": _text("counts2022.txt")}
    a = mt.plan_answer(files, "sqlserver", "shop")
    assert a["count_before_move"]["counts"] == {"holds": 18, "broken": 8, "not_counted": 5}
