"""LEFT1: with KRUSGRAPH_TRUE_TOTALS the drafted query (answer_query_draft), the requirement's query and the preview of
answers count the rows and the signs the other drafts count. One answer key, the invented company's true totals
(fixtures/second_company.py), for every path; the wrong total without the switch stands beside it. SQLite, no Fabric."""
from __future__ import annotations

import json
from decimal import Decimal as D

import pytest

from fabric_backend import (answers, evidence, gold_totals as GT, preview_answers as PA, requirements_draft, sap_demo, semantic_model,
                            server)
from fabric_backend.dialects import sqlite_sql
from fixtures import second_company as Z
from test_draftsum1_totals import _by, _company, _currency, _mart, _metric_source, _project, _run_sql, _snow
from test_draftsum1_totals import switches  # noqa: F401  (the switch on, for each test)
from test_e2e2_second_company import _sums
from test_goldsum1_gold_totals import _build, _eval, _info, _measure

TRUE = Z.truth()
INVOICED = _currency(TRUE["invoiced"])


def _ask(p, con, question, tables):
    a = answers.draft(p, question, tables)
    return a, _by(con.execute(sqlite_sql(a["tsql"]).replace("varchar", "text")).fetchall())


def _preview(p, ex, v=None):
    ms = semantic_model.draft(p, _info(p.schema.schema), "m", validation=v)["summary"]["measures"]
    return ms, {a["measure"]: a for a in PA.preview(p, ms, ex, validation=v, max_measures=99)["answers"]}


def _groups(a):
    return {t["group"]: D(str(t["value"])) for t in a["answer"]["top"]}


def test_every_path_gives_the_answer_keys_invoiced_amount(monkeypatch):
    p, con, v = _company("sap")
    s, ex = Z.sqlite(("sap",))
    d = semantic_model.draft(p, _info("sap"), "m", validation=v)
    src, _ = _metric_source(con, p, v, "VBRK")
    snow, _, facts = _snow(con, p, v, "VBRK")
    a, asked = _ask(p, con, "total NETWR of VBRK per WAERK", ["VBRK"])
    paths = {
        "the drafted query": asked,
        "the drafted query, by line": _by(con.execute("SELECT 'all', " + sqlite_sql(answers.draft(p, "total NETWR of VBRP", ["VBRP"])["tsql"])[7:]).fetchall()),
        "the preview of answers": {**_groups(_preview(p, ex, v)[1]["Total NETWR (VBRK)"]), "USD": INVOICED["USD"]},       # two bills: not shown on their own
        "the model draft": {k: x for k, x in _sums(_eval(_measure(d, "VBRK", "Total NETWR"), Z.data(("sap",))["sap"]), ("WAERK",), "value").items()},
        "gold": _sums(_build(Z, "sap")[2]["VBRK"], ("WAERK",), "NETWR_signed"),
        "Databricks": _by(_run_sql(con, f"SELECT WAERK, SUM(NETWR_signed) FROM {src} AS m GROUP BY WAERK")),
        "Snowflake": _by(_run_sql(con, f"SELECT WAERK, SUM({facts['netwr_signed']}) FROM {snow} AS m GROUP BY WAERK")),
        "dbt": _by([(r["waerk"], r["netwr_signed"]) for r in _mart(_project(p, "sap", v)["files"], "sap", "vbrk")]),
    }
    assert paths.pop("the drafted query, by line") == {"all": sum(INVOICED.values())}
    norm = lambda x: {(k[0] if isinstance(k, tuple) else k): D(str(n)) for k, n in x.items()}                    # noqa: E731
    assert {k: norm(x) for k, x in paths.items()} == {k: INVOICED for k in paths}
    assert "left out of the total: rows of a SAP client" in " ".join(a["assumptions"])
    monkeypatch.delenv(GT.FLAG)
    off, wrong = _ask(p, con, "total NETWR of VBRK per WAERK", ["VBRK"])
    assert wrong["EUR"] == INVOICED["EUR"] + 2 * 500 and "SELECT s.*" not in off["tsql"]                          # the credit memo added


@pytest.mark.parametrize("schema, question, tables, right, wrong", [
    ("sap", "total NETWR of VBAK per WAERK", ["VBAK"], _currency(TRUE["ordered"]), 77777),                         # the test client's order
    ("sap", "total NETWR of VBAP per WAERK", ["VBAP"], _currency(TRUE["ordered"]), 77777),
    ("portal", "total Betrag of Bestellungen per Waehrung", ["Bestellungen"], TRUE["portal_ordered"], 3600),       # a deleted order
])
def test_the_drafted_query_gives_the_key_and_the_known_error_without_the_switch(monkeypatch, schema, question, tables, right, wrong):
    p, con, _ = _company(schema)
    assert _ask(p, con, question, tables)[1] == right
    monkeypatch.delenv(GT.FLAG)
    assert sum(_ask(p, con, question, tables)[1].values()) - sum(right.values()) == wrong


