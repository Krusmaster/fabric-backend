"""Round APPAR2 (3) (18 December 2026, experimental, as the agent pane): a table the Fabric data agent writes in its
answer is drawn as a table in /app's agent pane. The rules (agent.js parts()): a header line that starts and ends with
"|", a separator line of dashes (":" allowed) with as many cells, then the lines with as many cells; at most 200 rows.
Every other line is text as before (one paragraph per run of text), and a block that breaks a rule stays text. Cells
are set with textContent, so markup in an answer stays text; the answer's words are not changed; no model.

In Chromium (tests/appar2_agent_tables_browser.js, tests/test_vl6_split_agent.py's hosted app with a fake data agent
whose answer the question picks) at 1280 px light and 390 px dark: the plain answer is one paragraph as before; a
table between two paragraphs becomes text, table, text with header cells (scope col) and rows; a block without a
separator, or a separator with another number of cells, stays text; markup in a cell is text; a wide table scrolls in
its own focusable, named region and the page does not scroll sideways; axe-core."""
from __future__ import annotations

import json
import os
import subprocess

import pytest

from test_vl6_split_agent import ROOT, TESTS, served, vl4c  # noqa: F401  (VL6's hosted app with every switch on)

SHOTS = os.environ.get("APPAR2_SHOTS", "")
JS = (ROOT / "fabric_backend" / "static" / "studio" / "agent.js").read_text(encoding="utf-8")
ATTACK = '<img src=x onerror="window.__attack=1">'
WIDE = " | ".join(f"Column number {i} with a long name" for i in range(8))
ANSWERS = {
    "plain": "Alpha AB has 12 open orders.",
    "table": "Open orders by customer:\n\n| Customer | Open orders |\n| --- | ---: |\n| Alpha AB | 12 |\n| Beta AB | 3 |\n\nTwo customers have open orders.",
    "no separator": "| Customer | Open orders |\n| Alpha AB | 12 |",
    "other count": "| Customer | Open orders |\n| --- |\n| Alpha AB | 12 |",
    "markup": f"| Customer | Note |\n|---|---|\n| Alpha AB | {ATTACK} |",
    "wide": f"| {WIDE} |\n|{'---|' * 8}\n| {' | '.join(str(i) for i in range(8))} |",
}


def test_cells_are_text_and_no_markup_is_built():
    body = JS.split("function drawAnswer(", 1)[1].split("\n  }\n", 1)[0]
    assert "innerHTML" not in body and "insertAdjacentHTML" not in body
    assert "innerHTML" not in JS.split("function parts(", 1)[1].split("\n  }\n", 1)[0]
    assert "var MAX_ROWS = 200;" in JS


RUNS = [("1280-light", 1280, 900, "light"), ("390-dark", 390, 844, "dark")]


@pytest.fixture(scope="module", params=RUNS, ids=[r[0] for r in RUNS])
def run(request, served):  # noqa: F811
    name, w, h, scheme = request.param
    agents = served["agents"]
    agents.ask = lambda ws, agent, q: {"answer": ANSWERS[q], "tool": "alpha_sales_agent"}
    r = subprocess.run(["node", str(TESTS / "appar2_agent_tables_browser.js"), served["origin"], str(w), str(h), scheme,
                        str(vl4c.AXE_JS), json.dumps(list(ANSWERS))] + ([SHOTS] if SHOTS else []),
                       capture_output=True, text=True, timeout=600, cwd=ROOT)
    assert r.returncode == 0, r.stderr[-4000:]
    out = json.loads(r.stdout)
    assert not out.get("fatal"), out.get("fatal")
    return out


def _by(run):
    return {a["q"]: a for a in run["answers"]}


def test_browser_a_plain_answer_is_one_paragraph_as_before(run):
    a = _by(run)["plain"]
    assert a["kind"] == "answer" and a["texts"] == [ANSWERS["plain"]] and a["tables"] == []


def test_browser_a_table_is_drawn_between_its_text(run):
    a = _by(run)["table"]
    assert a["texts"] == ["Open orders by customer:", "Two customers have open orders."]
    (t,) = a["tables"]
    assert t["head"] == ["Customer", "Open orders"] and t["scope"] == ["col", "col"]
    assert t["rows"] == [["Alpha AB", "12"], ["Beta AB", "3"]]
    assert t["tabindex"] == "0" and t["role"] == "region" and t["label"].startswith("Table ")


@pytest.mark.parametrize("q", ["no separator", "other count"])
def test_browser_a_block_that_breaks_a_rule_stays_text(run, q):
    a = _by(run)[q]
    assert a["tables"] == [] and a["texts"] == [ANSWERS[q]]


def test_browser_markup_in_a_cell_is_text(run):
    a = _by(run)["markup"]
    assert a["tables"][0]["rows"] == [["Alpha AB", ATTACK]]
    assert "img" not in a["tags"] and run["attack"] == 0
    for x in run["answers"]:
        assert set(x["tags"]) <= {"p", "div", "table", "thead", "tbody", "tr", "th", "td"}, x["tags"]


def test_browser_a_wide_table_scrolls_in_its_own_region(run):
    (t,) = _by(run)["wide"]["tables"]
    assert len(t["head"]) == 8 and t["fits"]
    assert run["overflow"] <= 0


def test_browser_axe(run):
    assert run["errors"] == []
    assert run["violations"] == [], run["violations"]
