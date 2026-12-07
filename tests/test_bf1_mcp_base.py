"""2026-12-02, round BF1: the connect address is built from MCP_PUBLIC_URL by parsing it, not by cutting the string at the
first "/mcp". On a host whose name starts with "mcp" (https://mcp.example.com/mcp) the old cut gave https://mcp/connect.
pages.mcp_base strips only a trailing path segment, never anything in the host; pages._vars(), the Claude Code line and
connect_guide.install_md() use it."""
from __future__ import annotations

import pytest

from fabric_backend import connect_guide as g
from fabric_backend import pages

# MCP_PUBLIC_URL -> the address before /mcp
CASES = [
    ("https://krusgraph.com/mcp", "https://krusgraph.com"),
    ("https://mcp.example.com/mcp", "https://mcp.example.com"),
    ("https://example.com/tools/mcp", "https://example.com/tools"),
    ("https://example.com/mcp/", "https://example.com"),
    ("http://localhost:8000/mcp", "http://localhost:8000"),
]


@pytest.mark.parametrize("url,base", CASES)
def test_mcp_base_strips_only_the_trailing_path_segment(url, base):
    assert pages.mcp_base(url) == base
    assert pages.mcp_base(url + "?x=1#y") == base                    # query and fragment are not part of the address


def test_mcp_base_leaves_a_path_that_only_looks_like_mcp():
    assert pages.mcp_base("https://mcp.example.com/") == "https://mcp.example.com"
    assert pages.mcp_base("https://example.com/xmcp") == "https://example.com/xmcp"   # a whole segment, not letters
    assert pages.mcp_base("https://mcp.example.com/mcp/connect", "/mcp/connect") == "https://mcp.example.com"
    assert pages.mcp_base("https://example.com/tools/mcp/connect/", "/mcp/connect") == "https://example.com/tools"


@pytest.mark.parametrize("url,base", CASES)
def test_the_pages_give_the_connect_address_under_the_public_url(url, base, monkeypatch):
    monkeypatch.setenv("MCP_PUBLIC_URL", url)
    monkeypatch.setattr(pages, "_registration_on", lambda: True)
    v = pages._vars()
    assert v["CONNECT_URL"] == base + "/mcp/connect"
    assert v["CONNECT_URL_OAUTH"] == base + "/oauth"
    assert v["CLAUDE_URL"] == base + "/mcp/connect"
    assert f" {base}/mcp/connect`" in v["CLAUDE_CODE_CONNECT"]
    assert "://mcp/" not in " ".join(v.values())                      # the old cut on a host such as mcp.example.com


@pytest.mark.parametrize("url,base", CASES)
def test_install_md_links_the_site_of_the_connect_address(url, base):
    text = g.install_md(base + "/mcp/connect")
    assert f"{base}/start#claude" in text and f"{base}/start#it-admin" in text
    assert f"{base}/docs/get-started/other-mcp-clients" in text
    assert "://mcp/" not in text


def test_no_module_cuts_a_url_at_the_first_mcp():
    import pathlib
    import re
    src = pathlib.Path(pages.__file__).parent
    hits = [f"{p.name}:{i}" for p in sorted(src.glob("*.py")) for i, line in enumerate(p.read_text().splitlines(), 1)
            if re.search(r"""\.(split|partition|index|find)\(\s*["']/mcp""", line)]
    assert not hits, hits
