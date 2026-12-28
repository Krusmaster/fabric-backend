"""DRAFTSUM1 (28 December 2026): the totals of the drafts that are not Fabric's gold views (Databricks, Snowflake, dbt, the
T-SQL views, the shared customer, the drafted query and the analysis notebook) with GOLDSUM1's switch, the ledger check of
KRUSGRAPH_ROW_CHECKS, and a payment that a BgMax and a camt.054 file both give. Each SQL statement runs in SQLite over the
rows of an invented company whose true totals are known; the wrong total without the switch is asserted beside the right
one. Nothing runs in Fabric, Databricks or Snowflake."""
import copy
import json
import re
import sqlite3
from decimal import Decimal as D

import pytest
import yaml

from fabric_backend import (agent_context, agent_tests, analysis_notebook, analysis_plan, answers, bank_files, combine, cross_match as X,
                            cross_products, data_agent, databricks_drafts as DB, dbt, draft_totals as DT, evidence, gold_totals as GT, infer,
                            ossie, payment_refs as P, row_checks, semantic_view, server, snowflake_drafts as SF, views)
from fabric_backend.dialects import DATABRICKS, TSQL, sqlite_sql
from fabric_backend.schema import Schema
from fixtures import multi_system as MS, second_company as Z
from test_goldsum1_gold_totals import _info
from test_mlc2_shared_customer import _lite as _spark
from test_n156_dbt_flow import _sqlite as _dbt_run
from test_payref1_payment_refs import _canon, _run, _sqlite as _bank



@pytest.fixture(autouse=True)
def switches(monkeypatch):
    for name in Z.SWITCHES:
        monkeypatch.setenv(name, "1")
    monkeypatch.delenv(row_checks.FLAG, raising=False)
    monkeypatch.setenv(GT.FLAG, "1")


def _off(monkeypatch):
    monkeypatch.delenv(GT.FLAG)


def _company(schema):
    """(plan, connection, counts) of one system of Zulu Pumpen, the invented company; its tables are in the schema."""
    s, ex = Z.sqlite((schema,))
    p = server._hosted_plan(s, None, None, ex)
    ex.connection.row_factory = None
    return p, ex.connection, evidence.validate(p, ex, max_items=400)


def _by(rows, *n):
    """{key: total} over rows of (keys..., amount), a None amount as nothing."""
    out = {}
    for r in rows:
        k = r[:-1] if len(r) > 2 else r[0]
        out[k] = out.get(k, D(0)) + D(str(r[-1] or 0))
    return {k: v for k, v in out.items() if v}


def _unnamed(sql):
    return sql.replace("`cat`.", "").replace('DB1.', "")


def _run_sql(con, sql):
    return con.execute(MS.once(_spark(_unnamed(sql)))).fetchall()


BILL = ("1000", "EUR")                       # the company code and currency with the planted faults
TRUE = Z.truth()


# ------------------------------------------------------------------------------------------------ Databricks
def _metric_source(con, p, v, fact):
    y = yaml.safe_load(next(x["yaml"] for x in DB.metric_views(p, "cat", validation=v)["views"] if x["fact"] == fact))
    source = y["source"]
    measures = " ".join(m["expr"] for m in y["measures"])
    return (f"({source})" if source.startswith("SELECT") else "`" + source.replace("`", "").replace("cat.", "").replace(".", "`.`") + "`"), measures


def test_the_databricks_metric_view_sums_the_known_bills_and_deals(monkeypatch):
    p, con, v = _company("sap")
    total = lambda src, c: _by(_run_sql(con, f"SELECT BUKRS, WAERK, SUM({c}) FROM {src} AS m GROUP BY BUKRS, WAERK"))       # noqa: E731
    src, measures = _metric_source(con, p, v, "VBRK")
    assert "SUM(`NETWR_signed`)" in measures and total(src, "NETWR_signed") == TRUE["invoiced"]
    lines, _ = _metric_source(con, p, v, "VBRP")
    assert _by(_run_sql(con, f"SELECT SUM(NETWR_signed), SUM(NETWR_signed) FROM {lines} AS m"))
    assert D(str(_run_sql(con, f"SELECT SUM(NETWR_signed) FROM {lines} AS m")[0][0])) == sum(TRUE["invoiced"].values())
    crm, deals, v2 = _company("crm")
    won = lambda s: D(str(_run_sql(deals, f"SELECT SUM(actualvalue) FROM {s} AS m WHERE statecode = 1")[0][0]))              # noqa: E731
    assert won(_metric_source(deals, crm, v2, "opportunity")[0]) == sum(TRUE["won"].values())
    _off(monkeypatch)
    src, measures = _metric_source(con, p, v, "VBRK")
    assert "SUM(`NETWR`)" in measures and total(src, "NETWR")[BILL] == TRUE["invoiced"][BILL] + 2 * 500                     # the credit memo added
    assert won(_metric_source(deals, crm, v2, "opportunity")[0]) == sum(TRUE["won"].values()) + 9999                         # a deleted deal counted


