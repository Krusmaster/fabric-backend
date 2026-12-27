"""Round APPGAP2 PR 1 (27 December 2026): the studio view's words for someone who has only /app, and a skeleton while the
map is read (APPGAP1's gap analysis, d8 to d10).

- d8: the Source stage without a requirements list said "Not offered in /app yet: a requirements list is read by the
  source plan in your MCP client": true, but no next step for a person who has only /app. It now says the list is not
  needed for the next step, to go on in the chat, and where a list is read.
- d9: the map named "your MCP client", which a first-time visitor does not know. The Source and Lineage stages now say
  "your own AI assistant with Krusgraph added as a connector (an MCP client)".
- d10: while the map's first state is read, the column was blank under its head. It now shows a skeleton (a block for
  the drawing, one for the counts, one card per stage; aria-hidden), the section is aria-busy and the head says
  "Reading the map…"; an answer or an error takes it away, and a later read keeps the map as drawn.

All of it is in the studio state and studio.js/studio.css, which are served only while KRUSGRAPH_STUDIO_VIEW is on (and the
audit report, only while KRUSGRAPH_AUDIT is on); with the switches off the page is byte for byte as before.

In Chromium (tests/appgap2_map_browser.js): at 1280 px light, 1440 px dark (split) and 390 px dark (Chat | Map), the
first read held back while the skeleton is measured, then the sample's Check and the stages' words; axe-core on the map
while it loads and after, nothing sideways, no request to the build endpoint. Screenshots: set APPGAP2_SHOTS.

Round FLAKE1: the first read could race a second one (Map pressed, then the chat's read 300 ms after its last line), whose
answer took the skeleton away before it was measured. studio.js now sends one read of the state at a time; a read asked
for meanwhile runs once after it. The browser presses Map again while the first read is held and counts what is sent.
"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

pytest.importorskip("jwt")

from fabric_backend import guided_studio, studio_state as ss  # noqa: E402

TESTS = Path(__file__).parent
ROOT = TESTS.parent
STUDIO_JS = ROOT / "fabric_backend" / "static" / "studio" / "studio.js"
STUDIO_CSS = ROOT / "fabric_backend" / "static" / "studio" / "studio.css"
ASSISTANT = "your own AI assistant with Krusgraph added as a connector (an MCP client)"
NO_REQ = ("Not needed for the next step: go on in the chat. A requirements list is not read in /app yet; to check one "
          "against the source, give it to " + ASSISTANT + ", whose source plan reads it.")


def _shop_state(**kw):
    from fabric_backend import studio_sample as S
    rv = S.review_of(None)
    return ss.build(ss.plan_of_review(rv), rv, version=2, **kw)


def _by_id(st):
    return {x["id"]: x for x in st["stages"]}


def test_the_words_are_the_constants():
    assert ss.ASSISTANT == ASSISTANT and ss.NO_REQUIREMENTS == NO_REQ


def test_the_source_stage_without_a_list_says_what_to_do_next_in_app():
    st = _shop_state(requirements_readable=False, lineage_readable=False)
    src = _by_id(st)["source"]
    assert src["next"] is None and src["why"] == NO_REQ
    assert "go on in the chat" in src["why"] and "MCP client" in src["why"]


def test_the_lineage_stage_names_the_assistant_not_only_an_mcp_client():
    st = _shop_state(requirements_readable=False, lineage_readable=False)
    lin = _by_id(st)["lineage"]
    assert lin["next"] is None
    assert lin["why"] == "Not offered in /app yet: lineage is read by the lineage tool in " + ASSISTANT + "."


def test_with_the_lists_readable_the_view_offers_its_own_steps_as_before():
    st = _shop_state(requirements_readable=True, lineage_readable=True)
    by = _by_id(st)
    assert by["source"]["why"] == "Paste a requirements list under this stage: the source plan says which source objects it needs."
    assert by["lineage"]["next"] == {"action": "read_lineage", "label": "Read lineage", "writes": False}


def test_no_stage_says_your_mcp_client_bare():
    for readable in (False, True):
        st = _shop_state(requirements_readable=readable, lineage_readable=readable)
        for s in st["stages"]:
            assert "your MCP client" not in json.dumps(s), s["id"]
    src = (ROOT / "fabric_backend" / "studio_state.py").read_text(encoding="utf-8")
    assert "your MCP client" not in src


def test_the_skeleton_is_drawn_from_nothing_and_leaves_on_any_answer():
    js = STUDIO_JS.read_text(encoding="utf-8")
    part = js[js.index("// APPGAP2 (d10)"):js.index("add(sec, head, live, note, skel, graphBox, countBox, list);")]
    assert "skel.setAttribute('aria-hidden', 'true');" in part and "SKEL_STAGES = 7" in part
    assert "sec.setAttribute('aria-busy', 'true'); when.textContent = 'Reading the map\\u2026';" in part
    assert "innerHTML" not in part and "fetch(" not in part
    body = js[js.index("  function read() {"):js.index("  // ---- VL6: the split view from 1100 px")]
    assert "if (!state) loading(true);" in body
    assert "if (inflight) {" in body and body.index("if (inflight) {") < body.index("function readOnce() {")   # FLAKE1
    assert body.index("loading(false);") < body.index("if (!j.unchanged) draw(j);")
    assert "if (!skel.hidden) { loading(false); if (!state) when.textContent = ''; }" in body       # an error: gone too
    css = STUDIO_CSS.read_text(encoding="utf-8")
    rule = css[css.index("/* APPGAP2 (d10)"):css.index(".app-chat[hidden], .studio[hidden]")]
    assert "#" not in rule and "rgb" not in rule                       # the view's own tokens, no new colour
    assert "@media (prefers-reduced-motion: no-preference)" in rule and "forced-colors: active" in rule
    assert rule.index("@media (prefers-reduced-motion: no-preference)") < rule.index("animation:")
    assert ".studio-skel[hidden] { display: none }" in css


def test_with_the_switch_off_the_page_has_no_studio_script(monkeypatch):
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
    shots = os.environ.get("APPGAP2_SHOTS", "")
    prefix = str(Path(shots) / f"APPGAP2-map-{name}-{scheme}") if shots else ""
    if shots:
        Path(shots).mkdir(parents=True, exist_ok=True)
    r = subprocess.run(["node", str(TESTS / "appgap2_map_browser.js"), served["origin"], str(w), str(h), scheme,
                        str(vl4c.AXE_JS), prefix], capture_output=True, text=True, timeout=300, cwd=ROOT)
    assert r.returncode == 0, r.stderr[-4000:]
    out = json.loads(r.stdout)
    out["width"] = w
    return out


def test_browser_a_skeleton_stands_while_the_map_is_read(run):
    assert run["errors"] == [] and run["held"] == 1
    assert run["split"] is (run["width"] >= 1100)
    lo = run["loading"]
    assert lo["seen"] is True and lo["skel"] is True and lo["skelHidden"] == "true"
    assert lo["busy"] == "true" and lo["when"] == "Reading the map\u2026"
    assert lo["blocks"] == 9 and lo["stagesBlocks"] == 7 and lo["blocksDrawn"] == 9     # drawn, not collapsed
    assert lo["skelHeight"] >= 300 and lo["skelText"] == "" and lo["stages"] == 0


def test_browser_a_read_asked_for_while_the_first_is_on_its_way_waits_for_it(run):
    # FLAKE1: Map pressed again (below 1100 px) or a step in the chat (from it) while the first read is held sends nothing
    # beside it, so no other answer takes the skeleton away; the read runs once after the first.
    assert run["besideHeld"] == 0
    st = run["stillLoading"]
    assert st["skel"] is True and st["busy"] == "true" and st["when"] == "Reading the map\u2026" and st["stages"] == 0


def test_browser_the_skeleton_leaves_when_the_state_arrives_and_a_later_read_keeps_the_map(run):
    ld = run["loaded"]
    assert ld["skel"] is False and ld["busy"] is None and ld["stages"] == 7
    assert ld["when"] == "Nothing counted in this session yet."
    assert run["readAgain"] == {"skel": False, "stages": 7}


def test_browser_the_stages_say_what_to_do_in_app(run):
    w = run["words"]
    assert w["source"] == NO_REQ
    assert "your MCP client" not in w["text"]
    assert run["builds"] == 0


def test_browser_no_axe_violation_while_loading_or_after_and_nothing_sideways(run):
    assert run["violations"] == []
    assert run["overflow"] <= 0
