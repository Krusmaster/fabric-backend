"""Round APPOL4 (4) (19 December 2026): /app's split view gives the conversation its column.

- In the split view (KRUSGRAPH_STUDIO_SPLIT, from 1100 px) the conversation had about 340 of the column's 770 px at
  1280 x 900 and 160 of 590 px at 1280 x 720: the head took 126 px, the column's tabs 61 px and the buttons with the
  typed-choice box up to 240 px. Now the head is one row (the figure, the title, the status, Sign out) with its line
  under it, the typed choice has its label beside the box, and the buttons never take more than 40% of the column.
- The map said "Keys and links counted 2026-12-19T01:34Z." Now a time is drawn in words ("19 December 2026, 01:34
  UTC") in a <time> whose datetime keeps the ISO value; a value in another form is drawn as it came.
- The agent pane's own text is two sentences and one line: its lede was three lines of a narrow column and the note
  under the suggested questions two. The question box and Ask come before the suggested questions, so they are in
  view before the first question at 1280 x 720 too.

In Chromium (tests/appol4_split_browser.js, the hosted app of tests/test_vl6_split_agent.py with every switch on) at
1280 x 900 light, 1280 x 720 dark and 390 px dark (no split there), with axe-core (WCAG 2.0/2.1 A and AA) and the
sideways overflow. Set APPOL4_SHOTS to a folder to keep a screenshot per step."""
from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

import pytest

from fabric_backend import guided_app
from test_vl6_split_agent import ROOT, TESTS, served, vl4c  # noqa: F401  (VL6's hosted app with every switch on)

SHOTS = os.environ.get("APPOL4_SHOTS", "")
AGENT_JS = (ROOT / "fabric_backend" / "static" / "studio" / "agent.js").read_text(encoding="utf-8")
LEDE = "Your question goes to the Fabric data agent in your workspace, with your own sign-in. Krusgraph hosts no model."
NOTE = "Made by fixed rules from the names in your plan. A tap puts one in the box."
WORDS = re.compile(r"^([1-9]|[12]\d|3[01]) (January|February|March|April|May|June|July|August|September|October|November|December) 20\d\d, [0-2]\d:[0-5]\d UTC$")
ISO = re.compile(r"^20\d\d-\d\d-\d\dT\d\d:\d\d(:\d\d)?Z$")


def _node(served, w, h, scheme, mode, name) -> dict:  # noqa: F811
    prefix = []
    if SHOTS:
        Path(SHOTS).mkdir(parents=True, exist_ok=True)
        prefix = [str(Path(SHOTS) / f"APPOL4-split-{name}")]
    r = subprocess.run(["node", str(TESTS / "appol4_split_browser.js"), served["origin"], str(w), str(h), scheme, str(vl4c.AXE_JS), mode] + prefix,
                       capture_output=True, text=True, timeout=600, cwd=ROOT)
    assert r.returncode == 0, r.stderr[-4000:]
    out = json.loads(r.stdout)
    assert not out.get("fatal"), out.get("fatal")
    return out


def test_the_panes_own_text_is_short():
    assert f"'{LEDE}'" in AGENT_JS and f"'{NOTE}'" in AGENT_JS
    assert "This pane only asks and reads" not in AGENT_JS and "Ask sends it, and the answer is" not in AGENT_JS
    assert "'Asks and reads only. Enter sends; Shift+Enter adds a line.'" in AGENT_JS          # said once, at the box


RUNS = [("1280x900-light", 1280, 900, "light"), ("1280x720-dark", 1280, 720, "dark")]


@pytest.fixture(scope="module", params=RUNS, ids=[r[0] for r in RUNS])
def run(request, served):  # noqa: F811
    name, w, h, scheme = request.param
    out = _node(served, w, h, scheme, "full", name)
    out["tall"] = h >= 900
    return out


def test_browser_the_conversation_has_its_column(run):
    assert run["errors"] == []
    for where in ("workspace", "check"):
        s = run["sizes"][where]
        assert s["split"] and s["head"] <= 80 and s["tabs"] <= 56, (where, s)        # they were 126 px and 61 px
        assert s["out"] >= 44 and s["fig"] == 32 and s["small"] == [], (where, s)
        assert s["headLine"] == f"Signed in as Alex Example. {guided_app.HEADER}"     # the head says what it said
    s = run["sizes"]["check"]
    assert s["say"] <= 60 and s["sayBeside"] is True, s                                # the typed choice: its label beside the box (it was 86 px)
    # the conversation is the log and, since APFEAT2 (2), the "Your choices so far" line just under it (48 px)
    talk = s["log"] + s["sofar"]
    assert talk >= (430 if run["tall"] else 250), s                                     # it was 343 px at 900 and 163 px at 720
    assert talk / s["chat"] >= (0.55 if run["tall"] else 0.42), s
    long = run["longStatus"]
    assert long["head"] <= 80 and long["clear"] and long["inside"], long              # the longest status does not push the head taller


def test_browser_a_long_list_of_names_scrolls_in_its_own_row(run):
    many = run["many"]
    assert many["scrolls"] and many["overflowY"] == "auto", many
    assert many["input"] <= many["chat"] * 0.40 + 1 and many["log"] + many["sofar"] >= 150, many


def test_browser_the_map_says_its_time_in_words(run):
    times = run["times"]
    assert len(times) >= 2 and run["raw"] == [], (times, run["raw"])
    for t in times:
        assert WORDS.match(t["text"]) and ISO.match(t["datetime"]), t
        iso = t["datetime"]
        assert t["text"].endswith(f", {iso[11:16]} UTC") and t["text"].startswith(f"{int(iso[8:10])} ") and iso[:4] in t["text"], t
    first = next(t for t in times if "studio-when" in t["cls"].split())
    assert first["sentence"] == f"Keys and links counted {first['text']}."


def test_browser_the_pane_is_short_and_its_question_box_is_in_view(run):
    pane = run["pane"]
    assert pane["lede"] == LEDE and pane["note"] == NOTE and pane["hint"].startswith("Asks and reads only.")
    assert pane["ledeHeight"] <= 44                                                    # two lines of the column; it was three
    # the box and Ask come before the suggested questions and are in view (at 1280 x 720 the box ended under the fold)
    assert pane["boxFirst"] and pane["qBottom"] < pane["askBottom"] <= pane["view"], pane


def test_browser_axe_and_no_sideways_scroll(run):
    assert list(run["axe"]) == ["workspace", "check", "agent"]
    assert [(k, v) for k, v in run["axe"].items() if v] == []
    assert [(k, v) for k, v in run["overflow"].items() if v > 0] == []


def test_browser_below_the_split_width_the_head_is_the_phones(served):  # noqa: F811
    out = _node(served, 390, 844, "dark", "odd", "390-dark")
    assert out["errors"] == []
    s = out["sizes"]["check"]
    assert not s["split"] and s["small"] == [], s
    # a time in another form is drawn as it came, with no datetime
    assert out["times"] and all(t["text"] == "this morning" and t["datetime"] is None for t in out["times"]), out["times"]
    assert [(k, v) for k, v in out["axe"].items() if v] == [] and [(k, v) for k, v in out["overflow"].items() if v > 0] == []
