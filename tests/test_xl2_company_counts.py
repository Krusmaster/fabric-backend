"""XL2 (docs/XSYS1-DESIGN.md section 3.4): document-link candidates into an ERP document with a company or client column
(M3 OOHEAD.CONO, SAP VBAK.MANDT, E-Business Suite ORG_ID) are counted per company as well as in total.

What must hold, on synthetic rows only (company codes and numbers invented here):
- one more statement per such candidate, one row per company, counts only;
- a company with document_links.MIN_DISTINCT (10) or more values found there and a share below HOLDS (95 %) takes
  Accept away even when the total holds (COMPANY_RULE "total_and_each", the default this round chose, a decision for
  the owner); a company with fewer values is listed and does not decide; each edge on both sides;
- the company lines name a company by rank ("CONO company 2"), never by its code, and never hold a row value;
- the lines reach validate_plan, Check and the review file; a statement that fails takes Accept away, said.

Salesforce, Infor M3 and SAP are trademarks of their owners; Krusgraph is independent.
"""
from __future__ import annotations

import json
from decimal import Decimal

import pytest
from fixtures import multi_system as F

from fabric_backend import document_links as L
from fabric_backend import multi_system_demo as demo
from fabric_backend import server as S
from fabric_backend import workload_api as W
from fabric_backend.dialects import TSQL

M3_LINK = "dlink:sfdc.Order.OrderReferenceNumber>m3.OOHEAD.ORNO"
SAP_LINK = "dlink:sfdc.Order.OrderReferenceNumber>sap.VBAK.VBELN"
BASE = {"workspace": F.WORKSPACE_ID, "source": F.LAKEHOUSE, "source_name": F.LAKEHOUSE, "schema": F.SCHEMA}


def _sf(refs: list[str]) -> dict:
    return {"Order": (["Id", "AccountId", "OrderNumber", "OrderReferenceNumber", "TotalAmount"], ["string"] * 4 + ["decimal(15,2)"],
                      [(f"8015g0000{i:09d}", "0015g0000aaaaaaaaa", f"{100 + i:08d}", r, Decimal("100.00"))
                       for i, r in enumerate(refs, 1)])}


def _m3(refs: list[str], orders: list[tuple[str, str]]):
    m3 = {"OOHEAD": (["CONO", "ORNO", "CUNO", "ORDT"], ["string"] * 4, [(co, no, "0000100100", "20260101") for co, no in orders])}
    return demo.sqlite(data={"sfdc": _sf(refs), "m3": m3})


def _refs(start: int, n: int) -> list[str]:
    return [f"{7000000 + i}" for i in range(start, start + n)]


def _world(big: int, small_unique: int, small_shared: int):
    """Company XQ1 holds `big` numbers; company ZZ9 holds `small_unique` numbers of its own and `small_shared` that XQ1
    holds too (the same number in two companies: ambiguous). Salesforce points at every one of them."""
    a, b = _refs(1, big), _refs(big + 1, small_unique)
    orders = [("XQ1", r) for r in a] + [("ZZ9", r) for r in b] + [("ZZ9", r) for r in a[:small_shared]]
    return _m3(a + b, orders)


def _link(s, ex, cid=M3_LINK):
    r = L.count(s, ex)
    return r, next(c for c in r["candidates"] if c["id"] == cid)


def test_a_company_below_the_bar_takes_accept_away_although_the_total_holds():
    s, ex = _world(200, 8, 2)                                      # ZZ9: 10 values found there, 8 found once
    r, c = _link(s, ex)
    k = c["counts"]
    assert (k["source_values"], k["values_single"]) == (208, 206) and k["share_values"] >= L.HOLDS     # the total holds
    per = k["companies"]
    assert per["count"] == 2 and per["judged"] == 2 and per["below"] == ["CONO company 2"]
    first, second = per["companies"]
    assert (first["values_found"], first["values_single"], first["holds"]) == (200, 198, True)
    assert (second["values_found"], second["values_single"], second["share_values"], second["holds"]) == (10, 8, 0.8, False)
    assert k["offer"] == "finding" and k["linked"] == 0
    assert k["why_not"] == ["1 company of CONO with 10 or more values is below 95 % (CONO company 2) although the total holds"]
    assert len(r["candidates"]) == 1 and r["queries"] == 2         # the candidate, and one statement per company


