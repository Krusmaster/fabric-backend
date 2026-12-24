"""IN2 (13 December 2026): the source plan, which SAP objects a requirements list needs and whether each has landed.

Written 13 December 2026 by round IN2. Synthetic data only: the CSV sample in examples/sap_demo36 (its business tables
and the business-rules extension in rules/) loaded into SQLite, and the synthetic shop (fabric_backend/seed.py). The
golden tests/golden/in2_source_plan.json is the plan for the order-to-cash list on the sample, byte for byte; regenerate
it deliberately with KRUSGRAPH_UPDATE_GOLDEN=1.
"""
from __future__ import annotations

import csv
import json
import os
from pathlib import Path

import pytest

from fabric_backend import requirements_draft as rq, sap_demo36, sap_pack, seed, server, source_plan
from fabric_backend.infer import plan

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = Path(__file__).parent / "golden"
UPDATE = os.environ.get("KRUSGRAPH_UPDATE_GOLDEN") == "1"
O2C = """KPI for order to cash:
- Revenue per customer and month
- Order value per material
- Revenue per country
- Open order items per customer
- Delivered but not invoiced per month
"""


def sample_tables(drop=()) -> dict:
    """examples/sap_demo36 and its rules/ folder as sap_demo36.sqlite(data=...) takes them (text, NULL for empty)."""
    out = {}
    for folder in (ROOT / "examples" / "sap_demo36", ROOT / "examples" / "sap_demo36" / "rules"):
        for f in sorted(folder.glob("*.csv")):
            if f.stem in drop:
                continue
            with f.open(encoding="utf-8", newline="") as fh:
                rows = list(csv.reader(fh))
            out[f.stem] = (rows[0], ["string"] * len(rows[0]), [tuple(v if v != "" else None for v in r) for r in rows[1:]])
    return out


def on_sample(drop=()):
    s, execute = sap_demo36.sqlite(data=sample_tables(drop))
    return s, plan(s, declared=execute), execute


@pytest.fixture(scope="module")
def o2c():
    s, p, _ = on_sample()
    return source_plan.build(O2C, s, p)


def _by_id(sp: dict) -> dict:
    return {o["id"]: o for o in sp["objects"]}


def test_order_to_cash_on_the_sample_every_needed_object_has_landed(o2c):
    assert o2c["intent"] == "KPI for order to cash"
    assert o2c["source_system"] == {"kind": "sap", "variant": "unknown", "said_by": None}
    objs = _by_id(o2c)
    required = {i: o for i, o in objs.items() if o["role"] == "required"}
    assert sorted(required) == ["KNA1", "VBAK", "VBAP", "VBFA", "VBRK"]
    assert all(o["status"] == "landed" and o["missing_columns"] == [] for o in required.values())
    assert objs["VBRK"]["found_as"] == "sap_vbrk" and objs["VBRK"]["key"] == ["MANDT", "VBELN"]
    assert objs["VBRK"]["needed_by"] == ["R1", "R3"] and {"NETWR", "WAERK", "KUNAG", "FKDAT"} <= set(objs["VBRK"]["columns"])
    assert objs["VBRK"]["delta_columns"] == ["ERDAT", "AEDAT"] and objs["VBRK"]["load"] == "initial_and_delta"
    assert objs["VBFA"]["needed_by"] == ["R4", "R5"] and "SR3 F1" in objs["VBFA"]["for"]
    assert {r["id"]: r["rule"] for r in o2c["requirements"]} == {"R1": "RQ-M1", "R2": "RQ-M2", "R3": "RQ-M1",
                                                                 "R4": "RQ-M6", "R5": "RQ-M7"}
    # the rules' objects: everything in the sample has landed except BKPF, which the CSV sample does not carry (SR3 adds
    # it in sap_demo36.rules_tables only), and the rule columns the sample lacks are named with the rule they stop
    rules = {i: o for i, o in objs.items() if o["role"] == "rules"}
    assert {i for i, o in rules.items() if o["status"] == "missing"} == {"BKPF"}
    assert all(o["optional"] for o in rules.values())
    assert objs["BKPF"]["for"] == ["SR3 F3"]
    assert objs["VBRK"]["missing_rule_columns"] == {"SR3 F3": ["BELNR", "GJAHR"]}
    assert objs["VBAP"]["missing_rule_columns"] == {"SR4 C2": ["PSTYV"], "SR4 C3": ["PSTYV"]}
    assert o2c["counts"] == {"required": 5, "rules": 11, "landed": 15, "partial": 0, "missing": 1}
    assert {"from": "VBAP", "on": ["MANDT", "VBELN"], "to": "VBAK", "to_columns": ["MANDT", "VBELN"],
            "rule": "SAP pack"} in o2c["links_expected"]
    assert o2c["fulfilment"] == {"checked": False}
    assert any("landing drafts" in x for x in o2c["not_built"])


