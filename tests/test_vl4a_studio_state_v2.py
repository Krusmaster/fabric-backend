"""VL4a (14 December 2026, experimental): the studio state version 2 (studio_state.build(..., version=2)).

Synthetic data only: the shop, the SAP demo (sap_demo36) and the mill workshop, as tests/test_vl2_studio_state.py. The
version 2 goldens are tests/golden/vl4a_studio_state_<sample>.json; the version 1 goldens are not touched. Regenerate
deliberately with KRUSGRAPH_UPDATE_GOLDEN=1. One test per node state of the design's section 2.4, each with a planted
input (a failing link, an open decision, a created item, a differing read-back, a changed source).
"""
from __future__ import annotations

import json
import os
import socket
from pathlib import Path

import pytest

from fabric_backend import demo, drift, evidence, mill, review, sap_demo36, seed, source_plan, studio_state as ss
from fabric_backend.infer import plan

GOLDEN = Path(__file__).parent / "golden"
UPDATE = os.environ.get("KRUSGRAPH_UPDATE_GOLDEN") == "1"
AT = "2026-12-13T09:00Z"
LOG = [{"at": "2026-12-14T09:05Z", "step": "dry_run", "what": "dry run, nothing written"}]
SHOP = {"platform": "lakehouse", "source": "demo_lh", "schema": "shop"}

# AP2's cards (guided_build.card) as a dry run of the shop would give them
CARDS = [{"kind": "silver_notebook", "label": "Silver notebook", "name": "shop_silver", "type": "Notebook", "action": "create",
          "badge": "New", "words": "", "definition": "{\"notebook\": \"...\"}"},
         {"kind": "semantic_model", "label": "Semantic model", "name": "shop_model", "type": "SemanticModel",
          "action": "create", "badge": "New", "words": "", "definition": "--- model.tmdl\nmodel Model"},
         {"kind": "report", "label": "Report", "name": "shop_report", "type": "Report", "action": "skip",
          "badge": "Already built", "words": "Built from this plan."}]
BUILT = [{"id": "11111111-1111-1111-1111-111111111111", "name": "shop_model", "type": "SemanticModel",
          "output": "semantic_model", "workspace": "22222222-2222-2222-2222-222222222222"},
         {"id": "33333333-3333-3333-3333-333333333333", "name": "shop_agent", "type": "DataAgent", "output": "data_agent"}]


def _verify(state: str = "verified", fix: str | None = None) -> dict:
    ln = {"item": "shop_model", "kind": "semantic_model", "type": "SemanticModel", "state": state,
          "said": f"shop_model (semantic model): {state}."}
    if state == "differs":
        ln["differences"] = [{"said": "Measure Revenue: the expression differs."}]
        ln["differences_total"] = 1
    if fix:
        ln["fix"] = {"action": fix, "label": "Refresh the model once"}
    return {"label": "A check by rules, not a review by AI.", "summary": "1 item(s)", "lines": [ln]}


def _golden(name: str, state: dict) -> None:
    path = GOLDEN / f"vl4a_studio_state_{name}.json"
    text = ss.dumps(state)
    if UPDATE:
        path.write_text(text, encoding="utf-8")
    assert path.exists(), f"no golden file {path.name}: run with KRUSGRAPH_UPDATE_GOLDEN=1 once"
    assert text == path.read_text(encoding="utf-8"), f"{path.name} changed; regenerate deliberately if that is right"


def _base(schema, execute, source: dict, decisions=None):
    p = plan(schema)
    v = evidence.validate(p, execute, max_items=200)
    rv = review.build(p, plan(schema), source, checks=v, checked_at=AT, decisions=decisions)
    return p, v, rv


@pytest.fixture(scope="module")
def shop():
    return _base(seed.schema("shop"), demo._demo_db(), SHOP)


def _v2(base, **kw):
    p, v, rv = base
    return ss.build(p, rv, validation=v, product=kw.pop("product", "shop"), log=LOG, version=2, **kw)


def _stage(state: dict, sid: str) -> dict:
    return next(s for s in state["stages"] if s["id"] == sid)


def test_goldens(shop):
    _golden("shop", _v2(shop, app_cards=CARDS, built=BUILT, verify=_verify()))
    src = mill.source()
    _golden("mill", _v2(_base(src.schema, src.execute, {"platform": "lakehouse", "source": "mill_lh", "schema": "mill"},
                              [{"item": "rel:sales_orders.bill_to_customer_id>customers", "review": "accepted",
                                "reason": "bill-to is a customer"}]), product="mill"))
    s, execute = sap_demo36.sqlite(indexed=True)
    p, v, rv = _base(s, execute, {"platform": "lakehouse", "source": "sap_lh", "schema": "sap"})
    sp = source_plan.fulfil(source_plan.build("- Revenue per customer\n- Open orders", s, p), s, p, v)
    _golden("sap_demo36", ss.build(p, rv, validation=v, product="sap_demo36", log=LOG, version=2, source_plan=sp))


