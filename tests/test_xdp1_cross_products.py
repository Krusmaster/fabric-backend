"""2026-12-27, round XDP1: two data products across systems (fabric_backend/cross_products.py), behind
KRUSGRAPH_CROSS_PRODUCTS, off by default.

Customer 360 and Quote to cash, built in gold from the shared customer's re-keyed tables (MLC2) and the accepted
document links' bridges (DL1/DL2). Tested on the extended synthetic demo (multi_system_demo.tables(products=True): made-up
companies, `.example` domains): a hit (a row link counted in the rows), no document link (same customer and period
only), no customer link accepted (nothing built), mixed currencies (rule C1) and the data agent's text. The golden files
tests/golden/xdp1_*.json hold the extended demo's answers; `KRUSGRAPH_UPDATE_GOLDEN=1` writes them again.
"""
from __future__ import annotations

import json
import sqlite3
from decimal import Decimal

import pytest
from fixtures import multi_system as F

from fabric_backend import card_masters as CM
from fabric_backend import cross_match as X
from fabric_backend import cross_products as P
from fabric_backend import document_links as DL
from fabric_backend import multi_system_demo as demo
from fabric_backend import server as S
from fabric_backend import workload_api as W

BASE = {"workspace": F.WORKSPACE_ID, "source": F.LAKEHOUSE, "source_name": F.LAKEHOUSE, "schema": F.SCHEMA}
BRIDGE = "link_sfdc_order_m3_order"
NEW = {"d365": ("incident", "invoice"), "sfdc": ("Case",)}


def _lite(sql: str) -> str:
    sql = sql.replace("CREATE OR REPLACE TABLE", "CREATE TABLE").replace(" AS STRING)", " AS TEXT)")
    sql = sql.replace("DECIMAL(38, 2)", "REAL")
    return sql.replace("REGEXP_REPLACE(", "LTRIM(").replace(", '^0+', '')", ", '0')")


def _accept(mod, items: list[dict], decide: bool) -> list[dict]:
    want = [m["id"] for m in items if m["offer"] == "accept"] if decide else []
    return mod.decide(items, [{"item": i, "review": "accepted"} for i in want]) if want else items


def _built(customers: bool = True, documents: bool = True):
    """The extended demo in SQLite with the switch on: the shared customer, the bridges and the two products built."""
    s, ex = demo.sqlite(data=demo.tables(products=True))
    r = X.count(s, ex)
    matches = _accept(X, X.merge([X.card(c) for c in r["candidates"]], None), customers)
    d = DL.count(s, ex)
    links = _accept(DL, DL.merge([DL.card(c) for c in d["candidates"]], None), documents)
    acc, dacc = X.accepted(matches), DL.accepted(links)
    sc = X.build_spec(acc, s) if acc else None
    dl = DL.build_spec(dacc) if dacc else None
    spec = P.build_spec(sc, dl, s)
    con = ex.connection
    con.execute("ATTACH DATABASE ':memory:' AS gold")
    for _, sql in (sc or {}).get("statements", []) + (dl or {}).get("statements", []) + (spec or {}).get("statements", []):
        con.execute(_lite(sql))
    return s, ex, con, matches, links, spec


@pytest.fixture()
def switched(monkeypatch):
    monkeypatch.setenv(P.SWITCH, "1")


@pytest.fixture()
def hit(switched):
    return _built()


# ------------------------------------------------------------------------------------------------ off: as before
def test_off_by_default_the_masters_and_the_demo_are_as_before(monkeypatch):
    monkeypatch.delenv(P.SWITCH, raising=False)
    assert P.on() is False and CM.masters() is X.MASTERS                 # the very same tuple, nothing added
    s, ex = demo.sqlite()
    assert all("incident" not in t.name for t in s)
    plain, more = demo.tables(), demo.tables(products=True)
    assert {k: {n: v for n, v in ts.items() if n not in NEW.get(k, ())} for k, ts in more.items()} == plain
    assert {k: [n for n in ts if n not in plain[k]] for k, ts in more.items()} == {"d365": ["incident", "invoice"], "sfdc": ["Case"], "m3": [], "ebs": []}
    assert demo.notebook_cells() == demo.notebook_cells(products=False)
    assert demo.notebook_cells(schemas=demo.FIVE) == demo.notebook_cells(schemas=demo.FIVE, products=False)


