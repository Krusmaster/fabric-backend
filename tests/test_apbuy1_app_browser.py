"""Round APBUY1: a Create refused for want of a plan in /app, clicked through in Chromium (tests/apbuy1_app_browser.js)
at a desktop width and at 390 px. AP2's hosted app (tests/test_ap2_browser.py: the synthetic SAP demo, an in-memory
Fabric); the write decision (guided_app.write_refusal) is a double that refuses the confirm and the first "Check again"
(the purchase still pending) and allows the second (the subscription active).

Checked: the step "Start the free month to build this" with the offer link (a new tab, noopener noreferrer), who can
buy and the note to copy; the focus on the step's heading; Check again while pending says "not active yet"; Check again
once active shows the same dry run with its Create button; nothing written to Fabric; no token in the page; nothing
scrolls sideways at 390 px. Without Chromium: tests/test_apbuy1_app_subscribe.py."""
from __future__ import annotations

import json
import subprocess

import pytest

from test_ap2_browser import TESTS, served  # noqa: F401  (AP2's hosted app on localhost)
from fabric_backend import guided_app

OFFER = "https://marketplace.microsoft.com/product/example.krusgraph-test"
RUNS = [("desktop", 1280, 900), ("390", 390, 844)]


@pytest.fixture(scope="module", params=RUNS, ids=[r[0] for r in RUNS])
def run(request, served):  # noqa: F811
    name, w, h = request.param
    fabric = served["fresh"]()
    mp = pytest.MonkeyPatch()
    seen = []

    def refusal(tid, oid, kinds=()):
        seen.append(tid)
        if len(seen) <= 2:
            return {"error": "Creating in Fabric needs your organisation's Krusgraph subscription. Nothing was created "
                             "or changed.", "kind": "upgrade", "upgrade_url": OFFER, "hint": ""}
        return None
    mp.setattr(guided_app, "write_refusal", refusal)
    mp.setenv("KRUSGRAPH_MARKETPLACE_OFFER_URL", OFFER)
    try:
        r = subprocess.run(["node", str(TESTS / "apbuy1_app_browser.js"), served["origin"], str(w), str(h)],
                           capture_output=True, text=True, timeout=300, cwd=TESTS.parent)
    finally:
        mp.undo()
    assert r.returncode == 0, r.stderr[-4000:]
    out = json.loads(r.stdout)
    out["token"], out["fabric"], out["refusals"] = served["token"], fabric, len(seen)
    return out


def test_the_refused_create_shows_one_step_to_the_free_month(run):
    assert not run.get("fatal"), run.get("fatal")
    assert run["errors"] == []
    assert "Start the free month to build this" in run["step"] and run["focus"] == "Start the free month to build this"
    assert "Who can buy" in run["step"] and "usually not every user" in run["step"]
    assert run["link"] == OFFER and run["target"] == "_blank" and run["rel"] == "noopener noreferrer"
    assert OFFER in run["note"] and "free month" in run["note"]
    assert run["buttons"][0] == "Check again" and "Back to Decide" in run["buttons"]


def test_check_again_pending_then_active_shows_the_same_dry_run_again(run):
    assert "not active for your organisation yet" in run["pending"]
    assert "subscription is active" in run["again"] and any(x.startswith("Create these") for x in run["createAgain"])
    assert run["refusals"] == 3 and run["fabric"].created() == []           # nothing written to Fabric


def test_no_token_and_nothing_scrolls_sideways(run):
    assert run["token"] not in run["html"] and "Bearer" not in run["html"]
    assert all(x <= 0 for x in run["overflow"])
