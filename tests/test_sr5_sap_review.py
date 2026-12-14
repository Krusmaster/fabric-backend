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


def test_a_plan_without_sap_findings_gets_the_review_file_it_got_before():
    s, ex = sap_demo36.sqlite()
    p = plan(s, declared=ex)
    rv = review.build(p, p, SOURCE)
    assert "findings" not in rv and sap_review.findings(p) == []


# ------------------------------------------------------------------ part 2: declared rules as a file
