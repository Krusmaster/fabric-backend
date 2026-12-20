"""Round APTEST1: /app opened again (a reload) at each step of the path, in Chromium (tests/aptest1_resume_browser.js),
with AP2's hosted app (tests/test_ap2_browser.py's `served`: the synthetic SAP demo and an in-memory Fabric).

APPOL1 (tests/test_appol1_resume_browser.py) covers one reload, after Check. This walks every step: the workspace, a
source chosen, Check, Decide, one decision taken, the dry run, and after Create and verify_build. After each reload:
the page starts at its first step as a Draft, with nothing scrolling sideways; from Check on, "Continue with demo ›
demo_lh › dbo" leads (primary), and before any Check it is not offered; the path taken up again from there finds what
the server kept (the decision, the open decisions, the dry run's target and items); and a reload never sends a write
again (no confirm, no create)."""
from __future__ import annotations

import json
import os
import subprocess

import pytest

from test_ap2_browser import TESTS, served  # noqa: F401  (AP2's hosted app on localhost)

CONTINUE = "Continue with demo › demo_lh › dbo"


@pytest.fixture(scope="module")
def run(served):  # noqa: F811
    served["fresh"]()
    r = subprocess.run(["node", str(TESTS / "aptest1_resume_browser.js"), served["origin"], "360", "740", "light"],
                       capture_output=True, text=True, timeout=600, cwd=TESTS.parent)
    assert r.returncode == 0, r.stderr[-4000:]
    out = json.loads(r.stdout)
    # APTEST1: a walk that broke off says where, in every test that uses it (under xdist each worker walks on its own)
    assert not out.get("fatal"), out.get("fatal")
    if os.environ.get("APTEST1_PRINT"):
        print(json.dumps(out, indent=1))
    return out


STEPS = ["workspace", "chosen", "check", "decide", "decided", "dry-run", "verified"]


def test_every_step_is_reloaded_without_a_console_error(run):
    assert not run.get("fatal"), run.get("fatal")
    assert [x["where"] for x in run["steps"]] == STEPS
    assert run["errors"] == []


def test_each_reload_starts_at_the_first_step_as_a_draft_and_fits_360px(run):
    for x in run["steps"]:
        assert x["phase"] == "draft", x
        assert x["overflow"] <= 0, x
        assert x["sent"][0] == "care:products", x                     # the page asks for the products first, as on sign-in


def test_continue_leads_only_once_a_place_was_checked(run):
    by = {x["where"]: x for x in run["steps"]}
    for where in ("workspace", "chosen"):
        assert not any(b.startswith("Continue with") for b in by[where]["buttons"]), by[where]
        assert by[where]["sent"] == ["care:products", "step:-"]
    for where in ("check", "decide", "decided", "dry-run"):
        assert by[where]["buttons"][0] == CONTINUE and by[where]["primary"] is True, by[where]
        assert by[where]["bubbles"] == 1, by[where]                    # a fresh log: one greeting, no old bubbles


def test_the_path_taken_up_again_finds_what_the_server_kept(run):
    assert run["checkedAgain"] == run["checked"] and "17" in run["checked"]
    assert run["openBefore"] == run["openAfter"] == 1                   # the open decision is open again
    assert run["decided"] and run["decidedAfter"] == run["decided"]     # the decision taken is kept
    assert run["dryAfter"] == run["dry"] and len(run["dry"]["items"]) == 6


def test_after_create_a_reload_reports_since_last_time_and_writes_nothing_again(run):
    last = run["steps"][-1]
    assert last["since"] == 1 and "Start something new" in last["buttons"], last
    assert not any(b.startswith("Continue with") for b in last["buttons"]), last
    assert run["writesBuilt"] == run["writesAfter"] == 7                # one confirm and six creates, none sent again
    assert all(not s.startswith("build:") for x in run["steps"] for s in x["sent"])
