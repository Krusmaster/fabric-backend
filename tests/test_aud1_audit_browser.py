"""Round AUD1 (22 December 2026, experimental): the data audit in /app, in Chromium (tests/aud1_audit_browser.js), at
390 x 800 and 1280 x 900, light and dark, with axe-core on the audit at each stop. The hosted app is AP2's (the synthetic
SAP demo and an in-memory Fabric, tests/test_ap2_browser.py's `served`) with KRUSGRAPH_AUDIT on.

Checked: the audit opens first and the chat is one tap away; "Try the sample shop" is one press to the result card;
the card fits one screen at 390 x 800 and does not scroll; it says the status in words, three counted numbers, three
sentences and what can be built, with the Fabric term in small text; the report opens under it, with its sections, a
print stylesheet that leaves it alone on the page and the .md and .json files, which hold no row value of seed.py;
"Build from this audit" opens the sample's own dry run (no request to /app/api/build) and, on your own data, today's
dry run through /app/api/build (action dry_run, nothing else); nothing scrolls sideways; no axe-core violation.
The presses and the time from the first press to the card are printed (pytest -s) for the round's report.

Screenshots: set AUD1_SHOTS to a folder to keep them."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

pytest.importorskip("jwt")
pytest.importorskip("uvicorn")

from fabric_backend import guided_app, guided_audit  # noqa: E402
from test_ap2_browser import served  # noqa: E402,F401  (served: AP2's hosted app, reused)
from test_aud1_audit import banned_in, seed_values  # noqa: E402

TESTS = Path(__file__).parent
ROOT = TESTS.parent
AXE_JS = TESTS / "fixtures" / "a11y1_axe" / "node_modules" / "axe-core" / "axe.min.js"
RUNS = [("390", 390, 800, "light"), ("390", 390, 800, "dark"), ("1280", 1280, 900, "light"), ("1280", 1280, 900, "dark")]


@pytest.fixture(scope="module", params=RUNS, ids=[f"{r[0]}-{r[3]}" for r in RUNS])
def run(request, served):  # noqa: F811
    name, w, h, scheme = request.param
    mp = pytest.MonkeyPatch()
    mp.setenv(guided_audit.ENV, "on")
    served["fresh"]()
    guided_app.LAST.clear()
    guided_app.SAMPLE.clear()
    shots = os.environ.get("AUD1_SHOTS", "")
    prefix = str(Path(shots) / f"AUD1-{name}-{scheme}") if shots else ""
    if shots:
        Path(shots).mkdir(parents=True, exist_ok=True)
    axe = str(AXE_JS) if AXE_JS.is_file() else ""
    try:
        r = subprocess.run(["node", str(TESTS / "aud1_audit_browser.js"), served["origin"], str(w), str(h), scheme, axe, prefix],
                           capture_output=True, text=True, timeout=600, cwd=ROOT)
    finally:
        mp.undo()
    assert r.returncode == 0, r.stderr[-4000:]
    out = json.loads(r.stdout)
    assert not out.get("fatal"), out.get("fatal")
    out["axe"] = bool(axe)
    print(f"\nAUD1 {name}-{scheme}: presses {out['presses']}, ms to the result card {out['ms']}")
    return out


def test_the_walk_has_no_console_error(run):
    assert run["errors"] == []


def test_the_audit_opens_first_and_the_chat_is_one_tap_away(run):
    assert run["auditFirst"] is True and run["chatShown"] is False
    assert "Where is your data?" in run["whereText"]
    assert run["chatAfter"] is True and run["auditAfter"] is False


def test_the_sample_is_one_press_to_the_card_and_your_own_data_two(run):
    assert run["presses"] == {"sample": 1, "own": 2}
    assert run["ms"]["sample"] > 0 and run["ms"]["own"] > 0
    assert "Reading your tables" in run["readingText"]
    assert "demo" in run["pathText"] and "demo_lh" in run["pathText"] and "dbo" in run["pathText"]


def test_the_card_fits_one_screen_and_does_not_scroll(run):
    for c in (run["sampleCard"], run["ownCard"]):
        assert c["scroll"] <= 0, c
        assert c["height"] <= c["inner"] - c["under"], c          # below the site's sticky header, on one screen
        assert c["top"] >= c["under"] - 1 and c["bottom"] <= c["inner"] + 1, c
        assert c["small"] == 0, c                                  # every button at least 44 px high


def test_the_card_says_status_numbers_three_sentences_and_what_to_build(run):
    c = run["sampleCard"]
    assert c["status"] == "Ready to build, with 1 question left"
    assert c["numbers"] == ["6 of 6 links hold", "6 of 6 keys hold", "1 need you"]
    assert c["sentences"][0] == "6 of your 6 links hold when I count the rows."
    assert len(c["sentences"]) == 3 and all(len(s.split()) <= 25 for s in c["sentences"])
    assert any(b.startswith("A clean copy of your tables") and "silver notebook" in b for b in c["build"]), c["build"]
    assert c["buttons"] == ["See the whole audit", "Build from this audit"]
    assert c["mapLabel"].startswith("Map of 7 tables and 6 links: 6 hold")
    assert "32 of your 34 links hold when I count the rows." in run["ownCard"]["sentences"][0]


def test_the_report_has_its_sections_and_files_with_no_row_value(run):
    for h in ("Summary", "Tables and roles", "What makes each row unique (keys)", "Links between tables (relationships)",
              "What needs a person", "Totals that a join repeats", "Columns that look like personal data",
              "What was not read or counted", "Next steps"):
        assert h in run["reportHeads"], h
    names = sorted(run["files"])
    assert names == ["Sample_shop_shop_data_audit.json", "Sample_shop_shop_data_audit.md"]
    rep = json.loads(run["files"]["Sample_shop_shop_data_audit.json"])
    assert rep["format"] == "krusgraph-data-audit" and rep["sample"] is True
    text = run["reportText"] + "\n".join(run["files"].values()) + run["pageText"]
    leaked = [v for v in seed_values() if v in text]
    assert leaked == []


def test_print_leaves_the_report_alone(run):
    p = run["print"]
    assert p["report"] is True and p["card"] == "none" and p["chat"] == "none" and p["header"] == "none"


def test_build_from_this_audit_opens_todays_dry_run(run):
    assert run["buildsOnSample"] == 0                               # the sample's dry run is a step, as in the chat
    assert "shop_model" in run["sampleDry"] and guided_app.SAMPLE_LINE in run["sampleDry"]
    own = [json.loads(b) for b in run["builds"]]
    assert own and all(b["action"] == "dry_run" for b in own)       # never confirm or create
    assert "Create is in the step-by-step path" in run["ownDry"]
    assert all(json.loads(a)["action"] == "report" for a in run["audits"])


def test_no_banned_word_on_the_page(run):
    assert banned_in(run["pageText"] + run["reportText"]) == []


def test_axe_finds_nothing_and_nothing_scrolls_sideways(run):
    assert all(x <= 0 for _, x in run["overflow"]), run["overflow"]
    if not run["axe"]:
        pytest.skip("axe-core is not installed (tests/fixtures/a11y1_axe)")
    assert run["violations"] == []
