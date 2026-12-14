"""Round SR4: SAP's business words and customizing (fabric_backend/sap_terms.py), rules D4, D5 and C1 to C6, on the
synthetic demo's business-rules extension. Every count matches the facit worked out in Python (sap_demo36.terms_planted):
the free items with an invoice are counted (C3), a code without a text is shown as its code (C1), no description exists
that does not stand in a landed text table (D4), and missing tables say "not counted" without an error. Plain names fire
nothing, and the drafts (semantic model, ontology, data dictionary, data contract) carry what is declared, marked so."""
from __future__ import annotations

import pytest

from fabric_backend import data_contract, dictionary, ontology, sap_demo36, sap_terms
from fabric_backend import semantic_model as sm
from fabric_backend.infer import plan

INFO = {"item_name": "lh", "item_kind": "Lakehouse", "schema": "sap", "sql_endpoint": "x", "sql_db": "y", "schemas_enabled": True}


@pytest.fixture(scope="module")
def demo():
    s, ex = sap_demo36.rules_sqlite()
    p = plan(s, declared=ex)
    return s, ex, p, p.sap_terms, sap_demo36.terms_planted()


def _client(r, kind, client="100"):
    return r["codes"][kind]["clients"][client]


def test_c1_c2_c5_c6_code_lists_are_the_facit(demo):
    _, _, _, r, facit = demo
    for kind in ("order_type", "item_category"):
        e, f = _client(r, kind), facit[kind]
        assert {x["code"]: x["rows"] for x in e["codes"] if x["rows"]} == f["rows"], kind
        assert {x["code"]: x["rows"] for x in e["not_in_customizing"]} == f["not_in_customizing"], kind
        assert e["without_text"] == f["without_text"] and e["unused"] == f["unused"], kind
        assert e["customer_own"] == f["customer_own"], kind
    assert r["codes"]["order_type"]["rule"] == "C1" and r["codes"]["item_category"]["rule"] == "C2"


def test_a_code_without_a_text_is_shown_as_its_code(demo):
    _, _, _, r, _ = demo
    zor = next(x for x in _client(r, "order_type")["codes"] if x["code"] == "ZOR")
    assert zor["text"] is None and zor["shown"] == "ZOR" and zor["customer_own"]
    ta = next(x for x in _client(r, "order_type")["codes"] if x["code"] == "TA")
    assert ta["shown"] == sap_demo36.TERMS_ORDER_TYPES["TA"][0]
    said = sap_terms.description(r, "sap_vbak", "AUART")
    assert "ZOR" in said and "TA Standard order" in said and "declared" in said


def test_c3_the_free_items_with_an_invoice_are_counted(demo):
    _, _, _, r, facit = demo
    c3 = next(x for x in r["rules"] if x["id"] == "C3-1")
    assert {"follow": c3["follow"], "do_not_follow": c3["do_not_follow"]} == facit["C3"]
    assert c3["item_categories"] == ["TANN"] and c3["items"] == c3["follow"] + c3["do_not_follow"]
    assert len(c3["examples"]) == facit["C3"]["do_not_follow"]


def test_c4_the_company_code_that_differs(demo):
    _, _, _, r, facit = demo
    o = r["organization"]
    assert [x["invoice"] for x in o["examples"]] == facit["C4"]["invoices_differ"] and o["differ"] == 1
    assert o["without_sales_organization"] == 0


def test_d4_coverage_and_the_text_missing_in_one_language(demo):
    _, _, _, r, facit = demo
    cv = r["coverage"]
    assert cv["fields"] == facit["D4"]["fields"] and cv["with_text"] == facit["D4"]["with_text"]
    assert cv["missing_in"] == {"D": facit["D4"]["missing_in_D"]}


def test_no_description_that_is_not_in_a_landed_text_table(demo):
    _, _, _, r, _ = demo
    t = sap_demo36.rules_tables()
    landed = {(el, lang): txt for el, lang, txt in t["DD04T"][2]}
    for table, cols in r["texts"].items():
        for col, x in cols.items():
            assert landed[(x["element"], "E")] == x["text"], (table, col)
    codes = {r_[2]: r_[3] for r_ in t["TVAKT"][2] if r_[1] == "E"} | {r_[2]: r_[3] for r_ in t["TVAPT"][2] if r_[1] == "E"}
    for kind in ("order_type", "item_category"):
        for x in _client(r, kind)["codes"]:
            assert x["shown"] == codes.get(x["code"], x["code"])


def test_d5_the_value_outside_the_domain(demo):
    _, _, _, r, facit = demo
    got = {f"{d['table'].removeprefix('sap_')}.{d['column']}": {x["value"]: x["rows"] for x in d["outside"]}
           for d in r["domains"] if d["outside"]}
    assert {k.upper(): v for k, v in got.items()} == facit["D5"]
    vbak = next(d for d in r["domains"] if d["table"] == "sap_vbak")
    assert vbak["outside_rows"] == 0 and vbak["declared"] == len(sap_demo36.TERMS_DOMAIN_VALUES)


