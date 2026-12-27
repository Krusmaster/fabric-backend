"""Round APPGAP4 (27 December 2026): the map's next-step buttons (APPGAP1's gap analysis, d12; design VL4d).

The map said "Next step, in the chat: Decide 1" with no way back to the chat's button for it. A stage's next step is now a
button on the map that goes to the chat and takes no step itself:

- Decide: "Open the Decide answers" brings the waiting card's answers into view in the chat with the first one focused;
  before the card is open, the chat's own "Next: Decide" is focused.
- Every other step of the state's closed list: "Go to the chat: <the step>" focuses the chat's own button for it, found
  by its words; where the chat does not offer that step now, the first of the chat's buttons is focused and a polite
  line says so. Read lineage stays the view's own read-only button (VL4f).
- A step that writes (Create, Update the build in place, a refresh, a pipeline run) is only pointed at: its note says it
  writes only after the dry run and the person's confirm in the chat, which stay as they are.
- /app has no message box, so no button fills one.

All of it is in studio.js and studio.css, which are served only while KRUSGRAPH_STUDIO_VIEW is on; with it off the page
is byte for byte as before, and the studio state is unchanged (no golden file moves).

In Chromium (tests/appgap4_map_buttons_browser.js): at 1280 px light and 1440 px dark (split) and 390 px dark (Chat | Map),
each button is reached with Tab, its focus ring measured, and pressed with Enter; after the press the focus is on the
chat's button, no request went to /app/api/step or /app/api/build, no entry was added to the chat and no dialog opened.
axe-core on the whole page after each press; nothing sideways. Screenshots: set APPGAP4_SHOTS.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

import pytest

pytest.importorskip("jwt")

from fabric_backend import guided_studio, studio_state as ss  # noqa: E402

TESTS = Path(__file__).parent
ROOT = TESTS.parent
STUDIO_JS = ROOT / "fabric_backend" / "static" / "studio" / "studio.js"
STUDIO_CSS = ROOT / "fabric_backend" / "static" / "studio" / "studio.css"
APP_JS = ROOT / "fabric_backend" / "static" / "app.js"
BANNED = ("proven", "integrated with", "works with", "partner", "certified", " GA ", "validated", "the only", "seamless",
          "one-click", "self-learning", "stores nothing", "verified", "official", "endorsed", "without a dry run")


def _part():
    js = STUDIO_JS.read_text(encoding="utf-8")
    return js[js.index("  // ---- APPGAP4 (d12, VL4d)"):js.index("  // APFEAT1: the mascot that owns each stage")]


def test_every_next_action_but_lineage_has_words_to_find_its_chat_button():
    part = _part()
    words = part[part.index("var GO_WORDS = {"):part.index("};", part.index("var GO_WORDS = {"))]
    keys = set(re.findall(r"(\w+): /", words))
    assert keys == set(ss.NEXT_ACTIONS) - {"read_lineage"}


def test_a_map_button_sends_nothing_and_clicks_nothing():
    part = _part()
    assert "fetch(" not in part and "post(" not in part and "XMLHttpRequest" not in part
    assert ".click(" not in part and "dispatchEvent" not in part and "innerHTML" not in part
    assert "dataset.focus" not in part                       # app.js's own marker for a step the person took
    # the press only shows the chat, scrolls and focuses
    go = part[part.index("  function goChat(next) {"):part.index("  function goButton(next) {")]
    assert "view(false);" in go and ".focus({ preventScroll: true })" in go and "scrollIntoView" in go
    assert "prefers-reduced-motion: reduce" in go


def test_the_stage_draws_the_button_and_keeps_read_lineage_and_the_words():
    js = STUDIO_JS.read_text(encoding="utf-8")
    body = js[js.index("  function stage(st, s) {"):js.index("  // ---- VL6: what was counted")]
    assert "s.next.action === 'read_lineage'" in body
    assert body.index("s.next.action === 'read_lineage'") < body.index("GO_WORDS[s.next.action]")
    assert "else if (s.next) add(li, el('p', 'studio-next', 'Next step, in the chat: '" in body     # a step not listed


def test_the_words_of_the_buttons_and_notes():
    part = _part()
    assert "'Open the Decide answers'" in part and "'Go to the chat: ' + next.label" in part
    assert "It writes only after the dry run and your confirm there." in part
    assert "nothing happens until you press" in part
    for w in BANNED:
        assert w.lower() not in part.lower(), w


def test_the_css_adds_no_colour_and_keeps_the_target_size():
    css = STUDIO_CSS.read_text(encoding="utf-8")
    rule = css[css.index("/* APPGAP4 (d12, VL4d)"):]
    assert "#" not in rule and "rgb" not in rule
    assert ".studio-next .btn, .studio-read { min-height: 44px }" in css


def test_app_js_is_untouched_and_the_switch_off_serves_no_studio_script(monkeypatch):
    assert "studio-go" not in APP_JS.read_text(encoding="utf-8")
    monkeypatch.delenv(guided_studio.ENV, raising=False)
    assert guided_studio.page_parts() is None


# ------------------------------------------------------------------ in Chromium ----------------------------------------

from test_appgap1_sample_map import served, vl4c  # noqa: E402,F401  (APPGAP1's hosted app: the view and the split on)
from fabric_backend import guided_app  # noqa: E402

RUNS = [("1280", 1280, 900, "light"), ("1440", 1440, 900, "dark"), ("390", 390, 844, "dark")]


@pytest.fixture(scope="module", params=RUNS, ids=[f"{r[0]}-{r[3]}" for r in RUNS])
def run(request, served):  # noqa: F811
    name, w, h, scheme = request.param
    guided_app.LAST.clear()
    guided_app.SAMPLE.clear()
    guided_studio.STUDIO.clear()
    shots = os.environ.get("APPGAP4_SHOTS", "")
    prefix = str(Path(shots) / f"APPGAP4-buttons-{name}-{scheme}") if shots else ""
    if shots:
        Path(shots).mkdir(parents=True, exist_ok=True)
    r = subprocess.run(["node", str(TESTS / "appgap4_map_buttons_browser.js"), served["origin"], str(w), str(h), scheme,
                        str(vl4c.AXE_JS), prefix], capture_output=True, text=True, timeout=300, cwd=ROOT)
    assert r.returncode == 0, r.stderr[-4000:]
    out = json.loads(r.stdout)
    out["width"] = w
    return out


def _untouched(x):
    assert x["steps"] == 0 and x["builds"] == 0 and x["added"] == 0 and x["dialog"] is False, x


def test_browser_the_map_offers_its_next_steps_as_buttons(run):
    assert run["errors"] == []
    assert run["split"] is (run["width"] >= 1100)
    by = {b["stage"]: b for b in run["buttons"]}
    dec = by["decisions"]
    assert dec["action"] == "decide" and dec["text"] == "Open the Decide answers"
    assert dec["line"].startswith("Next step: Decide 1. Open the Decide answers")
    assert by["plan"]["text"] == "Go to the chat: Count again"
    for b in run["buttons"]:
        assert b["type"] == "button" and b["h"] >= 44 and b["right"] <= 0, b
        assert "lineage" != b["stage"]                        # Read lineage is the view's own read-only button


def test_browser_decide_goes_to_the_chats_own_button_and_sends_nothing(run):
    r = run["ring"]
    assert r["on"] is True and r["stage"] == "decisions" and r["visible"] is True
    assert r["style"] == "solid" and r["width"] >= 2
    d = run["decide"]
    _untouched(d)
    assert d["inInput"] is True and d["words"] == "Next: Decide" and d["chatShown"] is True and d["inView"] is True
    assert d["visible"] is True
    assert d["live"] == "In the chat: Next: Decide. Nothing is sent until you press it."


def test_browser_with_the_card_open_it_opens_the_answers(run):
    a = run["answers"]
    _untouched(a)
    assert a["inCard"] is True and a["chatShown"] is True and a["inView"] is True
    assert a["words"] in ("Accept", "Reject")
    assert a["live"] == "The Decide answers are in the chat. Nothing is sent until you press one."


def test_browser_the_dry_run_is_run_only_from_the_chat(run):
    d = run["dry"]
    _untouched(d)
    assert d["inInput"] is True and d["words"] == "Next: Dry run" and d["chatShown"] is True


def test_browser_a_map_drawn_again_keeps_the_keyboard_on_its_stage(run):
    # FLAKE2: the map's read after Accept was held and its answer drawn while the focus was on the dry run's node. Before,
    # the drawing dropped the focus, Tab started at the top of the map and reached the plan's "Count again", whose words
    # matched the chat's "Back to the check" (CI, job 161079581282, 390-dark)
    d = run["dry"]
    assert d["held"] >= 1 and d["redrawn"] is True, d
    assert d["kept"] == "studio-node-dry_runs", d
    assert d["pressed"] == "dry_runs", d


def test_browser_a_step_that_writes_is_only_pointed_at(run):
    c = run["create"]
    assert c["text"] == "Go to the chat: Create 3 items\u2026"
    assert "It writes only after the dry run and your confirm there." in c["line"]
    _untouched(c)
    assert c["inInput"] is True and c["chatShown"] is True
    assert c["live"] == "The chat does not offer Create 3 items\u2026 now. Its buttons for the step it is on are shown."


def test_browser_no_axe_violation_and_nothing_sideways(run):
    assert run["violations"] == []
    assert run["overflow"] <= 0
