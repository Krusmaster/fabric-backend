"""GLOSS1 (25 December 2026): the Glossary page (/docs/reference/glossary) with Krusgraph's own words.

- The rule table has one row for each K and R rule of infer.RULES and none the engine lacks, and each row's meaning is
  the engine's text (fabric_backend/glossary.py: no parentheses, cut at a semicolon when long), never other words.
- Every link on the page answers, and a link with a fragment lands on an id that exists.
- Every term's link leads to a page that contains the term.
- Every switch named on the page is a setting the code reads.
"""
import html as _html
import re
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from fabric_backend import glossary, server
from fabric_backend.infer import RULES

ROOT = Path(__file__).resolve().parent.parent
PAGE = "/docs/reference/glossary"
NEW_TERMS = ("Source", "SAP pack", "Ambiguous column", "Decisions", "Fan-out", "Bridge table", "Read-back (verify_build)",
             "Drift", "Switch (operator setting)")
SAME_TERMS = ("Plan", "Dry run", "Doubled total", "Check (validate_plan)", "Direct Lake", "Semantic model",
              "Ontology (Fabric IQ)", "Data agent")


@pytest.fixture(scope="module")
def client():
    mp = pytest.MonkeyPatch()
    mp.setenv("PRODUCT_NAME", "Krusgraph")
    mp.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    with TestClient(server.build_app()) as c:
        yield c
    mp.undo()


def _article(h: str) -> str:
    return h[h.index('<article class="prose docs">'):h.index("</article>")]


def _plain(h: str) -> str:
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", h))).strip()


@pytest.fixture(scope="module")
def art(client):
    r = client.get(PAGE)
    assert r.status_code == 200
    return _article(r.text)


def _rows(art: str, first_head: str) -> list[list[str]]:
    """The body rows of the table whose first header cell is first_head, each as its cells' HTML."""
    for table in re.findall(r"<table.*?</table>", art, re.S):
        heads = [_plain(h) for h in re.findall(r"<th[^>]*>(.*?)</th>", table, re.S)]
        if heads and heads[0] == first_head:
            return [re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S) for tr in re.findall(r"<tr>(.*?)</tr>", table, re.S)
                    if "<td" in tr]
    raise AssertionError(f"no table headed {first_head}")


def _terms(art: str) -> list[tuple[str, str]]:
    """(term, href) for every list term and every row of the two tables."""
    out = []
    for term, body in re.findall(r"<li><strong>(.*?)</strong>(.*?)</li>", art, re.S):
        hrefs = re.findall(r'href="(/[^"]*)"', body)
        assert hrefs, term
        out.append((re.sub(r"\(\s+", "(", re.sub(r"\s+\)", ")", _plain(term))).rstrip(":"), _html.unescape(hrefs[-1])))
    for head in ("Rule", "Switch"):
        for cells in _rows(art, head):
            out.append((_plain(cells[0]), _html.unescape(re.search(r'href="(/[^"]*)"', cells[-1]).group(1))))
    return out


def _names(term: str) -> list[str]:
    """The names a term goes by: "Link or relationship (foreign key)" is link, relationship and foreign key."""
    return [n.strip() for n in re.split(r"[(),]| or | and ", term) if n.strip()]


def _engine_codes() -> set[str]:
    return {c for c in RULES if re.fullmatch(r"[KR]\d+", c)}


def test_every_rule_of_the_engine_has_a_row_and_the_page_has_no_other(art):
    rows = _rows(art, "Rule")
    codes = [_plain(c[0]) for c in rows]
    assert len(codes) == len(set(codes))
    assert set(codes) == _engine_codes()
    assert {"K0", "K1", "K2", "K3", "K4", "K5", "R0", "R1", "R2", "R3", "R4", "R5"} <= set(codes)
    said = set(re.findall(r"\b[KR]\d+\b", _plain(art)))                # no rule named anywhere on the page that the code lacks
    assert said <= _engine_codes(), said - _engine_codes()
    for cells in rows:
        assert _plain(cells[1]) == ("keys" if _plain(cells[0]).startswith("K") else "links")


def test_each_rule_meaning_is_the_engines_text(art):
    for cells in _rows(art, "Rule"):
        code, said = _plain(cells[0]), _plain(cells[2])
        text = RULES[code]
        squeeze = lambda t: re.sub(r"\s+", "", t.replace("`", "").replace("|", "/"))      # code font adds spaces in _plain
        assert squeeze(said) == squeeze(glossary.one_line(text)), code
        words, at = re.findall(r"[A-Za-z]+", said), 0                   # and, apart from the code: its words are the engine's, in order
        source = text.replace("`", "")
        for w in words:
            at = source.find(w, at)
            assert at >= 0, (code, w)
            at += len(w)
        assert source.startswith(words[0]) and len(said) <= 260, code


