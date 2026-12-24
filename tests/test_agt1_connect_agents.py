"""2026-12-21, round AGT1: "Connect an AI tool" (/docs/connect), one docs page per AI tool that can add Krusgraph as a
remote MCP server with OAuth: ChatGPT and Codex, Cursor, GitHub Copilot in VS Code, Grok, Le Chat, Qwen Code and Lovable
(Claude and Copilot Studio keep their pages in Get started, and the overview links them).

The steps on each page follow that tool's own documentation, read on 21 December 2026 and cited on the page. What the
repository can check is checked here: the pages are served, in the menu and the sitemap, with a Markdown twin; every
link inside them resolves; the address they give is the deployment's connect address; they carry no vendor images, no
prices and none of the claims CONTRIBUTING.md rules out; and the OAuth layer accepts the redirect addresses these
tools document (round OAUTH2: it leaves out the custom-scheme one Cursor registers beside them, and refuses a
registration with only that one, which is why the Cursor page keeps its second route). Nothing here touches the network."""
from __future__ import annotations

import re
from html import unescape

import pytest

from fabric_backend import discovery, pages
from fabric_backend import registration as reg
from test_client_registration import BASE, KEY, client, env, keys  # noqa: F401  (Entra faked, a memory store)

OVERVIEW = "/docs/connect"
TOOLS = {   # path -> (title, the name the page is about, a phrase from its steps)
    "/docs/connect/chatgpt": ("Connect Krusgraph to ChatGPT and Codex", "ChatGPT", "Add custom MCP server"),
    "/docs/connect/cursor": ("Connect Krusgraph to Cursor", "Cursor", "mcp.json"),
    "/docs/connect/github-copilot": ("Connect Krusgraph to GitHub Copilot", "GitHub Copilot", "Copilot Global"),
    "/docs/connect/grok": ("Connect Krusgraph to Grok", "Grok", "grok.com/connectors"),
    "/docs/connect/le-chat": ("Connect Krusgraph to Le Chat", "Le Chat", "Custom MCP Connector"),
    "/docs/connect/qwen-code": ("Connect Krusgraph to Qwen Code", "Qwen Code", "qwen mcp add --transport http"),
    "/docs/connect/lovable": ("Connect Krusgraph to Lovable", "Lovable", "Add & authorize"),
}
LINKED_ELSEWHERE = ("/docs/get-started/connect", "/docs/get-started/krusgraph-in-copilot-studio")
BANNED = ("partner", "official", "certified", "endorsed by microsoft", "integrated with", "seamless", "one-click",
          "one click", "faster", "speed", "saves", "saving", "proven", "untested", "not tested", "not yet tried",
          "in development", "experimental", "price", "pricing", "€", "$", "sek", "cost")


@pytest.fixture
def site(env):  # noqa: F811
    with client(env=env) as c:
        yield c


def _article(page: str) -> str:
    art = page[page.index('<article class="prose docs">'):page.index("</article>")]
    return re.sub(r'<nav class="(crumbs|docs-pager|docs-children)".*?</nav>', "", art, flags=re.S)


def _plain(h: str) -> str:
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", h))).strip()


def test_the_group_sits_after_get_started_with_one_page_per_tool(site):
    assert pages.DOCS_GROUPS.index("Connect an AI tool") == pages.DOCS_GROUPS.index("Get started") + 1
    ps = [x for x in pages.docs_pages() if x["group"] == "Connect an AI tool"]
    assert [x["path"] for x in ps] == [OVERVIEW, *TOOLS]
    assert [x["title"] for x in ps[1:]] == [t for t, _, _ in TOOLS.values()]


def test_without_client_registration_only_the_overview_shows_and_names_no_tool_or_address(env, monkeypatch):  # noqa: F811
    monkeypatch.delenv("KRUSGRAPH_CLIENT_REGISTRATION", raising=False)
    ps = [x for x in pages.docs_pages() if x["group"] == "Connect an AI tool"]
    assert [x["path"] for x in ps] == [OVERVIEW]
    md = ps[0]["md"]
    assert "/mcp/connect" not in md and "Cursor" not in md and "cannot sign in" in md


def test_every_page_is_served_in_the_menu_and_the_sitemap_with_a_markdown_twin(site):
    sitemap = discovery.sitemap_paths()
    for path in (OVERVIEW, *TOOLS):
        r = site.get(path)
        assert r.status_code == 200, path
        assert f'href="{path}"' in r.text.split('<article')[0], path                 # in the docs menu
        assert path in sitemap, path
        md = site.get(path + ".md")
        assert md.status_code == 200 and md.text.lstrip().startswith("# "), path


def test_the_overview_lists_every_tool_and_the_pages_kept_elsewhere(site):
    art = _article(site.get(OVERVIEW).text)
    for path in (*TOOLS, *LINKED_ELSEWHERE, "/docs/get-started/other-mcp-clients"):
        assert f'href="{path}"' in art, path
    assert "not affiliated with" in _plain(art)


def test_each_tool_page_gives_the_connect_address_its_steps_its_sources_and_the_independence_line(site):
    connect = BASE + reg.CONNECT_PATH
    for path, (title, name, step) in TOOLS.items():
        page = site.get(path).text
        assert f"<title>{title} — Krusgraph docs</title>" in page, path
        art = _article(page)
        text = _plain(art)
        assert connect in text, path                                                   # the deployment's address
        assert step in text and name in text, path
        assert "start Krusgraph" in text, path                                         # the first thing to type
        assert "approval page" in text and "Microsoft" in text, path                   # the sign-in, in words
        assert "Read on 21 December 2026" in text, path                               # sources with the date read
        assert re.search(r'href="https://[^"]+"', art), path                            # at least one source link
        assert f"is independent of {name}" in text and "trademark" in text, path


