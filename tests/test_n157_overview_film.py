"""n157: the overview film on the home page, directly after the hero (n196: inside the hero, under the buttons;
tests/test_n196_home_film.py).
A native <video> (controls, preload="none", playsinline, a poster, an English captions track), served from /static/media/
with the right types; nothing from another host; the masters stay out of the repository."""
import re
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from fabric_backend import pages, server

ROOT = Path(__file__).resolve().parents[1]
MEDIA = ROOT / "fabric_backend" / "static" / "media"
FILES = {"krusgraph-overview-web.mp4": "video/mp4", "krusgraph-overview-web-4x5.mp4": "video/mp4",   # n161: the 4:5 web version
         "krusgraph-overview-poster.webp": "image/webp",
         "krusgraph-overview.en.vtt": "text/vtt; charset=utf-8"}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    monkeypatch.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    with TestClient(server.build_app()) as c:
        yield c


def _film(html):
    # n196: the home page's film is in the hero, under the headline and the buttons
    return re.search(r'<div class="film film-hero" id="film">.*?</figure>', html, re.S).group(0)


def test_the_film_is_in_the_hero_under_the_buttons(client):
    html = client.get("/").text
    hero = re.search(r'<section class="hero">.*?</section>', html, re.S).group(0)
    assert hero.index("hero-ctas") < hero.index('<div class="film film-hero" id="film">') < hero.index('id="demo-film"')   # YT1
    assert '<section class="wrap film"' not in html and '<h2 id="film-h">See how it works</h2>' not in html   # n196: no heading
    sec = _film(html)
    assert "About 45 seconds" not in sec and "film-note" not in sec    # n160: the visible note is gone
    assert 'aria-label="Krusgraph overview film, synthetic demo data, AI-generated voice"' in sec


def test_the_video_element(client):
    sec = _film(client.get("/").text)
    video = re.search(r"<video([^>]*)>", sec).group(1)
    for attr in ("controls", 'preload="metadata"', "playsinline", 'poster="/static/media/krusgraph-overview-poster.webp"'):
        assert attr in video, attr
    assert "autoplay" not in video and " muted" in video and " loop" in video   # n196: muted and looping; site.js starts it
    assert '<source src="/static/media/krusgraph-overview-web.mp4" type="video/mp4">' in sec
    track = re.search(r"<track([^>]*)>", sec).group(1)
    assert 'kind="captions"' in track and 'srclang="en"' in track and " default" in track
    assert 'src="/static/media/krusgraph-overview.en.vtt"' in track
    assert sec.count("<video") == 1 and client.get("/").text.count("<video") == 2   # APFILM1: the app film is the second


def test_no_external_url_in_the_film_section(client):
    sec = _film(client.get("/").text)
    urls = re.findall(r'(?:src|href|poster)="([^"]+)"', sec)
    assert urls and all(u.startswith("/static/media/") for u in urls), urls
    assert "http://" not in sec and "https://" not in sec and "//" not in sec.replace("://", "")
    assert not re.search(r"youtube|vimeo|iframe", sec, re.I)


