"""MF1 (27 November 2026): "Why Krusgraph", the founder's short manifesto, at /docs/why. It is the first part of the docs
after the overview (a "##" section of page_templates/DOCS.md, its address in pages.DOCS_PATHS), so the docs index, the
menu, llms.txt and the sitemap list it the usual way. The text is the founder's, as written; under it a calm "See it"
row with three links. The place for its film is at the top and renders nothing until static/media has the film; MF2
(29 November 2026) added the film (voice Lucy), so the page now shows it with its poster, captions track and note."""
import html as _html
import re

import pytest
from starlette.testclient import TestClient

from fabric_backend import pages, server

PAGE = "/docs/why"
BELIEF = "We believe data work should start with what's true, not with what someone guessed."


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


def test_the_page_renders_first_after_the_overview(client):
    ps = pages.docs_pages()
    assert [x["path"] for x in ps[:3]] == ["/docs", PAGE, "/docs/why-krusgraph"]
    assert pages.DOCS_GROUPS[1] == "Why"                            # DS1: the menu group "Why"; the page keeps its title
    r = client.get(PAGE)
    assert r.status_code == 200
    assert '<h1 id="why-krusgraph">Why Krusgraph</h1>' in r.text
    assert "<title>Why Krusgraph — Krusgraph docs</title>" in r.text
    desc = re.search(r'<meta name="description" content="([^"]*)"', r.text).group(1)
    assert _html.unescape(desc) == BELIEF


def test_the_belief_line_count_first_and_the_text_as_written(client):
    art = _article(client.get(PAGE).text)
    # DS1: the belief is the first section, a plain <p> that site.css sizes (and the page's description)
    assert f'<section class="mf-sec mf-hero">\n<p><strong>{_html.escape(BELIEF, quote=False)}</strong></p>' in art
    assert '<p class="mf-sign"><strong>Krusgraph. Count first.</strong></p>' in art
    t = _text(art)
    for s in ("We think that is the wrong order.", "So we do it the other way around.",
              "We count before we build. Every key and every link is checked against your rows.",
              "We show our work. Every rule, every number, every reason.",
              "We say so when we don't know. What the rows can't prove, we hand to you instead of guessing.",
              "You decide. Nothing is created or changed without your yes, and nothing is deleted.",
              "We check what we built. Read back from Fabric, compared with the plan, counted again.",
              "We believe people should spend their time deciding, not double-checking.",
              "We believe trust is earned with numbers, not promises.",
              "We just happen to make it for Microsoft Fabric."):
        assert s in t, s
    assert art.count('class="logo-mark"') == 1                      # one small mark at the end, no mascots
    assert "mascot" not in art


def test_the_see_it_row_links_three_pages_that_answer(client):
    art = _article(client.get(PAGE).text)
    row = re.search(r'<nav class="mf-see" aria-label="See it">(.*?)</nav>', art, re.S).group(1)
    hrefs = [_html.unescape(h) for h in re.findall(r'href="([^"]+)"', row)]
    assert hrefs == ["/check?example=sample&guide=1", "/docs/build-from-a-plan/shared-ontology", "/start"]
    for h in hrefs:
        assert client.get(h).status_code == 200, h
    assert 'class="btn' not in row


def test_linked_from_the_docs_index_and_the_menu(client):
    index = client.get("/docs").text
    kids = re.search(r'<nav class="docs-children" aria-label="All docs pages">(.*?)</nav>', index, re.S).group(1)
    assert f'<a class="docs-group" href="{PAGE}">Why</a>' in kids              # DS1: the group "Why" opens on it
    assert f'<a href="{PAGE}">Why Krusgraph</a>' in _article(index)        # the overview's own "Why" links it
    menu = re.search(r'<nav class="docs-menu"[^>]*>(.*?)</nav>', index, re.S).group(1)
    hrefs = re.findall(r'href="([^"#]+)"', menu)
    assert hrefs.index(PAGE) == hrefs.index("/docs") + 1
    page = client.get(PAGE).text
    assert f'href="{PAGE}" aria-current="page"' in page


def test_the_overviews_own_why_anchor_stays_on_the_overview():
    assert "why-krusgraph" not in pages.docs_anchors()            # /docs#why-krusgraph is the overview's "Why"