def test_a_deleted_deal_and_a_line_without_its_order_are_in_no_drafted_total(monkeypatch):
    p, con, _ = _company("crm")
    won = lambda: _ask(p, con, "total actualvalue of opportunity per statecode", ["opportunity"])[1][1]           # noqa: E731
    assert won() == sum(TRUE["won"].values())
    portal, lines, _ = _company("portal")
    one = lambda: D(str(lines.execute(sqlite_sql(answers.draft(portal, "total Betrag of BestellPositionen", ["BestellPositionen"])["tsql"])).fetchone()[0]))   # noqa: E731
    assert one() == sum(TRUE["portal_ordered"].values())
    monkeypatch.delenv(GT.FLAG)
    assert won() == sum(TRUE["won"].values()) + 9999 and one() > sum(TRUE["portal_ordered"].values())


def test_a_header_amount_over_its_lines_is_summed_once_and_signed():
    p, con, _ = _company("sap")
    a = answers.draft(p, "total NETWR of VBRK per MARA", ["VBRK", "VBRP", "MARA"])
    con.create_function("noop", 1, lambda x: x)
    rows = con.execute(sqlite_sql(a["tsql"])).fetchall()
    assert "SELECT DISTINCT" in a["tsql"] and "SUM(x.[NETWR_signed])" in a["tsql"]
    # per material each bill once: the sum per document over the bill's materials, worked out from the rows
    want = con.execute("SELECT SUM(n) FROM (SELECT (CASE h.VBTYP WHEN 'O' THEN -1 ELSE 1 END) * h.NETWR AS n FROM (SELECT DISTINCT VBELN, MATNR FROM sap.VBRP) l "
                       "JOIN sap.VBRK h ON h.VBELN = l.VBELN)").fetchone()[0]
    assert D(str(sum(r[-1] for r in rows))) == D(str(want))


def test_an_average_and_a_list_say_what_they_do():
    p, con, _ = _company("sap")
    a = answers.draft(p, "average NETWR of VBRK", ["VBRK"])
    assert "AVG(CAST(t0.[NETWR] AS float))" in a["tsql"] and any("averaged as stored" in x for x in a["assumptions"])
    rows = answers.draft(p, "list VBRK", ["VBRK"])
    assert "SELECT s.*" not in rows["tsql"] and not any("left out of the total" in x for x in rows["assumptions"])       # a list shows the rows as they are


def test_no_graphql_total_is_offered_where_rows_are_left_out(monkeypatch):
    p, _, _ = _company("portal")
    description = {"types": [{"type": "Bestellungen", "source": "portal.Bestellungen", "query_field": "bestellungens", "fields": ["BestellNr", "Betrag", "Waehrung"]}]}
    a = answers.draft(p, "total Betrag of Bestellungen per Waehrung", ["Bestellungen"], description, "api")
    assert "every row as stored" in a["graphql"]["not_possible"] and "Bestellungen" in a["graphql"]["not_possible"]
    monkeypatch.delenv(GT.FLAG)
    off = answers.draft(p, "total Betrag of Bestellungen per Waehrung", ["Bestellungen"], description, "api")
    assert "every row as stored" not in json.dumps(off["graphql"])


# ------------------------------------------------------------------------------------------------ the preview of answers
@pytest.mark.parametrize("schema", ("sap", "crm", "portal"))
def test_the_preview_reads_every_measure_of_the_draft_with_its_filter_and_sign(schema):
    s, ex = Z.sqlite((schema,))
    p = server._hosted_plan(s, None, None, ex)
    v = evidence.validate(p, ex, max_items=400)
    ms, got = _preview(p, ex, v)
    assert set(got) == {m["name"] for m in ms}                                # none "not previewed"
    data = Z.data((schema,))[schema]
    for m in ms:
        if m["expression"].count("SUMX(") != 1 or "TREATAS" in m["expression"] or "RELATED" in m["expression"]:
            continue
        a = got[m["name"]]                                                    # the draft's own DAX, evaluated per row
        assert a["counts"] and not a["answer"].get("error"), m["name"]
        want = sum(D(str(r["value"] or 0)) for r in _eval(m["expression"], data))
        if "by_group" in a["sql"] and "total" not in a["sql"]:                # per currency; a group of fewer than 3 rows is not shown
            sql = a["sql"]["by_group"].split("\nHAVING")[0].replace("TOP (5) ", "")
            assert sum(D(str(r[2] or 0)) for r in map(lambda x: tuple(x.values()), ex(sql))) == want, m["name"]
        else:
            assert D(str(a["answer"]["value"])) == want, m["name"]


