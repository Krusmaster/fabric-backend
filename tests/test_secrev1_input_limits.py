"""Input limits of the file readers and the migration planner: odd input is refused or left empty, large input is read in
a time that grows with its size, and names are written whole into the drafts. Synthetic input only."""
import json
import sqlite3
import time

import pytest

from fabric_backend import bank_parse, confirm_writes, databricks_drafts, infer, migration_tools, peppol_parse, repo_hints, sie_parse, snowflake_drafts
from fabric_backend.migrate import compare, sqlrules
from fabric_backend.schema import Schema

ONE = {"tables": [{"table_name": "t"}], "columns": [{"table_name": "t", "column_name": "c", "data_type": "NUMBER"}]}
LIMIT = 10.0                     # seconds; the readers need a fraction of it, on a slow runner too


def within(f):
    start = time.monotonic()
    out = f()
    assert time.monotonic() - start < LIMIT
    return out


# ---------------------------------------------------------------------------------------------------- payment files

@pytest.mark.parametrize("raw", ["NaN", "sNaN", "Infinity", "1E+999999999", "1_000", "\u0661\u0662", "9" * 31, ""])
def test_an_amount_is_plain_digits_or_empty(raw):
    assert bank_parse._amount(raw) is None
    assert peppol_parse._decimal(raw) is None


@pytest.mark.parametrize("raw", ["1", "-12.50", "+3.00", "0.05"])
def test_ordinary_amounts_are_read_as_before(raw):
    from decimal import Decimal
    assert bank_parse._amount(raw) == Decimal(raw) == peppol_parse._decimal(raw)


@pytest.mark.parametrize("encoding", ["utf-7", "no-such-encoding", "shift_jis"])
def test_an_xml_encoding_that_is_not_read_refuses_the_file(encoding):
    with pytest.raises(bank_parse.Refused):
        bank_parse.parse(f'<?xml version="1.0" encoding="{encoding}"?><Document/>'.encode(), "a.xml")


def test_a_bgmax_record_ends_only_at_a_line_break():
    rec = lambda s: s.ljust(80)                                                                  # noqa: E731
    pay = "20" + "0001112223" + "123455".rjust(25) + "000000000000010000" + "2" + "1" + "000000000001" + "0"
    fake = "20" + "0001112223" + "999999".rjust(25) + "000000000999999900" + "2" + "1" + "000000000002" + "0"
    rows = [rec("01BGMAX               0120261227173035010331P"), rec("050009912346          SEK"), rec(pay), "25" + "x\x85" + fake,
            rec("15000000000000000000000000000000000000020261227" + "00001" + "000000000000010000" + "SEK" + "00000001" + "1"),
            rec("7000000001000000000000000100000001")]
    tables = bank_parse.parse("\r\n".join(rows).encode("latin-1"), "b.txt")["tables"]
    assert not any("9999999" in str(v) for t in tables.values() for r in t for v in r.values() if "text" not in str(v).lower() and len(str(v)) < 30)


def test_many_statements_are_read_in_a_time_that_follows_the_size():
    ns = "urn:iso:std:iso:20022:tech:xsd:camt.053.001.02"
    st = "".join(f"<Stmt><Id>S{i}</Id><Acct><Id><Othr><Id>A{i}</Id></Othr></Id><Ccy>SEK</Ccy></Acct></Stmt>" for i in range(8000))
    data = f'<Document xmlns="{ns}"><BkToCstmrStmt><GrpHdr><MsgId>M</MsgId></GrpHdr>{st}</BkToCstmrStmt></Document>'.encode()
    assert within(lambda: bank_parse.parse(data, "a.xml"))["tables"]


# ---------------------------------------------------------------------------------------------------- bookkeeping files

def test_sie_numbers_and_periods_out_of_form_are_problems_not_errors():
    lines = ["#FLAGGA 0", "#SIETYP 4", '#FNAMN "Alpha AB"', "#RAR 0 20260101 20261231", "#IB 0 1930 " + "9" * 5000,
             "#PSALDO 0 2026\u00b2\u00b2 1930 {} 5", "#RAR " + "9" * 5000 + " 20250101 20251231", "#KONTO 1930 Bank"]
    r = sie_parse.parse("\n".join(lines).encode("latin-1", "replace"), "a.se")
    assert r["problems"]
    sie_parse.checks(sie_parse.merge([r])["tables"])


