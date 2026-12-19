"""Round APPOL3 (3) (18 December 2026): an answer in /app's agent pane can be read in the split view (experimental, as
the pane: KRUSGRAPH_AGENT_PANE with the studio view and the split). From 1100 px the pane's form was sticky at the
bottom of the chat column. With the suggested questions in it (APFEAT1) the form is about 480 px high, more than the
room above it at 1280 x 900, so it lay over the pane's text and over every answer: a question was asked and nothing
could be read. Now the answers scroll in their own row above the form (a named list a keyboard can focus and scroll),
the form is in the flow, and once a question is asked the "Questions to start with" step aside in the split view.
Below 1100 px the pane is as long as its content, as before, and keeps the suggestions.

In Chromium (tests/appol3_pane_browser.js; VL6's hosted app with a fake data agent) at 1280 x 900 light, 1280 x 720
dark and 390 px dark: after each of four questions the newest answer is in view with nothing over it and, at 900 px,
the question box in view under it (at 720 px a long answer starts in view and the list scrolls); the pane's text is not covered while there is no answer; the list takes the focus and the
keyboard scrolls it; axe-core (WCAG 2.1 A and AA); no sideways scroll. Set APPOL3_SHOTS to keep the screenshots."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

from test_vl6_split_agent import AGENT_ID, ROOT, TESTS, served, vl4c  # noqa: F401  (VL6's hosted app with every switch on)

SHOTS = os.environ.get("APPOL3_SHOTS", "")
CSS = (ROOT / "fabric_backend" / "static" / "studio" / "agent.css").read_text(encoding="utf-8")
RUNS = [("1280-light", 1280, 900, "light"), ("1280x720-dark", 1280, 720, "dark"), ("390-dark", 390, 844, "dark")]


def test_the_form_is_not_sticky_and_the_answers_scroll():
    split = CSS.split("/* in the split view", 1)[1].split("@media", 1)[0]
    assert "position: sticky" not in split
    assert ".kg-split > .app-chat > .agent-pane > .agent-answers { min-height: 0; overflow-y: auto;" in split
    assert ".agent-answers:not(:empty) ~ .agent-form .agent-suggest { display: none }" in split


@pytest.fixture(scope="module", params=RUNS, ids=[r[0] for r in RUNS])
def run(request, served):  # noqa: F811
    name, w, h, scheme = request.param
    served["agents"].agents = [{"id": AGENT_ID, "name": "Alpha sales agent"}]
    prefix = []
    if SHOTS:
        Path(SHOTS).mkdir(parents=True, exist_ok=True)
        prefix = [str(Path(SHOTS) / f"APPOL3-pane-{name}")]
    r = subprocess.run(["node", str(TESTS / "appol3_pane_browser.js"), served["origin"], str(w), str(h), scheme, str(vl4c.AXE_JS)] + prefix,
                       capture_output=True, text=True, timeout=600, cwd=ROOT)
    assert r.returncode == 0, r.stderr[-4000:]
    out = json.loads(r.stdout)
    assert not out.get("fatal"), out.get("fatal")
    out["width"], out["height"] = w, h
    return out


def test_browser_before_a_question_the_panes_text_is_not_covered(run):
    assert run["errors"] == []
    assert run["split"] is (run["width"] >= 1100)
    e = run["empty"]
    assert e["ledeSeen"] and e["suggest"] and e["chips"] == 4
    assert e["tabindex"] == "0" and e["label"] == "Answers from the data agent"


def test_browser_every_answer_can_be_read_and_the_question_box_is_under_it(run):
    turns = run["turns"]
    assert [t["turns"] for t in turns] == [1, 2, 3, 4]
    assert [t["kind"] for t in turns] == ["answer", "consent", "answer", "answer"]
    tall = run["height"] >= 900
    for t in turns:
        # nothing lies over the newest answer: all five points at 900 px; in a 720 px window the row is 200 px, so a
        # long answer starts in view (its top and its middle) and the list scrolls to its end
        assert t["seen"] == 5 if (tall or run["width"] < 1100) else t["seen"] >= 3, t
        assert t["form"] != "sticky"
        if run["width"] >= 1100:
            assert t["top"] >= t["paneTop"], t
            assert t["listOverflow"] == "auto" and not t["suggest"], t           # the suggestions step aside in the column
            if tall:
                assert t["bottom"] <= t["boxTop"], t                  # above the question box
        else:
            assert t["suggest"], t                                    # below the split the pane keeps them
    if run["width"] >= 1100:
        assert turns[-1]["listScrolls"]                               # four turns are more than the row: it scrolls
    if run["width"] >= 1100 and tall:
        assert all(t["boxBottom"] <= t["window"] for t in turns), turns     # the question box stays in view


def test_browser_the_answers_take_the_focus_and_the_keyboard_scrolls_them(run):
    assert "agent-answers" in run["focus"]["cls"]
    assert not run["focus"]["outline"].startswith("none") and not run["focus"]["outline"].endswith(" 0px"), run["focus"]
    if run["width"] >= 1100:
        assert run["keys"]["before"] > 0 and run["keys"]["after"] == 0, run["keys"]


def test_browser_axe_and_no_sideways_scroll(run):
    assert set(run["axe"]) == {"empty", "answer", "four"}
    assert [(k, v) for k, v in run["axe"].items() if v] == []
    assert [(k, v) for k, v in run["overflow"].items() if v > 0] == []