def test_the_preview_counts_the_rows_the_measure_counts(monkeypatch):
    s, ex = Z.sqlite(("portal",))
    p = server._hosted_plan(s, None, None, ex)
    live = sum(1 for r in Z.records("portal", "Bestellungen") if not r["IstGeloescht"])
    lines = sum(1 for r in Z.records("portal", "BestellPositionen") if not any(o["BestellNr"] == r["BestellNr"] and o["IstGeloescht"]
                                                                              for o in Z.records("portal", "Bestellungen")))
    got = _preview(p, ex, evidence.validate(p, ex, max_items=400))[1]
    assert got["Rows in Bestellungen"]["answer"]["value"] == live and got["Rows in BestellPositionen"]["answer"]["value"] == lines
    # the measure counts the line of order 5099, which does not exist: a model has no row to leave it out by (docs/CURRENCY-AND-UNITS.md); gold does
    assert "IstGeloescht set are left out" in got["Rows in Bestellungen"]["counts"][0]
    monkeypatch.delenv(GT.FLAG)
    off = _preview(p, ex)[1]
    assert off["Rows in Bestellungen"]["answer"]["value"] == len(Z.records("portal", "Bestellungen")) and "counts" not in off["Rows in Bestellungen"]


def test_the_preview_reads_only_the_weights_the_draft_writes():
    x = "SUMX('T', 'T'[Amount] * IF('T'[IsDeleted] = 1, 0, 1))"
    assert PA.parse(x) == {"form": "sum", "table": "T", "column": "Amount", "live": [("T", "IsDeleted")]}
    assert PA.parse("SUM('T'[Amount])") == {"form": "sum", "table": "T", "column": "Amount"}
    for other in ("SUMX('T', 'T'[Amount] * IF('T'[IsDeleted] = 2, 0, 1))", "SUMX('T', 'T'[Amount] * 1.25)", "SUMX('T', 'U'[Amount] * IF('T'[X] = 1, 0, 1))",
                  "COUNTROWS(FILTER('T', 'T'[X] = 1))", "SUMX('T', 'T'[Amount] * SWITCH('T'[K], \"A\", 2, 1))"):
        assert PA.parse(other) is None, other


@pytest.mark.parametrize("state", ("on", "off"))
def test_the_preview_reads_a_source_with_table_field_columns(monkeypatch, state):
    """LEFT1: a model names VBRK~NETWR NETWR; the preview then said the column was not in the plan."""
    if state == "off":
        monkeypatch.delenv(GT.FLAG)
    out = []
    for tilde in (False, True):
        s, ex, *_ = sap_demo.sqlite(tilde=tilde)
        p = server._hosted_plan(s, None, None, ex)
        ms, got = _preview(p, ex)
        assert {m["name"] for m in ms} <= set(got)                             # and SAP's document flow counts
        out.append({k: a["answer"] for k, a in got.items()})
    assert out[0] == out[1]


# ------------------------------------------------------------------------------------------------ a requirement's query
@pytest.mark.parametrize("state", ("on", "off"))
def test_a_requirements_query_counts_the_same_rows(monkeypatch, state):
    if state == "off":
        monkeypatch.delenv(GT.FLAG)
    p, con, v = _company("sap")
    r = requirements_draft.draft(p, "Revenue per customer", v, "sap")["requirements"][0]
    got = _by([(x[-1], x[0]) for x in con.execute(sqlite_sql(r["query"])).fetchall()])
    assert got == ({**INVOICED} if state == "on" else {**INVOICED, "EUR": INVOICED["EUR"] + 1000})
    assert any("counts as minus" in x for x in r["notes"]) is (state == "on")
    crm, deals, v2 = _company("crm")
    r = requirements_draft.draft(crm, "total actualvalue of opportunity per month", v2, "crm")["requirements"][0]
    if r.get("query"):                                                       # the general rules: the period goes into the drafted query
        got = sum(D(str(x[-1] or 0)) for x in deals.execute(sqlite_sql(r["query"])).fetchall())
        assert got == sum(TRUE["won"].values()) + (0 if state == "on" else 9999)
