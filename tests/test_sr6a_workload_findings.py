"""Round SR6a: the SAP findings on the workload's Decide screen, the engine's part.

The workload's Check (POST /workload/v1/check, workload_api.run_check) counts the SAP process flow beside the keys and
links, as review_plan's hosted check does, so the findings F3, F4 and F7 reach review.json next to D3, D5, C1, C3-1 and
C4. The flow has its own budget of statements (FLOW_MAX_QUERIES); when it runs out the flow is "not counted" and the last
count of its findings is carried, with the person's decision. A decision on a finding (sap:<rule>:<subject>) survives
/review and /check. A plan without VBAP and VBFA is checked as before. The editor's fixture (sr6aFindings.fixture.json)
is what the engine writes on the synthetic SAP demo."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from fabric_backend import sap_demo36, workload_api as W
from fabric_backend import server as S

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "workload" / "Workload" / "app" / "items" / "ModelItem" / "sr6aFindings.fixture.json"
REQ = {"workspace": "w", "source": "lh", "schema": "sap", "source_name": "lh", "decisions": [], "previous": None,
       "keys": None, "confirmed": None}
F3 = "sap:F3:posted"
D3 = "sap:D3:sap_vbak.MANDT+KUNNR>sap_kna1"


@pytest.fixture(scope="module")
def demo():
    return sap_demo36.rules_sqlite()


@pytest.fixture()
def wired(demo, monkeypatch):
    monkeypatch.setattr(W, "_connect", lambda req: demo)
    return demo


def _check(review, max_items=5):
    return W.run_check({**REQ, "review": review, "max_items": max_items})


def _rules(review) -> list[str]:
    return [f["rule"] for f in review.get("findings", [])]


@pytest.fixture(scope="module")
def checked(demo):
    with pytest.MonkeyPatch.context() as m:
        m.setattr(W, "_connect", lambda req: demo)
        first = W.run_review(dict(REQ))
        return first, _check(first["review"])


def test_count_flow_runs_on_sap_plans_only_and_within_its_budget(demo):
    s, ex = demo
    p = S._hosted_plan(s, None, None, ex)
    r = W.count_flow(p, ex)
    assert 0 < r["queries"] <= W.FLOW_MAX_QUERIES and {x["rule"] for x in r["staircase"]} == {"F1", "F2", "F3"}
    cut = W.count_flow(p, ex, budget=3)
    assert cut == {"not_counted": W.FLOW_NOT_COUNTED, "queries": 3}
    assert W.count_flow(p, ex, budget=0)["not_counted"] == W.FLOW_NOT_COUNTED
    from fabric_backend.schema import Schema
    from fabric_backend.infer import plan
    shop = plan(Schema.from_information_schema([("dbo", "orders", "order_id", "int", 1), ("dbo", "orders", "customer_id", "int", 2)],
                                               schema="dbo"))
    assert W.count_flow(shop, lambda sql: []) is None


def test_the_review_has_no_flow_findings_and_check_adds_f3_f4_f7(checked):
    first, out = checked
    assert _rules(first["review"]) == ["D3", "D5", "C1", "C3-1", "C4"]           # /review counts no flow
    assert _rules(out["review"]) == ["D3", "F3", "F4", "F4", "F7", "D5", "C1", "C3-1", "C4"]
    assert out["sap_flow"]["counted"] is True and out["sap_flow"]["queries"] <= W.FLOW_MAX_QUERIES
    assert all(f["review"] == "proposed" and f["number"] > 0 for f in out["review"]["findings"])
    assert "Nothing was created" in out["note"]


def test_the_editor_fixture_is_what_the_engine_writes(checked):
    _, out = checked
    shown = json.loads(FIXTURE.read_text(encoding="utf-8"))["findings"]
    keep = ("id", "rule", "sentence", "number", "source", "choices", "review")
    assert [{k: f.get(k) for k in keep} for f in shown] == [{k: f.get(k) for k in keep} for f in out["review"]["findings"]]


def test_a_decision_on_a_finding_survives_review_and_check(checked, wired):
    _, out = checked
    review = json.loads(json.dumps(out["review"]))
    for f in review["findings"]:                                    # what the editor's decideFinding writes
        if f["id"] == D3:
            f["review"] = "accepted"
        if f["id"] == F3:
            f["review"] = "rejected"
    again = W.run_review({**REQ, "previous": review})["review"]
    by = {f["id"]: f for f in again["findings"]}
    assert by[D3]["review"] == "accepted" and by[F3]["review"] == "rejected"
    assert "carried" in by[F3]                                      # /review counts no flow: the last count is kept
    rechecked = {f["id"]: f for f in _check(again)["review"]["findings"]}
    assert rechecked[D3]["review"] == "accepted" and rechecked[F3]["review"] == "rejected" and "carried" not in rechecked[F3]
    # a decision sent with /review, as the MCP tool takes it, is applied too
    sent = W.run_review({**REQ, "previous": review, "decisions": [{"item": D3, "review": "rejected"}]})["review"]
    assert next(f for f in sent["findings"] if f["id"] == D3)["review"] == "rejected"


def test_a_flow_cut_by_its_budget_carries_the_last_count_and_the_decision(checked, wired, monkeypatch):
    _, out = checked
    review = json.loads(json.dumps(out["review"]))
    next(f for f in review["findings"] if f["id"] == F3)["review"] = "accepted"
    orig = W.count_flow
    monkeypatch.setattr(W, "count_flow", lambda p, e: orig(p, e, budget=2))
    cut = _check(review)
    assert cut["sap_flow"] == {"counted": False, "queries": 2, "not_counted": W.FLOW_NOT_COUNTED}
    by = {f["id"]: f for f in cut["review"]["findings"]}
    assert by[F3]["review"] == "accepted" and by[F3]["carried"]
    assert _rules(cut["review"]).count("F4") == 2


def test_accepting_every_key_leaves_the_findings(checked, wired):
    _, out = checked
    review = json.loads(json.dumps(out["review"]))
    decisions = [{"item": it["id"], "review": "accepted"} for it in review["items"]]
    after = W.run_review({**REQ, "previous": review, "decisions": decisions})["review"]
    assert all(f["review"] == "proposed" for f in after["findings"])
