"""Round APPOL4 (19 December 2026): /app's log holds each thing once.

- A busy line whose answer came goes: "Finding the keys ...", "Recorded your decision and counted again.", "The dry
  run of each item is ready." and "Read back what was built." stayed as a bubble of their own right above the answer
  of the same mascot. A busy line whose answer did not come keeps its words (tests/test_appol2_app_browser.py).
- Opening the confirm dialog is not something the person said: "Create these 6 items…" and the dialog's Cancel ("Not
  now") were written as the person's bubbles; the dialog's yes still is.
- Start over folds the earlier conversation into one closed row above the new one, named by the path it was on; it
  opens to every earlier bubble, the links to Fabric included.
- "Check another schema" has no tick (the tick reads as done).

In Chromium (tests/appol4_log_browser.js, the hosted app of tests/test_appol1_app_browser.py) at 1280 px light and
390 px dark, with axe-core (WCAG 2.0/2.1 A and AA) and the sideways overflow at each step. Set APPOL4_SHOTS to a
folder to keep a screenshot per step."""
from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

import pytest

from test_appol1_app_browser import AXE_JS, TESTS, served  # noqa: F401  (APPOL1's hosted app, the build workspace empty)

SHOTS = os.environ.get("APPOL4_SHOTS", "")
JS = (TESTS.parent / "fabric_backend" / "static" / "app.js").read_text(encoding="utf-8")
RUNS = [("1280-light", 1280, 900, "light"), ("390-dark", 390, 844, "dark")]
STEPS = ["check", "decided", "dry-run", "confirm", "cancelled", "verified", "started-over", "earlier-open", "started-over-twice"]
GONE = ("Finding the keys", "Recorded your decision", "The dry run of each item is ready", "Read back what was built",
        "Preparing the dry run", "Reading back what was built")


def test_a_button_that_opens_a_dialog_is_marked_quiet():
    assert JS.count("quiet: true") == 7                    # Create ..., the caretaker's fix, LC2's Undo ..., (MLAPP1) Create the shortcuts, (APBUY1) Start the trial,
    #                                                        (FIX1) a guided fix's Apply this change ... and its Undo ...: each opens a confirm dialog
    assert "you('Not now')" not in JS                      # a dialog's Cancel says nothing for the person
    assert "if (!b.quiet) you(b.label);" in JS


def test_the_tick_is_not_on_check_another_schema():
    rule = re.search(r"\[/(.*?)/i, 'check'\]", JS).group(1)
    assert not re.search(rule, "Check another schema", re.I)
    for label in ("Check", "Check the keys", "Run a check", "Count again"):
        assert re.search(rule, label, re.I), label


@pytest.fixture(scope="module", params=RUNS, ids=[r[0] for r in RUNS])
def run(request, served):  # noqa: F811
    name, w, h, scheme = request.param
    served["fresh"]()
    prefix = []
    if SHOTS:
        Path(SHOTS).mkdir(parents=True, exist_ok=True)
        prefix = [str(Path(SHOTS) / f"APPOL4-log-{name}")]
    r = subprocess.run(["node", str(TESTS / "appol4_log_browser.js"), served["origin"], str(w), str(h), scheme, str(AXE_JS)] + prefix,
                       capture_output=True, text=True, timeout=600, cwd=TESTS.parent)
    assert r.returncode == 0, r.stderr[-4000:]
    out = json.loads(r.stdout)
    assert not out.get("fatal"), out.get("fatal")
    return out


def test_browser_a_busy_line_goes_when_its_answer_is_in(run):
    assert run["errors"] == [] and run["busyLeft"] == 0
    for where in ("check", "decided", "dry-run", "verified"):
        said = " | ".join(text for _, text in run["rows"][where])
        assert not [g for g in GONE if g in said], (where, said)
    # so no mascot speaks twice in a row with a bubble that only announces the next one
    who = [w for w, _ in run["rows"]["check"]]
    assert who == ["onto", "you", "onto", "you", "thinker", "builder"], who
    who = [w for w, _ in run["rows"]["dry-run"]]
    assert who[-2:] == ["you", "builder"], who


def test_browser_only_the_dialogs_yes_is_the_persons_bubble(run):
    def mine(where):
        return [text for w, text in run["rows"][where] if w == "you"]
    assert mine("confirm") == mine("dry-run") == mine("cancelled")       # opening and cancelling the dialog add nothing
    assert not [t for t in mine("verified") if t.startswith("Create these") or t == "Not now"]
    assert mine("verified")[-1].startswith("Yes, create demo_lh_silver, demo_lh_gold")
    assert run["focusAfterCancel"].startswith("Create these 6 items")      # the focus is back on the button that opened it


def test_browser_start_over_folds_the_earlier_conversation(run):
    before = run["rows"]["verified"]
    after = run["rows"]["started-over"]
    assert [w for w, _ in after] == ["earlier", "you", "onto"], after
    assert after[1][1] == "Start over" and after[2][1].startswith("Hi!")
    (fold,) = run["fold"]
    assert fold == {"open": False, "words": "Earlier: demo \u203a demo_lh \u203a dbo", "count": f"{len(before)} messages", "height": fold["height"],
                    "held": len(before), "links": fold["links"], "shown": 0, "listed": "OL"}
    assert fold["height"] >= 44 and fold["links"] >= 6                    # the six "Open ... in Fabric" links are kept
    top = run["greetingTop"]
    assert 0 <= top["top"] and top["bottom"] <= top["view"]              # the new greeting is in view
    assert run["foldFocused"] == "SUMMARY" and run["foldFocus"].startswith("solid 3px")
    (opened,) = run["foldOpen"]
    assert opened["open"] and opened["shown"] == opened["held"] == len(before)
    twice = run["foldTwice"]
    assert [f["words"] for f in twice] == ["Earlier: demo \u203a demo_lh \u203a dbo", "Earlier: demo \u203a demo_lh \u203a dbo"]
    assert twice[0]["held"] == len(before) and twice[1]["held"] == 7 and [w for w, _ in run["rows"]["started-over-twice"]] == ["earlier", "earlier", "you", "onto"]


def test_browser_check_another_schema_has_no_tick(run):
    icons = run["icons"]["check"]
    assert icons["Check another schema"] is None and icons["Start over"] == "again"
    assert run["icons"]["verified"]["Dry run again"] == "again"


def test_browser_axe_and_no_sideways_scroll(run):
    assert list(run["axe"]) == STEPS
    assert [(k, v) for k, v in run["axe"].items() if v] == []
    assert [(k, v) for k, v in run["overflow"].items() if v > 0] == []