def test_plain_names_do_not_fire():
    from fabric_backend.schema import Schema
    s = Schema.from_information_schema([("dbo", "orders", "order_id", "int", 1), ("dbo", "order_types", "code", "nvarchar", 1),
                                        ("dbo", "dd04t_copy", "ROLLNAME", "nvarchar", 1)], schema="dbo")
    assert not sap_terms.present(s)
    assert plan(s, declared=lambda sql: []).sap_terms is None
    s, ex = sap_demo36.sqlite()                                   # the plain SAP demo: no text or customizing tables
    p = plan(s, declared=ex)
    assert p.sap_terms is None
    model = sm.draft(p, INFO, tables=["sap_vbak"])["parts"]["definition/tables/sap_vbak.tmdl"]
    assert "SAP data element text" not in model


def test_missing_data_says_not_counted():
    t = sap_demo36.rules_tables()
    for name in ("TVAKT", "DD04T", "VBFA"):
        t.pop(name)
    s, ex = sap_demo36.rules_sqlite(data=t)
    r = plan(s, declared=ex).sap_terms
    why = {x["rule"]: x["why"] for x in r["not_counted"]}
    assert "DD04T has not landed" in why["D4"] and r["coverage"] is None and r["texts"] == {}
    assert "texts not read" in why["C1"] and "TVAKT has not landed" in why["C1"]
    assert all(x["shown"] == x["code"] for x in _client(r, "order_type")["codes"])     # every code shown as its code
    assert "process flow" in why["C3-1"] and r["rules"] == []
    t = sap_demo36.rules_tables()
    t.pop("TVAP")
    cols, kinds, rows = t["TVAKT"]
    t["TVAKT"] = (cols[:1] + cols[2:], kinds[:1] + kinds[2:], [x[:1] + x[2:] for x in rows])    # no SPRAS
    s, ex = sap_demo36.rules_sqlite(data=t)
    r = plan(s, declared=ex).sap_terms
    why = {x["rule"]: x["why"] for x in r["not_counted"]}
    assert "TVAP has not landed" in why["C2"] and "TVAP has not landed" in why["C3-1"]
    assert "SPRAS" in why["C1"] and "standard data dictionary; not checked in a system" in why["C1"]


def test_the_drafts_carry_what_is_declared(demo):
    s, _, p, r, _ = demo
    model = sm.draft(p, INFO, tables=["sap_vbak", "sap_vbap"])["parts"]["definition/tables/sap_vbak.tmdl"]
    assert "\t/// Order type (SAP data element text, DD04T; declared, not counted). Codes (declared): RE Return; TA Standard order; ZOR." in model
    ttl = ontology.ontology_ttl(p, "o", "sap", tables=["sap_vbak"])
    assert 'skos:altLabel "Order type"' in ttl and "declared, not counted" in ttl
    xml = ontology.ontology_rdfxml(p, "o", "sap", tables=["sap_vbak"])
    assert "Order type (SAP data element text" in xml
    md = dictionary.data_dictionary(p, "src", "sap", tables={"sap_vbak"})
    assert "| Order type (SAP data element text, DD04T; declared, not counted)" in md
    assert "## SAP texts, codes and customizing rules (declared, then counted)" in md and "C3-1: The rule is followed by 10" in md
    for name in sap_terms.STANDARD_DICTIONARY_NAMES:
        assert name in md


def test_the_contract_rules_are_counted_and_their_sql_gives_the_count(demo):
    _, ex, p, r, facit = demo
    c = data_contract.draft(p, None, counted_on="2026-12-11")
    rules = {q["name"]: q for o in c["schema"] for q in o.get("quality", []) if q["id"].startswith("sap")}
    c3 = rules["C3-1: " + sap_terms.C3_RULES["C3-1"]]
    assert c3["mustBe"] == 0 and {"property": "countedValue", "value": facit["C3"]["do_not_follow"]} in c3["customProperties"]
    assert {"property": "status", "value": "failed"} in rules["every sap_vbak.AUART is a code in sap_tvak"]["customProperties"]
    for x in r["contract"]:                                          # the Spark SQL also runs on SQLite, with the same count
        assert list(ex(x["sql"]))[0]["n"] == x["counted"], x["id"]


def test_the_digest_has_no_sql_and_the_summary_says_each_rule(demo):
    _, _, _, r, _ = demo
    d = sap_terms.digest(r)
    assert "SELECT" not in str(d) and d["texts"] == sum(len(v) for v in r["texts"].values())
    joined = "\n".join(r["summary"])
    for rule in ("D4:", "D5:", "C1 ", "C2 ", "C3-1:", "C4:", "(C5)", "(C6)"):
        assert rule in joined, rule