def test_the_files_exist_and_are_small_enough():
    for name in FILES:
        assert (MEDIA / name).is_file(), name
    assert (MEDIA / "krusgraph-overview-web.mp4").stat().st_size < 8 * 1024 * 1024
    assert (MEDIA / "krusgraph-overview-poster.webp").stat().st_size < 150 * 1024
    vtt = (MEDIA / "krusgraph-overview.en.vtt").read_text(encoding="utf-8")
    assert vtt.startswith("WEBVTT") and vtt.count(" --> ") >= 10 and "Krusgraph, for Microsoft Fabric." in vtt
    head = (MEDIA / "krusgraph-overview-web.mp4").read_bytes()[:64 * 1024]
    assert 0 <= head.find(b"moov") < head.find(b"mdat") or (head.find(b"moov") >= 0 and head.find(b"mdat") < 0)  # faststart
    # n242: the SAP film's web version (tests/test_n242_sap_film.py) is the only other film here
    sap = {"krusgraph-sap-to-report.mp4", "krusgraph-sap-to-report-poster.webp", "krusgraph-sap-to-report.en.vtt"}
    # ON3: the shared-ontology film's web version on the docs page "Shared ontology" (tests/test_on3_shared_ontology_page.py)
    shared = {"krusgraph-shared-ontology.mp4", "krusgraph-shared-ontology-poster.webp", "krusgraph-shared-ontology.en.vtt"}
    # MF2: the manifesto film's web version on /docs/why (tests/test_mf1_why_page.py)
    why = {"krusgraph-why.mp4", "krusgraph-why-poster.webp", "krusgraph-why.en.vtt"}
    # GR2: the golden record vision film's web version on "Match records across systems" (tests/test_gr2_golden_record_film.py)
    golden = {"krusgraph-golden-record.mp4", "krusgraph-golden-record-poster.webp", "krusgraph-golden-record.en.vtt"}
    # CN1: the short film "Add Krusgraph to Claude" on /start (tests/test_cn1_start_guide.py)
    connect = {"krusgraph-connect-short.mp4", "krusgraph-connect-short-poster.webp", "krusgraph-connect-short.en.vtt"}
    # VS1: the three new vision films on "Vision" (tests/test_vs1_vision_films.py); film 2 there is the golden record above
    vision = {f"krusgraph-vision-{n}{x}" for n in ("business", "less-waste", "purpose")
              for x in (".mp4", "-poster.webp", ".en.vtt")}
    # DW1: the 17 docs explainer films, each on its docs page (tests/test_dw1_docs_films.py)
    from tests.test_dw1_docs_films import SLUGS
    docs = {f"krusgraph-docs-{s}{x}" for s in SLUGS for x in (".mp4", "-poster.webp", ".en.vtt")}
    # DV1: the six tutorials and the two Krusgraph for Fabric films (tests/test_dv1_docs_videos.py)
    from tests.test_dv1_docs_videos import SLUGS as DV1
    guide = {f"krusgraph-{s}{x}" for s in DV1 for x in (".mp4", "-poster.webp", ".en.vtt")}
    # DOC-BPS3: film A, "Business Process Solutions explained", on its docs page (tests/test_bps_film_a.py)
    bps = {f"krusgraph-business-process-solutions-explained{x}" for x in (".mp4", "-poster.webp", ".en.vtt")}
    # DOC-CJ: the film "Copilot Studio, Joule and Krusgraph" on its docs page (tests/test_doc_cj_film.py)
    cj = {f"krusgraph-cj-route{x}" for x in (".mp4", "-poster.webp", ".en.vtt")}
    # DOC-MK2: the Measure Killer film on its docs page (tests/test_mk_film.py)
    mk = {f"krusgraph-measure-killer{x}" for x in (".mp4", "-poster.webp", ".en.vtt")}
    # DOC-MON2: the Monitor ERP film on its docs page (tests/test_mon_film.py)
    mon = {f"krusgraph-monitor-erp{x}" for x in (".mp4", "-poster.webp", ".en.vtt")}
    # LANG1: the voiced "fika" film on /de, /ch, /dk and /sv, captions in the page's language (tests/test_lang1_language_pages.py)
    fika = {f"krusgraph-fika-{k}{x}" for k, v in (("de", "de"), ("ch", "de"), ("dk", "da"), ("sv", "sv")) for x in (".mp4", "-poster.webp", f".{v}.vtt")}
    # LANG2: the three voiced VIS1 films on /de, /ch and /dk, and VIS2-SV: on /sv (tests/test_lang2_vision_films.py)
    vis1 = {f"krusgraph-vis1-{f}-{k}{x}" for f in ("vision", "why", "open") for k, v in (("de", "de"), ("ch", "de"), ("dk", "da"), ("sv", "sv"))
            for x in (".mp4", "-poster.webp", f".{v}.vtt")}
    # MIGDOCS1: the two films on "Krusgraph for migration" (tests/test_migdocs1_migration_page.py)
    mig = {f"krusgraph-migration-{s}{x}" for s in ("explained", "erp-project") for x in (".mp4", "-poster.webp", ".en.vtt")}
    # YT1: the poster of the home page's YouTube film (the film itself is on YouTube; tests/test_yt1_home_youtube.py)
    yt = {"krusgraph-demo-film-poster.webp"}
    # APFILM1: the Krusgraph app film on the home page and the Videos page (tests/test_apfilm1_site.py)
    app = {"krusgraph-app-film-en.mp4", "krusgraph-app-film-en-vertical.mp4", "krusgraph-app-film-en.vtt", "krusgraph-app-film-en-poster.webp"}
    # SOME2: two vertical social films, served only for the social scheduler; no page links them
    social = {"krusgraph-social-unstructured-data-vertical.mp4", "krusgraph-social-new-year-vertical.mp4"}
    assert sorted(p.name for p in MEDIA.iterdir()) == sorted([*vis1, *fika, *FILES, *sap, *shared, *why, *golden, *connect, *vision, *docs, *guide, *bps, *mk, *cj, *mon, *mig, *yt, *app, *social])   # only the web versions; the masters stay out


