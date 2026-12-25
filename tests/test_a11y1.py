"""A11Y1 (25 December 2026): the audit of the pages below, and what it fixed, pinned.

The audit opened the home page, the docs front page, two concept pages (one of them "A worked example" with its three
sketches), the three newest answers pages, /privacy, /accessibility, /support and /scores at 1280 and 390 px, light and
dark, and looked at contrast, alt text, heading order, landmarks, focus order and a visible focus indicator, link names,
the page language, 200 % zoom and reduced motion (docs/ACCESSIBILITY.md, "The audit of 25 December 2026"). /app is not in
the list: it answers with Microsoft's sign-in, which no local check can pass.

One finding was fixed: the "On this page" links beside a docs page were 19 px high and stacked, under the 24 px that
WCAG 2.2's 2.5.8 (target size) asks for; site.css makes each a block with padding. The other tests here pin what the
audit found in order, so that a later change cannot undo it unseen: every image has an alt text and every drawn figure a
name, heading levels do not skip, each page has one h1, one main, named navigation landmarks, a language and a title,
every link and button has a name, and every film has a captions track and no autoplay attribute.

The first half reads the served HTML and needs no browser. The second half runs tests/a11y1_audit.js in Chromium with
the pinned axe-core of tests/test_a11y1_axe.py; without node, Playwright or axe-core it is skipped (in CI it fails).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from html.parser import HTMLParser
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from fabric_backend import pages, server
from live_server import live_server

ROOT = Path(__file__).resolve().parents[1]
CSS = (ROOT / "fabric_backend" / "static" / "site.css").read_text(encoding="utf-8")
DOC = (ROOT / "docs" / "ACCESSIBILITY.md").read_text(encoding="utf-8")
AXE_JS = ROOT / "tests" / "fixtures" / "a11y1_axe" / "node_modules" / "axe-core" / "axe.min.js"
CHROMIUM = os.environ.get("PLAYWRIGHT_CHROMIUM") or ""
ON_CI = os.environ.get("CI") == "true"
WORKED = "/docs/concepts/worked-example"
AUDITED = ["/", "/docs", "/docs/concepts/how-relationships-are-inferred", WORKED,
           "/docs/answers/bridge-table-many-to-many", "/docs/answers/merge-gives-duplicates",
           "/docs/answers/total-is-not-the-sum-of-the-rows", "/privacy", "/accessibility", "/support", "/scores"]
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
HEADINGS = ("h1", "h2", "h3", "h4", "h5", "h6")


class Outline(HTMLParser):
    """What a screen reader's outline of the page is built from, read from the served HTML: headings, images, drawn
    figures, landmarks, links, buttons and films. An element inside aria-hidden="true", hidden or <template> is skipped."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack: list[dict] = []
        self.lang = self.title = ""
        self.headings: list[tuple[int, str]] = []
        self.images: list[dict] = []
        self.svgs: list[dict] = []
        self.mains = 0
        self.navs: list[dict] = []
        self.named: list[dict] = []                 # links and buttons, with the text they end up holding
        self.videos: list[dict] = []
        self.ids: set[str] = set()
        self.labelledby: list[str] = []

    def _hidden(self) -> bool:
        return any(e["hidden"] for e in self.stack)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "html":
            self.lang = a.get("lang") or ""
        hidden = a.get("aria-hidden") == "true" or "hidden" in a or tag in ("template", "script", "style")
        el = {"tag": tag, "attrs": a, "hidden": hidden or self._hidden(), "text": "", "tracks": 0, "title": False}
        if a.get("id"):
            self.ids.add(a["id"])
        if not el["hidden"]:
            if a.get("aria-labelledby"):
                self.labelledby.extend(a["aria-labelledby"].split())
            if tag == "img":
                self.images.append(a)
                for e in self.stack:                               # an image's alt text names the link around it
                    e["text"] += a.get("alt") or ""
            elif tag == "main" or a.get("role") == "main":
                self.mains += 1
        if tag == "track" and a.get("kind") == "captions":
            for e in self.stack:
                e["tracks"] += 1
        if tag == "title" and any(e["tag"] == "svg" for e in self.stack):
            next(e for e in reversed(self.stack) if e["tag"] == "svg")["title"] = True
        if tag not in VOID:
            self.stack.append(el)

    def handle_endtag(self, tag):
        if tag in VOID or not any(e["tag"] == tag for e in self.stack):
            return
        while True:
            el = self.stack.pop()
            if el["tag"] == tag:
                break
        text = " ".join(el["text"].split())
        if tag == "title" and not any(e["tag"] == "svg" for e in self.stack):
            self.title = text
        if el["hidden"]:
            return
        a = el["attrs"]
        if tag in HEADINGS:
            self.headings.append((int(tag[1]), text))
        elif tag == "svg":
            self.svgs.append({**a, "_title": el["title"]})
        elif tag == "nav":
            self.navs.append(a)
        elif tag == "video":
            self.videos.append({**a, "_tracks": el["tracks"]})
        elif tag == "button" or (tag == "a" and "href" in a):
            self.named.append({"tag": tag, "name": a.get("aria-label") or text or a.get("title") or "",
                               "labelledby": a.get("aria-labelledby"), "href": a.get("href")})

    def handle_data(self, data):
        for e in self.stack:
            e["text"] += data


