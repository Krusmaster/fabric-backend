"""DOC-CJ (3 December 2026): the docs page "Copilot Studio, Joule and Krusgraph"
(/docs/get-started/copilot-studio-joule-and-krusgraph), asked for by the founder on 3 December 2026 after a film on the
same subject.

The page follows the route the founder set out: Joule and Microsoft 365 Copilot talk to each other, an agent
built in Copilot Studio connects to the Krusgraph MCP server (the bridge), and Krusgraph works in Microsoft Fabric. Each
step carries its status as Microsoft Learn states it, the gap (agents built in Copilot Studio aren't routed through the
Joule and Copilot integration) is said plainly, and the page says plainly that the route is "Not yet tried end to end" (the founder dropped "planned
setup" as a label on 3 December 2026): Krusgraph has not
been tried with Copilot Studio (fabric_backend/concepts.py says the same) and no route from Joule is verified. No SAP
page was read, so the page states nothing SAP documents. Outcome level: no code, no prices, no claim of a relationship
with Microsoft or SAP, no speed claims, and nothing that says Krusgraph builds a dataflow (it builds notebooks and a
pipeline)."""
import codecs as _codecs
import re
from html import unescape
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from fabric_backend import concepts, discovery, pages, server

def _r(s: str) -> str:
    """Names kept out of the public text: stored in rot13, checked in plain form."""
    return _codecs.decode(s, "rot13")


PATH = "/docs/get-started/copilot-studio-joule-and-krusgraph"
LEARN = "https://learn.microsoft.com/en-us/"
TECHWIESE = ("https://www.microsoft.com/de-de/techwiese/news/sap-on-azure-neuerungen-zur-sap-teched-2026-fuer-ki-"
             "integration-sicherheit-und-betrieb.aspx")
STATIC = Path(pages.__file__).parent / "static"
SKETCHES = ("cj-route.svg", "cj-route-portrait.svg")
DISCLOSURE = "Krusgraph is independent and not affiliated with, endorsed by or sponsored by Microsoft or SAP."
NOT_TRIED = "We have not yet tried Copilot Studio as a client of Krusgraph."
NO_JOULE_ROUTE = "We have not verified a route from Joule to Krusgraph."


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


def _md_section() -> str:
    md = pages.docs_md()
    start = md.index("### Copilot Studio, Joule and Krusgraph")
    return md[start:md.index("\n### ", start + 1)]


def test_the_page_is_served_listed_under_get_started_and_has_a_markdown_twin(site):
    r = site.get(PATH)
    assert r.status_code == 200
    assert "<title>Copilot Studio, Joule and Krusgraph — Krusgraph docs</title>" in r.text
    assert PATH in discovery.sitemap_paths()
    assert f'href="{PATH}"' in r.text.split('<article')[0]                         # in the docs menu
    assert f'href="{PATH}"' in site.get("/docs/get-started/connect").text           # linked from Connect
    md = site.get(PATH + ".md")
    assert md.status_code == 200 and "# Copilot Studio, Joule and Krusgraph" in md.text
    # in Get started, after Connect and before What you can ask
    gs = [x["title"] for x in pages.docs_pages() if x["group"] == "Get started" and x["depth"] == 2]
    at = gs.index("Copilot Studio, Joule and Krusgraph")
    assert gs.index("Connect") < at < gs.index("What you can ask")


def test_the_page_opens_with_the_question_and_says_planned(site):
    text = _body(site)
    page = site.get(PATH).text
    assert text.startswith("Copilot Studio, Joule and Krusgraph Want to reach Krusgraph from SAP Joule or Microsoft 365 "
                           "Copilot?")
    assert re.search(r'<meta name="description" content="Want to reach Krusgraph from SAP Joule or Microsoft 365 '
                     r'Copilot\?', page)
    head = text[:text.index("The route, step by step")]
    assert ("Not yet tried end to end. We have not yet tried Copilot Studio as a client of Krusgraph, and we have not "
            "verified a route from Joule to Krusgraph.") in head
    assert '<a href="/docs/get-started/connect">Connect</a>' in _main(page).split('id="the-planned-route"')[0]


def test_the_sections_in_order(site):
    text = _body(site)
    heads = [_plain(h) for h in re.findall(r"<h2 id=\"[^\"]+\">(.*?)</h2>", _main(site.get(PATH).text))]
    assert heads == ["Two routes from one question", "The route, step by step", "Joule and Microsoft 365 Copilot", "The gap: agents built in Copilot Studio",
                     "Agent2Agent between Joule and Copilot Studio agents", "Copilot Studio and the Krusgraph MCP server",
                     "Krusgraph and Microsoft Fabric", "Sign-in and permissions", "Status"]
    assert text.rstrip().endswith("in Germany and other countries.")


