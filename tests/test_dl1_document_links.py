"""DL1 (docs/XSYS1-DESIGN.md section 3.4): links between two systems' documents, rules D0 (declared) and D1 (a reference
field), counted on the rows and built only after a person accepts them, as a bridge table in gold.

What must hold, on synthetic rows (fabric_backend/multi_system_demo.py and small fixtures made here):
- detection: D0 reads a column that names another system and a document; D1 the standard reference fields the design
  names; nothing on a plan over one schema, nothing on a table that is not a document header;
- counting: one statement per candidate, counts only; the demo's numbers are the ones planted;
- the bar (document_links.HOLDS, MIN_DISTINCT): 95 % of the values and rows found once, 10 or more values, a number
  unique within its company; each edge on both sides;
- ambiguity: a reference that finds two orders is reported, never linked, and does not count towards the bar; one
  column that holds against two tables is offered for neither;
- the bridge: `gold.link_<a>_<b>`, keys and names only, each source document once, so no amount doubles;
- nothing is built without an accepted link, and Accept is refused where the counts do not allow it.

Salesforce, Infor M3, SAP, Microsoft Dynamics 365 and Oracle E-Business Suite are trademarks of their owners; Krusgraph
is independent.
"""
from __future__ import annotations

import base64
import json
import sqlite3
from decimal import Decimal

import pytest
from fixtures import multi_system as F

from fabric_backend import document_links as L
from fabric_backend import gold as G
from fabric_backend import multi_system_demo as demo
from fabric_backend import server as S
from fabric_backend import workload_api as W

BASE = {"workspace": F.WORKSPACE_ID, "source": F.LAKEHOUSE, "source_name": F.LAKEHOUSE, "schema": F.SCHEMA}
D1_ORDER = "dlink:sfdc.Order.OrderReferenceNumber>m3.OOHEAD.ORNO"
D0_OPP = "dlink:sfdc.Opportunity.M3_Order_No__c>m3.OOHEAD.ORNO"
CUOR = "dlink:m3.OOHEAD.CUOR>sfdc.Order.OrderNumber"


def _lite(sql: str) -> str:
    """The Spark SQL of the gold notebook, run on SQLite (as tests/test_mlc2_shared_customer.py does)."""
    sql = sql.replace("CREATE OR REPLACE TABLE", "CREATE TABLE").replace(" AS STRING)", " AS TEXT)")
    return sql.replace("REGEXP_REPLACE(", "LTRIM(").replace(", '^0+', '')", ", '0')")


@pytest.fixture(scope="module")
def counted():
    s, ex = demo.sqlite()
    return s, ex, L.count(s, ex)


def _by(result, cid):
    return next(c for c in result["candidates"] if c["id"] == cid)


def _world(sfdc_order_refs: list, m3_orders: list[tuple[str, str]], extra_sf: dict | None = None):
    """A small two-schema world: sfdc.Order with OrderReferenceNumber values, m3.OOHEAD with (CONO, ORNO) rows."""
    sf = {"Order": (["Id", "AccountId", "OrderNumber", "OrderReferenceNumber", "TotalAmount"], ["string"] * 4 + ["decimal(15,2)"],
                    [(f"8015g0000{i:09d}", "0015g0000aaaaaaaaa", f"{100 + i:08d}", r, Decimal("100.00"))
                     for i, r in enumerate(sfdc_order_refs, 1)])}
    sf.update(extra_sf or {})
    m3 = {"OOHEAD": (["CONO", "ORNO", "CUNO", "ORDT"], ["string"] * 4, [(co, no, "0000100100", "20260101") for co, no in m3_orders])}
    return demo.sqlite(data={"sfdc": sf, "m3": m3})


# ------------------------------------------------------------------------------------------------ detection
def test_the_document_headers_of_each_schema_are_recognised_by_table_and_key(counted):
    s, _, r = counted
    assert r["documents"] == {"d365": ["d365.salesorder"], "sfdc": ["sfdc.Opportunity", "sfdc.Order"], "m3": ["m3.OOHEAD"],
                              "ebs": ["ebs.OE_ORDER_HEADERS_ALL"]}
    m3 = L.documents(s)["m3"][0]
    assert (m3["key"], m3["number"], m3["company"], m3["concept"]) == (["CONO", "ORNO"], "ORNO", "CONO", "order")