def _pipeline(con, p):
    """The pipeline's silver and gold in SQLite: a materialized view is a table, and a constraint that drops rows deletes."""
    files = DB.pipeline(p, "cat")["files"]
    for stmt in [s for f in ("silver.sql", "gold.sql") for s in re.split(r";\s*\n", files[f].replace("-- COMMAND ----------", "")) if "MATERIALIZED VIEW" in s]:
        name = _unnamed(re.search(r"MATERIALIZED VIEW (\S+)", stmt).group(1))
        if "krusgraph_quarantine" in name:
            continue
        gone = re.findall(r"EXPECT \((.*)\) ON VIOLATION DROP ROW", stmt)
        query, drop = re.split(r"\nAS\s*\n?", stmt, maxsplit=1)[1].rstrip(";"), []
        if (ex := re.match(r"SELECT \* EXCEPT \(([^)]*)\)", query)):
            drop, query = [c.strip() for c in ex.group(1).split(",")], "SELECT *" + query[ex.end():]
        con.execute(f"CREATE TABLE {name} AS {MS.once(_spark(_unnamed(query)))}")
        for cond in gone:
            con.execute(f"DELETE FROM {name} WHERE NOT ({_spark(cond)})")
        for c in drop:
            con.execute(f"ALTER TABLE {name} DROP COLUMN {c}")
    return files


@pytest.mark.parametrize("state", ("on", "off"))
def test_the_databricks_pipeline_keeps_the_bill_without_an_accounting_document(monkeypatch, state):
    if state == "off":
        _off(monkeypatch)
    p, con, _ = _company("sap")
    con.execute("ATTACH DATABASE ':memory:' AS silver")
    con.execute("ATTACH DATABASE ':memory:' AS gold")
    con.create_function("REGEXP", 2, lambda pat, v: v is not None and re.search(pat, str(v)) is not None)
    files = _pipeline(con, p)
    column = "NETWR_signed" if state == "on" else "NETWR"
    got = _by(con.execute(f"SELECT BUKRS, WAERK, SUM({column}) FROM gold.VBRK GROUP BY BUKRS, WAERK").fetchall())
    assert (got == TRUE["invoiced"]) if state == "on" else (got[BILL] == TRUE["invoiced"][BILL] - 1800 + 2 * 500)
    assert ("kept in silver as it is" in files["silver.sql"]) is (state == "on")


# ------------------------------------------------------------------------------------------------ Snowflake
def _snow(con, p, v, table):
    y = yaml.safe_load(SF.semantic_view(p, "DB1", validation=v)["yaml"])
    t = next(t for t in y["tables"] if t["name"] == table.lower())
    b = t["base_table"]
    sums = [m["expr"] for m in t.get("metrics", [])]
    facts = {f["name"]: f["expr"] for f in t.get("facts", [])}
    return (f"({b['definition']})" if "definition" in b else f'"{b["schema"]}"."{b["table"]}"'), sums, facts


def test_the_snowflake_semantic_view_sums_the_known_totals(monkeypatch):
    p, con, v = _company("sap")
    src, sums, facts = _snow(con, p, v, "VBRK")
    assert "SUM(vbrk.netwr_signed)" in sums and "netwr_signed" in facts
    total = lambda s, c: _by(_run_sql(con, f"SELECT BUKRS, WAERK, SUM({c}) FROM {s} AS m GROUP BY BUKRS, WAERK"))           # noqa: E731
    assert total(src, facts["netwr_signed"]) == TRUE["invoiced"]
    order, _, f = _snow(con, p, v, "VBAP")
    assert _by(_run_sql(con, f"SELECT WAERK, SUM({f['netwr']}) FROM {order} AS m GROUP BY WAERK")) == _currency(TRUE["ordered"])
    _off(monkeypatch)
    src, sums, facts = _snow(con, p, v, "VBRK")
    assert total(src, facts["netwr"])[BILL] == TRUE["invoiced"][BILL] + 1000
    order, _, f = _snow(con, p, v, "VBAP")
    got = _by(_run_sql(con, f"SELECT WAERK, SUM({f['netwr']}) FROM {order} AS m GROUP BY WAERK"))
    assert sum(got.values()) - sum(TRUE["ordered"].values()) == 77777                                                      # the test client's order


