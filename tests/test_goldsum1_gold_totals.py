"""GOLDSUM1 (28 December 2026): the totals of the gold views and the semantic model draft, with KRUSGRAPH_TRUE_TOTALS, the SAP
links of KRUSGRAPH_SAP_LINKS and the three accounting checks of KRUSGRAPH_ROW_CHECKS. The known answers are those of the two
invented companies; every SQL statement runs in SQLite, none in Fabric."""
import re
import sqlite3
from decimal import Decimal as D

import pytest

from fabric_backend import (gold, gold_totals as GT, infer, pipeline, row_checks, sap_links, sap_pack, semantic_model, server, silver)
from fixtures import one_company as O, second_company as Z
from test_e2e2_second_company import _db, _sums

ALL = ("KRUSGRAPH_ROW_CHECKS", GT.FLAG, sap_links.FLAG)


@pytest.fixture(autouse=True)
def switches(monkeypatch):
    for name in dict.fromkeys(Z.SWITCHES + O.SWITCHES):
        monkeypatch.setenv(name, "1")
    for name in ALL:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv(GT.FLAG, "1")


def _info(schema):
    return dict(workspace_id="w", item_id="l", item_name="lh", item_kind="Lakehouse", schema=schema, schemas_enabled=True)


def _build(company, schema, change=None, dimensions=False, through_silver=False):
    """(plan, spec, rows per gold view, the SQLite run) for one system of an invented company, its rows put in silver."""
    s, ex = company.sqlite((schema,))
    p = server._hosted_plan(s, None, None, ex)
    spec = gold.spec(p, _info(schema), dimensions=dimensions)
    data = {t: (list(cols), [dict(zip(cols, r)) for r in rows]) for t, (cols, _, rows) in company.data((schema,))[schema].items()}
    if change:
        change(data)
    left = None
    if through_silver:
        left = silver.simulate(silver.spec(p, _info(schema)), {t: rows for t, (_, rows) in data.items()})
        data = {t: (cols, left["silver"].get(t, rows)) for t, (cols, rows) in data.items()}
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    con.execute("ATTACH DATABASE ':memory:' AS silver")
    con.execute("ATTACH DATABASE ':memory:' AS gold")
    for t, (cols, rows) in data.items():
        con.execute(f"CREATE TABLE silver.[{t}] ({', '.join(f'[{c}]' for c in cols)})")
        con.executemany(f"INSERT INTO silver.[{t}] VALUES ({', '.join('?' * len(cols))})",
                        [tuple(float(v) if isinstance(v, D) else v for v in (r.get(c) for c in cols)) for r in rows])
    run = lambda sql: [dict(r) for r in con.execute(sql)]
    rows = {v["fact"]: gold.run_select(v, spec, run) for v in spec["views"]}
    for v in spec["views"]:
        got = rows[v["fact"]]
        if got:
            con.execute(f"CREATE TABLE gold.[{v['name'].split('.')[-1]}] ({', '.join(f'[{c}]' for c in got[0])})")
            con.executemany(f"INSERT INTO gold.[{v['name'].split('.')[-1]}] VALUES ({', '.join('?' * len(got[0]))})", [tuple(r.values()) for r in got])
    return p, spec, rows, run, left


def _view(spec, fact):
    name = next(v["name"] for v in spec["views"] if v["fact"] == fact)
    return next(x for x in spec["true_totals"]["views"] if x["view"] == name)


# ------------------------------------------------------------------------------------------------ the known answers
@pytest.mark.parametrize("through_silver", (False, True), ids=("the rows", "through silver"))
def test_the_sap_totals_are_the_known_ones(through_silver):
    _, spec, rows, _, _ = _build(Z, "sap", through_silver=through_silver)
    t = Z.truth()
    assert _sums(rows["VBAP"], ("TVKO_BUKRS", "WAERK"), "NETWR") == t["ordered"]                   # the test client has no company code
    assert _sums(rows["EKPO"], ("EKKO_BUKRS", "EKKO_WAERS"), "NETWR") == t["purchased"]
    assert _sums(rows["MARD"], ("WERKS",), "LABST") == t["stock"]
    assert _sums(rows["VBRK"], ("BUKRS", "WAERK"), "NETWR_signed") == t["invoiced"]
    assert _sums(rows["VBRP"], ("VBRK_BUKRS", "VBRK_WAERK"), "NETWR_signed") == t["invoiced"]      # and by line


