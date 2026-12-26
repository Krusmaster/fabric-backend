"""DOCS3 (4 December 2026): the Glossary, Known limitations, Stop using Krusgraph and What's new pages, and the MCP
client table under Troubleshooting. Every internal link on them answers 200 (and lands on an id that exists), the
numbers on Known limitations are the code's, and the pages are in the menu, the sitemap and llms.txt."""
import html as _html
import re

import pytest
from starlette.testclient import TestClient

from fabric_backend import budget, limits, pages, server

NEW = ["/docs/reference/glossary", "/docs/reference/known-limitations", "/docs/reference/what-s-new",
       "/docs/hosting-and-permissions/stop-using-krusgraph"]
LINKED = NEW + ["/docs/troubleshooting", "/docs/why/business-first"]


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


@pytest.mark.parametrize("registration", ["", "1"])
@pytest.mark.parametrize("path", LINKED)
def test_every_internal_link_on_the_new_pages_answers(client, monkeypatch, path, registration):
    monkeypatch.setenv("KRUSGRAPH_CLIENT_REGISTRATION", registration)
    r = client.get(path)
    assert r.status_code == 200, path
    hrefs = set(re.findall(r'href="(/[^"]*)"', _article(r.text)))
    assert hrefs, path
    for href in sorted(hrefs):
        target, _, frag = _html.unescape(href).partition("#")
        page = client.get(target or path)
        assert page.status_code == 200, (path, href)
        if frag:
            assert f'id="{frag}"' in page.text, (path, href)


def test_the_new_pages_are_in_the_menu_sitemap_and_llms_txt(client):
    menu = client.get("/docs").text
    locs = re.findall(r"<loc>([^<]+)</loc>", client.get("/sitemap.xml").text)
    llms = client.get("/llms.txt").text
    for path in NEW:
        assert f'href="{path}"' in menu, path
        assert "https://krusgraph.test" + path in locs, path
        assert f"(https://krusgraph.test{path})" in llms, path
        md = client.get(path + ".md")
        assert md.status_code == 200 and "{{" not in md.text, path
    full = client.get("/llms-full.txt").text
    assert "### Glossary" in full and "### Known limitations" in full and "### Stop using Krusgraph" in full


def test_the_glossary_explains_each_term_with_a_link(client):
    art = _article(client.get("/docs/reference/glossary").text)
    items = re.findall(r"<li><strong>(.*?)</strong>(.*?)</li>", art, re.S)
    terms = [_plain(t).rstrip(":") for t, _ in items]
    assert 35 <= len(terms) <= 55, terms                            # GLOSS1 added Krusgraph's own words (30 terms before, 39 after, 47 after its second pass)
    for want in ("OneLake", "Lakehouse", "Warehouse", "SQL analytics endpoint", "Key (primary key)", "Join", "Doubled total",
                 "Semantic model", "Direct Lake", "Ontology (Fabric IQ)", "Data agent", "API for GraphQL", "Notebook", "Pipeline",
                 "Silver and gold", "Dry run", "Plan", "Review file", "MCP (Model Context Protocol)", "MCP client", "Workload",
                 "Capacity", "Workspace", "Consent", "Delegated permissions", "Source", "SAP pack", "Ambiguous column", "Decisions",
                 "Fan-out", "Bridge table", "Drift", "Switch (operator setting)"):
        assert want in terms, want
    for term, body in items:
        assert 'href="/' in body, term                                 # each term links the page that says more
    first = client.get("/docs/why/business-first").text                 # the Business first page's first paragraph
    p = re.search(r"<p>(.*?)</p>", _article(first)[_article(first).index("</h1>"):], re.S).group(1)
    assert 'href="/docs/reference/glossary"' in p


def test_known_limitations_states_the_numbers_of_the_code(client):
    text = _plain(_article(client.get("/docs/reference/known-limitations").text))
    nums = pages._counting_limits()
    assert f"up to {nums['VALIDATE_MAX_ITEMS']} keys and links per call by default" in text
    assert f"first {nums['R5_SAMPLE']} distinct values" in text and f"at most {nums['R5_MAX_QUERIES']} counting queries" in text
    assert f"{int(budget.CALL_SECONDS)} seconds per reading call" in text
    assert limits.DEFAULT_USER == "30/minute,600/hour" and limits.DEFAULT_ORG == "120/minute,3000/hour"
    assert "30 tool calls a minute and 600 an hour per person, and 120 a minute and 3000 an hour per organisation" in text
    assert server.MAX_RESULT_CHARS == 60000 and "under 60 000 characters" in text
    for phrase in ("Sweden Central", "Krusgraph.Modeler is registered", "no row-level security", "The data agent is experimental",
                   "Nothing is deleted", "SAP order-to-cash only", "Copilot Studio has not been tried", "Warehouses and Fabric SQL databases are experimental"):
        assert phrase in text, phrase
    assert "{{" not in text


def test_stop_using_cites_microsoft_learn_and_says_what_is_kept(client):
    art = _article(client.get("/docs/hosting-and-permissions/stop-using-krusgraph").text)
    for url in ("https://learn.microsoft.com/en-us/entra/identity/enterprise-apps/manage-application-permissions",
                "https://learn.microsoft.com/en-us/entra/identity/enterprise-apps/delete-application-portal",
                "https://learn.microsoft.com/en-us/fabric/workload-development-kit/more-workloads-add"):
        assert f'href="{url}"' in art, url
    text = _plain(art)
    assert text.count("read 4 December 2026") >= 3
    for phrase in ("Customize → Connectors → Yours", "ordinary Fabric items", "your own repository", "Table contents: none",
                   "within one month", "Delete from Fabric"):
        assert phrase in text, phrase


def test_whats_new_has_three_months_of_four_to_eight_points(client):
    art = _article(client.get("/docs/reference/what-s-new").text)
    heads = re.findall(r'<h2 id="[^"]+">(.*?)</h2>', art)
    assert heads == ["December 2026", "November 2026", "October 2026"]
    for i, h in enumerate(heads):
        part = art[art.index(f">{h}</h2>"):]
        part = part[:part.index("<h2", 1)] if i < len(heads) - 1 else part
        n = part.count("<li>")
        assert 4 <= n <= 8, (h, n)
    assert 'href="https://github.com/Krusmaster/fabric-backend/blob/main/CHANGELOG.md"' in art


@pytest.mark.parametrize("registration", ["", "1"])
def test_troubleshooting_has_a_table_for_mcp_clients(client, monkeypatch, registration):
    monkeypatch.setenv("KRUSGRAPH_CLIENT_REGISTRATION", registration)
    art = _article(client.get("/docs/troubleshooting").text)
    assert art.count("<table") == 2
    text = _plain(art)
    for kind in ("sign_in", "consent", "no_access", "capacity", "schema_not_found", "timeout with started", "rate_limited",
                 "retry_after", "check"):
        assert kind in text, kind
    assert ("Automatic client registration isn't supported" in text) is bool(registration)


def test_the_new_text_avoids_the_banned_words(client):
    for path in NEW + ["/docs/troubleshooting"]:
        low = _plain(_article(client.get(path).text)).lower()
        for banned in ("partner", "certified", "endorsed", "proven", "generally available", "faster", "saves", "cost",
                       "safer", "integrated with", "together with", "nothing leaves fabric", "never reads rows", "every tool",
                       "nothing stored", "stays in your tenant", "chatgpt"):
            assert banned not in low, (path, banned)
