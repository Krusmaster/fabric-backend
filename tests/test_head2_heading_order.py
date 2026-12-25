"""HEAD2 (25 December 2026): a film's heading on a docs page has the level its place gives it.

The second accessibility audit of that day (docs/ACCESSIBILITY.md) left 30 `heading-order` findings of axe-core on ten
docs pages: a film block's heading was an `h3` wherever the film stood, also directly under the page's `h1`. Now
`fabric_backend/heading_order.py` sets the level when the page is put together: an `h2` under the `h1`, an `h3` inside
a section. Checked here on the served HTML of every docs page, with client registration off and on (the two differ in
which films a page has): one `h1`, first, and no heading more than one level below the heading before it. The look is
not the element's: `site.css` sets by class what `h2` and `h3` set differently. And in Chromium, where it is installed,
axe-core's `heading-order` on the ten pages, in the three ways the audit opened them.
"""
import json
import re
import subprocess
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from fabric_backend import heading_order, pages, server
from live_server import live_server
from test_a11y1_axe import CHROMIUM, _need, _playwright, axe  # noqa: F401  (axe: the fixture that installs the pinned copy)
from test_a11y2_axe import REGISTRATION, Page, _key

ROOT = Path(__file__).resolve().parents[1]
CSS = (ROOT / "fabric_backend" / "static" / "site.css").read_text(encoding="utf-8")
DOC = (ROOT / "docs" / "ACCESSIBILITY.md").read_text(encoding="utf-8")
# the ten pages of the audit and the film heading that was an h3 directly under the h1 on each
UNDER_THE_H1 = {
    "/docs/concepts/the-short-version": ("dw-film-h", "From business to builder"),
    "/docs/concepts/how-krusgraph-uses-graph-theory": ("dw-film-h", "Under the hood: the algorithms"),
    "/docs/concepts/krusgraph-for-migration": ("mig-film-h", "Krusgraph, explained simply"),
    "/docs/explore-and-check/review-check-then-create": ("dw-film-h", "After the build: verify"),
    "/docs/get-started/connect": ("dv-film-h", "See how your lakehouse tables connect"),
    "/docs/answers/what-is-an-mcp-server-for-microsoft-fabric": ("dw-film-h", "Under the hood: a call from Claude"),
    "/docs/answers/why-is-my-power-bi-total-doubled": ("dv-film-h", "Catch a doubled Power BI total"),
    "/docs/build-from-a-plan/one-plan-five-fabric-pieces": ("dw-film-h", "The data agent"),
    "/docs/build-from-a-plan/use-with-lovable": ("dw-film-h", "The API from any MCP client"),
    "/docs/krusgraph-for-fabric/what-the-krusgraph-model-item-does": ("dv-film-h", "Find the keys and links in Fabric"),
}
# films whose heading is shown with client registration only (DOCS.md: {{#IF CLIENT_REGISTRATION}})
WITH_REGISTRATION = {"/docs/get-started/connect", "/docs/answers/why-is-my-power-bi-total-doubled"}
FILM_HEADING = re.compile(r'<h([1-6]) class="((?:dw|dv|mig)-film-h)">(.*?)</h\1>', re.S)


@pytest.fixture(scope="module", params=["", "1"], ids=["registration off", "registration on"])
def docs(request) -> tuple[str, dict[str, str]]:
    """The served HTML of every docs page, in one registration mode."""
    mp = pytest.MonkeyPatch()
    mp.setenv("PRODUCT_NAME", "Krusgraph")
    mp.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    mp.setenv("CONTACT_EMAIL", "hello@krusgraph.test")
    mp.setenv("ENTRA_CLIENT_ID", "cid-123")
    mp.setenv("KRUSGRAPH_CLIENT_REGISTRATION", request.param)
    out = {}
    try:
        with TestClient(server.build_app()) as c:
            for p in pages.docs_pages():
                r = c.get(p["path"], headers={"Accept": "text/html"})
                assert r.status_code == 200, p["path"]
                out[p["path"]] = r.text
    finally:
        mp.undo()
    return request.param, out


def _headings(html: str) -> list[tuple[int, str]]:
    page = Page()
    page.feed(html)
    return page.headings