def test_d0_and_d1_fire_on_the_demo_rows_with_their_rule_and_why(counted):
    _, _, r = counted
    got = [(c["id"], c["rule"]) for c in r["candidates"]]
    assert got == [(D0_OPP, "D0"), (D1_ORDER, "D1"), ("dlink:sfdc.Order.PoNumber>m3.OOHEAD.ORNO", "D1"),
                   ("dlink:sfdc.Order.OrderReferenceNumber>ebs.OE_ORDER_HEADERS_ALL.ORDER_NUMBER", "D1"),
                   ("dlink:sfdc.Order.PoNumber>ebs.OE_ORDER_HEADERS_ALL.ORDER_NUMBER", "D1"), (CUOR, "D1")]
    assert all(c["why"] and c["norm"] == "S1" for c in r["candidates"])
    per = sum(1 for c in r["candidates"] if c["to"]["company"] and c["counts"]["values_found"])
    assert per == 2 and r["queries"] == len(r["candidates"]) + per              # one each, XL2: one more per company
    assert all("SELECT (SELECT" not in L.count_sql(c) for c in r["candidates"])


def test_d0_names_a_system_and_a_document_and_an_id_is_compared_as_it_is():
    sf = {"Opportunity": (["Id", "AccountId", "Amount"], ["string", "string", "decimal(15,2)"], [("0065g0000aaaaaaaaa", "a", Decimal(1))])}
    sap = {"VBAK": (["MANDT", "VBELN", "KUNNR", "SF_Opportunity_Id", "SAP_Note"], ["string"] * 5, [("100", "0000004711", "1", "x", "y")])}
    s, _ = demo.sqlite(data={"sfdc": sf, "sap": sap})
    cs = L.candidates(s)
    assert [(c["id"], c["rule"], c["norm"]) for c in cs] == [("dlink:sap.VBAK.SF_Opportunity_Id>sfdc.Opportunity.Id", "D0", "ID")]
    sf2 = {"Order": (["Id", "OrderNumber", "SAP_Order__c", "SAP_Customer__c"], ["string"] * 4, [("8015g0000aaaaaaaaa", "1", "2", "3")])}
    s2, _ = demo.sqlite(data={"sfdc": sf2, "sap": sap})
    ids = {c["id"]: c["norm"] for c in L.candidates(s2)}
    assert ids["dlink:sfdc.Order.SAP_Order__c>sap.VBAK.VBELN"] == "S1"          # the design's example
    assert not [i for i in ids if "SAP_Customer__c" in i]                       # a customer is not a document (M0's work)


def test_no_candidate_on_one_schema_or_without_a_document_header_on_both_sides(counted):
    _, _, _ = counted
    one, _ = demo.sqlite(data={"sfdc": demo.tables()["sfdc"]})
    assert L.candidates(one) == []
    other = {"stuff": (["Id", "M3_Order_No__c"], ["string"] * 2, [("1", "2")])}      # not a document header
    s2, _ = demo.sqlite(data={"misc": other, "m3": {"OOHEAD": demo.tables()["m3"]["OOHEAD"]}})
    assert L.candidates(s2) == []


# ------------------------------------------------------------------------------------------------ counting
def test_the_demo_counts_are_the_planted_ones(counted):
    _, _, r = counted
    d1 = _by(r, D1_ORDER)["counts"]
    assert (d1["source_rows"], d1["source_filled"], d1["source_values"], d1["values_single"], d1["rows_single"]) == (18, 15, 15, 15, 15)
    assert d1["empty_rows"] == 3 and d1["offer"] == "accept" and d1["unique"] and d1["one_to_one"] == 15
    d0 = _by(r, D0_OPP)["counts"]
    assert (d0["source_values"], d0["values_single"], d0["offer"]) == (4, 4, "finding")      # all found, too few values
    assert d0["why_not"] == ["the column holds 4 distinct values: too few to show a link (10 needed)"]
    cu = _by(r, CUOR)["counts"]
    assert (cu["values_single"], cu["source_values"], cu["offer"]) == (15, 42, "finding")    # mostly customers' PO numbers
    assert _by(r, "dlink:sfdc.Order.OrderReferenceNumber>ebs.OE_ORDER_HEADERS_ALL.ORDER_NUMBER")["counts"]["values_found"] == 0