def test_the_lists_of_unread_lines_are_short_and_say_how_many_more():
    lines = ["#FLAGGA 0", "#SIETYP 4", '#FNAMN "Alpha AB"', "#RAR 0 20260101 20261231"] + ["#NOSUCH x"] * (sie_parse.MAX_LISTED + 50)
    r = sie_parse.parse("\n".join(lines).encode(), "a.se")
    assert len(r["unknown"]) == sie_parse.MAX_LISTED + 1
    assert "50 more" in json.dumps(r["unknown"][-1])


def test_a_note_on_an_organisation_number_does_not_repeat_it():
    r = sie_parse.parse(b'#FLAGGA 0\n#SIETYP 4\n#ORGNR 190001010000\n#FNAMN "Alpha AB"\n#RAR 0 20260101 20261231\n', "a.se")
    assert r["notes"] and "190001010000" not in json.dumps(r["notes"])


# ---------------------------------------------------------------------------------------------------- the migration planner

@pytest.mark.parametrize("sql", ["a" * 60000, "SELECT ZEROIFNULL(" + " " * 20000 + "x", "SELECT date_add(a," + " " * 4000 + "b",
                                 "SELECT " + "(a)::int," * 4000 + "1", "SELECT a FROM t LIMIT" + " " * 40000 + "x", "SELECT " + "f(a)," * 6000 + "1"])
@pytest.mark.parametrize("source", ["snowflake", "databricks"])
def test_view_sql_is_translated_in_a_time_that_follows_its_length(sql, source):
    assert within(lambda: sqlrules.translate(sql, source, {}, "v"))["status"]


@pytest.mark.parametrize("value", ["1e1000000", "1e999999999", "-1e-999999999", "Infinity", "sNaN", "9" * 5000])
def test_a_count_that_is_no_plain_number_is_a_difference(value):
    spec = {"tables": {"t": {"key": [], "amounts": []}}, "links": []}
    out = within(lambda: compare.markdown(compare.compare({"rows|t": value}, {"rows|t": "1"}, spec), "x"))
    assert len(out) < 5000
    report = {"compare": {"tables": [{"table": "t", "rows_before": value, "rows_after": "1"}]}}
    within(lambda: migration_tools.plan_answer(ONE, "snowflake", report=report))


@pytest.mark.parametrize("export", [
    {**ONE, "tables.json": "[" * 100000}, {**ONE, "views.csv": "table_name,text\nt," + "a" * 200000},
    {"tables": [{"table_name": f"t{i}"} for i in range(3001)], "columns": ONE["columns"]},
    {"tables": ONE["tables"], "columns": [{"table_name": "t", "column_name": f"c{i}"} for i in range(5001)]}])
def test_an_export_outside_the_limits_is_refused_with_a_reason(export):
    export = {k: v for k, v in export.items() if not (k == "tables" and "tables.json" in export)}
    with pytest.raises(infer.PlanInputError):
        within(lambda: migration_tools.plan_answer(export, "snowflake"))


def test_rows_without_a_name_are_listed_not_read():
    export = {"tables": ONE["tables"] + [{"table_name": None}], "columns": ONE["columns"] + [{"table_name": "t", "column_name": None}]}
    out = json.dumps(migration_tools.plan_answer(export, "snowflake", detail="full"))
    assert "it names no table" in out and "it names no column" in out


@pytest.mark.parametrize("name", ["it's", 'say "x"', "a\\b", "a`b"])
def test_the_counting_query_carries_a_name_whole(name):
    schema = Schema.from_information_schema([("main", name, "id", "int", 1), ("main", name, "note " + name, "varchar", 2)], schema="main")
    spec = compare.spec(infer.plan(schema, keys={name: ["id"]}))
    db = sqlite3.connect(":memory:")
    quoted = [c.replace('"', '""') for c in (name, "note " + name)]
    db.execute(f'create table "{quoted[0]}" (id int, "{quoted[1]}" text)')
    rows = db.execute(compare.counting_sql(spec, "sqlite", "", {name.lower(): name})).fetchall()
    assert f"rows|{name.lower()}" in {r[0].lower() for r in rows}


