"""MIGDOCS1 (17 December 2026): the docs page "Krusgraph for migration" with two English explainer films, "Krusgraph,
explained simply" and "How an ERP project can use Krusgraph". Each film is a native <video> with visible controls, no
autoplay, preload="none", a poster and an English captions track, followed by its transcript read from the track
(docs/ACCESSIBILITY.md, "Films on the site"). The captions are not burned into these films, so the track is on by
default. The page frames everything as how a migration project can use Krusgraph: no customer, no ERP vendor, no claim
of a real project, no time, speed, savings or cost claim and none of the banned words."""
import html as _html
import re
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from fabric_backend import pages, server

PAGE = "/docs/concepts/krusgraph-for-migration"
MEDIA = Path(pages.__file__).parent / "static" / "media"
MB = 1024 * 1024
SLUGS = ["explained", "erp-project"]
BANNED = ("proven", "the only", "seamless", "one-click", "one click", "certified", "partner", "official",
          "integrated with", "works with")
# no ERP vendor, no customer, no claim of a real project, no time, speed, savings or cost claim, no price
NOT_SAID = ("sap", "oracle", "dynamics", "netsuite", "infor", "workday", "monitor erp", "customer case", "pilot",
            "faster", "minutes", "hours", "weeks", "save ", "saves", "savings", "cost", "price", "€", "$", "kr ",
            "was used in", "we helped", "in production at")


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    monkeypatch.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    with TestClient(server.build_app()) as c:
        yield c


def _article(h: str) -> str:
    return h[h.index('<article class="prose docs">'):h.index("</article>")]


def _text(h: str) -> str:
    return _html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h)))


def _films(art: str) -> list[tuple[str, str]]:
    return re.findall(r'<div class="mig-film" id="film-migration-([a-z-]+)">(.*?)\n</div>', art, re.S)


def test_the_page_renders_under_how_it_works(client):
    assert PAGE in [x["path"] for x in pages.docs_pages()]
    r = client.get(PAGE)
    assert r.status_code == 200
    assert '<h1 id="krusgraph-for-migration">Krusgraph for migration</h1>' in r.text
    assert "<title>Krusgraph for migration — Krusgraph docs</title>" in r.text
    desc = _html.unescape(re.search(r'<meta name="description" content="([^"]*)"', r.text).group(1))
    assert desc.startswith("How a migration project, such as a move to a new ERP system, can use Krusgraph")
    assert client.get(PAGE + ".md").status_code == 200


def test_the_docs_index_and_menu_link_it(client):
    index = client.get("/docs").text
    kids = re.search(r'<nav class="docs-children" aria-label="All docs pages">(.*?)</nav>', index, re.S).group(1)
    assert f'<a href="{PAGE}">Krusgraph for migration</a>' in kids
    assert f'<a href="{PAGE}">Krusgraph for migration</a>' in client.get("/docs/concepts").text
    menu = re.search(r'<nav class="docs-menu" aria-label="Docs">(.*?)</nav>', client.get(PAGE).text, re.S).group(1)
    assert f'href="{PAGE}"' in menu
    assert f'href="{PAGE}"' in client.get(pages.VIDEOS_PAGE).text           # the Videos page lists it
    assert PAGE in client.get("/sitemap.xml").text


def test_both_films_follow_the_accessibility_rules(client):
    art = _article(client.get(PAGE).text)
    films = _films(art)
    assert [s for s, _ in films] == SLUGS
    assert art.index("<h1") < art.index('id="film-migration-explained"') < art.index('id="film-migration-erp-project"') \
        < art.index('id="how-a-migration-project-can-use-it"')
    for slug, block in films:
        f = pages.MIG_FILM[slug]
        video = re.search(r"<video\b[^>]*>", block).group(0)
        for attr in ("controls", 'preload="none"', "playsinline", f'poster="{f["poster"]}"',
                     f'aria-label="{_html.escape(f["aria"])}"'):
            assert attr in video, (slug, attr)
        assert "autoplay" not in video and "muted" not in video and " loop" not in video
        assert f'<source src="{f["mp4"]}" type="video/mp4">' in block
        track = re.search(r"<track\b[^>]*>", block).group(0)
        assert track == f'<track kind="captions" srclang="en" label="English" src="{f["vtt"]}" default>', slug
        assert f'<a href="{f["mp4"]}">Download it as MP4</a>' in block
        assert "Made with AI" in f["note"] and "not affiliated with Microsoft" in f["note"]
        urls = set(re.findall(r'(?:src|href|poster)="([^"]+)"', block))
        assert urls == {f["mp4"], f["poster"], f["vtt"]}, urls
    assert "<iframe" not in art and "autoplay" not in art and 'preload="auto"' not in art and 'preload="metadata"' not in art


