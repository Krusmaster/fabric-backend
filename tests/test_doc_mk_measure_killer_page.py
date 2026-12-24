"""DOC-MK (3 December 2026): the docs page "Measure Killer and Krusgraph"
(/docs/build-from-a-plan/measure-killer-and-krusgraph), asked for by the founder on 3 December 2026.

What Measure Killer is (from the maker's public pages, as of the date they were checked), what Krusgraph does, how the
two fit together (build and check first, then clean up and audit), that they are not integrated today, ideas named as
ideas only, the status and the disclosure. Outcome level: no column names, no prices, no claim of a relationship with
Brunner BI or Microsoft."""
import codecs as _codecs
import re
from pathlib import Path
from html import unescape

import pytest
from starlette.testclient import TestClient

from fabric_backend import discovery, pages, server

def _r(s: str) -> str:
    """Names kept out of the public text: stored in rot13, checked in plain form."""
    return _codecs.decode(s, "rot13")


PATH = "/docs/build-from-a-plan/measure-killer-and-krusgraph"
MAKER = "https://measurekiller.com/"
DISCLOSURE = ("Krusgraph is independent and not affiliated with, endorsed by or sponsored by Brunner BI or Microsoft. "
              "Measure Killer is a product of Brunner BI.")


@pytest.fixture
def site(monkeypatch):
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    with TestClient(server.build_app()) as c:
        yield c


def _main(page: str) -> str:
    return page[page.index('<article class="prose docs">'):page.index("</article>")]


def _plain(html: str) -> str:
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", html))).strip()


def _body(site) -> str:
    """The page's own text: the article without the breadcrumb, the child list and the pager."""
    art = _main(site.get(PATH).text)
    art = re.sub(r'<nav class="(crumbs|docs-pager|docs-children)".*?</nav>', "", art, flags=re.S)
    return _plain(art)


def test_the_page_is_served_listed_and_has_a_markdown_twin(site):
    r = site.get(PATH)
    assert r.status_code == 200
    assert "<title>Measure Killer and Krusgraph — Krusgraph docs</title>" in r.text
    assert PATH in discovery.sitemap_paths()
    assert f'href="{PATH}"' in r.text.split('<article')[0]                       # in the docs menu
    assert site.get(PATH + ".md").status_code == 200


def test_the_sections_in_order(site):
    text = _body(site)
    heads = ["What Measure Killer is", "What Krusgraph does", "The gap Krusgraph fills", "The business flow", "How they fit together", "Where they overlap",
             "Not integrated today", "Ideas we would like to explore", "Status"]
    at = [text.index(h) for h in heads]
    assert at == sorted(at)
    assert text.rstrip().endswith("Measure Killer is a trademark of its owner.")


def test_the_order_of_use_and_the_honest_lines(site):
    text = _body(site)
    assert "The natural order is to build and check with Krusgraph, then clean up and audit with Measure Killer." in text
    assert "The two tools do not exchange anything. A person runs one, then the other." in text
    assert "These are ideas, not features of either tool" in text
    assert "We have not run Measure Killer on a model that Krusgraph created." in text
    assert "Krusgraph for Fabric is in public preview." in text
    assert "as of 30 November 2026" in text
    assert DISCLOSURE in text and "trademarks of the Microsoft group of companies" in text


def test_the_maker_is_the_source_and_every_link_is_the_maker_s_or_our_own(site):
    art = _main(site.get(PATH).text)
    links = re.findall(r'href="([^"#]+)', art)
    maker = [x for x in links if x.startswith(MAKER)]
    assert MAKER in maker and len(maker) >= 3
    others = [x for x in links if x.startswith("http") and not x.startswith(MAKER)]
    assert others == [], others
    for x in links:
        if x.startswith("/"):
            assert site.get(x).status_code == 200, x


def test_the_wording_rules(site):
    text = _body(site)
    low = text.lower()
    for phrase in ("nothing leaves fabric", "never reads rows", "hallucinat", "partner", "certified", "integration",
                   "integrates", "works with measure killer", "together with", "endorsed by brunner", "recommended by",
                   "official", "price", "pricing", "free edition", "paid", "licen", "better than", "unlike",
                   "generally available", "customers"):
        assert phrase not in low, phrase
    assert not re.search(r"\bsafer\b", low)
    assert not re.search(r"\b(chf|eur|usd|sek)\b|[€$£]", low)
    # outcome level: no code, so no column or table names
    assert "<code>" not in _main(site.get(PATH).text).split('<nav class="docs-pager"')[0]


def test_no_customer_or_person_is_named():
    md = pages.docs_md()
    start = md.index("### Measure Killer and Krusgraph")
    page = md[start:md.index("\n## ", start)]
    for name in ("Nords", "Galenica", _r("Thfgni"), "Brunner BI GmbH", "Brunner,", "Brunner ", "Sweep"):
        if name == "Brunner ":
            assert not re.search(r"Brunner (?!BI)", page), name
            continue
        assert name not in page, name


# DOC-MK3 (3 December 2026): the flow sketch and the gap Krusgraph fills, on this page and on the BPS and Monitor pages.
MK_FLOW = ("build-audit-flow.svg", "build-audit-flow-portrait.svg")


def test_the_flow_sketch_sits_under_how_they_fit_together(site):
    art = _main(site.get(PATH).text)
    at = art.index('<figure class="hs-figure" id="build-audit-flow">')
    assert art.index('id="the-gap-krusgraph-fills"') < art.index('id="how-they-fit-together"') < at
    fig = art[at:art.index("</figure>", at) + 9]
    assert f'<img src="/static/{MK_FLOW[0]}"' in fig and f'srcset="/static/{MK_FLOW[1]}"' in fig
    assert pages.MK_FLOW_CAPTION in _plain(fig)
    steps = [_plain(x) for x in re.findall(r"<li>(.*?)</li>", fig, re.S)]
    assert len(steps) == 5 and "Created live in Fabric on synthetic data" in steps[2]
    assert "Not yet run on a model Krusgraph created" in steps[4]
    static = Path(pages.__file__).parent / "static"
    for name in MK_FLOW:
        svg = (static / name).read_text(encoding="utf-8")
        assert svg.lstrip().startswith("<svg") and svg.count("<svg") == 1, name
        assert "<script" not in svg and "href" not in svg and "<image" not in svg, name
        words = (_plain(svg) + " " + re.search(r'aria-label="([^"]*)"', svg).group(1)).lower()
        for phrase in ("partner", "certified", "endorsed", "price", "cost", "never reads rows", "nothing leaves fabric",
                       "together with", "safer", "integrated with", "maker"):
            assert phrase not in words, (name, phrase)
        for phrase in ("the gap krusgraph fills", "not yet run on a model krusgraph created", "do not exchange anything",
                       "not affiliated with brunner bi", "an illustration, not a product diagram", "only an idea"):
            assert phrase in words, (name, phrase)
        r = site.get(f"/static/{name}")
        assert r.status_code == 200 and r.headers["content-type"].startswith("image/svg+xml"), name


@pytest.mark.parametrize("path", [PATH, "/docs/concepts/business-process-solutions-and-krusgraph",
                                  "/docs/concepts/monitor-erp-and-krusgraph"])
def test_each_page_says_the_gap_krusgraph_fills_and_what_both_give(site, path):
    text = _plain(_main(site.get(path).text))
    assert "The gap Krusgraph fills" in text
    gap = text[text.index("The gap Krusgraph fills"):]
    assert "That is the step Krusgraph does" in gap or "Krusgraph does that step" in gap
    assert "from using both" in gap or "from both" in gap
