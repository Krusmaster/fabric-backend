"""WAYS1 (21 December 2026): /ways, "Three ways in. The same rules." (fabric_backend/ways_in.py).

The page renders, is in the footer menu, the sitemap, llms.txt and the docs menu, and is linked from the home page and
/pricing. It shows no price and none of the words the site does not use, every link on it goes to a route that exists,
and what it says about the Krusgraph app follows one switch (round APMKT1's KRUSGRAPH_APP_OPEN, through guided_app.open_to_all): off, the app is opened per
organisation on request and /app is not linked; on, reading is free there for everyone who can sign in, creating needs a
subscription or a trial, and /app is linked.
The browser half runs tests/ways1_browser.js at 390 and 1280 px. No test here reaches the network."""
from tests.changelog_text import changelog_text
import html as _html
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from fabric_backend import guided_app, offering, pages, server, ways_in
from fabric_backend.discovery import PUBLIC_PAGES

ROOT = Path(__file__).resolve().parents[1]
PATH = ways_in.PATH
# words this page must not use: claims the site does not make. "lovable" and "partner" are checked on the page's own
# text (the footer's agreed line names the partner programme on every page)
BANNED = ("proven", "integrated with", "works with", "certified", "generally available", "validated by microsoft",
          "the only", "seamless", "one-click", "one click", "self-learning", "stores nothing", "nothing stored",
          "nothing is stored", "verified", "official", "partner", "faster", "saves", "saving", "minutes", "hours",
          "cheaper", "quick", "instantly", "segoe")
_PRICE = re.compile(r"\b\d{1,3}(?:[ ,.\u00a0\u202f]\d{3})+(?:[.,]\d+)?\s?(?:SEK|kr|USD|EUR|CHF|DKK|€|\$)"
                    r"|(?:\b(?:SEK|USD|EUR|CHF|DKK)|€|\$)\s?\d[\d ,.]*\d?"
                    r"|\b\d+(?:[.,]\d+)?\s?(?:SEK|kr|USD|EUR|CHF|DKK|€)(?![A-Za-z])", re.I)       # tests/test_site.py, PT1


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    monkeypatch.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    monkeypatch.setenv("CONTACT_EMAIL", "hello@krusgraph.test")
    monkeypatch.setattr(guided_app, "open_to_all", lambda: False, raising=False)   # APMKT1 defaults to on; these start closed
    monkeypatch.delenv("KRUSGRAPH_TRIAL", raising=False)
    monkeypatch.delenv("KRUSGRAPH_MARKETPLACE_OFFER_URL", raising=False)
    with TestClient(server.build_app()) as c:
        yield c


def _main(page: str) -> str:
    return re.search(r"<main\b.*?</main>", page, re.S).group(0)


def _text(fragment: str) -> str:
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()


def test_the_page_renders_with_three_ways_and_the_five_shared_steps(client):
    r = client.get(PATH)
    assert r.status_code == 200 and "{{" not in r.text
    main = _main(r.text)
    assert f"<h1>{ways_in.TITLE}</h1>" in main and main.count("<h1") == 1
    assert re.findall(r'class="card soft way-card way-(\w+)"', main) == ["fabric", "mcp", "app"]
    for key in ("fabric", "mcp", "app"):
        card = re.search(rf'<section class="card soft way-card way-{key}".*?</section>', main, re.S).group(0)
        assert [h for h in re.findall(r'<h3 class="way-label">([^<]+)</h3>', card)] == ["Who it suits", "What you need", "What it does"]
        assert card.count("<li>") >= 3 and 'class="btn primary small"' in card
    text = _text(main)
    assert "Krusgraph for Fabric" in text and "Krusgraph for Claude" in text and "The Krusgraph app" in text
    steps = re.findall(r"<li><strong>([^<]+)\.</strong>", re.search(r'<ol class="ways-same">.*?</ol>', main, re.S).group(0))
    assert steps == ["The plan", "The counted check", "Your decisions", "The dry run", "Create, only after you confirm"]
    assert "Open source (MIT)" in text and ways_in.INDEPENDENT in text


def test_the_first_two_ways_say_what_choose_says_and_the_fabric_card_says_public_preview(client, monkeypatch):
    for registration in ("", "1"):                      # other MCP clients are named only where they can sign in
        monkeypatch.setenv("KRUSGRAPH_CLIENT_REGISTRATION", registration)
        text = _text(_main(client.get(PATH).text))
        for key in ("fabric", "claude"):
            w = offering.way(key)
            for need in offering.val(w, "needs"):
                assert need in text, need
        assert offering.val(offering.way("claude"), "who") in text
        assert offering.PREVIEW in text
        assert ("VS Code" in text) == bool(registration)
        assert "any MCP client" not in text


