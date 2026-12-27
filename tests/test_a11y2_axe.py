"""A11Y2 (25 December 2026): the second audit of that day with axe-core, and what it fixed, pinned.

The audit opened /, /check, /pricing, /trust, /use-cases, /blog, /start, /mcp/connect, /docs and four docs pages (then
every page of the sitemap) light, dark and at 390 px, with client registration on, as production runs
(docs/ACCESSIBILITY.md, "The second audit of 25 December 2026"). axe-core's WCAG 2.0 and 2.1 A and AA rules found one
violation; its best practices and the results it could not decide gave the rest. Fixed:

- /start at 390 px: the connector address (longer with registration on) scrolled sideways in a `pre` the keyboard could
  not reach (`scrollable-region-focusable`, serious). The address in a `.copy-row` wraps now;
- the home page's connector address and the "Pilot steps" row on /partners and /partners/workspace had an `aria-label`
  on an element with no role, where a name is not allowed: both are `role="group"` now;
- /choose and the four /sources pages: a section and the scrolling table inside it were two landmarks with one name;
  the table's name starts with "Table: " now;
- /mcp/connect (a step's `h4` under the panel's `h2`) and three /sources pages ("Main links" and "Traps", `h4` under an
  `h2`) skipped a heading level: they are `h3` now, drawn as before.

The first half reads the served HTML and needs no browser or network. The second half runs tests/a11y2_axe.js in
Chromium with the pinned axe-core of tests/test_a11y1_axe.py; without node, Playwright or axe-core it is skipped (in CI
it fails), as that test is.

27 December 2026 (queue item 175): the browser half opens every page the site serves, not the four key pages only:
every address of the served /sitemap.xml, /check with the sample drawn (with and without the guide), /mcp/connect and
the page for an unknown address (404), each light and dark (the theme button's data-theme) at 1280 px and at 390 px,
with registration on as production runs. A serious or critical violation on any of them fails; the four key pages keep
the stricter rule of 25 December (nothing of any impact). tests/test_a11y1_axe.py stays as it is: it opens the sitemap at
375 and 1280 px in the system's colour scheme only, with registration off, and fails on any violation.
"""
from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from fabric_backend import server
from live_server import live_server
from test_a11y1_axe import AXE_VERSION, CHROMIUM, _need, _playwright, axe  # noqa: F401  (axe: the fixture that installs the pinned copy)

ROOT = Path(__file__).resolve().parents[1]
CSS = (ROOT / "fabric_backend" / "static" / "site.css").read_text(encoding="utf-8")
DOC = (ROOT / "docs" / "ACCESSIBILITY.md").read_text(encoding="utf-8")
SCRIPT = (ROOT / "tests" / "a11y2_axe.js").read_text(encoding="utf-8")
KEY_PAGES = ["/", "/check", "/start", "/mcp/connect"]                  # the four held to "nothing of any impact"
# what the browser half opens besides the served sitemap: states a path alone cannot show, the address that exists with
# registration only, and the page for an unknown address
NOT_IN_SITEMAP = ["/check?example=sample", "/check?example=sample&guide=1", "/mcp/connect"]
MISSING = ["/no-such-page-a11y2"]
SOURCES = ["/sources/sap", "/sources/salesforce", "/sources/dynamics365", "/sources/m3"]
STATIC = KEY_PAGES + ["/pricing", "/trust", "/use-cases", "/blog", "/docs", "/docs/concepts/worked-example", "/choose",
                      "/partners", "/partners/workspace"] + SOURCES
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
LANDMARK_TAGS = {"main": "main", "nav": "navigation", "header": "banner", "footer": "contentinfo", "aside": "complementary"}
# roles on which ARIA does not allow a name (aria-label, aria-labelledby): an element of these tags without a role
NO_NAME_TAGS = {"div", "span", "pre", "p", "code", "strong", "em", "i", "b"}
# the docs menu is in the page twice, beside the text (.docs-menu, from 960 px) and folded above it (.docs-menu-m, below):
# site.css shows one of them at any width, which the served HTML alone cannot say; the browser half sees it
ONE_AT_A_TIME = {("navigation", "Docs")}
# what client registration needs to be in effect, as production has it; the key is made here and kept nowhere
REGISTRATION = {"KRUSGRAPH_CLIENT_REGISTRATION": "1", "KRUSGRAPH_REGISTRATION_STORE": "memory", "ENTRA_CLIENT_ID": "cid-123"}


