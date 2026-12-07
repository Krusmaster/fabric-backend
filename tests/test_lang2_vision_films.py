"""LANG2: the three voiced VIS1 films (vision, why, open) on /de, /ch and /dk, and since VIS2-SV the Swedish ones on /sv,
after the fika film. Each is the same
self-hosted <video> as the fika film (controls, playsinline, preload="none", a poster, captions in the page's language on
by default, no autoplay), three side by side on a wide screen and one under the other on a phone, each with a short
heading and one sentence from the film's manus.md. The open film is a direction and is marked planned and not built. The
fine print names the AI voice and the Microsoft Fabric icons."""
import re
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from fabric_backend import pages, server

ROOT = Path(__file__).resolve().parents[1]
MEDIA = ROOT / "fabric_backend" / "static" / "media"
PAGES = {"/de": ("de", "de", "de"), "/ch": ("de-CH", "ch", "de"), "/dk": ("da", "dk", "da"),
         "/sv": ("sv", "sv", "sv")}   # html lang, key, captions
FILMS = ("vision", "why", "open")

TEXTS = {
    "/de": {"h2": "Weitere Filme",
            "vision": ("Vision: Vom Bericht zum Beleg", "Sie fragen nach einem Bericht, prüfen einen Probelauf und sagen Ja, dann werden Pipeline, semantisches Modell und Bericht gebaut und mit dem Probelauf verglichen: Das ist Ihr Beleg."),
            "why": ("Warum: Wo Berichte falsch werden", "Oft an den Verknüpfungen zwischen Tabellen, darum lässt sich jeder Vorschlag von Krusgraph an den Zeilen nachzählen, er nennt seine Regel, und ein Mensch entscheidet."),
            "open": ("Offen: Nicht an eine Plattform gebunden (geplant, noch nicht gebaut)", "Eine Richtung, geplant und noch nicht gebaut: Ontologie und Datenprodukt in offenen Formaten exportieren, jede Datei mit der Regel hinter jedem Schlüssel und jeder Verknüpfung und den gezählten Zeilen."),
            "pill": "Richtung · geplant, noch nicht gebaut",
            "note": "Stimme KI-generiert. Microsoft-Fabric-Symbole unverändert zu Schulungszwecken verwendet; Krusgraph ist unabhängig von Microsoft. Die Alpha GmbH ist erfunden, die Daten in den Filmen sind synthetisch."},
    "/ch": {"h2": "Weitere Filme",
            "vision": ("Vision: Vom Bericht zur Quittung", "Sie fragen nach einem Bericht, kontrollieren einen Probelauf und sagen Ja, dann werden Pipeline, semantisches Modell und Bericht gebaut und mit dem Probelauf verglichen: Das ist Ihre Quittung."),
            "why": ("Warum: Wo Berichte falsch werden", "Oft an den Verknüpfungen zwischen Tabellen, darum lässt sich jeder Vorschlag von Krusgraph an den Zeilen kontrollieren, er nennt seine Regel, und ein Mensch entscheidet."),
            "open": ("Offen: Nicht an eine Plattform gebunden (geplant, noch nicht gebaut)", "Eine Richtung, geplant und noch nicht gebaut: Ontologie und Datenprodukt in offenen Formaten exportieren, jede Datei mit der Regel hinter jedem Schlüssel und jeder Verknüpfung und den gezählten Zeilen."),
            "pill": "Richtung · geplant, noch nicht gebaut",
            "note": "Stimme KI-generiert. Microsoft-Fabric-Symbole unverändert zu Schulungszwecken verwendet; Krusgraph ist unabhängig von Microsoft. Die Alpha AG ist erfunden, die Daten in den Filmen sind synthetisch."},
    "/dk": {"h2": "Flere film",
            "vision": ("Vision: Fra rapport til kvittering", "Du beder om en rapport, tjekker en prøvekørsel og siger ja, og så bygges pipeline, semantisk model og rapport og sammenlignes med prøvekørslen: Det er din kvittering."),
            "why": ("Hvorfor: Hvor rapporter går galt", "Ofte i koblingerne mellem tabeller, derfor kan hvert forslag fra Krusgraph tælles efter på rækkerne, det peger på sin regel, og et menneske beslutter."),
            "open": ("Åben: Ikke bundet til én platform (planlagt, ikke bygget endnu)", "En retning, planlagt og ikke bygget endnu: at eksportere ontologien og dataproduktet i åbne formater, hver fil med reglen bag hver nøgle og kobling og de rækker, der blev talt."),
            "pill": "Retning · planlagt, ikke bygget endnu",
            "note": "AI-genereret stemme. Microsoft Fabric-ikoner bruges uændret til undervisningsformål; Krusgraph er uafhængig af Microsoft. Alpha ApS er opdigtet, og dataene i filmene er syntetiske."},
    "/sv": {"h2": "Fler filmer",
            "vision": ("Vision: Från rapport till kvitto", "Du ber om en rapport, kollar en provkörning och säger ja, och sedan byggs pipeline, semantisk modell och rapport och jämförs med provkörningen: det är ditt kvitto."),
            "why": ("Varför: Där rapporter blir fel", "Ofta i kopplingarna mellan tabeller, därför går varje förslag från Krusgraph att räkna efter på raderna, det visar sin regel, och en människa bestämmer."),
            "open": ("Öppen: Inte bunden till en plattform (planerad, inte byggd än)", "En riktning, planerad och inte byggd än: att exportera ontologin och dataprodukten i öppna format, varje fil med regeln bakom varje nyckel och koppling och de rader som räknades."),
            "pill": "Riktning · planerad, inte byggd än",
            "note": "Rösten är AI-genererad. Microsoft Fabric-ikoner används oförändrade i utbildningssyfte; Krusgraph är oberoende av Microsoft. Alpha AB är påhittat och datan i filmerna är syntetisk."},
}
OPEN_WORDS = {"/de": ("geplant", "noch nicht gebaut"), "/ch": ("geplant", "noch nicht gebaut"),
              "/dk": ("planlagt", "ikke bygget endnu"), "/sv": ("planerad", "inte byggd än")}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    monkeypatch.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    with TestClient(server.build_app()) as c:
        yield c