def test_the_trial_and_independence_lines_are_the_sites_own(client):
    pricing = _text(_main(client.get("/pricing").text))
    assert ways_in.TRIAL in pricing                                         # /pricing, "The free trial"
    assert "Prices and plans are shown in Microsoft Marketplace." in pricing and "Prices and plans are shown in Microsoft Marketplace." in ways_in.FREE
    assert pages.APP_FILM_NOTE.endswith(ways_in.INDEPENDENT)
    text = _text(_main(client.get(PATH).text))
    assert ways_in.TRIAL in text and ways_in.FREE in text
    assert f'href="{offering.MARKETPLACE_LISTING_URL}"' in client.get(PATH).text


def _switch(monkeypatch, on) -> None:
    """APMKT1's guided_app.open_to_all, stood in for until that round is merged (raising=False: it may not exist yet)."""
    monkeypatch.setattr(guided_app, "open_to_all", lambda: bool(on), raising=False)
    monkeypatch.setattr(guided_app, "SERVED", True, raising=False)   # APP2: as on a server with Entra, where /app is served


def test_without_apmkt1s_switch_the_app_is_closed(monkeypatch):
    monkeypatch.delattr(guided_app, "open_to_all", raising=False)
    assert ways_in.app_open() is False


@pytest.mark.parametrize("on", [False, True])
def test_the_app_wording_follows_the_switch_on_the_page_and_in_its_entries(client, monkeypatch, on):
    _switch(monkeypatch, on)
    assert ways_in.app_open() is on                                         # one answer for /app and this page
    page = client.get(PATH).text
    main, text = _main(page), _text(_main(page))
    card = re.search(r'<section class="card soft way-card way-app".*?</section>', main, re.S).group(0)
    if on:
        assert ways_in.APP_ON in text and ways_in.ONE_ON in text
        assert f'href="{guided_app.PATH}"' in card and "closed test" not in text and "on request" not in _text(card)
        assert "To create the Fabric items: a subscription or a trial through Microsoft Marketplace" in _text(card)
        assert "for free in the app" in _text(card) and "for everyone who can sign in" in text
    else:
        assert ways_in.APP_OFF in text and ways_in.ONE_OFF in text
        assert f'href="{guided_app.PATH}"' not in page                     # AP1: /app stays unlinked while it is closed
        assert "opened per organisation on request" in _text(card) and "mailto:hello@krusgraph.test?subject=The%20Krusgraph%20app" in card
        assert "for free" not in text and "covers creating in all three" not in text
    for path in ("/",):                                                     # the entry says the same sentence (/pricing's is for the founder: path-guard)
        entry = _text(re.search(r'<(section|p) class="[^"]*"? ?id="ways-in".*?</\1>', client.get(path).text, re.S).group(0))
        assert (ways_in.ONE_ON if on else ways_in.ONE_OFF) in entry, path
        assert ("covers creating in all three" in entry) is on


def test_the_page_is_in_the_footer_menu_the_sitemap_llms_and_the_docs_menu_and_linked_from_home(client):
    assert PATH in PUBLIC_PAGES and PATH in pages.PAGES
    assert f"<loc>https://krusgraph.test{PATH}</loc>" in client.get("/sitemap.xml").text
    assert f"[Three ways in](https://krusgraph.test{PATH})" in client.get("/llms.txt").text
    for path in ("/", "/pricing", "/docs", PATH):
        foot = re.search(r'<nav class="footer-links".*?</nav>', client.get(path).text, re.S).group(0)
        assert f'<a href="{PATH}">{ways_in.LINK}</a>' in foot, path
    for path in ("/",):                                                     # /pricing is protected (path-guard); its entry waits for the founder
        main = _main(client.get(path).text)
        assert f'id="ways-in"' in main and f'<a href="{PATH}">{ways_in.LINK}</a>' in main, path
    assert (PATH, "Three ways in, one subscription") in pages.DOCS_GROUP_LINKS["Get started"]
    assert f'href="{PATH}"' in _main(client.get("/docs/get-started").text)