def _currency(d):
    out = {}
    for (_, cur), v in d.items():
        out[cur] = out.get(cur, D(0)) + v
    return out


# ------------------------------------------------------------------------------------------------ dbt and the views
def _rows(schema):
    return {t: [{c: float(v) if isinstance(v, D) else v for c, v in zip(cols, r)} for r in rows] for t, (cols, _, rows) in Z.data((schema,))[schema].items() if rows}


def _mart(files, schema, fact):
    model = next(k.rsplit("/", 1)[1][:-4] for k in files if re.search(rf"/fct_{fact}\.sql$", k))
    return _dbt_run(_rows(schema), files, model)


def _project(p, schema, v):
    return dbt.project(p, "data", schema, validation=v)


@pytest.mark.parametrize("state", ("on", "off"))
def test_the_dbt_marts_hold_the_known_totals(monkeypatch, state):
    if state == "off":
        _off(monkeypatch)
    p, _, v = _company("sap")
    out = _project(p, "sap", v)
    bills = _mart(out["files"], "sap", "vbrk")
    got = _by([(r["bukrs"], r["waerk"], r["netwr_signed" if state == "on" else "netwr"]) for r in bills])
    assert (got == TRUE["invoiced"]) if state == "on" else (got[BILL] == TRUE["invoiced"][BILL] + 1000)
    lines = [k for k in bills[0] if k.startswith("vbrp_netwr")]
    if state == "on":                                            # the lines summed before the join have the sign too
        assert sum(D(str(r["vbrp_netwr_signed_sum"])) for r in bills) == sum(TRUE["invoiced"].values())
    else:
        assert lines == ["vbrp_netwr_sum"]
    crm, _, v2 = _company("crm")
    deals = [r for r in _mart(_project(crm, "crm", v2)["files"], "crm", "opportunity") if r["statecode"] == 1]
    assert sum(D(str(r["actualvalue"])) for r in deals) == sum(TRUE["won"].values()) + (0 if state == "on" else 9999)


def test_the_dbt_projects_own_checks_pass_over_the_rows_that_are_left_out():
    from test_n156_dbt_flow import without_jinja
    p, _, v = _company("crm")
    files = _project(p, "crm", v)["files"]
    path = next(k for k in files if k.startswith("tests/krusgraph_checks/fct_opportunityproduct") and "one_row_per" in k)
    mart = next(v for k, v in files.items() if k.endswith("/fct_opportunityproduct.sql"))
    # the mart and the test's right side read the same rows
    con_rows = _dbt_run(_rows("crm"), {**files, "x/probe.sql": files[path].replace("{{ ref('fct_opportunityproduct') }}", f"(\n{_body(mart)}\n)")}, "probe")
    assert con_rows == [] and "Both sides leave out the same rows" in files[path]
    assert without_jinja(files[path])


def _body(sql):
    return sql.split("}}\n\n", 1)[1]


def test_the_views_hold_the_known_totals(monkeypatch):
    def total(d):
        p, con, _ = _company("crm")
        view = next(x["sql"] for x in views.statements(p, "vv", d)["views"] if x["name"] == "vw_opportunity_parentaccount")
        select = view[view.index("SELECT"):]
        return D(str(_run_sql(con, f"SELECT SUM(actualvalue) FROM ({select}) AS v WHERE statecode = 1")[0][0]))
    assert [total(d) for d in (TSQL, DATABRICKS)] == [sum(TRUE["won"].values())] * 2
    p, con, _ = _company("sap")
    bills = next(x["sql"] for x in views.statements(p, "vv")["views"] if x["name"] == "vw_VBRP")
    assert D(str(_run_sql(con, f"SELECT SUM(NETWR_signed) FROM ({bills[bills.index('SELECT'):]}) AS v")[0][0])) == sum(TRUE["invoiced"].values())
    assert "-- Not counted in VBRP" in bills
    _off(monkeypatch)
    assert total(TSQL) == sum(TRUE["won"].values()) + 9999


