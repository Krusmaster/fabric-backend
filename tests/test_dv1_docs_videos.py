"""DV1 (2 December 2026): the films that suit the website, in the docs. The founder: "har vi videos vi tycker passar på
hemsidan kan vi lägga upp dem i docs och lägga till en dokumentation till det".

- The docs page "Videos" (/docs/get-started/videos): the six tutorials on Krusgraph in Claude and the first two films on
  Krusgraph for Fabric as players, each with its length, its captions file and a transcript read from the track; the
  docs explainers listed with their pages (they play there); the published "Fabric explained" parts as plain links to
  YouTube (no embed: the pages' CSP is default-src 'self', and the privacy page says the pages load nothing from
  elsewhere).
- The relevant film also on its subject's page: the first tutorial on "Connect", the doubled-total tutorial on "Why is my
  Power BI total doubled?" (the tutorials only where client registration is on, as at krusgraph.com: they paste
  krusgraph.com/mcp/connect), the two Fabric films on "What the Krusgraph item does".
- Every player: native controls, playsinline, no autoplay, preload="none", a poster, the English track (offered, not on
  by default: the captions are burned in), a download fallback, an aria-label and the note as a figcaption.
- The files are served from static/media, small, faststart, with no third party's name in a file name.
tests/test_dv1_videos_browser.py checks the pages in Chromium at 390 px: no sideways scroll, nothing from another host,
nothing played or fetched before a play, and the players reachable from the keyboard."""
import html as _html
import re

import pytest
from starlette.testclient import TestClient

from fabric_backend import discovery, pages, server

MEDIA = pages.HERE / "static" / "media"
VIDEOS = "/docs/get-started/videos"
TUTORIALS = ["tutorial-keys-and-joins", "tutorial-doubled-totals", "tutorial-model-and-report", "tutorial-graphql-api",
             "tutorial-ontology", "tutorial-data-agent"]
FABRIC = ["workload-keys-and-links", "workload-decide"]
SLUGS = TUTORIALS + FABRIC
# the subject pages and the films on them, in order
SUBJECT = {
    "/docs/get-started/connect": ["tutorial-keys-and-joins"],
    "/docs/answers/why-is-my-power-bi-total-doubled": ["tutorial-doubled-totals"],
    "/docs/krusgraph-for-fabric/what-the-krusgraph-model-item-does": ["workload-keys-and-links", "workload-decide"],
    # DOC-BPS2: the same two films under the limited-time workload offer for Business Process Solutions users
    "/docs/concepts/business-process-solutions-and-krusgraph": ["workload-keys-and-links", "workload-decide"],
}
YOUTUBE = ["vz2VJRxnCCg", "5NfU7x3XKtU", "orAPF_QlJ4I", "W0DC5wNHtds"]     # Fabric explained, parts 1-4, published
MB = 1024 * 1024


@pytest.fixture(scope="module")
def client():
    mp = pytest.MonkeyPatch()
    mp.setenv("PRODUCT_NAME", "Krusgraph")
    mp.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    mp.setenv("KRUSGRAPH_CLIENT_REGISTRATION", "1")              # as at krusgraph.com: Claude adds krusgraph.com/mcp/connect
    with TestClient(server.build_app()) as c:
        yield c
    mp.undo()


def test_without_registration_the_claude_tutorials_stay_out(client, monkeypatch):
    """The tutorials say "paste krusgraph.com/mcp/connect", the address only a server with client registration has
    (tests/test_site.py keeps /mcp/connect off the pages otherwise). A server without it shows the Fabric films only."""
    monkeypatch.setenv("KRUSGRAPH_CLIENT_REGISTRATION", "")
    art = _article(client.get(VIDEOS).text)
    assert [s for s, _ in _films(art)] == FABRIC and "/mcp/connect" not in art and "Krusgraph in Claude" not in art
    for path in ("/docs/get-started/connect", "/docs/answers/why-is-my-power-bi-total-doubled"):
        assert 'class="dv-film"' not in client.get(path).text, path
    assert "krusgraph-tutorial-" not in client.get(VIDEOS + ".md").text


