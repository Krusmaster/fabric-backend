"""VL2 (13 December 2026, experimental): the studio state, one versioned JSON per data product (studio_state.py).

Synthetic data only: the shop (seed.py, the start tool's sample), the SAP demo (sap_demo36.py, examples/sap_demo36) and
the mill workshop (mill.py). Each runs the real plan, validate_plan's counting queries on SQLite and review_plan's file,
then the state; the goldens are tests/golden/vl2_studio_state_<sample>.json. Regenerate them deliberately with
KRUSGRAPH_UPDATE_GOLDEN=1.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from fabric_backend import demo, evidence, mill, requirements_draft, review, sap_demo36, seed, studio_state as ss
from fabric_backend.infer import plan

GOLDEN = Path(__file__).parent / "golden"
UPDATE = os.environ.get("KRUSGRAPH_UPDATE_GOLDEN") == "1"
AT = "2026-12-13T09:00Z"
LOG = [{"at": "2026-12-13T09:05Z", "step": "dry_run", "tool": "create_semantic_model", "what": "dry run, nothing written"}]


def _golden(name: str, state: dict) -> None:
    path = GOLDEN / f"vl2_studio_state_{name}.json"
    text = ss.dumps(state)
    if UPDATE:
        path.write_text(text, encoding="utf-8")
    assert path.exists(), f"no golden file {path.name}: run with KRUSGRAPH_UPDATE_GOLDEN=1 once"
    assert text == path.read_text(encoding="utf-8"), f"{path.name} changed; regenerate deliberately if that is right"


def _state(schema, execute, source: dict, product: str, **kw):
    p = plan(schema)
    v = evidence.validate(p, execute, max_items=200)
    rv = review.build(p, plan(schema), source, checks=v, checked_at=AT, decisions=kw.pop("decisions", None))
    return p, v, rv, ss.build(p, rv, validation=v, product=product, log=LOG, **kw)


@pytest.fixture(scope="module")
def shop():
    p = plan(seed.schema("shop"))
    v = evidence.validate(p, demo._demo_db(), max_items=200)
    req = requirements_draft.draft(p, "- Orders per month\n- Revenue per customer", v, "shop")
    return _state(seed.schema("shop"), demo._demo_db(), {"platform": "lakehouse", "source": "demo_lh", "schema": "shop"},
                  "shop", requirements=req)


@pytest.fixture(scope="module")
def mill_state():
    src = mill.source()
    return _state(src.schema, src.execute, {"platform": "lakehouse", "source": "mill_lh", "schema": "mill"}, "mill",
                  decisions=[{"item": "rel:sales_orders.bill_to_customer_id>customers", "review": "accepted",
                              "reason": "bill-to is a customer"}])


@pytest.fixture(scope="module")
def sap():
    s, execute = sap_demo36.sqlite(indexed=True)
    return _state(s, execute, {"platform": "lakehouse", "source": "sap_lh", "schema": "sap"}, "sap_demo36")


def test_goldens(shop, mill_state, sap):
    _golden("shop", shop[3])
    _golden("mill", mill_state[3])
    _golden("sap_demo36", sap[3])


def test_every_section_and_the_format(shop):
    st = shop[3]
    assert ss.read(ss.dumps(st)) == json.loads(ss.dumps(st))
    assert st["format"] == ss.FORMAT and st["version"] == 1 and st["read_only"] and st["experimental"]
    assert all(s in st for s in ss.SECTIONS)
    assert st["graph"]["format"] == ss.GRAPH_FORMAT and st["graph"]["version"] == 1
    assert st["preview_answers"] == {"status": "not_computed", "items": [], "note": st["preview_answers"]["note"]}


def test_same_inputs_same_bytes_and_the_log_does_not_change_the_state_id(shop):
    p, v, rv, st = shop
    again = ss.build(p, rv, validation=v, product="shop", log=LOG,
                     requirements=requirements_draft.draft(p, "- Orders per month\n- Revenue per customer", v, "shop"))
    assert ss.dumps(again) == ss.dumps(st)
    other = ss.build(p, rv, validation=v, product="shop")
    assert other["state_id"] != st["state_id"]                   # no requirements: the measures differ
    more_log = ss.build(p, rv, validation=v, product="shop", log=LOG + LOG,
                        requirements=requirements_draft.draft(p, "- Orders per month\n- Revenue per customer", v, "shop"))
    assert more_log["state_id"] == st["state_id"] and len(more_log["log"]) == len(st["log"]) + 1


def test_every_edge_and_key_carries_its_rule_and_check(sap):
    p, _, rv, st = sap
    edges = [e for e in st["graph"]["edges"] if e["type"] == "relationship"]
    assert len(edges) == len(p.relationships)
    assert all(e["rule"] and e["check"] in review.CHECK and e["certainty"] for e in edges)
    keyed = [n for n in st["graph"]["nodes"] if n["type"] == "table" and n["key"]]
    assert len(keyed) == len(p.keys) and all(n["key"]["rule"] for n in keyed)
    assert st["checks"]["sentence"] == rv["counts"]["sentence"]


def test_open_decisions_are_the_review_s_and_drawn_dashed(mill_state):
    _, _, rv, st = mill_state
    assert [d["id"] for d in st["decisions"]["open"]] == [it["id"] for it in review.open_decisions(rv)]
    assert {e["id"] for e in st["graph"]["edges"] if e.get("open")} == {d["id"] for d in st["decisions"]["open"]}
    assert st["decisions"]["made"] == [{"id": "rel:sales_orders.bill_to_customer_id>customers", "review": "accepted",
                                        "reason": "bill-to is a customer"}]
    assert any(q["about"] == "key:machine_events" for q in st["decisions"]["questions"])


def test_dry_run_cards_from_answers_and_drafts_without(shop):
    p, v, rv, st = shop
    assert [c["state"] for c in st["dry_runs"]] == ["draft", "draft"]
    got = ss.build(p, rv, validation=v, dry_runs=[
        {"tool": "create_semantic_model", "answer": {"dry_run": True, "summary": {"tables": 7}, "first": "Run the pipeline once first.",
                                                    "rest": {"url": "https://example.invalid/x"}}},
        {"tool": "create_data_agent", "answer": {"error": "No permission.", "kind": "consent", "hint": "Grant it."}}])["dry_runs"]
    assert got == [{"tool": "create_semantic_model", "state": "dry_run", "counts": {"tables": 7}, "first": "Run the pipeline once first."},
                   {"tool": "create_data_agent", "state": "refused", "error": "No permission.", "kind": "consent", "hint": "Grant it."}]


def test_lineage_and_preview_answers_slot(shop):
    p, v, rv, _ = shop
    lin = {"nodes": [{"id": "table:orders", "kind": "table"}, {"id": "semantic_model:shop_model", "kind": "semantic_model", "name": "shop_model"}],
           "edges": [{"from": "table:orders", "to": "semantic_model:shop_model", "via": "table in the model", "certain": True}]}
    st = ss.build(p, rv, validation=v, lineage=lin, preview_answers=[{"measure": "Rows in orders", "answers": []}])
    assert {"id": "semantic_model:shop_model", "type": "item", "kind": "semantic_model", "name": "shop_model"} in st["graph"]["nodes"]
    assert st["graph"]["edges"][-1]["type"] == "builds_on"
    assert st["preview_answers"]["status"] == "given" and len(st["preview_answers"]["items"]) == 1


def test_no_row_value_in_the_state(shop):
    text = ss.dumps(shop[3])
    rows = seed.rows()
    values = {str(v) for t in rows.values() for r in t for v in r if isinstance(v, str) and len(v) > 3}
    assert not [x for x in values if f'"{x}"' in text]


def test_read_refuses_other_files():
    with pytest.raises(ValueError):
        ss.read({"format": "krusgraph-review", "version": 1})
    with pytest.raises(ValueError):
        ss.read({"format": ss.FORMAT, "version": 99})
    with pytest.raises(ValueError):
        ss.read("{not json")
