"""ARCH1 (18 December 2026): the docs page "Architecture" under Hosting and permissions: one picture of the flow (three
ways in, one engine, what is built in the reader's Fabric workspace, the tables), the same in words, and a link to
docs/ARCHITECTURE.md for the code-level view. The browser half runs tests/arch1_browser.js at 360 and 1280 px."""
import codecs as _codecs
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

from fabric_backend import concepts, offering, pages, server
from fabric_backend import tool_status as ts

def _r(s: str) -> str:
    """Names kept out of the public text: stored in rot13, checked in plain form."""
    return _codecs.decode(s, "rot13")


ROOT = Path(__file__).resolve().parents[1]
PATH = "/docs/hosting-and-permissions/architecture"
# words this page must not use (claims the site does not make)
BANNED = ("proven", "integrated with", "works with", "certified", "generally available", "validated by microsoft",
          "the only", "seamless", "one-click", "one click", "self-learning", "stores nothing", "nothing stored",
          "nothing is stored", "verified", "approved by anthropic", "official", "partner", "faster", "saves", "minutes",
          "cheaper", "lovable")


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    monkeypatch.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    with TestClient(server.build_app()) as c:
        yield c


def _article(html: str) -> str:
    m = re.search(r"<article\b.*?</article>", html, re.S)
    assert m, "no article on the page"
    return m.group(0)


def _plain(s: str) -> str:
    return _html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s)))


def test_page_answers_and_is_in_the_docs_menu_under_hosting_and_permissions(client):
    r = client.get(PATH)
    assert r.status_code == 200
    assert re.search(r"<h1[^>]*>Architecture</h1>", r.text)
    assert re.search(rf'<a href="{PATH}" aria-current="page">Architecture</a>', r.text)      # the menu marks it
    other = client.get("/docs/hosting-and-permissions/what-it-accesses").text
    assert f'<a href="{PATH}">Architecture</a>' in other                                      # and lists it from other pages
    order = [x["path"] for x in pages.docs_pages() if x["gpath"] == "/docs/hosting-and-permissions"]
    assert order[:3] == ["/docs/hosting-and-permissions", PATH, "/docs/hosting-and-permissions/what-it-accesses"]
    assert f"]({PATH})" in next(x["md"] for x in pages.docs_pages() if x["path"].endswith("/what-it-accesses"))
    assert client.get(PATH + ".md").status_code == 200


def test_the_picture_is_an_svg_with_a_name_and_a_text_version(client):
    art = _article(client.get(PATH).text)
    svgs = re.findall(r"<svg\b[^>]*>", art)
    assert len(svgs) == 2                                                  # the wide drawing and the phone drawing
    for tag in svgs:
        assert 'role="img"' in tag and re.search(r'aria-label="The architecture of Krusgraph[^"]+"', tag)
        assert 'aria-describedby="cx-arch1"' in tag
    said = re.search(r'<p class="visually-hidden" id="cx-arch1">(.*?)</p>', art, re.S)
    assert said and "Three ways in" in said.group(1) and "SQL endpoint" in said.group(1)
    assert "<strong>The picture in words</strong>" in art
    assert art.index("</figure>") < art.index("The picture in words")
    assert "var(--" not in art and not re.search(r'fill="#|stroke="#', art)       # colours come from site.css's tokens


def test_the_picture_has_few_words_and_no_small_print(client):
    art = _article(client.get(PATH).text)
    wide = re.search(r'<div class="cx-wide">(.*?)</div>', art, re.S).group(1)
    assert "cx-it-t" not in wide and "cx-sub" not in wide                  # no tag lines, no grey sub lines
    texts = [_html.unescape(t) for t in re.findall(r"<text[^>]*>(.*?)</text>", wide)]
    assert len(" ".join(texts).split()) <= 70
    for word in ("Three ways in", "Krusgraph for Fabric", "Hosted MCP server", "The Krusgraph engine", "Builds after your yes",
                 "Built in your Fabric workspace", "API for GraphQL", "Your tables", "Fabric's REST APIs"):
        assert word in texts, word
    assert [t for t in texts if t in [n for n, _ in ts.SOURCES]] == [n for n, _ in ts.SOURCES]