def test_the_film_is_at_the_top_with_its_poster_captions_and_note(client):
    # MF2: the manifesto film (voice Lucy) is in static/media, so the place at the top now shows it, the ON3 pattern
    html = client.get(PAGE).text
    art = _article(html)
    assert art.count("<video") == 1 and html.count("<video") == 1
    assert art.index('<h1 id="why-krusgraph">') < art.index('<figure class="so-film mf-film" id="why-film">') \
        < art.index("<video") < art.index('<section class="mf-sec mf-hero">')
    video = re.search(r"<video\b[^>]*>", art).group(0)
    for attr in ("controls", 'preload="none"', "playsinline", 'width="1920"', 'height="1080"',
                 f'poster="{pages.WHY_FILM_POSTER}"', f'aria-label="{pages.WHY_FILM_LABEL}"'):
        assert attr in video, attr
    assert "autoplay" not in video and "muted" not in video and " loop" not in video   # nothing keeps the network busy
    assert 'preload="auto"' not in art and 'preload="metadata"' not in art    # only the poster loads before play
    assert f'<source src="{pages.WHY_FILM_MP4}" type="video/mp4">' in art
    # the film has its captions burned in; as on ON3 the track is offered, not on by default (Chromium drew each twice)
    assert f'<track kind="captions" srclang="en" label="English" src="{pages.WHY_FILM_VTT}">' in art
    assert f'<a href="{pages.WHY_FILM_MP4}">Download it as MP4</a>' in art
    assert '<figcaption class="muted tiny so-film-note">Made with AI. Synthetic data.</figcaption>' in art
    assert "<iframe" not in html
    urls = re.findall(r'(?:src|href|poster)="([^"]+)"', re.search(r'<figure class="so-film mf-film".*?</figure>',
                                                                   art, re.S).group(0))
    assert urls and all(u.startswith("/static/media/krusgraph-why") for u in urls), urls


def test_the_film_files_are_served_small_and_ready_to_stream(client):
    for path, kind in ((pages.WHY_FILM_MP4, "video/mp4"), (pages.WHY_FILM_POSTER, "image/webp"),
                       (pages.WHY_FILM_VTT, "text/vtt")):
        r = client.get(path, headers={"Range": "bytes=0-1023"})
        assert r.status_code in (200, 206) and r.headers["content-type"].startswith(kind), path
    media = pages.HERE / "static" / "media"
    mp4 = media / "krusgraph-why.mp4"
    assert mp4.stat().st_size < 4 * 1024 * 1024
    assert (media / "krusgraph-why-poster.webp").stat().st_size < 150 * 1024
    head = mp4.read_bytes()[:64 * 1024]
    assert 0 <= head.find(b"moov") < head.find(b"mdat")                     # faststart: metadata first
    vtt = client.get(pages.WHY_FILM_VTT).text
    cues = re.findall(r"[\d:.,]+ --> [\d:.,]+", vtt)
    assert vtt.startswith("WEBVTT\n") and len(cues) == 12 and "," not in "".join(cues)
    for said in ("We show our work.", "Nothing is created without your yes.", "Krusgraph. Count first."):
        assert said in vtt, said


def test_the_film_is_only_on_this_page(client):
    for x in pages.docs_pages():
        n = client.get(x["path"]).text.count("krusgraph-why.mp4")
        assert (n > 0) == (x["path"] == PAGE), x["path"]


def test_no_film_while_the_file_is_missing(monkeypatch, tmp_path):
    # the place still renders nothing without the web file, and adds the poster and the track only when they exist
    media = tmp_path / "static" / "media"
    media.mkdir(parents=True)
    monkeypatch.setattr(pages, "HERE", tmp_path)
    assert pages.why_film_html() == ""
    (media / "krusgraph-why.mp4").write_bytes(b"\0")
    film = pages.why_film_html()
    assert f'<source src="{pages.WHY_FILM_MP4}" type="video/mp4">' in film
    assert 'preload="none"' in film and "playsinline" in film and "autoplay" not in film
    assert "poster=" not in film and "<track" not in film
    (media / "krusgraph-why-poster.webp").write_bytes(b"\0")
    (media / "krusgraph-why.en.vtt").write_text("WEBVTT\n", encoding="utf-8")
    film = pages.why_film_html()
    assert f'poster="{pages.WHY_FILM_POSTER}"' in film and f'src="{pages.WHY_FILM_VTT}"' in film


def test_in_the_sitemap_and_llms_txt(client):
    assert f"https://krusgraph.test{PAGE}</loc>" in client.get("/sitemap.xml").text
    assert f"(https://krusgraph.test{PAGE})" in client.get("/llms.txt").text


def test_no_sales_word_no_price_no_claim_word(client):
    from tests.test_site import SALES
    art = _article(client.get(PAGE).text)
    low = _text(art).lower()
    for w in SALES + ("certified", "partner", "endorsed", "guarantee", "best", "unique", "fastest", "world-class",
                      "cutting-edge", "next-generation", "powerful", "ai-"):
        assert w not in low, w
    assert not re.search(r"[€$£]|\b(?:eur|usd|sek|chf|kr)\b|per month|per user|/month", low)
    assert not re.search(r"\bonly\b", low)
