"""DW1 (29 November 2026): the 17 docs explainer films, each on its docs page. A page's first film sits at the top under
one short line ("In 43 seconds: ..."); a second or third film has its own heading and sits where the page's text reaches
its subject (verify on "Review, check, then create", the algorithms on the graph theory page, the data agent and lineage
and drift on "One plan, five Fabric pieces"). Every player follows GR2's and VS1's pattern: native controls, playsinline,
no autoplay, preload="none", a poster, the WebVTT track offered but not on by default (the captions are burned in), a
download fallback, an aria-label naming the AI voice and music and the figcaption "Made with AI. Synthetic data."
Also: the pipeline is called created live wherever the site lists it (concepts.py now agrees with tool_status and the
Answers facts, docs/LIVE-TEST.md: pipeline_shop, run 9de8bc49, 7 November 2026)."""
import html as _html
import re

import pytest
from starlette.testclient import TestClient

from fabric_backend import answer_pages, concepts, pages, server

MEDIA = pages.HERE / "static" / "media"
NOTE = "Made with AI. Synthetic data."
SLUGS = ["the-short-version", "how-relationships-are-inferred", "review-check-then-create", "verify-what-was-built",
         "keep-your-review", "why-is-my-power-bi-total-doubled", "krusgraph-for-fabric", "data-products", "graph-theory",
         "graph-algorithms", "ontologies", "create-in-fabric", "data-agent", "lineage-and-drift", "app-on-onelake",
         "security", "what-is-mcp"]
# PB1 (29 November 2026): three newer films, each a page's second film (tests/test_pb1_new_docs_films.py)
PB1 = ["from-business-to-builder", "apis-through-mcp", "under-the-hood"]
# GQ1 (29 November 2026): "Why a graph, and why GraphQL", the graph theory page's third film (tests/test_gq1_why_a_graph_film.py)
GQ1 = ["why-a-graph"]
SLUGS = SLUGS + PB1 + GQ1
# the page of each film (PRODUCT_NAME=Krusgraph), in the order the films appear on it
PAGES = {
    "/docs/concepts/the-short-version": ["the-short-version", "from-business-to-builder"],
    "/docs/concepts/how-relationships-are-inferred": ["how-relationships-are-inferred"],
    "/docs/concepts/how-krusgraph-uses-graph-theory": ["graph-theory", "graph-algorithms", "why-a-graph"],
    "/docs/concepts/ontologies": ["ontologies"],
    "/docs/concepts/data-products": ["data-products"],
    "/docs/explore-and-check/review-check-then-create": ["review-check-then-create", "verify-what-was-built"],
    "/docs/explore-and-check/keep-your-review": ["keep-your-review"],
    "/docs/build-from-a-plan/one-plan-five-fabric-pieces": ["create-in-fabric", "data-agent", "lineage-and-drift"],
    "/docs/build-from-a-plan/use-with-lovable": ["app-on-onelake", "apis-through-mcp"],
    "/docs/krusgraph-for-fabric": ["krusgraph-for-fabric"],
    "/docs/hosting-and-permissions/what-it-accesses": ["security"],
    "/docs/answers/why-is-my-power-bi-total-doubled": ["why-is-my-power-bi-total-doubled"],
    "/docs/answers/what-is-an-mcp-server-for-microsoft-fabric": ["what-is-mcp", "under-the-hood"],
}
HEADINGS = {"verify-what-was-built": "After the build: verify", "graph-algorithms": "Under the hood: the algorithms",
            "data-agent": "The data agent", "lineage-and-drift": "Before a change: lineage and drift",
            "from-business-to-builder": "From business to builder", "apis-through-mcp": "The API from any MCP client",
            "under-the-hood": "Under the hood: a call from Claude", "why-a-graph": "Why a graph, and why GraphQL"}
# what each film's VTT says first and last (converted from its SRT)
FIRST = {"the-short-version": "Krusgraph starts from your tables,", "verify-what-was-built": "You built it.",
         "graph-algorithms": "Tables are nodes.", "what-is-mcp": "What is an MCP server"}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    monkeypatch.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    with TestClient(server.build_app()) as c:
        yield c


def _article(h: str) -> str:
    return h[h.index('<article class="prose docs">'):h.index("</article>")]


def _films(art: str) -> list[tuple[str, str]]:
    return re.findall(r'<div class="dw-film" id="film-([a-z0-9-]+)">(.*?</figure>)\s*</div>', art, re.S)


