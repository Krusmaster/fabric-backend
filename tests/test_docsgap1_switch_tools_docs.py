"""DOCSGAP1 (27 December 2026): a tool that an operator switch registers has an entry in the public tool docs.

The tool table on /docs/reference/tools holds the tools the server registers by default, and
tests/test_docs3_examples.py fails when a registered tool has no row there. A tool registered only behind a switch
(`if <switch>.on(): ... mcp.tool(...)` in server.py) was not covered: it is not registered while the tests run. Here,
from the code and not from a list kept by hand:

- every tool server.py registers inside an `if` has an entry under "Tools an operator switch registers" in
  DOCS.md, and the section names no other tool;
- the switch the entry names registers the tool (a fresh process with only that switch set), and the tool is not
  registered without it;
- a tool whose status exists only with its switch (tool_status.py: LFD5, GR1, SCAN2, "off, it has no status, so no
  page names it") has its entry behind a {{#IF}}: the section, with the page's own variables (pages._vars), leaves
  it out with every switch off and shows it with its switch on; every other entry is shown in both states. The
  section is cut from the whole page as pages.docs_md() renders it (DOCSFIX1: /docs renders with each switch on, so
  the test no longer renders the section alone; tests/test_docsfix1_switch_tools_render.py checks the pages);
- the entry's example call names the tool and only its own arguments;
- a creating tool's entry says it answers with a dry run and changes Fabric only with dry_run=false; the others say
  they create nothing;
- what the entry says about /mcp/read is what read_address serves;
- the section says each of them is experimental, since none has a live run in tool_status.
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
TEMPLATE = ROOT / "fabric_backend" / "page_templates" / "DOCS.md"
HEADING = "#### Tools an operator switch registers"
ENTRY = re.compile(r"^(?:\{\{/IF\}\})?(?:\{\{#IF (\w+)\}\})?- \*\*`(\w+)`\*\* \(switch `(KRUSGRAPH_[A-Z0-9_]+)=1`\)\. "
                   r"(.*?)(?=^(?:\{\{/IF\}\})?(?:\{\{#IF \w+\}\})?- \*\*`|^\{\{/IF\}\}\s*\Z|\Z)", re.S | re.M)
NAMED = re.compile(r"^- \*\*`(\w+)`\*\* \(switch", re.M)
EXAMPLE = re.compile(r"Example:\s*`(\w+\(.*?\))`", re.S)

_RUN = """
import asyncio, json
from fabric_backend import server, read_address, tool_status, pages, tool_listing
tools = {}
for t in asyncio.run(server._list_every_tool()):
    tools[t.name] = {"args": sorted((t.input_schema or {}).get("properties", {})),
                     "why_not": read_address.why_not(t.name, t.annotations)}
part = pages.docs_md().split(%r, 1)[1].split("\\n### ", 1)[0]
print("STATE " + json.dumps({"tools": tools, "status": sorted(tool_status.STATUS), "part": part,
                             "default": list(tool_listing.default_names())}))
