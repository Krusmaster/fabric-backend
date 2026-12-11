"""2026-12-10, round CS2: "Krusgraph in Copilot Studio" (/docs/get-started/krusgraph-in-copilot-studio), the guide the
founder asked for on 10 December 2026 ("skriv guiden för att lägga till krusgraph i copilot studio"), and Copilot Studio
as a client in the connect guide at /mcp/connect and in INSTALL.md.

The steps follow Microsoft Learn (read 10 December 2026; each page is cited with its ms.date) and have not been tried
end to end, so the page says so plainly, shows no picture of Copilot Studio, and makes no claim of a relationship with
Microsoft. What the repository can check is checked here: the address the guide gives is the deployment's connect
address; the OAuth server lets a client register itself with an https redirect address on another host (as a Power
Platform connector would) and refuses a client that wants a secret (the open question for the live test); and the
tools' input schemas avoid the shapes Learn's known issues name (reference types, a type that is a list of types)."""
from __future__ import annotations

import json
import re
from html import unescape
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from fabric_backend import connect_guide as g
from fabric_backend import discovery, pages, server
from test_client_registration import client, env, keys  # noqa: F401  (Entra faked, a memory store)

ROOT = Path(__file__).resolve().parents[1]
PATH = "/docs/get-started/krusgraph-in-copilot-studio"
TITLE = "Krusgraph in Copilot Studio"
LEARN = "https://learn.microsoft.com/en-us/microsoft-copilot-studio/"
SOURCES = {   # the Learn pages the guide rests on, with the ms.date each gave on 10 December 2026
    "mcp-add-existing-server-to-agent": "18 November 2026",
    "agent-extend-action-mcp": "19 November 2026",
    "mcp-add-components-to-agent": "30 October 2026",
    "mcp-troubleshooting": "12 November 2026",
    "configure-enduser-authentication": "14 October 2026",
    "publication-add-bot-to-microsoft-teams": "19 November 2026",
    "requirements-licensing-subscriptions": "27 October 2026",
}
BROWSER = {"Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}


@pytest.fixture
def site(monkeypatch):
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    with TestClient(server.build_app()) as c:
        yield c


def _main(page: str) -> str:
    """The page's own text: the article without the breadcrumb, the child list and the pager."""
    art = page[page.index('<article class="prose docs">'):page.index("</article>")]
    return re.sub(r'<nav class="(crumbs|docs-pager|docs-children)".*?</nav>', "", art, flags=re.S)


def _plain(html: str) -> str:
    text = re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", html))).strip()
    return re.sub(r" ([,.;:)])", r"\1", text)


def _md_section() -> str:
    md = (ROOT / "fabric_backend" / "page_templates" / "DOCS.md").read_text(encoding="utf-8")
    start = md.index(f"### {TITLE}\n")
    return md[start:md.index("\n### ", start + 1)]


def test_the_page_is_served_in_get_started_with_a_markdown_twin(site):
    r = site.get(PATH)
    assert r.status_code == 200 and f"<title>{TITLE} — Krusgraph docs</title>" in r.text
    assert PATH in discovery.sitemap_paths()
    assert f'href="{PATH}"' in r.text.split("<article")[0]                                  # in the docs menu
    assert f'href="{PATH}"' in site.get("/docs/get-started/connect").text                   # linked from Connect
    assert f'href="{PATH}"' in site.get("/docs/get-started/copilot-studio-joule-and-krusgraph").text
    md = site.get(PATH + ".md")
    assert md.status_code == 200 and f"# {TITLE}" in md.text
    gs = [x["title"] for x in pages.docs_pages() if x["group"] == "Get started" and x["depth"] == 2]
    assert gs.index("Connect") < gs.index(TITLE) < gs.index("Copilot Studio, Joule and Krusgraph")


def test_it_says_plainly_that_it_is_not_tried_and_follows_learn(site):
    text = _plain(_main(site.get(PATH).text))
    head = text[:text.index("Before you start")]
    assert "Not yet tried end to end." in head
    assert "follow Microsoft's documentation on Microsoft Learn, read on 10 December 2026" in head
    assert "We have not yet tried them end to end with Copilot Studio" in head
    assert "no pictures of Copilot Studio" in head
    assert "<img" not in _main(site.get(PATH).text)                                         # no invented screenshots
    assert "its own Fabric permissions" in head or "own Fabric permissions" in head
    assert text.rstrip().endswith("trademarks of the Microsoft group of companies.")
    assert "independent and not affiliated with, endorsed by or sponsored by Microsoft" in text


def test_the_sections_in_order(site):
    art = _main(site.get(PATH).text)
    heads = [_plain(h) for h in re.findall(r'<h2 id="[^"]+">(.*?)</h2>', art)]
    assert heads == ["Before you start", "1. Add Krusgraph as an MCP server", "2. Sign in with Microsoft",
                     "3. Check it works: Start Krusgraph", "4. Publish to Teams and Microsoft 365 Copilot",
                     "Troubleshooting", "What Krusgraph does with your sign-in", "Sources"]


def test_the_steps_name_the_connect_address_oauth_and_dynamic_discovery(env):  # noqa: F811
    with client(env=env) as c:                                                             # client registration on
        art = _main(c.get(PATH, headers=BROWSER).text)
        connect = pages._vars()["CONNECT_URL"]
    text = _plain(art)
    assert connect in text and connect.endswith("/mcp/connect") and "at most 90 days" in text
    for words in ("Tools", "Add a tool", "New tool", "Model Context Protocol", "OAuth 2.0", "Dynamic discovery",
                  "Create a new connection", "Add to agent", "User authentication", "Agent author authentication",
                  "Start Krusgraph", "start Krusgraph with the sample", "Channels",
                  "Microsoft 365 and Microsoft Teams", "Make agent available in Microsoft Copilot", "Availability options"):
        assert words in text, words
    assert "generative orchestration" in text and "you can't publish the agent" in text      # the trial's limit, quoted
    assert "Manual asks for a client secret, which Krusgraph does not issue" in text
    assert 'href="/start#it-admin"' in art and 'href="/docs/get-started/first-time-errors"' in art


def test_every_learn_source_is_cited_with_its_date():
    md = _md_section()
    sources = md[md.index("#### Sources"):]
    for page, date in SOURCES.items():
        assert f"({LEARN}{page})" in md, page
        assert re.search(rf"\({re.escape(LEARN + page)}\) \({date}\)", sources), page
    # every Learn link on the page is one of these pages, so nothing is cited that was not read
    cited = set(re.findall(rf"\({re.escape(LEARN)}([\w-]+)\)", md))
    assert cited == set(SOURCES)


def test_no_claim_the_rules_ban():
    md = _md_section()
    low = re.sub(r"\(https?://[^)]+\)", "", md).lower()
    for phrase in ("integrated with", "together with", "partner", "certified", "validated by microsoft", "the only",
                   "everything you need", "generally available", "faster", "saves", "cost", "minutes to", "seconds to",
                   "makers", "endorsed by microsoft."):
        assert phrase not in low, phrase
    assert "not affiliated with, endorsed by or sponsored by microsoft" in low


def test_with_registration_off_the_page_says_copilot_studio_cannot_sign_in(monkeypatch):
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    monkeypatch.delenv("KRUSGRAPH_CLIENT_REGISTRATION", raising=False)
    with TestClient(server.build_app()) as c:
        text = _plain(_main(c.get(PATH).text))
    if not pages._registration_on():
        assert "This server has no client registration switched on, so Copilot Studio cannot sign in to it." in text


# ------------------------------------------------------------------ the connect guide and INSTALL.md -------------------

def test_the_connect_guide_has_a_copilot_studio_panel_that_says_not_tried(env):  # noqa: F811
    c = client(env=env)
    r = c.get("/mcp/connect", headers=BROWSER)
    assert r.status_code == 200
    text = r.text
    keys_ = [x.key for x in g.CLIENTS]
    assert keys_.index("copilot-studio") == keys_.index("other") - 1                       # before "Other MCP clients"
    panel = re.search(r'role="tabpanel" id="copilot-studio".*?</ol></div>', text, re.S).group(0)
    plain = _plain(panel)
    assert "Not tried with Copilot Studio yet: these steps follow Microsoft Learn." in plain
    for words in ("Tools → Add a tool → New tool → Model Context Protocol", "OAuth 2.0", "Dynamic discovery",
                  "Create a new connection", "Add to agent", "User authentication", "Start Krusgraph", "no API key"):
        assert words in plain, words
    assert f'href="{PATH}"' in panel and "chip-exp" not in panel                          # no status row, no chip
    assert c.get(PATH, headers=BROWSER).status_code == 200


def test_install_md_has_a_copilot_studio_section_that_says_not_tried():
    md = (ROOT / "INSTALL.md").read_text(encoding="utf-8")
    assert md == g.install_md()
    sec = md[md.index("## Microsoft Copilot Studio"):md.index("## Any other agent")]
    assert "not tried end to end yet: the steps follow Microsoft Learn" in sec
    assert f"Server URL `{g.HOSTED_CONNECT_URL}`" in sec and "Dynamic discovery" in sec
    assert "https://krusgraph.com" + PATH in sec


# ------------------------------------------------------------------ what Copilot Studio's sign-in meets -------------------

def test_a_client_can_register_with_an_https_address_on_another_host_and_not_with_a_secret(env):  # noqa: F811
    """Learn says Dynamic discovery registers the agent's client itself; a Power Platform connector's callback is on a
    Microsoft host (the address is not documented for MCP; the one below is the form Power Platform's connector docs
    show). Krusgraph accepts such a public client and refuses one that asks for a secret: whether Copilot Studio
    registers without a secret is what the live test has to show (open item in the CS2 report)."""
    cb = "https://global.consent.azure-apim.net/redirect/example-connector-0123456789abcdef"
    with client(env=env) as c:
        meta = c.get("/.well-known/oauth-authorization-server/oauth").json()
        assert meta["registration_endpoint"].endswith("/oauth/register")
        assert meta["token_endpoint_auth_methods_supported"] == ["none"] and meta["code_challenge_methods_supported"] == ["S256"]
        r = c.post("/oauth/register", json={"client_name": "Copilot Studio test", "redirect_uris": [cb]})
        assert r.status_code == 201 and "client_secret" not in r.json(), r.text
        page = c.get("/oauth/authorize", params={
            "response_type": "code", "client_id": r.json()["client_id"], "redirect_uri": cb, "state": "s",
            "code_challenge": "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM", "code_challenge_method": "S256"})
        assert page.status_code == 200 and "Its name is not verified" in page.text
        assert "<strong>global.consent.azure-apim.net</strong>" in page.text                 # the host is shown in bold
        secret = c.post("/oauth/register", json={"client_name": "Copilot Studio test", "redirect_uris": [cb],
                                                 "token_endpoint_auth_method": "client_secret_post"})
        assert secret.status_code == 400 and secret.json()["error"] == "invalid_client_metadata"


def test_the_tool_schemas_avoid_the_shapes_learn_lists_as_known_issues():
    """Learn's MCP troubleshooting (12 November 2026): tools with reference-type inputs are filtered out, and an input
    schema is truncated when a type is a list of several types. The page says Krusgraph's tools use neither."""
    listing = json.loads((ROOT / "tests" / "golden" / "hosted_listing.json").read_text(encoding="utf-8"))
    found = {"ref": [], "type_list": [], "enum": [], "exclusive_minimum": []}

    def walk(name, o):
        if isinstance(o, dict):
            for k, v in o.items():
                if k == "$ref":
                    found["ref"].append(name)
                elif k == "type" and isinstance(v, list):
                    found["type_list"].append(name)
                elif k == "enum":
                    found["enum"].append(name)
                elif k == "exclusiveMinimum" and not isinstance(v, bool):
                    found["exclusive_minimum"].append(name)
                walk(name, v)
        elif isinstance(o, list):
            for x in o:
                walk(name, x)

    for tool in listing["tools"]:
        walk(tool["name"], tool.get("input_schema") or tool.get("inputSchema") or {})
    assert not found["ref"] and not found["type_list"] and not found["exclusive_minimum"], found
    assert sorted(set(found["enum"])) == ["lineage"]                                        # the page names this one
    assert "one input of `lineage` is a fixed list of values" in re.sub(r"\s+", " ", _md_section())