@pytest.mark.parametrize("through_silver", (False, True), ids=("the rows", "through silver"))
def test_the_totals_of_the_two_other_systems_need_no_filter_by_hand(through_silver):
    won = [r for r in _build(Z, "crm", through_silver=through_silver)[2]["opportunity"] if r["statecode"] == 1]
    assert _sums(won, ("transactioncurrency_isocurrencycode",), "actualvalue") == Z.truth()["won"]
    rows = _build(Z, "portal", through_silver=through_silver)[2]
    assert _sums(rows["Bestellungen"], ("Waehrung",), "Betrag") == Z.truth()["portal_ordered"]


def test_without_the_switch_the_same_totals_are_wrong(monkeypatch):
    """What the switch is for, reproduced: 1,800 EUR missing, a credit memo added, 9,999 EUR of a deleted opportunity."""
    monkeypatch.delenv(GT.FLAG)
    _, spec, rows, _, _ = _build(Z, "sap")
    t = Z.truth()
    assert "true_totals" not in spec and "NETWR_signed" not in rows["VBRK"][0]
    assert _sums(rows["VBRK"], ("BUKRS", "WAERK"), "NETWR")[("1000", "EUR")] == t["invoiced"][("1000", "EUR")] - 1800 + 2 * 500
    won = [r for r in _build(Z, "crm")[2]["opportunity"] if r["statecode"] == 1]
    assert _sums(won, ("transactioncurrency_isocurrencycode",), "actualvalue")["EUR"] == t["won"]["EUR"] + 9999


@pytest.mark.parametrize("on", (True, False))
def test_the_first_companys_order_lines_are_the_same_either_way(monkeypatch, on):
    if not on:
        monkeypatch.delenv(GT.FLAG)
    _, spec, rows, run, _ = _build(O, "bc")
    lines = next(r for t, r in rows.items() if t.upper() == "SALES_LINE")
    assert sum(D(str(r["AMOUNT"])) for r in lines) == O.truth()["order_net"]
    if on:                                                       # the line without a document is left out, and counted
        said = _view(spec, next(t for t in rows if t.upper() == "SALES_LINE"))
        assert [(r["n"], r["amount"]) for r in run(said["counts"]["left_out"])] == [(1, 240)]


# ------------------------------------------------------------------------------------------------ what is kept and left out
def test_a_kept_row_names_its_missing_link_and_the_counts_say_how_much():
    _, spec, rows, run, _ = _build(Z, "sap")
    row, = [r for r in rows["VBRK"] if r["missing_links"]]
    assert "BKPF" in row["missing_links"] and row["NETWR"] == 1800
    kept = run(_view(spec, "VBRK")["counts"]["kept"])
    assert [(r["WAERK"], r["n"], r["amount"]) for r in kept] == [("EUR", 1, 1800)]
    left = run(_view(spec, "VBAP")["counts"]["left_out"])
    assert sum(r["n"] for r in left) >= 1 and sum(r["amount"] for r in left) == 77777


def test_silver_keeps_the_row_and_still_reports_it():
    _, _, _, _, left = _build(Z, "sap", through_silver=True)
    noted = [q for q in left["quarantine"] if q["source_table"] == "VBRK"]
    assert len(noted) == 1 and noted[0]["reason"].endswith("kept in silver as it is")
    assert len(left["silver"]["VBRK"]) == len(Z.data(("sap",))["sap"]["VBRK"][2])


def test_the_pipelines_check_passes_over_kept_rows_and_fails_over_lost_ones():
    p, spec, _, run, _ = _build(Z, "sap", through_silver=True)
    checks = pipeline.check_spec(p, silver.spec(p, _info("sap")), spec)
    assert any(r.get("kept") for r in checks["relationships"]) and any(v.get("live") for v in checks["views"])
    code = pipeline.code_of(checks)
    assert code != pipeline.CHECK_CODE
    compile(code, "check", "exec")
    data = next(c for _, c in pipeline.check_cells(checks, "lh.sap") if "\nCHECK = " in c or c.startswith("CHECK = "))
    ns = {"SILVER_SCHEMA": "silver", "GOLD_SCHEMA": "gold"}
    exec(data[data.index("CHECK = "):], ns)                      # the literal is Python: a JSON true is a NameError on Spark
    assert any(r.get("kept") for r in ns["CHECK"]["relationships"])
    result = pipeline.run(checks, p.schema, run)
    assert result["passed"], result["failures"]
    run("DELETE FROM gold.[vbrk] WHERE rowid = 1")
    assert not pipeline.run(checks, p.schema, run)["passed"]


