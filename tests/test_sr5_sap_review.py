"""Round SR5: the SAP findings as decisions in the review file (fabric_backend/sap_review.py) and declared rules as a
file (fabric_backend/declared_rules.py, rules P1 and up), on the synthetic demo's business-rules extension.

Part 1: every finding is one sentence in plain words with its number and two choices, starts as proposed, and a
person's choice is kept in the review file and carried to the next; a rejected one leaves the data contract's rules.
Part 2: a rule from a file is counted and goes into the contract; what cannot be counted says why; a KPI becomes a
measure only after its check; a term is a description marked as declared. The format is provisional (version 0)."""
from __future__ import annotations

import json

import pytest

from fabric_backend import data_contract, declared_rules, dictionary, evidence, review, sap_demo36, sap_flow, sap_review
from fabric_backend import semantic_model as sm
from fabric_backend.infer import plan

INFO = {"item_name": "lh", "item_kind": "Lakehouse", "schema": "sap", "sql_endpoint": "x", "sql_db": "y", "schemas_enabled": True}
SOURCE = {"platform": "local", "schema": "sap"}
FILE = {
    "format": declared_rules.FORMAT, "version": 0, "written_by": "SAP team",
    "terms": [{"table": "VBAP", "column": "KWMENG", "text": "Ordered quantity in sales units", "language": "E"},
              {"table": "VBAK", "column": "NOT_THERE", "text": "Nothing"}],
    "kpis": [{"id": "K1", "name": "Order value", "table": "VBAK", "column": "NETWR", "aggregate": "sum"},
             {"id": "K2", "name": "Order value over items", "table": "VBAK", "column": "NETWR", "aggregate": "sum", "per": "VBAP"},
             {"id": "K3", "name": "Order items", "table": "VBAP", "aggregate": "count"},
             {"id": "K4", "name": "Median", "table": "VBAK", "column": "NETWR", "aggregate": "median"}],
    "rules": [{"id": "P1", "text": "Every order has the order type TA or ZOR", "form": "always", "table": "VBAK", "column": "AUART",
               "values": ["TA", "ZOR"]},
              {"id": "P2", "text": "No item category ZZZ", "form": "never", "table": "VBAP", "column": "PSTYV", "values": ["ZZZ"]},
              {"id": "P3", "text": "Items of the customer's own category are sold in pieces", "form": "follows", "table": "VBAP",
               "if": {"column": "PSTYV", "values": ["ZTAN"]}, "then": {"column": "VRKME", "values": ["ST"]}},
              {"id": "P4", "form": "sometimes", "table": "VBAP", "column": "PSTYV"},
              {"id": "P5", "form": "always", "table": "MSEG", "column": "MATNR"}],
}


@pytest.fixture(scope="module")
def demo():
    s, ex = sap_demo36.rules_sqlite()
    p = plan(s, declared=ex)
    checks = {**evidence.validate(p, ex, max_items=5), "sap_flow": sap_flow.check(p, ex)}
    return s, ex, p, checks


def _facit_p(t):
    au = t["VBAK"][0].index("AUART")
    ps, un = t["VBAP"][0].index("PSTYV"), t["VBAP"][0].index("VRKME")
    return {"P1": sum(1 for r in t["VBAK"][2] if r[au] not in ("TA", "ZOR")),
            "P2": sum(1 for r in t["VBAP"][2] if r[ps] == "ZZZ"),
            "P3": sum(1 for r in t["VBAP"][2] if r[ps] == "ZTAN" and r[un] != "ST")}


# ------------------------------------------------------------------ part 1: the findings to decide