def test_the_extended_notebook_writes_the_rows_the_tests_count():
    cells = demo.notebook_cells(products=True)
    assert cells[2][1].endswith(demo.PRODUCTS_GENERATOR) and "generate_products(data)" in cells[3][1]
    assert "DRY_RUN = True" in cells[1][1] and "round XDP1" in cells[0][1]
    ns: dict = {}
    exec(cells[2][1], ns)                                                # noqa: S102 - the notebook's own generator
    data, _ = ns["generate"](demo.SEED)
    for schema, ts in ns["generate_products"](data).items():
        data[schema].update(ts)
    want = demo.tables(products=True)
    for schema, names in NEW.items():
        for n in names:
            assert [list(r) for r in data[schema][n][2]] == [list(r) for r in want[schema][n][2]]
    assert "random" not in demo.PRODUCTS_GENERATOR.split("def generate_products", 1)[1]


def test_off_the_tools_answer_without_a_data_product(monkeypatch):
    monkeypatch.delenv(P.SWITCH, raising=False)
    monkeypatch.setattr(W, "token_scopes", lambda: None)
    monkeypatch.setattr(S, "MAX_RESULT_CHARS", 10_000_000)
    F.install(monkeypatch, products=True)
    res = _build(_review(), [{"kind": k, "name": k[:3]} for k in ("gold_views", "semantic_model", "data_agent")])
    text = json.dumps(res)
    assert "data_products" not in res and "customer_360" not in text and "q2c_" not in text
    assert "fact_d365_incident" not in text                              # not a fact without the switch


# ------------------------------------------------------------------------------------------------ a hit
def test_cases_and_invoices_are_facts_under_customer_key(hit):
    s, ex, con, matches, links, spec = hit
    sc = X.build_spec(X.accepted(matches), s)
    assert {"fact_d365_incident", "fact_d365_invoice", "fact_sfdc_order", "fact_sfdc_case"} <= set(sc["facts"])
    for name in ("fact_d365_incident", "fact_d365_invoice", "fact_sfdc_case"):
        f = sc["facts"][name]
        n_gold = con.execute(f"SELECT COUNT(*) FROM gold.{name}").fetchone()[0]
        n_src = con.execute(f"SELECT COUNT(*) FROM [{f['schema']}].[{f['table'].split('.', 1)[1]}]").fetchone()[0]
        assert n_gold == n_src                                            # re-keyed, never repeated
    # the two cases of a contact find no account: no customer_key, and so not in customer_360
    assert con.execute("SELECT COUNT(*) FROM gold.fact_d365_incident WHERE customerid IN "
                       "(SELECT contactid FROM d365.contact) AND customer_key IS NULL").fetchone()[0] == 2
    assert X.dry_run(matches, s)["line"].endswith("5 order tables and 4 line tables, and 3 case or invoice tables, re-keyed to it.")
    assert X.ontology_entity(X.accepted(matches), s)["orders"] == [
        "gold.fact_d365_salesorder", "gold.fact_sfdc_opportunity", "gold.fact_sfdc_order", "gold.fact_m3_oohead",
        "gold.fact_ebs_oe_order_headers_all"]


def test_customer_360_sums_each_system_once_and_never_across(hit):
    s, ex, con, matches, links, spec = hit
    for label, sql in spec["checks"]:
        assert con.execute(_lite(sql)).fetchone()[0] == 0, label
    got = {r[0]: r[1:] for r in con.execute("SELECT source_table, SUM(documents), SUM(open_documents), SUM(amount) "
                                            "FROM gold.customer_360 GROUP BY source_table")}
    want_orders = con.execute("SELECT COUNT(*), SUM(totalamount) FROM gold.fact_d365_salesorder WHERE customer_key IS NOT NULL").fetchone()
    assert got["d365.salesorder"][0] == want_orders[0] and got["d365.salesorder"][2] == pytest.approx(want_orders[1])
    m3 = con.execute("SELECT SUM(l.LNAM) FROM gold.fact_m3_ooline AS l JOIN gold.fact_m3_oohead AS h ON h.CONO = l.CONO "
                     "AND h.ORNO = l.ORNO WHERE h.customer_key IS NOT NULL").fetchone()[0]
    assert got["m3.OOHEAD"][2] == pytest.approx(m3)                       # the lines' amount, once per header
    inv = con.execute("SELECT COUNT(*), SUM(totalamount) FROM gold.fact_d365_invoice WHERE customer_key IS NOT NULL "
                      "AND statecode <> 3").fetchone()
    assert got["d365.invoice"][0] == inv[0] and got["d365.invoice"][2] == pytest.approx(inv[1])   # Canceled left out
    open_cases = con.execute("SELECT COUNT(*) FROM gold.fact_d365_incident WHERE customer_key IS NOT NULL AND statecode = 0").fetchone()[0]
    assert got["d365.incident"][1] == open_cases and got["sfdc.Case"][1] is None   # Salesforce's status was not read
    # one row per customer, system, table and currency: nothing summed across systems in a row
    assert con.execute("SELECT COUNT(*) FROM (SELECT customer_key, source_table, currency FROM gold.customer_360 "
                       "GROUP BY customer_key, source_table, currency HAVING COUNT(*) > 1) AS z").fetchone()[0] == 0