def test_seventeen_films_each_on_one_page():
    assert [f["slug"] for f in pages.DOCS_FILMS] == SLUGS and len(SLUGS) == 17 + len(PB1) + len(GQ1)
    assert sorted(s for ss in PAGES.values() for s in ss) == sorted(SLUGS)
    for f in pages.DOCS_FILMS:
        assert f["slug"] in PAGES[f["page"]], f["slug"]
        assert bool(f["heading"]) == (f["slug"] in HEADINGS) and f["heading"] == HEADINGS.get(f["slug"], "")
        assert f["line"].startswith(f'In {f["seconds"]} seconds: ') and f["line"].endswith(".")
        assert "vision" not in (f["line"] + f["label"] + f["aria"]).lower()


def test_every_page_has_its_films_in_order_and_no_other(client, monkeypatch):
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    paths = {p["path"] for p in pages.docs_pages()}
    assert set(PAGES) <= paths, set(PAGES) - paths
    for p in sorted(paths):
        h = client.get(p).text
        got = [s for s, _ in _films(_article(h))]
        assert got == PAGES.get(p, []), (p, got)
        assert h.count("krusgraph-docs-") == 0 if p not in PAGES else True
    for path in ("/", "/docs", "/start", "/check"):
        assert "krusgraph-docs-" not in client.get(path).text, path


def test_each_player_follows_the_pattern(client):
    for p, slugs in PAGES.items():
        art = _article(client.get(p).text)
        for slug, block in _films(art):
            f = pages.DOCS_FILM[slug]
            video = re.search(r"<video\b[^>]*>", block).group(0)
            for attr in ("controls", 'preload="none"', "playsinline", 'width="1920"', 'height="1080"',
                         f'poster="{f["poster"]}"', f'aria-label="{_html.escape(f["aria"])}"'):
                assert attr in video, (slug, attr)
            assert "AI-generated voice and music" in f["aria"]
            assert "autoplay" not in video and "muted" not in video and " loop" not in video
            assert f'<source src="{f["mp4"]}" type="video/mp4">' in block
            track = re.search(r"<track\b[^>]*>", block).group(0)
            assert track == f'<track kind="captions" srclang="en" label="English" src="{f["vtt"]}">', slug   # not default
            assert f'<a href="{f["mp4"]}">Download it as MP4</a>' in block
            assert f'<figcaption class="muted tiny so-film-note">{NOTE}</figcaption>' in block
            assert f'<p class="dw-film-line">{_html.escape(f["line"], quote=False)}</p>' in block
            urls = set(re.findall(r'(?:src|href|poster)="([^"]+)"', block))
            assert urls == {f"/static/media/krusgraph-docs-{slug}{x}" for x in (".mp4", "-poster.webp", ".en.vtt")}, urls
            if f["heading"]:                        # HEAD2: each stands directly under its page's h1, so it is an h2
                assert f'<h2 class="dw-film-h">{_html.escape(f["heading"])}</h2>' in block
                assert "<h3" not in block
            else:
                assert not re.search(r"<h[1-6]", block)
        assert "<iframe" not in art and "autoplay" not in art and 'preload="auto"' not in art and 'preload="metadata"' not in art


def test_the_first_film_is_at_the_top_and_the_others_after_the_text(client):
    for p, slugs in PAGES.items():
        art = _article(client.get(p).text)
        h1 = art.index("<h1")
        first = art.index(f'id="film-{slugs[0]}"')
        assert h1 < first, p
        before = re.sub(r"<[^>]+>", " ", art[art.index(">", h1) + 1:first])
        if "/docs/answers/" in p:                                        # after the short answer, which stays first
            assert "Short answer:" in before and len(re.findall(r"<p>", art[h1:first])) == 1, p
        else:
            assert "<p>" not in art[h1:first].split("</h1>", 1)[1], p     # nothing but the heading above it
        for s in slugs[1:]:
            i = art.index(f'id="film-{s}"')
            assert len(re.findall(r"<p>", art[first:i])) >= 2, (p, s)    # the page's text comes between
    otp = re.search(r'<aside class="docs-otp">.*?</aside>', client.get("/docs/build-from-a-plan/one-plan-five-fabric-pieces").text,
                    re.S)
    assert otp is None or "The data agent" not in otp.group(0)          # the films' headings have no id


