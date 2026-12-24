"""DOC-MON (3 December 2026): the docs page "Monitor ERP and Krusgraph" (/docs/concepts/monitor-erp-and-krusgraph),
asked for by the founder on 3 December 2026, for a company that runs Monitor ERP and wants its data in Microsoft Fabric.

Sources: docs/NORDIC-PACK.md ("### Monitor", "## Monitor ERP customers", the steps), docs/CONNECT-DESIGN.md (sections
1.2-1.5, 3.3 and 5), and Krusgraph's own docs and trust page. Monitor's public site could not be read from the round that
wrote the page, so Monitor ERP is described only as a Swedish ERP system for manufacturing companies by Monitor ERP System
AB, and its integrations page is said to be not verified. The page states plainly what is designed and what is built
(only the file-export load notebook, not run in Fabric), that there is no Monitor pack and what one would be built from,
where the rows stay (in Krusgraph's own wording, never "never reads rows"), the open questions for the vendor as
questions, the status, and the independence and trademark lines. Outcome level: no table or column names, no prices,
no dates promised, no claim of a relationship with Monitor ERP System AB or Microsoft, no person named."""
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


PATH = "/docs/concepts/monitor-erp-and-krusgraph"
VENDOR = "https://www.monitorerp.com/"
DISCLOSURE = ("Krusgraph is independent and not affiliated with, endorsed by or sponsored by Monitor ERP System AB or "
              "Microsoft.")
FLOW = ("erp-flow.svg", "erp-flow-portrait.svg")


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
    art = _main(site.get(PATH).text)
    art = re.sub(r'<nav class="(crumbs|docs-pager|docs-children)".*?</nav>', "", art, flags=re.S)
    return _plain(art)


def _md_section() -> str:
    md = pages.docs_md()
    start = md.index("### Monitor ERP and Krusgraph")
    return md[start:md.index("\n## ", start)]


def test_the_page_is_served_listed_next_to_bps_and_has_a_markdown_twin(site):
    r = site.get(PATH)
    assert r.status_code == 200
    assert "<title>Monitor ERP and Krusgraph — Krusgraph docs</title>" in r.text
    assert PATH in discovery.sitemap_paths()
    menu = r.text.split("<article")[0]
    assert f'href="{PATH}"' in menu
    assert menu.index('href="/docs/concepts/business-process-solutions-and-krusgraph"') < menu.index(f'href="{PATH}"')
    assert site.get(PATH + ".md").status_code == 200


def test_the_opening_says_what_krusgraph_does_and_names_both_forms(site):
    page, text = site.get(PATH).text, _body(site)
    assert text.startswith("Monitor ERP and Krusgraph Running Monitor ERP and want your data in Microsoft Fabric? "
                           "Krusgraph maps the tables once they are in Fabric, proposes keys and links by rule, counts "
                           "them on your rows and builds the items you approve.")
    assert re.search(r'<meta name="description" content="Running Monitor ERP and want your data in Microsoft Fabric\?', page)
    assert "the Krusgraph MCP server" in text and "Krusgraph for Fabric" in text
    assert "neither connects to Monitor ERP" in text
    assert '<a href="/docs/get-started/connect">Get started with the MCP server</a>' in page


def test_the_sections_in_order(site):
    heads = [_plain(h) for h in re.findall(r'<h2 id="[^"]+">(.*?)</h2>', _main(site.get(PATH).text))]
    assert heads == ["What Monitor ERP is", "How Monitor data could reach Fabric",
                     "What Krusgraph does once the tables have landed", "The gap Krusgraph fills", "Where the rows stay", "What would help", "Status"]
    assert _body(site).rstrip().endswith("Monitor and Monitor ERP are trademarks of their owner.")


def test_monitor_erp_is_described_only_as_far_as_was_read(site):
    text = _body(site)
    assert "Monitor ERP is a Swedish ERP system for manufacturing companies, made by Monitor ERP System AB." in text
    assert "we have not verified its integrations page" in text
    assert "We found no public field reference for Monitor ERP" in text


