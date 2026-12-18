"""VS1 (29 November 2026): the four vision films at the top of the docs page "Vision" (/docs/why/vision), under a
one-line intro and the heading "The vision in four films", in order: 1. Data is a business question, 2. A golden record
you can prove (the golden record film of GR2, the same files, not a copy), 3. Build only what the question needs (HERO1; it was "Far more with far less"), 4. Why we do this.
Each player follows GR2's pattern: native controls, playsinline, no autoplay, preload="none" (four players on one page:
only the posters load before a play), a poster, the WebVTT track offered but not on by default (the captions are burned
in), a download fallback, an aria-label naming the AI voice and music and the note as a figcaption. The page's text
below the films is kept."""
import hashlib
import html as _html
import re

import pytest
from starlette.testclient import TestClient

from fabric_backend import pages, server

PAGE = "/docs/why/vision"
MEDIA = pages.HERE / "static" / "media"
NOTE = "A vision of where Krusgraph is going. Made with AI. Synthetic data."
TITLES = ["1. Data is a business question", "2. A golden record you can prove", "3. Build only what the question needs",
          "4. Why we do this"]
NEW = ("business", "less-waste", "purpose")
# the VTT of each new film: its cue count and lines it must carry (converted from the film's SRT)
CUES = {"business": (12, ("Data is a business question,", "You ask. It proves. You decide.", "Krusgraph. Count first.")),
        "less-waste": (13, ("far more with far less.", "Then it builds only that.", "Krusgraph. Count first.")),
        "purpose": (11, ("Why do we do this?", "That's our purpose.", "Krusgraph. Count first."))}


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


def _films(art: str) -> list[str]:
    return re.findall(r'<div class="vs-film" id="[^"]+">.*?</figure>\s*</div>', art, re.S)


def test_the_page_is_vision_in_the_why_group():
    assert any(p["path"] == PAGE and p["title"] == "Vision" and p["group"] == "Why" for p in pages.docs_pages())


def test_the_intro_the_heading_and_four_films_in_order_above_the_existing_text(client):
    r = client.get(PAGE)
    assert r.status_code == 200
    art = _article(r.text)
    assert art.count("<video") == 4 and r.text.count("<video") == 4
    order = [art.index('<h1 id="vision">'), art.index(f'<p class="vs-films-intro">{pages.VISION_FILMS_INTRO}</p>'),
             art.index('<h2 id="the-vision-in-four-films">The vision in four films</h2>')]
    order += [art.index(f'<h3 class="vs-film-h">{t}</h3>') for t in TITLES]
    order += [art.index('class="cx-v-card cx-v-now"'), art.index('<h2 id="where-krusgraph-is-heading">')]
    assert order == sorted(order), order
    assert [f["title"] for f in pages.VISION_FILMS] == TITLES
    films = _films(art)
    assert len(films) == 4
    for f, block in zip(pages.VISION_FILMS, films):
        line = re.search(r'<p class="vs-film-line">(.*?)</p>', block).group(1)
        assert line == f["line"] and len(re.findall(r"[.!?](?:\s|$)", line)) == 1, line     # one line under the heading
    # the section is in "On this page"; the films' headings are not (they have no id)
    otp = re.search(r'<aside class="docs-otp">.*?</aside>', r.text, re.S).group(0)
    assert '<a href="#the-vision-in-four-films">The vision in four films</a>' in otp and "Data is a business" not in otp


def test_each_player_follows_the_pattern(client):
    art = _article(client.get(PAGE).text)
    for f, block in zip(pages.VISION_FILMS, _films(art)):
        video = re.search(r"<video\b[^>]*>", block).group(0)
        for attr in ("controls", 'preload="none"', "playsinline", 'width="1920"', 'height="1080"',
                     f'poster="{f["poster"]}"', f'aria-label="{f["label"]}"'):
            assert attr in video, (f["id"], attr)
        assert "AI-generated voice and music" in f["label"]
        assert "autoplay" not in video and "muted" not in video and " loop" not in video
        assert f'<source src="{f["mp4"]}" type="video/mp4">' in block
        track = re.search(r"<track\b[^>]*>", block).group(0)
        assert track == f'<track kind="captions" srclang="en" label="English" src="{f["vtt"]}">'   # not on by default
        assert f'<a href="{f["mp4"]}">Download it as MP4</a>' in block
        assert f'<figcaption class="muted tiny so-film-note">{NOTE}</figcaption>' in block
    assert pages.VISION_FILMS_NOTE == NOTE
    assert "<iframe" not in art and "autoplay" not in art and 'preload="metadata"' not in art and 'preload="auto"' not in art