def test_a_row_link_is_counted_in_the_rows_and_said_with_the_accepted_counts(hit):
    s, ex, con, matches, links, spec = hit
    assert spec["stages"] == ["won", "ordered", "invoiced"]
    bridge = con.execute(f"SELECT COUNT(*), COUNT(DISTINCT to_key) FROM gold.{BRIDGE}").fetchone()
    rl = dict(con.execute("SELECT source_table, COUNT(row_link) FROM gold.q2c_ordered GROUP BY source_table").fetchall())
    assert rl == {"sfdc.Order": bridge[0], "m3.OOHEAD": bridge[1], "d365.salesorder": 0, "ebs.OE_ORDER_HEADERS_ALL": 0}
    for t in ("q2c_won", "q2c_ordered", "q2c_invoiced"):                # one row per document, never repeated by a link
        assert con.execute(f"SELECT COUNT(*) - COUNT(DISTINCT source_table || '|' || document_key) FROM gold.{t}").fetchone()[0] == 0
    assert con.execute("SELECT COUNT(*) FROM gold.q2c_won").fetchone()[0] == \
        con.execute("SELECT COUNT(*) FROM gold.fact_sfdc_opportunity WHERE StageName = 'Closed Won' AND customer_key IS NOT NULL").fetchone()[0]
    w = P.dry_run(matches, links, s)
    acc = next(m for m in DL.accepted(links))
    assert w["row_links"] == [f"Row link (this Salesforce order became this Infor M3 order): gold.{BRIDGE}, sfdc.Order -> "
                              f"m3.OOHEAD, accepted in Decide; at Check {acc['counts']['rows_single']} of "
                              f"{acc['counts']['source_filled']} filled sfdc.Order rows found exactly one m3.OOHEAD."]
    # the stages no accepted bridge joins are compared by customer and period only, and said so
    assert [x.split(":", 1)[0] for x in w["same_customer_and_period"]] == ["won -> ordered", "ordered -> invoiced"]
    assert all("not evidence that one became the other" in x for x in w["same_customer_and_period"])


# ------------------------------------------------------------------------------------------------ no link
def test_without_a_document_link_nothing_is_called_a_row_link(switched):
    s, ex, con, matches, links, spec = _built(documents=False)
    assert con.execute("SELECT COUNT(row_link), COUNT(*) FROM gold.q2c_ordered").fetchone()[0] == 0
    w = P.dry_run(matches, links, s)
    assert w["row_links"] == ["No row link: no accepted document link reaches a stage of the funnel."]
    assert "Row link (" not in json.dumps(w) and len(w["same_customer_and_period"]) == 2
    assert not any("row link" in m["name"] for m in P.measures(spec))
    assert "row_link column is filled" in P.agent_text(spec)


def test_a_customer_link_not_accepted_builds_nothing(switched):
    s, ex, con, matches, links, spec = _built(customers=False)
    assert spec is None and P.build_spec(None, None, s) is None
    w = P.dry_run(matches, links, s)
    assert w == {"built": [], "line": ("Data products across systems: nothing is built, because no customer link is accepted. "
                                       "Each system stays apart.")}
    assert con.execute("SELECT COUNT(*) FROM gold.sqlite_master").fetchone()[0] - len(DL.accepted(links)) == 0
    assert P.agent_text(None) == ""


# ------------------------------------------------------------------------------------------------ currencies (C1)
def _two_currency_spec():
    src = [{"fact": "fact_sap_vbrk", "schema": "sap", "table": "sap.VBRK", "system": "SAP", "system_name": "SAP",
            "concept": "invoice", "where": "the SAP pack", "amount": "NETWR", "line": None, "currency": "WAERK",
            "open": None, "open_named": False, "cancelled": None, "won": None, "won_named": False, "date": "FKDAT",
            "doc_key": ["MANDT", "VBELN"]}]
    return src, {"statements": [], "tables": ["customer_360", "q2c_invoiced", "q2c_period"], "sources": src,
                 "stages": ["invoiced"], "bridges": [], "gold_schema": "gold", "systems": ["sap"], "names": {},
                 "products": {P.PRODUCT_360: ["customer_360"], P.PRODUCT_Q2C: ["q2c_invoiced", "q2c_period"]}}


