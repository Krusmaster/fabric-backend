"""2026-11-29, round CN1: /start as a step-by-step connect guide (fabric_backend/start_guide.py).

A client picker (Claude, Cursor, VS Code) as tabs that are links to #claude, #cursor and #vscode; each client's numbered
steps, one action each, with "You should see"; the founder's Claude screenshots, cropped, with the target ringed and the
workspace names blurred; copy buttons that hold exactly the address the docs give; a box for the IT admin with the
permissions read from access.py, the consent link and an e-mail with placeholders; the first-time errors as what you see
and what to do; the short film "Add Krusgraph to Claude" on the Claude tab, nothing loaded before play.
"""
import codecs as _codecs
import html as _html
import json
import re
import struct
from pathlib import Path
from urllib.parse import unquote

import pytest
from starlette.testclient import TestClient

from fabric_backend import access, pages, server, start_guide as sg

def _r(s: str) -> str:
    """Names kept out of the public text: stored in rot13, checked in plain form."""
    return _codecs.decode(s, "rot13")


ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "fabric_backend" / "static"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    monkeypatch.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    monkeypatch.setenv("ENTRA_CLIENT_ID", "cid-123")
    monkeypatch.setenv("KRUSGRAPH_CLIENT_REGISTRATION", "1")
    with TestClient(server.build_app()) as c:
        yield c


def _guide(html: str) -> str:
    return html[html.index('<section class="wrap cg" id="guide"'):html.index('id="cg-after-h"')]


def _panel(html: str, client_id: str) -> str:
    g = _guide(html)
    start = g.index(f'<div class="cg-panel" role="tabpanel" id="{client_id}"')
    return g[start:g.index('<div class="cg-panel"', start + 10) if client_id != "vscode" else g.index('<details class="cg-it"')]


def _webp_size(path: Path) -> tuple[int, int]:
    b = path.read_bytes()
    assert b[:4] == b"RIFF" and b[8:12] == b"WEBP", path
    kind = b[12:16]
    if kind == b"VP8 ":
        w, h = struct.unpack("<HH", b[26:30])
        return w & 0x3FFF, h & 0x3FFF
    if kind == b"VP8L":
        bits = int.from_bytes(b[21:25], "little")
        return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
    if kind == b"VP8X":
        return int.from_bytes(b[24:27], "little") + 1, int.from_bytes(b[27:30], "little") + 1
    raise AssertionError(kind)


# ------------------------------------------------------------------ the picker -----------------------------------------

def test_the_picker_is_three_accessible_tabs_claude_first(client):
    g = _guide(client.get("/start").text)
    picker = re.search(r'<div class="cg-picker" role="tablist" aria-label="Your AI client">(.*?)</div>', g, re.S).group(1)
    tabs = re.findall(r'<a class="cg-tab" role="tab" id="tab-(\w+)" href="#(\w+)" aria-controls="(\w+)" data-client="(\w+)" '
                      r'aria-selected="(true|false)"( tabindex="-1")?>([^<]+)</a>', picker)
    assert [(t[0], t[6]) for t in tabs] == [("claude", "Claude"), ("cursor", "Cursor"), ("vscode", "VS Code")]
    assert all(t[0] == t[1] == t[2] == t[3] for t in tabs)                      # the hash, the panel and the tab agree
    assert [t[4] for t in tabs] == ["true", "false", "false"] and [bool(t[5]) for t in tabs] == [False, True, True]
    for c in ("claude", "cursor", "vscode"):                                     # each tab names its panel, and back
        assert f'role="tabpanel" id="{c}" aria-labelledby="tab-{c}" data-client="{c}"' in g
    js = (STATIC / "site.js").read_text(encoding="utf-8")
    block = js[js.index("CN1: /start, the connect guide's client picker"):js.index("partner workspace")]
    for needed in ("history.replaceState(null, '', '#'", "ArrowRight", "ArrowLeft", "'Home'", "'End'", "hashchange",
                   "aria-selected", "p.hidden", "h === 'step-3'", "it.open = true"):
        assert needed in block, needed
    code = block[block.index("*/"):]
    assert "document.cookie" not in code and "localStorage" not in code and "sessionStorage" not in code   # the hash only
    css = (STATIC / "site.css").read_text(encoding="utf-8")
    assert ".js .cg-panel[hidden]{display:none}" in css and ".cg-tab:focus-visible{" in css


