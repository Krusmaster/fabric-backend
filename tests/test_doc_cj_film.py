"""DOC-CJ (the founder, 3 December 2026): the film "Copilot Studio, Joule and Krusgraph" plays under the opening of the
docs page "Copilot Studio, Joule and Krusgraph", before the first section. Native controls, preload "none", playsinline,
a poster, English captions offered, an MP4 link as the fallback and the note under it. The file names carry no product
name (tests/test_n183_site.py) and no "planned setup"."""
import re
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from fabric_backend import pages, server

PATH = "/docs/get-started/copilot-studio-joule-and-krusgraph"
MEDIA = Path(pages.__file__).parent / "static" / "media"
MB = 1024 * 1024


@pytest.fixture
def site(monkeypatch):
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    with TestClient(server.build_app()) as c:
        yield c


def test_the_film_plays_under_the_opening(site):
    page = site.get(PATH).text
    assert page.count('id="cj-film"') == 1
    assert page.index("Want to reach Krusgraph from SAP Joule or Microsoft 365 Copilot?") \
        < page.index("There is a gap in the route") < page.index('id="cj-film"') < page.index('id="the-route-step-by-step"')
    film = re.search(r'<figure class="so-film" id="cj-film">.*?</figure>', page, re.S).group(0)
    video = re.search(r"<video\b[^>]*>", film).group(0)
    for attr in ("controls", 'preload="none"', "playsinline", 'width="1920"', 'height="1080"',
                 f'poster="{pages.CJ_FILM_POSTER}"',
                 'aria-label="Copilot Studio, Joule and Krusgraph: a film with drawn screens, AI-generated voice"'):
        assert attr in video, attr
    assert "autoplay" not in video and "muted" not in video
    assert f'<source src="{pages.CJ_FILM_MP4}" type="video/mp4">' in film
    assert f'src="{pages.CJ_FILM_VTT}"' in film and f'<a href="{pages.CJ_FILM_MP4}">' in film
    assert ("The screens are drawn illustrations, not screenshots. Made with AI. Synthetic data. Krusgraph is "
            "independent and not affiliated with Microsoft or SAP.") in film


def test_the_markdown_twin_links_the_film(site):
    md = site.get(PATH + ".md").text
    assert f"({pages.CJ_FILM_MP4})" in md and "Made with AI." in md


def test_the_files_are_there_small_enough_and_named_without_products(site):
    for url in (pages.CJ_FILM_MP4, pages.CJ_FILM_POSTER, pages.CJ_FILM_VTT):
        name = Path(url).name
        assert (MEDIA / name).is_file(), url
        assert site.get(url).status_code == 200, url
        for word in ("planned", "copilot", "joule", "sap", "microsoft", "studio"):
            assert word not in name, (name, word)
    mp4 = (MEDIA / Path(pages.CJ_FILM_MP4).name).read_bytes()
    assert len(mp4) < 12 * MB
    assert mp4.index(b"moov") < mp4.index(b"mdat")                              # faststart: plays before it has all loaded
    poster = MEDIA / Path(pages.CJ_FILM_POSTER).name
    assert poster.stat().st_size < 150 * 1024 and poster.read_bytes()[8:12] == b"WEBP"
    vtt = (MEDIA / Path(pages.CJ_FILM_VTT).name).read_text(encoding="utf-8")
    assert vtt.startswith("WEBVTT")
