"""NOTNEED1 (24 December 2026): the docs page "When you do not need Krusgraph", the last page of "How it works". Seven
cases where something else is enough, each with the same three lines (what to use instead, with a link to that tool's own
documentation; what Krusgraph would add; how to tell), and "When Krusgraph helps" in three points at the end."""
import re

import pytest
from starlette.testclient import TestClient

from fabric_backend import pages, server

PATH = "/docs/concepts/when-you-do-not-need-krusgraph"
CASES = ["A reviewed semantic model already exists", "The keys are already declared, and you trust them",
         "A handful of tables you know by heart", "You want an answer, not an item",
         "A one-off question to Copilot or a chat assistant", "You already write Python in a notebook",
         "An agent should carry out work you have already designed"]
LAST = "When Krusgraph helps"
LINES = ["Use instead", "What Krusgraph would add", "How to tell"]
# the round's text rules (docs_lint has its own, wider list for the whole site)
BANNED = [r"\bproven\b", r"\bpartners?\b", r"\bcertified\b", r"\bGA\b", r"\bvalidated\b", r"\bthe only\b", r"\bseamless\w*",
          r"one-click", r"self-learning", r"stores nothing", r"\bverified\b", r"\bofficial\w*", r"\bmakers?\b",
          r"every tool", r"without a dry run", r"works with", r"integrated with", r"\bfaster\b", r"\bsav(?:es|ings?)\b",
          r"\bbetter than\b", r"\bworse\b", r"\bcompetitors?\b",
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
def page(client):          # after the client, so the product name is set when the page text is read
    return next(x for x in pages.docs_pages() if x["path"] == PATH)


def _parts(md: str) -> dict:
    out = {}
    for block in md.split("\n#### ")[1:]:
        title, _, body = block.partition("\n")
        out[title.strip()] = body
    return out


def test_the_page_renders_in_how_it_works(page, client):
    assert page["title"] == "When you do not need Krusgraph" and page["group"] == "How it works" and page["depth"] == 2
    r = client.get(PATH)
    assert r.status_code == 200 and "{{" not in r.text
    assert "<h1" in r.text and "When you do not need Krusgraph" in r.text
    for c in CASES + [LAST]:
        assert f'<h2 id="{pages._slug(c)}">{c}</h2>' in r.text, c       # a #### is the page's h2
    assert client.get(PATH + ".md").status_code == 200                   # the same page as Markdown, as for every docs page


def test_it_is_linked_from_the_choose_what_to_build_overview_and_the_menu(page, client):
    overview = next(x for x in pages.docs_pages() if x["path"] == "/docs/items")
    assert f"]({PATH})" in overview["md"]
    assert f'href="{PATH}"' in client.get("/docs/items").text
    assert f'href="{PATH}"' in client.get("/docs").text                  # the docs menu
    assert PATH in client.get("/sitemap.xml").text
    assert PATH in client.get("/llms.txt").text or "When you do not need Krusgraph" in client.get("/llms-full.txt").text


def test_seven_cases_each_with_the_same_three_lines(page):
    parts = _parts(page["md"])
    assert list(parts) == CASES + [LAST]
    assert 5 <= len(CASES) <= 8
    for c in CASES:
        assert re.findall(r"^- \*\*([^*]+):\*\*", parts[c], flags=re.M) == LINES, c
        for line in LINES:
            text = parts[c].split(f"- **{line}:**", 1)[1].split("\n- **", 1)[0].strip()
            assert len(text) > 60, (c, line)                            # a line with text, not a label alone
        tell = parts[c].split("- **How to tell:**", 1)[1].strip()
        assert tell.count(". ") == 0 and tell.endswith("."), c          # how to tell: one sentence


def test_every_alternative_links_to_that_tools_own_documentation(page):
    parts = _parts(page["md"])
    for c in CASES:
        instead = parts[c].split("- **Use instead:**", 1)[1].split("\n- **", 1)[0]
        links = re.findall(r"\]\((https://[^)]+)\)", instead)
        assert links, c
        assert all(u.startswith("https://learn.microsoft.com/") for u in links), (c, links)   # Microsoft's tools: Learn
        assert "read 24 December 2026" in instead or "read\n  24 December 2026" in instead, c  # with the day it was read
        add = parts[c].split("- **What Krusgraph would add:**", 1)[1].split("\n- **", 1)[0]
        assert "https://" not in add, c                                 # nothing about the other tool in our own line


def test_when_krusgraph_helps_is_three_points(page):
    last = _parts(page["md"])[LAST].split("\n*Krusgraph is independent", 1)[0]
    assert len(re.findall(r"^- \*\*", last, flags=re.M)) == 3
    assert "`validate_plan`" in last and "dry run" in last
    assert "not affiliated with, endorsed by or sponsored by Microsoft" in page["md"]


def test_the_page_keeps_the_text_rules(page):
    prose = re.sub(r"`[^`]*`|\]\([^)]*\)", " ", page["md"])              # not code, not link targets
    for b in BANNED:
        assert not re.search(b, prose, flags=re.I if b != r"\bGA\b" else 0), b
    assert "nothing is claimed about how well they do their work" in " ".join(page["md"].split())
    assert not re.search(r"\b(?:minutes?|hours?|days?|weeks?) (?:instead|less)\b", prose, flags=re.I)    # no time claims