@pytest.mark.parametrize("unique,shared,offer", [(19, 1, "accept"), (18, 2, "finding"),     # 19 of 20 (95 %), 18 of 20
                                                 (38, 2, "accept"), (37, 3, "finding")])    # 38 of 40, 37 of 40
def test_the_company_bar_on_both_sides_of_the_share(unique, shared, offer):
    s, ex = _world(400, unique, shared)
    _, c = _link(s, ex)
    k = c["counts"]
    assert k["companies"]["companies"][1]["values_found"] == unique + shared
    assert k["offer"] == offer, k["why_not"]


@pytest.mark.parametrize("unique,shared,judged,offer", [(4, 5, False, "accept"),    # 9 values there: listed, not judged
                                                       (5, 5, True, "finding")])   # 10 values there: judged, 50 %
def test_a_company_with_fewer_than_ten_values_is_listed_and_does_not_decide(unique, shared, judged, offer):
    s, ex = _world(400, unique, shared)
    _, c = _link(s, ex)
    k = c["counts"]
    small = k["companies"]["companies"][1]
    assert small["values_found"] == unique + shared and small["judged"] is judged
    assert k["share_values"] >= L.HOLDS and k["offer"] == offer, k["why_not"]
    lines = L.card(c)["companies"]["lines"]
    assert ("too few values to judge alone (10 needed)" in lines[1]) is not judged


def test_one_company_is_counted_like_the_total():
    refs = _refs(1, 20)
    s, ex = _m3(refs, [("XQ1", r) for r in refs])
    _, c = _link(s, ex)
    per = c["counts"]["companies"]
    assert per["count"] == 1 and per["below"] == [] and c["counts"]["offer"] == "accept"
    assert L.card(c)["companies"]["lines"] == ["CONO company 1: 20 of 20 values found there find exactly one document "
                                               "(100 %), 20 of 20 rows (100 %); 20 numbers; holds."]


def test_the_lines_name_a_company_by_rank_never_by_its_code_or_a_value():
    s, ex = _world(200, 8, 2)
    r, c = _link(s, ex)
    text = json.dumps(L.card(c)) + json.dumps(L.answer(r, True))
    for value in ("XQ1", "ZZ9", "7000001", "8015g0000"):
        assert value not in text
    ans = next(x for x in L.answer(r, True)["candidates"] if x["id"] == M3_LINK)
    assert ans["companies"]["below"] == ["CONO company 2"] and len(ans["companies"]["lines"]) == 2
    assert any(e.startswith("CONO company 2:") and "below the bar (95 % needed)" in e for e in ans["evidence"])


def test_sap_counts_per_client_too():
    refs = _refs(1, 30)
    sap = {"VBAK": (["MANDT", "VBELN", "KUNNR"], ["string"] * 3,
                    [("Q01", "000" + r, "1") for r in refs[:20]] + [("Q02", "000" + r, "1") for r in refs[20:]]
                    + [("Q02", "000" + r, "1") for r in refs[:1]])}
    s, ex = demo.sqlite(data={"sfdc": _sf(refs), "sap": sap})
    _, c = _link(s, ex, SAP_LINK)
    per = c["counts"]["companies"]
    assert per["column"] == "MANDT" and [x["values_found"] for x in per["companies"]] == [20, 11]
    assert per["below"] == ["MANDT company 2"] and c["counts"]["offer"] == "finding"      # 19 of 20 holds, 10 of 11 not


def test_many_companies_are_summed_after_twenty_lines_and_all_are_judged():
    refs = _refs(1, 250)
    orders = [(f"C{i // 10:02d}", r) for i, r in enumerate(refs)]                       # 25 companies of 10 numbers
    s, ex = _m3(refs, orders)
    _, c = _link(s, ex)
    cd = L.card(c)["companies"]
    assert cd["count"] == 25 and len(cd["companies"]) == L.MAX_COMPANIES and len(cd["lines"]) == L.MAX_COMPANIES + 1
    assert cd["lines"][-1] == "5 more companies: 50 values found there, 0 below the bar."
    assert c["counts"]["offer"] == "accept"