def test_old_anchors_still_land(client):
    html = client.get("/start").text
    for n in "123":
        assert html.count(f'id="step-{n}"') == 1
    assert 'id="step-3"' in _panel(html, "claude")
    assert html.index('id="it-admin"') < html.index('id="step-1"') < html.index('id="if-something-goes-wrong"')
    assert pages.REDIRECTS["/connect"] == "/start#step-3"


# ------------------------------------------------------------------ each client's steps --------------------------------

def _steps(panel: str) -> list[str]:
    return re.findall(r'<li class="cg-step[^"]*">(.*?)</li>', panel, re.S)


def test_claude_steps_one_action_each_with_what_you_should_see(client):
    claude = _panel(client.get("/start").text, "claude")
    steps = _steps(claude)
    titles = [re.search(r'<h4 class="cg-step-h"><span class="visually-hidden">Step (\d+): </span>(.*?)</h4>', s).groups() for s in steps]
    assert titles == [("1", "Open Plugins"), ("2", "Add a custom connector"), ("3", "Name it and paste the address"),
                      ("4", "Allow Claude"), ("5", "Sign in with Microsoft"), ("6", "Check it works")]
    assert all(s.count("<strong>You should see:</strong>") == 1 for s in steps)
    first = "".join(re.search(r"</h4><p>(.*?)</p>", st).group(1) for st in steps[:2])      # the action lines of steps 1 and 2
    path = " → ".join(re.findall(r"<strong>(\+|Plugins|Add|Add custom connector)</strong>", first))
    assert path == sg.CLAUDE_PATH
    assert "Allow and sign in with Microsoft" in steps[3] and "Accept" in steps[4] and "Microsoft work account" in steps[4]
    assert f"<strong>{sg.START_PHRASE}</strong>" in steps[5] and sg.SAMPLE_PHRASE in steps[5]


def test_without_client_registration_claude_skips_the_approval_page_and_the_others_say_why(client, monkeypatch):
    monkeypatch.setenv("KRUSGRAPH_CLIENT_REGISTRATION", "")
    html = client.get("/start").text
    claude = _panel(html, "claude")
    assert [re.search(r"Step \d+: </span>(.*?)</h4>", s).group(1) for s in _steps(claude)] == [
        "Open Plugins", "Add a custom connector", "Name it and paste the address", "Sign in with Microsoft", "Check it works"]
    assert '<code id="mcp-url">https://krusgraph.test/mcp</code>' in claude and "/mcp/connect" not in _guide(html)
    for c, name in (("cursor", "Cursor"), ("vscode", "VS Code")):
        p = _panel(html, c)
        assert f"{name} signs in through a local redirect that is not registered on the Entra app yet" in p
        assert "can’t sign in to krusgraph.test today" in p and "cg-step" not in p


def test_cursor_and_vscode_have_text_steps_with_the_docs_json_and_no_screenshots(client):
    html = client.get("/start").text
    connect = "https://krusgraph.test/mcp/connect"
    for c, key, extra, where in (("cursor", "mcpServers", {}, "In Cursor’s agent chat"),
                                 ("vscode", "servers", {"type": "http"}, "In Copilot Chat, in agent mode")):
        p = _panel(html, c)
        assert "<img" not in p and "<video" not in p                             # no fake screenshots
        steps = _steps(p)
        assert len(steps) == 4 and all("<strong>You should see:</strong>" in s for s in steps)
        copied = [_html.unescape(x) for x in re.findall(r'data-copy-text="([^"]+)">Copy the JSON</button>', p)]
        assert len(copied) == 1 and json.loads(copied[0]) == {key: {"krusgraph": {**extra, "url": connect}}}
        shown = _html.unescape(re.search(r"<pre><code>(.*?)</code></pre>", p, re.S).group(1))
        assert shown == copied[0]                                                 # what is shown is what is copied
        assert where in steps[3] and f"<strong>{sg.START_PHRASE}</strong>" in steps[3]
    docs = pages.docs_md()
    assert '{"mcpServers": {"krusgraph": {"url": "https://' in docs and '{"servers": {"krusgraph": {"type": "http", "url": "https://' in docs
    assert "MCP: Open User Configuration" in _panel(html, "vscode") and "MCP: Open User Configuration" in docs
    assert "MCP: List Servers" in _panel(html, "vscode") and "MCP: List Servers" in docs
    assert "~/.cursor/mcp.json" in _panel(html, "cursor") and "~/.cursor/mcp.json" in docs


