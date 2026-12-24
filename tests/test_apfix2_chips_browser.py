"""Round APFIX2 (3) (20 December 2026): /app's chips.

- The primary "Next: ..." chip had no icon ("Next: Check", "Next: Decide") while the chip for the same step elsewhere
  has one. A "Next: <step>" chip now gets the icon of the step it goes to, by APFEAT1's own rules on the step's name:
  the tick for Check, the eye for a dry run, the plus for Create, and a new fork for Decide; "Next: Your data" and
  "Next: what now?" have none.
- The agent pane's four suggested questions took one row each in the split view's column, so the box above the
  question pushed it down by four rows. They wrap as chips now: two to a row in that column, each label wrapping
  inside its chip, each still at least 44 px high and inside the pane.

In Chromium (tests/apfix2_chips_browser.js, the hosted app of tests/test_vl6_split_agent.py with every switch on) at
1280 px light (the split view) and 390 px dark, with axe-core and the sideways overflow. Set APFIX2_SHOTS to a folder
to keep the screenshots."""
from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

import pytest

from test_apfeat1_icons import RULES, icon_for
from test_apfeat1_suggest import AGENT_ID
from test_vl6_split_agent import ROOT, TESTS, served, vl4c  # noqa: F401  (VL6's hosted app with every switch on)

SHOTS = os.environ.get("APFIX2_SHOTS", "")
JS = (ROOT / "fabric_backend" / "static" / "app.js").read_text(encoding="utf-8")
CSS = (ROOT / "fabric_backend" / "static" / "studio" / "agent.css").read_text(encoding="utf-8")


@pytest.mark.parametrize("label,kind", [
    ("Next: Check", "check"), ("Next: Decide", "decide"), ("Next: Dry run", "dry_run"), ("Next: Create", "create"),
    ("Next: Your data", None), ("Next: what now?", None), ("Decide", "decide"), ("Back to Decide", "back")])
def test_a_next_chip_has_its_steps_icon(label, kind):
    assert icon_for(label) == kind


def test_the_next_prefix_and_the_decide_rule_are_in_app_js():
    assert "var NEXT = /^next:\\s*/i;" in JS
    assert "String(label || '').trim().replace(NEXT, '')" in JS
    assert ("^decide\\b", "decide") in RULES
    assert re.search(r"decide: 'M[^']+'", JS.split("var ICON_PATHS = {", 1)[1].split("};", 1)[0])


def test_the_suggested_questions_share_rows():
    rule = CSS.split(".agent-chip {", 1)[1].split("}", 1)[0]
    assert "flex: 1 1 " in rule and "min-height: 44px" in rule


# ------------------------------------------------------------------ in Chromium ----------------------------------------

RUNS = [("1280-light", 1280, 900, "light"), ("390-dark", 390, 844, "dark")]


@pytest.fixture(scope="module", params=RUNS, ids=[r[0] for r in RUNS])
def run(request, served):  # noqa: F811
    name, w, h, scheme = request.param
    served["agents"].agents = [{"id": AGENT_ID, "name": "Alpha sales agent"}]
    prefix = []
    if SHOTS:
        Path(SHOTS).mkdir(parents=True, exist_ok=True)
        prefix = [str(Path(SHOTS) / f"APFIX2-chips-{name}")]
    r = subprocess.run(["node", str(TESTS / "apfix2_chips_browser.js"), served["origin"], str(w), str(h), scheme, str(vl4c.AXE_JS)] + prefix,
                       capture_output=True, text=True, timeout=600, cwd=ROOT)
    assert r.returncode == 0, r.stderr[-4000:]
    out = json.loads(r.stdout)
    assert not out.get("fatal"), out.get("fatal")
    out["name"] = name
    return out


def test_browser_each_next_chip_has_its_steps_icon(run):
    nexts = {k: v for k, v in run["chips"].items() if k.startswith("Next: ")}
    assert {"Next: Check", "Next: Decide", "Next: Dry run"} <= set(nexts), list(run["chips"])
    assert {k: v["icon"] for k, v in nexts.items()} == {k: icon_for(k) for k in nexts}
    assert all(v["first"] for k, v in nexts.items() if v["icon"])        # before the label, hidden from screen readers
    for label, v in run["chips"].items():                                # and every other chip as APFEAT1's rules say
        assert v["icon"] == icon_for(label), (label, v)


def test_browser_the_suggested_questions_wrap_as_chips(run):
    s = run["suggest"]
    assert len(s["chips"]) == 4
    assert s["inside"] and s["minHeight"] >= 44, s
    if run["name"].startswith("1280"):                                   # the split view's column
        assert s["rows"] == 2, s                                         # it was 4: one row each


def test_browser_axe_and_no_sideways_scroll(run):
    assert run["errors"] == []
    assert [(k, v) for k, v in run["axe"].items() if v] == []
    assert [(k, v) for k, v in run["overflow"].items() if v > 0] == []