def _article(h: str) -> str:
    return h[h.index('<article class="prose docs">'):h.index("</article>")]


def _films(art: str) -> list[tuple[str, str]]:
    return re.findall(r'<div class="dv-film" id="film-([a-z0-9-]+)">(.*?)\n</div>', art, re.S)


def test_the_films_and_their_files():
    assert [f["slug"] for f in pages.GUIDE_FILMS] == SLUGS
    for f in pages.GUIDE_FILMS:
        assert f["kind"] == ("claude" if f["slug"] in TUTORIALS else "fabric")
        assert 38 <= f["seconds"] <= 45 and f["line"].endswith(".") and f["title"]
        for key, ext in (("mp4", ".mp4"), ("poster", "-poster.webp"), ("vtt", ".en.vtt")):
            assert f[key] == f'/static/media/krusgraph-{f["slug"]}{ext}' and (MEDIA / f[key].rsplit("/", 1)[1]).is_file()


def test_the_videos_page_is_in_the_docs_menu_and_the_sitemap(client):
    assert VIDEOS in [x["path"] for x in pages.docs_pages()]
    assert VIDEOS in discovery.sitemap_paths()
    assert f"<loc>https://krusgraph.test{VIDEOS}</loc>" in client.get("/sitemap.xml").text or VIDEOS in client.get("/sitemap.xml").text
    h = client.get(VIDEOS)
    assert h.status_code == 200 and f'href="{VIDEOS}" aria-current="page"' in h.text
    assert client.get(VIDEOS + ".md").status_code == 200


def test_the_videos_page_shows_every_film_with_length_captions_and_transcript(client):
    art = _article(client.get(VIDEOS).text)
    films = _films(art)
    assert [s for s, _ in films] == SLUGS
    for slug, block in films:
        f = pages.GUIDE_FILM[slug]
        assert f'{f["seconds"]} seconds.' in block
        assert f'<a href="{f["vtt"]}">Captions (WebVTT)</a>' in block and f'<a href="{f["mp4"]}">MP4</a>' in block
        tr = re.search(r'<details class="dv-film-tr"><summary>Transcript: [^<]+</summary><p>(.*?)</p></details>', block, re.S)
        assert tr, slug
        words = _html.unescape(tr.group(1))
        assert words == pages.film_transcript(f["vtt"]) and len(words.split()) > 40, slug
        assert "Start Krusgraph Pick" not in words
    # the explainers are listed with the page each plays on, not embedded a second time
    for f in pages.DOCS_FILMS:
        assert f'<a href="{f["page"]}">{_html.escape(f["label"], quote=False)}</a>, {f["seconds"]} seconds:' in art, f["slug"]
    assert "krusgraph-docs-" not in art and "krusgraph-vision-" not in art


def test_the_videos_page_follows_the_wording_rule(client):
    h = client.get(VIDEOS).text
    art = _html.unescape(re.sub(r"<[^>]+>", " ", _article(h)))
    intro = _html.unescape(re.search(r"<p>(.*?)</p>", _article(h), re.S).group(1))
    # MSG1: the intro stays at outcome level: no column or table names, no tool names, no code
    assert "We find the links between your systems, and from that you easily create items, artifacts and data products to use in Power BI." in intro
    assert "<code>" not in intro and "_" not in intro and "_id" not in art.split("Krusgraph in Claude")[0]
    desc = _html.unescape(re.search(r'<meta name="description" content="([^"]*)"', h).group(1))
    assert desc.startswith("Short films on what Krusgraph does for you.")
    assert "Krusgraph for Fabric is in public preview." in art
    assert "Made with AI. Synthetic data. Krusgraph is independent and not affiliated with Microsoft or Anthropic." in art
    assert "Made with AI. Synthetic data. Krusgraph is independent and not affiliated with Microsoft." in art
    assert not re.search(r"(?:€|\$|SEK|EUR|USD|kr\b|per month|/month|(?<!list )price|pricing)", art, re.I)   # no prices ("list price" is a column a tutorial says)


