"""YT1 (14 December 2026): the home page shows the 8-minute demo film from YouTube in place of the replay of Krusgraph's
answers, which moved unchanged to the docs page "What you can ask". The film is a click-to-load facade: a local poster,
a play button and the title, a plain link to youtube.com without JavaScript; only a click makes site.js insert the
youtube-nocookie.com player. The video id is one constant (pages.DEMO_YOUTUBE_ID); a placeholder renders nothing. The
home page's policy gains frame-src for that one host; no other page's policy changes. The browser half runs
tests/yt1_browser.js."""
import json
import re
import subprocess
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from fabric_backend import pages, server
from test_browser import CHROMIUM, _playwright_available, site  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
REPLAY_PAGE = "/docs/get-started/what-you-can-ask"
VIDEO_ID = "er9fKRlidHA"
TITLE = "From raw data to checked relationships and the items you choose"   # HERO1: the time claim is gone
NOTE = "Opens YouTube (youtube-nocookie.com). Synthetic data, AI voice."
FRAME_SRC = "frame-src https://www.youtube-nocookie.com"
SITE_JS = (ROOT / "fabric_backend" / "static" / "site.js").read_text(encoding="utf-8")


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    monkeypatch.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    with TestClient(server.build_app()) as c:
        yield c


def _hero(html: str) -> str:
    return re.search(r'<section class="hero">.*?</section>', html, re.S).group(0)


def _facade(html: str) -> str:
    return re.search(r'<figure class="demo-yt" id="demo-film".*?</figure>', html, re.S).group(0)


# ------------------------------------------------------------------ the facade on the home page -------------------

def test_the_id_is_one_constant_and_the_film_s_facts_are_the_approved_ones():
    assert pages.DEMO_YOUTUBE_ID == VIDEO_ID and pages.DEMO_FILM_TITLE == TITLE and pages.DEMO_FILM_LENGTH == "8:14"
    assert pages.DEMO_FILM_NOTE == NOTE
    # the id is written once, in pages.py; templates, scripts and styles take it from there
    hits = [p for p in (ROOT / "fabric_backend").rglob("*") if p.is_file() and p.suffix in {".py", ".html", ".md", ".js", ".css"}
            and VIDEO_ID in p.read_text(encoding="utf-8", errors="ignore")]
    assert hits == [ROOT / "fabric_backend" / "pages.py"]
    assert (ROOT / "fabric_backend" / "pages.py").read_text(encoding="utf-8").count(VIDEO_ID) == 1


def test_the_home_page_has_the_facade_where_the_replay_was(client):
    html = client.get("/").text
    hero = _hero(html)
    assert hero.index("hero-ctas") < hero.index('id="film"') < hero.index('id="demo-film"')   # the hero film stays above it
    assert '<figure class="session"' not in html and "A replay of" not in html and "session-turn" not in html
    fac = _facade(html)
    assert html.count('id="demo-film"') == 1
    assert f'data-yt-id="{VIDEO_ID}"' in fac and f'data-yt-title="{TITLE}"' in fac
    # without JavaScript: a plain link to the film on youtube.com, with a name that says where it goes
    links = re.findall(r'<a ([^>]*)>', fac)
    assert len(links) == 1 and f'href="https://www.youtube.com/watch?v={VIDEO_ID}"' in links[0]
    # its name is the visible title and length, led by hidden words saying where it goes (axe: label-content-name-mismatch)
    assert "aria-label" not in links[0]
    assert '<span class="visually-hidden">Play the film on YouTube: </span>' in fac
    # the local poster, a play button and the title with its length; the muted line under it, word for word
    assert f'<img src="{pages.DEMO_FILM_POSTER}" width="1280" height="630" alt=""' in fac
    assert 'class="demo-yt-play" aria-hidden="true"' in fac
    assert f'<span class="demo-yt-title"><span class="demo-yt-name">{TITLE}</span> <span class="demo-yt-len">8:14</span></span>' in fac
    assert f'<figcaption class="muted tiny">{NOTE}</figcaption>' in fac


def test_the_served_html_has_no_player_and_loads_nothing_from_youtube(client):
    html = client.get("/").text
    assert "<iframe" not in html and "/embed/" not in html
    # every src, poster and srcset on the page is this site's own; YouTube is only a link target
    loads = re.findall(r'<(?:img|script|source|track|video|iframe|link)\b[^>]*?\s(?:src|poster|srcset)="([^"]+)"', html)
    assert loads and all(u.startswith("/") and not u.startswith("//") for u in loads), loads
    assert re.findall(r"https://www\.youtube[^\"'<\s]*", html) == [f"https://www.youtube.com/watch?v={VIDEO_ID}"]