@pytest.fixture(scope="module")
def outlines() -> dict[str, Outline]:
    mp = pytest.MonkeyPatch()
    mp.setenv("PRODUCT_NAME", "Krusgraph")
    mp.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    mp.setenv("CONTACT_EMAIL", "hello@krusgraph.test")
    out = {}
    with TestClient(server.build_app()) as c:
        for path in AUDITED:
            r = c.get(path)
            assert r.status_code == 200, path
            o = Outline()
            o.feed(r.text)
            out[path] = o
    mp.undo()
    return out


# ------------------------------------------------------------------ the fix: the "On this page" links ------------------

def test_the_on_this_page_links_are_blocks_with_padding():
    rule = re.search(r"\.docs-otp a\{([^}]*)\}", CSS).group(1)
    assert "display:block" in rule and "padding:2px 0" in rule
    # 14 px text at the body's line height (1.6) is 22.4 px; with 2 px above and below it is over the 24 px of 2.5.8
    assert ".docs-otp ul{list-style:none;margin:0;padding:0;font-size:14px}" in CSS
    assert 14 * 1.6 + 2 * 2 >= 24


def test_the_worked_example_has_an_on_this_page_list(outlines):
    page = next(p for p in pages.docs_pages() if p["path"] == WORKED)
    assert len([h for h in outlines[WORKED].headings if h[0] == 2]) >= 8 and page["path"] == WORKED


# ------------------------------------------------------------------ what the audit found in order, kept so -------------

def test_every_image_has_an_alt_text_and_every_figure_a_name(outlines):
    for path, o in outlines.items():
        for img in o.images:
            assert "alt" in img, (path, img)                       # alt="" marks a decorative picture; a missing alt does not
        for svg in o.svgs:                                         # a drawn figure that is not hidden has a name
            assert svg.get("role") == "presentation" or svg.get("aria-label") or svg.get("aria-labelledby") or svg["_title"], (path, svg)
    worked = [i for i in outlines[WORKED].images if i["src"].startswith("/static/worked-example-")]
    assert len(worked) == 3                                        # SITEIMG1's three sketches
    for img in worked:
        assert len(img["alt"]) > 150, img["src"]                   # the alt text says what the sketch shows, not its file name
    for name in ("tables", "names-then-rows", "doubled-total"):
        for shape in ("", "-portrait"):
            svg = (ROOT / "fabric_backend" / "static" / f"worked-example-{name}{shape}.svg").read_text(encoding="utf-8")
            head = svg[: svg.index(">") + 1]
            assert 'role="img"' in head and re.search(r'aria-label="[^"]{150,}"', head) and "<title>" in svg, (name, shape)


def test_heading_levels_do_not_skip_and_each_page_has_one_h1(outlines):
    for path, o in outlines.items():
        levels = [h[0] for h in o.headings]
        assert levels.count(1) == 1 and levels[0] == 1, (path, o.headings[:3])
        for before, (level, text) in zip(levels, o.headings[1:]):
            assert level <= before + 1, (path, f"h{before} then h{level}: {text}")
        assert all(text for _, text in o.headings), path