@pytest.mark.parametrize("kind,amount,want", [("M", 100, 100), ("P", 100, 100), ("O", 100, -100), ("N", 100, -100), ("S", 100, 100),
                                              ("6", 100, -100), ("U", 100, 0), ("3", 100, 0), ("4", 100, 0)])
def test_the_sign_of_each_billing_category(kind, amount, want):
    def change(data):
        row = dict(data["VBRK"][1][0], VBELN="0099999999", VBTYP=kind, NETWR=D(amount), WAERK="XTS")
        data["VBRK"][1].append(row)
    rows = _build(Z, "sap", change)[2]
    assert _sums(rows["VBRK"], ("WAERK",), "NETWR_signed")["XTS"] == want


def test_a_cancelled_invoice_and_its_cancellation_add_up_to_nothing():
    def change(data):
        for no, kind in (("0099999998", "M"), ("0099999999", "N")):
            data["VBRK"][1].append(dict(data["VBRK"][1][0], VBELN=no, VBTYP=kind, NETWR=D(700)))
    assert _sums(_build(Z, "sap", change)[2]["VBRK"], ("BUKRS", "WAERK"), "NETWR_signed") == Z.truth()["invoiced"]


# ------------------------------------------------------------------------------------------------ the semantic model draft
def _eval(expression, data):
    """The value per row of a drafted SUMX over its own table: SQLite reads the two weights the draft writes."""
    table, body = re.match(r"^(?:IF\(HASONEVALUE\('[^']+'\[\w+\]\), )?SUMX\('(\w+)', (.*?)\)?\)$", expression).groups()
    body += ")" * (body.count("(") - body.count(")"))
    body = re.sub(rf"'{table}'\[(\w+)\]", r"[\1]", body)
    body = re.sub(r"IF\((\[\w+\]) = (?:1|TRUE\(\)), 0, 1\)", r"CASE WHEN \1 = 1 THEN 0 ELSE 1 END", body)

    def switch(m):
        parts = re.findall(r'"([^"]*)", (-?\d+)', m.group(2))
        return "CASE " + m.group(1) + "".join(f" WHEN '{a}' THEN {b}" for a, b in parts) + " ELSE 1 END"
    body = re.sub(r"SWITCH\((\[\w+\]), (.*), 1\)", switch, body)
    cols, _, rows = data[table]
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    con.execute(f"CREATE TABLE t ({', '.join(f'[{c}]' for c in cols)})")
    con.executemany(f"INSERT INTO t VALUES ({', '.join('?' * len(cols))})", [tuple(float(v) if isinstance(v, D) else v for v in r) for r in rows])
    return [dict(r) for r in con.execute(f"SELECT *, {body} AS value FROM t")]


def _model(schema, on_gold=False):
    s, ex = Z.sqlite((schema,))
    p = server._hosted_plan(s, None, None, ex)
    if on_gold:
        return semantic_model.draft_on_gold(p, _info(schema), gold.spec(p, _info(schema), dimensions=True), "m")
    return semantic_model.draft(p, _info(schema), "m")


def _measure(d, table, name):
    return next(m["expression"] for m in d["summary"]["measures"] if m["table"] == table and m["name"].startswith(name))


def test_the_model_over_the_source_gives_the_known_totals():
    t = Z.truth()
    rows = _eval(_measure(_model("sap"), "VBRK", "Total NETWR"), Z.data(("sap",))["sap"])
    assert _sums(rows, ("BUKRS", "WAERK"), "value") == t["invoiced"]
    d = _model("crm")
    x = _measure(d, "opportunity", "Total actualvalue")
    iso = {r["transactioncurrencyid"]: r["isocurrencycode"] for r in Z.records("crm", "transactioncurrency")}
    won = [{**r, "iso": iso[r["transactioncurrencyid"]]} for r in _eval(x, Z.data(("crm",))["crm"]) if r["statecode"] == 1]
    got = _sums(won, ("iso",), "value")
    assert {k: v for k, v in got.items() if v} == t["won"]
    assert "HASONEVALUE('opportunity'[transactioncurrencyid])" in x             # the currency is a table of its own: guarded
    rows = _eval(_measure(_model("portal"), "Bestellungen", "Total Betrag"), Z.data(("portal",))["portal"])
    assert _sums(rows, ("Waehrung",), "value") == t["portal_ordered"]
    assert d["summary"]["true_totals"]["without_deleted"]


