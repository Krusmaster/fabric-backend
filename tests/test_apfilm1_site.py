"""APFILM1 (20 December 2026): the Krusgraph app film on the home page, directly under the flow diagram (HOME_OFFERING),
and first on the docs page "Videos". The DV1 player pattern: native controls, playsinline, preload="none", a poster,
the English track offered (not default: the captions are burned in), a download fallback. "Fabric 2.0" is said to be
Krusgraph's own name, Krusgraph is said to be independent and not a Microsoft product. APP2: the line under the film
follows APMKT1's switch (closed test and no /app link when off; open, with /app linked, when on: tests/test_app2_*)."""
import re

import pytest
from starlette.testclient import TestClient

from fabric_backend import pages, server, ways_in

MEDIA = pages.HERE / "static" / "media"
MB = 1024 * 1024
VIDEOS = "/docs/get-started/videos"


@pytest.fixture(scope="module")
def client():
    mp = pytest.MonkeyPatch()
    mp.setenv("PRODUCT_NAME", "Krusgraph")
    mp.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    with TestClient(server.build_app()) as c:
        yield c
    mp.undo()


def _player(block: str) -> None:
    video = re.search(r"<video([^>]*)>", block).group(1)
    for attr in (" controls", " playsinline", ' preload="none"', ' width="1920"', ' height="1080"',
                 f' poster="{pages.APP_FILM_POSTER}"', ' aria-label="The Krusgraph app: a film on the sample shop in the app'):
        assert attr in video, attr
    assert "autoplay" not in video and "muted" not in video
    assert f'<source src="{pages.APP_FILM_MP4}" type="video/mp4">' in block
    assert f'<track kind="captions" srclang="en" label="English" src="{pages.APP_FILM_VTT}">' in block
    assert f'<a href="{pages.APP_FILM_MP4}">Download it as MP4</a>' in block
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", block))
    assert "Fabric 2.0 is our name for intent-driven data engineering" in text
    assert "Krusgraph is independent and not a Microsoft product." in text
    if ways_in.app_open():          # APP2: with APMKT1's switch on (the default) the line under the film links /app
        assert ways_in.APP_ON in text and ways_in.FILM_THEN in text
        assert ('href="/app"' in block) is ways_in.app_linked()        # linked where /app has its Entra sign-in
    else:
        assert "The Krusgraph app is in a closed test: ask to try it ." in text or "closed test: ask to try it" in text
        assert 'href="/app"' not in block


def test_the_files_exist_and_are_small():
    for url, limit in ((pages.APP_FILM_MP4, 12 * MB), (pages.APP_FILM_VERTICAL, 12 * MB), (pages.APP_FILM_POSTER, 200 * 1024), (pages.APP_FILM_VTT, 16 * 1024)):
        p = MEDIA / url.rsplit("/", 1)[1]
        assert p.is_file() and 0 < p.stat().st_size <= limit, url
    head = (MEDIA / "krusgraph-app-film-en.mp4").read_bytes()[:64 * 1024]
    assert head.find(b"moov") != -1 and (head.find(b"mdat") == -1 or head.find(b"moov") < head.find(b"mdat"))   # faststart
    assert (MEDIA / "krusgraph-app-film-en-poster.webp").read_bytes()[8:12] == b"WEBP"
    vtt = (MEDIA / "krusgraph-app-film-en.vtt").read_text(encoding="utf-8")
    assert vtt.startswith("WEBVTT") and "We call it Fabric 2.0" in vtt


def test_the_home_page_has_the_film_directly_under_the_flow_diagram(client):
    h = client.get("/").text
    offering_end = h.index("</section>", h.index('<section class="wrap offering" id="offering"'))
    film = h.index('<section class="wrap app-film" id="app-film"')
    assert offering_end < film and h[offering_end + len("</section>"):film].strip() == ""     # nothing in between
    assert film < h.index('id="paths"')
    block = h[film:h.index("</section>", film)]
    assert '<h2 id="app-film-h">The Krusgraph app</h2>' in block
    _player(block)


def test_the_media_is_served(client):
    for url, ctype in ((pages.APP_FILM_POSTER, "image/webp"), (pages.APP_FILM_VTT, "text/vtt")):
        r = client.get(url)
        assert r.status_code == 200 and r.headers["content-type"].startswith(ctype), url
    for url in (pages.APP_FILM_MP4, pages.APP_FILM_VERTICAL):          # the vertical copy is served for posts, not embedded
        r = client.get(url, headers={"Range": "bytes=0-99"})
        assert r.status_code in (200, 206) and r.headers["content-type"].startswith("video/mp4"), url


def test_the_videos_page_shows_the_film_first_with_its_transcript(client):
    h = client.get(VIDEOS).text
    art = h[h.index('<article class="prose docs">'):h.index("</article>")]
    i = art.index('<div class="dv-film app-film-docs" id="app-film">')
    assert i < art.index("Krusgraph for Fabric is in public preview.")
    block = art[i:art.index("\n</div>", i)]
    _player(block)
    assert f"{pages.APP_FILM_SECONDS} seconds." in block and f'<a href="{pages.APP_FILM_VTT}">Captions (WebVTT)</a>' in block
    tr = re.search(r"<summary>Transcript: The Krusgraph app</summary><p>(.*?)</p>", block, re.S)
    assert tr and "intent-driven data engineering" in tr.group(1)
    md = client.get(VIDEOS + ".md").text
    assert "/static/media/krusgraph-app-film-en.mp4" in md and "Fabric 2.0 is our name" in md


def test_the_words_follow_the_rules():
    words = " ".join((pages.APP_FILM_LINE, pages.APP_FILM_NOTE, pages.APP_FILM_LABEL, pages.APP_FILM_TITLE,
                      pages.film_transcript(pages.APP_FILM_VTT))).lower()
    for bad in ("fast", "quick", "in minutes", "saves", "proven", "seamless", "one-click", "the only", "self-learning",
                "verified", "official", "integrated with", "works with", "partner", "certified", "stores nothing",
                "lovable", "price"):
        assert bad not in words, bad
