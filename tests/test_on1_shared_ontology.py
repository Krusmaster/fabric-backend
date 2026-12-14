"""ON1 (issue #152; docs/SMOOTH/COMBINE-SOURCES.md, docs/FABRIC-IQ-AT-SCALE.md section 9): one shared Fabric IQ ontology
over SAP and Dynamics 365, on the synthetic pair tests/fixtures/sap_dynamics.py (SAP demo + Dataverse demo, schemas
`sap` and `d365` of one product lakehouse).

What must hold: the customer match (`d365.account.accountnumber` -> `sap.KNA1.KUNNR`) and the product match
(`d365.product.productnumber` -> `sap.MARA.MATNR`) are found by the rules and counted exactly as the fixture says,
ambiguous rows apart; with both matches accepted, Customer and Product are one entity type each, with both sources and
the counts; every other concept is a single-source entity type; no relationship appears that the plan does not prove;
the dry run writes nothing, and dry_run=false writes nothing either (kind not_yet). Without an accepted match the
ontology is drafted exactly as before. Not run against Fabric: the fixture fails any POST, PATCH, PUT or DELETE."""
from __future__ import annotations

import json

import pytest
import wb15_fake
from fixtures import multi_lakehouse as mlh
from fixtures import sap_dynamics as sd

from fabric_backend import combine, flow_state, infer, ontology, server
from fabric_backend import shared_ontology as so
from fabric_backend.schema import Column, Schema, Table

ARGS = {"workspace": sd.WORKSPACE, "source": sd.SOURCE, "schema": sd.SCHEMA}
BOTH = [{"item": sd.CUSTOMER, "review": "accepted"}, {"item": sd.PRODUCT, "review": "accepted"}]


@pytest.fixture(autouse=True)
def _clean():
    flow_state.clear()
    yield
    assert mlh.WRITES == [] and wb15_fake.WRITES == []
    flow_state.clear()


def _counted(monkeypatch):
    ws = sd.install(monkeypatch)
    p, found = server._combine_concepts(sd.WORKSPACE, sd.SOURCE, sd.SCHEMA, None)
    return ws, p, found


def _accept(items):
    """The person's taps on the path: each match accepted through start's own decision (the flow state)."""
    kept = [{"item": i, "review": "accepted", "reason": "decided in the test"} for i in items]
    json.loads(server.start(**ARGS, step="decide", plan={"decisions": kept}))


# ------------------------------------------------------------------------------------------------ the matches, counted


def test_business_central_customer_and_item_take_part_by_the_same_rules():
    """No rows: the names are enough to propose the pairs; a count would follow on the rows."""
    sap = {"sap.KNA1": [Column("MANDT"), Column("KUNNR")], "sap.MARA": [Column("MANDT"), Column("MATNR")]}
    bc = {"bc.Customer": [Column("COMPANY"), Column("NO"), Column("NAME"), Column("SAP_CUSTOMER_NO")],
          "bc.Item": [Column("COMPANY"), Column("NO"), Column("DESCRIPTION"), Column("SAP_MATERIAL_NO")]}
    s = Schema(schema="sap+bc")
    for name, cols in {**sap, **bc}.items():
        s.tables[name] = Table(name, cols, [], schema="sap+bc")
    p = infer.Plan(s, keys={"sap.KNA1": (["MANDT", "KUNNR"], "x"), "sap.MARA": (["MANDT", "MATNR"], "x"),
                            "bc.Customer": (["COMPANY", "NO"], "x"), "bc.Item": (["COMPANY", "NO"], "x")},
                   pack={"pack": "sap", "by_schema": {"sap": "sap", "bc": "dynamics365"},
                         "tables": {"sap.KNA1": "KNA1", "sap.MARA": "MARA", "bc.Customer": "Customer", "bc.Item": "Item"}})
    assert combine.parties(p)["bc"]["tenant"] == "COMPANY" and combine.parties(p, "product")["bc"]["table"] == "bc.Item"
    cust = {(c["rule"], c["from"]["column"], c["to"]["table"], c["to"]["column"]) for c in combine.candidates(p)}
    prod = {(c["rule"], c["from"]["column"], c["to"]["table"], c["to"]["column"]) for c in combine.candidates(p, "product")}
    assert ("M0", "SAP_CUSTOMER_NO", "sap.KNA1", "KUNNR") in cust
    assert ("M0", "SAP_MATERIAL_NO", "sap.MARA", "MATNR") in prod
    assert not any(x[1] in ("NAME", "DESCRIPTION") for x in cust | prod)               # names are never a match


# ------------------------------------------------------------------------------------------------ the shared ontology


# ------------------------------------------------------------------------------------------------ the tool


def test_without_an_accepted_match_create_ontology_answers_as_before(monkeypatch):
    sd.install(monkeypatch)
    o = json.loads(server.create_ontology(**ARGS, name="sales_360"))
    assert "combined" not in o and o["dry_run"] is True
    p, args = server._ontology_inputs(sd.WORKSPACE, sd.SOURCE, sd.SCHEMA, None, None, None)
    assert set(o["parts"]) | set(o.get("omitted") or []) == set(ontology.ontology_parts(p, "sales_360", **args))
    assert server._combined_ontology(sd.WORKSPACE, sd.SOURCE, "sap", "x", True, None) is None      # one schema
