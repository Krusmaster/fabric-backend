"""RECOLOR1 (25 December 2026): the three sketches of "A worked example" (the tables, names then rows, the doubled
total; wide and portrait) in the site's own colours and font stacks. They were drawn in a navy and a blue that
site.css does not have.

What must hold: a sketch uses no colour that is not a light site.css token and no font stack that is not the site's;
coral, the site's error colour, is only on the total that came out too large; and nothing but colours, font stacks,
font weights and marker ids differs from the files as SITEIMG1 (#585) left them: every text string, and every
position and size, is pinned here by a hash taken from those files (commit 5e8509df), so no number moved. The sketches
show no Fabric item, so they carry no Microsoft icon."""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

import pytest

from tests.changelog_text import changelog_text

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "fabric_backend" / "static"
# file: (number of <text> strings, sha256 of them joined by newlines, sha256 of the file without colours and fonts),
# all three read from the files on main before this round
BEFORE = {
    "worked-example-tables.svg": (69, "a4d32e4f0f067622268666f78a7dd96e0546db1f346ac91b04f75009a6caabff",
        "8813756a4385d6953e1e57c213cc3b0436af62e64a141e7c1aa6ef6ebf566c47"),
    "worked-example-tables-portrait.svg": (67, "337dd56857398869ce8a2f5013a1cc9f8fa52501481466df6a1bad5323ccc184",
        "baef43d904ae667a081cc96a87da83e70dde1f5ed16efcb55dd94eb9a3a72975"),
    "worked-example-names-then-rows.svg": (21, "44948f348408707fd7d31d9ff1e1268018e45a033664787d75b8e916be62087b",
        "aaa56a6e7b7276d87c5eb477046be101f8aa70b516771274dc1d8cf832e0208f"),
    "worked-example-names-then-rows-portrait.svg": (26, "2be1680699a4e572829c40fefafb9cc4c1c4b806d038839060cb236aead226a6",
        "81f47e93185b4cf65a600cb9b953b0871b45c3ecdb3c3cb332d75f4184ba0de2"),
    "worked-example-doubled-total.svg": (22, "f5cf8f9ccb828fa5c79b0806a13563cf53edda8a8ac7443337524f594b925dd2",
        "c82b4d6819a2046fdc485522913b403c7ca8a128e96d81a2a538218e068df063"),
    "worked-example-doubled-total-portrait.svg": (22, "90b70f2ff67560a8cfd07bed317d34d965f69b14b208800dadbcafe22592b1bb",
        "0698f9d6802729b41a5f57d0798ea658889aee58109f79f841aaf06b23727b7d"),
}
NAVY_AND_BLUE = ("#12305A", "#0F6CBD", "#1B3F73", "#E3EEF9", "#BCCBE0", "#5E5862")
WRONG = {"22\u202f610.90", "about 13.6x"}                     # the doubled total and how many times too large it is


def _tokens() -> dict:
    """The light values of site.css's first :root block: what a picture file, which cannot follow the theme, may use."""
    css = (STATIC / "site.css").read_text(encoding="utf-8")
    block = re.search(r"(?:^|\n):root\{(.*?)\n\}", css, re.S).group(1)
    return {k: v.strip() for k, v in re.findall(r"--([a-z0-9-]+):([^;]+);", block)}


def _texts(svg: str) -> list[str]:
    return re.findall(r"<text[^>]*>([^<]*)</text>", svg)


def _shape(svg: str) -> str:
    """The file without what this round may change: colours, font stacks, font weights and the marker ids."""
    bare = re.sub(r'#[0-9A-F]{6}|font-family="[^"]*"|font-weight="\d+"|\ba(?:Lav|Ink|Sage|0F6CBD|12305A|5B4A9E)\b', "", svg)
    return re.sub(r" +", " ", bare)


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def test_these_are_the_worked_examples_six_files():
    assert sorted(BEFORE) == sorted(p.name for p in STATIC.glob("worked-example-*.svg"))
    assert sum(n.endswith("-portrait.svg") for n in BEFORE) == 3


