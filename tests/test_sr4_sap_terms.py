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