def test_mixed_currencies_are_kept_apart_in_gold_and_refused_as_one_sum():
    src, spec = _two_currency_spec()
    con = sqlite3.connect(":memory:")
    con.execute("ATTACH DATABASE ':memory:' AS gold")
    con.execute("CREATE TABLE gold.fact_sap_vbrk (customer_key, MANDT, VBELN, NETWR, WAERK, FKDAT)")
    con.executemany("INSERT INTO gold.fact_sap_vbrk VALUES (?, ?, ?, ?, ?, ?)",
                    [(1, "100", "9001", 100.0, "EUR", "20261101"), (1, "100", "9002", 50.0, "SEK", "20261102"),
                     (1, "100", "9003", 25.0, "EUR", "20261203"), (2, "100", "9004", 10.0, "SEK", "20261204")])
    con.execute(_lite(P.c360_sql(src)))
    rows = con.execute("SELECT customer_key, currency, documents, amount FROM gold.customer_360 ORDER BY 1, 2").fetchall()
    assert rows == [(1, "EUR", 2, 125.0), (1, "SEK", 1, 50.0), (2, "SEK", 1, 10.0)]   # never 175 in one row
    con.execute(_lite(P.stage_sql("invoiced", src, None)))
    assert con.execute("SELECT DISTINCT period FROM gold.q2c_invoiced ORDER BY 1").fetchall() == [("202611",), ("202612",)]
    by = lambda c1: {m["name"]: m for m in P.measures(spec, c1)}
    two = by({"sap_VBRK.WAERK": {"currencies": 2, "outside_rows": 0, "verdict": "bound"}})
    assert two["Invoiced (SAP VBRK)"]["expression"].startswith("IF(HASONEVALUE('customer_360'[currency]), ")
    assert "rule C1 counted more than one currency" in two["Invoiced (SAP VBRK)"]["why"]
    one = by({"sap.VBRK.WAERK": {"currencies": 1, "outside_rows": 0, "verdict": "bound"}})
    assert one["Invoiced (SAP VBRK)"]["expression"] == ("CALCULATE(SUM('customer_360'[amount]), "
                                                        "'customer_360'[source_table] = \"sap.VBRK\")")
    outside = by({"sap.VBRK.WAERK": {"currencies": 1, "outside_rows": 3, "verdict": "finding"}})
    assert outside["Invoiced amount (SAP VBRK)"]["expression"].startswith("IF(HASONEVALUE(")
    uncounted = by(None)
    assert uncounted["Invoiced (SAP VBRK)"]["expression"].startswith("IF(HASONEVALUE(")
    assert "not counted by rule C1" in uncounted["Invoiced (SAP VBRK)"]["why"]


# ------------------------------------------------------------------------------------------------ through the tools
@pytest.fixture()
def api(monkeypatch):
    monkeypatch.setenv(P.SWITCH, "1")
    monkeypatch.setattr(W, "token_scopes", lambda: None)
    monkeypatch.setattr(S, "MAX_RESULT_CHARS", 10_000_000)
    F.install(monkeypatch, products=True)
    yield
    assert F.WRITES == []


def _review(customers: bool = True, documents: bool = True) -> dict:
    rv = W.run_review(W.review_request(BASE))
    c = W.run_check(W.check_request({**BASE, "review": rv["review"], "max_items": 200}))
    ids = (c["matches"]["accept"] if customers else []) + (list((c.get("document_links") or {}).get("accept", [])) if documents else [])
    if not ids:
        return c["review"]
    return W.run_review(W.review_request({**BASE, "previous": c["review"],
                                          "decisions": [{"item": i, "review": "accepted"} for i in ids]}))["review"]


def _build(review: dict, outputs: list[dict]) -> dict:
    res = W.run_build_many(W.build_request({**BASE, "review": review, "dry_run": True, "outputs": outputs}))
    return {**{x["output"]: x["answer"] for x in res["outputs"]},
            **{k: res[k] for k in ("data_products", "shared_customer", "document_links") if k in res}}


OUTS = [{"kind": k, "name": k[:3]} for k in ("gold_views", "semantic_model", "data_agent")]


