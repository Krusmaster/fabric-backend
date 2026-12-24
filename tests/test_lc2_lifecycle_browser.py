"""Round LC2: the Lifecycle view in Chromium (tests/lc2_lifecycle_browser.js), at 1280 px light and 390 px dark, axe-core
on the log. The hosted app runs as in tests/test_ap3_care_browser.py (whose `served` fixture this module uses: the
synthetic SAP demo and an in-memory Fabric holding AP3's data product, a Krusgraph item whose plan had a column the source
lost). As in tests/test_lc1_care_browser.py, its silver notebook in Fabric got an import its Spark environment lacks and
the last run failed on it. The lakehouse's Files are an in-memory OneLake (tests/test_lc2_lifecycle.py).

Checked: the report offers "Open the Lifecycle view"; the view says where the record is kept and lists the open
proposals with their rule, class and Fabric's text, and Approve and Reject; Approve opens the update's dry run and the
Create dialog asks for a reason and does not go on without one; after Create the record holds the approval and two
versions, the view shows it approved with the fix not known yet, the audit log names who and why, and "Show the
difference" draws the diff between the versions; Undo shows its dry run and a dialog naming the notebook, and writes the
notebook back; Reject asks for a reason; nothing is deleted; no sideways scroll at 390 px; axe finds nothing in the log;
no token or tenant id in the page.

Screenshots: set LC2_SHOTS to a folder to keep them (the view, the approve dialog, approved, rejected, per run)."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

import ap1_support as s  # noqa: E402
import ap3_support as s3  # noqa: E402
from test_ap3_care_browser import TESTS, served  # noqa: F401  (the AP3 hosted app and its fresh data product)
from test_ap3b_care_fixes import notebook_text, set_notebook  # noqa: E402
from test_lc2_lifecycle import OneLake  # noqa: E402
from fabric_backend import lifecycle  # noqa: E402

AXE_JS = TESTS / "fixtures" / "a11y1_axe" / "node_modules" / "axe-core" / "axe.min.js"
RUNS = [("1280-light", 1280, 900, "light"), ("390-dark", 390, 844, "dark")]
IMPORT = "ModuleNotFoundError: No module named 'great_expectations'"


@pytest.fixture(scope="module", params=RUNS, ids=[r[0] for r in RUNS])
def run(request, served):  # noqa: F811
    name, w, h, scheme = request.param
    fabric, got = served["fresh"]()
    text = notebook_text(fabric, "demo_lh_silver")
    set_notebook(fabric, "demo_lh_silver", text.replace("# CELL ********************\n",
                                                         "# CELL ********************\nimport great_expectations\n", 1))
    fabric.jobs[fabric.item("demo_lh_silver")["id"]] = [s3.run("Failed", "2026-11-25T06:00:10", "2026-11-25T06:01:00", IMPORT)]
    lake = OneLake()
    mp = pytest.MonkeyPatch()
    mp.setattr(lifecycle, "_send", lake)
    lifecycle.clear()
    shots = os.environ.get("LC2_SHOTS", "")
    if shots:
        Path(shots).mkdir(parents=True, exist_ok=True)
    prefix = str(Path(shots) / f"LC2-{name}") if shots else ""
    axe = str(AXE_JS) if AXE_JS.is_file() else ""
    try:
        r = subprocess.run(["node", str(TESTS / "lc2_lifecycle_browser.js"), served["origin"], str(w), str(h), scheme, axe, prefix],
                           capture_output=True, text=True, timeout=900, cwd=TESTS.parent)
    finally:
        mp.undo()
        lifecycle.clear()
    assert r.returncode == 0, r.stderr[-4000:]
    out = json.loads(r.stdout)
    assert not out.get("fatal"), out.get("fatal")
    out.update(axe=bool(axe), token=served["token"], fabric=fabric, lake=lake, made=got["made"])
    return out


def test_the_walk_has_no_console_error(run):
    assert run["errors"] == []


def test_the_view_lists_the_open_proposals_and_says_where_the_record_is_kept(run):
    assert run["openLabel"] == "Open the Lifecycle view" and run["firstLabel"] == "Lifecycle: Sales orders"
    assert "Kept in your Fabric: the Files of the lakehouse build_lh, next to the health table" in run["where"]
    assert {"CC7:open", "CC1:open"} <= set(run["states"])
    assert "Issue class failed_run" in run["first"] and "Fabric says: " + IMPORT in run["first"]
    assert run["acts"] == ["Approve… CC7 on demo_lh_silver", "Reject… CC7 on demo_lh_silver"] or \
        [a.split("\n")[0].split(" CC7")[0] for a in run["acts"]] == ["Approve…", "Reject…"]
    assert "No entry yet: an entry is written when you approve, reject or undo, after its dialog." in run["first"]


def test_approve_is_the_update_and_create_asks_for_a_reason(run):
    assert "Create also records your approval" in run["dialog"] and "deletes nothing" in run["dialog"]
    assert run["reasonLabel"] == "Why you approve it (kept in the Lifecycle record)"
    assert run["reasonNeeded"] == "Write a reason first: it is kept with your decision." and run["reasonFocused"] == "app-confirm-r"
    assert run["recorded"].startswith("Your approval is in the Lifecycle record: build_lh › Files/krusgraph/lifecycle/dp-")
    entries = run["lake"].json_files("log")
    assert [e["kind"] for e in entries] == ["approve", "undo", "reject"]
    assert entries[0]["reason"] == "The import is not one the notebook needs." and entries[0]["who"]["name"] == s.NAME
    assert len(run["lake"].json_files("versions")) == 2


def test_the_view_after_approve_shows_the_log_the_versions_and_their_difference(run):
    assert "CC7:approved" in run["secondStates"]
    assert "Approved by Alex Example" in run["second"] and "The import is not one the notebook needs." in run["second"]
    assert "whether the fix holds is not known yet" in run["second"]
    assert any("Approved the update in place (" in x and "Did the fix hold: not known yet" in x for x in run["log"])
    assert run["pickers"] == ["From", "To"]
    assert "-import great_expectations" in run["versionDiff"] and "From before the update for" in run["versionDiff"]


def test_undo_shows_its_dry_run_and_writes_the_notebook_back(run):
    assert "Undo writes the version from before the update" in run["undoDry"]
    assert "This is the dry run of Undo: nothing is written until you confirm." in run["undoDry"]
    assert "demo_lh_silver" in run["undoDialog"] and "nothing is deleted or created" in run["undoDialog"]
    assert "Undo wrote the version from before the update back to demo_lh_silver." in run["undone"]
    assert "import great_expectations" in notebook_text(run["fabric"], "demo_lh_silver")
    assert "CC7:open" in run["undoneStates"] and "An update for it was undone" in run["undone"]


def test_reject_asks_for_a_reason_and_records_it(run):
    assert "does not propose it again while its evidence stays the same" in run["rejectDialog"]
    assert run["rejectNeeded"] == "Write a reason first: it is kept with your decision."
    assert "Rejected CC7 on demo_lh_silver, with your reason." in run["rejected"] and "CC7:rejected" in run["rejectedStates"]


def test_nothing_was_deleted_and_nothing_secret_is_in_the_page(run):
    assert not any(m == "DELETE" for m, _ in run["fabric"].calls) and len(run["fabric"].created()) == run["made"]
    assert run["fabric"].started_runs == []
    assert run["token"] not in run["html"] and s.TID not in run["html"]


def test_it_fits_a_phone_and_axe_finds_nothing(run):
    assert all(o <= 0 for _, o in run["overflow"]), run["overflow"]
    if not run["axe"]:
        pytest.skip("axe-core is not installed (tests/fixtures/a11y1_axe)")
    assert run["violations"] == [], run["violations"]