def test_each_film_is_followed_by_its_transcript(client):
    art = _article(client.get(PAGE).text)
    for slug, block in _films(art):
        f = pages.MIG_FILM[slug]
        assert block.index("</video>") < block.index('<details class="mig-film-tr" open>')
        tr = re.search(r'<details class="mig-film-tr" open><summary>Transcript: [^<]+</summary><p>(.*?)</p></details>',
                       block, re.S).group(1)
        assert _html.unescape(tr) == pages.film_transcript(f["vtt"])
        for line in pages.vtt_text(f["vtt"]):
            assert line in _html.unescape(tr), line
    tr = _text(art)
    assert "This is Krusgraph, explained simply." in tr and "Loose notes in, checked connections out." in tr
    assert "Here is how an ERP project can use Krusgraph." in tr and "Which orders have no customer?" in tr


def test_the_files_are_served_small_and_ready_to_stream(client):
    for slug in SLUGS:
        f = pages.MIG_FILM[slug]
        for url, kind in ((f["mp4"], "video/mp4"), (f["poster"], "image/webp"), (f["vtt"], "text/vtt")):
            r = client.get(url, headers={"Range": "bytes=0-1023"})
            assert r.status_code in (200, 206) and r.headers["content-type"].startswith(kind), url
        mp4 = MEDIA / Path(f["mp4"]).name
        assert mp4.stat().st_size < 6 * MB, slug                              # 4.1 and 4.6 MB, copied unchanged
        head = mp4.read_bytes()[:64 * 1024]
        assert head[4:8] == b"ftyp" and 0 <= head.find(b"moov") < 1024             # faststart: metadata first
        poster = MEDIA / Path(f["poster"]).name
        assert poster.stat().st_size < 150 * 1024 and poster.read_bytes()[8:12] == b"WEBP", slug
        vtt = (MEDIA / Path(f["vtt"]).name).read_text(encoding="utf-8")
        cues = re.findall(r"^(\d\d:\d\d:\d\d\.\d{3}) --> (\d\d:\d\d:\d\d\.\d{3})$", vtt, re.M)
        assert vtt.startswith("WEBVTT\n\n") and len(cues) == vtt.count(" --> ") >= 20
        assert not re.search(r"^\d+$", vtt, re.M)                             # no SRT cue numbers
        assert all(a < b for a, b in cues) and all(cues[i][1] <= cues[i + 1][0] for i in range(len(cues) - 1))
        assert cues[-1][1] <= ("00:01:30.300" if slug == "explained" else "00:01:46.700")   # within the film
    assert not [p.name for p in MEDIA.glob("krusgraph-migration-*") if re.search(r"sap|microsoft|stina", p.name)]


def test_the_section_says_what_the_films_say(client):
    art = _article(client.get(PAGE).text)
    sec = _text(art[art.index('id="how-a-migration-project-can-use-it"'):art.index('id="what-it-does-not-do"')])
    for said in ("Read the tables in OneLake", "Propose keys and links by fixed rules", "Count each proposal against the rows",
                 "Show what does not match", "A person decides", "Re-run the checks after each load and compare",
                 "Show the join path with SQL", "A Fabric data agent testers can ask", "A dry run before any build",
                 "Your own sign-in and permissions", "plan_backend", "validate_plan", "join_path", "create_data_agent",
                 "Creating a data agent is experimental"):
        assert said in sec, said
    links = set(re.findall(r'href="(/[^"#]*)', art))
    assert {"/docs/get-started", "/docs/get-started/connect"} <= links
    for href in links:
        assert client.get(href, follow_redirects=False).status_code == 200, href


def test_no_banned_words_vendor_or_claims(client):
    h = client.get(PAGE).text
    own = re.sub(r'<nav class="docs-pager".*?</nav>', " ", _article(h), flags=re.S)   # the pager names the next page
    text = _text(own).lower()
    md = client.get(PAGE + ".md").text.lower()
    md = md[:md.index("open source (mit), independent")]                    # before where-it-is-on-the-site links
    for body in (text, md):
        assert not [w for w in BANNED if w in body], [w for w in BANNED if w in body]
        assert not [w for w in NOT_SAID if w in body], [w for w in NOT_SAID if w in body]
        assert "stina" not in body
    from test_site import SALES
    assert not [w for w in SALES if w in text]
    assert "open source (mit), independent and not affiliated with microsoft" in text
    footer = _text(h[h.rindex("<footer"):]).lower()
    assert "not affiliated with microsoft" in footer or "not affiliated" in text
