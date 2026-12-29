"""GR2 (29 November 2026): the golden record vision film (one customer in a CRM, an ERP and master data; 45 s, 16:9,
synthetic example, AI voice and music) at the top of the docs page "Match records across systems" (GR1), in the pattern
of ON3 and MF2: native controls, playsinline, no autoplay, preload="none", a poster, the WebVTT track offered but not on
by default (the captions are burned in), a download fallback and the note as a figcaption. The page says, in customer
words, that the tool is not yet switched on in the hosted service; the operator's setting stays in a smaller note."""
import html as _html
import re

import pytest
from starlette.testclient import TestClient

from fabric_backend import pages, server

PAGE = "/docs/explore-and-check/match-records-across-systems"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    monkeypatch.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    with TestClient(server.build_app()) as c:
        yield c


def _article(html: str) -> str:
    return html[html.index('<article class="prose docs">'):html.index("</article>")]


def _text(html: str) -> str:
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", html))).strip()


def test_the_page_is_where_the_docs_put_it():
    assert any(p["path"] == PAGE and p["title"] == "Match records across systems" for p in pages.docs_pages())


def test_the_film_is_at_the_top_with_its_intro_poster_captions_and_note(client):
    r = client.get(PAGE)
    assert r.status_code == 200
    html = r.text
    art = _article(html)
    assert art.count("<video") == 1 and html.count("<video") == 1
    assert art.index('<h1 id="match-records-across-systems">') < art.index('<p class="gr-film-intro">') \
        < art.index('<figure class="so-film gr-film" id="golden-record-film">') < art.index("<video") \
        < art.index("The same customer often sits in several systems")
    assert f'<p class="gr-film-intro">{pages.GOLDEN_FILM_INTRO}</p>' in art
    assert pages.GOLDEN_FILM_INTRO == "Where this is heading: a golden record you can prove."
    video = re.search(r"<video\b[^>]*>", art).group(0)
    for attr in ("controls", 'preload="none"', "playsinline", 'width="1920"', 'height="1080"',
                 f'poster="{pages.GOLDEN_FILM_POSTER}"', f'aria-label="{pages.GOLDEN_FILM_LABEL}"'):
        assert attr in video, attr
    assert "AI-generated voice and music" in pages.GOLDEN_FILM_LABEL
    assert "autoplay" not in video and "muted" not in video and " loop" not in video
    assert f'<source src="{pages.GOLDEN_FILM_MP4}" type="video/mp4">' in art
    # captions burned in: the track is offered, not on by default (as ON3 and MF2 found, Chromium drew each line twice)
    assert f'<track kind="captions" srclang="en" label="English" src="{pages.GOLDEN_FILM_VTT}">' in art
    assert "default" not in re.search(r"<track\b[^>]*>", art).group(0)
    assert f'<a href="{pages.GOLDEN_FILM_MP4}">Download it as MP4</a>' in art
    assert ('<figcaption class="muted tiny so-film-note">A vision of where Krusgraph is going. Made with AI. '
            'Synthetic data.</figcaption>') in art
    assert "<iframe" not in html
    urls = re.findall(r'(?:src|href|poster)="([^"]+)"',
                      re.search(r'<figure class="so-film gr-film".*?</figure>', art, re.S).group(0))
    assert urls and all(u.startswith("/static/media/krusgraph-golden-record") for u in urls), urls


def test_the_intro_and_the_film_do_not_become_the_description(client):
    # the intro has a class and the note is a figcaption, so the description is chosen as before the film
    desc = _html.unescape(re.search(r'<meta name="description" content="([^"]*)"', client.get(PAGE).text).group(1))
    assert "Where this is heading" not in desc and "Made with AI" not in desc and "browser cannot play" not in desc


def test_the_film_files_are_served_small_and_ready_to_stream(client):
    for path, kind in ((pages.GOLDEN_FILM_MP4, "video/mp4"), (pages.GOLDEN_FILM_POSTER, "image/webp"),
                       (pages.GOLDEN_FILM_VTT, "text/vtt")):
        r = client.get(path, headers={"Range": "bytes=0-1023"})
        assert r.status_code in (200, 206) and r.headers["content-type"].startswith(kind), path
    media = pages.HERE / "static" / "media"
    mp4 = media / "krusgraph-golden-record.mp4"
    assert mp4.stat().st_size < 4 * 1024 * 1024
    assert (media / "krusgraph-golden-record-poster.webp").stat().st_size < 150 * 1024
    head = mp4.read_bytes()[:64 * 1024]
    assert 0 <= head.find(b"moov") < head.find(b"mdat")                     # faststart: metadata first
    vtt = client.get(pages.GOLDEN_FILM_VTT).text
    cues = re.findall(r"[\d:.,]+ --> [\d:.,]+", vtt)
    assert vtt.startswith("WEBVTT\n") and len(cues) == 13 and "," not in "".join(cues)
    for said in ("One customer. Three systems.", "Krusgraph counts.", "Krusgraph. Count first."):
        assert said in vtt, said


def test_the_film_is_only_on_this_page(client):
    # VS1: and on "Vision", as film 2 of "The vision in four films" (tests/test_vs1_vision_films.py), the same file
    for x in pages.docs_pages():
        n = client.get(x["path"]).text.count("krusgraph-golden-record.mp4")
        assert (n > 0) == (x["path"] in (PAGE, "/docs/why/vision")), x["path"]


def test_availability_in_customer_words_and_the_setting_in_a_note(client):
    text = _text(_article(client.get(PAGE).text))
    assert "Not yet switched on in the hosted service; available in a pilot on request." in text
    assert "For operators: the tool is registered only when the setting KRUSGRAPH_MATCH_RECORDS=1 is set." in text
    assert "registered only when the operator sets" not in text
    for claim in ("No fuzzy matching", "No merge", "Unit-tested on the synthetic set"):  # what the tool claims is unchanged
        assert claim in text, claim
    for claim in ("run live", "live run", "verified live", "tested live", "has run against Fabric", "has run in Fabric"):
        assert claim.lower() not in text.lower(), claim                              # and the page claims no live run


def test_the_markdown_twin_names_the_film(client):
    md = client.get(PAGE + ".md").text
    assert "/static/media/krusgraph-golden-record.mp4" in md and "Made with AI. Synthetic data." in md
