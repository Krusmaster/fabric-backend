"""GQ1 (29 November 2026): the explainer film "Why a graph, and why GraphQL" as the third film on the docs page "How
Krusgraph uses graph theory", after the algorithms film, in DW1's pattern (tests/test_dw1_docs_films.py checks the
player, the files and the order for every docs film). The file names carry no third party's name (tests/test_n183_site.py),
so the files are krusgraph-docs-why-a-graph.*. The film's footnote cites Brito, Mombach & Valente (2019); the page's line
repeats no number from it."""
import re

import pytest
from starlette.testclient import TestClient

from fabric_backend import pages, server

MEDIA = pages.HERE / "static" / "media"
SLUG = "why-a-graph"
PAGE = "/docs/concepts/how-krusgraph-uses-graph-theory"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    monkeypatch.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    with TestClient(server.build_app()) as c:
        yield c


def test_the_film_is_the_third_on_the_graph_theory_page(client):
    f = pages.DOCS_FILM[SLUG]
    assert f["page"] == PAGE and f["heading"] == "Why a graph, and why GraphQL"
    assert f["line"].startswith(f'In {f["seconds"]} seconds: ')
    h = client.get(PAGE).text
    art = h[h.index('<article class="prose docs">'):h.index("</article>")]
    ids = re.findall(r'<div class="dw-film" id="film-([a-z0-9-]+)">', art)
    assert ids == ["graph-theory", "graph-algorithms", SLUG], ids
    assert '<h2 class="dw-film-h">Why a graph, and why GraphQL</h2>' in art          # HEAD2: directly under the h1, so an h2
    assert '<h3 class="dw-film-h">' not in art


def test_the_files_have_no_third_party_name_and_stream():
    names = sorted(p.name for p in MEDIA.glob(f"krusgraph-docs-{SLUG}*"))
    assert names == sorted(f"krusgraph-docs-{SLUG}{x}" for x in (".mp4", "-poster.webp", ".en.vtt")), names
    assert not [n for n in names if re.search(r"microsoft|anthropic|claude|lovable|grok|xai|graphql", n)], names
    head = (MEDIA / f"krusgraph-docs-{SLUG}.mp4").read_bytes()[:64 * 1024]
    assert 0 <= head.find(b"moov") < head.find(b"mdat")


def test_the_vtt_says_what_the_film_says(client):
    vtt = client.get(f"/static/media/krusgraph-docs-{SLUG}.en.vtt").text
    assert vtt.split("\n")[3] == "Your data lives in tables."
    assert "No relationships, no nesting." in vtt and "Creating a new API is experimental." in vtt
    assert vtt.rstrip().endswith("Krusgraph. Count first.")


def test_the_line_claims_no_number_from_the_study():
    f = pages.DOCS_FILM[SLUG]
    assert not re.search(r"\d+\s*%", f["line"] + f["label"] + f["heading"])
