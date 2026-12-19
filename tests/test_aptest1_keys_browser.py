"""Round APTEST1: the whole path of /app with the keyboard only, at 360 px, in Chromium (tests/aptest1_keys_browser.js),
with AP2's hosted app (tests/test_ap2_browser.py's `served`: the synthetic SAP demo and an in-memory Fabric).

APPOL1's keyboard runs (tests/test_appol1_app_browser.py) press the buttons with Tab and Enter but open the disclosures
by focusing them from the script, and run at 390 px and 1280 px. This walk focuses nothing itself: every control,
the disclosures too, is reached with Tab / Shift+Tab from where the focus is, and pressed with Enter; the confirm
dialog is closed with Escape once, with Cancel once, and then confirmed. Start over at the end.

Checked at each step: no console error and no failed request; after each answer the focus is on the next buttons (or
on the newest decision card's, or in the dialog), never left on the page's body; nothing scrolls sideways and no box
in the chat reaches past either edge of a 360 px window (a table or a definition scrolls inside its own region, which
itself fits); the confirm dialog takes the focus to its heading, Tab stays inside it, and Escape gives the focus back
to Create. Light with motion, and dark with prefers-reduced-motion.

Screenshots: set APTEST1_SHOTS to a folder to keep them (one per step and run)."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

from test_ap2_browser import TESTS, served  # noqa: F401  (AP2's hosted app on localhost)

STEPS = ["workspace", "chosen", "check", "check-open", "decide", "decided", "dry-run", "places", "lakehouses",
         "dry-run-build", "definition", "confirm", "cancelled", "verified", "verified-open", "again"]
# (name, width, height, scheme, reduced motion)
RUNS = [("360-light-motion", 360, 740, "light", "0"), ("360-dark-reduce", 360, 740, "dark", "1")]


@pytest.fixture(scope="module", params=RUNS, ids=[r[0] for r in RUNS])
def run(request, served):  # noqa: F811
    name, w, h, scheme, reduce = request.param
    served["fresh"]()
    shots = os.environ.get("APTEST1_SHOTS", "")
    prefix = ""
    if shots:
        Path(shots).mkdir(parents=True, exist_ok=True)
        prefix = str(Path(shots) / f"APTEST1-keys-{name}")
    r = subprocess.run(["node", str(TESTS / "aptest1_keys_browser.js"), served["origin"], str(w), str(h), scheme, reduce, prefix],
                       capture_output=True, text=True, timeout=600, cwd=TESTS.parent)
    assert r.returncode == 0, r.stderr[-4000:]
    out = json.loads(r.stdout)
    # APTEST1: a walk that broke off says where, in every test that uses it (under xdist each worker walks on its own)
    assert not out.get("fatal"), out.get("fatal")
    if os.environ.get("APTEST1_PRINT"):
        print(json.dumps(out, indent=1))
    return out


def test_the_whole_path_is_walked_with_the_keyboard_only(run):
    assert not run.get("fatal"), run.get("fatal")
    assert [x["where"] for x in run["steps"]] == STEPS
    assert run["errors"] == [] and run["failed"] == []
    assert "Checked by rules, not by AI" in run["log"]
    labels = [b.split("\n")[0] for b in run["buttons"]]
    assert "demo" in labels and not any(b.startswith("Continue with") for b in labels)   # Start over: afresh, as APPOL1 has it
    # every disclosure of the check, opened from the keyboard: the map, and since APPAR2 (2) "What I read"
    assert run["mapOpen"] == run["mapDetails"] >= 2 and run["definitionOpen"] == 1 and run["verifyOpen"] >= 1


def test_after_each_answer_the_focus_is_on_the_next_buttons(run):
    where = {x["where"]: x["focus"]["where"] for x in run["steps"]}
    assert [w for w, f in where.items() if f == "body" and w != "workspace"] == []      # the first step: the page just opened
    for w in ("chosen", "check", "decided", "dry-run", "places", "lakehouses", "dry-run-build", "cancelled", "verified", "again"):
        assert where[w] == "input", (w, run["steps"])
    assert where["decide"] == "decision"                                     # the open decision's own buttons
    # a button is a few Tabs away from where the focus was left, never a walk through the whole log
    assert max(t for _, key, t, tag in run["presses"] if tag == "BUTTON") <= 12, run["presses"]


def test_the_confirm_dialog_keeps_the_focus_and_gives_it_back(run):
    d = run["dialog"]
    assert d["first"]["where"] == "dialog" and d["first"]["tag"] == "H2", d
    assert all(t["where"] in ("dialog", "body") for t in d["tabs"]), d       # modal: body is the browser's own bar
    assert [t["text"] for t in d["tabs"][:2]] == ["Cancel", "Yes, create them"], d
    assert d["afterEscape"]["where"] == "input" and d["afterEscape"]["text"].startswith("Create these"), d


def test_nothing_reaches_past_the_edge_of_a_360px_window(run):
    assert [(x["where"], x["overflow"]) for x in run["steps"] if x["overflow"] > 0] == []
    assert [(x["where"], o) for x in run["steps"] for o in x["outside"]] == []


def test_each_step_is_read_once_the_page_has_settled(run):
    # tests/app_settle.js: no bubble caught mid-rise (the colours axe reads elsewhere), no finite animation running
    assert [(x["where"], x["rising"], x["running"]) for x in run["steps"] if x["rising"] or x["running"]] == []