def test_version_1_is_unchanged_and_still_reads(shop):
    p, v, rv = shop
    one = ss.build(p, rv, validation=v, product="shop")
    assert one["version"] == 1 and "stages" not in one
    for name in ("shop", "mill", "sap_demo36"):
        old = (GOLDEN / f"vl2_studio_state_{name}.json").read_text(encoding="utf-8")
        assert ss.read(old)["version"] == 1
    two = _v2(shop)
    assert ss.read(ss.dumps(two)) == json.loads(ss.dumps(two))
    assert all(s in two for s in ss.SECTIONS_V2)
    for k in ss.SECTIONS:                                # every v1 section is there; the graph only gains fields
        assert k in two
    with pytest.raises(ValueError):
        ss.read({**json.loads(ss.dumps(two)), "stages": None} | {"version": 3})
    broken = json.loads(ss.dumps(two))
    del broken["stages"]
    with pytest.raises(ValueError):
        ss.read(broken)
    with pytest.raises(ValueError):
        ss.build(p, rv, version=7)


def test_same_inputs_same_bytes_and_the_log_does_not_change_the_state_id(shop):
    a, b = _v2(shop, app_cards=CARDS), _v2(shop, app_cards=CARDS)
    assert ss.dumps(a) == ss.dumps(b)
    p, v, rv = shop
    more = ss.build(p, rv, validation=v, product="shop", log=LOG + LOG, version=2, app_cards=CARDS)
    assert more["state_id"] == a["state_id"] and len(more["log"]) == len(a["log"]) + 1


def test_seven_stages_in_order_each_with_a_word_and_a_line(shop):
    st = _v2(shop)
    assert [s["id"] for s in st["stages"]] == [s for s, _ in ss.STAGES]
    for s in st["stages"]:
        assert s["n"] == [x for x, _ in ss.STAGES].index(s["id"]) + 1 and s["of"] == 7
        assert s["word"] == ss.STATUS[s["status"]][1] and s["line"]
        assert s["next"] is not None or s["why"]


def test_key_counts_rule_words_and_personal_columns(shop):
    st = _v2(shop)
    keyed = [n for n in st["graph"]["nodes"] if n["type"] == "table" and n["key"]]
    assert keyed and all(n["key"]["rule_words"] and n["key"]["counted"]["rows"] >= 0 for n in keyed)
    assert all(e["rule_words"] for e in st["graph"]["edges"] if e["type"] == "relationship")
    flagged = [n for n in st["graph"]["nodes"] if n.get("personal")]
    assert flagged and all(set(x) == {"column", "rule"} for n in flagged for x in n["personal"])


# ------------------------------------------------------------------ one test per state of 2.4 --------------------------

def test_not_started_everywhere_before_a_plan():
    st = ss.empty("shop")
    assert {s["status"] for s in st["stages"]} == {"not_started"}
    assert _stage(st, "source")["next"]["action"] == "choose_data"
    assert ss.read(ss.dumps(st))["version"] == 2


def test_proposed_when_nothing_is_counted():
    p = plan(seed.schema("shop"))
    rv = review.build(p, plan(seed.schema("shop")), SHOP)
    st = ss.build(p, rv, version=2)
    s = _stage(st, "plan")
    assert s["status"] == "proposed" and s["next"]["action"] == "check" and "proposed by rules" in s["line"]


def test_checked_and_waits(shop):
    st = _v2(shop)
    assert _stage(st, "plan")["status"] == "checked"
    d = _stage(st, "decisions")
    assert d["status"] == "waits" and d["next"] == {"action": "decide", "label": "Decide 1", "writes": False}


def test_failed_link_gives_a_failed_plan_with_its_reason(shop):
    p, v, rv = shop
    bad = json.loads(json.dumps(rv))
    rel = next(it for it in bad["items"] if it["type"] == "relationship")
    rel["check"] = {"status": "failed", "checked_at": AT, "result": {"rows_with_value": 5824, "orphans": 12}, "verdict": "fails"}
    bad["counts"]["links"]["fails"] = 1
    st = ss.build(p, bad, validation=v, version=2)
    s = _stage(st, "plan")
    assert s["status"] == "failed" and "1 link fail" in s["reason"]


def test_dry_run_ready_and_create_offered(shop):
    st = _v2(shop, app_cards=CARDS)
    s = _stage(st, "dry_runs")
    assert s["status"] == "dry_run_ready" and s["line"] == "3 items, 2 new, 1 already built"
    b = _stage(st, "built")
    assert b["next"] == {"action": "create", "label": "Create 2 items…", "writes": True}
    card = st["dry_runs"][1]
    assert card["tool"] == "create_semantic_model" and card["ref"]["id"] == "def:semantic_model"
    assert "definition" not in json.dumps(st["dry_runs"]).replace('"def:', "")   # never the text, only its reference


