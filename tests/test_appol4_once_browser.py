"""Round APPOL4 (3) (19 December 2026): /app says its promise once, and the verify card says its counts once.

- The promise ("Nothing is written to Fabric until you confirm a Create.") is in the head, in view at every step. It
  was said again by the Builder after every check ("Nothing has been written to Fabric in this session: ...") and
  three more times in the dry run's bubble ("... nothing is created until you say yes", "Nothing is created yet.",
  "That was a dry run: nothing was created."), and once more after the workspace roles ("Nothing is written."). Now
  the Builder says what comes next; after a Create its closing line still says what this session wrote. The coach's
  own lines (coach.LINE, the other surfaces) and the tools' answers are unchanged.
- verify_build's sentence "6 items: 4 verified, 1 differs, 1 not checked." stood right above four tiles with the same
  four counts; the card leaves it out when it says exactly the tiles' counts and keeps what follows it ("Figures: ...").
- A one-line chip keeps its 44 px next to a chip with a hint (it was stretched to the tallest in its row).

Without a browser: the page's lines, the closing line and the summary's rule. In Chromium (tests/appol4_once_browser.js,
the hosted app of tests/test_appol1_app_browser.py) at 1280 px light and 390 px dark with axe-core (WCAG 2.0/2.1 A and
AA) and the sideways overflow. Set APPOL4_SHOTS to a folder to keep a screenshot per step."""
from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

import pytest

from fabric_backend import coach, guided_app, guided_build
from test_appol1_app_browser import AXE_JS, TESTS, served  # noqa: F401  (APPOL1's hosted app, the build workspace empty)

SHOTS = os.environ.get("APPOL4_SHOTS", "")
PROMISE = re.compile(r"nothing (is|was|has been|would be) (written|created)|nothing is created until|until you (confirm|say yes)", re.I)


def _lines() -> dict:
    page = guided_app.page_html("Alex Example")
    return json.loads(page.split('<script type="application/json" id="app-lines">', 1)[1].split("</script>", 1)[0])


def test_the_promise_is_in_the_head_and_in_no_line_of_the_page():
    page = guided_app.page_html("Alex Example")
    assert f"Signed in as Alex Example. {guided_app.HEADER}</p>" in page and PROMISE.search(guided_app.HEADER)
    lines = _lines()
    assert lines["build"] == guided_app.BUILD_LINE == "Bronze to silver to gold: a dry run first."
    assert lines["dry_run"] == guided_app.DRY_RUN_LINE == "Create lists these names once more and asks."
    assert lines["nothing"] == ""
    assert [k for k, v in lines.items() if isinstance(v, str) and PROMISE.search(v)] == []
    # the coach's own lines, which the other surfaces draw, are as they were
    assert coach.LINE["build"].endswith("nothing is created until you say yes.") and coach.LINE["dry_run"].startswith("That was a dry run")


def test_the_closing_line_is_said_once_something_was_written():
    assert guided_app.closing_line("") == "" and guided_app.closing_line("no-such-session") == ""
    sid = "appol4-once"
    try:
        guided_build._state(sid)["created"].append({"id": "x1", "name": "alpha_model", "type": "SemanticModel"})
        assert guided_app.closing_line(sid).startswith("In this session Create wrote 1 item to Fabric, after your confirm: alpha_model.")
    finally:
        guided_build.BUILDS.drop(sid)


@pytest.mark.parametrize("summary,counts,want", [
    ("6 items: 4 verified, 1 differs, 1 not checked. Figures: 0 verified, 0 differ, 4 not checked.",
     {"items": 6, "verified": 4, "differs": 1, "not_checked": 1}, "Figures: 0 verified, 0 differ, 4 not checked."),
    ("1 item: 1 verified, 0 differ, 0 not checked.", {"items": 1, "verified": 1, "differs": 0, "not_checked": 0}, ""),
    # a count the tiles do not show stays
    ("3 items: 1 verified, 0 differ, 2 built by an earlier version, 0 not checked.", {"items": 3, "verified": 1, "differs": 2, "not_checked": 0},
     "3 items: 1 verified, 0 differ, 2 built by an earlier version, 0 not checked."),
    # a sentence that does not say the tiles' counts stays
    ("6 items: 4 verified, 1 differs, 1 not checked.", {"items": 6, "verified": 5, "differs": 0, "not_checked": 1}, "6 items: 4 verified, 1 differs, 1 not checked."),
    ("6 items: 4 verified, 1 differs, 1 not checked.", {}, "6 items: 4 verified, 1 differs, 1 not checked."),
    ("Nothing to verify: no built item was named.", {"items": 0}, "Nothing to verify: no built item was named."),
])
def test_the_summary_leaves_out_only_what_the_tiles_say(summary, counts, want):
    assert guided_build.summary_not_on_tiles(summary, counts) == want


