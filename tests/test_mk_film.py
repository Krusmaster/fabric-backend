"""DOC-MK2 (the founder, 3 December 2026): the film "Measure Killer and Krusgraph" plays under the opening of its docs
page. Native controls, preload "none", playsinline, a poster, English captions offered, an MP4 link as the fallback
and the note under it."""
import re
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from fabric_backend import pages, server

PATH = "/docs/build-from-a-plan/measure-killer-and-krusgraph"
MEDIA = Path(pages.__file__).parent / "static" / "media"
MB = 1024 * 1024


@pytest.fixture
def site(monkeypatch):
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    with TestClient(server.build_app()) as c:
        yield c


def test_the_film_plays_under_the_opening(site):
    page = site.get(PATH).text
    assert page.count('id="mk-film"') == 1
    assert page.index("Below: what each tool does") < page.index('id="mk-film"') < page.index('id="what-measure-killer-is"')
    film = re.search(r'<figure class="so-film" id="mk-film">.*?</figure>', page, re.S).group(0)
    video = re.search(r"<video\b[^>]*>", film).group(0)
    for attr in ("controls", 'preload="none"', "playsinline", 'width="1920"', 'height="1080"',
                 f'poster="{pages.MK_FILM_POSTER}"'):
        assert attr in video, attr
    assert "autoplay" not in video and "muted" not in video
    assert f'<source src="{pages.MK_FILM_MP4}" type="video/mp4">' in film
    assert f'src="{pages.MK_FILM_VTT}"' in film and f'<a href="{pages.MK_FILM_MP4}">' in film
    assert "not screenshots" in film and "Made with AI." in film and "not affiliated with Brunner BI or Microsoft" in film


def test_the_files_are_there_and_small_enough(site):
    for url in (pages.MK_FILM_MP4, pages.MK_FILM_POSTER, pages.MK_FILM_VTT):
        f = MEDIA / Path(url).name
        assert f.is_file(), url
        assert site.get(url).status_code == 200, url
    assert (MEDIA / Path(pages.MK_FILM_MP4).name).stat().st_size < 12 * MB
    poster = MEDIA / Path(pages.MK_FILM_POSTER).name
    assert poster.stat().st_size < 150 * 1024 and poster.read_bytes()[8:12] == b"WEBP"
    vtt = (MEDIA / Path(pages.MK_FILM_VTT).name).read_text(encoding="utf-8")
    assert vtt.startswith("WEBVTT") and "made with ai" not in vtt.lower()        # the voice does not say it
