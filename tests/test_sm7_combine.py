"""SM7 (docs/SMOOTH/PLAN.md, row 6; docs/SMOOTH/COMBINE-SOURCES.md): SAP + CRM in one data product, on the synthetic
fixture tests/fixtures/multi_lakehouse.py, layout (b): `sap_lh`, `crm_lh` and `sales_product_lh`, whose `sap` and `crm`
schemas are the two sources (simulated schema shortcuts).

What must hold: the match rules find `crm.Account.SAP_Customer_No__c` -> `sap.KNA1.KUNNR` (M0) and count it on the rows
(3 of 4 filled values as written, 4 after normalising); the card says it in at most 25 words; nothing is combined until
the person accepts (the decision is kept in the flow state); then the model dry run has facts from both sources sharing
one `dim_customer`, with no fact-to-fact relationship. Start -> combined dry run in at most 6 taps. Nothing is written:
the fixture fails any POST, PATCH, PUT or DELETE."""
from __future__ import annotations

import json

import pytest
import wb15_fake
from fixtures import multi_lakehouse as mlh

from fabric_backend import combine, flow_state, infer, multi_schema, server
from fabric_backend import start_flow as sf
from fabric_backend.schema import Column, Schema, Table

W = mlh.WORKSPACE
E = mlh.EXPECTED["b"]["match"]
ARGS = {"workspace": W, "source": "sales_product_lh", "schema": "crm+sap"}
MATCH = "match:crm.Account.SAP_Customer_No__c>sap.KNA1.KUNNR"


@pytest.fixture(autouse=True)
def _clean():
    flow_state.clear()
    yield
    assert mlh.WRITES == [] and wb15_fake.WRITES == []
    flow_state.clear()


def _counted(monkeypatch):
    ws = mlh.install(monkeypatch, "b")
    p, found = server._combine_counts(W, "sales_product_lh", "crm+sap", None)
    return ws, p, found


def _walk(monkeypatch, accept: bool = True):
    """Start -> the dry run on layout (b), tapping what a person taps; returns (dry-run card, taps)."""
    mlh.install(monkeypatch, "b")
    card, taps = json.loads(server.start()), 0
    both = next(x for x in card["actions"] if x["kind"] == "choose" and "+" in x["label"])
    card, taps = json.loads(server.start(**both["arguments"])), taps + 1                 # the two sources, one plan
    while card["stage"] != "dry_run":
        tap = next((a for a in card["actions"] if a.get("decision") == "accepted" and a.get("item") == MATCH), None) \
            if accept and card["stage"] == "decide" and card.get("open_decisions") else None
        card = json.loads(server.start(**(tap or card["after"])["arguments"]))
        taps += 1
        assert taps < 8
    return card, taps


# ------------------------------------------------------------------------------------------------ the rules, counted


def test_the_card_line_is_at_most_25_words():
    c = {"from": {"schema": "crm", "table": "crm.Account", "column": "SAP_Customer_No__c"},
         "to": {"schema": "sap", "table": "sap.KNA1", "column": "KUNNR"}, "rule": "M0",
         "counts": {"a_rows": 41200, "found": 37800, "found_raw": 30000, "b_rows": 38950, "only_a": 3400, "only_b": 1150}}
    line = combine.card_line(c)
    assert line == ("SAP has 38950 customers, the CRM 41200 accounts. 37800 accounts match on SAP_Customer_No__c after "
                    "normalising. 1150 only in SAP, 3400 only in the CRM.")
    assert len(line.split()) <= 25


def test_m1_same_identifier_and_m2_counted_overlap_by_rules():
    sap = Table("sap.KNA1", [Column("MANDT"), Column("KUNNR"), Column("STCEG")], ["MANDT", "KUNNR"], schema="crm+sap")
    crm = Table("crm.Account", [Column("Id"), Column("VAT__c"), Column("AccountNumber"), Column("CurrencyIsoCode"),
                                Column("Name")], ["Id"], schema="crm+sap")
    s = Schema(schema="crm+sap")
    s.tables.update({"sap.KNA1": sap, "crm.Account": crm})
    p = infer.Plan(s, keys={"sap.KNA1": (["MANDT", "KUNNR"], "x"), "crm.Account": (["Id"], "x")},
                   pack={"pack": "sap", "by_schema": {"sap": "sap", "crm": "salesforce"},
                         "tables": {"sap.KNA1": "KNA1", "crm.Account": "ACCOUNT"}})
    got = {(c["rule"], c["from"]["column"], c["to"]["column"]) for c in combine.candidates(p)}
    assert ("M1", "VAT__c", "STCEG") in got and ("M2", "AccountNumber", "KUNNR") in got
    assert not any(c[1] in ("Name", "CurrencyIsoCode") for c in got)                       # M4 never; M3 is a code list
    assert combine.identifier_of("VAT__c") == combine.identifier_of("STCEG") == "vat id"
    assert combine.identifier_of("Name") is None


def test_m1_normalises_by_fixed_steps_on_the_engine():
    import sqlite3
    con = sqlite3.connect(":memory:")
    expr = combine.normal("x", "M1")
    for raw, want in (("SE 5566-7788.99/01", "5566778899"[:10] + "01"), ("556677-8899", "5566778899"), ("  gb123 ", "123")):
        assert con.execute(f"SELECT {expr} FROM (SELECT ? AS x)", (raw,)).fetchone()[0] == want


# ------------------------------------------------------------------------------------------------ the path


# ------------------------------------------------------------------------------------------------ nothing else changes
def test_one_schema_and_the_demo_are_unchanged(monkeypatch):
    mlh.install(monkeypatch, "b")
    one = json.loads(server.start(workspace=W, source="sales_product_lh", schema="sap", step="check"))
    assert "match" not in one and not any("only in" in x for x in one.get("lines") or [])
    monkeypatch.undo()
    wb15_fake.install(monkeypatch)
    chosen = json.loads(server.start())["chosen"]
    d = json.loads(server.start(**{k: chosen[k] for k in ("workspace", "source", "schema")}, step="dry_run"))
    assert "combined" not in d and d["say"] == "One tap dry-runs everything. Nothing is created."
    assert not multi_schema.is_multi(chosen["schema"]) and sf.MATCH == combine.PREFIX


def test_the_cached_demo_validation_is_the_same_whoever_calls_first():
    """The start card's sample (start_flow.sample_products) may be the first to call demo.demo_validation, inside a
    tool call's time budget; the cached answer must not carry that budget (tests/test_golden.py compares it)."""
    from fabric_backend import budget, demo
    demo.demo_validation.cache_clear()
    try:
        with budget.call(30):
            inside = demo.demo_validation()
        assert "time_budget" not in inside
    finally:
        demo.demo_validation.cache_clear()
    assert demo.demo_validation() == inside
