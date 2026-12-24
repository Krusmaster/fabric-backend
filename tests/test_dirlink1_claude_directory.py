"""2026-12-15, round DIRLINK1: Krusgraph's listing in Claude's connector directory (a community connector) as the first,
easiest way in Claude, on /start's Claude steps, on /docs/get-started/connect, in README.md and INSTALL.md.

The listing is shown only where the public MCP address is the listing's server address (the hosted krusgraph.com); a
self-hosted copy keeps its pages as they were. The custom-connector steps stay as the second way, with /mcp/connect
and the "Why /mcp/connect" sentence: Claude's custom-connector dialog registers itself as a client, and only
/mcp/connect accepts that.
"""
import html as _html
import re
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from fabric_backend import pages, server

ROOT = Path(__file__).resolve().parents[1]
BROWSER = {"accept": "text/html"}
WORDS = ("verified", "approved by anthropic", "official", "certified", "partner", "integrated with", "endorsed", "lovable")


def _client(monkeypatch, url: str):
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    monkeypatch.setenv("MCP_PUBLIC_URL", url)
    monkeypatch.setenv("ENTRA_CLIENT_ID", "cid-123")
    monkeypatch.setenv("KRUSGRAPH_CLIENT_REGISTRATION", "1")
    return TestClient(server.build_app())


def _claude_panel(text: str) -> str:
    start = text.index('<div class="cg-panel" role="tabpanel" id="claude"')
    return text[start:text.index('<div class="cg-panel"', start + 10)]


def test_one_place_for_the_listing():
    assert pages.CLAUDE_DIRECTORY_URL == "https://claude.ai/directory/connectors/krusgraph"
    assert pages.CLAUDE_DIRECTORY_SERVER == "https://krusgraph.com/mcp"
    assert pages._directory_on("https://krusgraph.com/mcp") and pages._directory_on("https://krusgraph.com/mcp/")
    assert not pages._directory_on("https://krusgraph.test/mcp") and not pages._directory_on("https://example.com/mcp")


def test_start_gives_the_listing_first_and_keeps_the_custom_connector(monkeypatch):
    with _client(monkeypatch, "https://krusgraph.com/mcp") as c:
        panel = _claude_panel(c.get("/start", headers=BROWSER).text)
    box = panel[panel.index('id="claude-directory"'):panel.index('<ol class="cg-steps">')]
    assert panel.index('id="claude-directory"') < panel.index('<ol class="cg-steps">')
    assert f'href="{pages.CLAUDE_DIRECTORY_URL}"' in box and "<code>https://krusgraph.com/mcp</code>" in box
    assert "community connector" in box and "Connect" in box and 'href="#it-admin"' in box
    plain = _html.unescape(re.sub(r"<[^>]+>", " ", box)).lower()
    for word in WORDS:
        assert word not in plain, word
    # the second way is unchanged: /mcp/connect and why
    assert '<code id="mcp-url">https://krusgraph.com/mcp/connect</code>' in panel
    assert _html.escape(pages.CLAUDE_WHY, quote=True) in panel


def test_docs_connect_gives_the_listing_first(monkeypatch):
    with _client(monkeypatch, "https://krusgraph.com/mcp") as c:
        text = c.get("/docs/get-started/connect", headers=BROWSER).text
    assert f'href="{pages.CLAUDE_DIRECTORY_URL}"' in text
    plain = _html.unescape(re.sub(r"<[^>]+>", "", text)).replace("’", "'")
    i = plain.index("listed in Claude's connector directory as a community connector")
    assert i < plain.index("https://krusgraph.com/mcp/connect")
    assert pages.CLAUDE_WHY.replace("’", "'") in plain


@pytest.mark.parametrize("path", ["/start", "/docs/get-started/connect", "/docs"])
def test_a_self_hosted_copy_shows_no_listing(monkeypatch, path):
    with _client(monkeypatch, "https://krusgraph.test/mcp") as c:
        text = c.get(path, headers=BROWSER).text
    assert pages.CLAUDE_DIRECTORY_URL not in text and "connector directory" not in text


def test_readme_and_install_link_the_listing_first():
    for name in ("README.md", "INSTALL.md"):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert pages.CLAUDE_DIRECTORY_URL in text and "community connector" in text, name
    install = (ROOT / "INSTALL.md").read_text(encoding="utf-8")
    section = install[install.index("## Claude (claude.ai"):install.index("## Cursor")]
    assert section.index(pages.CLAUDE_DIRECTORY_URL) < section.index("https://krusgraph.com/mcp/connect")