""" % HEADING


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


def _state(switch: str | None) -> dict:
    env = {k: v for k, v in os.environ.items() if not k.startswith("KRUSGRAPH_")}
    if switch:
        env[switch] = "1"
    env["PYTHONPATH"] = str(ROOT)
    run = subprocess.run([sys.executable, "-c", _RUN], env=env, capture_output=True, text=True, check=True, cwd=ROOT,
                         timeout=180)
    [line] = [ln for ln in run.stdout.splitlines() if ln.startswith("STATE ")]
    return json.loads(line[len("STATE "):])


@pytest.fixture(scope="module")
def section() -> dict[str, tuple[str | None, str, str]]:
    """{tool: (the {{#IF}} variable or None, switch, text)} from the template, every entry whatever the switches."""
    raw = TEMPLATE.read_text(encoding="utf-8")
    assert raw.count(HEADING) == 1
    part = raw.split(HEADING, 1)[1].split("\n### ", 1)[0]
    found = {name: (cond or None, switch, text) for cond, name, switch, text in ENTRY.findall(part)}
    assert len(found) == part.count("- **`"), "an entry is not in the form - **`tool`** (switch `KRUSGRAPH_X=1`). ..."
    return found


@pytest.fixture(scope="module")
def off() -> dict:
    return _state(None)


@pytest.fixture(scope="module")
def by_switch(section) -> dict[str, dict]:
    return {switch: _state(switch) for switch in sorted({s for _, s, _ in section.values()})}


def test_every_gated_tool_in_the_code_has_an_entry_and_the_section_names_no_other(section):
    gated = _gated_in_code()
    assert gated, "no switch-registered tool found in server.py: the pattern no longer matches the code"
    assert not gated - set(section), (f"{sorted(gated - set(section))} are registered behind a switch but have no entry "
                                      f"under '{HEADING}' in fabric_backend/page_templates/DOCS.md")
    assert not set(section) - gated, f"not registered behind a switch: {sorted(set(section) - gated)}"


def test_the_named_switch_registers_the_tool_and_it_is_absent_without_it(section, off, by_switch):
    for name, (_, switch, _) in section.items():
        assert name not in off["tools"], f"{name} is registered with every switch off: it belongs in the tool table"
        assert name in by_switch[switch]["tools"], f"{name}: {switch}=1 does not register it"


def test_an_entry_is_hidden_with_its_switch_off_exactly_when_its_status_is(section, off, by_switch):
    """LFD5, GR1, SCAN2: a tool that has a status only with its switch on is named on no page while it is off."""
    shown_off = set(NAMED.findall(off["part"]))
    for name, (cond, switch, _) in section.items():
        hidden = name not in off["status"] and name in by_switch[switch]["status"]
        assert (name not in shown_off) is hidden, (f"{name}: with {switch} off the entry is "
                                                   f"{'shown' if name in shown_off else 'left out'}")
        assert (cond is not None) is hidden, (name, cond)
        assert name in NAMED.findall(by_switch[switch]["part"]), f"{name}: with {switch}=1 the entry is not shown"
        if hidden:
            assert f"`{name}`" not in off["part"], f"{name} is named in the section with {switch} off"
    assert {"propose_change", "apply_change"} - shown_off == {"propose_change", "apply_change"}   # LFD5


def test_each_example_names_the_tool_and_only_its_arguments(section, by_switch):
    for name, (_, switch, text) in section.items():
        calls = EXAMPLE.findall(text)
        assert len(calls) == 1, f"{name}: one example call, found {len(calls)}"
        node = ast.parse(calls[0].replace("...", "Ellipsis"), mode="eval").body
        assert isinstance(node, ast.Call) and node.func.id == name, (name, calls[0])
        args = {k.arg for k in node.keywords}
        schema = set(by_switch[switch]["tools"][name]["args"])
        assert args and args <= schema, f"{name}: {sorted(args - schema)} are not its arguments"
        assert "dry_run=false" not in calls[0] and "show_personal_data" not in calls[0], name


def test_creating_reading_and_the_read_address_are_said_as_the_code_has_them(section, by_switch):
    from fabric_backend import read_address
    for name, (_, switch, text) in section.items():
        why = by_switch[switch]["tools"][name]["why_not"]
        flat = " ".join(text.split())
        if why == read_address.CREATES:
            assert "answers with a dry run" in flat and "`dry_run=false`" in flat and "never deletes" in flat, name
            assert "Creates nothing" not in flat, name
        else:
            assert "Creates nothing" in flat, name
        assert ("Served at `/mcp/read`" in flat) is (why is None), (name, why)
        assert ("Not served at `/mcp/read`" in flat) is (why is not None), (name, why)
        assert ("Listed after the guided path's tools" in flat) is (name in by_switch[switch]["default"]), name


def test_the_section_says_experimental_while_no_entry_has_a_live_run(section):
    from fabric_backend import tool_status
    intro = TEMPLATE.read_text(encoding="utf-8").split(HEADING, 1)[1].split("- **`", 1)[0]
    assert "Each of them is experimental." in " ".join(intro.split())
    for name in section:
        assert name not in tool_status.LIVE, f"{name} has a live run now: change its entry"
