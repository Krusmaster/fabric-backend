"""ICON1 (25 December 2026): the docs sketches "How Krusgraph runs" and "What MCP is" in the site's own colours, with
Microsoft's Fabric item icons beside the names Lakehouse, Warehouse and SQL database.

Microsoft's terms (static/fabric-icons/README.md quotes them) allow the icons in architecture diagrams, training
material and documentation, unchanged, each with its item name close by, and never for another product. What must
hold: every SVG file under static/ is a picture and nothing else (no script, no foreignObject, no event handler, no
link out of the file or off the site); every copy of an icon in a sketch is the stored file's markup byte for byte,
only moved and scaled evenly, with the item's name right after it; the icons folder says whose the icons are; the
sketches use no colour that is not a site.css token and no font stack that is not the site's; and no page outside the
two docs pages shows the sketches."""
from __future__ import annotations

import html
import json
import re
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from fabric_backend import pages, server
from tests.changelog_text import changelog_text

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "fabric_backend" / "static"
ICONS = STATIC / "fabric-icons"
SKETCHES = ("hosted-architecture.svg", "hosted-architecture-portrait.svg", "mcp-call.svg", "mcp-call-portrait.svg")
THREE = {"lakehouse_48_item.svg": "Lakehouse", "data_warehouse_48_item.svg": "Warehouse", "sql_database_48_item.svg": "SQL database"}
PAGES = {"hosted-architecture": "/docs/hosting-and-permissions/architecture",
         "mcp-call": "/docs/answers/what-is-an-mcp-server-for-microsoft-fabric"}
ALL_SVG = sorted(STATIC.rglob("*.svg"))
COPY = re.compile(r'<g data-fabric-icon="([a-z0-9_]+\.svg)" transform="translate\(([\d.]+),([\d.]+)\) scale\(([\d.]+)\)">(.*?)</g>\n(<[^\n]*)', re.S)


@pytest.fixture(scope="module")
def client():
    mp = pytest.MonkeyPatch()
    mp.setenv("PRODUCT_NAME", "Krusgraph")
    mp.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    with TestClient(server.build_app()) as c:
        yield c
    mp.undo()


def _manifest() -> dict:
    return json.loads((ICONS / "manifest.json").read_text(encoding="utf-8"))


def _tokens() -> dict:
    """The light values of site.css's first :root block: what a picture file, which cannot follow the theme, may use."""
    css = (STATIC / "site.css").read_text(encoding="utf-8")
    block = re.search(r"(?:^|\n):root\{(.*?)\n\}", css, re.S).group(1)
    return {k: v.strip() for k, v in re.findall(r"--([a-z0-9-]+):([^;]+);", block)}


def _own(svg: str) -> str:
    """The sketch without Microsoft's markup: what Krusgraph drew."""
    return re.sub(r'<g data-fabric-icon.*?</g>', "", svg, flags=re.S)


# ------------------------------------------------------------------ every SVG file under static/ ---------------------

def test_every_svg_under_static_is_checked():
    assert len(ALL_SVG) >= 72 and {p.parent.name for p in ALL_SVG} >= {"static", "fabric-icons"}
    for name in SKETCHES:
        assert STATIC / name in ALL_SVG


@pytest.mark.parametrize("path", ALL_SVG, ids=lambda p: str(p.relative_to(STATIC)))
def test_an_svg_file_runs_nothing_and_loads_nothing_from_elsewhere(path):
    svg = path.read_text(encoding="utf-8")
    low = svg.lower()
    for bad in ("<script", "<foreignobject", "javascript:", "<iframe", "<embed", "<object", "@import", "<!entity", "<!doctype",
                "<handler", "<listener"):
        assert bad not in low, bad
    assert not re.findall(r"[\s\"']on[a-z]+\s*=", low)                                 # no event handler attribute
    # a link may only point inside the file; an image or font may only be inside the file, in it as data, or on this site
    for ref in re.findall(r"(?:xlink:)?href\s*=\s*[\"']([^\"']*)", svg):
        assert ref.startswith("#") or ref.startswith("data:image/"), ref[:60]
    for ref in re.findall(r"url\(\s*[\"']?([^)\"']*)", svg):
        assert ref.startswith("#") or ref.startswith("data:") or re.fullmatch(r"/static/[A-Za-z0-9._/-]+", ref), ref[:60]
    assert not re.search(r"(?:src|href)\s*=\s*[\"'](?:https?:)?//", svg)


# ------------------------------------------------------------------ the icons in the sketches ------------------------

@pytest.mark.parametrize("name", SKETCHES)
def test_every_copy_of_an_icon_is_the_stored_file_unchanged_with_its_name_beside_it(name):
    svg = (STATIC / name).read_text(encoding="utf-8")
    files = _manifest()["files"]
    copies = COPY.findall(svg)
    assert len(copies) == svg.count("data-fabric-icon") == 3
    assert [c[0] for c in copies] == list(THREE)                                       # each once, in this order
    for file, x, y, scale, inner, nxt in copies:
        stored = (ICONS / file).read_text(encoding="utf-8")
        whole = re.fullmatch(r'<svg xmlns="http://www.w3.org/2000/svg" width="48" height="48" fill="currentColor">(.*)</svg>\s*', stored, re.S)
        assert whole and inner == whole.group(1), file                                 # byte for byte: no path, colour or shape changed
        assert 0.5 <= float(scale) <= 1.5                                              # one number: scaled evenly, never stretched, flipped or turned
        label = re.fullmatch(r'<text x="([\d.]+)" y="([\d.]+)" font-size="(\d+)" font-weight="700" fill="(#[0-9A-F]{6})">([^<]+)</text>', nxt)
        assert label, nxt[:80]
        assert label.group(5) == files[file]["label"] == THREE[file]                   # the item's own name, from the manifest
        size = 48 * float(scale)
        assert 0 < float(label.group(1)) - (float(x) + size) <= 20                     # right beside the icon
        assert float(y) < float(label.group(2)) < float(y) + size                      # and level with it
        assert label.group(4) == _tokens()["ink"]
    # nothing of Microsoft's outside those groups: every gradient of the file belongs to one of the three copies
    assert "Gradient" not in _own(svg) and "<image" not in svg and "<use" not in svg
    assert _manifest()["embeddedIn"][name] == list(THREE)


