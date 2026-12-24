"""LANG1: the first pages in another language than English: /de (German), /ch (Swiss Standard German, no sharp s),
/dk (Danish) and /sv (Swedish). Each is a short page with the voiced 9:16 "fika" film of its language, self-hosted like the SAP film: a
native <video> with controls and playsinline, no autoplay, preload="none", a poster and captions in the page's language
on by default (the spoken sentences, for a viewer with the sound off). The pages are in the sitemap and name each other
and the English home page as hreflang alternates; they are not in the menu or the footer. The wording rules of the round
are kept by the last tests: no time, speed, saving or price claim, no partner or certification word, no person's name
except the one the founder approved on /dk."""
import codecs as _codecs
import re
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from fabric_backend import discovery, pages, server

def _r(s: str) -> str:
    """Names kept out of the public text: stored in rot13, checked in plain form."""
    return _codecs.decode(s, "rot13")


MEDIA = Path(__file__).resolve().parents[1] / "fabric_backend" / "static" / "media"
PAGES = {"/de": ("de", "de", "de"), "/ch": ("de-CH", "ch", "de"), "/dk": ("da", "dk", "da"), "/sv": ("sv", "sv", "sv")}   # html lang, media key, captions


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    monkeypatch.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    with TestClient(server.build_app()) as c:
        yield c


def _main(html):
    return html[html.index("<main"):html.index("</main>")]