def test_the_short_line_does_not_become_the_description(client):
    for p in PAGES:
        desc = _html.unescape(re.search(r'<meta name="description" content="([^"]*)"', client.get(p).text).group(1))
        assert "seconds:" not in desc and "Made with AI" not in desc, (p, desc)


def test_the_files_are_served_small_and_ready_to_stream(client):
    for slug in SLUGS:
        for name, kind in ((f"krusgraph-docs-{slug}.mp4", "video/mp4"), (f"krusgraph-docs-{slug}-poster.webp", "image/webp"),
                           (f"krusgraph-docs-{slug}.en.vtt", "text/vtt")):
            r = client.get(f"/static/media/{name}", headers={"Range": "bytes=0-1023"})
            assert r.status_code in (200, 206) and r.headers["content-type"].startswith(kind), name
        mp4 = MEDIA / f"krusgraph-docs-{slug}.mp4"
        limit = 5 if slug in PB1 + GQ1 else 4                               # PB1's and GQ1's masters are 3.5 to 4.7 MB
        assert mp4.stat().st_size < limit * 1024 * 1024, slug              # the masters copied unchanged, 2.3 to 3.8 MB
        head = mp4.read_bytes()[:64 * 1024]
        assert 0 <= head.find(b"moov") < head.find(b"mdat"), slug          # faststart: metadata first
        poster = MEDIA / f"krusgraph-docs-{slug}-poster.webp"
        assert poster.stat().st_size < 150 * 1024 and poster.read_bytes()[8:12] == b"WEBP", slug
    # no third party's name in a file name (tests/test_n183_site.py): the Lovable film is "app-on-onelake"
    assert not [p.name for p in MEDIA.glob("krusgraph-docs-*") if "lovable" in p.name]
    total = sum((MEDIA / f"krusgraph-docs-{s}.mp4").stat().st_size for s in SLUGS)
    assert total < 75 * 1024 * 1024, total


@pytest.mark.parametrize("slug", SLUGS)
def test_the_vtt_tracks_are_converted_from_the_srt(client, slug):
    vtt = client.get(f"/static/media/krusgraph-docs-{slug}.en.vtt").text
    cues = re.findall(r"^(\d\d:\d\d:\d\d\.\d{3}) --> (\d\d:\d\d:\d\d\.\d{3})$", vtt, re.M)
    assert vtt.startswith("WEBVTT\n\n") and 8 <= len(cues) <= 16 and vtt.count(" --> ") == len(cues)
    assert not re.search(r"^\d+$", vtt, re.M)                                 # no SRT cue numbers left
    assert all(a < b for a, b in cues) and all(cues[i][1] <= cues[i + 1][0] for i in range(len(cues) - 1))
    assert "Krusgraph. Count first." in vtt
    if slug in FIRST:
        assert vtt.split("\n")[3].startswith(FIRST[slug]), vtt[:120]


def test_the_markdown_twin_names_each_film(client):
    for p, slugs in PAGES.items():
        md = client.get(p + ".md").text
        urls = re.findall(r"\]\((/static/media/krusgraph-docs-[^)]+\.mp4)\)", md)
        assert urls == [pages.DOCS_FILM[s]["mp4"] for s in slugs], (p, urls)
        assert NOTE in md


def test_docs_source_has_a_figure_per_film_and_no_raw_html():
    md = (pages.HERE / "page_templates" / "DOCS.md").read_text(encoding="utf-8")
    assert re.findall(r"<!-- figure:docs-film-([a-z0-9-]+) -->", md) and "<video" not in md
    assert sorted(re.findall(r"<!-- figure:docs-film-([a-z0-9-]+) -->", md)) == sorted(SLUGS)


def test_the_pipeline_is_created_live_everywhere_the_site_lists_it(client):
    from fabric_backend import tool_status as ts
    assert ts.short("create_pipeline") == "created live" and "create_pipeline" in ts.RAN_LIVE
    created, _updated, not_yet = answer_pages.built_live()
    assert "a pipeline" in created and "a pipeline" not in not_yet
    row = next(x for x in concepts.outputs() if x[0].startswith("Pipeline"))
    assert row[1] == "live" and row[2].startswith("created live") and "not yet created live" not in row[2]
    for p in ("/docs/concepts/how-they-connect", "/docs/concepts/where-it-runs"):
        text = _html.unescape(client.get(p).text)
        assert "create_pipeline creates it (dry run by default; not yet created live)" not in text, p
    full = client.get("/llms-full.txt").text
    assert "create_pipeline creates it (dry run by default; not yet created live)" not in full
