"""DOCSFIX1 (27 December 2026): every docs page renders with each operator switch that registers a tool, and the tool
table has a row for a switch's tools exactly while the switch is on.

Found by DOCSGAP1 (#658): with KRUSGRAPH_CHANGES=1, /docs answered 500 (answer_pages.built_live had no item name for
apply_change, and the Where it runs page did not see apply_change's dry_run default, its def being indented behind the
switch), and with KRUSGRAPH_CHANGES=1 or KRUSGRAPH_REPO_HINTS=1 the tool table had no row for propose_change,
apply_change or analyze_repo, which tool_status gives a status once the switch is on (pages._tool_statuses refuses a
table that differs from tool_status).

The switches are read from the docs' own entries under "Tools an operator switch registers" (tests/
test_docsgap1_switch_tools_docs.py checks those against server.py), so a new switch-registered tool is covered here
without a list kept by hand. Each switch runs in a fresh process, as a switch is read when the server is imported:

- every docs page, its Markdown twin for the pages with the tool table, /docs.md and /llms-full.txt answer 200;
- a tool the switch registers has a row in the tool table (on /docs/reference/tools, its twin, /docs.md and
  /llms-full.txt) when it has a status in tool_status, and no row otherwise (ingest_plan_draft, cost_sweep and
  sweep_apply have no status and only their entry in the section); with every switch off, none of them has a row;
- the tool table's rows are tool_status.STATUS, no more and no less, in each state.
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "fabric_backend" / "page_templates" / "DOCS.md"
HEADING = "#### Tools an operator switch registers"
ENTRY = re.compile(r"- \*\*`(\w+)`\*\* \(switch `(KRUSGRAPH_[A-Z0-9_]+)=1`\)")
TABLE_PAGE = "/docs/reference/tools"
MD_PAGES = (TABLE_PAGE + ".md", "/docs.md", "/llms-full.txt")

_RUN = r"""
import asyncio, json, os, re
from starlette.testclient import TestClient
from fabric_backend import server, pages, tool_status
os.environ["PRODUCT_NAME"] = "Krusgraph"
os.environ["MCP_PUBLIC_URL"] = "https://krusgraph.test/mcp"
md_pages = %r
table_page = %r
tools = sorted(t.name for t in asyncio.run(server._list_every_tool()))
paths = [p["path"] for p in pages.docs_pages()]
codes, rows = {}, {}
with TestClient(server.build_app()) as c:
    for path in paths + list(md_pages):
        r = c.get(path)
        codes[path] = r.status_code
        if path in md_pages and r.status_code == 200:          # the tool table: its header, then its rows
            [table] = re.findall(r"^\| Tool \| Status \| What it changes \| Does \| Arguments \|\n((?:\|.*\n)+)", r.text, re.M)
            rows[path] = re.findall(r"^\| `(\w+)` \| ", table, re.M)
    html = c.get(table_page)
    codes[table_page] = html.status_code
    [table] = re.findall(r"<th>Tool</th><th>Status</th><th>What it changes</th><th>Does</th><th>Arguments</th>(.*?)</table>",
                         html.text, re.S)
    rows[table_page] = re.findall(r"<tr><td><code>(\w+)</code></td>", table)
print("STATE " + json.dumps({"tools": tools, "status": sorted(tool_status.STATUS), "codes": codes, "rows": rows}))
""" % (MD_PAGES, TABLE_PAGE)


def _switches() -> dict[str, set[str]]:
    """{switch: the tools whose entry names it} from the docs' section on switch-registered tools."""
    part = TEMPLATE.read_text(encoding="utf-8").split(HEADING, 1)[1].split("\n### ", 1)[0]
    out: dict[str, set[str]] = {}
    for tool, switch in ENTRY.findall(part):
        out.setdefault(switch, set()).add(tool)
    return out


SWITCHES = _switches()


def _state(switch: str | None) -> dict:
    env = {k: v for k, v in os.environ.items() if not k.startswith("KRUSGRAPH_")}
    env.update({"PYTHONPATH": str(ROOT), "KRUSGRAPH_ADVANCED_TOOLS": "1"})      # as conftest sets it
    env.pop("MCP_PUBLIC_URL", None)
    if switch:
        env[switch] = "1"
    run = subprocess.run([sys.executable, "-c", _RUN], env=env, capture_output=True, text=True, cwd=ROOT, timeout=600)
    lines = [ln for ln in run.stdout.splitlines() if ln.startswith("STATE ")]
    assert run.returncode == 0 and len(lines) == 1, f"{switch or 'every switch off'}: {run.stderr[-3000:]}"
    return json.loads(lines[0][len("STATE "):])


@pytest.fixture(scope="module")
def off() -> dict:
    return _state(None)


def test_the_section_names_the_switches_of_the_lfd_demo_and_the_others():
    """The switches the bug was found with are among those read from the section, so the test below covers them."""
    assert {"KRUSGRAPH_CHANGES", "KRUSGRAPH_REPO_HINTS", "KRUSGRAPH_MATCH_RECORDS"} <= set(SWITCHES), sorted(SWITCHES)
    assert SWITCHES["KRUSGRAPH_CHANGES"] == {"propose_change", "apply_change"}
    assert {"match_records", "analyze_repo", "ingest_plan_draft", "cost_sweep", "sweep_apply"} <= set().union(*SWITCHES.values())


def _check(state: dict, label: str) -> None:
    bad = {p: c for p, c in state["codes"].items() if c != 200}
    assert not bad, f"{label}: {bad}"
    assert len(state["codes"]) > 50, f"{label}: only {len(state['codes'])} pages were read"
    assert set(state["rows"]) == {TABLE_PAGE, *MD_PAGES}, f"{label}: {sorted(state['rows'])}"
    for page, names in state["rows"].items():
        assert len(names) == len(set(names)), f"{label}, {page}: a tool has two rows"
        assert set(names) == set(state["status"]), (f"{label}, {page}: rows without a status "
                                                    f"{sorted(set(names) - set(state['status']))}, statuses without a row "
                                                    f"{sorted(set(state['status']) - set(names))}")


def test_every_docs_page_renders_with_every_switch_off_and_no_switch_tool_has_a_row(off):
    _check(off, "every switch off")
    gated = set().union(*SWITCHES.values())
    assert not gated & set(off["tools"]), sorted(gated & set(off["tools"]))
    for page, names in off["rows"].items():
        assert not gated & set(names), (page, sorted(gated & set(names)))


@pytest.mark.parametrize("switch", sorted(SWITCHES))
def test_every_docs_page_renders_with_the_switch_on_and_its_tools_have_rows_when_they_have_a_status(switch, off):
    on = _state(switch)
    _check(on, f"{switch}=1")
    added = set(on["tools"]) - set(off["tools"])
    assert added == SWITCHES[switch], f"{switch}=1 registers {sorted(added)}, the docs name {sorted(SWITCHES[switch])}"
    for tool in sorted(added):
        has_status = tool in on["status"]
        for page, names in on["rows"].items():
            assert (tool in names) is has_status, (f"{switch}=1, {page}: {tool} "
                                                   f"{'has no row' if has_status else 'has a row'} in the tool table, "
                                                   f"and it {'has' if has_status else 'has no'} status in tool_status")
    assert set(on["rows"][TABLE_PAGE]) - set(off["rows"][TABLE_PAGE]) == added & set(on["status"])