def _webp_size(data):
    """Width and height from a WebP header (VP8X, VP8 or VP8L), without an image library."""
    kind = data[12:16]
    if kind == b"VP8X":
        return (int.from_bytes(data[24:27], "little") + 1, int.from_bytes(data[27:30], "little") + 1)
    if kind == b"VP8 ":
        return (int.from_bytes(data[26:28], "little") & 0x3FFF, int.from_bytes(data[28:30], "little") & 0x3FFF)
    if kind == b"VP8L":
        b = int.from_bytes(data[21:25], "little")
        return ((b & 0x3FFF) + 1, ((b >> 14) & 0x3FFF) + 1)
    raise AssertionError(kind)


def test_the_poster_is_a_small_local_webp(client):
    path = ROOT / "fabric_backend" / pages.DEMO_FILM_POSTER.lstrip("/")
    data = path.read_bytes()
    assert data[:4] == b"RIFF" and data[8:12] == b"WEBP" and len(data) < 60_000
    assert _webp_size(data) == (1280, 630)
    r = client.get(pages.DEMO_FILM_POSTER)
    assert r.status_code == 200 and r.headers["content-type"] == "image/webp"


def test_site_js_inserts_the_player_only_on_a_plain_click():
    js = SITE_JS[SITE_JS.index("// YT1: the home page's demo film"):SITE_JS.index("// n53: /it's print button")]
    assert "addEventListener('click'" in js and "e.preventDefault()" in js
    assert "if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;" in js   # a new tab stays a link
    assert "/^[A-Za-z0-9_-]{11}$/.test(id)" in js
    assert "'https://www.youtube-nocookie.com/embed/' + id + '?autoplay=1'" in js
    for attr in ("f.setAttribute('allow', 'autoplay; encrypted-media; picture-in-picture');",
                 "f.setAttribute('allowfullscreen', '');", "f.setAttribute('loading', 'lazy');",
                 "f.setAttribute('referrerpolicy', 'strict-origin-when-cross-origin');", "f.title = box.getAttribute('data-yt-title')"):
        assert attr in js, attr
    # the only host site.js names, besides the SVG namespace (a name, never fetched), is the player's
    hosts = set(re.findall(r"https?://([a-z0-9.-]+)", SITE_JS)) - {"www.w3.org"}
    assert hosts == {"www.youtube-nocookie.com"}, hosts


# ------------------------------------------------------------------ the placeholder ships nothing -----------------

@pytest.mark.parametrize("vid", ["PENDING_ID", "", "abc", "er9fKRlidHA\"><x", "er9fKRlidHA1"])
def test_a_placeholder_or_bad_id_renders_nothing(vid):
    assert pages.demo_film_html(vid) == ""


def test_with_the_placeholder_the_home_page_has_no_film_and_no_link(client, monkeypatch):
    monkeypatch.setattr(pages, "DEMO_YOUTUBE_ID", "PENDING_ID")
    html = client.get("/").text
    assert 'id="demo-film"' not in html and "youtube" not in html.lower() and "PENDING_ID" not in html
    assert "{{" not in html and 'id="film"' in html                    # the hero film stays, no marker left
    assert pages.demo_film_html(VIDEO_ID) and pages.demo_film_html() == ""


# ------------------------------------------------------------------ the policy -----------------------------------

def test_frame_src_is_on_the_home_page_only(client):
    home = client.get("/").headers["content-security-policy"]
    assert home.count("frame-src") == 1 and FRAME_SRC + ";" in home
    # nothing else changes: without frame-src and with the start page's connect-src it is every other page's policy
    src = home.split("connect-src ", 1)[1].split(";", 1)[0]
    plain = client.get("/start").headers["content-security-policy"]
    assert home.replace("; " + FRAME_SRC, "").replace("connect-src " + src, "connect-src 'self'") == plain
    for path in ("/start", "/check", "/docs", REPLAY_PAGE, "/privacy", "/pricing", "/it", "/blog", "/cookies", "/no-such-page"):
        csp = client.get(path, headers={"accept": "text/html"}).headers["content-security-policy"]
        assert "frame-src" not in csp and "youtube" not in csp, path
    bad = client.get("/", headers={"host": "bad host!"}).headers["content-security-policy"]
    assert "connect-src 'none'; " + FRAME_SRC + ";" in bad


# ------------------------------------------------------------------ the replay on its docs page ------------------