def test_each_page_has_a_language_a_title_one_main_and_named_navigation(outlines):
    titles = set()
    for path, o in outlines.items():
        assert o.lang == "en", path
        assert o.title and o.title not in titles, (path, o.title)
        titles.add(o.title)
        assert o.mains == 1, path
        assert len(o.navs) >= 2, path                              # the header's and the footer's, at least
        labels = [n.get("aria-label") or n.get("aria-labelledby") for n in o.navs]
        assert all(labels), (path, o.navs)
        # the docs menu is in the HTML twice with one name ("Docs"): the closed menu under 960 px and the column from
        # 960 px, and site.css shows one of them at a time; every other name is used once
        assert sorted(x for x in set(labels) if labels.count(x) > 1) in ([], ["Docs"]), (path, labels)
        assert set(o.labelledby) <= o.ids, (path, set(o.labelledby) - o.ids)


def test_every_link_and_button_has_a_name(outlines):
    vague = re.compile(r"^(here|click here|read more|more|link|learn more|this)$", re.I)
    for path, o in outlines.items():
        assert len(o.named) >= 30, path
        for el in o.named:
            assert el["name"] or el["labelledby"], (path, el)
            assert not vague.match(el["name"]), (path, el)


def test_every_film_has_captions_and_no_autoplay_attribute(outlines):
    films = 0
    for path, o in outlines.items():
        for v in o.videos:
            films += 1
            assert "autoplay" not in v and "controls" in v, (path, v)
            assert v["_tracks"] >= 1 and v.get("aria-label"), (path, v)
    assert films >= 3


def test_the_findings_doc_has_the_audit_and_makes_no_claim():
    part = " ".join(DOC[DOC.index("## The audit of 25 December 2026"): DOC.index("## Films on the site (DV1)")].split())   # line breaks aside
    for words in ("1280 and 390", "light and dark", "200 %", "320", "reduced motion", "focus", "2.5.8", "On this page",
                  "/app", "tests/test_a11y1.py", "Left for the maintainer", "What `/accessibility` says"):
        assert words in part, words
    assert not re.search(r"\b(WCAG compliant|conformant|compliance with)\b", DOC, re.I)


# ------------------------------------------------------------------ in a browser ---------------------------------------

def _need(why: str):
    """In CI a missing browser or axe-core fails the test; elsewhere it is skipped."""
    if ON_CI:
        pytest.fail(why)
    pytest.skip(why)


def test_the_audited_pages_in_a_browser_target_size_focus_zoom_and_reduced_motion():
    if not shutil.which("node") or subprocess.run(["node", "-e", "require('playwright')"], cwd=ROOT, capture_output=True).returncode != 0:
        _need("node + playwright not available")
    if not AXE_JS.is_file():
        npm = shutil.which("npm")
        if not npm:
            _need("npm is needed to install the pinned axe-core")
        r = subprocess.run([npm, "ci", "--ignore-scripts", "--no-audit", "--no-fund"], cwd=AXE_JS.parents[2], capture_output=True,
                           text=True, timeout=300)
        if r.returncode != 0 or not AXE_JS.is_file():
            _need(f"npm ci in {AXE_JS.parents[2]} failed:\n{r.stdout[-1500:]}\n{r.stderr[-1500:]}")
    with live_server() as base:
        out = subprocess.run(["node", str(ROOT / "tests" / "a11y1_audit.js"), base, json.dumps(AUDITED), str(AXE_JS)]
                             + ([CHROMIUM] if CHROMIUM else []), cwd=ROOT, capture_output=True, text=True, timeout=900)
    assert out.returncode == 0, out.stderr[-3000:]
    report = json.loads(out.stdout.strip().splitlines()[-1])
    assert report["errors"] == [], report["errors"][:10]
    assert report["runs"] == 6 * len(AUDITED)                      # two widths, light and dark; then 640 and 320 px
    assert report["findings"] == [], report["findings"][:20]
