"""Round APFIX2 (20 December 2026): /app's Decide, dry run and Create say each thing once and say what happened.

- Create's progress line ended "Done: 6 of 6 sent." even when every item failed and nothing was written. It now ends
  with what happened: "Finished: 0 of 6 written; 6 not written." (and "already built" or "started, not known yet" for
  the items that are neither).
- The dry run said where it builds twice: "The dry run: 6 items would be written in build › build_lh." and right
  under it "Builds in: build › build_lh". The place is said once, on the "Builds in" line.
- At Decide an answered decision was said on its card ("Decided by you: Accepted") and again in a list under the
  cards ("sap_vbap.MANDT+VBELN → sap_vbak: accepted; ..."). The list keeps only a decision that has no card there.
- The review file's busy bubble goes once the file is in (APPOL4's rule): checked here in app.js, as it already is.

The server's answers through /app/api/step and /app/api/build (tests/test_ap2_guided_build.py's app); the page in
Chromium (tests/apfix2_once_browser.js, the hosted app of tests/test_appol1_app_browser.py) at 1280 px light and 390 px
dark, with axe-core and the sideways overflow. Set APFIX2_SHOTS to a folder to keep a screenshot per step."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

pytest.importorskip("jwt")

import ap1_support as s  # noqa: E402
from test_ap2_guided_build import CH, ITEM, app, dry, keys  # noqa: E402,F401  (AP2's app: the SAP demo, Fabric in memory)
from test_appol1_app_browser import AXE_JS, TESTS, served  # noqa: E402,F401

SHOTS = os.environ.get("APFIX2_SHOTS", "")
JS = (TESTS.parent / "fabric_backend" / "static" / "app.js").read_text(encoding="utf-8")


# ------------------------------------------------------------------ the server's answers -------------------------------

def test_an_answered_decision_is_said_on_its_card_and_not_again_under_the_cards(app):
    c = app[0]
    after = s.step(c, {**CH, "step": "decide", "decide": {"item": ITEM, "review": "accepted"}}).json()
    (card,) = after["decisions"]
    assert card["decided"] == "Decided by you: Accepted"
    assert "decided" not in after, after.get("decided")       # it was ["sap_vbap.MANDT+VBELN → sap_vbak: accepted; ..."]


def test_a_decision_without_a_card_here_is_still_listed(monkeypatch):
    from fabric_backend import guided_app
    out = {"stage": "decide", "step": {"key": "decide"}, "decided": ["a.b_id → b: accepted; the next steps use this link.",
                                                                     "Match crm.customers → erp.kunde: accepted; the next steps combine the sources on it."]}
    monkeypatch.setattr("fabric_backend.guided_build.decisions_view", lambda o: [
        {"item": "rel:a.b_id>b", "what": "a.b_id → b", "decided": "Decided by you: Accepted", "state": "accepted", "options": []}])
    v = guided_app.view(out)
    assert v["decided"] == ["Match crm.customers → erp.kunde: accepted; the next steps combine the sources on it."]
    assert guided_app._decided_head("rel:a.b_id>b") == "a.b_id → b: "
    assert guided_app._decided_head("match:crm.customers>erp.kunde") == "Match crm.customers → erp.kunde: "


def test_the_dry_run_says_where_it_builds_once(app):
    s.step(app[0], {**CH, "step": "decide", "decide": {"item": ITEM, "review": "accepted"}})
    v = dry(app[0])
    assert v["target"]["line"] == "build › build_lh"
    assert v["say"] == "The dry run: 6 items would be written. Nothing is created yet."
    assert v["target"]["line"] not in v["say"]


def test_the_review_files_busy_bubble_goes_when_the_file_is_in():
    body = JS.split("function reviewFile() {", 1)[1].split("\n  }\n", 1)[0]
    assert "settle(reading, v.error ? 'The review file did not come back.' : '');" in body
    assert "is ready" not in body


# ------------------------------------------------------------------ in Chromium ----------------------------------------

RUNS = [("1280-light", 1280, 900, "light"), ("390-dark", 390, 844, "dark")]


@pytest.fixture(scope="module", params=RUNS, ids=[r[0] for r in RUNS])
def run(request, served):  # noqa: F811
    name, w, h, scheme = request.param
    served["fresh"]()
    prefix = []
    if SHOTS:
        Path(SHOTS).mkdir(parents=True, exist_ok=True)
        prefix = [str(Path(SHOTS) / f"APFIX2-once-{name}")]
    r = subprocess.run(["node", str(TESTS / "apfix2_once_browser.js"), served["origin"], str(w), str(h), scheme, str(AXE_JS)] + prefix,
                       capture_output=True, text=True, timeout=600, cwd=TESTS.parent)
    assert r.returncode == 0, r.stderr[-4000:]
    out = json.loads(r.stdout)
    assert not out.get("fatal"), out.get("fatal")
    return out


def test_browser_when_every_create_fails_the_progress_says_none_was_written(run):
    assert run["status"] == "Finished: 0 of 6 written; 6 not written.", run["status"]
    assert run["badges"] == ["Not written"] * 6
    assert "0 of 6 items in Fabric." in run["after"], run["after"]
    assert run["phase"] == "not_built"


def test_browser_the_dry_run_says_where_it_builds_once(run):
    d = run["dry"]
    assert d["line"] == "The dry run: 6 items would be written. Nothing is created yet."
    assert d["text"].count(d["target"]) == 1, d["text"]


def test_browser_decide_says_an_answered_decision_once(run):
    d = run["decide"]
    assert d["lists"] == 0 and d["badges"] == ["Decided by you: Accepted"]
    assert d["text"].count("sap_vbak: accepted") == 0, d["text"]
    assert ["Decisions", "1 recorded"] in d["sofar"], d["sofar"]          # "Your choices so far" counts the card's decision


def test_browser_axe_and_no_sideways_scroll(run):
    assert run["errors"] == []
    assert list(run["axe"]) == ["decided", "dry-run", "none-written"]
    assert [(k, v) for k, v in run["axe"].items() if v] == []
    assert [(k, v) for k, v in run["overflow"].items() if v > 0] == []