def test_every_finding_is_a_sentence_with_its_number_and_two_choices(demo):
    _, _, p, checks = demo
    rv = review.build(p, p, SOURCE, checks=checks, checked_at="2026-12-11")
    found = {x["rule"]: x for x in rv["findings"]}
    terms, flow = sap_demo36.terms_planted(), sap_demo36.flow_planted()
    assert set(found) == {"D3", "F3", "F4", "D5", "F7", "C1", "C3-1", "C4"}
    assert found["C1"]["number"] == sum(terms["order_type"]["not_in_customizing"].values())
    assert found["C3-1"]["number"] == terms["C3"]["do_not_follow"] and found["C4"]["number"] == 1
    assert found["F3"]["number"] == sum(v["rows"] - v["with_next"] for v in flow["F3"].values())
    for x in rv["findings"]:
        assert x["review"] == "proposed" and set(x["choices"]) == {"accepted", "rejected"}
        assert str(x["number"]) in x["sentence"] and "SELECT" not in x["sentence"] and x["number"] > 0
    md = review.markdown(rv)
    assert "## Findings to decide" in md and "To decide (C3-1)" in md


def test_a_choice_is_kept_and_carried_and_a_rejected_rule_leaves_the_contract(demo):
    _, _, p, checks = demo
    first = review.build(p, p, SOURCE, checks=checks, checked_at="2026-12-11",
                         decisions=[{"item": "sap:C3-1:rule", "review": "rejected", "reason": "free items are billed at zero"},
                                    {"item": "sap:F3:posted", "review": "accepted"}])
    again = review.build(p, p, SOURCE, previous=review.read(json.dumps(first)))          # no checks: the flow is carried
    got = {x["id"]: x["review"] for x in again["findings"] if x["review"] != "proposed"}
    assert got == {"sap:C3-1:rule": "rejected", "sap:F3:posted": "accepted"}
    assert next(x for x in again["findings"] if x["id"] == "sap:F3:posted")["carried"]
    c = data_contract.draft(p, None, counted_on="2026-12-11", review=again)
    c3 = next(q for o in c["schema"] for q in o.get("quality", []) if q["id"] == "sap_c3-1")
    assert c3["type"] == "text" and "rejected in the review (free items are billed at zero)" in c3["description"]
    c1 = next(q for o in c["schema"] for q in o.get("quality", []) if q["id"] == "sap_c1-sap_vbak-AUART")
    assert c1["type"] == "sql"
    with pytest.raises(review.ReviewFileError):
        review.build(p, p, SOURCE, decisions=[{"item": "sap:C9:nothing", "review": "accepted"}])


def test_a_plan_without_sap_findings_gets_the_review_file_it_got_before():
    s, ex = sap_demo36.sqlite()
    p = plan(s, declared=ex)
    rv = review.build(p, p, SOURCE)
    assert "findings" not in rv and sap_review.findings(p) == []


# ------------------------------------------------------------------ part 2: declared rules as a file

def test_a_rule_from_a_file_is_counted_and_goes_into_the_contract(demo):
    _, ex, p, _ = demo
    r = declared_rules.check(p, ex, FILE)
    facit = _facit_p(sap_demo36.rules_tables())
    by = {x["id"]: x for x in r["rules"]}
    for rid, n in facit.items():
        assert by[rid]["did_not_hold"] == n, rid
        assert by[rid]["result"] == ("held" if n == 0 else "did not hold")
    assert by["P4"]["result"] == "could not be counted" and "not one of always, never, follows" in by["P4"]["why"]
    assert by["P5"]["result"] == "could not be counted" and "MSEG" in by["P5"]["why"]
    for x in r["contract"]:                                        # the Spark SQL also runs on SQLite, with the same count
        assert list(ex(x["sql"]))[0]["n"] == x["counted"], x["id"]
    q = declared_rules.apply(plan(sap_demo36.rules_sqlite()[0], declared=ex), ex, FILE)
    c = data_contract.draft(q, None, counted_on="2026-12-11")
    p1 = next(x for o in c["schema"] for x in o.get("quality", []) if x["id"] == "sap_p-P1")
    assert p1["mustBe"] == 0 and {"property": "rule", "value": declared_rules.RULE} in p1["customProperties"]
    back = declared_rules.deviations(r)
    assert [x["id"] for x in back["held"]] == sorted(k for k, n in facit.items() if n == 0) and {x["id"] for x in back["could_not_be_counted"]} == {"P4", "P5"}
    assert {x["id"] for x in back["did_not_hold"]} == {k for k, n in facit.items() if n}


