"""GLOSS1, second pass (26 December 2026): the Glossary (/docs/reference/glossary) has the words a reader of the docs
meets and the first pass left out, and the rule table cannot drift from the engine on any surface.

- Each rule id of infer.RULES (K0-K6, R0-R6) has a row with that id and the same short name, the engine's text cut by
  glossary.one_line, in the page, in its Markdown copy and in llms-full.txt; and no row names a rule the engine lacks.
- The terms of the docs are all there: SAP pack, plan, dry run, gate, the check (validate_plan), fan-out and doubled
  totals, confirm_token, read-back (verify_build), Direct Lake, semantic model, ontology, data agent, bronze, silver
  and gold (medallion), drift monitor, lineage, OBO sign-in and kind; each with one or two sentences and a link.
- Kind links to the error page and to docs/TOOL-ERRORS.md; confirm_token names the switch the code reads, and the page
  it links to explains it.
- The glossary section of the template uses none of the words the docs do not use.
"""
import html as _html
import re
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from fabric_backend import confirm_writes, glossary, server
from fabric_backend.infer import RULES

ROOT = Path(__file__).resolve().parent.parent
PAGE = "/docs/reference/glossary"
TERMS = ("SAP pack", "Plan", "Dry run", "Gate", "Check (validate_plan)", "Fan-out", "Doubled total", "confirm_token",
         "Read-back (verify_build)", "Direct Lake", "Semantic model", "Ontology (Fabric IQ)", "Data agent",
         "Silver and gold", "Medallion (bronze, silver and gold)", "Drift monitor", "Lineage (lineage)", "OBO sign-in (on-behalf-of)", "Kind")
BANNED = ("proven", "seamless", "the only", "partner", "certified", "official", "one-click", "self-learning",
          "stores nothing", "integrated with", "works with", "validated", "maker", "every tool", "without a dry run",
          "faster", "quicker", "in minutes", "in seconds", "saves time", "save time", "hours of")


@pytest.fixture(scope="module")
def client():
    mp = pytest.MonkeyPatch()
    mp.setenv("PRODUCT_NAME", "Krusgraph")
    mp.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    with TestClient(server.build_app()) as c:
        yield c
    mp.undo()


def _plain(h: str) -> str:
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", h))).strip()


@pytest.fixture(scope="module")
def art(client):
    r = client.get(PAGE)
    assert r.status_code == 200
    return r.text[r.text.index('<article class="prose docs">'):r.text.index("</article>")]


def _entries(art: str) -> dict[str, tuple[str, list[str]]]:
    """term -> (its text in plain words, without the closing link to the page that says more; all its links)."""
    out = {}
    for term, body in re.findall(r"<li><strong>(.*?)</strong>(.*?)</li>", art, re.S):
        name = re.sub(r"\(\s+", "(", re.sub(r"\s+\)", ")", _plain(term))).rstrip(":").strip()
        said = re.sub(r"<a [^>]*>(?:(?!<a ).)*</a>\s*$", "", body.strip(), flags=re.S)   # the text without its closing link
        out[name] = (_plain(said), [_html.unescape(h) for h in re.findall(r'href="([^"]+)"', body)])
    return out


def _codes() -> list[str]:
    return sorted((c for c in RULES if re.fullmatch(r"[KR]\d+", c)), key=lambda c: (c[0], int(c[1:])))


def test_every_rule_has_a_row_with_its_id_and_short_name_on_every_surface(client, art):
    codes = _codes()
    assert codes[:7] == [f"K{i}" for i in range(7)] and codes[7:] == [f"R{i}" for i in range(7)]
    rows = {}
    for tr in re.findall(r"<tr>(.*?)</tr>", art, re.S):
        cells = [_plain(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        if cells and re.fullmatch(r"[KR]\d+", cells[0]):
            assert cells[0] not in rows, cells[0]
            rows[cells[0]] = cells[2]
    assert list(rows) == codes                                             # the same ids, in the engine's order
    squeeze = lambda t: re.sub(r"\s+", "", t.replace("`", "").replace("|", "/"))
    md, full = client.get(PAGE + ".md").text, client.get("/llms-full.txt").text
    for code in codes:
        short = glossary.one_line(RULES[code])
        assert squeeze(rows[code]) == squeeze(short), code
        line = f"| **{code}** | {'keys' if code[0] == 'K' else 'links'} | {short.replace('|', '/')} |"
        assert line in md and line in full, code


def test_the_terms_of_the_docs_are_there_with_one_or_two_sentences_and_a_link(art):
    entries = _entries(art)
    for term in TERMS:
        assert term in entries, term
        text, links = entries[term]
        assert any(h.startswith("/docs/") and not h.startswith(PAGE) for h in links), term
        body = re.sub(r"\b(e\.g|i\.e)\.", "", text.rstrip(" ."))
        assert 1 <= len(re.findall(r"[.!?](?:\s|$)", body + ".")) <= 2, (term, text)


def test_kind_links_to_the_error_page_and_the_tool_errors_file(client, art):
    _text, links = _entries(art)["Kind"]
    assert links[-1] == "/docs/reference/when-a-call-fails"
    assert any(h.endswith("/blob/main/docs/TOOL-ERRORS.md") for h in links)
    assert (ROOT / "docs" / "TOOL-ERRORS.md").is_file()


def test_confirm_token_names_the_switch_the_code_reads_and_its_page_explains_it(client, art):
    text, links = _entries(art)["confirm_token"]
    assert confirm_writes.SWITCH in text
    page = client.get(links[-1].partition("#")[0]).text
    assert "confirm_token" in page and confirm_writes.SWITCH in page and confirm_writes.CONFIRM_NEEDED in page
    assert (ROOT / "docs" / "CONFIRM-WRITES.md").is_file()


def test_the_glossary_uses_none_of_the_words_the_docs_do_not_use():
    src = (ROOT / "fabric_backend" / "page_templates" / "DOCS.md").read_text(encoding="utf-8")
    start = src.index("\n### Glossary\n")
    section = src[start:src.index("\n### ", start + 5)]
    prose = re.sub(r"`[^`]*`|\([^()\s]*\)", " ", section).lower()      # state names in code font and link targets aside
    for word in BANNED:
        assert not re.search(rf"\b{re.escape(word)}\b", prose), word
    assert not re.search(r"\bGA\b", section)
    assert not re.search(r"\bverified\b", prose)
