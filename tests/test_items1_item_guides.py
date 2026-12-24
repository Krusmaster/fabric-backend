"""ITEMS1 (24 December 2026): /docs/items, one page per item Krusgraph builds or drafts, all with the same six sections,
and the overview "Choosing what to build" that links every one of them. The pages name the code they describe
(file and function) and the creating tools; these tests keep both true when the code moves."""
import ast
import re
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from fabric_backend import pages, server, tool_status

ROOT = Path(__file__).resolve().parent.parent
GROUP = "Choose what to build"
SECTIONS = ["What it is", "The need it fills", "Pros and cons", "Technology-neutral alternatives",
            "Capacity and operations", "Build, check, remove"]
ITEMS = ["API for GraphQL", "Power BI semantic model (Direct Lake)", "Power BI report", "Fabric IQ ontology (preview)",
         "T-SQL views", "Silver notebook", "Gold views", "Pipeline", "Data agent", "Drift monitor",
         "Published catalog entry", "dbt sources and project (draft)", "Semantic view YAML (draft, preview)",
         "Git export of the item definitions (draft)", "Review file and data dictionary (draft)"]
# what the round's text rules ban on these pages (docs_lint has its own, wider list for the whole site)
BANNED = [r"\bproven\b", r"\bpartners?\b", r"\bcertified\b", r"\bGA\b", r"\bvalidated\b", r"\bthe only\b", r"\bseamless\w*",
          r"one-click", r"self-learning", r"stores nothing", r"\bverified\b", r"\bofficial\w*", r"\bmakers?\b", r"Hyper Build",
          r"every tool", r"without a dry run", r"works with", r"integrated with", r"\bfaster\b", r"\bsav(?:es|ings?)\b",
          r"(?:€|\$|£)\s?\d", r"\b\d[\d ,.]*\s?(?:EUR|USD|SEK|kr\b)"]


@pytest.fixture(scope="module")
def client():
    mp = pytest.MonkeyPatch()
    mp.setenv("PRODUCT_NAME", "Krusgraph")
    mp.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    with TestClient(server.build_app()) as c:
        yield c
    mp.undo()


@pytest.fixture(scope="module")
def group():
    ps = [x for x in pages.docs_pages() if x["group"] == GROUP]
    return ps[0], ps[1:]


def test_the_group_is_the_overview_and_one_page_per_item(group, client):
    overview, items = group
    assert overview["depth"] == 1 and overview["path"] == "/docs/items" and overview["title"] == "Choosing what to build"
    assert [x["title"] for x in items] == ITEMS
    for x in [overview] + items:
        assert x["path"].startswith("/docs/items") and client.get(x["path"]).status_code == 200, x["path"]
    assert pages.DOCS_GROUPS.index(GROUP) == pages.DOCS_GROUPS.index("Build") + 1     # right after Build in the menu


def test_every_item_page_has_the_six_sections_in_order(group, client):
    for x in group[1]:
        assert re.findall(r"^#### (.+)$", x["md"], flags=re.M) == SECTIONS, x["title"]
        body = client.get(x["path"]).text
        for s in SECTIONS:
            part = x["md"].split(f"#### {s}\n", 1)[1].split("\n#### ", 1)[0].strip()
            assert len(part) > 200, (x["title"], s)                     # a section with text, not a heading alone
            assert f'<h2 id="{pages._slug(s)}">{s}</h2>' in body, (x["title"], s)     # a #### is the page's h2


def test_the_overview_links_every_item_page_in_the_matrix(group, client):
    overview, items = group
    rows = [ln for ln in overview["md"].splitlines() if ln.startswith("| ") and "](/docs/items/" in ln]
    for x in items:
        assert overview["md"].count(f"]({x['path']})") >= 1, x["path"]
        assert sum(1 for r in rows if f"]({x['path']})" in r.split("|")[2]) == 1, x["path"]   # one row of its own
    assert len(rows) == len(items)
    for r in rows:                                                      # need, item, alternatives: no empty cell
        assert all(c.strip() for c in r.strip("|").split("|")) and len(r.strip("|").split("|")) == 3, r
    html = client.get(overview["path"]).text
    for x in items:
        assert f'href="{x["path"]}"' in html
    for part in ("Need by need", "A short decision path", "Which outputs have a page, and why", "What is the same for every item"):
        assert f"<p><strong>{part}</strong></p>" in html, part          # labels, not headings: a group page has its h1 only
    assert len(re.findall(r"^\d\. \*\*", overview["md"], flags=re.M)) == 6                 # the decision path's six questions