def test_the_model_over_gold_does_not_weigh_a_row_twice():
    x = _measure(_model("crm", True), "opportunity", "Total actualvalue")
    assert "IF('opportunity'[IsDelete]" not in x and "isocurrencycode" in x
    line = _measure(_model("sap", True), "VBRP", "Total NETWR")
    assert "'VBRP'[VBRK_VBTYP]" in line and "HASONEVALUE('VBRP'[VBRK_WAERK])" in line


def test_the_report_splits_by_the_currency_code_and_not_by_the_mark(monkeypatch):
    from fabric_backend import model_compare, report
    monkeypatch.setenv("KRUSGRAPH_REPORT_AMOUNTS", "1")
    page = report.definition_parts(model_compare.from_tmdl(_model("crm")["parts"]), "00000000-0000-0000-0000-0000000000aa", model_name="m",
                                   created="28 December 2026")
    cards = [v["fields"][0] for v in page["visuals"] if v["type"] == "card"]
    split = [f for v in page["visuals"] if v["type"] == "tableEx" for f in v["fields"]]
    assert "opportunity[Total actualvalue]" in cards and "transactioncurrency[isocurrencycode]" in split
    assert "opportunity[IsDelete]" not in split


# ------------------------------------------------------------------------------------------------ the three accounting checks
_K = {"MANDT": "nvarchar", "BUKRS": "nvarchar", "BELNR": "nvarchar", "GJAHR": "int"}


def _ledger(lines, status=" "):
    return {"BKPF": ({**_K, "WAERS": "nvarchar", "BSTAT": "nvarchar"}, [("100", "1000", "1", 2027, "EUR", status), ("100", "1000", "2", 2027, "EUR", " ")]),
            "BSEG": ({**_K, "BUZEI": "nvarchar", "SHKZG": "nvarchar", "DMBTR": "decimal"},
                     [("100", "1000", "2", 2027, "001", "S", 5), ("100", "1000", "2", 2027, "002", "H", 5)]
                     + [("100", "1000", "1", 2027, f"{i:03d}", side, amount) for i, (side, amount) in enumerate(lines, 1)])}


def _checked(monkeypatch, tables):
    monkeypatch.setenv("KRUSGRAPH_ROW_CHECKS", "1")
    s, ex = _db(tables, "sap")
    p = infer.plan(s, execute=ex, profile=True)
    return {f["rule"]: (f["found"], f["what"]) for f in (row_checks.check(p, ex) or {}).get("findings", [])}


@pytest.mark.parametrize("lines,status,found", [
    ((("S", 100), ("H", 100)), " ", False), ((("S", 100), ("H", 60), ("H", 40)), " ", False), ((("S", 100), ("H", 90)), " ", True),
    ((("S", 100),), "S", False)], ids=("balanced", "three lines", "short", "a noted item"))
def test_a_document_that_does_not_balance(monkeypatch, lines, status, found):
    got = _checked(monkeypatch, _ledger(lines, status))
    assert ("RC5" in got) is found
    if found:
        assert got["RC5"][0] == 1 and "missing from the extract" in got["RC5"][1]


def _invoices(*rows):
    cols = {"MANDT": "nvarchar", "BELNR": "nvarchar", "GJAHR": "int", "BUKRS": "nvarchar", "LIFNR": "nvarchar", "XBLNR": "nvarchar",
            "WAERS": "nvarchar", "RMWWR": "decimal", "XRECH": "nvarchar", "STBLG": "nvarchar"}
    return {**_ledger(()), "RBKP": (cols, [("100", str(i), 2027, "1000", "7", *r) for i, r in enumerate(rows, 1)])}


