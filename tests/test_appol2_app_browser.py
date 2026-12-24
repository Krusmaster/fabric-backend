"""Round APPOL2: four rough spots of /app's chat, fixed, in Chromium (tests/appol2_app_browser.js), at 1280 px light and
390 px dark, axe-core on the log. The hosted app runs as in tests/test_ap3_care_browser.py (whose `served` fixture this
module uses): the synthetic SAP demo and an in-memory Fabric that holds AP3's data product.

- An answer that is not JSON (a 502 with an HTML page) says what happened, with the status, and what to do; it said only
  "The answer could not be read."
- A decision card in an older bubble no longer takes a tap: once a newer bubble follows, its buttons are disabled
  (`disabled` and `aria-disabled`) and a line, tied to them with aria-describedby, says to decide in the newest card.
- Back to Decide after the caretaker's "Update the build in place" clears where to build and what to update together
  with the product, so the next dry run is a fresh one (it kept the target and the update list without the product).
- The busy line "Preparing the dry run of each item…" does not stay as a sentence without an end: a failure ends it in
  words ("The dry run did not come back."), and since APPOL4 the busy bubble goes when the answer is in; no busy line
  is left in the log.

Screenshots: set APPOL2_SHOTS to a folder to keep them (the error and a superseded card per run)."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

from test_ap3_care_browser import TESTS, served  # noqa: F401  (the AP3 hosted app and its fresh data product)

AXE_JS = TESTS / "fixtures" / "a11y1_axe" / "node_modules" / "axe-core" / "axe.min.js"
RUNS = [("1280-light", 1280, 900, "light"), ("390-dark", 390, 844, "dark")]


@pytest.fixture(scope="module", params=RUNS, ids=[r[0] for r in RUNS])
def run(request, served):  # noqa: F811
    name, w, h, scheme = request.param
    served["fresh"]()
    shots = os.environ.get("APPOL2_SHOTS", "")
    prefix = str(Path(shots) / f"APPOL2-{name}") if shots else ""
    axe = str(AXE_JS) if AXE_JS.is_file() else ""
    r = subprocess.run(["node", str(TESTS / "appol2_app_browser.js"), served["origin"], str(w), str(h), scheme, axe, prefix],
                       capture_output=True, text=True, timeout=600, cwd=TESTS.parent)
    assert r.returncode == 0, r.stderr[-4000:]
    out = json.loads(r.stdout)
    # APTEST1: a walk that broke off says where, in every test that uses it (under xdist each worker walks on its own)
    assert not out.get("fatal"), out.get("fatal")
    out["axe"] = bool(axe)
    return out


def test_the_walk_has_no_console_error(run):
    assert not run.get("fatal"), run.get("fatal")
    assert run["errors"] == []


def test_a_502_without_json_says_what_happened(run):
    err = run["error"]
    assert "could not be read." not in err
    assert "status 502" in err and "Try again in a moment." in err, err


def test_older_decision_cards_are_off_and_say_so(run):
    cards = run["cards"]
    old = [c for c in cards if not c["newest"]]
    new = [c for c in cards if c["newest"]]
    assert old and new, cards
    for c in old:
        assert c["superseded"] and c["enabled"] == 0 and c["ariaDisabled"] == c["buttons"] > 0, c
        assert c["note"] == "An earlier card: decide in the newest one below."
    assert all(not c["superseded"] for c in new) and any(c["enabled"] for c in new), new
    assert run["staleClickAdded"] == 0


def test_back_to_decide_leaves_the_update_in_place_whole(run):
    first, *later = run["dryRuns"]
    assert first.get("product") and first.get("update"), first          # the caretaker's update in place
    assert later, run["dryRuns"]
    for body in later:                                                   # after Back to Decide: a fresh dry run
        assert "product" not in body and "target" not in body and body.get("update") == [], body


def test_the_busy_line_ends_in_words(run):
    assert "Preparing the dry run of each item" not in run["busyAfterCare"]
    assert "The dry run of each item is ready." not in run["busyAfterCare"]     # APPOL4: the answer's own bubble says it; the busy one goes
    assert "The dry run did not come back." in run["busyAfterError"]
    assert run["busyLeft"] == 0


def test_axe_finds_nothing_in_the_log(run):
    if not run["axe"]:
        pytest.skip("axe-core is not installed (tests/fixtures/a11y1_axe)")
    assert run["violations"] == []


def test_nothing_scrolls_sideways(run):
    assert run["overflow"] <= 0