def _article(html: str) -> str:
    return html[html.index('<article class="prose docs">'):html.index("</article>")]


def test_on_every_docs_page_no_heading_skips_a_level_below_the_h1(docs):
    _mode, served = docs
    assert len(served) > 100 and set(UNDER_THE_H1) <= set(served)
    wrong = []
    for path, html in served.items():
        heads = _headings(html)
        levels = [n for n, _text in heads]
        if levels.count(1) != 1 or levels[0] != 1:
            wrong.append((path, "h1", levels[:4]))
        wrong += [(path, f"h{a} then h{b}", heads[i + 1][1]) for i, (a, b) in enumerate(zip(levels, levels[1:])) if b > a + 1]
    assert wrong == [], wrong[:10]


def test_a_film_directly_under_the_h1_has_an_h2_and_a_film_in_a_section_an_h3(docs):
    mode, served = docs
    seen = {2: 0, 3: 0}
    for path, html in served.items():
        art = _article(html)
        above = 1                                  # the level of the last heading of the page's own text
        for n, attrs, _text in re.findall(r"<h([1-6])\b([^>]*)>(.*?)</h\1>", art, re.S):
            if re.search(r'class="(?:dw|dv|mig)-film-h"', attrs):
                assert int(n) == min(above + 1, 3), (path, n, above, _text)
                seen[int(n)] += 1
            else:
                above = int(n)
    assert seen[2] >= 10 and seen[3] >= 2, seen      # both places occur: the Videos page's films are in sections
    for path, (cls, title) in UNDER_THE_H1.items():
        art = _article(served[path])
        if path in WITH_REGISTRATION and not mode:
            assert title not in art, path
            continue
        assert f'<h2 class="{cls}">{title}</h2>' in art, path
        assert f'<h3 class="{cls}">{title}</h3>' not in art, path


def test_the_film_headings_stay_out_of_on_this_page_and_keep_their_class(docs):
    _mode, served = docs
    for path, html in served.items():
        films = FILM_HEADING.findall(_article(html))
        titles = {re.sub(r"<[^>]+>", "", t) for _n, _c, t in films}
        otp = re.search(r'<nav aria-label="On this page">(.*?)</nav>', html, re.S)
        listed = set(re.findall(r"<a [^>]*>(.*?)</a>", otp.group(1))) if otp else set()
        own = {re.sub(r"<[^>]+>", "", t) for t in re.findall(r'<h[23] id="[^"]+">(.*?)</h[23]>', _article(html))}
        assert not (titles - own) & listed, (path, (titles - own) & listed)     # a film's heading has no id and is not listed
    assert not re.search(r"<h[1-6][^>]*film-h[^>]* id=", "".join(served.values()))


def test_the_level_follows_the_place_and_nothing_else_is_touched():
    f = heading_order.film_heading_levels
    film = '<div class="dw-film"><h3 class="dw-film-h">A film</h3></div>'
    assert f(f"<h1 id=\"a\">Page</h1><p>x</p>{film}") == '<h1 id="a">Page</h1><p>x</p><div class="dw-film"><h2 class="dw-film-h">A film</h2></div>'
    assert f(f"<h1>Page</h1><h2 id=\"s\">Section</h2>{film}") == f"<h1>Page</h1><h2 id=\"s\">Section</h2>{film}"
    assert f(f"<h1>Page</h1><h2>S</h2><h3>Sub</h3>{film}") == f"<h1>Page</h1><h2>S</h2><h3>Sub</h3>{film}"       # never deeper than h3
    two = f(f"<h1>Page</h1>{film}{film.replace('dw-', 'dv-')}")                 # films in a row are siblings
    assert two.count("<h2 class=") == 2 and "<h3" not in two
    back = f(f"<h1>Page</h1>{film}<h2>Section</h2>{film.replace('dw-', 'mig-')}")
    assert back.index('<h2 class="dw-film-h">') < back.index("<h2>Section</h2>") < back.index('<h3 class="mig-film-h">')
    assert f(film) == film.replace("h3", "h2")                                  # a text without a heading is under the page's h1
    other = '<h1>Page</h1><h3 class="vs-film-h">Not a docs film</h3><h4>x</h4><pre>&lt;h3 class="dw-film-h"&gt;</pre>'
    assert f(other) == other
    for text in (f"<h1>Page</h1>{film}", back, other):
        assert f(f(text)) == f(text)                                            # running it twice changes nothing
    assert heading_order.FILM_HEADING_CLASSES == ("dw-film-h", "dv-film-h", "mig-film-h") and heading_order.DEEPEST == 3