def test_the_icons_stand_in_these_four_sketches_only_and_never_for_krusgraph():
    m = _manifest()
    assert sorted(m["embeddedIn"]) == sorted(SKETCHES) and set(THREE) <= set(m["files"])
    for path in ALL_SVG:
        svg = path.read_text(encoding="utf-8")
        assert ("data-fabric-icon" in svg) is (path.name in SKETCHES and path.parent == STATIC), path.name
    for name in SKETCHES:
        svg = (STATIC / name).read_text(encoding="utf-8")
        for _file, _x, _y, _s, _inner, nxt in COPY.findall(svg):
            assert "Krusgraph" not in nxt
        texts = re.findall(r"<text[^>]*>([^<]*)</text>", svg)
        assert "Krusgraph is independent and not affiliated with Microsoft." in texts


def test_the_icons_folder_says_whose_they_are():
    readme = (ICONS / "README.md").read_text(encoding="utf-8")
    assert "Microsoft's" in readme and "not covered by the `LICENSE` file" in readme
    assert "https://learn.microsoft.com/en-us/fabric/fundamentals/icons" in readme and "25 December 2026" in readme
    quote = ("Microsoft permits the use of these icons in architectural diagrams, training materials, or documentation. You can "
             "copy, distribute, and display the icons only for the permitted use unless granted explicit permission by Microsoft. "
             "Microsoft reserves all other rights.")
    assert quote in " ".join(readme.replace(">", " ").split())
    for name in ("static/hosted-architecture.svg", "static/mcp-call.svg", "https://registry.npmjs.org/@fabric-msft/svg-icons/"):
        assert name in readme, name
    assert "social posts" in readme and "share image" in readme                        # where they are not used
    for doc in ("THIRD_PARTY_NOTICES.md", "NOTICE", "tools/third_party_notices.py"):
        text = " ".join((ROOT / doc).read_text(encoding="utf-8").split())
        assert "hosted-architecture" in text and "mcp-call" in text, doc
    notices = (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
    assert "the copies of their markup in those four sketches, are not under this repository's MIT" in " ".join(notices.split())


# ------------------------------------------------------------------ the site's colours and fonts ---------------------

@pytest.mark.parametrize("name", SKETCHES)
def test_the_sketch_uses_only_site_css_colours_and_font_stacks(name):
    tok = _tokens()
    allowed = {v.upper() for v in tok.values() if re.fullmatch(r"#[0-9A-Fa-f]{6}", v)}
    assert {"#FBF8F5", "#1B1B1F", "#F2735C"} <= allowed
    own = _own((STATIC / name).read_text(encoding="utf-8"))
    used = set(re.findall(r"#[0-9A-Fa-f]{3,8}\b", own))
    assert used and used <= allowed, sorted(used - allowed)
    assert not re.search(r"\b(?:rgb|hsl)a?\(", own)
    for gone in ("#12305A", "#0F6CBD", "#1B3F73", "#E3EEF9", "#BCCBE0"):                  # the navy and blue of before
        assert gone not in own
    stacks = {tok[k].replace('"', "'").replace(",", ", ") for k in ("font-head", "font-body", "mono")}
    fonts = set(re.findall(r'font-family="([^"]*)"', own))
    assert fonts == stacks, fonts ^ stacks
    assert tok["font-head"].startswith('"Fredoka"') and tok["font-body"].startswith('"Nunito"')


# ------------------------------------------------------------------ where the sketches are shown ---------------------

def test_the_sketches_are_on_their_two_docs_pages_with_the_credit_and_nowhere_else(client):
    for fid, path in PAGES.items():
        page = client.get(path).text
        at = page.index(f'<figure class="hs-figure" id="{fid}">')
        fig = html.unescape(page[at:page.index("</figure>", at)])
        assert "The Fabric item icons are Microsoft's, shown unchanged beside each item's name." in fig
        assert "Microsoft's Fabric item icons stand beside the names Lakehouse, Warehouse and SQL database." in fig      # the alt text
        md = client.get(path + ".md").text
        assert "The Fabric item icons in the sketch are Microsoft's" in " ".join(md.split())
    others = {"/", "/start", "/use-cases", "/it", "/docs"} | {x["path"] for x in pages.docs_pages()}
    others -= set(PAGES.values())
    assert len(others) > 100
    for p in sorted(others):
        r = client.get(p)
        if r.status_code != 200:
            continue
        for name in SKETCHES:
            assert name not in r.text, (p, name)
    og = (STATIC / "og.svg").read_text(encoding="utf-8")                              # the share image carries no Microsoft icon
    assert "data-fabric-icon" not in og and "Gradient" not in og


def test_changelog_has_the_round():
    assert "- Round ICON1: **" in changelog_text()