# ------------------------------------------------------------------------------------------------ a credit memo request
def _requests(category=True):
    """Two orders of 1,000 and a credit memo request (K) of 300 and a return (H) of 200 on them, with their items."""
    s = Schema(schema="erp")
    from fabric_backend.schema import Column, Table
    t = lambda n, *cols: s.tables.__setitem__(n, Table(n, [Column(c, ty) for c, ty in cols], schema="erp"))                # noqa: E731
    t("VBAK", ("MANDT", "nvarchar"), ("VBELN", "nvarchar"), *([("VBTYP", "nvarchar")] if category else []), ("AUART", "nvarchar"), ("KUNNR", "nvarchar"),
      ("NETWR", "decimal"), ("WAERK", "nvarchar"), ("AUDAT", "nvarchar"))
    t("VBAP", ("MANDT", "nvarchar"), ("VBELN", "nvarchar"), ("POSNR", "nvarchar"), ("MATNR", "nvarchar"), ("NETWR", "decimal"), ("WAERK", "nvarchar"),
      ("KWMENG", "decimal"))
    t("KNA1", ("MANDT", "nvarchar"), ("KUNNR", "nvarchar"), ("LAND1", "nvarchar"))
    con = sqlite3.connect(":memory:")
    con.execute("ATTACH DATABASE ':memory:' AS erp")
    for x in s.tables.values():
        con.execute(f"CREATE TABLE erp.{x.name} ({', '.join(x.column_names)})")
    for n, kind, amount in (("1", "C", 1000), ("2", "C", 1000), ("3", "K", 300), ("4", "H", 200)):
        con.execute(f"INSERT INTO erp.VBAK VALUES ({', '.join('?' * len(s.tables['VBAK'].columns))})",
                    ("100", n, *([kind] if category else []), "TA", "C1", amount, "SEK", "20270110"))
        con.execute("INSERT INTO erp.VBAP VALUES (?, ?, ?, ?, ?, ?, ?)", ("100", n, "10", "M1", amount, "SEK", 1))
    con.execute("INSERT INTO erp.KNA1 VALUES ('100', 'C1', 'SE')")
    return infer.plan(s), con


def test_a_credit_memo_request_is_subtracted_as_a_credit_memo_is(monkeypatch):
    p, con = _requests()
    for fact in ("VBAK", "VBAP"):
        got = DT.source_sql(p, fact, lambda t: f"erp.{t}", TSQL.quote, tsql=True)
        assert con.execute(f"SELECT SUM(NETWR_signed), SUM(NETWR) FROM ({got['sql']}) AS v").fetchone() == (1500, 2500), fact
    assert GT.codes(p, "VBAP") == (("K", "H"), ()) and "VBTYP for orders alone" in " ".join(DT.notes(p, ["VBAK"]))
    said = " ".join(answers.draft(p, "total NETWR of VBAK", ["VBAK"])["assumptions"])
    assert "VBAK.NETWR counts as minus where VBAK.VBTYP is K, H" in said and "without a sign" in said       # LEFT1: the query does it
    without, _ = _requests(category=False)
    assert "cannot be told from an order" in " ".join(DT.notes(without, ["VBAK"]))
    _off(monkeypatch)
    assert DT.source_sql(p, "VBAK", str, str) is None


def test_the_fabric_gold_and_the_model_take_the_same_sign():
    from fabric_backend import gold, semantic_model
    p, _ = _requests()
    v = next(x for x in gold.spec(p, _info("erp"))["views"] if x["fact"] == "VBAP")
    assert ("f.NETWR * CASE WHEN d1.VBTYP IN ('K', 'H') THEN -1 ELSE 1 END", "NETWR_signed") in GT.computed_sql(v, str)
    m = semantic_model.draft(p, _info("erp"), "m")
    assert '"K", -1, "H", -1' in "".join(m["parts"].values())


# ------------------------------------------------------------------------------------------------ the shared customer
def _shared(table_rows=None):
    s, ex = Z.sqlite()
    con = ex.connection
    con.row_factory = None
    if table_rows:
        table_rows(con)
    con.execute("ATTACH DATABASE ':memory:' AS gold")
    r = X.count(s, ex)
    items = X.merge([X.card(k) for k in r["candidates"]], None)
    acc = X.accepted(X.decide(items, [{"item": m["id"], "review": "accepted"} for m in items if m["offer"] == "accept"]))
    spec = X.build_spec(acc, s)
    for _, sql in spec["statements"]:
        con.execute(MS.once(_spark(sql)))
    return s, ex, con, acc, spec


