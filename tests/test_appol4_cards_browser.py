"""Round APPOL4 (2) (19 December 2026): an answered or earlier decision card in /app is one row.

A decision card stayed at full size in the log after it was answered: the question, the rule, the counts and three
buttons, about 330 px each at 1280 px, once in the earlier Decide (switched off) and once more in the new one. Now a
card that still waits for the person is drawn in full, and a card that is answered, or that a newer bubble replaced,
is one row: what it is about ("sap_vbap.MANDT+VBELN -> sap_vbak") and the answer as a badge. The row opens to the
whole card; in the newest Decide the other options are there to change the answer, in an earlier card the buttons
stay off with APPOL2's words.

In Chromium (tests/appol4_cards_browser.js, the hosted app of tests/test_appol1_app_browser.py) at 1280 px light and
390 px dark, with axe-core (WCAG 2.0/2.1 A and AA) and the sideways overflow at each step. Set APPOL4_SHOTS to a
folder to keep a screenshot per step."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

from test_appol1_app_browser import AXE_JS, TESTS, served  # noqa: F401  (APPOL1's hosted app, the build workspace empty)

SHOTS = os.environ.get("APPOL4_SHOTS", "")
RUNS = [("1280-light", 1280, 900, "light"), ("390-dark", 390, 844, "dark")]
STEPS = ["decide", "decided", "earlier-open", "decided-open", "changed", "back"]
WHAT = "sap_vbap.MANDT+VBELN \u2192 sap_vbak"
NOTE = "An earlier card: decide in the newest one below."


@pytest.fixture(scope="module", params=RUNS, ids=[r[0] for r in RUNS])
def run(request, served):  # noqa: F811
    name, w, h, scheme = request.param
    served["fresh"]()
    prefix = []
    if SHOTS:
        Path(SHOTS).mkdir(parents=True, exist_ok=True)
        prefix = [str(Path(SHOTS) / f"APPOL4-cards-{name}")]
    r = subprocess.run(["node", str(TESTS / "appol4_cards_browser.js"), served["origin"], str(w), str(h), scheme, str(AXE_JS)] + prefix,
                       capture_output=True, text=True, timeout=600, cwd=TESTS.parent)
    assert r.returncode == 0, r.stderr[-4000:]
    out = json.loads(r.stdout)
    assert not out.get("fatal"), out.get("fatal")
    out["wide"] = w >= 1280
    return out


def test_browser_a_card_that_waits_is_drawn_in_full(run):
    assert run["errors"] == []
    (card,) = run["cards"]["decide"]
    assert not card["folded"] and card["question"] and card["evidence"] and card["buttons"] == card["enabled"] == card["buttonsSeen"] == 3, card
    assert card["label"].startswith("Is sap_vbap.MANDT+VBELN")
    assert run["focusOnOpen"] == "Accept with quarantine"               # the focus is on the waiting card's first option


def test_browser_an_answered_card_and_an_earlier_one_are_one_row(run):
    old, new = run["cards"]["decided"]
    assert not old["newest"] and new["newest"]
    for c in (old, new):
        assert c["folded"] and c["open"] is False and c["what"] == WHAT, c
        assert not c["question"] and not c["evidence"] and c["buttonsSeen"] == 0, c
        assert 44 <= c["row"] and c["height"] <= (50 if run["wide"] else 100), c       # one line at 1280 px, the name wraps at 390 px
    # the earlier row says what the person answered on it, in the colours of the person's bubble; "Decided by you" is the newest Decide's
    assert old["badge"] == "Accept with quarantine" and old["badgeCls"] == "app-badge said" and "superseded" in old["cls"].split() and old["enabled"] == 0
    assert new["badge"] == "Decided by you: Accepted" and new["badgeCls"] == "app-badge mine" and new["pressed"] == ["Accept with quarantine"]
    # the answered Decide is shorter than the one that asked
    assert run["bubbleDecided"] < run["bubbleOpen"] - 150, (run["bubbleDecided"], run["bubbleOpen"])


def test_browser_the_earlier_row_opens_to_the_card_with_its_buttons_off(run):
    assert run["rowFocus"] == "SUMMARY solid 3px"
    old = run["cards"]["earlier-open"][0]
    assert old["open"] and old["question"] and old["evidence"] and old["noteSeen"] and old["note"] == NOTE, old
    assert old["buttonsSeen"] == old["buttons"] == 3 and old["enabled"] == 0
    assert run["staleClickAdded"] == 0


def test_browser_the_answered_row_opens_to_change_the_answer(run):
    new = run["cards"]["decided-open"][-1]
    assert new["open"] and new["question"] and new["evidence"] and new["buttonsSeen"] >= 2 and new["enabled"] >= 1, new
    cards = run["cards"]["changed"]
    assert cards[-1]["newest"] and cards[-1]["badge"] == "Decided by you: Rejected" and cards[-1]["open"] is False
    assert [(c["badge"], c["badgeCls"]) for c in cards[:-1]] == [("Accept with quarantine", "app-badge said"), ("Reject", "app-badge said")]   # each earlier row says what was answered on it
    assert run["said"][-1] == f"Reject: {WHAT}."
    assert len(run["cards"]["back"]) == 3
    for c in run["cards"]["back"]:                                        # after Back to the check every card is an earlier row
        assert c["folded"] and c["open"] is False and "superseded" in c["cls"].split() and c["note"] == NOTE and c["enabled"] == 0, c


def test_browser_axe_and_no_sideways_scroll(run):
    assert list(run["axe"]) == STEPS
    assert [(k, v) for k, v in run["axe"].items() if v] == []
    assert [(k, v) for k, v in run["overflow"].items() if v > 0] == []
