"""SEO1 (25 December 2026): what a search engine and an AI reader see of each public page. Every docs page has one title
and one description of its own, the description fits a search result, every page of the docs menu is in the sitemap and
answers, canonical and Open Graph say the page's own address, the structured data parses, and /llms.txt links the
public pages it left out. With client registration on and off (production runs with it on: eight more docs pages)."""
import html as _html
import json
import re

import pytest
from starlette.testclient import TestClient

from fabric_backend import answer_pages, discovery, page_meta, pages, server

ORIGIN = "https://krusgraph.test"


class _Site:
    """One app for the module and each page fetched once: the checks below read the same 170 pages several times."""

    def __init__(self, client):
        self._client, self._seen = client, {}

    def get(self, path, **kw):
        key = (path, tuple(sorted(kw.items())))
        if key not in self._seen:
            self._seen[key] = self._client.get(path, **kw)
        return self._seen[key]


@pytest.fixture(scope="module", params=["", "1"], ids=["registration-off", "registration-on"])
def client(request):
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("PRODUCT_NAME", "Krusgraph")
        mp.setenv("MCP_PUBLIC_URL", ORIGIN + "/mcp")
        mp.setenv("CONTACT_EMAIL", "hello@krusgraph.test")
        mp.setenv("ENTRA_CLIENT_ID", "cid-123")
        mp.setenv("KRUSGRAPH_CLIENT_REGISTRATION", request.param)
        with TestClient(server.build_app()) as c:
            yield _Site(c)


def _head(text: str) -> dict:
    head = text.split("</head>")[0]
    return {"titles": [_html.unescape(t.strip()) for t in re.findall(r"<title>(.*?)</title>", head, re.S)],
            "descriptions": [_html.unescape(d) for d in re.findall(r'<meta name="description" content="([^"]*)"', head)],
            "canonical": re.findall(r'<link rel="canonical" href="([^"]*)"', head),
            "og": dict(re.findall(r'<meta property="(og:[a-z:_]+)" content="([^"]*)"', head)),
            "ld": re.findall(r'<script type="application/ld\+json"[^>]*>(.*?)</script>', text, re.S)}


@pytest.fixture
def docs_heads(client):
    return {x["path"]: _head(client.get(x["path"]).text) for x in pages.docs_pages()}


def test_every_docs_page_has_one_title_and_one_description_of_its_own(docs_heads):
    assert len(docs_heads) > 100
    titles, descriptions = {}, {}
    for path, h in docs_heads.items():
        assert len(h["titles"]) == 1 and len(h["descriptions"]) == 1, path
        title, description = h["titles"][0], h["descriptions"][0]
        assert title.endswith("docs") and "Krusgraph" in title and "{{" not in title, (path, title)
        assert title not in titles, (path, titles.get(title), title)
        assert description not in descriptions, (path, descriptions.get(description), description)
        titles[title], descriptions[description] = path, path


def test_every_docs_description_fits_a_search_result_and_says_something(docs_heads):
    generic = pages._fill(pages.DOCS_DESC, escape=False)
    assert len(generic) <= page_meta.LIMIT
    for path, h in docs_heads.items():
        description = h["descriptions"][0]
        assert 40 <= len(description) <= page_meta.LIMIT == 160, (path, len(description), description)
        assert "{{" not in description and "<" not in description and "\n" not in description, (path, description)
        assert (description == generic) == (path == "/docs"), (path, description)      # only the overview keeps the generic line


def test_a_description_is_the_pages_own_first_paragraph_cut_at_a_sentence_or_a_word(client):
    # a first paragraph that fits is the description, word for word
    h = _head(client.get("/docs/why/vision").text)
    assert h["descriptions"] == ["A sketch of the app we are drawing toward: Where Krusgraph is heading."]
    # a longer one is cut at a sentence when that leaves enough, else at a word with an ellipsis; never mid-word
    for path in ("/docs/concepts/sources", "/docs/get-started/first-time-errors", "/docs/items/pipeline"):
        text = client.get(path).text
        description = _head(text)["descriptions"][0]
        article = re.search(r'<article class="prose docs">(.*?)</article>', text, re.S).group(1)
        plain = " ".join(_html.unescape(re.sub(r"<[^>]+>", "", article)).split())
        assert description.rstrip("…") in plain, (path, description)
        assert description[-1] in ".!?…:", (path, description)
    # two pages open with the same paragraph: each says which page it is
    a = _head(client.get("/docs/explore-and-check/review-check-then-create").text)["descriptions"][0]
    b = _head(client.get("/docs/krusgraph-for-fabric/next-steps-with-other-workloads").text)["descriptions"][0]
    assert a.startswith("Review, check, then create. To start in Fabric:") and b.startswith("Next steps with other workloads. To start in Fabric:")


