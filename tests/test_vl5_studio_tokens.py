"""Round VL5 (15 December 2026, experimental): the prototype's palette in the studio view, as values only
(fabric_backend/static/studio/studio.css, the --studio-* tokens). Without a browser: the tokens are defined in light and
in dark the way site.css does it (the system preference unless data-theme="light", and data-theme="dark"), the two dark
blocks are the same, every text and state pair meets WCAG AA in both themes as computed from the file's own values, each
of the seven stages (studio_state.STAGES) has its mascot, site.css and the other pages do not use the tokens, and with
KRUSGRAPH_STUDIO_VIEW off nothing reads the file. In Chromium: tests/test_vl4c_studio_view.py (test_vl5_*)."""
from __future__ import annotations

import re

from fabric_backend import guided_studio, pages, studio_state as ss

CSS = (pages.STATIC_DIR / guided_studio.STATIC_SUB / "studio.css").read_text(encoding="utf-8")
SITE = (pages.STATIC_DIR / "site.css").read_text(encoding="utf-8")


def _block(start: str) -> dict:
    i = CSS.index(start) + len(start)
    body = CSS[i:CSS.index("}", i)]
    return dict(re.findall(r"(--studio-[a-z-]+):\s*([^;]+);", body))


LIGHT = _block(":root {")
DARK_SYSTEM = _block(':root:not([data-theme="light"]) {')
DARK_CHOSEN = _block(':root[data-theme="dark"] {')
DARK = {**LIGHT, **DARK_CHOSEN}


def _lum(hexs: str) -> float:
    v = [int(hexs[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    v = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in v]
    return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]


def ratio(a: str, b: str) -> float:
    x, y = sorted((_lum(a), _lum(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)


# (foreground, background, need): text 4.5:1, borders, edges and the focus ring 3:1 (WCAG 1.4.3, 1.4.11)
PAIRS = [("fg", "bg", 4.5), ("fg", "card", 4.5), ("muted", "bg", 4.5), ("muted", "card", 4.5),
         ("on-primary", "primary", 4.5), ("accent-fg", "accent", 4.5), ("primary", "accent", 3),
         ("success-ink", "bg", 4.5), ("success-ink", "card", 4.5), ("warning-ink", "warning-bg", 4.5),
         ("warning-ink", "bg", 4.5), ("fg", "warning-bg", 4.5),
         ("success", "bg", 3), ("warning", "bg", 3), ("ring", "bg", 3), ("ring", "card", 3)]
for m in ("onto", "thinker", "builder"):
    PAIRS += [("on-mascot", m, 4.5), (f"{m}-ink", "bg", 4.5), (f"{m}-ink", "card", 4.5)]


def test_the_tokens_are_hex_like_site_css():
    assert "oklch(" not in SITE                       # site.css writes colours in hex; the view does the same
    for name, value in LIGHT.items():
        if name not in ("--studio-radius", "--studio-chip-radius"):
            assert re.fullmatch(r"#[0-9A-F]{6}", value.strip()), (name, value)
    assert LIGHT["--studio-radius"].strip() == "22px" and LIGHT["--studio-chip-radius"].strip() == "12px"


def test_dark_follows_the_site_theme_mechanism():
    # the same two selectors site.css uses, with the same values in both
    assert '@media (prefers-color-scheme: dark) {\n  :root:not([data-theme="light"]) {' in CSS
    assert DARK_SYSTEM == DARK_CHOSEN and DARK_CHOSEN
    assert set(DARK_CHOSEN) <= set(LIGHT)
    for k in ("--studio-bg", "--studio-fg", "--studio-primary", "--studio-success", "--studio-warning"):
        assert DARK[k] != LIGHT[k], k


def test_every_text_and_state_pair_meets_aa_in_light_and_dark():
    low = []
    for theme, t in (("light", LIGHT), ("dark", DARK)):
        for fg, bg, need in PAIRS:
            r = ratio(t[f"--studio-{fg}"].strip(), t[f"--studio-{bg}"].strip())
            if r < need:
                low.append((theme, fg, bg, round(r, 2)))
    assert low == [], low


def test_each_of_the_seven_stages_has_its_mascot():
    ids = [sid for sid, _ in ss.STAGES]
    assert len(ids) == 7
    thinker = re.search(r'(\.studio-stage\[data-stage="[a-z_]+"\](?:, )?)+ \{ --studio-stage: var\(--studio-thinker\)', CSS).group(0)
    builder = re.search(r'(\.studio-stage\[data-stage="[a-z_]+"\](?:, )?)+ \{ --studio-stage: var\(--studio-builder\)', CSS).group(0)
    named = {"thinker": re.findall(r'data-stage="([a-z_]+)"', thinker), "builder": re.findall(r'data-stage="([a-z_]+)"', builder)}
    assert named == {"thinker": ["decisions", "dry_runs"], "builder": ["built", "read_back"]}
    assert all(x in ids for v in named.values() for x in v)
    # the rest is Onto, the default on every stage
    assert ".studio-stage { --studio-stage: var(--studio-onto); --studio-stage-ink: var(--studio-onto-ink);" in CSS


def test_the_tokens_stay_in_the_view():
    assert "--studio-" not in SITE
    for p in pages.STATIC_DIR.rglob("*"):
        if p.is_file() and p.suffix in (".css", ".js", ".html") and p.parent.name != guided_studio.STATIC_SUB:
            assert "--studio-" not in p.read_text(encoding="utf-8", errors="ignore"), p
    # the site's asset version reads the top-level files only, so changing the view's file does not roll it over
    assert all(p.parent == pages.STATIC_DIR for p in pages.STATIC_DIR.glob("*.css"))


def test_with_the_switch_off_nothing_reads_the_file(monkeypatch):
    monkeypatch.delenv(guided_studio.ENV, raising=False)
    assert guided_studio.page_parts() is None
    before = pages.asset_version()
    pages._ASSET_V = None
    assert pages.asset_version() == before