def test_the_build_dry_run_the_notebook_and_the_model(api):
    res = _build(_review(), OUTS)
    dp = res["data_products"]
    assert dp["builds"] == ["gold.customer_360", "gold.q2c_won", "gold.q2c_ordered", "gold.q2c_invoiced", "gold.q2c_period"]
    assert dp["create"].startswith("Create builds them with the gold notebook")
    gv = res["gold_views"]
    assert gv["data_products"]["builds"] == dp["builds"] and gv["data_products"]["row_links"] == dp["row_links"]
    nb = gv["notebook"]["content"]
    assert "PRODUCT_STATEMENTS" in nb and "A data product across systems breaks a rule" in nb
    writes = nb.split("WRITES = ", 1)[1].split("\n", 1)[0]
    assert all(f'"{b.split(".", 1)[1]}"' in writes for b in dp["builds"])   # the guard checks them before anything is made
    sm = res["semantic_model"]
    xp = sm["summary"]["cross_products"]
    assert xp["tables"] == ["customer_360", "q2c_won", "q2c_ordered", "q2c_invoiced", "q2c_period"]
    names = [g["name"] for g in sm["summary"]["data_products"]]
    assert names[-2:] == ["Customer 360", "Quote to cash"]
    for t in xp["tables"]:
        tmdl = sm["parts"][f"definition/tables/{t}.tmdl"]
        assert "summarizeBy: sum" not in tmdl                            # only the measures sum
        for line in tmdl.splitlines():
            if line.startswith("\tmeasure "):
                assert "[source_table] = \"" in line                     # one system's table, never across systems
    rels = sm["parts"]["definition/relationships.tmdl"]
    blocks = [b for b in rels.split("relationship ")[1:] if "Krusgraph_DataProductAcrossSystems" in b]
    assert len(blocks) == 7 and not any("isActive: false" in b for b in blocks)   # two shared dimensions, no ambiguity
    assert "fromColumn: customer_360.customer_key\n\ttoColumn: dim_customer.customer_key" in rels
    assert "fromColumn: q2c_ordered.period\n\ttoColumn: q2c_period.period" in rels
    assert all(x["active"] for x in sm["summary"]["cross_products"]["relationships"])


def test_the_agent_is_told_what_not_to_add_and_what_a_row_link_is(api):
    res = _build(_review(), [{"kind": "gold_views", "name": "gol"}, {"kind": "data_agent", "name": "dat"}])
    text = res["data_agent"]["agent"]["instructions"]
    part = text.split("## Data products across systems", 1)[1]
    assert "### Never add across systems" in part and "Never SUM amount or documents over two source_system values" in part
    assert ("- Sales and open orders: Dynamics 365 salesorder, Salesforce Order, Infor M3 OOHEAD and Oracle E-Business "
            "Suite OE_ORDER_HEADERS_ALL are separate measures, never one total.") in part
    assert "Say \"this opportunity became this order\" (a row link) only for a document whose row_link column is filled" in part
    assert f"- Row link (this Salesforce order became this Infor M3 order): gold.{BRIDGE}" in part
    assert "- won -> ordered: same customer and period" in part
    no_links = _build(_review(documents=False), [{"kind": "gold_views", "name": "gol"}, {"kind": "data_agent", "name": "dat"}])
    p2 = no_links["data_agent"]["agent"]["instructions"].split("## Data products across systems", 1)[1]
    assert "Row link (" not in p2 and "- No row link: no accepted document link reaches a stage of the funnel." in p2


def test_without_an_accepted_customer_link_the_tools_build_nothing(api):
    res = _build(_review(customers=False), OUTS)
    assert res["data_products"] == {"built": [], "line": ("Data products across systems: nothing is built, because no "
                                                          "customer link is accepted. Each system stays apart.")}
    assert "data_products" not in res["gold_views"] and "cross_products" not in res["semantic_model"]["summary"]
    assert "## Data products across systems" not in res["data_agent"]["agent"]["instructions"]


# ------------------------------------------------------------------------------------------------ golden
def test_golden_answers_on_the_extended_demo(hit):
    from test_golden import check
    s, ex, con, matches, links, spec = hit
    check("xdp1_dry_run", P.dry_run(matches, links, s))
    check("xdp1_measures", P.measures(spec))
    check("xdp1_agent_text", {"text": P.agent_text(spec, {n: (m.get("counts") or {}) for n, m in
                                                           zip(DL.build_spec(DL.accepted(links))["tables"], DL.accepted(links))})})
    counts = {t: con.execute(f"SELECT COUNT(*) FROM gold.{t}").fetchone()[0] for t in spec["tables"]}
    sums = {r[0]: [r[1], r[2], None if r[3] is None else str(Decimal(str(round(r[3], 2))))]
            for r in con.execute("SELECT source_table, SUM(documents), SUM(open_documents), SUM(amount) FROM gold.customer_360 "
                                 "GROUP BY source_table ORDER BY source_table")}
    check("xdp1_demo_counts", {"rows": counts, "customer_360": sums, "demo": demo.counts(products=True)})