def test_the_three_blocks_are_written_as_before_and_the_page_sets_the_level():
    assert '<h3 class="dw-film-h">The data agent</h3>' in pages.docs_film_html("data-agent")
    assert '<h3 class="dv-film-h">' in pages.guide_film_html("workload-decide")
    assert '<h3 class="mig-film-h">Krusgraph, explained simply</h3>' in pages.mig_film_html("explained")
    src = (ROOT / "fabric_backend" / "pages.py").read_text(encoding="utf-8")
    page = src[src.index("def docs_page_html("):]
    page = page[:page.index("\ndef ", 10)]
    level, otp = page.index("heading_order.film_heading_levels(body)"), page.index('<aside class="docs-otp">')
    assert page.index('r"<(/?)h4\\b"') < level < otp      # after the page's own levels are set, before the page is put together


def test_the_look_is_set_by_class_not_by_element():
    rule = re.search(r"\.dw-film \.dw-film-h,\.dv-film \.dv-film-h,\.mig-film \.mig-film-h\{([^}]*)\}", CSS)
    assert rule, "site.css: the rule that makes a film's h2 look like its h3"
    assert set(rule.group(1).split(";")) == {"line-height:1.2", "text-wrap:wrap", "scroll-margin-top:0"}
    # what h2 and h3 set differently on a docs page, and what answers each here or in the film's own rule
    assert "h2{font-size:clamp(28px,3.6vw,40px);line-height:1.08;margin:0 0 10px;text-wrap:balance}" in CSS
    assert "h3,.h3{font-size:22px;line-height:1.2;margin:0 0 6px}" in CSS
    assert ".prose h2{font-size:26px;margin-top:40px;scroll-margin-top:20px}" in CSS and ".prose h3{font-size:20px;margin-top:24px}" in CSS
    for cls in ("dw", "dv", "mig"):
        assert f".{cls}-film .{cls}-film-h{{margin:28px 0 4px;font-size:18px}}" in CSS      # two classes: stronger than .prose h2
    assert not re.search(r"h[1-6]\.(?:dw|dv|mig)-film-h|\.(?:dw|dv|mig)-film\s*>?\s*h[1-6]\b", CSS)


def test_the_findings_doc_says_it_is_fixed():
    part = " ".join(DOC[DOC.index("## The second audit of 25 December 2026"): DOC.index("## Films on the site (DV1)")].split())
    for words in ("HEAD2", "heading_order.py", "tests/test_head2_heading_order.py", "30 (10 docs pages", "0 after HEAD2", "522 scans"):
        assert words in part, words
    assert "three tests pin it, as noted above" not in part


def test_axe_finds_no_heading_order_on_the_ten_pages_light_dark_and_at_390_px(axe):
    if not _playwright():
        _need("node + playwright not available")
    paths = sorted(UNDER_THE_H1)
    with live_server(env=REGISTRATION | {"KRUSGRAPH_REGISTRATION_KEY": _key()}) as base:
        out = subprocess.run(["node", str(ROOT / "tests" / "a11y2_axe.js"), base, json.dumps(paths), str(axe)]
                             + ([CHROMIUM] if CHROMIUM else []), cwd=ROOT, capture_output=True, text=True, timeout=900)
    assert out.returncode == 0, out.stderr[-3000:]
    report = json.loads(out.stdout.strip().splitlines()[-1])
    assert report["errors"] == [] and report["runs"] == 3 * len(paths), report["errors"]
    found = [f"{v['page']} {v['mode']}: {v['html'][:100]}" for v in report["violations"] if v["rule"] == "heading-order"]
    assert found == [], found