def test_the_one_click_links_are_the_ones_the_connect_menu_gives(client):
    import base64
    html = client.get("/start").text
    cur = re.search(r'href="(cursor://anysphere\.cursor-deeplink/mcp/install\?name=Krusgraph&amp;config=[^"]+)"', _panel(html, "cursor")).group(1)
    assert json.loads(base64.b64decode(cur.split("config=", 1)[1])) == {"url": "https://krusgraph.test/mcp/connect"}
    vs = re.search(r'href="(vscode:mcp/install\?[^"]+)"', _panel(html, "vscode")).group(1)
    assert json.loads(unquote(vs.split("?", 1)[1])) == {"name": "Krusgraph", "type": "http", "url": "https://krusgraph.test/mcp/connect"}


# ------------------------------------------------------------------ copy buttons ---------------------------------------

@pytest.mark.parametrize("registration", ["", "1"])
def test_every_copy_button_holds_the_real_address(client, monkeypatch, registration):
    monkeypatch.setenv("KRUSGRAPH_CLIENT_REGISTRATION", registration)
    html = client.get("/start").text
    v = pages._vars()
    claude = _panel(html, "claude")
    shown = re.search(r'<div class="copy-row"><pre><code id="mcp-url">([^<]+)</code></pre>'
                      r'<button type="button" class="btn ghost small" data-copy="#mcp-url">Copy URL</button></div>', claude).group(1)
    assert shown == v["CLAUDE_URL"] == ("https://krusgraph.test/mcp/connect" if registration else "https://krusgraph.test/mcp")
    home = re.search(r'<code id="connect-url">([^<]+)</code>', client.get("/").text)   # HOME2: back in the home page's hero
    assert home and home.group(1) == shown
    for text in re.findall(r'data-copy-text="([^"]+)"', _guide(html)):
        for url in re.findall(r"https://[^\s\"'\]]+", _html.unescape(text)):
            assert url.startswith(("https://krusgraph.test/", "https://login.microsoftonline.com/")), url
    assert f'data-copy-text="{sg.START_PHRASE}"' in claude


# ------------------------------------------------------------------ the IT box -----------------------------------------

def test_the_it_box_lists_the_permissions_from_the_code(client):
    html = client.get("/start").text
    it = html[html.index('<details class="cg-it" id="it-admin">'):html.index("</details>", html.index('id="it-admin"'))]
    assert "<summary><span class=\"cg-it-h\">For your IT admin</span>" in it
    listed = re.findall(r"<li><code>([^<]+)</code> <span class=\"muted\">\(([^)]+)\)</span></li>", it)
    assert listed == [(g.scope, g.resource) for g in access.table_grants()]          # every permission, nothing else
    assert "offline_access" in it and "no application permissions" in it and "never deletes an item" in it.replace("It never", "never")
    assert "own Fabric permissions" in it and 'href="/trust"' in it and 'href="/it"' in it and 'href="/it#permissions"' in it
    consent = _html.unescape(re.search(r'<a class="btn secondary" href="([^"]+)">Grant admin consent in Entra</a>', it).group(1))
    assert consent == pages.consent_link() and "client_id=cid-123" in consent
    assert "What admin consent is" in it and "admin consent" in it


def test_the_it_box_follows_the_opt_in_permission(client, monkeypatch):
    monkeypatch.setenv(access.PIPELINE_EXECUTE_ENV, "1")
    it = client.get("/start").text.split('id="it-admin"', 1)[1].split("</details>", 1)[0]
    assert "<code>DataPipeline.Execute.All</code>" in it


def test_the_email_template_has_placeholders_and_no_real_names(client):
    subject, body = sg.it_email()
    html = client.get("/start").text
    # ONB1: the e-mail moved from the IT box to step 2 of "Three steps for your organisation"; the box links to it
    assert 'href="#it-email"' in html.split('id="it-admin"', 1)[1].split("</details>", 1)[0]
    it = html.split('id="it-email"', 1)[1].split('id="first-check"', 1)[0]
    assert f'data-copy-text="{_html.escape(subject, quote=True)}">Copy the subject</button>' in it
    copied = _html.unescape(re.search(r'data-copy-text="([^"]+)">Copy the message</button>', it, re.S).group(1))
    assert copied == body
    assert subject.startswith("Approval request: Krusgraph") and "[IT admin's name]" in body and body.rstrip().endswith("[your name]")
    assert pages.consent_link() in body and body.count("https://krusgraph.test/it") == 1 and "https://krusgraph.test/trust" in body
    assert all(s in body for s, _ in sg.scopes_listed())
    # no person, no company, no address: every capitalised word is a product, a Microsoft name or a sentence start
    assert "@" not in body + subject
    from fabric_backend import legal
    company = [x for x in legal.company_vars().values() if x and len(x) > 3]
    for name in [_r("Thfgni"), _r("Xehfr"), "Krusmaster", "Erik", "Niels", "Josef", *company]:
        assert name not in body and name not in subject, name