def test_the_one_line_drops_examples_and_cuts_long_text_at_a_semicolon():
    assert glossary.one_line("declared primary key") == "declared primary key"
    assert glossary.one_line("a (b) c; d") == "a c; d"
    long = "word " * 50 + "(an example) end; then more"
    assert glossary.one_line(long) == ("word " * 50 + "end").strip()
    assert [c for c, _k, _l in glossary.rules()] == sorted(_engine_codes(), key=lambda c: (c[0], int(c[1:])))
    assert all(line and "(" not in line for _c, _k, line in glossary.rules())


def test_every_link_on_the_page_resolves(client, art):
    hrefs = sorted(set(re.findall(r'href="(/[^"]*)"', art)))
    assert len(hrefs) >= 20
    for href in hrefs:
        target, _, frag = _html.unescape(href).partition("#")
        page = client.get(target)
        assert page.status_code == 200, href
        if frag:
            assert f'id="{frag}"' in page.text, href
    for url in re.findall(r'href="(https?://[^"]*)"', art):             # outside links: none is expected in a glossary
        assert url.startswith("https://"), url


def test_every_terms_link_target_contains_the_term(client, art):
    terms = _terms(art)
    names = [t for t, _ in terms]
    for want in NEW_TERMS + SAME_TERMS:
        assert want in names, want
    seen: dict[str, str] = {}
    titles: dict[str, set] = {}
    for term, href in terms:
        target = href.partition("#")[0]
        assert target != PAGE, term                                     # the page that says more is another page
        if target not in seen:
            r = client.get(target)
            assert r.status_code == 200, (term, href)
            page = _article(r.text)
            seen[target] = _plain(page).lower()
            titles[target] = set(re.findall(r"\w+", _plain(re.search(r"<h1[^>]*>(.*?)</h1>", page, re.S).group(1)).lower()))
        # the page has the term as written, or its title has all of the term's words ("Why is my Power BI total doubled?")
        assert any(n.lower() in seen[target] or set(re.findall(r"\w+", n.lower())) <= titles[target] for n in _names(term)), (term, href)
    for term in NEW_TERMS:                                              # the new words: the first name itself, not a second one
        href = dict(terms)[term]
        assert _names(term)[-1 if term.startswith("Read-back") else 0].lower() in seen[href.partition("#")[0]], term


def test_every_switch_on_the_page_is_a_setting_the_code_reads(art):
    rows = _rows(art, "Switch")
    named = [_plain(c[0]) for c in rows]
    assert len(named) == len(set(named)) and "KRUSGRAPH_ONTOLOGY_HONEST_CHECK" in named
    code = "\n".join(p.read_text(encoding="utf-8") for p in (ROOT / "fabric_backend").rglob("*.py"))
    for name in named:
        assert re.fullmatch(r"KRUSGRAPH_[A-Z0-9_]+", name), name
        assert re.search(rf'["\']{name}["\']', code), name
    assert set(re.findall(r"KRUSGRAPH_[A-Z0-9_]+", _plain(art))) == set(named)
    from fabric_backend import ontology_honest, switches
    assert {ontology_honest.SWITCH, switches.READ_ONLY, switches.NO_ROW_VALUES, switches.PLAIN_STATES} <= set(named)
    by = {_plain(c[0]): _plain(c[1]) for c in rows}
    assert by[switches.READ_ONLY] == switches.READ_ONLY_CLAUSE.split("=1 ", 1)[1]
    assert by[switches.NO_ROW_VALUES] == switches.NO_ROW_VALUES_CLAUSE.split("=1 ", 1)[1]


def test_the_page_stays_registered_and_has_no_unfilled_token(client, art):
    assert "{{" not in art and "GLOSSARY_RULES" not in art
    assert f'href="{PAGE}"' in client.get("/docs").text
    assert "https://krusgraph.test" + PAGE in re.findall(r"<loc>([^<]+)</loc>", client.get("/sitemap.xml").text)
    assert f"(https://krusgraph.test{PAGE})" in client.get("/llms.txt").text
    md = client.get(PAGE + ".md")
    assert md.status_code == 200 and "{{" not in md.text and "| **K0** | keys | declared primary key |" in md.text
    full = client.get("/llms-full.txt").text
    assert "| **R0** | links | declared foreign key |" in full
