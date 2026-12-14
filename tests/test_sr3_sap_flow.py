"""Round SR3: the SAP process flow counted across the layers (fabric_backend/sap_flow.py), rules F1 to F8, on the
synthetic demo's business-rules extension. The staircase matches the facit worked out in Python (sap_demo36.flow_planted),
F4 finds the planted pairs, a missing BKPF says "not counted" without an error, the second client is never paired, and
no amount is summed through VBFA. The gold view has one row per order item, its measures reach the model drafted on
gold, and requirements_draft answers open order items and delivered, not invoiced."""
from __future__ import annotations

import re

import pytest

from fabric_backend import gold, requirements_draft, sap_demo36, sap_flow
from fabric_backend import semantic_model as sm
from fabric_backend.infer import plan

INFO = {"item_name": "lh", "schema": "sap", "schemas_enabled": True}


@pytest.fixture(scope="module")
def demo():
    s, ex = sap_demo36.rules_sqlite()
    p = plan(s)
    return s, ex, p, sap_flow.check(p, ex), sap_demo36.flow_planted()


def _step(report, rule):
    return next(x for x in report["staircase"] if x["rule"] == rule)


def test_without_the_flow_nothing_fires():
    from fabric_backend.schema import Schema
    s = Schema.from_information_schema([("dbo", "orders", "order_id", "int", 1), ("dbo", "order_flow", "VBELV", "nvarchar", 1),
                                        ("dbo", "items", "POSNR", "nvarchar", 1)], schema="dbo")
    p = plan(s)
    assert not sap_flow.applies(p)
    assert sap_flow.view(p, lambda t: t, lambda c: c) is None
    assert "sap_flow" not in gold.spec(p, {**INFO, "schema": "dbo"}, "silver", "gold")
    r = sap_flow.check(p, lambda sql: [])
    assert r["staircase"] == [] and "not counted" in r["not_counted"][0]["why"]


def _sqlite_view(sql: str) -> str:
    return sql.replace("`silver`.", "sap.").replace("`", '"')