def _text(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", re.sub(r"<style>.*?</style>", " ", html, flags=re.S)))


@pytest.mark.parametrize("path", PAGES)
def test_the_page_says_its_language_and_the_english_parts_say_theirs(client, path):
    lang = PAGES[path][0]
    r = client.get(path)
    assert r.status_code == 200
    assert f'<html lang="{lang}">' in r.text
    assert '<div class="wrap header-row" lang="en">' in r.text and '<div class="wrap footer-grid" lang="en">' in r.text
    assert "Skip to content" not in r.text
    assert f'<link rel="canonical" href="https://krusgraph.test{path}">' in r.text and "noindex" not in r.text


def test_an_english_page_is_unchanged(client):
    html = client.get("/sap").text
    assert '<html lang="en">' in html and '<div class="wrap header-row">' in html and '<div class="wrap footer-grid">' in html
    assert "Skip to content" in html and "hreflang" not in html


@pytest.mark.parametrize("path", ["/", "/de", "/ch", "/dk", "/sv"])
def test_hreflang_names_the_five_pages_on_each(client, path):
    html = client.get(path).text
    for code, target in (("en", "/"), ("de", "/de"), ("de-CH", "/ch"), ("da", "/dk"), ("sv", "/sv"), ("x-default", "/")):
        assert f'<link rel="alternate" hreflang="{code}" href="https://krusgraph.test{target}">' in html, (path, code)
    assert html.count("hreflang=") == 6


def test_in_the_sitemap_and_not_in_the_menu_or_the_footer(client):
    sitemap = client.get("/sitemap.xml").text
    for path in PAGES:
        assert path in discovery.PUBLIC_PAGES and f"{path}</loc>" in sitemap
    home = client.get("/").text
    for nav in re.findall(r"<nav[^>]*>.*?</nav>", home, re.S):
        for path in PAGES:
            assert f'href="{path}"' not in nav


@pytest.mark.parametrize("path", PAGES)
def test_the_film_is_self_hosted_with_controls_and_no_autoplay(client, path):
    lang, key, vtt = PAGES[path]
    html = client.get(path).text
    sec = re.search(r'<section class="wrap lang-film" id="film".*?</section>', html, re.S).group(0)
    assert html.index("<h1>") < html.index('id="film"') < html.index('id="what-h"')
    video = re.search(r"<video\b[^>]*>", sec).group(0)
    for attr in ("controls", "playsinline", 'preload="none"', 'width="1080"', 'height="1920"',
                 f'poster="/static/media/krusgraph-fika-{key}-poster.webp"'):
        assert attr in video, attr
    for banned in ("autoplay", "<iframe", "youtube", "muted ", "loop", "/social/"):
        assert banned not in sec.replace('class="muted tiny', ""), banned
    assert f'<source src="/static/media/krusgraph-fika-{key}.mp4" type="video/mp4">' in sec
    track = re.search(r"<track\b[^>]*>", sec).group(0)
    for attr in ('kind="captions"', f'srclang="{lang}"', f'src="/static/media/krusgraph-fika-{key}.{vtt}.vtt"', "default"):
        assert attr in track, attr
    assert "aspect-ratio:9/16" in html and "max-width:360px" in html and "margin:0 auto" in html   # 9:16, centred
    assert not re.findall(r'(?:src|href)="https?://(?!krusgraph\.test)[^"]+\.(?:mp4|webp|vtt|js|css)', _main(html))


SPOKEN = {
    "ch": ["Welchem Kunden wurde welcher Termin zugesagt?", "Kunden und Aufträge liegen schon in Fabric.",
           "Fragen Sie einfach nach einem Power-BI-Bericht.",
           "Krusgraph findet die Tabellen und prüft die Verknüpfung an den Zeilen.",
           "Zuerst ein Probelauf: Noch wird nichts erstellt. Sie prüfen die Namen und sagen Ja.", "Dann: Kafipause.",
           "Zurück. Fertig. Pipeline, Modell und Bericht, mit dem Probelauf verglichen.", "Gerade genug Klicks. Gäbig."],
    "de": ["Welchem Kunden wurde welcher Liefertermin zugesagt?", "Kunden und Aufträge liegen schon in Fabric.",
           "Fragen Sie einfach nach einem Power-BI-Bericht.",
           "Krusgraph findet die Tabellen und prüft die Verknüpfung an den Zeilen.",
           "Zuerst ein Probelauf: Noch wird nichts erstellt. Sie prüfen die Namen und sagen Ja.", "Dann: Kaffeepause.",
           "Zurück. Fertig. Pipeline, Modell und Bericht, mit dem Probelauf verglichen.",
           "Nicht mehr Klicks als nötig. Passt."],
    "dk": ["Hvilken kunde fik lovet hvilken leveringsdato?", "Kunder og ordrer ligger allerede i Fabric.",
           "Bare spørg om en Power BI-rapport.", "Krusgraph finder tabellerne og kontrollerer koblingen på rækkerne.",
           "Først en prøvekørsel: Intet er oprettet endnu. Du tjekker navnene og siger ja.", "Så: kaffepause.",
           "Tilbage. Færdig. Pipeline, model og rapport, sammenlignet med prøvekørslen.",
           "Lige tilpas mange klik. Hyggeligt."],
    "sv": ["Vilken kund lovades vilket leveransdatum?", "Kunder och order ligger redan i Fabric.",
           "Fråga bara efter en Power BI-rapport.", "Krusgraph hittar tabellerna och kontrollerar kopplingen på raderna.",
           "Först en provkörning: Inget skapas än. Du kollar namnen och säger ja.", "Sen: fika.",
           "Tillbaka. Klart. Pipeline, modell och rapport, jämförda med provkörningen.",
           "Inte fler klick än det behövs. Lagom."],                                # the film ends on "Lagom."
}


@pytest.mark.parametrize("path", PAGES)
def test_the_captions_are_the_spoken_sentences_inside_the_film(client, path):
    _lang, key, vtt = PAGES[path]
    r = client.get(f"/static/media/krusgraph-fika-{key}.{vtt}.vtt")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/vtt") and r.text.startswith("WEBVTT")
    cues = re.findall(r"^00:00:(\d\d\.\d{3}) --> 00:00:(\d\d\.\d{3})\n((?:.+\n)+)", r.text, re.M)
    assert [" ".join(c[2].split()) for c in cues] == SPOKEN[key]
    times = [(float(a), float(b)) for a, b, _ in cues]
    assert all(a < b for a, b in times) and all(times[i][1] <= times[i + 1][0] for i in range(len(times) - 1))
    assert times[-1][1] < (36.5 if key == "de" else 35.5)                     # the films' lengths


@pytest.mark.parametrize("key", ["de", "ch", "dk", "sv"])
def test_media_files_are_served_and_sane(client, key):
    mp4, poster = MEDIA / f"krusgraph-fika-{key}.mp4", MEDIA / f"krusgraph-fika-{key}-poster.webp"
    for f, kind in ((mp4, "video/mp4"), (poster, "image/webp")):
        r = client.get(f"/static/media/{f.name}", headers={"Range": "bytes=0-1023"})
        assert r.status_code in (200, 206) and r.headers["content-type"].startswith(kind), f.name
    assert mp4.stat().st_size < 4 * 1024 * 1024 and poster.stat().st_size < 150 * 1024
    assert b"moov" in mp4.read_bytes()[:64 * 1024]                            # plays before the whole file is there
    assert poster.read_bytes()[8:12] == b"WEBP"


def test_the_swiss_page_and_its_captions_have_no_sharp_s(client):
    assert "ß" not in _main(client.get("/ch").text)
    assert "ß" not in (MEDIA / "krusgraph-fika-ch.de.vtt").read_text(encoding="utf-8")
    head = client.get("/ch").text.split("</head>")[0]
    assert "ß" not in head


@pytest.mark.parametrize("path", PAGES)
def test_each_page_has_the_steps_the_ways_on_the_docs_line_and_the_fine_print(client, path):
    main = _main(client.get(path).text)
    text = _text(main)
    assert len(re.findall(r"<li>", re.search(r'<ol class="lang-steps">.*?</ol>', main, re.S).group(0))) == 3
    assert '<a class="btn primary" href="/start">' in main and 'href="/check"' in main and 'href="/docs"' in main
    if path == "/sv":
        for s in ("Vad är Krusgraph?", "Fråga.", "Kolla provkörningen.", "Säg ja och bygg.", "Dokumentationen finns på engelska",
                  "Rösten är AI-genererad.", "Alpha AB och dess kunder är påhittade exempel", "med din egen Microsoft-inloggning"):
            assert s in text, s
    elif path == "/dk":
        for s in ("Hvad er Krusgraph?", "Spørg.", "Tjek prøvekørslen.", "Sig ja, og byg.", "på engelsk", "AI-genereret stemme.",
                  "Alpha ApS og dens kunder er opdigtede eksempler", "med dit eget Microsoft-login"):
            assert s in text, s
    else:
        company = "Die Alpha GmbH" if path == "/de" else "Die Alpha AG"
        for s in ("Was ist Krusgraph?", "Fragen.", "Probelauf prüfen.", "Ja sagen und bauen.", "auf Englisch", "Stimme KI-generiert.",
                  company + " und ihre Kunden sind erfundene Beispiele", "mit Ihrer eigenen Microsoft-Anmeldung"):
            assert s in text, s
    assert ("Heidelberg, München" in text) == (path == "/de")                 # named once, on the German page only


def test_only_the_danish_page_names_a_person_and_has_the_flag(client):
    dk = _main(client.get("/dk").text)
    assert 'Spørgsmål? Skriv til Niels på <a href="mailto:hello@krusgraph.com">hello@krusgraph.com</a>.' in dk
    assert dk.count("Niels") == 1 and dk.count('aria-label="Dannebrog"') == 1 and "#C8102E" in dk
    for path in ("/de", "/ch", "/sv"):
        main = _main(client.get(path).text)
        assert "Niels" not in main and "mailto:" not in main and ("<svg" in main) == (path == "/ch")
    for path in PAGES:
        assert _r("Thfgni") not in client.get(path).text


def test_only_the_swiss_page_has_the_swiss_flag_and_the_bern_line(client):
    """The founder's addition: a small square flag, red with the white cross in the federal proportions (the cross 20/32
    of the side, an arm 7 long where it is 6 wide), and "Entwickelt in Bern.", on /ch only."""
    ch = _main(client.get("/ch").text)
    flag = re.search(r'<svg class="lang-flag"[^>]*>.*?</svg>', ch, re.S).group(0)
    assert 'width="21" height="21" viewBox="0 0 32 32"' in flag and 'aria-label="Schweizer Flagge"' in flag
    assert '<rect width="32" height="32" fill="#DA291C"/>' in flag
    assert '<rect x="13" y="6" width="6" height="20" fill="#fff"/>' in flag and '<rect x="6" y="13" width="20" height="6" fill="#fff"/>' in flag
    assert ch.count("<svg") == 1 and ch.count("Entwickelt in Bern.") == 1
    for path in ("/de", "/dk", "/sv"):
        main = _main(client.get(path).text)
        assert "Bern" not in main and "Schweizer Flagge" not in main and "#DA291C" not in main


BANNED = ("nichts verlässt", "liest nie", "halluzin", "sicherer", "partner", "zertifiz", "certific", "empfohlen", "anbefalet",
          "bewiesen", "bevist", "integriert mit", "integreret med", "zusammen mit", "sammen med", "ohne menschliches zutun",
          "uden menneskelig", "minuten", "minutter", "sekunden", "sekunder", "stunden", "timer", "schneller", "hurtigere",
          "spart", "sparer", "kosten", "omkostning", "preis", "pris", "gratis", "kostenlos", "euro", "chf", "kr.",
          "minuter", "snabbare", "sparar", "kostnad", "certifier", "rekommenderad", "bevisat", "integrerat med",
          "tillsammans med", "utan mänsklig", "allgemein verfügbar", "generally available", "garantier", "automatisch", "automatisk")


@pytest.mark.parametrize("path", PAGES)
def test_no_claim_the_round_ruled_out(client, path):
    html = client.get(path).text
    head = re.search(r"<title>(.*?)</title>", html).group(1) + " " + re.search(r'<meta name="description" content="([^"]*)"', html).group(1)
    low = (_text(_main(html)) + " " + head).lower()
    for word in BANNED:
        assert word not in low, (path, word)
    assert not re.search(r"\b\d+\s*(%|x\b|mal\b|gange\b)", low)
    assert "microsoft-logo" not in html.lower() and "ms-logo" not in html.lower()


def test_the_pages_share_one_film_element(client):
    for path in PAGES:
        assert pages.lang_film_video(path) in client.get(path).text