def test_yaml_values_over_many_lines_are_joined_as_before_and_bounded():
    got = repo_hints.load_yaml("x: [a,\n  b,\n  c]\ny: \"one\n  two\"\nz: 1\n")
    data = got[0] if isinstance(got, tuple) else got
    assert "one two" in json.dumps(data, default=str)
    with pytest.raises(repo_hints.YamlRefused):
        within(lambda: repo_hints.load_yaml("x: [\n" + "  [a],\n" * 50000))


# ---------------------------------------------------------------------------------------------------- drafts and tokens

def test_a_name_with_two_dollar_signs_stays_inside_the_quoted_yaml():
    yaml = pytest.importorskip("yaml")
    names = [("s", "cust$$x", "id", "int", 1), ("s", "ord", "id", "int", 1), ("s", "ord", "cust_id", "int", 2), ("s", "ord", "amount", "decimal(10,2)", 3)]
    plan = infer.plan(Schema.from_information_schema(names, schema="s"), keys={"cust$$x": ["id"], "ord": ["id"]},
                      confirmed=[{"source": "ord", "source_cols": ["cust_id"], "target": "cust$$x", "target_cols": ["id"]}])
    sf = snowflake_drafts.semantic_view(plan, "DB")
    assert sf["create_sql"].count("$$") == 2
    assert any(t["base_table"]["table"] == "cust$$x" for t in yaml.safe_load(sf["yaml"])["tables"])
    for view in databricks_drafts.metric_views(plan, "main")["views"]:
        assert view["sql"].split("AS $$", 1)[1].count("$$") == 1
        yaml.safe_load(view["yaml"])


@pytest.mark.parametrize("token", ["kgc1.\u00b2\u00b2.x", "kgc1.\u0661.x", "kgc1.1.\u00e5", "kgc1." + "9" * 5000 + ".x", "kgc1.1"])
def test_a_malformed_token_does_not_match(token):
    assert confirm_writes.check_token(token, "t", "{}", "d") == "does_not_match"


@pytest.mark.parametrize("value", ["9" * 5000, "1e999", float("inf"), float("nan")])
def test_a_database_export_with_a_number_out_of_form_is_refused(value):
    from fabric_backend.migrate import dbexport
    with pytest.raises(dbexport.ExportError):
        dbexport._int(value, "max_length")


def _wide(columns: int, keys: int) -> dict:
    def row(kind, i):
        return {"table_schema": "s", "table_name": "t", "constraint_name": f"u{i}", "constraint_type": kind, "column_name": f"c{i}",
                "ordinal_position": 1, "is_enabled": True}
    return {"format": "krusgraph-db-export", "version": 1, "engine": "sqlserver", "tables": [{"table_schema": "s", "table_name": "t", "table_type": "BASE TABLE"}],
            "columns": [{"table_schema": "s", "table_name": "t", "column_name": f"c{i}", "ordinal_position": i + 1, "data_type": "int"} for i in range(columns)],
            "constraints": [row("PRIMARY KEY", 0)] + [row("UNIQUE", i) for i in range(1, keys)]}


def test_the_counting_script_of_a_wide_table_with_many_keys(monkeypatch):
    from fabric_backend.migrate import dbcount, dbexport, plan_migration
    monkeypatch.setenv(dbexport.ENV, "1")
    out = within(lambda: plan_migration(_wide(4000, 4000), "sqlserver"))
    script = out["report"]["count_before_move"]["script"]
    assert len(script["parts"]) + len(script["apart"]) == 4000
    assert script["sql"].count("COUNT(*) = 4000 AND SUM(DATALENGTH(c.name))") >= 4000
    with pytest.raises(dbexport.ExportError):
        dbexport.read(_wide(5001, 1), "sqlserver")
    with pytest.raises(dbcount.CountError):
        within(lambda: dbcount.read("krusgraph-count-2|" + "0" * 8 + "-" + "0" * 12 + "|t1" + "|a=1" * 120000 + "x"))
