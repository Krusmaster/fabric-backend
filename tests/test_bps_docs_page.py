"""DOC-BPS (3 December 2026): the docs page "Business Process Solutions and Krusgraph"
(/docs/concepts/business-process-solutions-and-krusgraph), asked for by the founder on 3 December 2026.

What Microsoft's Business Process Solutions is (from Microsoft Learn, with links), what Krusgraph does on SAP tables in
Fabric, how the two could fit together with the overlap stated, the status in plain words and the disclosure. The page
stays at outcome level: no table or column names, no prices, no claim of a relationship with Microsoft or SAP."""
import codecs as _codecs
import re
from html import unescape
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from fabric_backend import discovery, pages, server

def _r(s: str) -> str:
    """Names kept out of the public text: stored in rot13, checked in plain form."""
    return _codecs.decode(s, "rot13")


PATH = "/docs/concepts/business-process-solutions-and-krusgraph"
LEARN = "https://learn.microsoft.com/en-us/azure/sap/business-process-solutions/"
DISCLOSURE = ("Krusgraph is independent and not affiliated with, endorsed by or sponsored by Microsoft or SAP.")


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
    assert "<title>Business Process Solutions and Krusgraph — Krusgraph docs</title>" in r.text
    assert PATH in discovery.sitemap_paths()
    assert f'href="{PATH}"' in r.text.split('<article')[0]                       # in the docs menu
    assert f'href="{PATH}"' in site.get("/docs/concepts/sap-on-fabric").text      # linked from SAP on Fabric
    assert site.get(PATH + ".md").status_code == 200


def test_the_page_opens_with_go_further_and_names_both_forms(site):
    """The founder, 3 December 2026: the page opens by asking whoever uses Business Process Solutions whether they want
    more, with the MCP server to get started. No speed claim (nothing is measured): "go further", not "accelerate"."""
    page = site.get(PATH).text
    text = _body(site)
    assert text.startswith("Business Process Solutions and Krusgraph Using Business Process Solutions in Microsoft "
                           "Fabric and want to go further?")
    assert "the Krusgraph MCP server, which you use from your AI assistant" in text and "Krusgraph for Fabric" in text
    assert '<a href="/docs/get-started/connect">Get started with the MCP server</a>' in page
    assert re.search(r'<meta name="description" content="Using Business Process Solutions in Microsoft Fabric and want '
                     r'to go further\?', page)
    low = text.lower()
    for word in ("accelerat", "faster", "speed", "in minutes", "quick"):
        assert word not in low, word


def test_the_sections_in_order(site):
    text = _body(site)
    heads = ["What Business Process Solutions is", "What Krusgraph does on SAP tables in Fabric",
             "The gap Krusgraph fills", "The business flow", "How they could fit together", "Status"]
    at = [text.index(h) for h in heads]
    assert at == sorted(at)
    assert text.rstrip().endswith("Salesforce, Inc.")


def test_business_process_solutions_is_written_out_before_the_abbreviation(site):
    text = _body(site)
    assert text.index("Business Process Solutions") < text.index("BPS")
    assert "Business Process Solutions (BPS)" in text


def test_microsoft_learn_is_the_source_and_every_link_is_a_learn_page_or_our_own(site):
    art = _main(site.get(PATH).text)
    links = re.findall(r'href="([^"#]+)', art)
    learn = [x for x in links if x.startswith(LEARN)]
    assert {x.removeprefix(LEARN) for x in learn} >= {"about-business-process-solutions",
                                                     "data-models-business-process-solutions", "faq"}
    others = [x for x in links if x.startswith("http") and not x.startswith(LEARN)]
    assert others == [], others
    for x in links:
        if x.startswith("/"):
            assert site.get(x).status_code == 200, x


def test_the_overlap_and_the_status_are_stated_plainly(site):
    text = _body(site)
    assert "For its standard areas, start with what it ships." in text
    assert "Krusgraph can also create a semantic model, a Power BI report and a data agent." in text
    assert "We have not yet run Krusgraph on output from Business Process Solutions." in text
    assert "tested on synthetic SAP-shaped data" in text
    assert "is planned" in text
    assert "Krusgraph for Fabric is in public preview." in text
    assert DISCLOSURE in text and "trademarks of the Microsoft group of companies" in text and "SAP SE" in text


def test_the_offer_is_90_free_days_with_nothing_promised_after(site):
    """The founder, 3 December 2026: for a limited time, organisations that already use Business Process Solutions get
    their first 90 days of Krusgraph for Fabric, the workload, free. No price or discount is stated, and what applies afterwards is agreed with each customer."""
    text = _body(site)
    page = site.get(PATH).text
    assert "Already using Business Process Solutions? Use Krusgraph for Fabric free for your first 90 days." in text
    # DOC-BPS5: the offer stands in its own box, near the top of the page, with the mail link as a button
    box = re.search(r'<aside class="bps-offer" id="bps-offer"[^>]*>.*?</aside>', page, re.S).group(0)
    assert "Limited-time offer" in box and "first 90 days" in box and 'class="bps-offer-cta" href="mailto:' in box
    assert page.index('id="bps-offer"') < page.index("Krusgraph comes in two forms")
    assert "The 90 days start when the workload runs in your tenant" in text and 'href="#status"' in page
    assert 'id="status"' in page
    assert "What applies after the 90 days is agreed with you before they end." in text
    assert text.index("first 90 days") < text.index("What Business Process Solutions is")
    # film A, about Business Process Solutions, plays under the offer (tests/test_bps_film_a.py)
    assert page.index('id="bps-explained-film"') < page.index("What Business Process Solutions is")
    assert "%" not in text and "discount" not in text.lower()