def test_the_three_routes_and_their_honest_state(site):
    art = _main(site.get(PATH).text)
    at = art.index('id="how-monitor-data-could-reach-fabric"')
    table = art[art.index("<table", at):art.index("</table>", at)]
    rows = [[_plain(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", r, re.S)] for r in re.findall(r"<tr>(.*?)</tr>", table, re.S)[1:]]
    assert [r[0] for r in rows] == ["The API, through a notebook in your Fabric",
                                    "The database, through a Copy job and a gateway", "File exports"]
    assert rows[0][2] == "Designed, not built" and rows[1][2] == "Designed, not built"
    assert rows[2][2].startswith("The load notebook is built") and "has not been run in Fabric" in rows[2][2]
    assert "never reaches Krusgraph" in rows[0][1]
    text = _body(site)
    assert "Nothing in these routes is built for Monitor ERP specifically." in text
    assert "Krusgraph does not move rows." in text


def test_no_monitor_pack_and_what_one_would_be_built_from(site):
    text = _body(site)
    assert "There is no Monitor pack." in text
    for source in ("Monitor's own documentation", "a customer's schema export", "checks on that customer's own rows"):
        assert source in text, source
    assert "with written permission" in text and "no rows" in text
    assert "Nothing in it would be guessed" in text
    assert "measured on synthetic schemas" in text and "not on any product's schema" in text


def test_where_the_rows_stay_in_krusgraph_s_own_words(site):
    text = _body(site)
    assert "the rows stay in your tenant and the loads run on your capacity" in text
    assert "return names, types, rules and counts, not row values" in text
    assert "masks columns that look like personal data" in text            # sample_rows reads a few rows: said plainly
    assert 'href="/trust"' in _main(site.get(PATH).text)


def test_the_vendor_questions_are_questions(site):
    art = _main(site.get(PATH).text)
    at = art.index('id="what-would-help"')
    items = [_plain(x) for x in re.findall(r"<li>(.*?)</li>", art[at:art.index('id="status"')], re.S)]
    assert [i.split(".")[0] for i in items] == ["Partner API key", "API licence", "Rate limits", "Direct database reads",
                                                "Field documentation"]
    assert all("?" in i for i in items)
    assert all(not re.search(r"\b(must|require|demand)", i.lower()) for i in items)
    assert "questions we would like to ask Monitor ERP System AB" in _body(site)


def test_the_status_lines(site):
    text = _body(site)
    status = text[text.rindex("Status"):text.index(DISCLOSURE)]
    for line in ("Nothing is built for Monitor ERP specifically, and there is no Monitor pack.",
                 "We have not run Krusgraph on data from Monitor ERP.",
                 "only the loading of file exports is built. It has been tested on a local Spark, not run in Fabric.",
                 "Krusgraph for Fabric is in public preview."):
        assert line in status, line
    assert not re.search(r"\b(19|20)\d\d\b|january|february|march|april|\bmay\b|june|july|august|september|october|"
                         r"november|december|\bq[1-4]\b|next week|next month|soon|planned", status.lower())


def test_the_disclosure_and_the_trademarks(site):
    text = _body(site)
    assert DISCLOSURE in text
    assert "Monitor ERP is a product of Monitor ERP System AB." in text
    assert "trademarks of the Microsoft group of companies" in text


def test_the_vendor_s_site_is_the_only_outside_link(site):
    links = re.findall(r'href="([^"#]+)', _main(site.get(PATH).text))
    assert VENDOR in links
    assert [x for x in links if x.startswith("http") and x != VENDOR] == []
    for x in links:
        if x.startswith("/"):
            assert site.get(x).status_code == 200, x


def test_the_flow_sketch(site):
    art = _main(site.get(PATH).text)
    at = art.index('<figure class="hs-figure" id="erp-flow">')
    assert at < art.index('id="what-monitor-erp-is"')
    fig = art[at:art.index("</figure>", at) + 9]
    assert f'<img src="/static/{FLOW[0]}"' in fig and f'srcset="/static/{FLOW[1]}"' in fig
    assert pages.ERP_FLOW_CAPTION in _plain(fig)
    steps = [_plain(x) for x in re.findall(r"<li>(.*?)</li>", fig, re.S)]
    assert len(steps) == 5 and "designed, not built" in steps[1] and "built, not run in Fabric" in steps[1]
    assert "There is no Monitor pack" in steps[3] and "only after your yes" in steps[3]
    static = Path(pages.__file__).parent / "static"
    for name in FLOW:
        svg = (static / name).read_text(encoding="utf-8")
        assert svg.lstrip().startswith("<svg") and svg.count("<svg") == 1, name
        assert "<script" not in svg and "href" not in svg and "<image" not in svg, name
        words = (_plain(svg) + " " + re.search(r'aria-label="([^"]*)"', svg).group(1)).lower()
        for phrase in ("partner", "certified", "endorsed", "price", "cost", "never reads rows", "nothing leaves fabric",
                       "planned setup", "together with", "safer"):
            assert phrase not in words, (name, phrase)
        for phrase in ("designed, not built", "built, not run in fabric", "no monitor pack", "not affiliated with monitor",
                       "an illustration, not a product diagram"):
            assert phrase in words, (name, phrase)
        r = site.get(f"/static/{name}")
        assert r.status_code == 200 and r.headers["content-type"].startswith("image/svg+xml"), name


def test_the_wording_rules(site):
    low = _body(site).lower()
    assert low.count("partner") == low.count("partner api key")        # the vendor's term, in a question only
    for phrase in ("nothing leaves fabric", "never reads rows", "hallucinat", "certified", "endorsed by monitor",
                   "recommended by", "official", "price", "pricing", "cost", "free", "better than", "unlike",
                   "together with", "works with monitor", "integrates with", "seamless", "faster", "quick", "speed",
                   "in minutes", "generally available", "we will", "soon"):
        assert phrase not in low, phrase
    assert "endorsed" not in low.replace(DISCLOSURE.lower(), "")
    assert not re.search(r"\bsafer\b", low)
    assert not re.search(r"\b(chf|eur|usd|sek)\b|[€$£%]", low)
    assert "<code>" not in _main(site.get(PATH).text).split('<nav class="docs-pager"')[0]   # no table or column names


def test_no_customer_or_person_is_named():
    page = _md_section()
    for name in ("Nords", "Galenica", _r("Thfgni"), _r("Xehfr,"), "K-10", "CEO", "pilot customer", "asked for"):
        assert name not in page, name