# ------------------------------------------------------------------ if something goes wrong ----------------------------

def test_the_trouble_list_is_the_documented_first_time_errors(client):
    html = client.get("/start").text
    sec = html[html.index('id="if-something-goes-wrong"'):]
    sec = sec[:sec.index("</section>")]
    kinds = re.findall(r'<li class="cg-trouble" data-kind="(\w+)"><p><strong>What you see:</strong> .*?</p><p><strong>What to do:</strong> .*?</p></li>', sec, re.S)
    assert kinds == ["consent", "sign_in", "no_access", "capacity", "network"]
    docs = pages.docs_md()
    table = docs[docs.index("### First-time errors"):docs.index("## How it works")]
    for k in kinds[:-1]:
        assert f"| `{k}` |" in table, k
    assert "unsupported protocol" in docs and "Customize → Connectors → Yours → Reconnect" in table
    assert 'href="/docs/get-started/first-time-errors"' in sec
    assert client.get("/docs/get-started/first-time-errors").status_code == 200


# ------------------------------------------------------------------ images ---------------------------------------------

def test_the_screenshots_exist_are_small_and_described(client):
    html = client.get("/start").text
    imgs = re.findall(r"<img [^>]+>", _guide(html))
    assert len(imgs) == len(sg.SHOTS)
    for key, shot in sg.SHOTS.items():
        f = STATIC / "start" / shot.file
        assert f.is_file() and f.stat().st_size < 120 * 1024, shot.file
        assert _webp_size(f) == (shot.width, shot.height), shot.file
        tag = next(i for i in imgs if f'src="/static/start/{shot.file}"' in i)
        for attr in ('loading="lazy"', 'decoding="async"', f'width="{shot.width}"', f'height="{shot.height}"'):
            assert attr in tag, (shot.file, attr)
        alt = _html.unescape(re.search(r'alt="([^"]+)"', tag).group(1))
        assert len(alt) > 40 and ("ringed in coral" in alt), alt
        r = client.get(f"/static/start/{shot.file}")
        assert r.status_code == 200 and r.headers["content-type"] == "image/webp"
    assert sorted(p.name for p in (STATIC / "start").iterdir()) == sorted(s.file for s in sg.SHOTS.values())
    assert '"static/start/*"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")


def test_no_image_file_carries_text_or_metadata():
    """The screenshots were checked by eye for names, e-mail addresses, workspace names, ids, usage banners and initials
    (listed by kind in the PR). Here: no EXIF, XMP or ICC chunk, and no readable text run anywhere in the bytes, so nothing
    rides along beside the pixels (a camera, a path, a user name)."""
    for f in sorted((STATIC / "start").iterdir()):
        b = f.read_bytes()
        chunks = []
        i = 12
        while i + 8 <= len(b):
            name, size = b[i:i + 4], int.from_bytes(b[i + 4:i + 8], "little")
            chunks.append(name)
            i += 8 + size + (size & 1)
        assert set(chunks) <= {b"VP8 ", b"VP8L", b"VP8X", b"ALPH"}, (f.name, chunks)
        runs = [m.group(0) for m in re.finditer(rb"[A-Za-z@]{10,}", b)]
        assert not runs, (f.name, runs[:3])


# ------------------------------------------------------------------ the film -------------------------------------------