def test_the_card_and_the_answer_hold_counts_never_a_value(counted):
    _, _, r = counted
    text = json.dumps([L.card(c) for c in r["candidates"]]) + json.dumps(L.answer(r, True))
    for value in ("1000001", "00000101", "8015g0000", "PO-0", "Alpha"):
        assert value not in text
    assert L.card(_by(r, D1_ORDER))["bridge"] == "link_sfdc_order_m3_order"
    assert L.summary(r)["line"] == "Between documents: 1 link to accept, 5 findings."


def test_a_statement_that_fails_leaves_its_candidate_not_counted_and_the_limit_is_said(counted):
    s, ex, _ = counted

    def broken(sql):
        raise RuntimeError("boom")
    r = L.count(s, broken)
    assert r["queries"] == 0 and all(c["not_counted"] == "boom" for c in r["candidates"])
    r2 = L.count(s, ex, limit=2)
    assert r2["queries"] == 4 and "not counted in this check" in r2["candidates"][2]["not_counted"]   # 2 + 2 per company
    assert L.card(r2["candidates"][2])["offer"] == "not_counted"


# ------------------------------------------------------------------------------------------------ the bar
def _k(**kw) -> dict:
    base = {f: 0 for f in L.FIELDS}
    base.update(kw)
    return base


@pytest.mark.parametrize("values,single,offer", [(10, 10, "accept"), (9, 9, "finding"), (20, 19, "accept"), (20, 18, "finding"),
                                                 (40, 38, "accept"), (40, 37, "finding")])
def test_the_bar_on_both_sides_of_each_edge(values, single, offer):
    k = L.judge(_k(source_rows=values, source_filled=values, source_values=values, values_found=single, values_single=single,
                   rows_found=single, rows_single=single, target_rows=100, target_numbers=100, one_to_one=single))
    assert k["offer"] == offer, k["why_not"]
    assert L.HOLDS == 0.95 and L.MIN_DISTINCT == 10                                # the design's bar, named once


def test_the_rows_must_hold_too_and_a_number_twice_in_one_company_is_not_offered():
    rows = L.judge(_k(source_rows=100, source_filled=100, source_values=20, values_found=20, values_single=20, rows_found=90,
                      rows_single=90, target_rows=20, target_numbers=20, one_to_one=90))
    assert rows["offer"] == "finding" and rows["why_not"] == ["90 % of the rows find exactly one document (95 % needed)"]
    dup = L.judge(_k(source_rows=20, source_filled=20, source_values=20, values_found=20, values_single=20, rows_found=20,
                     rows_single=20, target_rows=21, target_numbers=20, target_duplicated=1, one_to_one=20))
    assert dup["offer"] == "finding" and "1 target number is on more than one row within one company" in dup["why_not"]
    none = L.judge(_k(source_rows=5))
    assert none["offer"] == "finding" and none["why_not"] == ["the column holds no value"]


def test_the_same_number_in_two_companies_is_ambiguous_reported_and_never_linked():
    refs = [f"{1000000 + i}" for i in range(1, 21)]
    orders = [("100", r) for r in refs] + [("200", refs[0])]                    # 1000001 in company 100 and in 200
    s, ex = _world(refs, orders)
    r = L.count(s, ex)
    c = _by(r, "dlink:sfdc.Order.OrderReferenceNumber>m3.OOHEAD.ORNO")
    k = c["counts"]
    assert (k["values_found"], k["values_single"], k["ambiguous_values"], k["ambiguous_rows"]) == (20, 19, 1, 1)
    assert k["target_duplicated"] == 0 and k["one_to_many"] == 2               # unique within each company
    assert k["offer"] == "accept" and k["share_values"] == 0.95                 # 19 of 20: exactly on the bar
    assert any("more than one document: ambiguous, never linked" in w for w in L.card(c)["warnings"])
    pairs = ex(L.pairs_sql(c))
    assert len(pairs) == 19 and all(p["na"] == 1 for p in pairs)                # the ambiguous order is not linked
    # one more ambiguous value: 18 of 20 found once, below the bar
    s2, ex2 = _world(refs, orders + [("200", refs[1])])
    k2 = _by(L.count(s2, ex2), "dlink:sfdc.Order.OrderReferenceNumber>m3.OOHEAD.ORNO")["counts"]
    assert k2["values_single"] == 18 and k2["offer"] == "finding"