def test_no_prices_and_no_ruled_out_claims(site):
    for path in (OVERVIEW, *TOOLS):
        art = _article(site.get(path).text)
        low = _plain(art).lower()
        for word in BANNED:
            assert word not in low, (path, word)


def test_every_link_on_the_pages_resolves(site):
    for path in (OVERVIEW, *TOOLS):
        art = _article(site.get(path).text)
        for href in sorted(set(re.findall(r'href="(/[^"#]*)', art))):
            assert site.get(href).status_code == 200, (path, href)


@pytest.mark.parametrize("uri", [
    "http://localhost:7777/oauth/callback",                     # Qwen Code's default (its documentation)
    "http://localhost:8787/callback",                           # Cursor's desktop callback (its documentation)
    "https://www.cursor.com/agents/mcp/oauth/callback",         # Cursor's web callback (its documentation)
    "https://chatgpt.com/connector_platform_oauth_redirect",    # ChatGPT's stable callback (OpenAI's Authentication page)
    "http://127.0.0.1:1455/callback",                           # a loopback callback with a port, as Codex uses
])
def test_the_registration_accepts_the_redirect_addresses_these_tools_document(uri):
    status, out = reg.register({"client_name": "A tool", "redirect_uris": [uri], "token_endpoint_auth_method": "none"},
                               reg.Keys(lambda: KEY))
    assert status == 201 and out["redirect_uris"] == [uri], out


def test_a_custom_scheme_redirect_is_left_out_and_the_cursor_page_keeps_its_second_route(site):
    """Round OAUTH2 (22 December 2026): the cursor:// address is left out of the registration and the loopback one is
    kept; a registration with only cursor:// is still refused, which is why the Cursor page keeps the client-id route."""
    status, out = reg.register({"client_name": "Cursor", "redirect_uris": ["cursor://anysphere.cursor-mcp/oauth/callback",
                                                                           "http://localhost:8787/callback"]},
                               reg.Keys(lambda: KEY))
    assert status == 201 and out["redirect_uris"] == ["http://localhost:8787/callback"]
    status, out = reg.register({"client_name": "Cursor", "redirect_uris": ["cursor://anysphere.cursor-mcp/oauth/callback"]},
                               reg.Keys(lambda: KEY))
    assert status == 400 and out["error"] == "invalid_redirect_uri"
    text = _plain(_article(site.get("/docs/connect/cursor").text))
    assert "cursor://" in text and "http://localhost:8787/callback" in text and "CLIENT_ID" in text


def test_a_client_that_wants_a_secret_is_refused():
    """The pages say there is no client ID or secret to enter: Krusgraph registers public clients only."""
    status, out = reg.register({"client_name": "A tool", "redirect_uris": ["https://tool.example/cb"],
                                "token_endpoint_auth_method": "client_secret_post"}, reg.Keys(lambda: KEY))
    assert status == 400 and out["error"] == "invalid_client_metadata"


LOGOS = {"/docs/connect/cursor": "cursor.svg", "/docs/connect/github-copilot": "githubcopilot.svg",
         "/docs/connect/le-chat": "mistralai.svg", "/docs/connect/qwen-code": "qwen.svg"}


def test_a_tool_logo_sits_beside_its_page_heading_only(site):
    """The founder's decision of 21 December 2026: the logo small and nominative beside the heading, nowhere else."""
    assert pages.TOOL_LOGOS.keys() == LOGOS.keys()
    for path in (OVERVIEW, *TOOLS):
        page = site.get(path).text
        imgs = re.findall(r'<img [^>]*src="(/static/tool-logos/[^"]+)"', page)
        if path in LOGOS:
            assert imgs == ["/static/tool-logos/" + LOGOS[path]], path
            h1 = re.search(r"<h1 [^>]*>(.*?)</h1>", page, re.S).group(1)
            assert "tool-logos" in h1 and h1.endswith(TOOLS[path][0]), path         # beside "Connect Krusgraph to <tool>"
            assert "tool-logos" not in page.split("<article")[0], path               # not in the header or the menu
        else:
            assert not imgs and "<img" not in _article(page), path                    # no Simple Icons file: text only
    for path in ("/", "/docs", "/choose", "/start", "/docs/get-started/connect"):
        assert "tool-logos" not in site.get(path).text, path


def test_the_logo_files_are_served_and_listed_with_their_source():
    from pathlib import Path
    folder = Path(pages.__file__).parent / "static" / "tool-logos"
    listed = (folder / "LOGOS.md").read_text(encoding="utf-8")
    assert "simple-icons" in listed.lower() or "Simple Icons" in listed
    for file in LOGOS.values():
        svg = (folder / file).read_text(encoding="utf-8")
        assert svg.startswith('<svg fill="#') and "<script" not in svg and "href" not in svg, file
        assert f"`{file}`" in listed and "16.41.0" in listed, file
    assert sorted(p.name for p in folder.glob("*.svg")) == sorted(LOGOS.values())


def test_the_logo_files_answer_as_svg(site):
    for file in LOGOS.values():
        r = site.get("/static/tool-logos/" + file)
        assert r.status_code == 200 and r.headers["content-type"].startswith("image/svg+xml"), file