def test_waits_for_a_choice_and_needs_a_permission(shop):
    choose = [{**CARDS[1], "action": "choose", "badge": "Waits for your choice"}]
    assert _stage(_v2(shop, app_cards=choose), "dry_runs")["next"]["action"] == "choose_update"
    consent = [{"kind": "data_agent", "name": "shop_agent", "type": "DataAgent", "action": "refuse", "badge": "Not written",
                "consent": {"error": "The data agent needs a permission.", "scope": "DataAgent.ReadWrite.All"}}]
    s = _stage(_v2(shop, app_cards=consent), "dry_runs")
    assert s["status"] == "needs_permission" and "needs a permission" in s["reason"]


def test_built_then_verified(shop):
    built = _v2(shop, app_cards=CARDS, built=BUILT)
    assert _stage(built, "built")["status"] == "built"
    r = _stage(built, "read_back")
    assert r["status"] == "built" and r["next"]["action"] == "verify"
    st = _v2(shop, app_cards=CARDS, built=BUILT, verify=_verify())
    r = _stage(st, "read_back")
    assert r["status"] == "verified" and r["line"] == "1 of 2 read back as the dry run; 1 not read back"
    agent = next(x for x in st["verify"]["items"] if x["kind"] == "data_agent")
    assert agent["state"] == "not checked" and "data agent" in agent["said"]
    assert built["built"][0]["type"] == "SemanticModel" and "id" not in built["built"][0]


def test_differs_after_read_back(shop):
    st = _v2(shop, app_cards=CARDS, built=BUILT, verify=_verify("differs", fix="refresh_model"))
    r = _stage(st, "read_back")
    assert r["status"] == "drift" and r["next"]["action"] == "update_in_place" and "shop_model" in r["reason"]
    assert st["verify"]["items"][0]["differences"] == ["Measure Revenue: the expression differs."]
    assert _stage(st, "built")["next"]["action"] == "refresh_model"


def test_source_changed_is_drift(shop):
    p, v, rv = shop
    snap = json.loads(json.dumps(rv["snapshot"]))
    snap["tables"]["orders"]["columns"]["note"] = "string"
    st = _v2(shop, drift=drift.snapshot_diff(rv["snapshot"], snap))
    s = _stage(st, "source")
    assert s["status"] == "drift" and "1 column added" in s["line"]
    assert st["drift"]["changes"]["columns_added"][0]["column"] == "note"


def test_started_is_said_with_the_tool_s_words(shop):
    started = [{**CARDS[1], "action": "started", "badge": "Started", "words": "Sent once; Fabric is still working on it."}]
    s = _stage(_v2(shop, app_cards=started), "built")
    assert s["status"] == "started" and "Fabric is still working" in s["line"]


def test_a_failed_stage_without_a_reason_is_refused():
    with pytest.raises(ValueError):
        ss.check_stage({"id": "plan", "status": "failed", "word": "Failed", "line": "x", "next": None})
    with pytest.raises(ValueError):
        ss.check_stage({"id": "plan", "status": "nonsense", "next": None})
    with pytest.raises(ValueError):
        ss.check_stage({"id": "plan", "status": "checked", "next": {"action": "delete_item", "writes": False}})
    with pytest.raises(ValueError):
        ss.check_stage({"id": "built", "status": "built", "next": {"action": "create", "writes": False}})


def test_every_next_is_on_the_closed_list(shop):
    states = [_v2(shop), _v2(shop, app_cards=CARDS, built=BUILT, verify=_verify("differs", "refresh_model")), ss.empty()]
    for st in states:
        for s in st["stages"]:
            if s["next"]:
                assert s["next"]["action"] in ss.NEXT_ACTIONS
    assert not any("delete" in a for a in ss.NEXT_ACTIONS)


def test_no_row_value_in_the_state(shop):
    text = ss.dumps(_v2(shop, app_cards=CARDS, built=BUILT, verify=_verify()))
    values = {str(v) for t in seed.rows().values() for r in t for v in r if isinstance(v, str) and len(v) > 3}
    assert not [x for x in values if f'"{x}"' in text]


def test_pure_no_network_and_no_clock(shop, monkeypatch):
    def refuse(*a, **k):
        raise AssertionError("studio_state opened a socket")
    monkeypatch.setattr(socket, "socket", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    import time
    monkeypatch.setattr(time, "time", lambda: (_ for _ in ()).throw(AssertionError("studio_state read the clock")))
    _v2(shop, app_cards=CARDS, built=BUILT, verify=_verify())
    src = (Path(ss.__file__)).read_text(encoding="utf-8")
    for lib in ("requests", "socket", "urllib.request", "sqlite3", "datetime", "time"):
        assert f"import {lib}" not in src
