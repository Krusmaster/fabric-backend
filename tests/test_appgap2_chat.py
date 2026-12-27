"""Round APPGAP2 PR 2 (27 December 2026): the chat column's empty start in the split view, and a fixed next-step button on
a phone (APPGAP1's gap analysis, the rest of d4 and d5).

- d4: in the split view (from 1100 px) the first step showed Onto's question at the top of the chat column and the
  buttons at its bottom, with most of the column empty between them (APPLOOK1, picture 1). The conversation now ends at
  the bottom of its column, right above the buttons it asks about, as a chat does (`align-content: safe end`): a long
  conversation scrolls as before and its top stays reachable.
- d5: below 1100 px a long answer (a Decide card) pushed the step's buttons far below the window. A fixed button at the
  bottom, "Go to your next step", names them (the waiting card's answers, else the primary button, else the group's
  legend) and brings them into view with the first one focused. It takes no step itself; it shows only while the chat
  is shown and its buttons are below the window, never in the split view or with Map shown.

Both are in studio.js and studio.css, which are served only while KRUSGRAPH_STUDIO_VIEW is on; with it off the page is
byte for byte as before (guided_studio.page_parts answers None).

In Chromium (tests/appgap2_chat_browser.js): at 1280 px light, 1440 px dark (split) and 390 px dark (Chat | Map), the
start, the sample's Decide with the page scrolled to its top, a press of the button, Map, and the next step after
Accept; axe-core on the page's chat and map, nothing sideways, no request to the build endpoint.
Screenshots: set APPGAP2_SHOTS.
"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

pytest.importorskip("jwt")

from fabric_backend import guided_app, guided_studio  # noqa: E402

TESTS = Path(__file__).parent
ROOT = TESTS.parent
STUDIO_JS = ROOT / "fabric_backend" / "static" / "studio" / "studio.js"
STUDIO_CSS = ROOT / "fabric_backend" / "static" / "studio" / "studio.css"
APP_JS = ROOT / "fabric_backend" / "static" / "app.js"
APP_CSS = ROOT / "fabric_backend" / "static" / "app.css"


def test_the_split_log_ends_at_the_bottom_of_its_column_safely():
    css = STUDIO_CSS.read_text(encoding="utf-8")
    assert ".kg-split > .app-chat > .app-log { align-content: safe end }" in css
    assert "align-content: end" not in css                          # never the unsafe form: a long chat keeps its top
    assert ".app-log { list-style: none; margin: 0; padding: 16px; display: grid; gap: 12px; align-content: start;" in (
        APP_CSS.read_text(encoding="utf-8"))                        # below the split, and without the view, as before


def test_the_next_step_button_takes_no_step_and_shows_only_below_the_split():
    js = STUDIO_JS.read_text(encoding="utf-8")
    part = js[js.index("// APPGAP2 (d5)"):js.index("window.KrusgraphStudio = {")]
    assert "matchMedia('(max-width: 1099px)')" in part
    assert "(narrow && narrow.matches && !splitNow() && !chat.hidden) ? nextPlace() : null" in part
    assert "getBoundingClientRect().top > window.innerHeight - 72" in part
    click = part[part.index("jumpB.addEventListener('click'"):part.index("window.addEventListener('scroll', soon")]
    assert ".click()" not in click and "run(" not in click and "post(" not in click and "fetch(" not in click
    assert "scrollIntoView({ block: 'center', behavior: calm ? 'auto' : 'smooth' })" in click
    assert "focus({ preventScroll: true })" in click
    assert "innerHTML" not in part and "textContent = at.hint" in part
    css = STUDIO_CSS.read_text(encoding="utf-8")
    rule = css[css.index("/* APPGAP2 (d5)"):css.index("/* VL6: what was counted")]
    assert "#" not in rule and "rgb" not in rule                    # the view's own tokens, no new colour
    assert "@media (min-width: 1100px) { .studio-jump { display: none } }" in rule
    assert "min-height: 48px" in rule and "env(safe-area-inset-bottom" in rule and "forced-colors: active" in rule
    assert ".studio-jump[hidden] { display: none }" in rule
    assert "studio-jump" not in APP_JS.read_text(encoding="utf-8")   # app.js, served without the view, is untouched


def test_with_the_switch_off_the_page_has_no_studio_script(monkeypatch):
    monkeypatch.delenv(guided_studio.ENV, raising=False)
    assert guided_studio.page_parts() is None


# ------------------------------------------------------------------ in Chromium ----------------------------------------

from test_appgap1_sample_map import served, vl4c  # noqa: E402,F401  (APPGAP1's hosted app: the view and the split on)

RUNS = [("1280", 1280, 900, "light"), ("1440", 1440, 900, "dark"), ("390", 390, 844, "dark")]


@pytest.fixture(scope="module", params=RUNS, ids=[f"{r[0]}-{r[3]}" for r in RUNS])
def run(request, served):  # noqa: F811
    name, w, h, scheme = request.param
    guided_app.LAST.clear()
    guided_app.SAMPLE.clear()
    guided_studio.STUDIO.clear()
    shots = os.environ.get("APPGAP2_SHOTS", "")
    prefix = str(Path(shots) / f"APPGAP2-chat-{name}-{scheme}") if shots else ""
    if shots:
        Path(shots).mkdir(parents=True, exist_ok=True)
    r = subprocess.run(["node", str(TESTS / "appgap2_chat_browser.js"), served["origin"], str(w), str(h), scheme,
                        str(vl4c.AXE_JS), prefix], capture_output=True, text=True, timeout=300, cwd=ROOT)
    assert r.returncode == 0, r.stderr[-4000:]
    out = json.loads(r.stdout)
    out["width"] = w
    return out


def test_browser_no_error_no_axe_violation_nothing_sideways(run):
    assert run["errors"] == [] and run["violations"] == []
    assert run["overflow"] <= 0 and run["decideOverflow"] <= 0
    assert run["builds"] == 0
    assert run["split"] is (run["width"] >= 1100)


def test_browser_in_the_split_view_onto_asks_right_above_the_buttons(run):
    st = run["start"]
    assert st["items"] == 1
    if run["width"] >= 1100:
        assert st["align"] == "safe end"
        assert 0 <= st["gapToButtons"] <= 32, st                # the question stands right above its buttons
        assert st["gapAbove"] > st["logHeight"] / 2, st         # the empty part is above it, not between
        top = run["logTop"]                                      # a long conversation scrolls and keeps its top
        assert top["scrolls"] is True and top["scrollTop"] == 0 and 0 <= top["firstTop"] <= 20, top
    else:
        assert st["align"] == "start"                           # below the split, as before


def test_browser_the_next_step_button_shows_only_on_a_phone_with_the_buttons_below(run):
    for where in ("startJump", "atAnswers"):                     # the buttons are in view: no button
        assert run[where]["exists"] is True and run[where]["shown"] is False, where
    if run["width"] >= 1100:                                     # the split view: never, scrolled or not
        assert run["decide"]["shown"] is False and run["decided"]["shown"] is False
        return
    d = run["decide"]
    assert d["shown"] is True and d["inside"] is True and d["onTop"] is True and d["height"] >= 44
    assert (d["tag"], d["type"]) == ("BUTTON", "button")
    assert d["text"] == "Go to your next step Accept, Reject or Skip for now \u2193"
    assert run["onMap"]["shown"] is False                         # Map shown: gone
    n = run["decided"]
    assert n["shown"] is True and n["hint"] == "Next: Dry run" and n["height"] >= 44


def test_browser_a_press_brings_the_step_into_view_and_takes_no_step(run):
    if run["width"] >= 1100:
        assert "pressed" not in run
        return
    p = run["pressed"]
    assert p == {"focused": "answer", "label": "Accept", "inView": True, "jumpHidden": True, "steps": run["stepsBefore"]}
    assert run["pressedNext"] == {"label": "Next: Dry run", "inView": True, "inInput": True}