def test_one_column_that_holds_against_two_tables_is_offered_for_neither():
    refs = [f"{1000000 + i}" for i in range(1, 13)]
    sf = {"Order": (["Id", "OrderNumber", "OrderReferenceNumber"], ["string"] * 3,
                    [(f"8015g0000{i:09d}", f"{i:08d}", r) for i, r in enumerate(refs, 1)])}
    m3 = {"OOHEAD": (["CONO", "ORNO", "CUNO"], ["string"] * 3, [("100", r, "1") for r in refs])}
    sap = {"VBAK": (["MANDT", "VBELN", "KUNNR"], ["string"] * 3, [("100", "000" + r, "1") for r in refs])}
    s, ex = demo.sqlite(data={"sfdc": sf, "m3": m3, "sap": sap})
    r = L.count(s, ex)
    held = [c for c in r["candidates"] if c["from"]["column"] == "OrderReferenceNumber"]
    assert len(held) == 2 and all(c["counts"]["offer"] == "finding" for c in held)
    assert all("two documents answer" in c["counts"]["why_not"][-1] for c in held)


# ------------------------------------------------------------------------------------------------ the bridge
def _accepted_demo(counted):
    _, _, r = counted
    items = L.merge([L.card(c) for c in r["candidates"]], None)
    return L.accepted(L.decide(items, [{"item": D1_ORDER, "review": "accepted", "reason": "the integration writes it"}]))


def test_the_bridge_holds_keys_and_names_only_and_is_named_after_the_documents(counted):
    acc = _accepted_demo(counted)
    spec = L.build_spec(acc)
    assert spec["tables"] == ["link_sfdc_order_m3_order"]                       # Order and order: the schemas name it
    cols = spec["columns"]["link_sfdc_order_m3_order"]
    assert cols == ["from_system", "from_table", "from_Id", "from_key", "to_system", "to_table", "to_CONO", "to_ORNO", "to_key",
                    "link_rule", "matched_on"]
    assert not [c for c in cols if any(w in c.lower() for w in ("amount", "total", "price", "qty", "quantity", "lnam"))]
    opp = {**acc[0], "id": "dlink:x", "from": {**acc[0]["from"], "concept": "opportunity"}}
    assert L.bridge_name(opp) == "link_opportunity_order"                       # the design's name
    other = {**opp, "id": "dlink:y", "to": {**opp["to"], "schema": "sap"}}
    assert L.bridge_names([opp, other]) == {"dlink:x": "link_sfdc_opportunity_m3_order", "dlink:y": "link_sfdc_opportunity_sap_order"}
    assert spec["model"]["in_model"] == "on_gold" and spec["model"]["fact_to_fact"] == [] and spec["model"]["measures"] == []