def test_the_same_list_with_tables_removed_lists_them_as_missing_with_who_needs_them():
    s, p, _ = on_sample(drop=("VBFA", "KNA1", "TVAK"))
    sp = source_plan.build(O2C, s, p)
    objs = _by_id(sp)
    assert objs["VBFA"]["status"] == "missing" and objs["VBFA"]["found_as"] is None
    assert objs["VBFA"]["needed_by"] == ["R4", "R5"] and "SR3 F1" in objs["VBFA"]["for"]
    assert objs["KNA1"]["status"] == "missing" and objs["KNA1"]["needed_by"] == ["R3"]
    assert objs["TVAK"]["status"] == "missing" and objs["TVAK"]["for"] == ["SR4 C1"]
    assert objs["VBRK"]["status"] == "landed"
    assert sp["counts"]["missing"] == 4                                   # VBFA, KNA1, TVAK and BKPF


def test_a_missing_column_makes_an_object_partial():
    t = sample_tables()
    cols, kinds, rows = t["VBRK"]
    k = cols.index("FKDAT")
    t["VBRK"] = (cols[:k] + cols[k + 1:], kinds[:k] + kinds[k + 1:], [r[:k] + r[k + 1:] for r in rows])
    s, execute = sap_demo36.sqlite(data=t)
    sp = source_plan.build(O2C, s, plan(s, declared=execute))
    vbrk = _by_id(sp)["VBRK"]
    assert vbrk["status"] == "partial" and vbrk["missing_columns"] == ["FKDAT"]


def test_a_non_sap_intent_on_the_shop_lists_the_plans_own_tables():
    p = plan(seed.schema("shop"))
    sp = source_plan.build("Shop KPIs:\n- Number of orders per customer\n- Number of orders per month\n- Unpaid invoices", None, p)
    assert sp["source_system"]["kind"] == "not_sap"
    objs = _by_id(sp)
    assert set(objs) == {"customers", "orders"}
    assert all(o["status"] == "landed" and o["found_as"] == o["id"] and "cds" not in o["forms"] for o in objs.values())
    assert objs["orders"]["needed_by"] == ["R1", "R2"] and "order_date" in objs["orders"]["columns"]
    assert [g["needed_by"] for g in sp["gaps"]] == ["R3", "R3"]              # named as the rules name it, never a table
    assert "catalog data product open_item" in sp["gaps"][0]["what"]
    assert sp["counts"]["missing"] == 0 and not any(o["role"] == "rules" for o in objs.values())


def test_personal_data_columns_are_marked_and_never_needed(o2c):
    kna1 = _by_id(o2c)["KNA1"]
    assert {"NAME1", "STRAS", "ORT01", "TELF1"} <= {p["column"] for p in kna1["personal"]}
    assert all(p["rule"].startswith("P") for p in kna1["personal"])
    assert kna1["columns"] == ["LAND1"]
    for o in o2c["objects"]:
        assert not {p["column"] for p in o["personal"]} & set(o["columns"] + o["key"])
    shop = source_plan.build("- Number of orders per customer", None, plan(seed.schema("shop")))
    assert {p["column"] for p in _by_id(shop)["customers"]["personal"]} >= {"name"}