def test_each_step_of_the_route_has_its_status(site):
    page = site.get(PATH).text
    rows = {_plain(a): _plain(b) for a, b in re.findall(r"<tr><td>(.*?)</td><td>(.*?)</td></tr>", _main(page))}
    assert rows["Joule and Microsoft 365 Copilot talk to each other"].startswith("Available: a managed integration")
    assert rows["From that integration to an agent built in Copilot Studio"].startswith("The gap.")
    assert "aren't routed through that integration" in rows["From that integration to an agent built in Copilot Studio"]
    a2a = rows["Joule and Copilot Studio agents over Agent2Agent (A2A)"]
    assert a2a.startswith("Not confirmed.") and "being tested with selected customers" in a2a and "German" in a2a
    assert rows["Copilot Studio agent to the Krusgraph MCP server"] == ("Supported by Copilot Studio, on Microsoft Learn. "
                                                                        "Not yet tried with Krusgraph")
    assert rows["What Joule reads on the SAP side"] == "SAP's description, not verified by us"
    assert "Krusgraph to Microsoft Fabric" in rows


def test_the_sketch_is_in_the_slot_and_the_words_stay_in_the_markdown(site):
    """The sketch of the route is two checked-in SVGs (landscape, and portrait on a narrow screen) served from /static;
    the same content in words is under it and in the .md twin. The sketch keeps the page's rules: no "Joule 2.0", no
    dataflow, no relationship claimed, and "Joule reads SAP semantics" only as SAP's description, not verified."""
    art = _main(site.get(PATH).text)
    at = art.index('<figure class="hs-figure" id="cj-architecture">')
    fig = art[at:art.index("</figure>", at) + 9]
    assert f'<img src="/static/{SKETCHES[0]}"' in fig and f'srcset="/static/{SKETCHES[1]}"' in fig
    assert 'alt="The route, not yet tried end to end' in fig and "not verified by us" in fig
    assert "The sketch in words" in fig and "the gap" in _plain(fig)
    for name in SKETCHES:
        svg = (STATIC / name).read_text(encoding="utf-8")
        assert svg.lstrip().startswith("<svg") and "<script" not in svg and "href" not in svg, name
        assert svg.count("<svg") == 1 and "<image" not in svg, name                 # no embedded icon or logo
        words = _plain(svg).lower()
        for phrase in ("joule 2.0", "dataflow", "data flow", "partner", "certified", "endorsed", "maker"):
            assert phrase not in words, (name, phrase)
        assert "joule reads sap semantics" in words and "per sap · not verified by us" in words, name
        assert "not yet tried with krusgraph" in words, name
        assert "planned setup" not in words, name                                # no badge (the founder, 3 December)
        r = site.get(f"/static/{name}")
        assert r.status_code == 200 and r.headers["content-type"].startswith("image/svg+xml"), name
    md = site.get(PATH + ".md").text
    assert "figure:" not in md and "Krusgraph MCP server, the bridge" in md


REQUEST = ("cj-request.svg", "cj-request-portrait.svg")


def test_the_second_sketch_one_request_end_to_end(site):
    """The founder, 3 December 2026: a second sketch, what happens inside one request, end to end, under "Copilot Studio
    and the Krusgraph MCP server", with a caption, alt text and the six steps in words; same look as the route, no
    logo, no "planned setup", nothing the page does not say."""
    art = _main(site.get(PATH).text)
    at = art.index('<figure class="hs-figure" id="cj-request">')
    assert art.index('id="copilot-studio-and-the-krusgraph-mcp-server"') < at < art.index('id="krusgraph-and-microsoft-fabric"')
    fig = art[at:art.index("</figure>", at) + 9]
    assert f'<img src="/static/{REQUEST[0]}"' in fig and f'srcset="/static/{REQUEST[1]}"' in fig
    assert 'alt="One request, end to end.' in fig
    assert "One request, end to end: who signs in where, what Krusgraph does in Fabric, and how sure each step is." in _plain(fig)
    steps = re.findall(r"<li>(.*?)</li>", fig, re.S)
    assert len(steps) == 6 and steps[0].startswith("A user asks in SAP Joule or Microsoft 365 Copilot.")
    assert "Not confirmed for this route" in steps[1] and "not yet tried with Krusgraph" in steps[2]
    assert "own permissions" in steps[3] and "Only after the user has seen the dry run and said yes" in steps[4]
    assert "Nothing is deleted" in steps[4] and steps[5] == "The answer goes back the same way."
    for name in REQUEST:
        svg = (STATIC / name).read_text(encoding="utf-8")
        assert svg.lstrip().startswith("<svg") and svg.count("<svg") == 1, name
        assert "<script" not in svg and "href" not in svg and "<image" not in svg, name
        words = _plain(svg).lower()
        for phrase in ("planned setup", "joule 2.0", "dataflow", "data flow", "partner", "certified", "endorsed", "maker",
                       "nothing leaves fabric", "never reads rows", "safer", "hallucinat"):
            assert phrase not in words, (name, phrase)
        for phrase in ("not confirmed for this route", "not yet tried with krusgraph", "the user's own sign-in",
                       "nothing is deleted", "the answer goes back the same way", "not affiliated with microsoft or sap"):
            assert phrase in words, (name, phrase)
        r = site.get(f"/static/{name}")
        assert r.status_code == 200 and r.headers["content-type"].startswith("image/svg+xml"), name
    md = site.get(PATH + ".md").text
    assert "1. A user asks in SAP Joule or Microsoft 365 Copilot." in md and "6. The answer goes back the same way." in md


