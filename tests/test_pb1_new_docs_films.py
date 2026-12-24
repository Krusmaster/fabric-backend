"""PB1 (29 November 2026): three newer explainer films, each the second film on a docs page, in DW1's pattern
(tests/test_dw1_docs_films.py checks the player, the files and the order for all of them):
"From business to builder" on "The short version", "The API from any MCP client" on "Use with Lovable" and
"Under the hood: a call from Claude" on the Answers page "What is an MCP server for Microsoft Fabric?". The file names
carry no third party's name (tests/test_n183_site.py), so the Claude film's files are krusgraph-docs-under-the-hood.*."""
import re

import pytest
from starlette.testclient import TestClient

from fabric_backend import pages, server

MEDIA = pages.HERE / "static" / "media"
FILMS = {
    "from-business-to-builder": ("/docs/concepts/the-short-version", "You know the business, not SQL."),
    "apis-through-mcp": ("/docs/build-from-a-plan/use-with-lovable", "Any MCP client works. Here it's Grok,"),
    "under-the-hood": ("/docs/answers/what-is-an-mcp-server-for-microsoft-fabric", "Claude is the MCP client."),
}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    monkeypatch.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    with TestClient(server.build_app()) as c:
        yield c


def test_each_new_film_is_the_second_on_its_page_after_the_text(client):
    for slug, (page, _first) in FILMS.items():
        f = pages.DOCS_FILM[slug]
        assert f["page"] == page and f["heading"] and f["line"].startswith(f'In {f["seconds"]} seconds: ')
        h = client.get(page).text
        art = h[h.index('<article class="prose docs">'):h.index("</article>")]
        ids = re.findall(r'<div class="dw-film" id="film-([a-z0-9-]+)">', art)
        assert len(ids) == 2 and ids[1] == slug, (page, ids)
        between = art[art.index(f'id="film-{ids[0]}"'):art.index(f'id="film-{slug}"')]
        assert len(re.findall(r"<p>", between)) >= 2, page


def test_the_new_files_have_no_third_party_name_and_stream():
    for slug in FILMS:
        names = [p.name for p in MEDIA.glob(f"krusgraph-docs-{slug}*")]
        assert sorted(names) == sorted(f"krusgraph-docs-{slug}{x}" for x in (".mp4", "-poster.webp", ".en.vtt")), names
        assert not [n for n in names if re.search(r"microsoft|anthropic|claude|lovable|grok|xai", n)], names
        head = (MEDIA / f"krusgraph-docs-{slug}.mp4").read_bytes()[:64 * 1024]
        assert 0 <= head.find(b"moov") < head.find(b"mdat"), slug


def test_the_vtt_says_what_the_film_says(client):
    for slug, (_page, first) in FILMS.items():
        vtt = client.get(f"/static/media/krusgraph-docs-{slug}.en.vtt").text
        assert vtt.split("\n")[3].startswith(first), vtt[:120]
        assert vtt.rstrip().endswith("Krusgraph. Count first.")
    grok = client.get("/static/media/krusgraph-docs-apis-through-mcp.en.vtt").text
    assert "Grok hasn't been tried yet." in grok                         # the film says so; the page claims no more


def test_the_apis_film_line_names_no_client_it_has_not_run_on():
    f = pages.DOCS_FILM["apis-through-mcp"]
    assert "Grok" not in f["line"] + f["label"] + f["heading"]
