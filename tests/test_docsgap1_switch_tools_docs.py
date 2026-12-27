"""DOCSGAP1 (27 December 2026): a tool that an operator switch registers has an entry in the public tool docs.

The tool table on /docs/reference/tools holds the tools the server registers by default, and
tests/test_docs3_examples.py fails when a registered tool has no row there. A tool registered only behind a switch
(`if <switch>.on(): ... mcp.tool(...)` in server.py) was not covered: it is not registered while the tests run. Here,
from the code and not from a list kept by hand:

- every tool server.py registers inside an `if` has an entry under "Tools an operator switch registers", and the
  section names no other tool;
- the switch the entry names registers the tool (a fresh process with only that switch set), and the tool is not
  registered without it;
- the entry's example call names the tool and only its own arguments;
- a creating tool's entry says it answers with a dry run and changes Fabric only with dry_run=false; the others say
  they create nothing;
- what the entry says about /mcp/read is what read_address serves;
- each entry carries the LIVE-TEST.md words "Not yet tried live".
"""
import ast
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
HEADING = "#### Tools an operator switch registers"
ENTRY = re.compile(r"^- \*\*`(\w+)`\*\* \(switch `(KRUSGRAPH_[A-Z0-9_]+)=1`\)\. (.*?)(?=^- \*\*`|\Z)", re.S | re.M)
EXAMPLE = re.compile(r"Example:\s*`(\w+\(.*?\))`", re.S)

_LIST = """
import asyncio, json
from fabric_backend import server, read_address
out = {}
for t in asyncio.run(server._list_every_tool()):
    out[t.name] = {"args": sorted((t.input_schema or {}).get("properties", {})),
                   "why_not": read_address.why_not(t.name, t.annotations)}
print("TOOLS " + json.dumps(out))
"""


def _gated_in_code() -> set[str]:
    """The tools server.py registers inside an indented block: `name = mcp.tool(...)(name)` or `@mcp.tool` + def."""
    lines = (ROOT / "fabric_backend" / "server.py").read_text(encoding="utf-8").splitlines()
    names = set()
    for i, ln in enumerate(lines):
        m = re.match(r"^\s+(\w+) = mcp\.tool\(", ln)
        if m:
            names.add(m.group(1))
        elif re.match(r"^\s+@mcp\.tool\(", ln):
            d = next(re.match(r"^\s+def (\w+)\(", x) for x in lines[i + 1:i + 6] if re.match(r"^\s+def \w+\(", x))
            names.add(d.group(1))
    return names


def _tools(switch: str | None) -> dict[str, dict]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("KRUSGRAPH_")}
    if switch:
        env[switch] = "1"
    env["PYTHONPATH"] = str(ROOT)
    run = subprocess.run([sys.executable, "-c", _LIST], env=env, capture_output=True, text=True, check=True, cwd=ROOT,
                         timeout=120)
    [line] = [ln for ln in run.stdout.splitlines() if ln.startswith("TOOLS ")]
    return json.loads(line[len("TOOLS "):])


@pytest.fixture(scope="module")
def section() -> dict[str, tuple[str, str]]:
    from fabric_backend import pages
    md = pages.docs_md()
    assert HEADING in md
    part = md.split(HEADING, 1)[1].split("\n### ", 1)[0]
    found = {name: (switch, text) for name, switch, text in ENTRY.findall(part)}
    assert len(found) == part.count("\n- **`"), "an entry is not in the form - **`tool`** (switch `KRUSGRAPH_X=1`). ..."
    return found


@pytest.fixture(scope="module")
def default_tools() -> dict[str, dict]:
    return _tools(None)


@pytest.fixture(scope="module")
def by_switch(section) -> dict[str, dict[str, dict]]:
    return {switch: _tools(switch) for switch in sorted({s for s, _ in section.values()})}


def test_every_gated_tool_in_the_code_has_an_entry_and_the_section_names_no_other(section):
    gated = _gated_in_code()
    assert gated, "no switch-registered tool found in server.py: the pattern no longer matches the code"
    assert not gated - set(section), (f"{sorted(gated - set(section))} are registered behind a switch but have no entry "
                                      f"under '{HEADING}' in fabric_backend/page_templates/DOCS.md")
    assert not set(section) - gated, f"not registered behind a switch: {sorted(set(section) - gated)}"


def test_the_named_switch_registers_the_tool_and_it_is_absent_without_it(section, default_tools, by_switch):
    for name, (switch, _) in section.items():
        assert name not in default_tools, f"{name} is registered with every switch off: it belongs in the tool table"
        assert name in by_switch[switch], f"{name}: {switch}=1 does not register it"


def test_each_example_names_the_tool_and_only_its_arguments(section, by_switch):
    for name, (switch, text) in section.items():
        calls = EXAMPLE.findall(text)
        assert len(calls) == 1, f"{name}: one example call, found {len(calls)}"
        node = ast.parse(calls[0].replace("...", "Ellipsis"), mode="eval").body
        assert isinstance(node, ast.Call) and node.func.id == name, (name, calls[0])
        args = {k.arg for k in node.keywords}
        assert args and args <= set(by_switch[switch][name]["args"]), (
            f"{name}: {sorted(args - set(by_switch[switch][name]['args']))} are not its arguments")
        assert "dry_run=false" not in calls[0] and "show_personal_data" not in calls[0], name


def test_creating_reading_and_the_read_address_are_said_as_the_code_has_them(section, by_switch):
    from fabric_backend import read_address
    for name, (switch, text) in section.items():
        why = by_switch[switch][name]["why_not"]
        flat = " ".join(text.split())
        if why == read_address.CREATES:
            assert "answers with a dry run" in flat and "`dry_run=false`" in flat and "never deletes" in flat, name
            assert "Creates nothing" not in flat, name
        else:
            assert "Creates nothing" in flat, name
        assert ("Served at `/mcp/read`" in flat) is (why is None), (name, why)
        assert ("Not served at `/mcp/read`" in flat) is (why is not None), (name, why)


def test_each_entry_says_not_yet_tried_live(section):
    from fabric_backend import tool_status
    for name, (_, text) in section.items():
        assert "**Not yet tried live" in " ".join(text.split()), name
        assert name not in tool_status.LIVE, f"{name} has a live run now: change its entry"
