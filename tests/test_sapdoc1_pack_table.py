"""SAPDOC1 (25 December 2026): the docs list what the SAP pack recognises, and the list is the pack's, not hand-written.

tools/sap_pack_table.py reads the SAP pack (fabric_backend/packs/sap, the tables and links behind the rule "SAP pack"
and the sap_pack_draft tool) and writes fabric_backend/page_templates/SAP_PACK_TABLE.md, which the docs page
"SAP on Fabric" shows under "What the SAP pack recognises". Here:

- the text is made again and compared with the file and with the docs, and a failure names the command that refreshes it;
- every table of the pack is in the docs with its plain name and key columns, and the docs hold no other table;
- every link of the pack is in the docs, and the docs hold no other link;
- the part on what the pack does not cover lists the links the pack marks as not applied, each with the pack's reason,
  and no more.

Nothing here reads an SAP system: the pack is files in this repository, and the pack has not been run against one.
"""
import importlib.util
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def _tool():
    if "sap_pack_table" not in sys.modules:
        spec = importlib.util.spec_from_file_location("sap_pack_table", ROOT / "tools" / "sap_pack_table.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules["sap_pack_table"] = mod
        spec.loader.exec_module(mod)
    return sys.modules["sap_pack_table"]


spt = _tool()
REFRESH = f"The SAP pack table in the docs differs from what the pack holds now. Refresh it with: {spt.REFRESH}"
HEADING = "#### What the SAP pack recognises"
NAME = r"`([^`]+)`"
SIDE = NAME + r" \(([^)]*)\)"
TABLE_ROW = re.compile(rf"^\| {NAME} \| (.+?) \| (`.+?`) \| ([^|`]+) \|$", re.M)
LINK_ROW = re.compile(rf"^\| {SIDE} \| {SIDE} \| ([^|`]+) \| ([^|`;]+); ([^|`;]+) \|$", re.M)
NOT_APPLIED = re.compile(rf"^\| {NAME} to {NAME} \| (.+) \|$", re.M)


def _names(cell: str) -> list[str]:
    return re.findall(NAME, cell)


@pytest.fixture(scope="module")
def pack() -> dict:
    from fabric_backend import sap_pack
    return sap_pack.shipped("sap")      # what the page documents: the files, whichever switches are on


@pytest.fixture(scope="module")
def section() -> str:
    """The part of the docs (Markdown) under "What the SAP pack recognises", up to the next line the template holds."""
    from fabric_backend import pages
    md = pages.docs_md()
    assert md.count(HEADING) == 1, "the docs page SAP on Fabric has no part 'What the SAP pack recognises'"
    body = md.split(HEADING, 1)[1]
    return body.split("\nThe pack followed step by step", 1)[0]


# ------------------------------------------------------------------ the file is what the tool writes --------------------

def test_the_file_is_what_the_tool_writes_from_the_pack():
    assert spt.OUT.read_text(encoding="utf-8") == spt.markdown(), REFRESH


def test_the_docs_show_the_text_made_now_and_no_placeholder_is_left(section):
    from fabric_backend import pages
    md = pages.docs_md()
    assert "{{SAP_PACK_TABLE}}" not in md
    fresh = spt.markdown().split("\n", 1)[1].strip("\n")
    assert fresh in md, REFRESH
    assert section.strip("\n") == fresh, REFRESH
    assert spt.MARK not in md                                  # the generated-file line stays in the file
    assert spt.MARK.startswith(pages.SAP_PACK_TABLE_MARK)


def test_the_command_line_check_passes_and_names_the_refresh_command(tmp_path, monkeypatch, capsys):
    assert spt.main(["--check"]) == 0
    stale = tmp_path / "SAP_PACK_TABLE.md"
    stale.write_text(spt.OUT.read_text(encoding="utf-8").replace("`VBAK`", "`VBAQ`"), encoding="utf-8")
    monkeypatch.setattr(spt, "OUT", stale)
    monkeypatch.setattr(spt, "ROOT", tmp_path)
    capsys.readouterr()
    assert spt.main(["--check"]) == 1
    assert spt.REFRESH in capsys.readouterr().out


def test_a_file_that_the_tool_did_not_write_is_refused(monkeypatch):
    from fabric_backend import pages
    monkeypatch.setattr(pages, "_read", lambda name: "| `VBAK` | written by hand |\n")
    with pytest.raises(ValueError):
        pages.sap_pack_table_md()


# ------------------------------------------------------------------ every table, and nothing extra ---------------------

def test_every_table_of_the_pack_is_in_the_docs_and_no_other(pack, section):
    in_docs = [name for name, _plain, _key, _variant in TABLE_ROW.findall(section)]
    in_pack = [t.get("source_name") or name for name, t in pack["tables"].items()]
    assert len(in_pack) == len(set(in_pack)), "two pack tables are shown under one name"
    missing = sorted(set(in_pack) - set(in_docs))
    extra = sorted(set(in_docs) - set(in_pack))
    assert not missing, f"pack tables the docs do not list: {', '.join(missing)}. {REFRESH}"
    assert not extra, f"tables in the docs that the pack does not hold: {', '.join(extra)}. {REFRESH}"
    assert len(in_docs) == len(in_pack), f"a table is listed twice in the docs. {REFRESH}"
    assert in_docs == [t["table"] for m in pack["modules"] for t in spt.tables(pack) if t["module"] == m["module"]], REFRESH


def test_each_table_has_its_plain_name_and_its_key_columns(pack, section):
    from fabric_backend import sap_pack
    by_name = {t.get("source_name") or name: t for name, t in pack["tables"].items()}
    rows = TABLE_ROW.findall(section)
    assert rows
    for name, plain, key, _variant in rows:
        t = by_name[name]
        assert plain == t["en"], f"{name}: the plain name differs. {REFRESH}"
        assert [sap_pack.column_key(c) for c in _names(key)] == [sap_pack.column_key(c) for c in t["key"]], \
            f"{name}: the key columns differ. {REFRESH}"


def test_every_link_of_the_pack_is_in_the_docs_and_no_other(pack, section):
    from fabric_backend import sap_pack
    shown = {name: t.get("source_name") or name for name, t in pack["tables"].items()}
    key = lambda cols: tuple(sap_pack.column_key(c) for c in cols)
    in_pack = sorted((shown[r["source"]], key(r["source_cols"]), shown[r["target"]], key(r["target_cols"]),
                      "listed, not applied" if r.get("apply") is False else "applied") for r in pack["relationships"])
    in_docs = sorted((s, key(_names(sc)), t, key(_names(tc)), state.strip())
                     for s, sc, t, tc, _card, state, _variant in LINK_ROW.findall(section))
    missing = [x for x in in_pack if x not in in_docs]
    extra = [x for x in in_docs if x not in in_pack]
    assert not missing, f"pack links the docs do not list: {missing[:5]}. {REFRESH}"
    assert not extra, f"links in the docs that the pack does not hold: {extra[:5]}. {REFRESH}"
    assert in_docs == in_pack, f"a link is listed twice in the docs. {REFRESH}"
    tables = set(shown.values())
    assert {x[0] for x in in_docs} | {x[2] for x in in_docs} <= tables


def test_no_row_of_the_section_is_left_unread(pack, section):
    """Every table row of the section is a head, a rule, a table or a link: nothing sits there that the two tests above
    did not compare with the pack."""
    rows = [line for line in section.splitlines() if line.startswith("|")]
    heads = [line for line in rows if line in (spt.TABLE_HEAD, spt.LINK_HEAD, spt.NOT_APPLIED_HEAD) or set(line) <= set("|-")]
    listed = sum(r.get("apply") is False for r in pack["relationships"])
    assert len(rows) - len(heads) == len(pack["tables"]) + len(pack["relationships"]) + listed, REFRESH
    assert len(heads) == 4 * len(pack["modules"]) + 2
    for m in pack["modules"]:
        assert f"(`{m['module']}`: " in section, f"the part {m['module']} is not in the docs. {REFRESH}"


def test_the_counts_in_the_text_are_the_packs(pack, section):
    listed = sum(r.get("apply") is False for r in pack["relationships"])
    n = len(pack["relationships"])
    assert (f"recognises {len(pack['tables'])} tables and holds {n} links between them, in {len(pack['modules'])} parts. "
            f"{n - listed} links are applied to a plan and {listed} are listed only.") in section, REFRESH


# ------------------------------------------------------------------ what the pack does not cover ------------------------

def test_what_is_not_covered_lists_the_links_the_pack_does_not_apply(pack, section):
    assert "**What the pack does not cover**" in section
    tail = section.split("**What the pack does not cover**", 1)[1]
    shown = {name: t.get("source_name") or name for name, t in pack["tables"].items()}
    listed = [(shown[r["source"]], shown[r["target"]]) for r in pack["relationships"] if r.get("apply") is False]
    found = NOT_APPLIED.findall(tail)
    assert [(a, b) for a, b, _why in found] == listed, REFRESH
    why = [" ".join(r["condition"].split()) for r in pack["relationships"] if r.get("apply") is False]
    assert [w for _a, _b, w in found] == why, REFRESH
    assert f"**{len(listed)} links are listed and not applied.**" in tail
    unopened = sum(not s.get("fetched") for s in pack["sources"].values())
    total = len(pack["sources"])
    assert f"{total - unopened} of the {total} sources were read when the pack was written" in tail, REFRESH


def test_the_page_does_not_say_the_pack_was_run_on_an_sap_system(section):
    assert "counts each key and link against your rows" in section
    for claim in ("tested against", "tested on an SAP", "run on an SAP system"):
        assert claim not in section


def test_the_html_page_holds_every_table_and_the_link_tables(pack):
    """The page a reader opens, /docs/concepts/sap-on-fabric: the part is there, as HTML tables, with every pack table
    in the first cell of a row."""
    import html as _html
    from fabric_backend import pages
    page = pages.docs_page_html("/docs/concepts/sap-on-fabric")
    assert "What the SAP pack recognises" in page
    assert "{{SAP_PACK_TABLE}}" not in page and "| `" not in page          # rendered, not left as Markdown rows
    part = page.split("What the SAP pack recognises", 1)[1]
    assert part.count("<table") == 2 * len(pack["modules"]) + 1
    first_cells = {_html.unescape(x) for x in re.findall(r"<tr>\s*<td[^>]*>\s*<code>([^<]+)</code>\s*</td>", part)}
    shown = {t.get("source_name") or name for name, t in pack["tables"].items()}
    assert shown <= first_cells, f"not in the HTML page: {sorted(shown - first_cells)[:5]}"