def test_the_words_come_from_where_the_site_keeps_them(client):
    text = _plain(_article(client.get(PATH).text))
    f = concepts.it_facts()
    assert "Azure, Sweden Central" in text
    assert f["stored"]["No table contents"] in text and f["stored"]["A usage record per tool call"] in text
    for n, t in ts.SOURCES:
        assert f"{n if n == 'SQL database' else n.lower()} ({ts.source_word(t)})" in text
    names = {w["key"]: w["name"] for w in offering.WAYS}
    assert names["fabric"] in text and names["self"] in text and "public preview" in text
    assert "delegated permissions only" in text and "dry run first" in text
    assert "workspace folder named after that item" in text and "the ontology stays at the top of the workspace" in text


def test_links_to_the_code_level_view_and_the_neighbouring_pages(client):
    art = _article(client.get(PATH).text)
    assert 'href="https://github.com/Krusmaster/fabric-backend/blob/main/docs/ARCHITECTURE.md"' in art
    assert (ROOT / "docs" / "ARCHITECTURE.md").is_file()
    paths = {x["path"] for x in pages.docs_pages()}
    for href in re.findall(r'href="(/docs[^"#]*)', art):
        assert href in paths, href
    assert 'href="/it#stored"' in art and 'id="stored"' in client.get("/it").text


def test_no_claim_the_site_does_not_make_and_no_names(client):
    for body in (_plain(_article(client.get(PATH).text)), client.get(PATH + ".md").text):
        low = body.lower()
        for word in BANNED:
            assert not re.search(rf"\b{re.escape(word)}\b", low), word
        assert _r("Thfgni") not in body and "token" not in low


def test_changelog_has_the_round():
    newest = changelog_text().split("\n## ")[1]
    assert "- Round ARCH1: **" in newest and "- Round ONB1: **" in newest


# ------------------------------------------------------------------ the browser ---------------------------------------

def _playwright() -> bool:
    return bool(shutil.which("node")) and subprocess.run(["node", "-e", "require('playwright')"], capture_output=True).returncode == 0


@pytest.fixture(scope="module")
def browser():
    if not _playwright():
        pytest.skip("node + playwright not available")
    sock = socket.socket(); sock.bind(("127.0.0.1", 0)); port = sock.getsockname()[1]; sock.close()
    env = os.environ | {"PRODUCT_NAME": "Krusgraph", "MCP_PUBLIC_URL": "https://krusgraph.test/mcp", "CONTACT_EMAIL": "hello@krusgraph.test",
                        "ENTRA_CLIENT_ID": "00000000-0000-0000-0000-000000000000", "ENTRA_CLIENT_SECRET": "test-only"}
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
        run = subprocess.run(["node", str(ROOT / "tests" / "arch1_browser.js"), base], capture_output=True, text=True, timeout=300)
        assert run.returncode == 0, run.stderr[-3000:]
        yield json.loads(run.stdout.strip().splitlines()[-1])
    finally:
        proc.terminate(); proc.wait(timeout=10)


def test_browser_the_picture_fits_at_360_and_1280_in_both_themes(browser):
    assert browser["errors"] == []
    assert sorted(browser["sizes"]) == sorted(f"{w}-{s}" for w in (360, 1280) for s in ("light", "dark"))
    for key, s in browser["sizes"].items():
        assert s["shown"] == 1, key                                        # one drawing at a time: the wide or the phone one
        assert s["overflow"] == 0, key                                     # the page does not scroll sideways
        assert s["inFrame"] and s["left"] >= 0 and s["right"] <= s["page"], key
        assert s["cut"] == [], key                                         # no text runs out of the drawing
        assert s["small"] >= 14, key                                       # no small print: every line box is at least 14 px high
        assert s["dark"] == key.endswith("dark"), key
