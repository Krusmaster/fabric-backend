"""DEC1: the document links (document_links.py, rounds DL1, DL2 and XL2) on the Krusgraph item's Decide step.

The editor's card (workload/Workload/app/items/ModelItem/MatchesView.tsx, documentLinkWords.ts) draws what Check writes
into the review file's `document_links`, and a tap there changes only that item's `review` in the review file (no
`dlink:` decision is sent), as for the links between schemas. What must hold, on synthetic rows only:
- the editor's fixture (workload/scripts/build_dlink_fixture.py) is what the engine writes today, and the demo part of
  it is exactly what Check puts in the review file;
- a link the editor marked accepted is carried by the next review and Check and builds its bridge in the dry run;
- a finding marked accepted in the review file (an editor that skipped its own rule, or a hand-edited file) builds
  nothing and goes back to proposed: the engine decides what is offered, not the editor.

Salesforce, Infor M3 and Oracle E-Business Suite are trademarks of their owners; Krusgraph is independent.
"""
from __future__ import annotations

import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest
from fixtures import multi_system as F

from fabric_backend import workload_api as W

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "workload" / "Workload" / "app" / "items" / "ModelItem" / "dec1DocumentLinks.fixture.json"
D1_ORDER = "dlink:sfdc.Order.OrderReferenceNumber>m3.OOHEAD.ORNO"
D0_OPP = "dlink:sfdc.Opportunity.M3_Order_No__c>m3.OOHEAD.ORNO"
BASE = {"workspace": F.WORKSPACE_ID, "source": F.LAKEHOUSE, "source_name": F.LAKEHOUSE, "schema": F.SCHEMA}
OUTS = [{"kind": "gold_views", "name": "dec1_gold"}]


@pytest.fixture
def fixture_api(monkeypatch):
    monkeypatch.setattr(W, "token_scopes", lambda: None)
    F.install(monkeypatch)
    yield
    assert F.WRITES == []


def _checked() -> dict:
    rv = W.run_review(W.review_request(BASE))
    return W.run_check(W.check_request({**BASE, "review": rv["review"], "max_items": 200}))


def _tapped(review: dict, item: str, status: str) -> dict:
    """What the editor's decideDocumentLink writes: the item's review, nothing else (and no decision sent)."""
    out = copy.deepcopy(review)
    for m in out["document_links"]:
        if m["id"] == item:
            m["review"], m["reason"] = status, ""
    return out


def test_the_editor_s_fixture_is_current():
    r = subprocess.run([sys.executable, "workload/scripts/build_dlink_fixture.py", "--check"], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_the_fixture_s_demo_is_what_check_writes_into_the_review_file(fixture_api):
    shown = json.loads(FIXTURE.read_text(encoding="utf-8"))
    c = _checked()
    assert c["review"]["document_links"] == shown["demo"]
    assert c["document_links"]["summary"]["line"] == shown["summary_line"]
    for k in ("below", "few"):                                          # XL2's two sides, counts and rank labels only
        assert shown[k]["companies"]["column"] == "CONO"
        assert all(x["company"].startswith("CONO company ") for x in shown[k]["companies"]["companies"])
    assert shown["below"]["offer"] == "finding" and shown["below"]["companies"]["below"] == ["CONO company 2"]
    assert shown["few"]["offer"] == "accept" and shown["few"]["companies"]["below"] == []


def test_an_accept_kept_in_the_review_file_is_carried_and_builds_its_bridge(fixture_api):
    c = _checked()
    review = _tapped(c["review"], D1_ORDER, "accepted")
    again = W.run_review(W.review_request({**BASE, "previous": review}))
    assert again["document_links"]["accepted"] == [D1_ORDER]
    checked = W.run_check(W.check_request({**BASE, "review": again["review"], "max_items": 200}))
    assert checked["document_links"]["accepted"] == [D1_ORDER]
    dry = W.run_build_many(W.build_request({**BASE, "review": checked["review"], "outputs": OUTS, "dry_run": True}))
    assert dry["document_links"]["builds"] == ["gold.link_sfdc_order_m3_order"]


def test_a_finding_marked_accepted_in_the_review_file_builds_nothing_and_goes_back(fixture_api):
    c = _checked()
    forged = _tapped(c["review"], D0_OPP, "accepted")
    dry = W.run_build_many(W.build_request({**BASE, "review": forged, "outputs": OUTS, "dry_run": True}))
    assert dry["document_links"]["built"] == []
    again = W.run_review(W.review_request({**BASE, "previous": forged}))
    item = next(m for m in again["review"]["document_links"] if m["id"] == D0_OPP)
    assert item["review"] == "proposed" and again["document_links"]["accepted"] == []