def test_the_bridge_built_on_the_rows_has_each_source_document_once_so_no_amount_doubles(counted):
    _, ex, _ = counted
    acc = _accepted_demo(counted)
    con = ex.connection
    con.execute("ATTACH DATABASE ':memory:' AS gold")
    for _, sql in L.build_spec(acc)["statements"]:
        con.execute(_lite(sql))
    rows = con.execute("SELECT from_key, to_key FROM gold.link_sfdc_order_m3_order").fetchall()
    assert len(rows) == 15 and len({a for a, _ in rows}) == 15                 # one row per linked Salesforce order
    for label, sql in L.checks(acc):
        assert con.execute(_lite(sql)).fetchone()[0] == 0, label
    own = con.execute("SELECT SUM(TotalAmount) FROM sfdc.[Order] WHERE OrderReferenceNumber IS NOT NULL").fetchone()[0]
    via = con.execute("SELECT SUM(o.TotalAmount) FROM gold.link_sfdc_order_m3_order AS l JOIN sfdc.[Order] AS o ON o.Id = l.from_Id "
                      "JOIN m3.OOHEAD AS h ON h.CONO = l.to_CONO AND h.ORNO = l.to_ORNO").fetchone()[0]
    assert round(via, 2) == round(own, 2)                                       # summed across the link once
    lines = con.execute("SELECT SUM(LNAM) FROM m3.OOLINE AS x JOIN gold.link_sfdc_order_m3_order AS l "
                        "ON l.to_CONO = x.CONO AND l.to_ORNO = x.ORNO").fetchone()[0]
    assert round(lines, 2) == round(own, 2)                                     # the demo's amounts agree per pair


def test_two_orders_on_one_erp_order_are_many_to_one_and_still_once_each():
    refs = [f"{1000000 + i}" for i in range(1, 12)] + ["1000001"]               # the 12th order refers to the first again
    s, ex = _world(refs, [("100", r) for r in refs[:11]])
    r = L.count(s, ex)
    c = _by(r, "dlink:sfdc.Order.OrderReferenceNumber>m3.OOHEAD.ORNO")
    k = c["counts"]
    assert (k["many_to_one"], k["one_to_one"], k["offer"]) == (2, 10, "accept")
    assert any("the bridge keeps each source document once" in w for w in k["warnings"])
    acc = L.accepted(L.decide(L.merge([L.card(c)], None), [{"item": c["id"], "review": "accepted"}]))
    con = ex.connection
    con.execute("ATTACH DATABASE ':memory:' AS gold")
    con.execute(_lite(L.build_spec(acc)["statements"][0][1]))
    n, keys = con.execute("SELECT COUNT(*), COUNT(DISTINCT from_key) FROM gold.link_sfdc_order_m3_order").fetchone()
    assert n == keys == 12


def test_a_broken_bridge_fails_the_check():
    acc = [{"id": "dlink:a", "rule": "D1", "review": "accepted", "offer": "accept",
            "from": {"schema": "sfdc", "table": "sfdc.Order", "concept": "order", "key": ["Id"], "column": "OrderReferenceNumber"},
            "to": {"schema": "m3", "table": "m3.OOHEAD", "concept": "order", "key": ["CONO", "ORNO"], "column": "ORNO"}}]
    con = sqlite3.connect(":memory:")
    con.execute("ATTACH DATABASE ':memory:' AS gold")
    con.execute("ATTACH DATABASE ':memory:' AS sfdc")
    con.execute("CREATE TABLE sfdc.[Order] (Id)")
    con.execute("INSERT INTO sfdc.[Order] VALUES ('1')")
    con.execute("CREATE TABLE gold.link_sfdc_order_m3_order (from_key, to_key)")
    con.executemany("INSERT INTO gold.link_sfdc_order_m3_order VALUES (?, ?)", [("1", "a"), ("1", "b")])
    got = {label: con.execute(_lite(sql)).fetchone()[0] for label, sql in L.checks(acc)}
    assert all(got.values()), got                                               # a source twice, more rows than the source


# ------------------------------------------------------------------------------------------------ decisions
def test_nothing_is_accepted_by_a_rule_and_accept_is_refused_where_it_does_not_hold(counted):
    _, _, r = counted
    items = L.merge([L.card(c) for c in r["candidates"]], None)
    assert all(m["review"] == "proposed" for m in items) and L.accepted(items) == []
    for bad in (D0_OPP, CUOR):
        with pytest.raises(L.DocumentLinkDecisionError, match="cannot be accepted"):
            L.decide(items, [{"item": bad, "review": "accepted"}])
    with pytest.raises(L.DocumentLinkDecisionError, match="not a document link"):
        L.decide(items, [{"item": "dlink:nope", "review": "accepted"}])
    assert L.dry_run(items)["built"] == [] and L.dry_run(items)["line"] == ("No document link is accepted: no bridge is built "
                                                                             "(1 can be accepted in Decide).")
    assert L.dry_run(None) is None
    with pytest.raises(ValueError):
        L.build_spec([])
    # an accepted link the rows no longer hold goes back to proposed, said
    done = L.decide(items, [{"item": D1_ORDER, "review": "accepted"}])
    fresh = [{**m, "offer": "finding"} if m["id"] == D1_ORDER else m for m in items]
    again = {m["id"]: m for m in L.merge(fresh, done)}
    assert again[D1_ORDER]["review"] == "proposed" and "no longer hold" in again[D1_ORDER]["reason"]


