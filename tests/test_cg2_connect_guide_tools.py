"""2026-12-22, round CG2: the connect guide at /mcp/connect (and the Cursor and VS Code panels on /start) link the
per-tool docs pages of round AGT1 (/docs/connect/<tool>), read from the docs' own list (pages.connect_tool_pages()).

With client registration on, every tool page of /docs/connect has a link from /mcp/connect that resolves, and the
page names the companies' independence and trademarks once it links them. With registration off, the docs serve no
tool page and neither the guide nor /start links one. /mcp/connect stays text only: no logo image. Nothing here
touches the network (Entra is faked and the store is in memory, as in the CG1 tests)."""
from __future__ import annotations

import html
import re

from fabric_backend import connect_guide as g
from fabric_backend import pages
from test_client_registration import client, env, keys  # noqa: F401  (Entra faked, a memory store)

BROWSER = {"Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}
OVERVIEW = "/docs/connect"


def _main(text: str) -> str:
    return text.split('<main id="main"', 1)[1].split("</main>", 1)[0]


def _hrefs(text: str) -> set[str]:
    return {html.unescape(h) for h in re.findall(r'href="([^"]+)"', text)}


def _tool_paths() -> list[str]:
    """The per-tool pages as the docs menu of /docs/connect lists them (not from connect_guide, so the test is not
    circular): the docs pages of the group "Connect an AI tool" under the overview."""
    return [x["path"] for x in pages.docs_pages() if x["group"] == "Connect an AI tool" and x["depth"] == 2]


def test_the_list_is_the_docs_own(env):  # noqa: F811
    client(env=env)                                                   # registration on
    tools = _tool_paths()
    assert len(tools) >= 7 and all(p.startswith(OVERVIEW + "/") for p in tools)
    assert [p for p, _ in pages.connect_tool_pages()] == tools
    assert set(g.DOCS_PAGE.values()) <= set(tools)                    # every panel's page is one the docs serve


def test_with_registration_on_every_tool_page_is_linked_from_the_guide_and_resolves(env):  # noqa: F811
    c = client(env=env)
    r = c.get("/mcp/connect", headers=BROWSER)
    assert r.status_code == 200
    main = _main(r.text)
    hrefs = _hrefs(main)
    tools = _tool_paths()
    assert tools
    for path in [*tools, OVERVIEW]:
        assert path in hrefs, path
        got = c.get(path, headers=BROWSER)
        assert got.status_code == 200, path
    # each panel with a page of its own links it inside that panel
    for key, path in g.DOCS_PAGE.items():
        panel = re.search(rf'<div class="cg-panel cc-panel" role="tabpanel" id="{key}".*?</ol></div>', main, re.S).group(0)
        assert f'href="{path}"' in panel, key
    # the rest are in the panel for other clients
    other = re.search(r'<div class="cg-panel cc-panel" role="tabpanel" id="other".*?</ol></div>', main, re.S).group(0)
    for path in tools:
        if path not in g.DOCS_PAGE.values():
            assert f'href="{path}"' in other, path
    # the link text is the docs page's own title
    for path, title in pages.connect_tool_pages():
        assert f'<a href="{path}">{html.escape(title, quote=True)}</a>' in main, path
    plain = html.unescape(re.sub(r"<[^>]+>", " ", main))
    assert g.TRADEMARKS in re.sub(r"\s+", " ", plain)                  # the independence and trademark line


def test_with_registration_on_start_links_the_cursor_and_vs_code_pages(env):  # noqa: F811
    c = client(env=env)
    text = c.get("/start", headers=BROWSER).text
    for key in ("cursor", "vscode"):
        start = text.index(f'<div class="cg-panel" role="tabpanel" id="{key}"')
        end = text.find('<div class="cg-panel" role="tabpanel"', start + 1)
        panel = text[start:end if end > 0 else None]
        assert f'href="{g.DOCS_PAGE[key]}"' in panel, key


def test_with_registration_off_nothing_links_a_tool_page(env):  # noqa: F811
    c = client(on=False, dcr=False, env=env)                          # registration off (the fixture's default)
    assert pages.connect_tool_pages() == [] and _tool_paths() == []
    body = g.page_body("https://mcp.example.com/mcp/connect")
    assert "/docs/connect" not in body and g.TRADEMARKS not in body
    assert "For Codex and ChatGPT, follow the client's own page about remote MCP servers." in " ".join(body.split())               # the CG1 text, as before
    assert c.get("/mcp/connect", headers=BROWSER).status_code == 404     # the page itself is not served then (CG1)
    start = c.get("/start", headers=BROWSER).text
    assert not any(h.startswith(OVERVIEW) for h in _hrefs(start))


def test_the_guide_has_no_logo_images(env):  # noqa: F811
    c = client(env=env)
    main = _main(c.get("/mcp/connect", headers=BROWSER).text)
    assert "<img" not in main and "<svg" not in main and "tool-logos" not in main and "tool-logo" not in main


def test_the_new_text_says_how_to_connect_without_claims(env):  # noqa: F811
    c = client(env=env)
    main = _main(c.get("/mcp/connect", headers=BROWSER).text)
    new = " ".join(re.findall(r'<p class="muted tiny cc-docs">(.*?)</p>', main, re.S)) + " " + g.TRADEMARKS
    plain = html.unescape(re.sub(r"<[^>]+>", " ", new)).lower()
    for word in ("untested", "not tested", "in development", "proven", "integrated with", "works with", "partner",
                 "certified", " ga ", "validated", "the only", "seamless", "one-click", "self-learning", "stores nothing",
                 "verified", "official", "maker", "faster", "saves", "saving", "minutes", "seconds", "tested", "€", "$"):
        assert word not in plain, word