@pytest.mark.parametrize("state", ("on", "off"))
def test_the_shared_customers_orders_leave_out_the_deleted_ones(monkeypatch, state):
    if state == "off":
        _off(monkeypatch)
    monkeypatch.setenv("KRUSGRAPH_OWN_MASTERS", "1")
    s, ex, con, acc, spec = _shared()
    name = next(t for t in spec["tables"] if t.lower().endswith("bestellungen"))
    got = _by(con.execute(f"SELECT Waehrung, SUM(Betrag) FROM gold.{name} GROUP BY Waehrung").fetchall())
    assert sum(got.values()) == sum(TRUE["portal_ordered"].values()) + (0 if state == "on" else 3600)
    lines = next(t for t in spec["tables"] if t.lower().endswith("vbap"))
    gone = D(str(con.execute(f"SELECT SUM(NETWR) FROM gold.{lines}").fetchone()[0])) - sum(TRUE["ordered"].values())
    assert gone == (0 if state == "on" else 77777)
    for label, sql in spec["checks"]:                            # the notebook's own checks hold over the rows that count
        assert not con.execute(_spark(sql)).fetchone()[0], label
    assert X.readback(acc, s, ex)["state"] == "verified"
    assert ("true_totals" in spec) is (state == "on")


def test_a_deleted_customer_is_no_shared_customer_and_its_order_is_kept(monkeypatch):
    monkeypatch.setenv("KRUSGRAPH_OWN_MASTERS", "1")

    def drop(con):
        con.execute("UPDATE portal.Kunden SET IstGeloescht = 1 WHERE KundenNr = (SELECT KundenNr FROM portal.Bestellungen WHERE IstGeloescht = 0 LIMIT 1)")
    _, _, con, _, spec = _shared(drop)
    n = lambda sql: con.execute(sql).fetchone()[0]                                             # noqa: E731
    assert n("SELECT COUNT(*) FROM gold.xref_customer WHERE source_system = 'portal'") == n("SELECT COUNT(*) FROM portal.Kunden WHERE IstGeloescht = 0")
    orders = next(t for t in spec["tables"] if t.lower().endswith("bestellungen"))
    assert n(f"SELECT COUNT(*) FROM gold.{orders} WHERE customer_key IS NULL") >= 1
    assert D(str(n(f"SELECT SUM(Betrag) FROM gold.{orders}"))) == sum(TRUE["portal_ordered"].values())
    assert any("without a customer_key" in x for x in spec["true_totals"])


@pytest.mark.parametrize("state", ("on", "off"))
def test_customer_360_subtracts_the_credit_memo(monkeypatch, state):
    if state == "off":
        _off(monkeypatch)
    monkeypatch.setenv("KRUSGRAPH_CROSS_PRODUCTS", "1")
    s, _, con, _, sc = _shared()
    spec = cross_products.build_spec(sc, None, s)
    for _, sql in spec["statements"]:
        con.execute(MS.once(_spark(sql)))
    got = D(str(con.execute("SELECT SUM(amount) FROM gold.customer_360 WHERE source_table = 'sap.VBRK'").fetchone()[0]))
    assert got == sum(TRUE["invoiced"].values()) + (0 if state == "on" else 1000)


@pytest.mark.parametrize("apart", (False, True))
def test_the_combined_gold_leaves_the_deleted_rows_out(monkeypatch, apart):
    def deals():
        s, ex = Z.sqlite()
        p = server._hosted_plan(s, None, None, ex)
        found = combine.count(p, ex)
        c = next(c for c in found["candidates"] if c.get("holds"))
        g = combine.gold_sql(c, p, found["facts"], apart=apart)
        name = next(f["name"] for f in found["facts"] if f["table"] == "crm.opportunity")
        sql = g[name]
        source = re.search(r"f\.\* FROM (.*) AS f\n", sql, re.S).group(1)
        return D(str(_run_sql(ex.connection, f"SELECT SUM(actualvalue) FROM {source} AS f WHERE statecode = 1")[0][0]))
    assert deals() == sum(TRUE["won"].values())
    _off(monkeypatch)
    assert deals() == sum(TRUE["won"].values()) + 9999


# ------------------------------------------------------------------------------------------------ the drafted query
def test_the_drafted_query_keeps_a_row_whose_link_finds_nothing(monkeypatch):
    p, con, _ = _company("sap")
    ask = lambda: answers.draft(p, "total NETWR of VBRK per BKPF", ["VBRK", "BKPF"])           # noqa: E731
    total = lambda a: sum(D(str(r[-1] or 0)) for r in con.execute(sqlite_sql(a["tsql"])).fetchall())       # noqa: E731
    a = ask()
    whole = D(str(con.execute("SELECT SUM(NETWR) FROM sap.VBRK").fetchone()[0]))
    assert "LEFT JOIN" in a["tsql"] and total(a) == whole - 2 * 500 == sum(TRUE["invoiced"].values())      # LEFT1: and the credit memo is minus
    assert any("LEFT JOIN: VBRK -> BKPF" in x for x in a["assumptions"])
    _off(monkeypatch)
    b = ask()
    assert "LEFT JOIN" not in b["tsql"] and total(b) == whole - 1800 and not any("LEFT JOIN" in x for x in b["assumptions"])