def test_fabric_explained_is_linked_not_embedded(client):
    h = client.get(VIDEOS).text
    art = _article(h)
    for vid in YOUTUBE:
        assert f'<a href="https://www.youtube.com/watch?v={vid}">' in art
    assert "<iframe" not in h and "youtube-nocookie" not in h and "youtube.com/embed" not in h
    assert "nothing from YouTube loads on this page" in _html.unescape(art)
    # no other host in anything the page loads by itself
    loads = [u for u in re.findall(r'<(?:script|img|source|track|video|link|iframe)\b[^>]*?(?:src|poster|href)="([^"]+)"', h)
             if not u.startswith("https://krusgraph.test/")]             # the page's own canonical address
    assert loads and all(u.startswith("/") and not u.startswith("//") for u in loads), [u for u in loads if not u.startswith("/")]
    csp = client.get(VIDEOS).headers["content-security-policy"]
    assert "default-src 'self'" in csp and "frame-src" not in csp and "youtube" not in csp


def test_each_subject_page_has_its_films_after_its_text(client):
    for path, slugs in SUBJECT.items():
        art = _article(client.get(path).text)
        got = [s for s, _ in _films(art)]
        assert got == slugs, (path, got)
        h1 = art.index("<h1")
        first = art.index(f'id="film-{slugs[0]}"')
        assert len(re.findall(r"<p>", art[h1:first])) >= 2, path              # where the text reaches its subject
        for _s, block in _films(art):
            assert "Transcript" not in block                                   # the transcript is on Videos
    for p in pages.docs_pages():
        if p["path"] not in SUBJECT and p["path"] != VIDEOS:
            assert 'class="dv-film"' not in client.get(p["path"]).text, p["path"]
    for path in ("/", "/docs", "/start", "/check"):
        assert 'class="dv-film"' not in client.get(path).text, path


@pytest.mark.parametrize("path", [VIDEOS] + list(SUBJECT))
def test_each_player_follows_the_pattern(client, path):
    art = _article(client.get(path).text)
    films = _films(art)
    assert films
    for slug, block in films:
        f = pages.GUIDE_FILM[slug]
        video = re.search(r"<video\b[^>]*>", block).group(0)
        for attr in ("controls", 'preload="none"', "playsinline", 'width="1920"', 'height="1080"', f'poster="{f["poster"]}"',
                     f'aria-label="{_html.escape(f["aria"])}"'):
            assert attr in video, (slug, attr)
        assert "autoplay" not in video and "muted" not in video and " loop" not in video
        assert f'<source src="{f["mp4"]}" type="video/mp4">' in block
        track = re.search(r"<track\b[^>]*>", block).group(0)
        assert track == f'<track kind="captions" srclang="en" label="English" src="{f["vtt"]}">', slug   # not default
        assert f'<a href="{f["mp4"]}">Download it as MP4</a>' in block
        assert f'<figcaption class="muted tiny so-film-note">{_html.escape(f["note"], quote=False)}</figcaption>' in block
        assert f'<h3 class="dv-film-h">{_html.escape(f["title"], quote=False)}</h3>' in block    # no id: "On this page" unchanged
        assert "AI-generated voice and music" in f["aria"] and "synthetic data" in f["aria"]
    assert "autoplay" not in art and 'preload="auto"' not in art and "<iframe" not in art


def test_the_notes_name_the_right_companies():
    for f in pages.GUIDE_FILMS:
        if f["kind"] == "claude":
            assert f["note"] == "Made with AI. Synthetic data. Krusgraph is independent and not affiliated with Microsoft or Anthropic."
        else:
            assert f["note"].startswith("Krusgraph for Fabric is in public preview. Made with AI. Synthetic data.")
            assert f["note"].endswith("not affiliated with Microsoft.")


