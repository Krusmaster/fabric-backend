"""Round APTEST1: /app when an answer fails, at each kind of call, in Chromium (tests/aptest1_errors_browser.js), with
AP2's hosted app (tests/test_ap2_browser.py's `served`: the synthetic SAP demo and an in-memory Fabric), at 360 px
light and 1280 px dark. Each failure is planted once on one request with page.route; the walk then goes on by the
page's own buttons.

Before APTEST1 a browser test covered two of these: an error answer to Start over (tests/test_appar1_status.py) and a
502 page to the dry run (tests/test_appol2_app_browser.py). Now each kind of call: the Check that never reaches the
server, a decision that answers an error, "Change where to build" answering a 500, every item's create answering an
error (nothing written: Not created), and reading back answering a 502 page.

At each stopped state: the header says Stopped; the newest bubble is the error, in words, with the server's hint where
it gave one; Try again leads and has the focus; no busy line is left without an end; nothing scrolls sideways; axe-core
finds no WCAG 2.1 A/AA violation. Try again then goes on: the check, the decision kept, the workspaces, and the read
back. When no item was written the page says Not created, offers Dry run again and Start over, and reads nothing back.

Screenshots: set APTEST1_SHOTS to a folder to keep them (one per stopped state and run)."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

from test_ap2_browser import TESTS, served  # noqa: F401  (AP2's hosted app on localhost)

AXE_JS = TESTS / "fixtures" / "a11y1_axe" / "node_modules" / "axe-core" / "axe.min.js"
RUNS = [("360-light", 360, 740, "light"), ("1280-dark", 1280, 900, "dark")]


@pytest.fixture(scope="module", params=RUNS, ids=[r[0] for r in RUNS])
def run(request, served):  # noqa: F811
    if not AXE_JS.is_file():
        if os.environ.get("CI"):
            pytest.fail("APTEST1: axe-core is not installed (tests/fixtures/a11y1_axe)")
        pytest.skip("axe-core is not installed (tests/fixtures/a11y1_axe)")
    name, w, h, scheme = request.param
    served["fresh"]()
    shots = os.environ.get("APTEST1_SHOTS", "")
    prefix = ""
    if shots:
        Path(shots).mkdir(parents=True, exist_ok=True)
        prefix = str(Path(shots) / f"APTEST1-errors-{name}")
    r = subprocess.run(["node", str(TESTS / "aptest1_errors_browser.js"), served["origin"], str(w), str(h), scheme, str(AXE_JS), prefix],
                       capture_output=True, text=True, timeout=600, cwd=TESTS.parent)
    assert r.returncode == 0, r.stderr[-4000:]
    out = json.loads(r.stdout)
    # APTEST1: a walk that broke off says where, in every test that uses it (under xdist each worker walks on its own)
    assert not out.get("fatal"), out.get("fatal")
    if os.environ.get("APTEST1_PRINT"):
        print(json.dumps(out, indent=1))
    return out


WHERE = ["check", "decide", "places", "verify"]
SAID = {"check": "Krusgraph could not be reached.",
        "decide": "The capacity is paused.\n\nResume the capacity in Fabric, then try again.",
        "places": "Fabric did not list the workspaces.",
        "verify": "Krusgraph had a problem on its side (status 502) and sent no answer this page can read.\n\nTry again in a moment."}


def test_each_failure_is_planted_once_and_the_walk_has_no_page_error(run):
    assert not run.get("fatal"), run.get("fatal")
    assert [x["where"] for x in run["states"]] == WHERE
    assert run["checkPlanted"] and run["decidePlanted"] and run["placesPlanted"] and run["verifyPlanted"]
    assert run["errors"] == []


def test_each_stopped_state_says_stopped_and_why_in_words(run):
    for x in run["states"]:
        assert x["phase"] == "stopped" and x["words"] == "Stopped", x
        assert x["errorIsLast"] and x["error"].endswith(SAID[x["where"]]), x


def test_try_again_leads_with_the_focus_and_the_way_back(run):
    for x in run["states"]:
        assert x["buttons"][0] == "Try again" and x["focus"] == "Try again" and x["disabled"] == 0, x
        assert x["buttons"][1] == ("Start over" if x["where"] in ("check", "decide") else "Back to Decide"), x


def test_no_busy_line_is_left_without_an_end(run):
    # before APTEST1 a Check that never reached the server left "Finding the keys ..." with its dots running for good
    assert [(x["where"], x["busy"]) for x in run["states"] if x["busy"]] == []
    assert run["notCreated"]["busy"] == 0
    assert "The check did not finish." in run["decideBusyWords"]
    assert "That did not finish." in run["decideBusyWords"] and "Reading back did not finish." in run["verifyBusyWords"]


def test_try_again_goes_on_from_where_it_stopped(run):
    assert run["afterCheck"] == "draft"
    assert run["decidedAfter"] == ["Decided by you: Accepted"]
    assert run["placesAfter"] == ["demo", "build"]
    assert run["afterVerify"] in ("read_back", "differs")


def test_when_no_item_is_written_it_says_not_created_and_reads_nothing_back(run):
    n = run["notCreated"]
    assert n["phase"] == "not_built" and n["words"] == "Not created", n
    assert n["badges"] == ["Not written"] * 6, n
    assert all(w == "Fabric refused the item. Ask for Contributor on the workspace." for w in n["itemWords"]), n
    assert n["last"].endswith("0 of 6 items in Fabric."), n
    assert n["buttons"] == ["Dry run again", "Start over"], n
    assert run["verifyAfterNotCreated"] == 0
    assert run["creates"] == 12                                          # six refused, then six sent again by the person


def test_nothing_scrolls_sideways_and_axe_finds_nothing_when_stopped(run):
    assert [(x["where"], x["overflow"]) for x in run["states"] if x["overflow"] > 0] == []
    assert run["notCreated"]["overflow"] <= 0
    assert [(x["where"], v) for x in run["states"] for v in x["axe"]] == []