def test_the_files_are_served_with_their_types(client):
    for name, ctype in FILES.items():
        r = client.get(f"/static/media/{name}")
        assert r.status_code == 200 and r.headers["content-type"] == ctype, name
        assert r.headers["x-content-type-options"] == "nosniff"
    r = client.get("/static/media/krusgraph-overview-web.mp4", headers={"Range": "bytes=0-1023"})
    assert r.status_code == 206 and len(r.content) == 1024           # range requests, which Safari needs for video


def test_the_policy_lets_the_film_load_from_the_site_only(client):
    csp = client.get("/").headers["content-security-policy"]
    assert csp.startswith("default-src 'self'") and "media-src" not in csp   # same-origin video and captions only
    assert "img-src 'self' data:" in csp                                     # the poster


def test_the_media_folder_is_packaged():
    assert '"static/media/*"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    for ext in (".mp4", ".webp", ".vtt"):
        assert ext in pages.STATIC_TYPES


def _video_urls(html):
    return sorted(re.findall(r'(?:src|poster)="(/static/media/[^"]+)"', html))


def test_docs_landing_page_has_the_same_film_at_the_top(client):
    docs = client.get("/docs").text
    assert docs.count("<video") == 1
    film = re.search(r'<div class="film film-docs" id="film">.*?</figure>', docs, re.S).group(0)
    video = re.search(r"<video([^>]*)>", film).group(1)
    assert 'preload="none"' in video and "controls" in video and "playsinline" in video and 'poster="/static/media/' in video
    assert "autoplay" not in video and "muted" not in video
    track = re.search(r"<track([^>]*)>", film).group(1)
    assert 'kind="captions"' in track and 'srclang="en"' in track and " default" in track
    assert "About 45 seconds" not in film and "film-note" not in film  # n160: the visible note is gone
    assert 'aria-label="Krusgraph overview film, synthetic demo data, AI-generated voice"' in video
    article = docs[docs.index('<article class="prose docs">'):]
    assert article.index("<h1") < article.index('id="film"') < article.index("<h2")      # at the top, before the first section
    assert _video_urls(film) == _video_urls(_film(client.get("/").text))                  # the same files as the home page
    assert "<!--" not in film and "&lt;video" not in docs                                  # rendered by the directive, not escaped HTML


def test_docs_source_has_no_raw_html_for_the_film():
    md = (ROOT / "fabric_backend" / "page_templates" / "DOCS.md").read_text(encoding="utf-8")
    assert "<!-- figure:overview-film -->" in md and "<video" not in md


def test_the_film_is_not_on_the_blog_or_the_docs_sub_pages(client):
    assert "<video" not in client.get("/blog").text
    for post in pages.BLOG_POSTS:
        assert "<video" not in client.get(f"/blog/{post['slug']}").text
    # MF2: /docs/why has its own film (the manifesto, tests/test_mf1_why_page.py), never the overview film
    assert "krusgraph-overview" not in client.get("/docs/why").text
    # VS1: /docs/why/vision has the four vision films (tests/test_vs1_vision_films.py), never the overview film
    assert "krusgraph-overview" not in client.get("/docs/why/vision").text
    sub = [p["path"] for p in pages.docs_pages() if p["path"] not in ("/docs", "/docs/why", "/docs/why/vision")]
    # DV1: a tutorial or a Krusgraph for Fabric film on some docs pages (tests/test_dv1_docs_videos.py), never this film
    guide = {f["page"] for f in pages.GUIDE_FILMS} | {pages.VIDEOS_PAGE}
    # DOC-CJ: the page "Copilot Studio, Joule and Krusgraph" has its own film (tests/test_doc_cj_film.py)
    guide |= {"/docs/get-started/copilot-studio-joule-and-krusgraph"}
    assert sub and all("<video" not in client.get(p).text for p in sub[:6] if p not in guide)
    assert all("krusgraph-overview" not in client.get(p).text for p in sub[:6])
