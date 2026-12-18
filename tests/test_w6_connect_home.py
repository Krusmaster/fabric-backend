"""W6: the connector address on the home page, and the short address /connect.

The founder's request of 24 November 2026: the MCP connect address should be easy to find on the site. The home page's
hero shows it under the two buttons with a Copy button (the same copy row and data-copy as step 3 of /start) and one
line of how; the address follows /start exactly: /mcp/connect while client registration is on, /mcp while it is off, so
the page never shows an address that cannot sign in. /connect redirects to step 3 of /start; /mcp/connect, the OAuth
paths and the .well-known metadata are unchanged.

HERO1 (17 December 2026): the hero was cut to the headline, one sentence, one line, the film and one button (MSG1 5.1);
the address and its Copy button now live on /start only, where /connect leads."""
import re

import pytest
from starlette.testclient import TestClient

from fabric_backend import server
from fabric_backend.pages import PAGES, REDIRECTS


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    monkeypatch.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    monkeypatch.setenv("CONTACT_EMAIL", "hello@krusgraph.test")
    monkeypatch.setenv("ENTRA_CLIENT_ID", "cid-123")
    with TestClient(server.build_app()) as c:
        yield c


def _start_address(html: str) -> str:
    return re.search(r'<div class="copy-row"><pre><code id="mcp-url">([^<]+)</code></pre>', html).group(1)


@pytest.mark.parametrize("registration", ["", "1"])
def test_the_address_is_on_start_and_left_the_home_hero(client, monkeypatch, registration):
    """HERO1 (MSG1 5.1): the hero is cut to the headline, the sentence, one line, the film and one button; the connector
    address with its Copy button is on /start (step 3), the address the redirect /connect leads to."""
    monkeypatch.setenv("KRUSGRAPH_CLIENT_REGISTRATION", registration)
    home, start = client.get("/").text, client.get("/start").text
    assert 'id="connect-url"' not in home and 'id="connect-address"' not in home and "hero-connect" not in home
    expected = "https://krusgraph.test/mcp/connect" if registration else "https://krusgraph.test/mcp"
    assert _start_address(start) == expected
    assert 'data-copy="#mcp-url"' in start


def test_one_button_and_no_address_in_the_hero(client):
    html = client.get("/").text
    hero = re.search(r'<section class="hero">.*?</section>', html, re.S).group(0)
    ctas = re.search(r'<div class="ctas hero-ctas" id="connect">(.*?)</div>', hero, re.S).group(1)
    assert re.findall(r'href="([^"]+)"', ctas) == ["/check"]
    assert hero.index("hero-ctas") < hero.index('id="film"')


def test_the_copy_script_and_style_are_the_shared_ones():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1] / "fabric_backend" / "static"
    assert "querySelectorAll('[data-copy],[data-copy-text]')" in (root / "site.js").read_text(encoding="utf-8")
    css = (root / "site.css").read_text(encoding="utf-8")
    assert ".copy-row{" in css and ".hero-connect" not in css                          # HERO1: the hero's address style left with it


def test_connect_redirects_to_step_3_of_start(client):
    r = client.get("/connect", follow_redirects=False)
    assert r.status_code == 301 and r.headers["location"] == "/start#step-3"
    assert 'id="step-3"' in client.get("/start").text.split('id="claude"', 1)[1]    # the anchor site.js opens (CN1: in the Claude tab)


def test_connect_does_not_touch_mcp_connect_or_the_metadata(client):
    assert "/connect" not in PAGES and REDIRECTS["/connect"] == "/start#step-3"
    from pathlib import Path
    src = (Path(__file__).resolve().parents[1] / "fabric_backend" / "server.py").read_text(encoding="utf-8")
    assert not re.search(r'Route\("/connect\b', src) and not re.search(r'Mount\("/connect\b', src)   # only the redirect
    assert client.get("/mcp/connect", follow_redirects=False).status_code != 301    # the MCP endpoint, not the redirect
    assert client.get("/connect/x", follow_redirects=False).status_code == 404       # the exact path only