def _section(html):
    return re.search(r'<section class="wrap lang-vis" id="films".*?</section>', html, re.S).group(0)


def _text(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


@pytest.mark.parametrize("path", PAGES)
def test_three_films_after_the_fika_film_before_what_it_is(client, path):
    html = client.get(path).text
    assert html.index('id="film"') < html.index('id="films"') < html.index('id="what-h"')
    sec = _section(html)
    assert len(re.findall(r"<video\b", sec)) == 3 and len(re.findall(r'<article class="lang-vis-item"', sec)) == 3
    assert [m for m in re.findall(r'id="film-(\w+)"', sec)] == list(FILMS)
    assert f'<h2 id="films-h">{TEXTS[path]["h2"]}</h2>' in sec


@pytest.mark.parametrize("path", PAGES)
def test_each_film_is_the_fika_element_with_its_own_files(client, path):
    lang, key, vtt = PAGES[path]
    sec = _section(client.get(path).text)
    for film in FILMS:
        art = re.search(rf'<article class="lang-vis-item" id="film-{film}".*?</article>', sec, re.S).group(0)
        assert pages.lang_vis_video(path, film) in art
        video = re.search(r"<video\b[^>]*>", art).group(0)
        base = f"/static/media/krusgraph-vis1-{film}-{key}"
        for attr in ("controls", "playsinline", 'preload="none"', 'width="1080"', 'height="1920"', f'poster="{base}-poster.webp"'):
            assert attr in video, (film, attr)
        assert f'<source src="{base}.mp4" type="video/mp4">' in art
        track = re.search(r"<track\b[^>]*>", art).group(0)
        for attr in ('kind="captions"', f'srclang="{lang}"', f'src="{base}.{vtt}.vtt"', "default"):
            assert attr in track, (film, attr)
    for banned in ("autoplay", "<iframe", "youtube", " muted", "loop", "/social/", "social/films"):
        assert banned not in sec, banned


def test_side_by_side_on_a_wide_screen_one_under_the_other_on_a_phone():
    css = pages.LANG_STYLE
    assert ".lang-vis-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr))" in css
    assert "@media (max-width:820px){.lang-vis-grid{grid-template-columns:minmax(0,1fr)}}" in css
    assert ".lang-vis-item{max-width:360px" in css and "aspect-ratio:9/16" in css


@pytest.mark.parametrize("path", PAGES)
def test_the_headings_sentences_and_fine_print(client, path):
    sec = _section(client.get(path).text)
    text = _text(sec)
    for film in FILMS:
        heading, sentence = TEXTS[path][film]
        assert f'<h3 id="film-{film}-h">{heading}</h3>' in sec
        assert sentence in text, (film, sentence)
    assert TEXTS[path]["note"] in text
    assert 'class="muted tiny lang-vis-note"' in sec


@pytest.mark.parametrize("path", PAGES)
def test_the_open_film_is_marked_a_direction_planned_and_not_built(client, path):
    sec = _section(client.get(path).text)
    art = re.search(r'<article class="lang-vis-item" id="film-open".*?</article>', sec, re.S).group(0)
    words = OPEN_WORDS[path]
    for part in (re.search(r"<h3.*?</h3>", art).group(0), re.search(r'<p class="lang-vis-pill">.*?</p>', art).group(0),
                 re.search(r"</h3>\s*<p>.*?</p>", art, re.S).group(0), re.search(r'aria-label="[^"]*"', art).group(0)):
        for w in words:
            assert w in part, (path, w, part)
    for film in ("vision", "why"):
        other = re.search(rf'<article class="lang-vis-item" id="film-{film}".*?</article>', sec, re.S).group(0)
        assert words[0] not in other and "lang-vis-pill" not in other


def test_the_swiss_texts_say_quittung_and_have_no_sharp_s(client):
    sec = _section(client.get("/ch").text)
    assert "ß" not in sec and "Beleg" not in sec and "Quittung" in sec
    assert "Beleg" in _section(client.get("/de").text)
    for film in FILMS:
        cues = (MEDIA / f"krusgraph-vis1-{film}-ch.de.vtt").read_text(encoding="utf-8")
        assert "ß" not in cues and "Beleg" not in cues


def test_the_swedish_texts_say_kvitto_and_du(client):
    # VIS2-SV: the Swedish films and their section say "kvitto" for the receipt and use "du"
    sec = _section(client.get("/sv").text)
    assert "kvitto" in sec and "kvittering" not in sec and "Beleg" not in sec and " ni " not in _text(sec)
    assert "Alpha AB" in sec
    for film in FILMS:
        cues = (MEDIA / f"krusgraph-vis1-{film}-sv.sv.vtt").read_text(encoding="utf-8")
        assert "kvittering" not in cues and "Alpha ApS" not in cues
    assert "kvitto" in (MEDIA / "krusgraph-vis1-vision-sv.sv.vtt").read_text(encoding="utf-8")


@pytest.mark.parametrize("path", PAGES)
@pytest.mark.parametrize("film", FILMS)
def test_the_files_are_served_and_sane(client, path, film):
    _lang, key, vtt = PAGES[path]
    mp4, poster = MEDIA / f"krusgraph-vis1-{film}-{key}.mp4", MEDIA / f"krusgraph-vis1-{film}-{key}-poster.webp"
    captions = MEDIA / f"krusgraph-vis1-{film}-{key}.{vtt}.vtt"
    for f, kind in ((mp4, "video/mp4"), (poster, "image/webp"), (captions, "text/vtt")):
        r = client.get(f"/static/media/{f.name}", headers={"Range": "bytes=0-1023"})
        assert r.status_code in (200, 206) and r.headers["content-type"].startswith(kind), f.name
    assert mp4.stat().st_size < 4 * 1024 * 1024 and poster.stat().st_size < 150 * 1024
    assert b"moov" in mp4.read_bytes()[:64 * 1024]                            # plays before the whole file is there
    assert poster.read_bytes()[8:12] == b"WEBP"
    # the captions are the film's own, copied unchanged from round VIS1
    src = ROOT / "social" / "films" / f"2026-12-05-vis1-{film}-{key}" / f"krusgraph-vis1-{film}-{key}.{vtt}.vtt"
    assert captions.read_bytes() == src.read_bytes()
    assert captions.read_text(encoding="utf-8").startswith("WEBVTT")


def test_the_third_party_notices_name_the_films_on_the_site():
    notices = (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
    section = notices[notices.index("### Microsoft Fabric icons in the VIS1 films"):notices.index("## The container image")]
    assert "Since round LANG2 the voiced films are also shown on the website" in section
    assert "`/de`, `/ch` and `/dk`" in section and "fabric_backend/static/media/krusgraph-vis1-*" in section
    assert "since round VIS2-SV the Swedish ones on `/sv`" in section
    assert section in (ROOT / "tools" / "third_party_notices.py").read_text(encoding="utf-8")