def test_the_drafted_query_still_leaves_out_a_line_without_its_document():
    p, con, _ = _company("portal")
    a = answers.draft(p, "How many BestellPositionen per Bestellungen?", ["BestellPositionen", "Bestellungen"])
    assert "LEFT JOIN [" not in a["tsql"] and any("a BestellPositionen row whose Bestellungen is missing" in x for x in a["assumptions"])


# ------------------------------------------------------------------------------------------------ the analysis notebook
@pytest.mark.parametrize("state", ("on", "off"))
def test_the_analysis_notebook_reads_the_known_bills(monkeypatch, state):
    if state == "off":
        _off(monkeypatch)
    s, ex = Z.sqlite(("sap",))
    p = server._hosted_plan(s, None, None, ex)
    r = analysis_plan.recommend(p, ex)
    for e in r["recommendations"]:                                # the invented company is too small for a forecast: read its rows anyway
        e["readiness"] = "partial"
    code = analysis_notebook._read(analysis_notebook.spec(r, "A3", _info("sap")))
    sql = re.search(r'spark\.sql\(f"""\n(.*?)"""\)', code, re.S).group(1)
    sql = eval("f" + repr(sql), {"source": lambda t: f"sap.`{t}`"})                            # noqa: S307 - the drafted f-string, as the notebook reads it
    got = _by([(r[6], r[4]) for r in ex.connection.execute(sql).fetchall()])
    assert sum(got.values()) == sum(TRUE["invoiced"].values()) + (0 if state == "on" else 1000)
    rows = ex.connection.execute(f"SELECT COUNT(*) FROM ({sql}) AS x").fetchone()[0]
    counts = r["signals"]["counts"]
    assert counts["billing"]["totals"]["row_count"] == rows       # what the notebook compares itself with


# ------------------------------------------------------------------------------------------------ what is said
def test_the_model_formats_and_the_agent_say_the_same_rules(monkeypatch):
    p, con, v = _company("crm")
    fabric = {m["name"]: m for m in semantic_view.draft(p, _info("crm"))["summary"]["metrics_list"]}
    assert fabric["Rows in opportunity"]["dax"] == "COUNTROWS(FILTER('opportunity', NOT('opportunity'[IsDelete] = 1)))"
    text = json.dumps(ossie.export(p, v))
    expr = re.search(r"SUM\(CASE WHEN CAST\(\S*IsDelete\S* AS INT\) = 1 THEN 0 ELSE 1 END\)", text.replace('\\"', "")).group(0)
    assert con.execute(f"SELECT {expr} FROM crm.opportunity").fetchone()[0] == con.execute("SELECT COUNT(*) FROM crm.opportunity WHERE IsDelete = 0").fetchone()[0]
    ctx = json.dumps(agent_context.build(p, "lh", "crm"))
    assert "Rows and signs for a total" in ctx and "LEFT JOIN" in ctx and "Rows and signs for a total:" in data_agent.instructions(p, "lh", "crm")
    right = agent_tests.questions(p, v)
    asked = next(q for q in right["questions"] if "opportunity rows" in q["question"] or "How many opportunity are" in q["question"])
    assert "IsDelete" in asked["sql"] and "true_totals" in right
    for q in right["questions"]:
        con.execute(sqlite_sql(q["sql"]).replace("varchar", "text")).fetchall()
    _off(monkeypatch)
    assert "Rows and signs" not in json.dumps(agent_context.build(p, "lh", "crm")) and "true_totals" not in agent_tests.questions(p, v)