def test_kpis_become_measures_only_after_their_check_and_terms_are_declared(demo):
    _, ex, _, _ = demo
    q = declared_rules.apply(plan(sap_demo36.rules_sqlite()[0], declared=ex), ex, FILE)
    k = {x["id"]: x for x in q.declared_rules["kpis"]}
    assert k["K1"]["measure"] and k["K3"]["measure"]
    assert not k["K2"]["measure"] and "once per sap_vbap row" in k["K2"]["why"]
    assert not k["K4"]["measure"] and "median" in k["K4"]["why"]
    parts = sm.draft(q, INFO, tables=["sap_vbak", "sap_vbap"])["parts"]
    assert "\tmeasure 'Order value' = SUM('sap_vbak'[NETWR])" in parts["definition/tables/sap_vbak.tmdl"]
    assert "Order value over items" not in parts["definition/tables/sap_vbak.tmdl"]
    assert "Ordered quantity in sales units (declared by a rules file, not counted)" in parts["definition/tables/sap_vbap.tmdl"]
    md = dictionary.data_dictionary(q, "src", "sap", tables={"sap_vbap"})
    assert "## Declared rules file (counted)" in md and "provisional format (version 0)" in md
    terms = q.declared_rules["terms"]
    assert [x["applied"] for x in terms] == [True, False]


def test_a_rule_from_a_file_is_a_finding_to_decide(demo):
    _, ex, _, _ = demo
    q = declared_rules.apply(plan(sap_demo36.rules_sqlite()[0], declared=ex), ex, FILE)
    rv = review.build(q, q, SOURCE)
    p1 = next(x for x in rv["findings"] if x["rule"] == "P1")
    assert p1["number"] == _facit_p(sap_demo36.rules_tables())["P1"] and p1["contract_id"] == "p-P1"


def test_the_file_is_read_or_refused_with_a_reason(tmp_path):
    with pytest.raises(declared_rules.FileError, match="not JSON"):
        declared_rules.load("{not json")
    with pytest.raises(declared_rules.FileError, match="format"):
        declared_rules.load({"format": "other", "version": 0})
    with pytest.raises(declared_rules.FileError, match="version 0"):
        declared_rules.load({"format": declared_rules.FORMAT, "version": 1})
    with pytest.raises(declared_rules.FileError, match="must be a list"):
        declared_rules.load({"format": declared_rules.FORMAT, "version": 0, "rules": {}})
    f = tmp_path / "rules.json"
    f.write_text(json.dumps(FILE), encoding="utf-8")
    assert declared_rules.load(str(f))["written_by"] == "SAP team"


def test_plan_from_takes_a_rules_file_and_plain_names_work_the_same(tmp_path):
    import sqlite3
    from fabric_backend import plan_from
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    con.executescript("CREATE TABLE orders (order_id INTEGER, status TEXT); INSERT INTO orders VALUES (1, 'open'), (2, ''), (3, 'done');")
    execute = lambda sql: con.execute(sql.replace("[main].", "").replace("`main`.", "")).fetchall()   # noqa: E731
    from fabric_backend.schema import Schema
    s = Schema.from_information_schema([("main", "orders", "order_id", "int", 1), ("main", "orders", "status", "nvarchar", 2)],
                                       schema="main")
    p = declared_rules.apply(plan(s), execute, {"format": declared_rules.FORMAT, "version": 0,
                                                "rules": [{"id": "P1", "form": "always", "table": "orders", "column": "status"}]})
    assert p.declared_rules["rules"][0]["did_not_hold"] == 1 and p.sap_terms is None
    with pytest.raises(ValueError, match="execute"):
        plan_from(spark=object(), rules_file=FILE)