def test_the_markdown_twins_name_each_film(client):
    for path, slugs in list(SUBJECT.items()) + [(VIDEOS, SLUGS)]:
        md = client.get(path + ".md").text
        assert re.findall(r"\[Film\]\((/static/media/krusgraph-(?:tutorial|workload)-[^)]+\.mp4)\)", md) == \
            [pages.GUIDE_FILM[s]["mp4"] for s in slugs], path
        assert all(f'[Captions]({pages.GUIDE_FILM[s]["vtt"]})' in md for s in slugs)
    assert "youtube.com/watch?v=" + YOUTUBE[0] in client.get(VIDEOS + ".md").text


def test_the_links_on_the_videos_page_resolve(client):
    art = _article(client.get(VIDEOS).text)
    own = sorted({u.split("#")[0] for u in re.findall(r'(?:href|src|poster)="(/[^"]*)"', art)} - {""})
    assert len(own) > 30
    for u in own:
        r = client.get(u, headers={"Range": "bytes=0-1023"}, follow_redirects=False)
        assert r.status_code in (200, 206), (u, r.status_code)
    ext = set(re.findall(r'href="(https?://[^"]+)"', art))
    assert ext == {f"https://www.youtube.com/watch?v={v}" for v in YOUTUBE}, ext


def test_the_files_are_small_streamable_and_named_for_us(client):
    total = 0
    for slug in SLUGS:
        for name, kind in ((f"krusgraph-{slug}.mp4", "video/mp4"), (f"krusgraph-{slug}-poster.webp", "image/webp"),
                           (f"krusgraph-{slug}.en.vtt", "text/vtt")):
            r = client.get(f"/static/media/{name}", headers={"Range": "bytes=0-1023"})
            assert r.status_code in (200, 206) and r.headers["content-type"].startswith(kind), name
        mp4 = MEDIA / f"krusgraph-{slug}.mp4"
        assert mp4.stat().st_size < 4 * MB, slug                              # the 16:9 renders, 3.0 to 3.4 MB
        total += mp4.stat().st_size
        head = mp4.read_bytes()[:64 * 1024]
        assert 0 <= head.find(b"moov") < head.find(b"mdat"), slug             # faststart: metadata first
        poster = MEDIA / f"krusgraph-{slug}-poster.webp"
        assert poster.stat().st_size < 150 * 1024 and poster.read_bytes()[8:12] == b"WEBP", slug
    assert total < 30 * MB, total
    names = [p.name for p in MEDIA.glob("krusgraph-tutorial-*")] + [p.name for p in MEDIA.glob("krusgraph-workload-*")]
    assert len(names) == 3 * len(SLUGS)
    assert not [n for n in names if re.search(r"microsoft|anthropic|claude|lovable|fabric-logo|copilot", n)], names


@pytest.mark.parametrize("slug", SLUGS)
def test_the_tracks_are_webvtt_and_say_what_the_film_says(client, slug):
    vtt = client.get(f"/static/media/krusgraph-{slug}.en.vtt").text
    cues = re.findall(r"^(\d\d:\d\d:\d\d\.\d{3}) --> (\d\d:\d\d:\d\d\.\d{3})$", vtt, re.M)
    assert vtt.startswith("WEBVTT\n\n") and 8 <= len(cues) <= 16 and vtt.count(" --> ") == len(cues)
    assert not re.search(r"^\d+$", vtt, re.M)                                 # no SRT cue numbers left
    assert all(a < b for a, b in cues) and all(cues[i][1] <= cues[i + 1][0] for i in range(len(cues) - 1))
    text = " ".join(pages.vtt_text(f"/static/media/krusgraph-{slug}.en.vtt"))
    assert "Krusgraph Model" not in text                                       # WT5: the films say "Krusgraph"
    if slug in TUTORIALS:
        assert "Start Krusgraph" in text and text.endswith("Try it at krusgraph.com")
    else:
        assert "Krusgraph for Fabric is in public preview." in text
