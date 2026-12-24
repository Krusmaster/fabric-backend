"""APP2 (22 December 2026): every public place that speaks of the Krusgraph app follows one switch.

The founder's decision of 21 December 2026: "/app works for everyone who can sign in; it finds relationships but creates
nothing without a subscription or trial." Round APMKT1's switch is KRUSGRAPH_APP_OPEN (guided_app.open_to_all: since APOPEN1 unset or
on is open). Round WAYS1 made /ways follow it; this round does the same for the app film (home page and the docs'
Videos page), /choose and /choose.md, the docs' "Two ways in, one plan", the docs diagram "What the app reads and
builds" and llms.txt, with the wording from ways_in (APP_ON, OPEN_LINE, CLOSED_LINE, SHORT_ON, SHORT_OFF).

Off: the site says the app is in a closed test and links no /app anywhere (AP1, as before). On: the site says the app is
open to everyone who signs in, that finding the relationships is free and that creating needs a subscription or a
trial; /app is linked from /ways, /choose and the app film only, never from the main navigation or the footer.
No test here reaches the network."""
import html as _html
import re

import pytest
from starlette.testclient import TestClient

from fabric_backend import fabric_diagram, guided_app, offering, pages, server, ways_in

HTML = {"accept": "text/html"}
APP_LINK = re.compile(r"(?<![\w/.])/app(?=[/\"'?#\s<)]|$)")       # tests/test_ap1_guided_app.py's pattern
HREF_APP = f'href="{guided_app.PATH}"'
VIDEOS = "/docs/get-started/videos"
LINKED = ("/", "/choose", "/ways", VIDEOS)                         # the pages that link /app with the switch on
UNLINKED = ("/sitemap.xml", "/robots.txt", "/llms.txt", "/llms-full.txt", "/docs", "/start", "/check", "/use-cases",
            "/partners", "/support", "/blog", "/it", "/docs.md", "/start.md", "/pricing", fabric_diagram.PAGE)


@pytest.fixture(scope="module")
def keys():
    pytest.importorskip("jwt")
    from cryptography.hazmat.primitives.asymmetric import rsa
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return priv, priv.public_key()


@pytest.fixture(params=["off", "on"])
def state(request, monkeypatch):
    return request.param == "on"


@pytest.fixture
def client(monkeypatch, keys, state):
    """The site as krusgraph.com serves it: Entra sign-in on, so /app is a real page (tests/ap1_support.py's fake
    Entra, no network); KRUSGRAPH_APP_OPEN off or on, and no tenant list."""
    import ap1_support as s
    app, _, _ = s.entra_app(monkeypatch, keys, tenants=None, open_all=state)
    monkeypatch.setenv(guided_app.OPEN_ENV, "on" if state else "off")
    monkeypatch.setenv("CONTACT_EMAIL", "hello@krusgraph.test")
    assert ways_in.app_open() is state and guided_app.served() and ways_in.app_linked() is state
    with TestClient(app, base_url=s.ORIGIN, follow_redirects=False) as c:
        yield c


