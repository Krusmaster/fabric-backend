"""LINKS2: every docs page is reachable through the three discovery surfaces, with client registration off and on.

The surfaces are /llms.txt (and /llms-full.txt, which holds the text of every page), /sitemap.xml and the docs menu.
All three are made from one list, pages.docs_pages(): discovery.llms_txt() and discovery.sitemap_paths() read it, and
pages._docs_tree() draws the menu from it. These tests hold that in place from the outside, on what the site serves:
a page that the docs serve and a surface does not list fails here, and so does a surface that lists an address the
site does not answer with 200.

EXCLUDED is the only way to leave a page out of a surface, one reason per entry. It is empty today.
"""
import re

import pytest
from conftest import OnceClient
from starlette.testclient import TestClient

from fabric_backend import server
from fabric_backend.pages import docs_pages, docs_redirects

ORIGIN = "https://krusgraph.test"
MODES = ["", "1"]                                   # KRUSGRAPH_CLIENT_REGISTRATION off and on
SURFACES = ("llms.txt", "llms-full.txt", "sitemap.xml", "nav")

# surface -> {docs page path: why it is not listed there}. A path here must be a page the docs serve and must really be
# absent from that surface (test_the_exclusions_are_explained_and_still_needed), so an entry cannot outlive its reason.
# Addresses that only redirect (pages.docs_redirects()) are not docs pages and need no entry: no surface may list them.
EXCLUDED: dict[str, dict[str, str]] = {"llms.txt": {}, "llms-full.txt": {}, "sitemap.xml": {}, "nav": {}}

# Pages and a section added shortly before this round; named so that a rename is noticed here and not only by a reader.
RECENT_PAGES = ("/docs/reference/example-calls", "/docs/reference/when-a-call-fails", "/docs/reference/glossary", "/docs/whats-new")
SAP_PACK_PAGE, SAP_PACK_ANCHOR, SAP_PACK_HEADING = "/docs/concepts/sap-on-fabric", "what-the-sap-pack-recognises", "#### What the SAP pack recognises"


@pytest.fixture(params=MODES, ids=["registration-off", "registration-on"])
def site(request, monkeypatch):
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    monkeypatch.setenv("MCP_PUBLIC_URL", ORIGIN + "/mcp")
    monkeypatch.setenv("CONTACT_EMAIL", "hello@krusgraph.test")
    monkeypatch.setenv("ENTRA_CLIENT_ID", "cid-123")
    monkeypatch.delenv("COMPANY_ORGNR", raising=False)
    monkeypatch.delenv("PARTNER_SIGNIN", raising=False)
    monkeypatch.setenv("KRUSGRAPH_CLIENT_REGISTRATION", request.param)
    with TestClient(server.build_app()) as c:
        yield OnceClient(c)     # TESTSPEED1: the tests of one mode read the same surfaces and pages; each is fetched once


def _own(url: str) -> str | None:
    """The path of an address on this site (query string and fragment kept), or None for another site."""
    if url.startswith(ORIGIN):
        return url[len(ORIGIN):] or "/"
    return url if url.startswith("/") and not url.startswith("//") else None


def _nav(page_html: str) -> list[str]:
    """The links of the docs menu on one page: the tree of the parts and their pages, then the "more" list under it."""
    start = page_html.index('<ul class="docs-tree">')
    end = page_html.index("</ul>", page_html.index('<ul class="docs-tree docs-more">', start))
    return re.findall(r'href="([^"]+)"', page_html[start:end])


def _llms(client) -> list[str]:
    text = client.get("/llms.txt").text
    return [p for p in (_own(u) for u in re.findall(r"\]\(([^)\s]+)\)", text)) if p]


def _sitemap(client) -> list[str]:
    r = client.get("/sitemap.xml")
    assert r.status_code == 200
    locs = re.findall(r"<loc>([^<]+)</loc>", r.text)
    assert locs and all(x.startswith(ORIGIN) for x in locs), "a sitemap address on another origin"
    return [_own(x) for x in locs]


def _missing(paths: list[str], listed, surface: str) -> list[str]:
    return [p for p in paths if p not in listed and p not in EXCLUDED[surface]]


def test_the_docs_page_list_holds_the_recent_pages(site):
    paths = [x["path"] for x in docs_pages()]
    assert len(paths) > 100 and paths[0] == "/docs"
    for p in RECENT_PAGES + (SAP_PACK_PAGE,):
        assert p in paths, p
    assert not set(docs_redirects()) & set(paths), "an address that is both a page and a redirect"


def test_every_docs_page_is_in_llms_txt(site):
    """Each page is linked from /llms.txt by its own address (its Markdown twin, <path>.md, counts too)."""
    listed = set(_llms(site))
    listed |= {p[:-3] for p in listed if p.endswith(".md")}
    assert _missing([x["path"] for x in docs_pages()], listed, "llms.txt") == []
    assert "/llms-full.txt" in listed                      # the one-file version is named where an agent starts