# ------------------------------------------------------------------------------------------------ the workload and the tools
@pytest.fixture
def fixture_api(monkeypatch):
    monkeypatch.setattr(W, "token_scopes", lambda: None)
    F.install(monkeypatch)
    yield
    assert F.WRITES == []


def _checked() -> dict:
    rv = W.run_review(W.review_request(BASE))
    assert "document_links" not in rv["review"]                                # the review alone counts nothing
    return W.run_check(W.check_request({**BASE, "review": rv["review"], "max_items": 200}))


def test_check_counts_the_document_links_and_decide_accepts_only_what_holds(fixture_api):
    c = _checked()
    dl = c["document_links"]
    assert dl["summary"]["line"] == "Between documents: 1 link to accept, 5 findings." and dl["accept"] == [D1_ORDER]
    assert dl["accepted"] == [] and c["review"]["document_links"] == dl["items"]
    with pytest.raises(W.BadRequest, match="cannot be accepted"):
        W.run_review(W.review_request({**BASE, "previous": c["review"], "decisions": [{"item": D0_OPP, "review": "accepted"}]}))
    rv = W.run_review(W.review_request({**BASE, "previous": c["review"], "decisions": [{"item": D1_ORDER, "review": "accepted"}]}))
    assert rv["document_links"]["accepted"] == [D1_ORDER]
    again = W.run_check(W.check_request({**BASE, "review": rv["review"], "max_items": 200}))
    assert again["document_links"]["accepted"] == [D1_ORDER]                   # carried while the rows hold it


def test_a_tap_before_any_check_is_refused(fixture_api):
    rv = W.run_review(W.review_request(BASE))
    with pytest.raises(W.BadRequest, match="Check against the rows first"):
        W.run_review(W.review_request({**BASE, "previous": rv["review"], "decisions": [{"item": D1_ORDER, "review": "accepted"}]}))


def test_the_dry_run_and_create_build_a_bridge_only_after_accept(fixture_api, monkeypatch):
    outs = [{"kind": "gold_views", "name": "dl1_gold"}, {"kind": "semantic_model", "name": "dl1_model"}]
    c = _checked()
    before = W.run_build_many(W.build_request({**BASE, "review": c["review"], "outputs": outs, "dry_run": True}))
    assert before["document_links"]["built"] == []
    assert "document_links" not in next(o["answer"] for o in before["outputs"] if o["output"] == "gold_views")
    rv = W.run_review(W.review_request({**BASE, "previous": c["review"], "decisions": [{"item": D1_ORDER, "review": "accepted"}]}))
    after = W.run_build_many(W.build_request({**BASE, "review": rv["review"], "outputs": outs, "dry_run": True}))
    assert after["document_links"]["builds"] == ["gold.link_sfdc_order_m3_order"]
    g = next(o["answer"] for o in after["outputs"] if o["output"] == "gold_views")
    assert g["document_links"]["builds"] == ["gold.link_sfdc_order_m3_order"]
    m = next(o["answer"] for o in after["outputs"] if o["output"] == "semantic_model")
    assert m["document_links"]["bridges"] == ["link_sfdc_order_m3_order"]      # DL2: in the model, no measure
    assert m["document_links"]["measures"] == []
    plain = next(o["answer"] for o in before["outputs"] if o["output"] == "semantic_model")
    assert "link_sfdc_order_m3_order" not in json.dumps(plain)                 # not before Accept
    assert S.DOCUMENT_LINKS.get() is None                                       # reset after the build
    # Create: the gold notebook builds exactly the dry run's bridge, after the guard named it
    import importlib
    deploy = importlib.import_module("fabric_backend.deploy")
    sent: dict[str, str] = {}

    def create(route, typ, body, ws, **kw):
        if route == "notebooks":
            part = next(p["payload"] for p in body["definition"]["parts"] if p["path"] == "notebook-content.py")
            sent[body["displayName"]] = base64.b64decode(part).decode()
        return {"status": "Succeeded", "id": f"dddddddd-0000-0000-0000-{len(sent) + 100:012d}"}
    monkeypatch.setattr(deploy, "create_item_with_definition", create)
    monkeypatch.setattr(W, "mark_items", lambda *a, **k: 0)
    W.run_build_many(W.build_request({**BASE, "review": rv["review"], "outputs": outs[:1], "dry_run": False}))
    nb = next(v for v in sent.values() if "GOLD_SCHEMA = " in v)
    assert "LINK_STATEMENTS = " in nb and "A document link breaks a rule" in nb
    writes = nb.split("WRITES = ", 1)[1].split("\n", 1)[0]
    assert '"link_sfdc_order_m3_order"' in writes
    from fabric_backend.notebook import parse
    code = "\n".join(t for k, t in parse(nb) if k == "code")
    start = code.index("LINK_STATEMENTS = ")
    built = eval(code[start + len("LINK_STATEMENTS = "):code.index("\nLINK_CHECKS = ")])    # a Python literal
    assert [[n, x.replace("`{GOLD_SCHEMA}`.", "`gold`.")] for n, x in built] == \
        [[n, x] for n, x in after["document_links"]["gold_sql"].items()]       # exactly the dry run's SQL


