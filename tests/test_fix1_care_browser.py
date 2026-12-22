"""Round FIX1: a guided fix from the caretaker's report in Chromium (tests/fix1_care_browser.js), at 1280 px light and
390 px dark, axe-core on the log and on the confirm dialog. The hosted app runs as in tests/test_ap3_care_browser.py
(whose `served` fixture this module uses: the synthetic SAP demo and an in-memory Fabric holding AP3's data product). On
top: the silver notebook in Fabric does not de-duplicate sap_vbak (its key was taken from the SAP pack unchecked), the source holds a copied
sap_vbak row, and the health check's latest run says the key of silver.sap_vbak does not hold.

Checked: the report's "Guided fixes" card says it in counts, never a key value; the fix's options are buttons that say
a dry run comes first; the column choice is a fieldset with a legend; the dry run shows the notebook's diff in a
focusable block and writes nothing; the dialog names the notebook and takes the focus; the yes writes the notebook once
with exactly the dry run's change; Undo's dry run and confirm write the version before back; no sideways scroll at
390 px; axe finds nothing; no token, tenant id or key value in the page.

Screenshots: set FIX1_SHOTS to a folder to keep them (the card and the dry run, per run)."""
from __future__ import annotations

import base64
import json
import os
import re
import subprocess
from pathlib import Path

import pytest

import ap1_support as s  # noqa: E402
import ap3_support as s3  # noqa: E402
from test_ap3_care_browser import TESTS, served  # noqa: F401  (the AP3 hosted app and its fresh data product)
from test_ap3b_care_fixes import notebook_text, set_notebook  # noqa: E402
from fabric_backend import server  # noqa: E402

AXE_JS = TESTS / "fixtures" / "a11y1_axe" / "node_modules" / "axe-core" / "axe.min.js"
RUNS = [("1280-light", 1280, 900, "light"), ("390-dark", 390, 844, "dark")]
SILVER = "demo_lh_silver"
DEDUP = re.compile(r'^df = (drop_null_keys|keep_latest)\(df, \["MANDT", "VBELN"\], (None, |"[A-Z]+", )?"sap_vbak", .*\n', re.M)
COPIED = "0000000001"                     # the VBELN of the copied demo row: never in the page


def _review(fabric) -> dict:
    it = next(x for x in fabric.items[s3.s2.BUILD_WS] if x["displayName"] == "sales_model")
    part = next(p for p in fabric.definitions[it["id"]]["parts"] if p["path"] == "review.json")
    return json.loads(base64.b64decode(part["payload"]))


def _one_copy() -> None:
    execute = server._execute_factory(None, None)
    n = execute("SELECT COUNT(*) AS n FROM [dbo].[sap_vbak] WHERE [MANDT] = '100' AND [VBELN] = '0000000001'")[0]["n"]
    if n == 1:
        try:
            execute("INSERT INTO [dbo].[sap_vbak] SELECT * FROM [dbo].[sap_vbak] WHERE [MANDT] = '100' AND [VBELN] = '0000000001'")
        except TypeError:                                 # an INSERT answers no rows
            pass


