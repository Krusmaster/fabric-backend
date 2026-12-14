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


def test_the_staircase_is_the_facit(demo):
    _, _, _, r, facit = demo
    for rule in ("F1", "F2", "F3"):
        got = _step(r, rule)
        assert {c: {"rows": v["rows"], "with_next": v["with_next"]} for c, v in got["per_client"].items()} == facit[rule], rule
        assert got["without"] == got["rows"] - got["with_next"]
    assert not r["not_counted"]


def test_the_second_client_is_never_paired(demo):
    _, _, _, r, _ = demo
    f1 = _step(r, "F1")["per_client"]
    assert f1["200"] == {"rows": 9, "with_next": 0, "without": 9}       # the same order numbers have deliveries in client 100


def test_f4_finds_the_pair_only_in_one_record(demo):
    _, _, _, r, facit = demo
    got = {c["pair"].split(" (")[0]: (c["only_in_flow"], c["only_in_reference_fields"]) for c in r["agreement"]["compared"]}
    assert got["order item -> delivery item"] == (facit["F4"]["delivery"]["only_in_flow"], facit["F4"]["delivery"]["only_in_reference_fields"]) == (1, 0)
    assert got["delivery item -> invoice item"] == (facit["F4"]["invoice"]["only_in_flow"], facit["F4"]["invoice"]["only_in_reference_fields"]) == (0, 1)
    assert "AUBEL" in r["agreement"]["note"]


def test_f5_quantities_and_the_unit_that_differs(demo):
    _, _, _, r, facit = demo
    q = r["quantities"]
    assert {k: q[k] for k in ("partly", "fully", "over", "not_counted_unit_differs")} == facit["F5"]
    assert q["partly"] == 1 and q["not_counted_unit_differs"] == 1


def test_f6_bands_from_the_latest_date_and_from_a_given_one(demo):
    s, ex, p, r, _ = demo
    st = _step(r, "F1")["stopped"]
    assert st["as_of"] == "2026-10-31" and "not today" in st["as_of_is"]
    assert sum(st["bands"].values()) == _step(r, "F1")["without"]
    later = sap_flow.check(p, ex, as_of="2028-01-01")
    assert _step(later, "F1")["stopped"]["bands"]["over 365 days"] == _step(r, "F1")["without"]
    assert "late" not in " ".join(st["bands"])


def test_f7_and_f8(demo):
    _, _, _, r, facit = demo
    assert {v["value"]: v["rows"] for v in r["unknown_categories"]["values"]} == facit["F7"]
    assert r["credits"]["flow_rows_by_category"] == facit["F8"]
    assert _step(r, "F3")["rows"] == facit["F3"]["100"]["rows"]           # the credit memo is not an invoice in F3


def test_a_missing_bkpf_is_not_counted_and_no_error():
    t = sap_demo36.rules_tables()
    del t["BKPF"]
    s, ex = sap_demo36.rules_sqlite(data=t)
    r = sap_flow.check(plan(s), ex)
    assert [x["rule"] for x in r["staircase"]] == ["F1", "F2"]
    assert any(n["rule"] == "F3" and "not counted, the table has not landed: BKPF" in n["why"] for n in r["not_counted"])
    v = sap_flow.view(plan(s), lambda t: t, lambda c: c)
    assert "is_posted" not in [c["name"] for c in v["columns"]]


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


def test_no_amount_is_summed_through_the_flow(demo):
    s, _, p, r, _ = demo
    sqls = []

    def walk(x):
        if isinstance(x, dict):
            for k, v in x.items():
                (sqls.extend(v if isinstance(v, list) else [v]) if k == "sql" else walk(v))
        elif isinstance(x, list):
            for v in x:
                walk(v)
    walk(r)
    view = sap_flow.view(p, lambda t: t, lambda c: c)
    sqls.append(view["select"])
    for sql in sqls:
        for summed in re.findall(r"SUM\(([^()]*(?:\([^()]*\))?[^()]*)\)", sql):
            assert summed.startswith("CASE WHEN") or "RFMNG" in summed, summed
        assert "NETWR" not in sql and "FKIMG" not in sql