def test_the_replay_is_on_what_you_can_ask_unchanged(client):
    html = client.get(REPLAY_PAGE).text
    box = re.search(r'<figure class="session".*?</figure>', html, re.S).group(0)
    assert box == pages.replay_html().strip()
    assert html.count('<figure class="session"') == 1
    assert "A replay of Krusgraph's answers" in box and 'class="session-pause" aria-pressed="false"' in box
    assert re.findall(r'class="session-tool">(\w+)<', box) == ["plan_backend", "validate_plan", "create_ontology", "create_semantic_model"]
    assert '<a href="/check">Check my tables</a><a href="/start">Connect to my Fabric</a>' in box and "{{" not in box
    # under the page's heading and its first sentence, before the list of example questions
    assert html.index('<h1 id="what-you-can-ask">') < html.index('<figure class="session"') < html.index("<code>list_workspaces</code>")
    assert html.count('<script src="/static/site.js') == 1                 # the Pause button and the links are site.js's
    # the template is the home page's former box (YT1 moved it; its content is the same)
    tpl = (ROOT / "fabric_backend" / "page_templates" / "session_replay.html").read_text(encoding="utf-8")
    assert tpl.startswith('    <figure class="session" aria-labelledby="session-cap">') and "{{LABEL_CHECK}}" in tpl
    assert "{{HOME_DEMO_FILM}}" in (ROOT / "fabric_backend" / "page_templates" / "home.html").read_text(encoding="utf-8")


def test_the_replay_s_markdown_twin_says_the_four_turns(client):
    md = client.get(REPLAY_PAGE + ".md").text
    assert "**A replay of Krusgraph's answers**, shortened, on synthetic shop data:" in md and "<figure" not in md
    for q in ("How are the tables in my lakehouse connected?", "Check the plan against the data.",
              "Create an ontology from my shop data.", "Build a Power BI model from my lakehouse."):
        assert q in md, q


# ------------------------------------------------------------------ privacy and wording -------------------------

def test_privacy_says_the_film_loads_from_youtube_only_on_play(client):
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", client.get("/privacy").text))
    assert ("The one exception is the demo film on the home page: it is hosted on YouTube, and your browser loads "
            "YouTube's player (from youtube-nocookie.com) only when you press play") in text
    assert "Last updated: 2026-12-14" in text


def test_cookies_says_the_player_loads_only_after_play(client):
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", client.get("/cookies").text))
    assert ("The demo film on the home page is a YouTube player (youtube-nocookie.com) that loads only after you press "
            "play, and YouTube may then store data in your browser under its own terms; before you press play, nothing "
            "is loaded from YouTube.") in text
    assert "everything comes from krusgraph.test, with the one exception in the next point." in text
    assert "Cookie policy, last updated 14 December 2026" in text


def test_the_facade_s_words_keep_the_public_rules(client):
    words = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", _facade(client.get("/").text))).lower()
    for w in ("partner", "certified", "integrated with", "works with", "seamless", "one-click", "the only", "microsoft",
              "faster", "save", "cost"):
        assert w not in words, w
    assert "Microsoft" not in pages.demo_film_html()


# ------------------------------------------------------------------ in a browser ---------------------------------

@pytest.mark.skipif(not _playwright_available(), reason="node + playwright not available")
def test_in_a_browser_a_click_inserts_the_player_and_the_replay_plays_on_its_page(site):
    out = subprocess.run(["node", str(ROOT / "tests" / "yt1_browser.js"), site] + ([CHROMIUM] if CHROMIUM else []),
                         capture_output=True, text=True, timeout=300)
    assert out.returncode == 0, out.stderr[-2000:]
    r = json.loads(out.stdout.strip().splitlines()[-1])
    assert r["errors"] == []
    for w in (375, 1280):
        before, after = r[f"home{w}"]["before"], r[f"home{w}"]["after"]
        assert before["iframes"] == 0 and before["foreign"] == [] and not before["overflow"], before
        assert before["href"] == f"https://www.youtube.com/watch?v={VIDEO_ID}" and before["note"] == NOTE, before
        assert abs(before["width"] / before["height"] - 16 / 9) < 0.02, before
        assert after["iframes"] == 1 and after["url"] == "/" and not after["facade"], after      # the page stays
        assert after["src"] == f"https://www.youtube-nocookie.com/embed/{VIDEO_ID}?autoplay=1" and after["title"] == TITLE, after
        assert after["allow"] == "autoplay; encrypted-media; picture-in-picture" and after["allowfullscreen"], after
        assert after["loading"] == "lazy" and after["referrerpolicy"] == "strict-origin-when-cross-origin", after
        assert abs(after["width"] - before["width"]) <= 2 and abs(after["height"] - before["height"]) <= 2, (before, after)
        assert {u.split("/")[2] for u in after["foreign"]} == {"www.youtube-nocookie.com"}, after
        rp = r[f"replay{w}"]
        assert rp["playing"] == "running" and rp["paused"] == "paused" and rp["button"] == "Play" and rp["pressed"] == "true", rp