def test_cds_views_only_where_the_pack_names_them(o2c):
    pack_views = {t.get("source_name") for t in sap_pack.load("sap")["tables"].values() if t.get("corresponds_to")}
    objs = _by_id(o2c)
    assert [v["view"] for v in objs["VBRK"]["forms"]["cds"]] == ["I_BillingDocument"]
    assert [v["view"] for v in objs["VBAK"]["forms"]["cds"]] == ["I_SalesDocument", "I_SalesOrder"]
    assert objs["VBFA"]["forms"]["cds"] == [] and objs["VBFA"]["cds_note"] == "CDS view: not mapped"
    assert objs["DD03L"]["cds_note"] == "CDS view: not mapped" and "not in the SAP pack" in objs["DD03L"]["key_note"]
    for o in o2c["objects"]:
        assert {v["view"] for v in o["forms"]["cds"]} <= pack_views
    assert any("Tables or CDS views" in q["question"] for q in o2c["questions"])
    assert any("S/4HANA or SAP ECC" in q["question"] for q in o2c["questions"])


def test_the_plan_is_deterministic_and_matches_the_golden(o2c):
    s, p, _ = on_sample()
    assert source_plan.dumps(source_plan.build(O2C, s, p)) == source_plan.dumps(o2c)
    text = source_plan.dumps(o2c)
    path = GOLDEN / "in2_source_plan.json"
    if UPDATE:
        path.write_text(text, encoding="utf-8")
    assert path.exists(), "no golden file: run with KRUSGRAPH_UPDATE_GOLDEN=1 once"
    assert text == path.read_text(encoding="utf-8")


def test_without_a_source_every_object_is_missing_and_nothing_was_read():
    sp = source_plan.build(O2C)
    assert sp["where"] == "no source was read"
    assert {o["status"] for o in sp["objects"]} == {"missing"}
    assert sorted(o["id"] for o in sp["objects"] if o["role"] == "required") == ["KNA1", "VBAK", "VBAP", "VBFA", "VBRK"]


def test_a_requirement_the_rules_cannot_read_gets_its_question_and_no_objects():
    sp = source_plan.build("- Show our best customers\n- Revenue per customer vs budget")
    assert sp["objects"] == [] and sp["source_system"]["kind"] == "unknown"
    assert [r["rule"] for r in sp["requirements"]] == ["RQ-U3", "RQ-U8"]
    assert all(r["needs"] == [] and r["question"] for r in sp["requirements"])


def test_needs_reads_a_measure_without_a_plan():
    late = rq.needs("Late deliveries per customer")
    assert late["rule"] == "RQ-M5" and "WADAT_IST" in late["tables"]["LIKP"] and "KUNAG" in late["tables"]["LIKP"]
    assert rq.needs("Quantity per material")["tables"]["VBAP"][-2:] == ["KWMENG", "VRKME"]
    assert rq.needs("Revenue per payer")["tables"]["VBRK"] == ["MANDT", "VBELN", "WAERK", "NETWR", "KUNRG"]
    assert rq.needs("Order value per ship-to")["rule"] == "RQ-U5"
    assert rq.needs("Margin per material")["tables"] == {"VBAP": ["MANDT", "VBELN", "POSNR", "WAVWR"]}


def _tool(**kw) -> dict:
    fn = getattr(server.requirements_draft, "fn", server.requirements_draft)
    return json.loads(fn(**kw))


def test_the_tool_option_on_the_sample_and_without_a_source():
    a = _tool(requirements="- Revenue per customer and month\n- Late deliveries per customer", sample=True,
              source_plan=True)
    objs = _by_id(a["source_plan"])
    assert objs["VBRK"]["status"] == "landed" and objs["LIKP"]["status"] == "partial"
    assert objs["LIKP"]["missing_columns"] == ["WADAT_IST"]
    assert "source_plan" not in _tool(requirements="- Revenue per customer", sample=True)
    b = _tool(requirements=O2C, source_plan=True)
    assert b["source_plan"]["counts"]["missing"] == len(b["source_plan"]["objects"])
    assert "error" in _tool(requirements=O2C)                             # without the option a source is still needed
