"""WB4 (20 Nov 2026): the analysis pack in the Krusgraph item. POST /workload/v1/analysis runs analysis_plan
(round AP2) on the item's reviewed plan, read-only, and only after the check has passed for a key or link. On the
24-month synthetic SAP sample (sap_sd, the e2e engine's `sap` scenario) it ranks A7 and A3 ready with their notebooks,
A8 partial without one, and says what the not-ready analyses need. On the shop schema it says there is nothing SAP to
rank. Synthetic data and the Fabric and SQL doubles only."""
from __future__ import annotations

import json

import pytest

from test_w13_workload_e2e import client, src  # noqa: F401  (the e2e engine's fixture)

from fabric_backend import workload_api as W


def _checked(post, gs, schema):
    r = post("/review", src(gs, schema))
    assert r.status_code == 200, r.text
    c = post("/check", {**src(gs, schema), "review": r.json()["review"]})
    assert c.status_code == 200, c.text
    return r.json()["review"], c.json()["review"]


@pytest.fixture()
def sap(client):  # noqa: F811
    tc, post, gs = client
    tc.post("/e2e/scenario", json={"name": "sap"})
    reviewed, checked = _checked(post, gs, "sap_sd")
    return tc, post, gs, reviewed, checked


def test_nothing_is_ranked_before_the_check(sap):
    tc, post, gs, reviewed, _ = sap
    before = len(tc.get("/e2e/log").json()["fabric_calls"])
    out = post("/analysis", {**src(gs, "sap_sd"), "review": reviewed}).json()
    assert out["recommendations"] == [] and out["waiting"].startswith("Check against the rows first")
    assert len(tc.get("/e2e/log").json()["fabric_calls"]) == before          # not even a read of Fabric


def test_the_answer_reads_only(sap):
    tc, post, gs, _, checked = sap
    import sys
    mod = sys.modules["pyodbc"]
    mod.ddl.clear()
    before = len(tc.get("/e2e/log").json()["fabric_calls"])
    post("/analysis", {**src(gs, "sap_sd"), "review": checked})
    assert mod.ddl == [] and tc.get("/e2e/log").json()["created"] == []
    calls = tc.get("/e2e/log").json()["fabric_calls"][before:]
    assert calls and all(c.startswith("get ") for c in calls)               # Fabric only read


def test_the_shop_schema_has_nothing_sap_to_rank(client):  # noqa: F811
    tc, post, gs = client
    _, checked = _checked(post, gs, "shop")
    out = post("/analysis", {**src(gs, "shop"), "review": checked}).json()
    assert out["applies"] is False and out["recommendations"] == [] and "No SAP order-to-cash tables" in out["words"]


def test_bad_input_is_refused(client):  # noqa: F811
    tc, post, gs = client
    assert post("/analysis", src(gs)).status_code == 400                     # no review
    assert post("/analysis", {**src(gs), "review": []}).status_code == 400


def test_the_route_is_never_a_write_for_billing():
    from fabric_backend import billing
    assert billing.route_writes("analysis", {"dry_run": False}) is False


def test_proven_follows_the_editors_rule():
    passed = {"type": "key", "review": "open", "check": {"status": "passed"}}
    assert W.analysis_proven({"items": [passed]})
    assert not W.analysis_proven({"items": [{**passed, "review": "rejected"}]})
    assert not W.analysis_proven({"items": [{**passed, "check": {"status": "failed"}}]})
    assert not W.analysis_proven({"items": []})