class Page(HTMLParser):
    """What the rules below need from the served HTML: the language, the headings, the images, the named landmarks,
    names on elements that may not have one, labels of form fields, and the first link. Hidden parts are skipped."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack: list[dict] = []
        self.lang = ""
        self.headings: list[tuple[int, str]] = []
        self.heading_ids: dict[str, str] = {}
        self.images: list[dict] = []
        self.landmarks: list[tuple[str, str, str]] = []         # (role, aria-label, aria-labelledby)
        self.named_without_role: list[str] = []
        self.fields: list[dict] = []
        self.labels_for: set[str] = set()
        self.links: list[tuple[str, str]] = []                  # (href, text)
        self.ids: list[str] = []
        self.mains = 0

    def _hidden(self) -> bool:
        return any(e["hidden"] for e in self.stack)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "html":
            self.lang = a.get("lang") or ""
        hidden = a.get("aria-hidden") == "true" or "hidden" in a or tag in ("template", "script", "style", "svg")
        el = {"tag": tag, "attrs": a, "hidden": hidden or self._hidden(), "text": "", "in_label": any(e["tag"] == "label" for e in self.stack)}
        if a.get("id"):
            self.ids.append(a["id"])
        if not el["hidden"]:
            if tag == "img":
                self.images.append(a)
            role = a.get("role") or LANDMARK_TAGS.get(tag) or ("region" if tag == "section" and (a.get("aria-label") or a.get("aria-labelledby")) else "")
            if role in set(LANDMARK_TAGS.values()) | {"region", "search", "form"}:
                self.landmarks.append((role, a.get("aria-label") or "", a.get("aria-labelledby") or ""))
                self.mains += role == "main"
            if tag in NO_NAME_TAGS and not a.get("role") and (a.get("aria-label") or a.get("aria-labelledby")):
                self.named_without_role.append(self.get_starttag_text() or tag)
            if tag in ("input", "select", "textarea") and a.get("type") not in ("hidden", "submit", "button"):
                self.fields.append({**a, "_in_label": el["in_label"]})
            if tag == "label" and a.get("for"):
                self.labels_for.add(a["for"])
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
        if el["hidden"]:
            return
        if re.fullmatch(r"h[1-6]", tag):
            self.headings.append((int(tag[1]), text))
            if el["attrs"].get("id"):
                self.heading_ids[el["attrs"]["id"]] = text
        elif tag == "a" and "href" in el["attrs"]:
            self.links.append((el["attrs"]["href"], text))

    def handle_data(self, data):
        for e in self.stack:
            e["text"] += data

    def landmark_names(self) -> list[tuple[str, str]]:
        return [(role, label or " ".join(self.heading_ids.get(i, i) for i in by.split())) for role, label, by in self.landmarks]


def _key() -> str:
    return base64.b64encode(os.urandom(32)).decode()


@pytest.fixture(scope="module", params=["", "1"], ids=["registration off", "registration on"])
def served(request) -> dict[str, tuple[str, Page]]:
    mp = pytest.MonkeyPatch()
    mp.setenv("PRODUCT_NAME", "Krusgraph")
    mp.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    mp.setenv("CONTACT_EMAIL", "hello@krusgraph.test")
    mp.setenv("ENTRA_CLIENT_ID", "cid-123")
    mp.setenv("KRUSGRAPH_CLIENT_REGISTRATION", request.param)
    out = {}
    try:
        with TestClient(server.build_app()) as c:
            for path in STATIC:
                r = c.get(path, headers={"Accept": "text/html"})
                if path == "/mcp/connect" and not request.param:
                    assert r.status_code == 404                # the address exists with registration only
                    continue
                assert r.status_code == 200, path
                page = Page()
                page.feed(r.text)
                out[path] = (r.text, page)
    finally:
        mp.undo()
    return out


# ------------------------------------------------------------------ the fixes, in the served HTML ----------------------

def test_the_address_in_a_copy_row_wraps_instead_of_scrolling_out_of_the_keyboards_reach(served):
    rule = re.search(r"^\.copy-row pre\{([^}]*)\}", CSS, re.M).group(1)
    assert "white-space:pre-wrap" in rule and "overflow-wrap:anywhere" in rule
    # the hero's row keeps one line and may scroll: it is the one that takes focus, with a name on a role that allows one
    hero = re.search(r"^\.hero-connect \.copy-row pre\{([^}]*)\}", CSS, re.M).group(1)
    assert "white-space:nowrap" in hero and "overflow-x:auto" in hero
    assert '<pre tabindex="0" role="group" aria-label="Connector address"><code id="connect-url">' in served["/"][0]
    assert '<div class="copy-row"><pre><code id="mcp-url">' in served["/start"][0]


def test_no_name_on_an_element_whose_role_does_not_allow_one(served):
    for path, (_html, page) in served.items():
        assert page.named_without_role == [], (path, page.named_without_role[:3])
    for path in ("/partners", "/partners/workspace"):
        assert '<div class="flow" role="group" aria-label="Pilot steps">' in served[path][0], path


def test_landmarks_of_one_kind_have_different_names(served):
    for path, (_html, page) in served.items():
        names = page.landmark_names()
        twice = sorted({n for n in names if names.count(n) > 1} - ONE_AT_A_TIME)
        assert twice == [], (path, twice)
        assert page.mains == 1, path
    choose = served["/choose"][0]
    assert 'role="region" aria-label="Table: the four products side by side"' in choose
    assert choose.count('role="region" aria-label="Table: ') == 2 and 'role="region" aria-labelledby=' not in choose
    for path in SOURCES:
        assert 'role="region" aria-label="Table: what is built and what is missing"' in served[path][0], path


def test_heading_levels_do_not_skip_and_each_page_has_one_h1(served):
    for path, (_html, page) in served.items():
        levels = [n for n, _text in page.headings]
        assert levels.count(1) == 1 and levels[0] == 1, (path, levels[:5])
        skipped = [(a, b, page.headings[i + 1][1]) for i, (a, b) in enumerate(zip(levels, levels[1:])) if b > a + 1]
        assert skipped == [], (path, skipped[:3])              # HEAD2: the docs pages too (tests/test_head2_heading_order.py)
    for path in ("/sources/sap", "/sources/salesforce", "/sources/dynamics365"):
        html = served[path][0]
        assert re.search(r"<h3>Main links \(\d+ applied\)</h3>", html) and "<h4>Main links" not in html and "<h4>Traps</h4>" not in html, path
    if "/mcp/connect" in served:
        connect = served["/mcp/connect"][0]
        assert connect.count('<h3 class="cg-step-h">') >= 15 and '<h4 class="cg-step-h">' not in connect
    assert '<h4 class="cg-step-h">' in served["/start"][0]                              # under /start's h3 panels, as before


def test_the_moved_headings_are_drawn_as_before():
    assert ".cg-step-h{margin:4px 0 6px;font-size:19px;line-height:inherit}" in CSS      # h3's 1.2 does not reach a step
    from fabric_backend import sources_page
    src = Path(sources_page.__file__).read_text(encoding="utf-8")
    assert ".src-mod h3{margin:14px 0 6px;font-size:1em;line-height:inherit}" in src and ".src-mod h4" not in src


def test_language_skip_link_alt_texts_and_labels(served):
    for path, (html, page) in served.items():
        assert page.lang == "en", path
        assert page.links[0] == ("#main", "Skip to content"), (path, page.links[0])
        assert re.search(r'<main[^>]*\bid="main"', html), path
        assert all("alt" in img for img in page.images), (path, [i.get("src") for i in page.images if "alt" not in i][:3])
        assert len(page.ids) == len(set(page.ids)), (path, sorted({i for i in page.ids if page.ids.count(i) > 1})[:5])
        for f in page.fields:
            labelled = f.get("aria-label") or f.get("aria-labelledby") or f["_in_label"] or f.get("id") in page.labels_for or f.get("title")
            assert labelled, (path, {k: v for k, v in f.items() if k != "_in_label"})


def test_the_findings_doc_has_the_second_audit_and_makes_no_claim():
    part = " ".join(DOC[DOC.index("## The second audit of 25 December 2026"): DOC.index("## Films on the site (DV1)")].split())
    for words in ("390", "light", "dark", "data-theme", "client registration on", "scrollable-region-focusable", "/start",
                  "heading-order", "landmark-unique", "aria-prohibited-attr", "tests/test_a11y2_axe.py", "Not changed",
                  "brand colours", f"axe-core {AXE_VERSION}"):
        assert words in part, words
    assert not re.search(r"\b(WCAG compliant|conformant|compliance with)\b", DOC, re.I)


# ------------------------------------------------------------------ in a browser ---------------------------------------

def test_the_script_reads_axe_from_disk_and_runs_the_wcag_2_1_aa_rules():
    assert "readFileSync(axePath" in SCRIPT and not re.search(r"https?://[^'\"]*(axe|cdn)", SCRIPT)
    for tag in ("'wcag2a'", "'wcag2aa'", "'wcag21a'", "'wcag21aa'", "width: 390", "dataset.theme = 'dark'", "scheme: 'dark'"):
        assert tag in SCRIPT, tag


def _served_sitemap(base: str) -> list[str]:
    """The paths of the served /sitemap.xml, read from the server under test (its origin is the configured public URL)."""
    with urllib.request.urlopen(base + "/sitemap.xml", timeout=30) as r:
        body = r.read().decode("utf-8")
    return [urllib.parse.urlsplit(loc).path or "/" for loc in re.findall(r"<loc>([^<]+)</loc>", body)]


def test_every_served_page_has_no_serious_or_critical_axe_violation_light_dark_and_at_390_px(axe):
    if not _playwright():
        _need("node + playwright not available")
    with live_server(env=REGISTRATION | {"KRUSGRAPH_REGISTRATION_KEY": _key()}) as base:
        sitemap = _served_sitemap(base)
        pages = sitemap + [p for p in NOT_IN_SITEMAP if p not in sitemap]
        out = subprocess.run(["node", str(ROOT / "tests" / "a11y2_axe.js"), base, json.dumps({"pages": pages, "missing": MISSING}),
                              str(axe)] + ([CHROMIUM] if CHROMIUM else []), cwd=ROOT, capture_output=True, text=True, timeout=1500)
    assert out.returncode == 0, out.stderr[-3000:]
    assert len(sitemap) >= 160 and len(set(sitemap)) == len(sitemap)
    for path in ("/", "/check", "/start", "/docs", "/pricing", "/trust", "/security", "/privacy", "/accessibility", "/blog",
                 "/use-cases", "/sources/sap", "/partners"):
        assert path in sitemap, path
    assert sum(p.startswith("/docs/") for p in sitemap) >= 100                      # the docs' sub-pages
    report = json.loads(out.stdout.strip().splitlines()[-1])
    assert report["axe"] == AXE_VERSION
    assert report["errors"] == [], report["errors"][:10]       # every page answered as expected: /mcp/connect 200, MISSING 404
    assert report["runs"] == 3 * (len(pages) + len(MISSING))
    assert len(report["dark"]) == len(pages) + len(MISSING) and set(report["dark"]) == {"rgb(31, 27, 25)"}   # dark was drawn
    lines = [f"{v['rule']} ({v['impact']}) on {v['page']} {v['mode']}: {v['target']} {v['html'][:100]}" for v in report["violations"]]
    assert [line for v, line in zip(report["violations"], lines) if v["impact"] in ("serious", "critical")] == []
    # the four key pages: nothing of any impact, the two best practices included (25 December 2026)
    assert [line for v, line in zip(report["violations"], lines) if v["page"] in KEY_PAGES] == []
    assert report["scrolling"] == [], report["scrolling"]              # no address scrolls sideways without taking focus
