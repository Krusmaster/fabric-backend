"""LINKCHK1 (27 December 2026): tools/docs_lint.py checks every internal link, and now also the ones it did not read:
on a rendered page srcset, poster, single-quoted attributes, relative addresses and url(...) in an inline style, the
fonts and images a stylesheet loads, and in docs/ the Markdown in its folders, reference definitions and raw HTML.
The whole site is checked by test_docs4_docs_lint.py's test_the_public_docs_pass_the_lint; these tests plant one
fault each on a small invented site, with no server and no network, in well under a second."""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if "docs_lint" in sys.modules:
    lint = sys.modules["docs_lint"]
else:
    _spec = importlib.util.spec_from_file_location("docs_lint", ROOT / "tools" / "docs_lint.py")
    lint = importlib.util.module_from_spec(_spec)
    sys.modules["docs_lint"] = lint
    _spec.loader.exec_module(lint)


class _Url:
    def __init__(self, path):
        self.path = path


class _Answer:
    def __init__(self, status, path, body, ctype):
        self.status_code, self.url, self.text, self.headers = status, _Url(path), body, {"content-type": ctype}

    def json(self):
        return {}


class FakeSite:
    """A site of a few pages: a path in `pages` answers 200 with its body, anything else 404."""
    def __init__(self, pages):
        self.pages = pages

    def get(self, path, follow_redirects=False):
        path = path.split("?")[0]
        if path not in self.pages:
            return _Answer(404, path, "", "text/html")
        ctype = "text/css" if path.endswith(".css") else "image/png" if path.endswith((".png", ".jpg")) else "text/html"
        return _Answer(200, path, self.pages[path], ctype)


def _page(body):
    return f"<!doctype html><html><body><main>{body}</main></body></html>"


@pytest.fixture(autouse=True)
def fresh_cache(monkeypatch):
    monkeypatch.setattr(lint, "_PAGE_CACHE", {})


def test_page_refs_reads_srcset_poster_single_quotes_relative_and_inline_style():
    body = _page('<img src="/static/a.png" srcset="/static/a-2x.png 2x, b.png 3x" alt="">'
                 "<video poster='/static/p.png'></video><a href='../sibling#x'>s</a><a href=\"tools\">t</a>"
                 '<div style="background:url(/static/bg.png)"></div><a href="#top">top</a>'
                 '<a href="https://krusgraph.com/docs">docs</a><a href="https://learn.microsoft.com/x">out</a>'
                 '<a href="mailto:a@example.com">m</a>'
                 "<script>var s = '<a href=\\'/not-a-link\\'>'; url('/nor-this')</script>")
    refs = lint.page_refs(body, "/docs/get-started", True)
    assert set(refs) == {"/static/a.png", "/static/a-2x.png", "/docs/b.png", "/static/p.png", "/sibling#x",
                         "/docs/tools", "/static/bg.png", "/docs/get-started#top", "/docs"}


def test_page_refs_on_a_markdown_page_reads_its_site_paths():
    assert lint.page_refs("See [the tools](/docs/reference/tools#x) and [Learn](https://learn.microsoft.com).",
                          "/docs.md", False) == ["/docs/reference/tools#x"]


def test_css_refs_resolves_a_stylesheets_fonts_and_images_and_skips_data_urls():
    site = FakeSite({"/static/site.css": "@font-face{src:url('fonts/a.woff2')} .x{background:url(\"/static/i.png\")}"
                                         " .y{background:url(data:image/png;base64,AA==)} .z{mask:url(#m)}"})
    assert lint.css_refs(site, "/static/site.css") == ["/static/fonts/a.woff2", "/static/i.png", "/static/site.css#m"]


def _crawl(monkeypatch, tmp_path, pages):
    from fabric_backend import pages as site_pages
    monkeypatch.setattr(lint, "ROOT", tmp_path)               # no template or code file to point a finding at
    monkeypatch.setattr(site_pages, "docs_pages", lambda: [])
    monkeypatch.setattr(lint, "JSON_PAGES", ())
    monkeypatch.setattr(lint, "site_files", lambda: [])
    return [f for f in lint.check_site(FakeSite(pages)) if f.check == "links"]


def test_the_crawl_finds_a_missing_poster_srcset_font_and_relative_link(monkeypatch, tmp_path):
    found = _crawl(monkeypatch, tmp_path, {
        "/": _page('<link rel="stylesheet" href="/static/site.css?v=1"><a href="/guides">guides</a>'
                   '<video poster="/static/gone.png"></video><img src="/static/a.png" srcset="/static/a-3x.png 3x" alt="">'),
        "/guides": _page('<h2 id="here">Here</h2><a href="#here">ok</a><a href="#nowhere">no</a>'
                       "<a href='guide'>relative</a>"),
        "/static/site.css": "@font-face{src:url(fonts/missing.woff2)}",
        "/static/a.png": "",
    })
    assert sorted(f.message.split(" (linked")[0] for f in found) == [
        "/guide: answers HTTP 404", "/guides#nowhere: no id #nowhere on /guides",
        "/static/a-3x.png: answers HTTP 404", "/static/fonts/missing.woff2: answers HTTP 404",
        "/static/gone.png: answers HTTP 404"]
    assert any("linked from /static/site.css" in f.message for f in found)


def test_the_crawl_is_quiet_when_every_reference_answers(monkeypatch, tmp_path):
    assert _crawl(monkeypatch, tmp_path, {"/": _page('<img src="/static/a.png" srcset="/static/a.png 2x" alt="">'
                                           "<a href='/#top' id='top'>top</a>"),
                                "/static/a.png": ""}) == []


def _docs(monkeypatch, tmp_path, files):
    for name, text in files.items():
        p = tmp_path / "docs" / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    monkeypatch.setattr(lint, "ROOT", tmp_path)
    monkeypatch.setattr(lint, "DOCS", tmp_path / "docs")
    return [(f.file, f.line, f.message) for f in lint.check_doc_links(None)]


def test_docs_in_folders_reference_definitions_and_raw_html_are_checked(monkeypatch, tmp_path):
    out = _docs(monkeypatch, tmp_path, {
        "A.md": "# A\n\n## Kept heading\n\n[ok]: B.md\n[gone]: NOPE.md\n<img src=\"img/missing.png\" alt=\"x\">\n",
        "B.md": "# B\n",
        "design/C.md": "# C\n\n[up](../A.md#kept-heading) [bad](../A.md#no-heading) [same](#c)\n"
                       "<a href=\"../B.md\">b</a> <a href=\"../X.md\">x</a>\n",
    })
    assert out == [
        ("docs/A.md", 6, "NOPE.md: no such file"),
        ("docs/A.md", 7, "img/missing.png: no such file"),
        ("docs/design/C.md", 3, "../A.md#no-heading: no heading #no-heading in A.md"),
        ("docs/design/C.md", 4, "../X.md: no such file"),
    ]


def test_the_other_checks_still_read_docs_top_level_only(monkeypatch, tmp_path):
    _docs(monkeypatch, tmp_path, {"A.md": "# A\n", "design/C.md": "# C\n"})
    assert [p.name for p in lint.doc_files()] == ["A.md"]
    assert [p.name for p in lint.doc_link_files()] == ["A.md", "C.md"]