def _text(s: str) -> str:
    return re.sub(r"\s+([.,:;])", r"\1", re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", s)))).strip()


def _nav_footer(page: str) -> str:
    nav = re.search(r'<nav id="site-nav".*?</nav>', page, re.S)
    foot = re.search(r"<footer.*?</footer>", page, re.S)
    return (nav.group(0) if nav else "") + (foot.group(0) if foot else "")


def _film(page: str, home: bool) -> str:
    start = page.index('<section class="wrap app-film" id="app-film"' if home else '<div class="dv-film app-film-docs" id="app-film">')
    return page[start:page.index("</section>" if home else "\n</div>", start)]


# The film was made during the closed test: its voice, burned-in captions and transcript end with these lines. With the
# switch on, the line under the film says so (ways_in.FILM_THEN); everything else on the site says the app is open.
FILM_SAYS = ("The app is in a closed test. Ask to try it at krusgraph.com.", ways_in.FILM_THEN)


def _now(text: str) -> str:
    for s in FILM_SAYS:
        text = text.replace(s, "")
    return text


def _says(text: str, on: bool) -> None:
    if on:
        assert ways_in.OPEN_LINE in text and ways_in.APP_ON in text
        assert "closed test" not in _now(text)
    else:
        assert "closed test" in text
        assert ways_in.OPEN_LINE not in text and ways_in.APP_ON not in text


def test_the_wording_comes_from_ways_in():
    assert "free" in ways_in.APP_ON and "subscription or a trial" in ways_in.APP_ON
    assert "subscription or a trial" in ways_in.SHORT_ON and "free" in ways_in.SHORT_ON
    assert "closed test" in ways_in.CLOSED_LINE and "on request" in ways_in.CLOSED_LINE
    assert "closed test" in ways_in.SHORT_OFF


def test_unset_is_open_since_apopen1(monkeypatch):
    monkeypatch.delenv(guided_app.OPEN_ENV, raising=False)
    assert ways_in.app_open() is True and ways_in.app_line() == f"{ways_in.OPEN_LINE} {ways_in.APP_ON}"


def test_app_answers_as_the_pages_say(client, state):
    r = client.get(guided_app.PATH, headers=HTML)
    assert r.status_code == (302 if state else 404)                     # on: to the sign-in; off: the site's 404


def test_without_an_entra_sign_in_the_pages_say_it_but_link_no_app(monkeypatch):
    monkeypatch.setenv(guided_app.OPEN_ENV, "on")
    monkeypatch.setattr(guided_app, "SERVED", False)
    assert ways_in.app_open() and not ways_in.app_linked()
    for h in (ways_in.app_line_html(), ways_in.app_line_html(film=True), offering.app_html(), pages.app_film_html(True),
              ways_in.cards_html()):
        assert ways_in.APP_ON in _text(h) and HREF_APP not in h
    assert "](" + "https://x" + guided_app.PATH not in offering.app_md("https://x")


@pytest.mark.parametrize("home", [True, False])
def test_the_app_film_follows_the_switch(client, state, home):
    page = client.get("/" if home else VIDEOS, headers=HTML).text
    film = _film(page, home)
    text = _text(film)
    _says(text, state)
    if state:
        assert HREF_APP in film and ways_in.OPEN_LINK in text and "mailto:" not in film
        assert ways_in.FILM_THEN in text                                 # the film's own last lines are from then
    else:
        assert HREF_APP not in film and "The Krusgraph app is in a closed test: ask to try it." in text
        assert 'href="mailto:' in film                                   # APFILM1's way to ask, kept while closed
    assert pages.APP_FILM_NOTE in text                                   # the film's own note is unchanged


def test_choose_follows_the_switch(client, state):
    page = client.get("/choose", headers=HTML).text
    block = re.search(r'<p class="muted tiny choose-app" id="app">.*?</p>', page, re.S).group(0)
    text = _text(block)
    assert offering.APP_WAY in text and f'href="{ways_in.PATH}"' in block
    _says(text, state)
    assert (HREF_APP in block) is state
    assert (HREF_APP in page) is state                                   # nowhere else on the page either
    md = client.get("/choose.md").text
    _says(md, state)
    assert offering.APP_WAY in md and bool(re.search(r"\]\([^)]*/app\)", md)) is state


def test_ways_follows_the_switch(client, state):
    page = client.get(ways_in.PATH, headers=HTML).text
    assert (HREF_APP in page) is state
    assert (ways_in.APP_ON in _text(page)) is state


def test_the_docs_say_the_same(client, state):
    md = client.get("/docs.md").text
    i = md.index("is a third way in, with the same rules.")
    para = md[i - 80:md.index("[Three ways in](/ways)", i)]
    assert (ways_in.app_line() in para) and ("closed test" in para) is (not state)
    page = client.get("/docs/get-started", headers=HTML)
    if page.status_code == 200 and "third way in" in page.text:
        _says(_text(page.text[page.text.index("third way in"):][:600]), state)
    arch = client.get(fabric_diagram.PAGE, headers=HTML).text
    role = re.search(r'<span>Krusgraph</span> <span class="fa-role">(.*?)</span>', arch).group(1)
    assert ("closed test" in role) is (not state) and ("open to everyone who signs in" in role) is state
    assert ways_in.app_line() in fabric_diagram.words_md()


def test_the_docs_film_line_follows_the_switch(client, state):
    md = client.get("/docs.md").text
    i = md.index("The Krusgraph app, 52 seconds:")
    line = md[i:md.index("\n", i)]
    assert ways_in.film_line() in line and not APP_LINK.search(line)
    assert ("closed test: ask to try it" in line) is (not state)


def test_llms_txt_says_the_same(client, state):
    t = client.get("/llms.txt").text
    line = next(x for x in t.splitlines() if x.startswith("- [Three ways in]"))
    assert (ways_in.SHORT_ON if state else ways_in.SHORT_OFF) in line
    assert ("closed test" in line) is (not state)


def test_app_is_linked_only_from_its_places_and_never_from_the_nav_or_footer(client, state):
    for path in LINKED:
        page = client.get(path, headers=HTML).text
        assert (HREF_APP in page) is state, path
        assert not APP_LINK.search(_nav_footer(page)), path
    for path in UNLINKED:
        r = client.get(path, headers=HTML)
        assert r.status_code == 200, path
        body = r.text if not path == fabric_diagram.PAGE else r.text.replace(_nav_footer(r.text), "")
        assert not APP_LINK.search(body), path


def test_no_page_says_closed_when_open_or_open_when_closed(client, state):
    for path in LINKED + ("/choose.md", "/llms.txt", "/docs.md", fabric_diagram.PAGE):
        text = _text(client.get(path, headers=HTML).text)
        if state:
            assert "closed test" not in _now(text) and "ask to try it" not in _now(text).lower(), path
        else:
            assert "open to everyone who signs in" not in text and ways_in.APP_ON not in text, path