def test_the_media_urls_are_the_named_files_and_film_2_reuses_the_golden_record(client):
    art = _article(client.get(PAGE).text)
    want = [(f"/static/media/krusgraph-vision-{n}.mp4", f"/static/media/krusgraph-vision-{n}-poster.webp",
             f"/static/media/krusgraph-vision-{n}.en.vtt") for n in NEW]
    want.insert(1, (pages.GOLDEN_FILM_MP4, pages.GOLDEN_FILM_POSTER, pages.GOLDEN_FILM_VTT))
    for (mp4, poster, vtt), block in zip(want, _films(art)):
        urls = re.findall(r'(?:src|href|poster)="([^"]+)"', block)
        assert set(urls) == {mp4, poster, vtt}, urls
    assert pages.VISION_FILMS[1]["label"] == pages.GOLDEN_FILM_LABEL
    # no second copy of the golden record film in static/media
    digest = hashlib.sha256((MEDIA / "krusgraph-golden-record.mp4").read_bytes()).hexdigest()
    same = [p.name for p in MEDIA.glob("*.mp4") if hashlib.sha256(p.read_bytes()).hexdigest() == digest]
    assert same == ["krusgraph-golden-record.mp4"], same
    assert not list(MEDIA.glob("krusgraph-vision-golden*")) and not list(MEDIA.glob("krusgraph-vision2*"))


def test_the_new_files_are_served_small_and_ready_to_stream(client):
    for n in NEW:
        for name, kind in ((f"krusgraph-vision-{n}.mp4", "video/mp4"), (f"krusgraph-vision-{n}-poster.webp", "image/webp"),
                           (f"krusgraph-vision-{n}.en.vtt", "text/vtt")):
            r = client.get(f"/static/media/{name}", headers={"Range": "bytes=0-1023"})
            assert r.status_code in (200, 206) and r.headers["content-type"].startswith(kind), name
        mp4 = MEDIA / f"krusgraph-vision-{n}.mp4"
        assert mp4.stat().st_size < 5 * 1024 * 1024, n                      # the masters copied unchanged, 3.4 to 4.8 MB
        assert (MEDIA / f"krusgraph-vision-{n}-poster.webp").stat().st_size < 150 * 1024, n
        head = mp4.read_bytes()[:64 * 1024]
        assert 0 <= head.find(b"moov") < head.find(b"mdat"), n               # faststart: metadata first
        assert (MEDIA / f"krusgraph-vision-{n}-poster.webp").read_bytes()[8:12] == b"WEBP"


@pytest.mark.parametrize("name", NEW)
def test_the_vtt_tracks_are_converted_from_the_srt(client, name):
    vtt = client.get(f"/static/media/krusgraph-vision-{name}.en.vtt").text
    cues = re.findall(r"^(\d\d:\d\d:\d\d\.\d{3}) --> (\d\d:\d\d:\d\d\.\d{3})$", vtt, re.M)
    count, lines = CUES[name]
    assert vtt.startswith("WEBVTT\n\n") and len(cues) == count and vtt.count(" --> ") == count
    assert "," not in "".join(a + b for a, b in cues)
    assert not re.search(r"^\d+$", vtt, re.M)                                # no SRT cue numbers left
    assert all(a < b for a, b in cues) and all(cues[i][1] <= cues[i + 1][0] for i in range(count - 1))
    for said in lines:
        assert said in vtt, said


def test_the_films_are_only_on_this_page(client):
    for x in pages.docs_pages():
        h = client.get(x["path"]).text
        assert (h.count("krusgraph-vision-") > 0) == (x["path"] == PAGE), x["path"]
    for path in ("/", "/docs", "/docs/why", "/start"):
        assert "krusgraph-vision-" not in client.get(path).text, path


def test_the_intro_and_films_do_not_become_the_description(client):
    desc = _html.unescape(re.search(r'<meta name="description" content="([^"]*)"', client.get(PAGE).text).group(1))
    assert desc == "A sketch of the app we are drawing toward: Where Krusgraph is heading."


def test_the_existing_text_is_kept_below(client):
    text = _text(_article(client.get(PAGE).text))
    for kept in ("One place for your Fabric data. Proof at every step.", "Next and Vision are direction, not current features.",
                 "A sketch of the app we are drawing toward", "Where Krusgraph is heading"):
        assert kept in text and text.index(kept) > text.index("4. Why we do this"), kept


def test_the_markdown_twin_names_the_four_films(client):
    md = client.get(PAGE + ".md").text
    assert md.index("The vision in four films") < md.index("One place for your Fabric data")
    urls = re.findall(r"\]\((/static/media/[^)]+\.mp4)\)", md)
    assert urls == [f["mp4"] for f in pages.VISION_FILMS], urls
    assert NOTE in md


def test_one_column_rules_in_the_stylesheet():
    css = (pages.STATIC_DIR / "site.css").read_text()
    block = css[css.index(".vs-films{"):]
    block = block[:block.index("\n/*")] if "\n/*" in block else block
    assert "grid-template-columns" not in block and "column-count" not in block     # one column at every width