@pytest.mark.parametrize("name", BEFORE)
def test_the_sketch_uses_only_site_css_colours_and_font_stacks(name):
    tok = _tokens()
    allowed = {v.upper() for v in tok.values() if re.fullmatch(r"#[0-9A-Fa-f]{6}", v)}
    assert {"#FBF8F5", "#1B1B1F", "#F2735C", "#5B4A9E"} <= allowed
    svg = (STATIC / name).read_text(encoding="utf-8")
    used = set(re.findall(r"#[0-9A-Fa-f]{3,8}\b", svg))
    assert used and used <= allowed, sorted(used - allowed)
    assert not re.search(r"\b(?:rgb|hsl)a?\(", svg) and "style=" not in svg
    assert not re.findall(r'(?:fill|stroke)="(?!#|none"|url\(#)[^"]*"', svg)             # no colour by name either
    for gone in NAVY_AND_BLUE:
        assert gone not in svg
    stacks = {tok[k].replace('"', "'").replace(",", ", ") for k in ("font-head", "font-body", "mono")}
    fonts = set(re.findall(r'font-family="([^"]*)"', svg))
    assert fonts == stacks, fonts ^ stacks
    assert svg.split(">", 1)[0].count(f'font-family="{tok["font-body"].replace(chr(34), chr(39)).replace(",", ", ")}"') == 1
    assert tok["font-head"].startswith('"Fredoka"') and tok["font-body"].startswith('"Nunito"')
    assert tok["ink"] in svg and tok["lav-ink"] in svg                                  # headings in ink, arrows in lavender
    for mid in re.findall(r"url\(#([^)]+)\)", svg):                                     # every arrowhead used is defined
        assert f'<marker id="{mid}"' in svg


@pytest.mark.parametrize("name", BEFORE)
def test_coral_is_only_on_the_total_that_came_out_wrong(name):
    tok = _tokens()
    corals = {tok[k] for k in ("coral", "coral-soft", "coral-ink", "coral-d")}
    svg = (STATIC / name).read_text(encoding="utf-8")
    marked = [ln for ln in svg.split("\n") if any(c in ln for c in corals)]
    if "doubled-total" not in name:
        assert not marked
        return
    in_coral = [t for ln in marked for t in _texts(ln)]
    assert set(in_coral) == WRONG and len(in_coral) == 2
    bars = [ln for ln in marked if ln.startswith("<rect")]
    assert len(bars) == 2 and len(marked) == 4                                          # the too-long bar and the pill behind "about 13.6x"
    assert sum(f'fill="{tok["coral"]}"' in ln for ln in bars) == 1 and sum(f'fill="{tok["coral-soft"]}"' in ln for ln in bars) == 1
    right = [ln for ln in svg.split("\n") if ">1\u202f666.60<" in ln]
    assert len(right) == 1 and f'fill="{tok["sage-ink"]}"' in right[0]                  # the right total is not in the error colour


@pytest.mark.parametrize("name", BEFORE)
def test_every_text_and_every_position_is_as_before_the_recolour(name):
    count, text_sha, shape_sha = BEFORE[name]
    svg = (STATIC / name).read_text(encoding="utf-8")
    texts = _texts(svg)
    assert len(texts) == count == svg.count("<text")
    assert _sha("\n".join(texts)) == text_sha                                          # every string, in order: no number moved
    assert _sha(_shape(svg)) == shape_sha                                               # nor any position, size, title or alt text


@pytest.mark.parametrize("name", BEFORE)
def test_the_sketch_shows_no_fabric_item_and_so_no_microsoft_icon(name):
    svg = (STATIC / name).read_text(encoding="utf-8")
    assert "data-fabric-icon" not in svg and "Gradient" not in svg and "<image" not in svg and "<use" not in svg


def test_changelog_has_the_round():
    assert "- Round RECOLOR1: **" in changelog_text()
