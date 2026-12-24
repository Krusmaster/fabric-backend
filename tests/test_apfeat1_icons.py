"""Round APFEAT1 (18 December 2026): small icons on /app's chat chips. app.js gives a chip an icon by fixed rules on its
label (the first match): again (Start over, Try again, ... again), back (Back to ...), create (Create ..., Yes, create),
dry run (... dry run ..., Update ...), check (Check ..., Run a check, Count ...); any other chip has none. The icon is
inline SVG made with DOM calls (no markup), aria-hidden and not focusable, drawn in the chip's own text colour; the
label stays the button's name and its first span, so every test and the typed-choice box (APPAR1) read it as before.

In Chromium (tests/apfeat1_icons_browser.js, tests/test_vl6_split_agent.py's hosted app, driven to the dry run) at
1280 px light and 390 px dark: each chip's icon by the rules, hidden from the accessibility tree, the button named by
its label, 16 px in the text colour, axe-core, no sideways scroll, chips at least 44 px."""
from __future__ import annotations

import json
import os
import re
import subprocess

import pytest

from test_vl6_split_agent import ROOT, TESTS, served, vl4c  # noqa: F401  (VL6's hosted app with every switch on)

SHOTS = os.environ.get("APFEAT1_SHOTS", "")            # a folder for screenshots, when set
JS = (ROOT / "fabric_backend" / "static" / "app.js").read_text(encoding="utf-8")
CSS = (ROOT / "fabric_backend" / "static" / "app.css").read_text(encoding="utf-8")
RULES = [(r"^(start over|start something new|try again|dry run again)\b|\bagain$", "again"), (r"^back\b", "back"),
         (r"^(create|yes, create)\b", "create"), (r"\bdry run\b|^update\b", "dry_run"), (r"^(check(?! another)|run a check|count)\b", "check"),   # APPOL4: no tick on "Check another schema"
         (r"^decide\b", "decide")]                                     # APFIX2: for "Next: Decide"
NEXT = re.compile(r"^next:\s*", re.I)                                  # APFIX2: "Next: <step>" gets that step's icon


def icon_for(label: str) -> str | None:
    """The rules app.js uses, the same patterns (checked against the file below)."""
    text = NEXT.sub("", label.strip())
    return next((k for rx, k in RULES if re.search(rx, text, re.I)), None)


def test_the_rules_in_app_js_are_these():
    block = JS.split("var ICON_RULES = [", 1)[1].split("];", 1)[0]
    got = re.findall(r"\[/(.*?)/i, '([a-z_]+)'\]", block)
    assert [(rx.replace("\\\\", "\\"), k) for rx, k in got] == RULES
    assert set(re.findall(r"^    ([a-z_]+): '", JS.split("var ICON_PATHS = {", 1)[1].split("};", 1)[0], re.M)) == {k for _, k in RULES}


@pytest.mark.parametrize("label,kind", [
    ("Start over", "again"), ("Try again", "again"), ("Dry run again", "again"), ("Read the report again", "again"),
    ("Back to Decide", "back"), ("Create these 8 items\u2026", "create"), ("Yes, create them", "create"),
    ("Update the build in place", "dry_run"), ("Check another schema", None), ("Check the keys", "check"),
    ("Change where to build", None), ("Cancel", None), ("Not now", None), ("demo", None), ("sap_vbap", None)])
def test_the_rules_by_label(label, kind):
    assert icon_for(label) == kind


def test_the_icon_is_svg_by_dom_calls_hidden_and_in_the_text_colour():
    body = JS.split("function icon(kind) {", 1)[1].split("\n  }\n", 1)[0]
    assert "createElementNS" in body and "innerHTML" not in body
    assert "setAttribute('aria-hidden', 'true')" in body and "setAttribute('focusable', 'false')" in body
    assert ".app-icon { width: 16px; height: 16px; flex: none; fill: none; stroke: currentColor;" in CSS
    assert "@media (forced-colors: active) { .app-icon { stroke: ButtonText } }" in CSS


# ------------------------------------------------------------------ in Chromium ----------------------------------------

RUNS = [("1280-light", 1280, 900, "light"), ("390-dark", 390, 844, "dark")]


@pytest.fixture(scope="module", params=RUNS, ids=[r[0] for r in RUNS])
def run(request, served):  # noqa: F811
    name, w, h, scheme = request.param
    r = subprocess.run(["node", str(TESTS / "apfeat1_icons_browser.js"), served["origin"], str(w), str(h), scheme,
                        str(vl4c.AXE_JS)] + ([SHOTS] if SHOTS else []), capture_output=True, text=True, timeout=600, cwd=ROOT)
    assert r.returncode == 0, r.stderr[-4000:]
    return json.loads(r.stdout)


def test_browser_each_chip_has_the_icon_its_label_gives(run):
    assert run["errors"] == []
    chips = run["chips"]
    assert len(chips) >= 5
    for c in chips:
        assert c["icon"] == icon_for(c["label"]), c
    kinds = {c["icon"] for c in chips}
    assert {"create", "back", None} <= kinds, kinds                # seen on the way to the dry run


def test_browser_the_icon_is_decoration_and_the_label_the_name(run):
    for c in run["chips"]:
        assert c["named"] >= 1, c                                   # the button's name starts with its label
        if c["icon"]:
            assert c["hidden"] == "true" and c["focusable"] == "false" and c["first"]
            assert c["size"] == [16, 16] and c["stroke"] == c["colour"]


def test_browser_axe_sideways_scroll_and_targets(run):
    assert run["violations"] == [], run["violations"]
    assert run["overflow"] <= 0
    assert min(c["height"] for c in run["chips"]) >= 44