@pytest.fixture(scope="module", params=RUNS, ids=[r[0] for r in RUNS])
def run(request, served):  # noqa: F811
    name, w, h, scheme = request.param
    fabric, got = served["fresh"]()
    mp = pytest.MonkeyPatch()
    try:
        text = notebook_text(fabric, SILVER)
        cell = text[text.index("# ---- sap_vbak -> "):]
        cell = cell[:cell.index("write_silver(df")]
        if 'not_checked_keys["sap_vbak"] = ' not in cell:     # a build whose key was checked: made an older notebook
            assert len(DEDUP.findall(cell)) == 2, cell[:1500]
            text = DEDUP.sub("", text, count=2).replace('read_counts["sap_vbak"] = df.count()\n',
                                                       'read_counts["sap_vbak"] = df.count()\nnot_checked_keys["sap_vbak"] = ["MANDT", "VBELN"]\n', 1)
            set_notebook(fabric, SILVER, text)
        before = notebook_text(fabric, SILVER)
        _one_copy()
        pid = _review(fabric)["plan_id"]
        s3.health_rows(mp, [{**s3.health_row(pid, "key", "silver.sap_vbak", "fail", 1), "rule": "SAP pack", "baseline": 0}])
        writes = list(fabric.writes)
        shots = os.environ.get("FIX1_SHOTS", "")
        if shots:
            Path(shots).mkdir(parents=True, exist_ok=True)
        prefix = str(Path(shots) / f"FIX1-{name}") if shots else ""
        axe = str(AXE_JS) if AXE_JS.is_file() else ""
        r = subprocess.run(["node", str(TESTS / "fix1_care_browser.js"), served["origin"], str(w), str(h), scheme, axe, prefix],
                           capture_output=True, text=True, timeout=600, cwd=TESTS.parent)
        assert r.returncode == 0, r.stderr[-4000:]
        out = json.loads(r.stdout)
        assert not out.get("fatal"), out.get("fatal")
        out.update(axe=bool(axe), token=served["token"], fabric=fabric, writes_before=writes, made=got["made"], before=before,
                   after=notebook_text(fabric, SILVER))
        return out
    finally:
        mp.undo()


def test_the_walk_has_no_console_error(run):
    assert run["errors"] == []


def test_the_card_says_it_in_counts_and_offers_both_fixes(run):
    assert run["fixesLabel"] == "Guided fixes" and run["fixes"].startswith("Guided fixes")
    assert "Duplicate keys: silver.sap_vbak" in run["fixes"] and "Counts only: no key value is shown." in run["fixes"]
    assert "Count another key" in run["fixes"] and "Add a de-duplication step to silver" in run["fixes"]
    assert "Count another key (Duplicate keys)" in run["buttons"]
    assert "Add a de-duplication step to silver (Duplicate keys)" in run["buttons"]


def test_the_dry_run_shows_the_notebooks_diff_and_the_counts(run):
    assert run["legend"].startswith("Of rows that share MANDT + VBELN, which stays?")
    assert run["checked"] == "AEDAT" or run["checked"].startswith("(a content hash")
    assert "This is the dry run: nothing is written until you confirm." in run["dry"]
    assert "appear" in run["dry"] and "times." in run["dry"] and "validate_plan's key check" in run["dry"]
    assert '+df = keep_latest(df, ["MANDT", "VBELN"],' in run["diff"] and '-not_checked_keys["sap_vbak"]' in run["diff"]
    assert run["diffLabel"] == "The change to demo_lh_silver"


def test_the_dialog_names_the_notebook_and_the_yes_writes_it_then_undo_writes_it_back(run):
    assert "demo_lh_silver" in run["dialog"] and "no row is deleted" in run["dialog"] and run["dialogFocus"] == "app-confirm-h"
    assert run["done"].startswith("Wrote the new definition of demo_lh_silver")
    assert "Undo writes the version from before the fix back to demo_lh_silver" in run["undoDry"]
    assert run["undone"].startswith("Undo wrote the version from before the fix back to demo_lh_silver")
    new = run["fabric"].writes[len(run["writes_before"]):]
    assert len(new) == 2 and all(u.endswith("/updateDefinition") for _, u in new)      # the fix, then its Undo
    assert run["after"] == run["before"] and len(run["fabric"].created()) == run["made"]
    assert run["fabric"].started_runs == []


def test_nothing_secret_and_no_key_value_is_in_the_page(run):
    assert run["token"] not in run["html"] and s.TID not in run["html"] and COPIED not in run["html"]


def test_it_fits_a_phone_and_axe_finds_nothing(run):
    assert all(o <= 0 for _, o in run["overflow"]), run["overflow"]
    if not run["axe"]:
        pytest.skip("axe-core is not installed (tests/fixtures/a11y1_axe)")
    assert run["violations"] == [], run["violations"]