def test_a_per_company_statement_that_fails_takes_accept_away_and_says_so():
    refs = _refs(1, 20)
    s, ex = _m3(refs, [("XQ1", r) for r in refs])

    def flaky(sql):
        if "\nrr AS (" in sql:
            raise RuntimeError("no such function")
        return ex(sql)
    _, c = _link(s, flaky)
    k = c["counts"]
    assert k["offer"] == "finding" and k["why_not"] == ["the counts per CONO could not be read"]
    assert L.card(c)["companies"]["lines"] == ["Per CONO: not counted (no such function)."]
    with pytest.raises(L.DocumentLinkDecisionError):
        L.decide(L.merge([L.card(c)], None), [{"item": M3_LINK, "review": "accepted"}])


def test_the_statement_reads_in_t_sql_and_the_target_without_a_company_has_no_lines():
    s, ex = _world(30, 0, 0)
    r, c = _link(s, ex)
    sql = L.company_sql(c, TSQL)
    assert sql.startswith("WITH ") and "GROUP BY co" in sql and "COUNT_BIG" in sql
    s2, ex2 = demo.sqlite()
    cuor = next(x for x in L.count(s2, ex2)["candidates"] if x["id"] == "dlink:m3.OOHEAD.CUOR>sfdc.Order.OrderNumber")
    assert "companies" not in cuor["counts"] and "companies" not in L.card(cuor)    # Salesforce's Order has no company


# ------------------------------------------------------------------------------------------------ the tools
@pytest.fixture
def fixture_api(monkeypatch):
    monkeypatch.setattr(W, "token_scopes", lambda: None)
    F.install(monkeypatch)
    yield
    assert F.WRITES == []


def test_check_the_review_file_and_validate_plan_carry_the_company_lines(fixture_api):
    rv = W.run_review(W.review_request(BASE))
    c = W.run_check(W.check_request({**BASE, "review": rv["review"], "max_items": 200}))
    item = next(m for m in c["document_links"]["items"] if m["id"] == M3_LINK)
    assert item["offer"] == "accept" and item["companies"]["column"] == "CONO" and item["companies"]["below"] == []
    assert item["companies"]["lines"][0].startswith("CONO company 1: 15 of 15 values")
    filed = next(m for m in c["review"]["document_links"] if m["id"] == M3_LINK)
    assert filed["companies"] == item["companies"]
    v = json.loads(S.validate_plan(workspace=F.WORKSPACE, source=F.LAKEHOUSE, schema=F.SCHEMA, max_items=200))
    got = next(x for x in v["document_links"]["candidates"] if x["id"] == M3_LINK)
    assert got["companies"]["lines"] == item["companies"]["lines"]


# ------------------------------------------------------------------------------------------------ the two checks of XL2
def test_the_demo_plan_reads_salesforce_order_and_its_lines_from_the_pack():
    """The Salesforce pack (PK1) already describes Order and OrderItem from the Object Reference; the demo plan applies
    Order.AccountId and Order.OpportunityId by the pack, and the pack's own manifest regenerates unchanged."""
    from fabric_backend import infer, pack_manifest, sap_pack
    schema, _ = demo.sqlite()
    got = {(r.source, tuple(r.source_cols), r.target): r.rule for r in infer.plan(schema).relationships if r.source == "sfdc.Order"}
    assert got == {("sfdc.Order", ("AccountId",), "sfdc.Account"): sap_pack.RULE,
                   ("sfdc.Order", ("OpportunityId",), "sfdc.Opportunity"): sap_pack.RULE}
    rels = {(r["source"], r["source_cols"][0], r["target"]) for r in sap_pack.load("salesforce")["relationships"]}
    for want in (("ORDER", "ACCOUNT_ID", "ACCOUNT"), ("ORDER", "OPPORTUNITY_ID", "OPPORTUNITY"), ("ORDERITEM", "ORDER_ID", "ORDER"),
                 ("ORDERITEM", "PRODUCT2_ID", "PRODUCT2"), ("ORDERITEM", "PRICEBOOK_ENTRY_ID", "PRICEBOOKENTRY")):
        assert want in rels
    assert pack_manifest.regenerate("salesforce", pack_manifest.load("salesforce")) == pack_manifest.load("salesforce")


def test_no_dataverse_field_is_read_as_d1_and_the_page_read_is_cited():
    from pathlib import Path
    assert not [r for r in L.REFERENCE_FIELDS if r["system"] == "dataverse"]
    src = Path(L.__file__).read_text(encoding="utf-8")
    for page in ("salesorder", "quote", "invoice", "opportunity"):
        assert f"https://learn.microsoft.com/en-us/dynamics365/developer/reference/entities/{page}\n" in src
    assert "read 21 December 2026 on Microsoft Learn" in src