def test_the_film_sits_on_the_claude_tab_and_loads_nothing_before_play(client):
    html = client.get("/start").text
    claude = _panel(html, "claude")
    assert html.count("<video") == 1 and claude.index("<video") < claude.index('<ol class="cg-steps">')
    fig = re.search(r'<figure class="so-film cg-film" id="add-to-claude-film">.*?</figure>', claude, re.S).group(0)
    video = re.search(r"<video[^>]*>", fig, re.S).group(0)
    for attr in ("controls", 'preload="none"', "playsinline", f'poster="{sg.FILM_POSTER}"', f'aria-label="{sg.FILM_LABEL}"'):
        assert attr in video, attr
    assert "autoplay" not in fig and "muted" not in video and "loop" not in video and "metadata" not in video
    track = re.search(r"<track[^>]*>", fig).group(0)
    assert f'src="{sg.FILM_VTT}"' in track and 'kind="captions"' in track and "default" not in track   # burned in: offered, off
    assert f'<source src="{sg.FILM_MP4}" type="video/mp4">' in fig and f'<a href="{sg.FILM_MP4}">Download it as MP4</a>' in fig
    assert '<figcaption class="muted tiny so-film-note">Made with AI.</figcaption>' in fig
    assert "http" not in fig                                                    # same origin only


def test_the_film_files_are_small_faststart_and_captioned(client):
    media = STATIC / "media"
    mp4 = media / "krusgraph-connect-short.mp4"
    assert mp4.stat().st_size < 7 * 1024 * 1024 and (media / "krusgraph-connect-short-poster.webp").stat().st_size < 150 * 1024
    head = mp4.read_bytes()[:64 * 1024]
    assert 0 <= head.find(b"moov") and (head.find(b"mdat") < 0 or head.find(b"moov") < head.find(b"mdat"))
    vtt = (media / "krusgraph-connect-short.en.vtt").read_text(encoding="utf-8")
    assert vtt.startswith("WEBVTT") and vtt.count(" --> ") == 8 and "Just say: Start Krusgraph." in vtt
    for name, ctype in (("krusgraph-connect-short.mp4", "video/mp4"), ("krusgraph-connect-short-poster.webp", "image/webp"),
                        ("krusgraph-connect-short.en.vtt", "text/vtt")):
        r = client.get(f"/static/media/{name}")
        assert r.status_code == 200 and r.headers["content-type"].startswith(ctype), name


# ------------------------------------------------------------------ the docs and the rest of the site ------------------

def test_the_docs_connect_section_links_the_guide_and_uses_the_same_path(client):
    docs = pages.docs_md()
    sec = docs[docs.index("### Connect"):docs.index("### What you can ask")]
    assert "[step-by-step guide on /start](/start)" in sec and sg.CLAUDE_PATH in sec and "`start Krusgraph`" in sec
    page = client.get("/docs/get-started/connect").text
    assert 'href="/start"' in page
    assert "In Claude:" not in client.get("/").text    # HOME2: the hero keeps the address, not the line of how
    from fabric_backend import discovery
    assert sg.CLAUDE_PATH in discovery.llms_txt()
    # nowhere else spells the path by hand
    for f in ("fabric_backend/pages.py", "fabric_backend/discovery.py", "fabric_backend/page_templates/home.html",
              "fabric_backend/page_templates/DOCS.md", "fabric_backend/page_templates/start.html"):
        assert "Plugins → Add → Add custom connector" not in (ROOT / f).read_text(encoding="utf-8"), f


def test_the_guide_links_go_straight_to_their_pages(client):
    """No link in the guide answers with a redirect, and every same-site link answers 200."""
    g = _guide(client.get("/start").text)
    links = {_html.unescape(h) for h in re.findall(r'href="([^"#][^"]*)"', g)}
    for href in sorted(links):
        if href.startswith("/"):
            path = href.split("#", 1)[0]
            r = client.get(path, follow_redirects=False)
            assert r.status_code == 200, (href, r.status_code)
            assert path not in pages.REDIRECTS, href
        else:
            assert href.startswith(("https://login.microsoftonline.com/", "cursor://", "vscode:", "vscode-insiders:",
                                    "https://claude.ai/new", "claude://")), href


def test_the_markdown_twin_has_the_steps_without_pictures(client):
    md = client.get("/start.md").text
    assert "#### Step 1: Open Plugins" in md and "#### Step 3: Name it and paste the address" in md
    assert "https://krusgraph.test/mcp/connect" in md and "Copy" not in md.split("## What will", 1)[0].split("## For your IT", 1)[0]
    assert "<img" not in md and ".webp" not in md and "<video" not in md and "{{" not in md


def test_no_sales_words_in_the_guide(client):
    from tests.test_site import SALES
    text = _guide(client.get("/start").text).lower()
    for w in SALES:
        assert w not in text, w