def test_the_categories_are_the_packs_and_a_person_can_change_them():
    c = sap_flow.categories()
    assert c["delivery"] == ("J",) and c["invoice"] == ("M", "P") and set(c["credit"]) == {"H", "K", "T", "N", "O", "S"}
    assert sap_flow.categories({"invoice": ["M", "P", "U"]})["invoice"] == ("M", "P", "U")
    assert sap_flow.categories({"known": ["X"]})["known"] == c["known"]   # the pack's list is not overridden


def _sqlite_view(sql: str) -> str:
    return sql.replace("`silver`.", "sap.").replace("`", '"')


def test_the_gold_view_has_one_row_per_order_item_and_the_flags_match(demo):
    s, ex, p, r, facit = demo
    spec = gold.spec(p, INFO, "silver", "gold")
    v = spec["sap_flow"]
    assert v["name"] == "gold.sap_order_item_flow"
    rows = ex(_sqlite_view(v["select"]))
    assert len(rows) == sum(x["rows"] for x in facit["F1"].values())
    assert len({(x["MANDT"], x["VBELN"], x["POSNR"]) for x in rows}) == len(rows)
    assert sum(x["has_delivery"] for x in rows) == _step(r, "F1")["with_next"]
    assert sum(x["has_credit"] for x in rows) == 1
    assert sum(1 for x in rows if x["has_delivery"] and not x["has_invoice"]) == 20
    assert sum(x["unit_differs"] for x in rows) == 1
    names = [st["name"] for st in gold.statements(spec)]
    assert names[-1] == "gold.sap_order_item_flow"
    nb = gold.notebook_source(spec)
    assert "CREATE OR REPLACE MATERIALIZED LAKE VIEW `{GOLD_SCHEMA}`.`sap_order_item_flow`" in nb
    assert "gold.sap_order_item_flow" in gold.written(spec)


def test_the_measures_reach_the_model_on_gold(demo):
    s, _, p, _, _ = demo
    spec = gold.spec(p, INFO, "silver", "gold", dimensions=True)
    parts = sm.draft_on_gold(p, INFO, spec)["parts"]
    tm = parts["definition/tables/sap_order_item_flow.tmdl"]
    for m in ("Open order items", "Delivered, not invoiced", "Invoiced, not posted", "Order items with a credit"):
        assert f"measure '{m}' =" in tm
    assert "SUM(" not in tm


def test_requirements_open_order_items_and_not_invoiced(demo):
    s, ex, p, r, _ = demo
    a = requirements_draft.draft(p, "- open order lines per customer\n- delivered but not invoiced per month\n- revenue per month",
                                 schema="sap")
    got = {x["id"]: x for x in a["requirements"]}
    assert (got["R1"]["rule"], got["R1"]["state"]) == ("RQ-M6", "answerable")
    assert (got["R2"]["rule"], got["R2"]["state"]) == ("RQ-M7", "answerable")
    assert got["R3"]["rule"] == "RQ-M1"                                    # revenue is still revenue
    n = sum(x["order_items"] for x in ex(got["R2"]["query"]))
    assert n == 20
    opened = sum(x["order_items"] for x in ex(got["R1"]["query"]))
    assert opened == _step(r, "F1")["without"]                             # an item whose order has no header still counts


def test_requirements_without_the_flow_are_missing():
    t = sap_demo36.rules_tables()
    del t["VBFA"]
    s, _ = sap_demo36.rules_sqlite(data=t)
    a = requirements_draft.draft(plan(s), "- open order lines", schema="sap")
    x = a["requirements"][0]
    assert x["state"] == "missing" and any("VBFA" in m["field"] for m in x["missing"])