def test_the_link_cells_run_the_statements_in_the_notebooks_gold_schema():
    cells = G.link_cells({"gold_schema": "gold", "document_links": {"links": ["dlink:a"], "tables": ["link_a_b"],
                                                                      "statements": [["link_a_b", "CREATE OR REPLACE TABLE `gold`.`link_a_b` AS SELECT 1"]],
                                                                      "checks": [], "model": {"line": L.MODEL_NOTE}}})
    assert cells[1][1].startswith("LINK_STATEMENTS = ") and "`{GOLD_SCHEMA}`.`link_a_b`" in cells[1][1]


def test_plan_backend_lists_and_validate_plan_counts_the_document_links(fixture_api):
    p = json.loads(S.plan_backend(workspace=F.WORKSPACE, source=F.LAKEHOUSE, schema=F.SCHEMA, detail="summary"))
    dl = p["document_links"]
    assert [c["id"] for c in dl["candidates"]][:2] == [D0_OPP, D1_ORDER] and "offer" not in dl["candidates"][0]
    assert "validate_plan" in dl["hint"]
    v = json.loads(S.validate_plan(workspace=F.WORKSPACE, source=F.LAKEHOUSE, schema=F.SCHEMA, max_items=200))
    got = {c["id"]: c for c in v["document_links"]["candidates"]}
    assert got[D1_ORDER]["offer"] == "accept" and got[D1_ORDER]["bridge"] == "link_sfdc_order_m3_order"
    assert got[D0_OPP]["offer"] == "finding" and "never a relationship of the plan" in v["document_links"]["hint"]
    rels = json.dumps(v.get("relationships", []))
    assert "OrderReferenceNumber" not in rels                                  # never a relationship by a rule
    one = json.loads(S.plan_backend(workspace=F.WORKSPACE, source=F.LAKEHOUSE, schema="sfdc", detail="summary"))
    assert "document_links" not in one


def test_the_demo_planting_is_said_in_the_generator_and_draws_nothing_random():
    g = demo.GENERATOR
    head = g.split("DL1: document links", 1)[1]
    assert "pick(" not in head and "r()" not in head and "money(" not in head
    t = demo.tables()
    assert t["sfdc"]["Order"][0][:5] == ["Id", "AccountId", "OpportunityId", "OrderNumber", "OrderReferenceNumber"]
    assert t["m3"]["OOHEAD"][0] == ["CONO", "ORNO", "CUNO", "ORDT", "CUOR"]
