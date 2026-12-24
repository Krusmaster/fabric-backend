"""Round APFIX2 (2) (20 December 2026): /app's map says what was counted, and nothing more.

- In the check's map a link that holds said only "holds" in its Rows column, while a failed one says its rows not
  found. A link that holds now says the rows the check counted ("holds: 6 rows with a value"), from the count the
  server already sends with the map (rows_with_value); without that count it still says "holds".
- The map's lede in the split view said "Nothing is written to Fabric from it.", a second promise beside /app's head
  ("Nothing is written to Fabric until you confirm a Create."). The lede says what the map is; the head says the promise.

The page in Chromium (tests/apfix2_map_browser.js, the hosted app of
tests/test_vl6_split_agent.py with every switch on) at 1280 px light (the split view) and 390 px dark, with axe-core
and the sideways overflow. Set APFIX2_SHOTS to a folder to keep a screenshot."""
from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

import pytest

from test_vl6_split_agent import ROOT, TESTS, served, vl4c  # noqa: F401  (VL6's hosted app with every switch on)

SHOTS = os.environ.get("APFIX2_SHOTS", "")
JS = (ROOT / "fabric_backend" / "static" / "app.js").read_text(encoding="utf-8")
STUDIO = (ROOT / "fabric_backend" / "static" / "studio" / "studio.js").read_text(encoding="utf-8")


def test_a_holding_link_says_its_rows_from_the_servers_count():
    body = JS.split("function linksTable(m) {", 1)[1].split("\n  }\n", 1)[0]
    assert "typeof r.rows_with_value === 'number'" in body               # the server's own count, never one made up here
    assert "' rows') + ' with a value'" in body


def test_the_maps_lede_says_no_second_promise():
    lede = re.search(r"var lede = el\('p', 'muted tiny studio-lede', '([^']*)'\);", STUDIO).group(1)
    assert lede == "Read-only: the map shows what this session has read."
    assert "Nothing is written" not in lede


# ------------------------------------------------------------------ in Chromium ----------------------------------------

RUNS = [("1280-light", 1280, 900, "light"), ("390-dark", 390, 844, "dark")]


@pytest.fixture(scope="module", params=RUNS, ids=[r[0] for r in RUNS])
def run(request, served):  # noqa: F811
    name, w, h, scheme = request.param
    prefix = []
    if SHOTS:
        Path(SHOTS).mkdir(parents=True, exist_ok=True)
        prefix = [str(Path(SHOTS) / f"APFIX2-map-{name}")]
    r = subprocess.run(["node", str(TESTS / "apfix2_map_browser.js"), served["origin"], str(w), str(h), scheme, str(vl4c.AXE_JS)] + prefix,
                       capture_output=True, text=True, timeout=600, cwd=ROOT)
    assert r.returncode == 0, r.stderr[-4000:]
    out = json.loads(r.stdout)
    assert not out.get("fatal"), out.get("fatal")
    out["name"] = name
    return out


def test_browser_a_holding_link_says_the_rows_counted(run):
    rows = [cells[-1] for cells in run["links"]]
    held = [x for x in rows if x.startswith("holds")]
    assert held, rows
    assert all(re.fullmatch(r"holds: \d+ rows? with a value", x) for x in held), held


def test_browser_the_promise_is_said_once(run):
    assert run["lede"] == "Read-only: the map shows what this session has read."
    if run["name"].startswith("1280"):                                   # the split view: the map beside the chat
        assert run["studioShown"]
        assert run["promises"] == 1, run["promises"]


def test_browser_axe_and_no_sideways_scroll(run):
    assert run["errors"] == []
    assert run["axe"] == [] and run["overflow"] <= 0
