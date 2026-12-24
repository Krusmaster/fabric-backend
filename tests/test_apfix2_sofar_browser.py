"""Round APFIX2 (4) (20 December 2026): "Your choices so far" (APFEAT2 (2)) after another schema and back.

The list keeps the decisions recorded and where the dry run builds for the three names chosen. Changing the schema
started that over, and so did coming back to the same schema: its Decisions row stayed hidden until Decide was shown
again, though the page had the answer already. What the page learnt for a workspace, source and schema is now kept per
those names, so a step back to them shows their Decisions (and Builds in) rows again at once; other names start
empty, as before.

In Chromium (tests/apfix2_sofar_browser.js, the hosted app of tests/test_appol1_app_browser.py) at 1280 px light and
390 px dark, with axe-core and the sideways overflow. Set APFIX2_SHOTS to a folder to keep a screenshot."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

from test_appol1_app_browser import AXE_JS, TESTS, served  # noqa: F401  (APPOL1's hosted app)

SHOTS = os.environ.get("APFIX2_SHOTS", "")
JS = (TESTS.parent / "fabric_backend" / "static" / "app.js").read_text(encoding="utf-8")
RUNS = [("1280-light", 1280, 900, "light"), ("390-dark", 390, 844, "dark")]


def test_what_was_learnt_is_kept_per_names():
    body = JS.split("function sofarRows() {", 1)[1].split("\n  }\n", 1)[0]
    assert "madeFor[made.key] = made;" in body and "made = madeFor[sofarKey()] ||" in body


@pytest.fixture(scope="module", params=RUNS, ids=[r[0] for r in RUNS])
def run(request, served):  # noqa: F811
    name, w, h, scheme = request.param
    served["fresh"]()
    prefix = []
    if SHOTS:
        Path(SHOTS).mkdir(parents=True, exist_ok=True)
        prefix = [str(Path(SHOTS) / f"APFIX2-sofar-{name}")]
    r = subprocess.run(["node", str(TESTS / "apfix2_sofar_browser.js"), served["origin"], str(w), str(h), scheme, str(AXE_JS)] + prefix,
                       capture_output=True, text=True, timeout=600, cwd=TESTS.parent)
    assert r.returncode == 0, r.stderr[-4000:]
    out = json.loads(r.stdout)
    assert not out.get("fatal"), out.get("fatal")
    return out


def test_browser_back_to_a_schema_shows_its_decisions_at_once(run):
    rows = run["rows"]
    assert ["Decisions", "1 recorded"] in rows["decided"], rows["decided"]
    assert "dbo" in run["schemas"], run["schemas"]
    assert not [r for r in rows["other"] if r[0] in ("Schema", "Decisions")], rows["other"]   # no schema chosen: no decisions
    assert ["Schema", "dbo"] in rows["back"] and ["Decisions", "1 recorded"] in rows["back"], rows["back"]


def test_browser_axe_and_no_sideways_scroll(run):
    assert run["errors"] == []
    assert [(k, v) for k, v in run["axe"].items() if v] == []
    assert [(k, v) for k, v in run["overflow"].items() if v > 0] == []
