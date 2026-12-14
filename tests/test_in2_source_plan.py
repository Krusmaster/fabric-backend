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