# ------------------------------------------------------------------------------------------------ the ledger
def _ledger():
    s = Schema(schema="erp")
    from fabric_backend.schema import Column, Table
    s.tables["ACDOCA"] = Table("ACDOCA", [Column(c, "decimal" if c in ("HSL", "WSL") else "nvarchar") for c in
                                          ("RCLNT", "RLDNR", "RBUKRS", "GJAHR", "BELNR", "DOCLN", "RACCT", "HSL", "WSL", "RWCUR")], schema="erp")
    for name in ("BKPF", "T001", "KNA1"):                         # beside it, so the SAP pack knows the tables
        key = {"BKPF": ("MANDT", "BUKRS", "BELNR", "GJAHR"), "T001": ("MANDT", "BUKRS"), "KNA1": ("MANDT", "KUNNR")}[name]
        s.tables[name] = Table(name, [Column(c, "nvarchar") for c in key], schema="erp")
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    con.execute("ATTACH DATABASE ':memory:' AS erp")
    for name in ("BKPF", "T001", "KNA1"):
        con.execute(f"CREATE TABLE erp.{name} ({', '.join(s.tables[name].column_names)})")
    con.execute(f"CREATE TABLE erp.ACDOCA ({', '.join(s.tables['ACDOCA'].column_names)})")
    line = lambda led, doc, n, amount: con.execute("INSERT INTO erp.ACDOCA VALUES (?,?,?,?,?,?,?,?,?,?)", ("100", led, "1000", "2027", doc, n, "4000", amount, amount, "SEK"))   # noqa: E731
    for led in ("0L", "2L"):
        for doc in ("1", "2", "3"):
            line(led, doc, "1", 100.1)
            line(led, doc, "2", -100.1)
    con.execute("DELETE FROM erp.ACDOCA WHERE RLDNR = '2L' AND BELNR = '3' AND DOCLN = '2'")    # one line missing in one ledger
    line("0L", "", "1", 55)                                                                    # no document: a carried balance
    return infer.plan(s), lambda sql: [dict(r) for r in con.execute(sqlite_sql(sql))]


def test_a_ledgers_document_that_does_not_balance_is_counted_per_ledger(monkeypatch):
    p, ex = _ledger()
    assert row_checks.check(p, ex) is None
    monkeypatch.setenv(row_checks.FLAG, "1")
    found, = [f for f in row_checks.check(p, ex)["findings"] if f["rule"] == "RC6"]
    assert (found["found"], found["records"], found["column"]) == (1, 6, "HSL")
    assert found["what"].startswith("1 of 6 documents in ACDOCA does not add up to zero in its ledger") and "signed amount" in found["what"]


# ------------------------------------------------------------------------------------------------ one payment in two files
def _files(serial="BGC000000001", details=1, day="2027-01-18", amount=D("500.00"), currency="SEK", ref="10017", camt_ref="10017", kind="camt.054", second=None):
    """A BgMax payment of 500 with an OCR, and a camt entry that is the same payment or looks like it. `serial`: the camt
    entry's AcctSvcrRef; `second`: another payment in the BgMax deposit."""
    t = {k: [] for k in ("BANK_ACCOUNT", "BANK_STATEMENT", "BANK_ENTRY", "BANK_TRANSACTION", "BANK_REFERENCE", "BANK_COUNTERPARTY")}
    from fabric_backend.bank_parse import _row
    add = lambda table, **v: t[table].append(_row(table, **v))                                 # noqa: E731

    def one(sid, eno, account, kind_, svc, day_, amount_, cur, ref_, n=1):
        add("BANK_ENTRY", STATEMENT_ID=sid, ENTRY_NO=eno, ACCOUNT_ID=account, ACCT_SVCR_REF=svc, BOOKING_DATE=day_, AMOUNT=amount_, CURRENCY=cur, SIGNED_AMOUNT=amount_)
        for tno in range(1, n + 1):
            add("BANK_TRANSACTION", STATEMENT_ID=sid, ENTRY_NO=eno, TX_NO=tno, **({"AMOUNT": amount_, "CURRENCY": cur} if kind_ == "bgmax" else {}))
        if ref_:
            add("BANK_REFERENCE", STATEMENT_ID=sid, ENTRY_NO=eno, TX_NO=1, REF_NO=1, REFERENCE=ref_, REFERENCE_KIND="creditor_reference")
    add("BANK_STATEMENT", STATEMENT_ID="bg", MESSAGE_TYPE="bgmax", ACCOUNT_ID="BG9990001")
    one("bg", 1, "BG9990001", "bgmax", "BGC000000001", "2027-01-18", D("500.00"), "SEK", ref)
    if second:
        one("bg", 2, "BG9990001", "bgmax", "BGC000000002", "2027-01-18", second, "SEK", "10025")
    add("BANK_STATEMENT", STATEMENT_ID="n", MESSAGE_TYPE=kind, ACCOUNT_ID=P.OWN_IBAN)
    one("n", 1, P.OWN_IBAN, kind, serial, day, amount, currency, camt_ref, details)
    return t