def test_every_docs_page_is_in_llms_full_txt(site):
    """/llms-full.txt holds the text of every page: each page's own heading line is in it, and the SAP pack's part."""
    r = site.get("/llms-full.txt")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/plain")
    lines = set(r.text.splitlines())
    missing = []
    for x in docs_pages():
        if x["path"] in EXCLUDED["llms-full.txt"]:
            continue
        first = x["md"].strip().splitlines()[0]
        assert first.startswith("#"), x["path"]
        if first not in lines:
            missing.append(x["path"])
    assert missing == []
    assert SAP_PACK_HEADING in lines and "{{" not in r.text


def test_every_docs_page_is_in_the_sitemap(site):
    locs = _sitemap(site)
    assert len(locs) == len(set(locs)), "an address twice in the sitemap"
    assert _missing([x["path"] for x in docs_pages()], set(locs), "sitemap.xml") == []


def test_every_docs_page_is_in_the_nav(site):
    """The menu on /docs lists every page, and a page under a part is listed under that part's own link."""
    nav = _nav(site.get("/docs").text)
    pages = docs_pages()
    assert _missing([x["path"] for x in pages], set(nav), "nav") == []
    assert len(nav) == len(set(nav)), "an address twice in the menu"
    order = [p for p in nav if p in {x["path"] for x in pages}]
    assert order == [x["path"] for x in pages if x["path"] not in EXCLUDED["nav"]], "the menu is not in reading order"


def test_the_sap_pack_section_can_be_reached(site):
    """The SAP pack's list is a part of a page, not a page: the page links to it and the heading has that address."""
    html = site.get(SAP_PACK_PAGE).text
    assert f'id="{SAP_PACK_ANCHOR}"' in html and f'href="#{SAP_PACK_ANCHOR}"' in html
    md = site.get(SAP_PACK_PAGE + ".md")
    assert md.status_code == 200 and SAP_PACK_HEADING in md.text.splitlines()


def test_no_surface_lists_an_address_the_site_does_not_serve(site):
    """Every address of this site that /llms.txt, the sitemap or the menu lists answers 200: not 404, and not a
    redirect either (an address that moved is listed by where it is now). Each docs page also has its Markdown twin
    and carries the same menu as /docs, so a page reached from any surface leads on to every other page."""
    pages = [x["path"] for x in docs_pages()]
    docs_html = site.get("/docs").text
    nav = _nav(docs_html)
    listed = {"llms.txt": _llms(site), "sitemap.xml": _sitemap(site), "nav": nav}
    got: dict[str, tuple[int, str]] = {}

    def fetch(path: str) -> tuple[int, str]:
        if path not in got:
            r = site.get(path, follow_redirects=False)
            got[path] = (r.status_code, r.text if path in pages else "")
        return got[path]

    bad = sorted({(surface, p, fetch(p)[0]) for surface, paths in listed.items() for p in paths if fetch(p)[0] != 200})
    assert bad == [], bad
    moved = set(docs_redirects())
    assert not [(s, p) for s, paths in listed.items() for p in paths if p.split("#")[0].split("?")[0] in moved]
    stray = sorted({(s, p) for s, paths in listed.items() for p in paths
                    if p.startswith("/docs/") and p not in pages and not (p.endswith(".md") and p[:-3] in pages)})
    assert stray == [], stray                              # a docs address on a surface is a page of the page list
    for p in pages:
        status, html = fetch(p)
        assert status == 200, p
        assert _nav(html) == nav, f"the menu on {p} differs from the menu on /docs"
        assert site.get(p + ".md").status_code == 200, p + ".md"
    assert site.get("/docs/no-such-page-links2").status_code == 404      # the check above can tell a page from a miss


def test_the_exclusions_are_explained_and_still_needed(site):
    assert set(EXCLUDED) == set(SURFACES)
    pages = {x["path"]: x for x in docs_pages()}
    llms = set(_llms(site))
    full = set(site.get("/llms-full.txt").text.splitlines())
    there = {"llms.txt": lambda p: p in llms or p + ".md" in llms,
             "llms-full.txt": lambda p: pages[p]["md"].strip().splitlines()[0] in full,
             "sitemap.xml": lambda p, locs=set(_sitemap(site)): p in locs,
             "nav": lambda p, nav=set(_nav(site.get("/docs").text)): p in nav}
    for surface, entries in EXCLUDED.items():
        for path, reason in entries.items():
            assert isinstance(reason, str) and len(reason.split()) >= 4, f"{surface} {path}: say why in a sentence"
            # an entry for a page that only one registration mode has is checked in the mode that has it
            if path in pages:
                assert not there[surface](path), f"{path} is in {surface}: the exclusion is no longer needed"
    for path in {p for entries in EXCLUDED.values() for p in entries}:
        assert path.startswith("/docs"), f"{path} is not a docs address"