def test_every_creating_tool_is_on_an_item_page(group):
    text = "\n".join(x["md"] for x in group[1])
    creating = sorted(n for n in tool_status.STATUS if n.startswith("create_") or n == "publish_catalog")
    assert len(creating) == 11
    for n in creating:
        assert f"`{n}`" in text, n
    for n in ("dbt_schema", "semantic_view_draft", "export_item_definitions", "review_plan", "data_dictionary", "verify_build"):
        assert f"`{n}`" in text, n


def _functions(path: Path) -> set[str]:
    return {n.name for n in ast.walk(ast.parse(path.read_text(encoding="utf-8"))) if isinstance(n, ast.FunctionDef)}


def test_every_page_names_code_that_exists(group):
    for x in group[1]:
        what = x["md"].split("#### What it is\n", 1)[1].split("\n#### ", 1)[0]
        refs = re.findall(r"`(fabric_backend/[\w/]+\.py)`\s+\(((?:`\w+`(?:,\s+)?)+)\)", what)
        assert refs, x["title"]                                         # each page says where in the code it comes from
        for file, names in refs:
            have = _functions(ROOT / file)
            for fn in re.findall(r"`(\w+)`", names):
                assert fn in have, (x["title"], file, fn)


def test_a_preview_is_marked_preview_with_the_day_learn_was_read(group):
    by = {x["title"]: x["md"] for x in group[1]}
    for title in ("Fabric IQ ontology (preview)", "Semantic view YAML (draft, preview)"):
        first = by[title].split("#### What it is\n", 1)[1].split("\n#### ", 1)[0]
        assert re.search(r"\*\*(?:in|a) preview\*\*", first) and "learn.microsoft.com" in first, title
        assert "read 24 December 2026" in first, title
    for title, md in by.items():                                        # a Learn link is never without its reading date
        for para in re.split(r"\n(?=- |\n)", md):
            if "learn.microsoft.com" in para:
                assert "read 24 December 2026" in para, (title, para[:80])


def test_each_page_says_how_to_build_check_and_remove(group):
    for x in group[1]:
        last = x["md"].split("#### Build, check, remove\n", 1)[1]
        assert [m for m in re.findall(r"^- \*\*(\w+):\*\*", last, flags=re.M)] == ["Build", "Check", "Remove"], x["title"]
        if re.search(r"`(create_\w+|publish_catalog)`", last):         # a creating tool: the dry run comes first
            assert "dry run" in last.split("- **Check:**")[0], x["title"]
        remove = last.split("- **Remove:**", 1)[1]
        assert re.search(r"delete|drop|DROP|remove|undo", remove), x["title"]
    for x in group[1]:
        alt = x["md"].split("#### Technology-neutral alternatives\n", 1)[1].split("\n#### ", 1)[0]
        assert len(re.findall(r"^- \*\*", alt, flags=re.M)) >= 3, x["title"]            # at least three other ways
        pros = x["md"].split("#### Pros and cons\n", 1)[1].split("\n#### ", 1)[0]
        assert "- **For:**" in pros and pros.count("- **Against") >= 2, x["title"]     # both sides, the limits named


def test_the_pages_keep_the_text_rules(group, client):
    overview, items = group
    for x in [overview] + items:
        prose = re.sub(r"`[^`]*`|\]\([^)]*\)", " ", x["md"])            # not code, not link targets
        for b in BANNED:
            assert not re.search(b, prose, flags=re.I if b != r"\bGA\b" else 0), (x["title"], b)
        assert "{{" not in client.get(x["path"]).text, x["path"]