INVOICE = [{"INVOICE_SYSTEM": "Fortnox", "INVOICE_KEY": "1001", "INVOICE_NUMBER": "1001", "PAYMENT_REFERENCE": "10017", "AMOUNT": "500.00", "CURRENCY": "SEK"}]
SAME, MAYBE, OTHER = "left out", "reported", "two payments"
TWO_FILES = {
    "the serial number says it": (_files(), SAME),
    "with a time in the booking date": (_files(day="2027-01-18T06:15:00"), SAME),
    "on the statement": (_files(kind="camt.053"), SAME),
    "no reference in the camt file": (_files(camt_ref=None), SAME),
    "another serial, the same OCR": (_files(serial="X1"), MAYBE),
    "no serial, no OCR": (_files(serial=None, camt_ref=None), MAYBE),
    "the sum of the deposit": (_files(serial="X1", camt_ref=None, second=D("250.00"), amount=D("750.00")), MAYBE),
    "the same day and amount, another OCR": (_files(serial="X1", camt_ref="10025"), OTHER),
    "the same serial, another amount": (_files(amount=D("400.00")), OTHER),
    "the same serial, another day": (_files(day="2027-01-19"), OTHER),
    "the same serial in euro": (_files(currency="EUR"), OTHER),
}


@pytest.mark.parametrize("case", list(TWO_FILES))
def test_a_payment_in_bgmax_and_camt_is_counted_once_or_reported(case):
    tables, want = TWO_FILES[case]
    r = P.match(tables, INVOICE)
    assert (r["counts"].get("read_twice"), r["counts"].get("maybe_read_twice")) == {SAME: (1, None), MAYBE: (None, 1), OTHER: (None, None)}[want]
    found = [f for f in P.findings(r, INVOICE) if f["rule"] == "PR9"]
    assert bool(found) is (want == MAYBE)
    if want == SAME:                                             # paid once: not "more than the invoice"
        assert [x["STATUS"] for x in r["rows"]] == ["matched"] and r["rows"][0]["PAYMENT_KEY"].startswith("bg|")
    for d in (TSQL, DATABRICKS):                                 # the drafted SQL says the same as Python
        con = _bank(tables, INVOICE)
        assert _canon(_run(con, d)) == _canon(r["rows"])
        got = con.execute(P.maybe_sql(d).replace(" AS STRING)", " AS TEXT)")).fetchall()
        assert [(g[0], g[4], g[5]) for g in got] == [(m["CAMT"], m["BGMAX"], m["WHY"]) for m in r.get("maybe_read_twice", [])]


def test_the_wrong_total_before_and_the_draft_that_lists_the_pairs(monkeypatch):
    tables, _ = TWO_FILES["the serial number says it"]
    paid = lambda: sum(p["AMOUNT"] for p in P.payments(tables))                                # noqa: E731
    assert paid() == 500
    monkeypatch.setattr(P, "in_bgmax", lambda *a, **k: set())
    assert paid() == 1000                                        # what it was: one payment, counted from both files
    g = P.gold_view_draft()
    assert set(g["maybe_read_twice"]["sql"]) == {"tsql", "spark"} and g["creates"] == []
    assert "maybe_read_twice" not in P.gold_view_draft(direction="out")


def test_the_bank_files_net_amount_is_not_summed_over_kinds_of_file():
    tables = _files(kind="camt.053", camt_ref=None)
    extra = copy.deepcopy(tables)
    for t in extra:                                              # the same booking in a camt.054, as a bank sends it
        tables[t] += [{**r, "STATEMENT_ID": "n54", **({"MESSAGE_TYPE": "camt.054"} if t == "BANK_STATEMENT" else {})} for r in extra[t] if r.get("STATEMENT_ID") == "n"]
    con = _bank(tables, [])
    rows = con.execute(bank_files.queries()[0]["sql"]).fetchall()
    assert sorted((r[2], r[3]) for r in rows) == [("bgmax", 500), ("camt.053", 500), ("camt.054", 500)]


# ------------------------------------------------------------------------------------------------ off
def test_off_nothing_is_read_and_nothing_is_said(monkeypatch):
    _off(monkeypatch)
    p, _, v = _company("crm")
    assert DT.source_sql(p, "opportunity", str, str) is None and DT.rule_lines(p) == [] and DT.said(p, {}) is None
    for out in (DB.metric_views(p, "cat", validation=v), DB.pipeline(p, "cat"), SF.semantic_view(p, "DB1", validation=v), views.statements(p), agent_tests.questions(p, v)):
        assert "true_totals" not in out
    assert all("live" not in side for side in X.sides(Z.sqlite()[0]).values())