def test_fit_keeps_whole_sentences_and_never_cuts_a_word():
    fit = page_meta.fit
    assert fit("Short text.") == "Short text."
    assert fit("  spaces   and\nlines  ") == "spaces and lines"
    long = "A first sentence that is long enough to stand alone as a description of the page it is on. " + "More words follow here. " * 10
    assert fit(long) == "A first sentence that is long enough to stand alone as a description of the page it is on. More words follow here. More words follow here."
    assert len(fit(long)) <= 160
    short_first = "Too short. " + "word " * 60
    cut = fit(short_first)
    assert cut.endswith("…") and len(cut) <= 160 and cut.startswith("Too short. word word") and not cut[:-1].endswith(" ")
    one = "word " * 60
    assert fit(one).endswith("word…") and len(fit(one)) <= 160
    assert fit("x" * 150 + " and a tail that does not fit at all", limit=160) == "x" * 150 + " and a…"
    assert page_meta.docs_description("Title", "", "generic") == "generic"
    assert page_meta.docs_description("Title", "Own text.", "generic") == "Own text."
    assert page_meta.docs_description("Title", "Own text.", "generic", shared=True) == "Title. Own text."
    assert page_meta.docs_description("Is it so?", "Own text.", "generic", shared=True) == "Is it so? Own text."


def test_the_question_pages_use_the_same_rule(client):
    assert answer_pages.DESCRIPTION_MAX == page_meta.LIMIT
    for pg in pages.docs_pages():
        if pg["group"] == answer_pages.GROUP and pg["depth"] == 2 and answer_pages.short_answer(pg["md"]):
            description = _head(client.get(pg["path"]).text)["descriptions"][0]
            assert description == answer_pages.description(pg["md"]) and len(description) <= 160, pg["path"]
            assert description[:30].lower() == answer_pages.short_answer(pg["md"])[:30].lower(), pg["path"]


def test_every_page_of_the_docs_menu_is_in_the_sitemap_and_answers(client):
    locs = re.findall(r"<loc>([^<]+)</loc>", client.get("/sitemap.xml").text)
    assert len(locs) == len(set(locs)) and all(x.startswith(ORIGIN + "/") for x in locs)
    in_sitemap = {x[len(ORIGIN):] for x in locs}
    menu = re.search(r'<nav class="docs-menu"[^>]*>(.*?)</nav>', client.get("/docs").text, re.S).group(1)
    hrefs = set(re.findall(r'href="([^"#]+)"', menu))
    assert len(hrefs) > 100 and hrefs <= in_sitemap, sorted(hrefs - in_sitemap)
    assert {x["path"] for x in pages.docs_pages()} <= in_sitemap
    for path in sorted(in_sitemap):
        r = client.get(path, follow_redirects=False)
        assert r.status_code == 200 and "noindex" not in r.headers.get("x-robots-tag", ""), path
        assert '<meta name="robots" content="noindex' not in r.text, path


def test_canonical_and_open_graph_say_the_pages_own_address(client):
    for path in discovery.sitemap_paths():
        h = _head(client.get(path).text)
        assert h["canonical"] == [ORIGIN + path], path
        assert h["og"].get("og:url") == ORIGIN + path, path
        assert _html.unescape(h["og"].get("og:title", "")) == h["titles"][0], path
        assert _html.unescape(h["og"].get("og:description", "")) == h["descriptions"][0], path
        assert h["og"].get("og:image", "").startswith("https://") and h["og"].get("og:type") in ("website", "article"), path


def test_no_two_pages_of_the_sitemap_share_a_title(client):
    seen = {}
    for path in discovery.sitemap_paths():
        titles = _head(client.get(path).text)["titles"]
        assert len(titles) == 1 and titles[0] not in seen, (path, seen.get(titles[0] if titles else ""), titles)
        seen[titles[0]] = path


def test_structured_data_parses_and_a_faq_has_its_question_and_answer(client):
    faq = 0
    for path in discovery.sitemap_paths():
        for block in _head(client.get(path).text)["ld"]:
            data = json.loads(block)                                           # fails on JSON that does not parse
            assert "schema.org" in data["@context"], path
            for item in data.get("@graph", [data]):
                assert item.get("@type"), path
                if item["@type"] == "FAQPage":
                    faq += 1
                    names = [q["name"] for q in item["mainEntity"]]
                    assert names and len(names) == len(set(names)), path
                    for q in item["mainEntity"]:
                        assert q["@type"] == "Question" and q["acceptedAnswer"]["@type"] == "Answer" and q["acceptedAnswer"]["text"].strip(), path
    assert faq >= 14


def test_llms_txt_links_the_public_pages_it_left_out(client):
    llms = client.get("/llms.txt").text
    for path in page_meta.LLMS_PAGES:
        _template, title, description, _nav = pages.PAGES[path]
        line = next((x for x in llms.splitlines() if f"]({ORIGIN}{path})" in x), "")
        assert line.startswith("- [") and line.endswith(pages._fill(description, escape=False)), path   # the page's own words
        assert client.get(path).status_code == 200 and path in discovery.sitemap_paths(), path
    assert f"]({ORIGIN}/security.md): " in llms and client.get("/security.md").status_code == 200
    assert llms.count("## ") == llms.count("\n## ") and "{{" not in llms and "{more_pages}" not in llms
    # every page of the sitemap is linked from llms.txt, as itself or as its Markdown twin, but for the ones named here
    linked = set(re.findall(r"\]\(" + re.escape(ORIGIN) + r"([^)#\s]*)\)", llms))
    linked |= {re.sub(r"\.md$", "", x) for x in linked}
    left_out = {p for p in discovery.sitemap_paths() if p not in linked}
    assert left_out == {"/", "/accessibility", "/cookies", "/partners", "/partners/workspace", "/de", "/ch", "/dk", "/sv"}, sorted(left_out)