LAYERS = ("cj-layers.svg", "cj-layers-portrait.svg")
LAYER_ROWS = ("Your Microsoft Entra sign-in", "Copilot Studio's MCP connection", "Power Platform data policies",
              "Krusgraph acts as the user", "Fabric workspace roles and item permissions", "Consent for creating",
              "Dry run, then the user's yes", "Columns that look like personal data", "What the Krusgraph server keeps")


def test_sign_in_and_permissions_sketch_and_table(site):
    """The founder, 3 December 2026: "Who signs in and what each layer controls", its own section before Status, as a
    sketch in the route's look (landscape and portrait) with a table under it: layer, who controls it, what it decides,
    source. Every line comes from Learn, the trust pack or these docs; no security or certification claim."""
    art = _main(site.get(PATH).text)
    at = art.index('<figure class="hs-figure" id="cj-layers">')
    assert art.index('id="sign-in-and-permissions"') < at < art.index('id="status"')
    fig = art[at:art.index("</figure>", at) + 9]
    assert f'<img src="/static/{LAYERS[0]}"' in fig and f'srcset="/static/{LAYERS[1]}"' in fig
    assert 'alt="Who signs in, and what each layer controls, in nine layers' in fig
    assert pages.CJ_LAYERS_CAPTION in _plain(fig)
    assert len(re.findall(r"<li>", fig)) == 9
    table = art[art.index("<table", at):art.index("</table>", at)]
    assert art.index("</figure>", at) < art.index("<table", at) < art.index('id="status"')
    heads = [_plain(h) for h in re.findall(r"<th[^>]*>(.*?)</th>", table, re.S)]
    assert heads == ["Layer", "Who controls it", "What it decides", "Source"]
    rows = re.findall(r"<tr>(.*?)</tr>", table, re.S)[1:]
    assert [_plain(re.findall(r"<td[^>]*>(.*?)</td>", r, re.S)[0]) for r in rows] == list(LAYER_ROWS)
    for r in rows:
        cells = re.findall(r"<td[^>]*>(.*?)</td>", r, re.S)
        assert len(cells) == 4 and "href=" in cells[3], _plain(r)            # every line has a source
    text = _plain(table)
    assert "Conditional Access is not tested yet" in text                   # as the trust pack says
    assert "if a user wants to access a resource, then they must complete an action" in text
    assert "Delegated permissions only" in text and "no application permissions" in text
    assert "No table contents are stored." in text and "Sweden Central" in text
    assert f'href="{LEARN}entra/identity/conditional-access/overview"' in table
    low = (_plain(fig) + " " + text).lower()
    for phrase in ("secure by design", "nothing leaves fabric", "never reads rows", "certif", "compliant", "iso 27001",
                   "soc 2", "guarantee", "fully secure"):
        assert phrase not in low, phrase
    assert not re.search(r"\bsafer\b", low)
    for name in LAYERS:
        svg = (STATIC / name).read_text(encoding="utf-8")
        assert svg.lstrip().startswith("<svg") and svg.count("<svg") == 1, name
        assert "<script" not in svg and "href" not in svg and "<image" not in svg, name
        words = _plain(svg).lower()
        for phrase in ("planned setup", "partner", "certified", "endorsed", "maker", "nothing leaves fabric",
                       "never reads rows", "safer", "secure by design", "hallucinat"):
            assert phrase not in words, (name, phrase)
        r = site.get(f"/static/{name}")
        assert r.status_code == 200 and r.headers["content-type"].startswith("image/svg+xml"), name
    md = site.get(PATH + ".md").text
    assert "1. Your Microsoft Entra sign-in" in md and "| Layer | Who controls it | What it decides | Source |" in md