@pytest.mark.parametrize("second,found", [
    (("A1", "EUR", 100, "X", ""), True), (("A2", "EUR", 100, "X", ""), False), (("A1", "SEK", 100, "X", ""), False), (("A1", "EUR", 90, "X", ""), False),
    (("A1", "EUR", 100, "", ""), False), (("A1", "EUR", 100, "X", "99"), False)],
    ids=("twice", "another reference", "another currency", "another amount", "a credit memo", "reversed"))
def test_a_supplier_invoice_that_may_be_there_twice_is_a_candidate(monkeypatch, second, found):
    got = _checked(monkeypatch, _invoices(("A1", "EUR", 100, "X", ""), second, ("", "EUR", 5, "X", ""), ("", "EUR", 5, "X", "")))
    assert ("RC4" in got) is found
    if found:
        assert "may be" in got["RC4"][1] and "a candidate to look at, not a finding" in got["RC4"][1] and "A1" not in got["RC4"][1]


# ------------------------------------------------------------------------------------------------ the SAP pack's gaps
def test_the_three_missing_links_and_the_stock_key(monkeypatch):
    def score():
        s, ex = Z.sqlite(("sap",))
        p = infer.plan(s, execute=ex, profile=True)
        got = {f"sap.{r.source}.{'+'.join(sorted(c for c in r.source_cols if c != 'MANDT'))} > sap.{r.target}" for r in p.relationships}
        return got, p.keys["MARD"]
    before, key = score()
    assert key == (["MANDT", "MATNR", "WERKS"], "K6") or key[0] == ["MANDT", "MATNR", "WERKS"]
    monkeypatch.setenv(sap_links.FLAG, "1")
    after, key = score()
    assert sorted(key[0]) == ["LGORT", "MANDT", "MATNR", "WERKS"]
    assert after - before == {"sap.LFB1.AKONT+BUKRS > sap.SKB1", "sap.VBAP.WERKS > sap.T001W", "sap.LIPS.WERKS > sap.T001W"}
    assert before <= after


def test_the_pack_is_the_same_without_the_switch(monkeypatch):
    plain = sap_pack.load("sap")
    monkeypatch.setenv(sap_links.FLAG, "1")
    more = sap_pack.load("sap")
    assert set(more["tables"]) - set(plain["tables"]) == {"MARD"} and len(more["relationships"]) == len(plain["relationships"]) + 5
    for r in more["relationships"][-5:]:
        assert set(r["sources"]) <= set(more["sources"])
    monkeypatch.delenv(sap_links.FLAG)
    assert sap_pack.load("sap") == plain


def test_the_switches_are_off_by_default():
    assert not GT.on({}) and not sap_links.on({}) and GT.on({GT.FLAG: "1"}) and sap_links.on({sap_links.FLAG: "true"})


def test_a_drafted_query_says_what_its_total_holds(monkeypatch):
    from fabric_backend import answers

    def said(schema, question, *tables):
        s, ex = Z.sqlite((schema,))
        return " ".join(answers.draft(server._hosted_plan(s, None, None, ex), question, list(tables))["assumptions"])
    won, billed = ("crm", "total actual value per account", "opportunity", "account"), ("sap", "total NETWR in VBRK per company code", "VBRK")
    assert "opportunity.IsDelete" in said(*won) and "transactioncurrency.isocurrencycode" in said(*won)
    assert "SAP stores a credit posting without a sign, so VBRK.NETWR counts as minus" in said(*billed)       # LEFT1: the query does it, not only says it
    monkeypatch.delenv(GT.FLAG)
    assert "IsDelete" not in said(*won) and "minus" not in said(*billed)


def test_a_measure_someone_wrote_reads_as_before_without_the_switch(monkeypatch):
    from fabric_backend import report, report_amounts
    amount = "SUMX('T', 'T'[Amount] * IF('T'[IsDeleted] = 1, 0, 1))"
    count = {"table": "T", "measure": "Rows in T", "expression": "COUNTROWS(FILTER('T', NOT('T'[IsDeleted] = 1)))"}
    assert report_amounts.parse(amount)["leaves_out"] == [("T", "IsDeleted")] and report.title_of({"tables": {}}, count) != "Rows in T"
    monkeypatch.delenv(GT.FLAG)
    assert report_amounts.parse(amount) is None and report.title_of({"tables": {}}, count) == "Rows in T"
