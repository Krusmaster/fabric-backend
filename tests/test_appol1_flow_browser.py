"""Round APPOL1: rough spots in /app's existing flows, fixed, in Chromium (tests/appol1_flow_browser.js). The hosted app
runs as in tests/test_ap3_care_browser.py (whose `served` fixture this module uses): the synthetic SAP demo and an
in-memory Fabric that holds AP3's data product with a failed pipeline run.

- After "Run the pipeline once" was confirmed and started, the caretaker no longer proposes "Run the pipeline once"
  again (it stayed the first, primary button, one tap from a second run); "Read the report again" proposes afresh.
- Cancel in Create's confirm dialog offers the dry run's own buttons again (it offered "Create these items…" without
  the count, and dropped "Change where to build" and "Update ... in place"), with the focus on the first.
- verify_build's "Item by item" names each item once ("demo_lh_model (semantic model): verified. ...", not
  "demo_lh_model verified: demo_lh_model (semantic model): verified. ..."), and its note no longer opens with "Nothing
  was created or changed in Fabric." right after a Create (guided_build.read_back_note).
- After the "Since last time" report, a later answer that is not the start tool's greeting (Back to Decide) no longer
  brings a second greeting ("Hi! Pick your workspace ...") into the middle of the conversation.
- With prefers-reduced-motion the log jumps to each new bubble (scrollIntoView behaviour "auto"), else it glides."""
from __future__ import annotations

import json
import subprocess

import pytest

from test_ap3_care_browser import TESTS, served  # noqa: F401  (the AP3 hosted app and its fresh data product)
from fabric_backend import coach, guided_build, workload_api

RUNS = [("390-dark-reduce", 390, 844, "dark", "1"), ("1280-light", 1280, 900, "light", "0")]


@pytest.fixture(scope="module", params=RUNS, ids=[r[0] for r in RUNS])
def run(request, served):  # noqa: F811
    name, w, h, scheme, reduce = request.param
    served["fresh"]()
    r = subprocess.run(["node", str(TESTS / "appol1_flow_browser.js"), served["origin"], str(w), str(h), scheme, reduce],
                       capture_output=True, text=True, timeout=600, cwd=TESTS.parent)
    assert r.returncode == 0, r.stderr[-4000:]
    out = json.loads(r.stdout)
    # APTEST1: a walk that broke off says where, in every test that uses it (under xdist each worker walks on its own)
    assert not out.get("fatal"), out.get("fatal")
    out["reduce"] = reduce == "1"
    return out


def test_the_walk_has_no_console_error(run):
    assert not run.get("fatal"), run.get("fatal")
    assert run["errors"] == []


def test_a_pipeline_run_just_started_is_not_proposed_again(run):
    assert run["beforeRun"][0] == "Run the pipeline once"
    assert "Run the pipeline once" not in run["afterRun"]
    assert "Update the build in place" in run["afterRun"] and "Read the report again" in run["afterRun"]


def test_cancel_offers_the_dry_runs_own_buttons_again(run):
    assert run["beforeCancel"][0].startswith("Create these 5 items")
    assert run["afterCancel"] == run["beforeCancel"]
    assert run["focusAfterCancel"] == run["beforeCancel"][0]


def test_verify_names_each_item_once_and_does_not_deny_the_create(run):
    lines = run["verifyLines"]
    assert lines and all(not ln.split(" ")[1:2] in (["verified:"], ["matches"]) for ln in lines), lines
    for ln in lines:
        name = ln.split(" ")[0]
        assert ln.count(name) == 1 or ln.startswith(name + " ("), ln
    assert any(ln.startswith("demo_lh_model (semantic model): ") for ln in lines), lines
    assert not run["verifyNote"].startswith(workload_api.NOTHING_CHANGED)
    assert run["verifyNote"].startswith(guided_build.READ_BACK)


def test_no_second_greeting_after_the_report(run):
    hello = coach.LINE["data"]
    assert not any(hello[:30] in b for b in run["bubbles"]), run["bubbles"]
    assert run["bubbles"][0].startswith("onto: Since last time")


def test_the_log_jumps_with_reduced_motion_and_glides_without(run):
    assert run["scrolls"]
    assert set(run["scrolls"]) == ({"auto"} if run["reduce"] else {"smooth"})


def test_read_back_note_keeps_the_tools_own_words_after_the_first_sentence():
    note = workload_api.NOTHING_CHANGED + " The verifier only reads: definitions, counts and run history; never a row value."
    assert guided_build.read_back_note(note) == (guided_build.READ_BACK
                                                 + " The verifier only reads: definitions, counts and run history; never a row value.")
    assert guided_build.read_back_note("Something else.") == "Something else."
    assert guided_build.read_back_note(None) == ""
