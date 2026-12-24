"""2026-12-24, round QA2: two things a live check found on the site.

(1) No internal link on a rendered page points at an address that only answers with a redirect (the docs pages that
moved, `pages.docs_redirects()`, and the short redirects in `pages.REDIRECTS`): links go straight to the final address;
the redirects themselves stay for addresses kept elsewhere. (2) A bare https address inside a code span stays text: the
curl example on /docs/get-started/other-mcp-clients made /oauth/register a link, which answers 405 to a GET.
Nothing here touches the network."""
from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from fabric_backend import pages, why
from fabric_backend.pages import PAGES, docs_pages
from test_client_registration import BASE, client, env, keys  # noqa: F401  (Entra faked, a memory store)

PKG = Path(pages.__file__).parent


def _moved() -> set[str]:
    return set(pages.docs_redirects()) | set(pages.REDIRECTS)


def _path(href: str) -> str | None:
    """The path of an internal link, or None for one that leaves the site."""
    if href.startswith("/") and not href.startswith("//"):
        return urlsplit(href).path.rstrip("/") or "/"
    if href.startswith(BASE + "/"):
        return urlsplit(href).path.rstrip("/") or "/"
    return None


@pytest.fixture(params=[True, False], ids=["registration-on", "registration-off"])
def site(env, request):  # noqa: F811
    with client(on=request.param, dcr=request.param, env=env) as c:
        yield c


def test_no_rendered_page_links_to_an_address_that_redirects(site):
    moved, bad = _moved(), []
    paths = sorted(set(PAGES) | {"/docs", "/privacy", "/lovable", "/local", "/blog"} | {p["path"] for p in docs_pages()})
    for page in paths:
        r = site.get(page)
        if r.status_code != 200 or not r.headers["content-type"].startswith("text/html"):
            continue
        for href in re.findall(r'<a\b[^>]*\bhref="([^"]+)"', r.text):
            p = _path(href.replace("&amp;", "&"))
            if p in moved:
                bad.append((page, href))
    assert not bad, bad


def test_the_why_points_link_to_the_final_docs_addresses():
    links = [href for point in why.points() for href, _ in point["links"]]
    assert "/docs/concepts/how-relationships-are-inferred" in links and "/docs/concepts/sources" in links
    assert not [h for h in links if urlsplit(h).path in _moved()]


def test_no_source_file_or_template_names_an_old_docs_address():
    """The redirect map's own keys aside, no module or page template under fabric_backend/ names an old address."""
    old = [p for p in pages.docs_redirects() if p.startswith("/docs/")]
    hits = []
    for f in list(PKG.glob("*.py")) + list((PKG / "page_templates").glob("*")):
        if not f.is_file():
            continue
        text = f.read_text(encoding="utf-8", errors="ignore")
        if f.name == "pages.py":
            text = text.replace(text[text.index("def docs_redirects"):text.index("DOCS_MORE = ")], "")
        hits += [(f.name, p) for p in old if re.search(re.escape(p) + r'(?![\w-])', text)]
    assert not hits, hits


def test_the_register_example_is_not_a_link(env):  # noqa: F811
    with client(env=env) as c:
        page = c.get("/docs/get-started/other-mcp-clients").text
    assert BASE + "/oauth/register" in page
    assert not re.search(r'<a\b[^>]*href="[^"]*/oauth/register', page)
    code = re.search(r"<code>curl -s ([^<]*)</code>", page)
    assert code and code.group(1).startswith(BASE + "/oauth/register ")


def test_the_autolinker_skips_code_spans_and_keeps_the_rest():
    out = pages._md_to_html("Run `curl -s https://a.example/oauth/register -d x` or see https://b.example/docs.")
    assert '<code>curl -s https://a.example/oauth/register -d x</code>' in out
    assert '<a href="https://b.example/docs">https://b.example/docs</a>.' in out
    out = pages._md_to_html("[the `mcp` commands](https://c.example/src) and `https://d.example/x`")
    assert '<a href="https://c.example/src">the <code>mcp</code> commands</a>' in out
    assert "<code>https://d.example/x</code>" in out and 'href="https://d.example' not in out