def test_the_wording_rules(site):
    text = _body(site)
    low = text.lower()
    for phrase in ("nothing leaves fabric", "never reads rows", "hallucinat", "partner", "certified", "endorsed by microsoft",
                   "price", "pricing", "cost", "together with", "works with business process solutions", "better than",
                   "unlike", "generally available"):
        assert phrase not in low, phrase
    assert not re.search(r"\bsafer\b", low)
    # no date promised for the test
    status = text[text.index("Status"):]
    assert not re.search(r"\b(19|20)\d\d\b|january|february|march|april|may|june|july|august|september|october|"
                         r"november|december|\bq[1-4]\b|next week|next month|soon", status.split("Krusgraph is independent")[0].lower())
    # outcome level: no SAP table or column names
    for name in ("MANDT", "VBELN", "VBAK", "VBAP", "KNA1", "ACDOCA", "BSEG", "DD03ND", "I_SALESDOCUMENT", "CDS"):
        assert not re.search(rf"\b{name}\b", text), name
    assert "<code>" not in _main(site.get(PATH).text).split('<nav class="docs-pager"')[0]


def test_no_customer_or_contact_is_named():
    md = pages.docs_md()
    start = md.index("### Business Process Solutions and Krusgraph")
    page = md[start:md.index("\n## ", start)]
    for name in ("Nords", "Galenica", _r("Thfgni"), "K-10", "product owner"):
        assert name not in page, name


FLOW = ("bps-flow.svg", "bps-flow-portrait.svg")
BANNED = ("planned setup", "partner", "certified", "endorsed", "together with", "works with business process solutions",
          "price", "pricing", "cost", "nothing leaves fabric", "never reads rows", "hallucinat", "dataflow", "better than",
          "unlike", "generally available")


def test_the_flow_sketch_sits_in_how_they_could_fit_together(site):
    """DOC-BPS6 (the founder, 3 December 2026): a left-to-right sketch of how Business Process Solutions and Krusgraph
    fit, under "How they could fit together", with a caption and the five steps in words. Microsoft's part only as Learn
    states it; the status as the page states it; no logo, no table or column names, none of the page's banned phrases."""
    art = _main(site.get(PATH).text)
    at = art.index('<figure class="hs-figure" id="bps-flow">')
    assert art.index('id="how-they-could-fit-together"') < at < art.index("On the tables that have landed in Fabric")
    fig = art[at:art.index("</figure>", at) + 9]
    assert f'<img src="/static/{FLOW[0]}"' in fig and f'srcset="/static/{FLOW[1]}"' in fig
    assert 'alt="From SAP to what Krusgraph builds, left to right.' in fig
    assert pages.BPS_FLOW_CAPTION in _plain(fig)
    steps = [_plain(x) for x in re.findall(r"<li>(.*?)</li>", fig, re.S)]
    assert len(steps) == 5 and steps[0].startswith("SAP systems, the source")
    assert "as Microsoft Learn describes it" in steps[1] and "Not yet run on Business Process Solutions output" in steps[3]
    assert "tested on synthetic SAP-shaped data" in steps[3] and "only after a yes" in steps[3]
    assert steps[4].endswith("For its standard areas, start with what it ships.")
    assert "beyond the standard areas" in steps[4]
    static = Path(pages.__file__).parent / "static"
    for name in FLOW:
        svg = (static / name).read_text(encoding="utf-8")
        assert svg.lstrip().startswith("<svg") and svg.count("<svg") == 1, name
        assert "<script" not in svg and "href" not in svg and "<image" not in svg, name
        words = (_plain(svg) + " " + re.search(r'aria-label="([^"]*)"', svg).group(1)).lower()
        for phrase in BANNED:
            assert phrase not in words, (name, phrase)
        assert "%" not in _plain(svg)
        for phrase in ("an illustration, not a product diagram", "not affiliated with microsoft or sap",
                       "not yet run on business process solutions output", "tested on synthetic sap-shaped data",
                       "start with what it ships"):
            assert phrase in words, (name, phrase)
        for table in ("MANDT", "VBELN", "VBAK", "VBAP", "KNA1", "ACDOCA", "BSEG", "CDS"):
            assert not re.search(rf"\b{table}\b", _plain(svg)), (name, table)
        r = site.get(f"/static/{name}")
        assert r.status_code == 200 and r.headers["content-type"].startswith("image/svg+xml"), name
    md = site.get(PATH + ".md").text
    assert "1. SAP systems, the source" in md and "5. What Krusgraph builds" in md
