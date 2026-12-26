"""FAQ2 (26 December 2026): the docs page "Frequently asked questions" (/docs/faq).

Ten questions a data engineer or a Fabric administrator asks before a first try, each answered in a few sentences that
another docs page already states. The tests hold three things in place, with client registration off and on: the page
is one of the docs pages (so the menu, /llms.txt and the sitemap carry it, which tests/test_links2_discovery.py checks
for every page), every answer links to at least one /docs page and every internal link answers 200 (a fragment must be
an id on the page it lands on), and the page states no price: no currency symbol or code and no amount."""
import re
from html import unescape

import pytest
from starlette.testclient import TestClient

from fabric_backend import server
from fabric_backend.pages import docs_pages

PATH = "/docs/faq"
TITLE = "Frequently asked questions"
QUESTIONS = 10
CURRENCY_SYMBOLS = "$€£¥₹₩₽¢"
CURRENCY_WORDS = (r"\b(SEK|USD|EUR|GBP|NOK|DKK|CHF|JPY|kr|kronor|krona|dollars?|euros?|pounds?|cents?)\b")
# "pricing" alone is not in the list: "pricing conditions" is SAP's name for a group of tables (KONV, PRCD_ELEMENTS)
PRICE_WORDS = r"\b(prices?|priced|costs?|fees?|discounts?|subscriptions?|per (user|seat|month|year))\b"


@pytest.fixture(params=["", "1"], ids=["registration-off", "registration-on"])
def site(request, monkeypatch):
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    monkeypatch.setenv("KRUSGRAPH_CLIENT_REGISTRATION", request.param)
    with TestClient(server.build_app()) as c:
        yield c


def _main(page: str) -> str:
    return page[page.index('<article class="prose docs">'):page.index("</article>")]


def _plain(html: str) -> str:
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", html))).strip()


def _body(site) -> str:
    """The page's own HTML: the article without the breadcrumb, the child list and the pager."""
    art = _main(site.get(PATH).text)
    return re.sub(r'<nav class="(crumbs|docs-pager|docs-children)".*?</nav>', "", art, flags=re.S)


def _answers(site) -> list[tuple[str, str]]:
    """(question, the HTML of its answer) for every question of the page. A question is a "####" in DOCS.md, which a
    docs sub-page shows as an h2. The count is held here, so no test passes on an empty list."""
    parts = re.split(r"<h2[^>]*>(.*?)</h2>", _body(site), flags=re.S)
    answers = [(_plain(q), a) for q, a in zip(parts[1::2], parts[2::2])]
    assert len(answers) == QUESTIONS, [q for q, _a in answers]
    return answers


def _links(html: str) -> list[str]:
    return [unescape(x) for x in re.findall(r'href="([^"]+)"', html)]


def test_the_page_is_a_docs_page_with_a_markdown_twin(site):
    page = next(x for x in docs_pages() if x["path"] == PATH)
    assert page["title"] == TITLE and page["depth"] == 2 and page["group"] == "Get started"
    r = site.get(PATH)
    assert r.status_code == 200 and f"<h1>{TITLE}</h1>" in re.sub(r"<h1[^>]*>", "<h1>", r.text)
    assert f'href="{PATH}"' in r.text.split("<article")[0]                       # in the docs menu
    assert site.get(PATH + ".md").status_code == 200


def test_every_question_is_a_question_with_a_short_answer(site):
    answers = _answers(site)
    assert len({q for q, _a in answers}) == QUESTIONS
    for q, a in answers:
        assert q.endswith("?"), q
        text = _plain(a)
        assert 150 <= len(text) <= 900, (q, len(text))
        assert a.count("<p>") == 1, q                                           # one paragraph, no list or table


def test_every_answer_links_to_a_docs_page_and_every_internal_link_answers(site):
    paths = {x["path"] for x in docs_pages()}
    fetched: dict[str, str] = {}
    for q, a in _answers(site):
        internal = [x for x in _links(a) if x.startswith("/") and not x.startswith("//")]
        docs = [x for x in internal if x.split("#")[0] in paths and x.split("#")[0] != PATH]
        assert docs, f"no /docs link in the answer to: {q}"
        for x in internal:
            path, _, frag = x.partition("#")
            if path not in fetched:
                r = site.get(path)                                               # TestClient follows a redirect
                assert r.status_code == 200, (q, x, r.status_code)
                fetched[path] = r.text
            if frag:
                assert re.search(rf'\bid="{re.escape(frag)}"', fetched[path]), (q, x)
    for x in _links(_body(site)):                                                # the intro's links as well
        if x.startswith("/"):
            assert site.get(x.split("#")[0]).status_code == 200, x


def test_no_link_leaves_the_site(site):
    assert [x for x in _links(_body(site)) if not x.startswith(("/", "#"))] == []


def test_the_page_states_no_price(site):
    text = _plain(_body(site))
    assert not [c for c in CURRENCY_SYMBOLS if c in text]
    assert not re.findall(CURRENCY_WORDS, text, flags=re.I)
    assert not re.findall(PRICE_WORDS, text, flags=re.I)
    # the figures the page may hold: the two standards' names and the token lifetime, nothing that reads as an amount
    numbers = re.findall(r"\d[\d  .,]*\d|\d", re.sub(r"ISO(/IEC)? 27001|SOC 2|365|S/4HANA", " ", text))
    assert sorted(numbers) == ["60", "90"], numbers
    assert "60 to 90 minutes" in text
