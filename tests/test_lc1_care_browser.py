"""Round LC1: the caretaker's "Pipeline code" card and the update's change against Fabric now, in Chromium
(tests/lc1_care_browser.js), at 1280 px light and 390 px dark, axe-core on the log. The hosted app runs as in
tests/test_ap3_care_browser.py (whose `served` fixture this module uses: the synthetic SAP demo and an in-memory Fabric
holding AP3's data product, whose plan had a column the source lost). On top, the data product's silver notebook in
Fabric got an import its Spark environment lacks, and the last run failed on it with Fabric's ModuleNotFoundError.

Checked: the card names each issue by its rule in plain words and quotes Fabric's text; the update comes first and the
run after it; the update's dry run says what it mends and shows the silver notebook's change (the import line removed)
against the notebook in Fabric now, in a disclosure whose text can be reached by keyboard; nothing is written; no
sideways scroll at 390 px; axe finds nothing in the log; no token or tenant id in the page.

Screenshots: set LC1_SHOTS to a folder to keep them (the card and the change, per run)."""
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
    writes = list(fabric.writes)
    shots = os.environ.get("LC1_SHOTS", "")
    if shots:
        Path(shots).mkdir(parents=True, exist_ok=True)
    prefix = str(Path(shots) / f"LC1-{name}") if shots else ""
    axe = str(AXE_JS) if AXE_JS.is_file() else ""
    r = subprocess.run(["node", str(TESTS / "lc1_care_browser.js"), served["origin"], str(w), str(h), scheme, axe, prefix],
                       capture_output=True, text=True, timeout=600, cwd=TESTS.parent)
    assert r.returncode == 0, r.stderr[-4000:]
    out = json.loads(r.stdout)
    assert not out.get("fatal"), out.get("fatal")
    out.update(axe=bool(axe), token=served["token"], fabric=fabric, writes_before=writes, made=got["made"])
    return out


def test_the_walk_has_no_console_error(run):
    assert run["errors"] == []


def test_the_pipeline_code_card_names_each_issue_by_rule_and_quotes_fabric(run):
    assert run["codeLabel"] == "Pipeline code" and run["sections"] == 4          # the four parts stay as they were
    assert run["code"].startswith("Pipeline code")
    assert "Checked by rules, not by AI, from the last pipeline run and the source now, compared with the plan." in run["code"]
    assert run["issues"][0].startswith("CC7 · Breaks the run: The run failed in the step")
    assert run["quote"] == IMPORT
    assert any(x.startswith("CC1 · Worth a look: sap_vbak.LEGACY_FLAG is gone from the source") for x in run["issues"])
    assert all("Fix: " in x for x in run["issues"])
    assert "Whether the fix works shows only in the next run" in run["code"]


def test_the_update_comes_first_and_the_run_after_it(run):
    assert run["buttons"][:3] == ["Update the build in place", "Run the pipeline once", "Re-check the links"]


def test_the_updates_dry_run_says_what_it_mends_and_shows_the_change(run):
    assert run["mends"].startswith("What this update mends, by rules") and "CC7: The run failed" in run["mends"]
    assert run["changeSummary"] == "Show the change against Fabric now"
    assert "demo_lh_silver: 0 lines added, 1 removed, against the code in Fabric now." in run["change"]
    assert "-import great_expectations" in run["diff"] and run["diff"].startswith("--- demo_lh_silver (in Fabric now)")
    assert run["diffLabel"] == "The change to demo_lh_silver" and run["diffFocusable"] == "0"


def test_nothing_was_written_and_nothing_secret_is_in_the_page(run):
    assert run["fabric"].writes == run["writes_before"] and len(run["fabric"].created()) == run["made"]
    assert run["fabric"].started_runs == []
    assert run["token"] not in run["html"] and s.TID not in run["html"]


def test_it_fits_a_phone_and_axe_finds_nothing(run):
    assert all(o <= 0 for _, o in run["overflow"]), run["overflow"]
    if not run["axe"]:
        pytest.skip("axe-core is not installed (tests/fixtures/a11y1_axe)")
    assert run["violations"] == [], run["violations"]
