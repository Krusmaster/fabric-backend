"""Round APPAR2 (18 December 2026): question chips under /app's answers. Under the check: "What was counted?" (the map
with each link counted against the rows), "The rules behind the links" (when the check has rule words) and "What can you
read?" (a fixed line, guided_app.READS, with the place the person chose). Under Decide: "Why is this link unsure?" (the
first open card's counts and rule). Under the dry run: "Where will it build, and why?", "What is in the semantic model?"
and "What can the data agent read?" (each item's own definition). Under verify_build: "What was compared?" (item by
item). A chip opens the disclosure that answers it, scrolls it into view and moves the focus there; it asks the server
nothing and adds no bubble and no text of its own (no model, no invented answer).

Without a browser: the chips are built with DOM calls and textContent, never markup; READS says only what the check
reads and that it changes nothing, and none of the banned words.

In Chromium (tests/appar2_ask_browser.js, tests/test_appol1_app_browser.py's hosted app with an in-memory Fabric) at 1280 px light with the mouse
and at 390 px dark with reduced motion and the keyboard only: every chip's aria-controls names its disclosure,
aria-expanded goes from false to true with it, the focus lands on the disclosure's summary (or the card's evidence),
the target is in view and below the sticky head, the number of bubbles is unchanged, axe-core finds no WCAG 2.1 A/AA
violation, chips are at least 44 px high and nothing scrolls sideways."""
from __future__ import annotations

import json
import os
import subprocess

import pytest

from fabric_backend import guided_app
from test_appol1_app_browser import AXE_JS, TESTS, served  # noqa: F401  (APPOL1's hosted app with an in-memory Fabric)

ROOT = TESTS.parent

SHOTS = os.environ.get("APPAR2_SHOTS", "")             # a folder for screenshots, when set
JS = (ROOT / "fabric_backend" / "static" / "app.js").read_text(encoding="utf-8")
CSS = (ROOT / "fabric_backend" / "static" / "app.css").read_text(encoding="utf-8")


def _fn(name: str) -> str:
    return JS.split(f"function {name}(", 1)[1].split("\n  }\n", 1)[0]


def test_the_chips_are_dom_calls_and_ask_nothing():
    body = _fn("asks")
    assert "innerHTML" not in body and "fetch(" not in body and "run(" not in body and "api(" not in body
    assert "'aria-controls': t.id" in body and "aria-expanded" in body
    assert "role: 'group', 'aria-label': 'Questions about this answer'" in body
    assert "innerHTML" not in _fn("readsBox")
    assert ".app-ask-q {" in CSS and "min-height: 44px" in CSS.split(".app-ask-q {", 1)[1].split("}", 1)[0]


def test_the_reads_line_is_fixed_and_on_the_page():
    words = guided_app.READS
    assert "{place}" in words and "own Microsoft sign-in" in words and "nothing is changed" in words
    low = words.lower()
    for bad in ("stores nothing", "nothing stored", "verified", "seamless", "proven", "faster", "official"):
        assert bad not in low
    html = guided_app.page_html("Alpha")
    assert '"reads": ' in html or '"reads":' in html


# ------------------------------------------------------------------ in Chromium ----------------------------------------

RUNS = [("1280-light-mouse", 1280, 900, "light", "0", "0"), ("390-dark-keys", 390, 844, "dark", "1", "1")]
EXPECT = {
    "check": ["What was counted?", "The rules behind the links", "What can you read?"],
    "decide": ["Why is this link unsure?"],
    "dry": ["Where will it build, and why?", "What is in the semantic model?", "What can the data agent read?"],
    "verify": ["What was compared?"],
}


@pytest.fixture(scope="module", params=RUNS, ids=[r[0] for r in RUNS])
def run(request, served):  # noqa: F811
    name, w, h, scheme, reduce, keys = request.param
    served["fresh"]()
    r = subprocess.run(["node", str(TESTS / "appar2_ask_browser.js"), served["origin"], str(w), str(h), scheme, reduce, keys,
                        str(AXE_JS)] + ([SHOTS] if SHOTS else []), capture_output=True, text=True, timeout=600, cwd=ROOT)
    assert r.returncode == 0, r.stderr[-4000:]
    out = json.loads(r.stdout)
    assert not out.get("fatal"), out.get("fatal")
    return out


def test_browser_each_answer_has_its_questions(run):
    assert run["errors"] == [] and run["failed"] == []
    for where, qs in EXPECT.items():
        assert [x["q"] for x in run["answers"][where]] == qs, where


def test_browser_a_chip_opens_its_disclosure_and_moves_the_focus_there(run):
    for where, got in run["answers"].items():
        for x in got:
            assert x["type"] == "button" and x["controls"] and x["sameBubble"], x
            if x["kind"] == "details":
                assert x["expanded"] == "false" and x["expandedAfter"] == "true" and x["opened"] is True, x
                assert x["focus"] == "summary", x
            else:
                assert x["expanded"] is None and x["focus"] == "target", x      # a part shown already: focused
            assert x["inView"] and x["belowHead"], x


def test_browser_the_answers_are_the_pages_own(run):
    by = {x["q"]: x for got in run["answers"].values() for x in got}
    assert by["What was counted?"]["summary"].startswith("The map: ")
    assert "Links, counted against the rows" in by["What was counted?"]["text"]
    assert by["The rules behind the links"]["summary"] == "The rules behind the links"
    assert by["What can you read?"]["summary"] == "What I read"
    assert run["reads"].endswith(guided_app.READS.replace("{place}", "demo \u203a demo_lh \u203a dbo"))
    assert "rows" in by["Why is this link unsure?"]["text"] and by["Why is this link unsure?"]["kind"] == "ul"
    assert by["Where will it build, and why?"]["summary"] == "Where exactly, and why"
    assert by["What is in the semantic model?"]["summary"] == "Show definition"
    assert by["What can the data agent read?"]["summary"] == "Show definition"
    assert by["What was compared?"]["summary"] == "Item by item"
    assert run["bubbles"][0] == run["bubbles"][1]                        # no bubble added by a question


def test_browser_axe_targets_and_no_sideways_scroll(run):
    assert run["violations"] == [], run["violations"]
    assert run["small"] == 0
    assert run["overflow"] <= 0
    # a 1.5 px border puts the box on a fractional layout unit: 44 px can read back as 43.99994
    assert min(round(x["height"], 2) for got in run["answers"].values() for x in got) >= 44