def test_microsoft_is_the_source_and_every_link_is_microsoft_s_or_our_own(site):
    art = _main(site.get(PATH).text)
    links = re.findall(r'href="([^"#]+)', art)
    learn = {x.removeprefix(LEARN) for x in links if x.startswith(LEARN)}
    assert learn >= {"microsoft-copilot-studio/mcp-add-existing-server-to-agent",
                     "microsoft-copilot-studio/agent-extend-action-mcp",
                     "microsoft-copilot-studio/mcp-troubleshooting",
                     "microsoft-copilot-studio/add-agent-agent-to-agent",
                     "azure/sap/microsoft-ai/joule/joule-copilot-overview"}
    others = [x for x in links if x.startswith("http") and not x.startswith(LEARN) and x != TECHWIESE]
    assert others == [], others                                                    # no SAP page: none was read
    assert TECHWIESE in links
    for x in links:
        if x.startswith("/"):
            assert site.get(x).status_code == 200, x


def test_the_learn_quotes_are_the_ones_read(site):
    text = _body(site)
    for quote in ("SAP Joule and Microsoft Copilot provide a bidirectional integration.",
                  "doesn't extend to custom-built agents (for example, agents built in Copilot Studio)",
                  "Custom skills or agents built in Copilot Studio aren't routed through this integration.",
                  "You can connect your custom agent to another agent that supports the A2A protocol.",
                  "If you already set up a Model Context Protocol (MCP) server, you can connect the MCP server to your agent.",
                  "Copilot Studio supports the Streamable transport type.",
                  "OAuth 2.0 lets individual users authenticate with the server and grant permissions to your application "
                  "(agent) without sharing their credentials.",
                  "Copilot Studio currently supports MCP tools and resources.",
                  "You must turn on generative orchestration to use MCP.",
                  "Tools with reference type inputs in the schema are filtered from the list of available tools for MCP server.",
                  "is truncated when a type in a tool definition is an array of multiple types instead of a single type.",
                  "Tools with enum type inputs in the schema are interpreted as string instead of enum.",
                  "A large MCP tool result is shortened or causes a token-limit error because it exceeds the model's "
                  "context window.",
                  "derzeit mit ausgewählten Kunden getestet"):
        assert f"{quote}" in text, quote


def test_planned_setup_is_not_a_label(site):
    """The founder, 3 December 2026: no "planned setup" heading, label or badge; the status says "Not yet tried end to
    end" in plain words instead."""
    page = site.get(PATH).text
    assert "planned setup" not in _main(page).lower() and "planned setup" not in _md_section().lower()
    assert _body(site).count("Not yet tried end to end.") == 2


def test_the_status_lines(site):
    text = _body(site)
    status = text[text.rindex("Status"):text.index(DISCLOSURE)]
    assert status.startswith("Status Tested: the Krusgraph MCP server, end to end with Claude")
    for line in (NOT_TRIED, "A test with Copilot Studio is planned. When it has run, this page will say what it showed.",
                 NO_JOULE_ROUTE):
        assert line in status, line
    # no date promised for the test
    assert not re.search(r"\b(19|20)\d\d\b|january|february|march|april|may|june|july|august|september|october|"
                         r"november|december|\bq[1-4]\b|next week|next month|soon", status.lower())
    # the known issues are things the test will check, not results
    assert "Learn lists known issues that could affect Krusgraph's tools. The test will check each of them:" in text
    assert text.count("The test checks that") == 4
    # the page and the code say the same thing about Copilot Studio
    assert "Copilot Studio" in concepts.WHERE_NOT_IN_CODE["clients_not_tried"]


def test_the_disclosure_and_the_trademarks(site):
    text = _body(site)
    assert DISCLOSURE in text
    assert "trademarks of the Microsoft group of companies" in text
    assert "SAP and Joule are trademarks or registered trademarks of SAP SE in Germany and other countries." in text


def test_the_wording_rules(site):
    text = _body(site)
    low = text.lower()
    assert "endorsed" not in low.replace(DISCLOSURE.lower(), "")
    for phrase in ("joule 2.0", "dataflow", "data flow", "nothing leaves fabric", "never reads rows", "hallucinat",
                   "partner", "certified", "price", "pricing", "cost", "free", "better than", "unlike",
                   "generally available", "faster", "speed", "in minutes", "quick", "accelerat", "seamless", "maker",
                   "recommended by", "official"):
        assert phrase not in low, phrase
    assert not re.search(r"\bsafer\b", low)
    assert not re.search(r"\b(chf|eur|usd|sek)\b|[€$£]", low)
    # outcome level: no code, so no tool, table or column names
    assert "<code>" not in _main(site.get(PATH).text).split('<nav class="docs-pager"')[0]


def test_no_customer_or_person_is_named():
    page = _md_section()
    for name in ("Nords", "Galenica", _r("Thfgni"), _r("Xehfr"), "Erik", "Niels", "Josef", "K-10", "contact", "customer asked",
                 "asked for"):
        assert name not in page, name
