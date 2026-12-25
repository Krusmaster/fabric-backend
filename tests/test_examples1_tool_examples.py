"""EXAMPLES1 (25 December 2026): the example calls in the tool reference are what the tools answer, not hand-written.

tools/tool_examples.py calls each tool on the synthetic shop sample, offline, cuts the answer by fixed rules and writes
fabric_backend/page_templates/TOOL_EXAMPLES.md, which the docs page "Example calls" shows. Here:

- every example is made again and compared with the file, one tool at a time, so a failure names the tool and the
  command that refreshes the file;
- the docs show the file's text, every excerpt in it, as rendered Markdown and as the HTML page;
- every tool of the default listing, and every tool the server registers or the tool table names, has an example or
  a stated reason for having none, and no tool has both;
- the cut rules leave a mark for everything they leave out.
"""
import asyncio
import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def _tool():
    if "tool_examples" not in sys.modules:
        spec = importlib.util.spec_from_file_location("tool_examples", ROOT / "tools" / "tool_examples.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules["tool_examples"] = mod
        spec.loader.exec_module(mod)
    return sys.modules["tool_examples"]


te = _tool()
REFRESH = f"The examples in the docs differ from what the tools answer now. Refresh them with: {te.REFRESH}"
BLOCK = re.compile(r"^\*\*`(\w+)`\*\*\n\n`(.+?)`\n\n```json\n(.*?)\n```\n(?:\nAlso in the answer: (.+?)\.\n)?", re.S | re.M)


@pytest.fixture(scope="module")
def fresh() -> dict[str, dict]:
    """Every example, made now."""
    return te.run()


@pytest.fixture(scope="module")
def stored() -> dict[str, dict]:
    """Every example as the checked-in file holds it: {tool: {call, answer, left_out}}."""
    text = te.OUT.read_text(encoding="utf-8")
    return {name: {"call": call, "answer": json.loads(body), "left_out": re.findall(r"`([^`]+)`", left or "")}
            for name, call, body, left in BLOCK.findall(text)}


def test_the_file_holds_one_example_per_tool_in_the_list(stored):
    assert list(stored) == list(te.EXAMPLES), REFRESH


@pytest.mark.parametrize("name", list(te.EXAMPLES))
def test_each_example_is_what_the_tool_answers_now(name, fresh, stored):
    assert name in stored, f"{name}: no example in {te.OUT.name}. {REFRESH}"
    assert fresh[name]["call"] == stored[name]["call"], f"{name}: the call differs. {REFRESH}"
    assert fresh[name]["answer"] == stored[name]["answer"], f"{name}: the answer differs. {REFRESH}"
    assert fresh[name]["left_out"] == stored[name]["left_out"], f"{name}: the keys left out differ. {REFRESH}"


def test_the_whole_file_is_what_the_tool_writes(fresh):
    assert te.OUT.read_text(encoding="utf-8") == te.markdown(fresh), REFRESH


def test_the_command_line_check_passes_and_names_the_refresh_command(tmp_path, monkeypatch, capsys):
    assert te.main(["--check"]) == 0
    stale = tmp_path / "TOOL_EXAMPLES.md"
    stale.write_text(te.OUT.read_text(encoding="utf-8").replace('"customers"', '"clients"'), encoding="utf-8")
    monkeypatch.setattr(te, "OUT", stale)
    monkeypatch.setattr(te, "ROOT", tmp_path)
    capsys.readouterr()
    assert te.main(["--check"]) == 1
    assert te.REFRESH in capsys.readouterr().out


# ------------------------------------------------------------------ the docs show them ------------------------------

def test_the_docs_show_the_file_and_no_placeholder_is_left():
    from fabric_backend import pages
    md = pages.docs_md()
    assert "{{TOOL_EXAMPLES}}" not in md
    body = te.OUT.read_text(encoding="utf-8").split("\n", 1)[1].strip("\n")
    assert body in md, REFRESH
    assert te.MARK not in md                                   # the generated-file line stays in the file
    assert te.MARK.startswith(pages.TOOL_EXAMPLES_MARK)


def test_the_examples_page_shows_every_call_and_names_every_tool_without_one(fresh):
    from fabric_backend import pages
    [page] = [p for p in pages.docs_pages() if p["path"] == "/docs/reference/example-calls"]
    for name, ex in fresh.items():
        assert f"`{ex['call']}`" in page["md"], f"{name}: its call is not on the page. {REFRESH}"
        assert te.pretty(ex["answer"]) in page["md"], f"{name}: its answer is not on the page. {REFRESH}"
    for name, why in te.NO_EXAMPLE.items():
        assert f"- `{name}`: {why}." in page["md"], name


def test_every_call_in_an_example_uses_the_tools_own_argument_names():
    from fabric_backend import server
    schemas = {t.name: set((t.input_schema or {}).get("properties", {})) for t in asyncio.run(server.mcp.list_tools())}
    for name, (args, _) in te.EXAMPLES.items():
        assert set(args) <= schemas[name], f"{name}: {sorted(set(args) - schemas[name])} are not its arguments"


def test_a_creating_tools_example_is_its_dry_run(fresh):
    creating = [n for n in te.EXAMPLES if n.startswith("create_")]
    assert creating
    for name in creating:
        assert fresh[name]["answer"].get("dry_run") is True, f"{name}: the example must show the dry run"
        assert te.EXAMPLES[name][0].get("dry_run", True) is True
    assert "confirm" not in te.EXAMPLES["publish_catalog"][0] and te.EXAMPLES["publish_catalog"][0].get("dry_run", True) is True


# ------------------------------------------------------------------ every tool is accounted for ---------------------

def test_every_tool_of_the_default_listing_has_an_example_or_a_reason():
    from fabric_backend import tool_listing
    for name in tool_listing.DEFAULT:
        assert (name in te.EXAMPLES) != (name in te.NO_EXAMPLE), (
            f"{name} is in the default tool list: give it an example in tools/tool_examples.py EXAMPLES, or a line in "
            f"NO_EXAMPLE saying why it has none, then run: {te.REFRESH}")


def test_every_registered_tool_and_every_row_of_the_tool_table_has_an_example_or_a_reason():
    from fabric_backend import server, tool_listing, tool_status
    names = ({t.name for t in asyncio.run(server.mcp.list_tools())} | set(tool_status.STATUS)
             | set(tool_listing.DEFAULT) | set(tool_listing.MATCH_TOOLS))
    covered = set(te.EXAMPLES) | set(te.NO_EXAMPLE)
    assert not names - covered, (f"no example and no reason for {sorted(names - covered)}: add each to EXAMPLES or "
                                 f"NO_EXAMPLE in tools/tool_examples.py, then run: {te.REFRESH}")
    assert not covered - names - set(tool_listing.CHANGE_TOOLS), f"not tools of the server: {sorted(covered - names)}"
    assert not set(te.EXAMPLES) & set(te.NO_EXAMPLE), sorted(set(te.EXAMPLES) & set(te.NO_EXAMPLE))
    for name, why in te.NO_EXAMPLE.items():
        assert len(why) > 20 and not why.endswith("."), f"{name}: the reason is one plain clause"


def test_a_tool_without_an_example_does_not_run_on_the_sample_by_its_own_switch():
    """The two tools that take sample=true have an example; none of the tools without one takes it."""
    from fabric_backend import server
    takes = {t.name for t in asyncio.run(server.mcp.list_tools()) if "sample" in (t.input_schema or {}).get("properties", {})}
    assert takes and takes <= set(te.EXAMPLES), sorted(takes - set(te.EXAMPLES))


# ------------------------------------------------------------------ the cut rules -----------------------------------

def test_a_cut_says_how_much_it_left_out():
    assert te.cut(list(range(5))) == [0, 1, "… 3 more"]
    assert te.cut(list(range(te.ITEMS))) == list(range(te.ITEMS))
    long = "x" * (te.WHOLE + 7)
    assert te.cut(long) == "x" * te.CHARS + f"… ({te.WHOLE + 7 - te.CHARS} more characters)"
    assert te.cut("x" * te.WHOLE) == "x" * te.WHOLE              # a text just over CHARS is whole: the mark would be longer
    nested = {str(i): i for i in range(te.KEYS + 2)}
    assert te.cut(nested, depth=1) == {**{str(i): i for i in range(te.KEYS)}, "…": "2 more"}
    assert te.cut(nested) == nested                           # the top level is the list of chosen keys, never cut
    shown, left = te.excerpt({"a": [1, 2, 3], "b": {"c": "d", "e": 1}, "f": 2}, ["a", ["b", "c"]])
    assert shown == {"a": [1, 2, "… 1 more"], "b": {"c": "d"}} and left == ["f"]


def test_pretty_json_parses_back_to_the_same_value(fresh):
    for name, ex in fresh.items():
        assert json.loads(te.pretty(ex["answer"])) == ex["answer"], name
        assert max(len(line) for line in te.pretty({"k": [{"a": "b" * 30}] * 6}).split("\n")) <= te.WIDTH


def test_no_example_carries_todays_date_or_an_id_of_the_stand_in(fresh):
    """An excerpt is the same tomorrow: no date of the run, no token, and none of the stand-in workspace's ids."""
    import datetime
    import golden_support as gs
    text = json.dumps(fresh, ensure_ascii=False)
    today = datetime.date.today()
    for stamp in (today.isoformat(), today.strftime("%d %b %Y").lstrip("0"), today.strftime("%d %B %Y").lstrip("0")):
        if today != datetime.date(*te.RECORDED_ON):
            assert stamp not in text, stamp
    for secret in ("fabric-token", "sql-token", gs.WS, gs.LH, gs.EP, gs.SQL_HOST):
        assert secret not in text, secret