# ------------------------------------------------------------------ in Chromium ----------------------------------------

RUNS = [("1280-light", 1280, 900, "light"), ("390-dark", 390, 844, "dark")]


@pytest.fixture(scope="module", params=RUNS, ids=[r[0] for r in RUNS])
def run(request, served):  # noqa: F811
    name, w, h, scheme = request.param
    served["fresh"]()
    prefix = []
    if SHOTS:
        Path(SHOTS).mkdir(parents=True, exist_ok=True)
        prefix = [str(Path(SHOTS) / f"APPOL4-once-{name}")]
    r = subprocess.run(["node", str(TESTS / "appol4_once_browser.js"), served["origin"], str(w), str(h), scheme, str(AXE_JS)] + prefix,
                       capture_output=True, text=True, timeout=600, cwd=TESTS.parent)
    assert r.returncode == 0, r.stderr[-4000:]
    out = json.loads(r.stdout)
    assert not out.get("fatal"), out.get("fatal")
    return out


def test_browser_the_promise_is_said_once_in_the_head(run):
    assert run["errors"] == []
    assert run["head"] == f"Signed in as Alex Example. {guided_app.HEADER}"
    assert [bool(PROMISE.search(x)) for x in re.split(r"(?<=\.) ", run["head"])] == [False, True]      # one sentence of the head
    assert run["promise"] == {"workspace": [], "check": [], "dry-run": [], "verified": []}
    assert run["afterCheck"] == [guided_app.NEXT_LINE]                       # one line: what comes next
    dry = run["dry"]
    assert dry[0] == guided_app.BUILD_LINE and dry[1] == "The dry run: 6 items would be written."  # APFIX2: the place is on the Builds in line
    assert dry[-1] == guided_app.DRY_RUN_LINE
    assert any(x.startswith("Workspace roles proposed") and x.endswith("(the report inherits the model's).") for x in dry), dry
    # where it writes, the dialog still says exactly what and that nothing is deleted
    assert "Krusgraph writes only these, in this order, and deletes nothing." in run["dialog"]


def test_browser_the_verify_card_says_its_counts_once(run):
    v = run["verify"]
    assert len(v["tiles"]) == 4 and v["tiles"][0] == "6 items read back"
    said = " ".join(b["text"] for b in v["before"])
    assert not re.search(r"\d+ items?: \d+ (?:verified|match)", said), v["before"]
    assert all(b["text"] and b["height"] > 0 for b in v["before"]), v["before"]     # no empty paragraph is drawn
    assert [b["text"] for b in v["before"]] in ([], ["Figures: 0 agree with the rows, 0 differ, 4 not checked."]), v["before"]


def test_browser_a_one_line_chip_keeps_its_height_next_to_one_with_a_hint(run):
    chips = {c["label"]: c for c in run["chips"]}
    plain, hinted = chips["build"], chips["demo"]
    assert hinted["hint"] and not plain["hint"]
    assert plain["height"] == 44 and hinted["height"] > 50, (plain, hinted)
    if plain["top"] < hinted["top"] + hinted["height"] and hinted["top"] < plain["top"] + plain["height"]:   # on one row
        assert abs(plain["middle"] - hinted["middle"]) <= 1


def test_browser_axe_and_no_sideways_scroll(run):
    assert list(run["axe"]) == ["workspace", "check", "dry-run", "verified"]
    assert [(k, v) for k, v in run["axe"].items() if v] == []
    assert [(k, v) for k, v in run["overflow"].items() if v > 0] == []