@pytest.mark.parametrize("switch", ["", "1"])
def test_no_prices_and_no_ruled_out_words_on_the_page_or_in_its_entries(client, monkeypatch, switch):
    _switch(monkeypatch, switch)
    monkeypatch.setenv("KRUSGRAPH_CLIENT_REGISTRATION", "1")
    texts = {PATH: _text(_main(client.get(PATH).text)),
             "home entry": _text(ways_in.entry_html("home")), "pricing entry": _text(ways_in.entry_html("pricing"))}
    for where, text in texts.items():
        assert not _PRICE.findall(text), where
        # Fabric's tenant setting is named as it is ("workloads not validated by Microsoft"); nothing else may say validated
        low = text.lower().replace("workloads not validated by microsoft", "")
        for word in BANNED:
            assert not re.search(rf"(?<![a-z]){re.escape(word)}(?![a-z])", low), (where, word)
    page = client.get(PATH).text
    assert "<img" not in _main(page) and "<svg" not in _main(page)              # no logo or picture of another company's


@pytest.mark.parametrize("switch", ["", "1"])
def test_every_link_on_the_page_goes_to_a_route_that_exists(client, monkeypatch, switch):
    _switch(monkeypatch, switch)
    main = _main(client.get(PATH).text)
    hrefs = re.findall(r'href="([^"]+)"', main)
    internal = sorted({h for h in hrefs if h.startswith("/")})
    assert {ways_in.FABRIC_TUTORIAL, ways_in.FABRIC_ADMIN, ways_in.MCP_GUIDE, ways_in.MCP_DOCS, ways_in.APP_FILM,
            "/choose", "/check", "/pricing#buy-marketplace"} <= set(internal)
    for href in internal:
        path, _, anchor = href.partition("#")
        if path == guided_app.PATH:                    # the app's own route: 404 on a server without Entra sign-in (AP1)
            assert switch == "1"
            continue
        r = client.get(path, follow_redirects=False)
        assert r.status_code == 200, href
        if anchor:
            assert re.search(rf'id="{re.escape(anchor)}"', r.text), href
    external = [h for h in hrefs if not h.startswith("/")]
    assert all(h.startswith(("https://marketplace.microsoft.com/", pages.GITHUB, "mailto:hello@krusgraph.test")) for h in external), external


def test_the_changelog_names_the_round():
    newest = changelog_text().split("\n## ")[1]
    assert "- Round WAYS1: **" in newest


# ------------------------------------------------------------------ the browser ---------------------------------------

def _playwright() -> bool:
    return bool(shutil.which("node")) and subprocess.run(["node", "-e", "require('playwright')"], capture_output=True).returncode == 0


@pytest.fixture(scope="module")
def browser():
    if not _playwright():
        pytest.skip("node + playwright not available")
    sock = socket.socket(); sock.bind(("127.0.0.1", 0)); port = sock.getsockname()[1]; sock.close()
    env = os.environ | {"PRODUCT_NAME": "Krusgraph", "MCP_PUBLIC_URL": "https://krusgraph.test/mcp", "CONTACT_EMAIL": "hello@krusgraph.test",
                        "ENTRA_CLIENT_ID": "00000000-0000-0000-0000-000000000000", "ENTRA_CLIENT_SECRET": "test-only",
                        "KRUSGRAPH_CLIENT_REGISTRATION": "1"}       # the longest wording: the other MCP clients named
    proc = subprocess.Popen([sys.executable, "-m", "fabric_backend.server", "--host", "127.0.0.1", "--port", str(port)], env=env,
                            cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{port}"
    try:
        for _ in range(80):
            try:
                urllib.request.urlopen(base + "/healthz", timeout=1); break
            except Exception:
                time.sleep(0.25)
        else:
            pytest.fail("server did not start")
        run = subprocess.run(["node", str(ROOT / "tests" / "ways1_browser.js"), base], capture_output=True, text=True, timeout=300)
        assert run.returncode == 0, run.stderr[-3000:]
        yield json.loads(run.stdout.strip().splitlines()[-1])
    finally:
        proc.terminate(); proc.wait(timeout=10)


def test_browser_no_sideways_scroll_at_390_and_1280_and_the_cards_stack_on_a_phone(browser):
    assert browser["errors"] == []
    assert sorted(browser["pages"]) == sorted(f"{w}{p}" for w in (390, 1280) for p in ("/ways", "/"))
    for key, s in browser["pages"].items():
        assert s["overflow"] <= 0, key                                     # the page does not scroll sideways
        if key.endswith("/ways"):
            assert s["cards"] == 3 and s["inside"], key
            assert s["columns"] == (1 if key.startswith("390") else 3), key
        else:
            assert s["entry"], key                                         # the entry's link is drawn inside the page
