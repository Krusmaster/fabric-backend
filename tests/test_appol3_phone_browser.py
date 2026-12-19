"""Round APPOL3 (2) (18 December 2026): /app on a phone gives the chat its screen back. The chat's head is sticky below
1100 px (APFEAT1), so on a phone its height is taken from the conversation for good: it was 170 px of an 844 px screen
(the figure, the title, the status, two lines of text and Sign out on a row of its own). Up to 480 px the title and
the status now share their rows with Sign out, the line under them runs the full width and the figure is 32 px (under
380 px it is left out so the title stays on one line): 102 px. A bubble's figure is 32 px there, so a card's text is
14 px wider, and the chat's text is 16 px (the site's 17 px is for reading pages). A chip is a pill while its name fits a line and a rounded box when a long workspace or table name takes
two or three (radius 22 px, half of 44 px; it was a 999 px stadium whose text met the curve). "Send" in the typed
choice box no longer breaks into "Sen" and "d" at 360 px, and the typed name's label is seven words, not thirteen.

In Chromium (tests/appol3_phone_browser.js; the hosted app of tests/test_appol1_app_browser.py with two long
workspace names added) at 360 px light, 390 px dark and 1280 px light: the head's height and where each part is, the
same order in the document, sticky after a scroll to the end of a Check, the chips, the Send button, the bubbles'
figure, axe-core (WCAG 2.1 A and AA) and no sideways scroll. Set APPOL3_SHOTS to a folder to keep the screenshots."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

from fabric_backend import server
from test_appol1_app_browser import AXE_JS, TESTS, served  # noqa: F401  (APPOL1's hosted app)

SHOTS = os.environ.get("APPOL3_SHOTS", "")
LONG = ["Alpha Finance and Controlling Northern Region Production Workspace 2026 (shared with group reporting)",
        "alphaveryverylongworkspacenamewithoutanyspacesatall_finance_prod_2026_northern_region"]
RUNS = [("360-light", 360, 740, "light"), ("390-dark", 390, 844, "dark"), ("1280-light", 1280, 900, "light")]


@pytest.fixture(scope="module")
def long_names(served):  # noqa: F811
    mp = pytest.MonkeyPatch()
    listed = server._workspaces
    mp.setattr(server, "_workspaces", lambda headers: listed(headers) + [
        {"id": f"w-long-{i}", "name": n, "capacity_id": "cap-1"} for i, n in enumerate(LONG)])
    yield served
    mp.undo()


@pytest.fixture(scope="module", params=RUNS, ids=[r[0] for r in RUNS])
def run(request, long_names):
    name, w, h, scheme = request.param
    long_names["fresh"]()
    prefix = []
    if SHOTS:
        Path(SHOTS).mkdir(parents=True, exist_ok=True)
        prefix = [str(Path(SHOTS) / f"APPOL3-phone-{name}")]
    r = subprocess.run(["node", str(TESTS / "appol3_phone_browser.js"), long_names["origin"], str(w), str(h), scheme, str(AXE_JS)] + prefix,
                       capture_output=True, text=True, timeout=600, cwd=TESTS.parent)
    assert r.returncode == 0, r.stderr[-4000:]
    out = json.loads(r.stdout)
    assert not out.get("fatal"), out.get("fatal")
    out["width"] = w
    return out


def test_the_head_on_a_phone_is_a_row_and_a_line(run):
    assert run["errors"] == []
    h = run["first"]
    assert h["order"] == ["h1", "status", "p", "button"]              # the reading order is the document's, at every width
    if run["width"] >= 1280:
        assert h["fig"]["width"] == 48 and h["out"]["left"] > h["note"]["right"]     # the wide head is as it was
        return
    assert h["head"]["height"] <= 110, h["head"]                      # it was 170 px
    assert h["h1"]["height"] <= h["lineHeight"] + 2, h["h1"]          # the title on one line
    assert h["out"]["height"] >= 44 and h["out"]["width"] >= 44
    assert h["out"]["left"] >= h["h1"]["right"] and h["out"]["left"] >= h["pill"]["right"]      # Sign out beside them
    assert h["out"]["top"] < h["pill"]["bottom"] and h["out"]["bottom"] <= h["note"]["top"] + 2
    assert h["note"]["top"] >= h["pill"]["bottom"]
    assert h["note"]["left"] - h["head"]["left"] <= 14 and h["head"]["right"] - h["note"]["right"] <= 14   # the full width
    if run["width"] < 380:
        assert h["fig"] is None
    else:
        assert (h["fig"]["width"], h["fig"]["height"]) == (32, 32) and h["fig"]["right"] <= h["h1"]["left"]


def test_the_head_stays_at_the_top_of_a_long_chat(run):
    s = run["scrolled"]
    if run["width"] >= 1100:
        return
    assert run["scrollY"] > 300 and s["position"] == "sticky"
    assert abs(s["head"]["top"] - run["site"]) <= 1, (s["head"], run["site"])        # right under the site's own header
    assert s["headVar"] == f"{s['head']['height']}px"                   # the page's scroll padding follows the new height


def test_a_chip_is_a_pill_on_one_line_and_a_rounded_box_on_several(run):
    chips = {c["label"]: c for c in run["chips"]}
    assert set(LONG) <= set(chips) and "build" in chips
    assert {c["radius"] for c in chips.values()} == {"22px"}
    assert chips["build"]["lines"] == 1 and chips["build"]["height"] >= 44
    if run["width"] < 500:
        for name in LONG:
            assert chips[name]["lines"] >= 2 and chips[name]["height"] >= 68, chips[name]
            assert chips[name]["right"] <= run["width"] - 16, chips[name]
    assert run["typeLabel"] == "Or type the name, or its beginning"


def test_send_stays_one_word_beside_its_box(run):
    b = run["send"]
    assert b["text"] == "Send" and b["height"] == 44 and b["scroll"] <= 0 and b["width"] >= 60, b
    assert b["sameRow"] and b["input"] >= 150, b


def test_a_bubbles_figure_is_smaller_on_a_phone(run):
    f = run["face"]
    if run["width"] < 500:
        assert (f["width"], f["height"]) == (32, 32) and f["bubble"] >= f["chat"] - 24 - 32 - 6 - 1, f
        assert f["text"] == "16px"
    else:
        assert (f["width"], f["height"]) == (44, 44) and f["text"] == "17px"


def test_axe_and_no_sideways_scroll(run):
    assert set(run["axe"]) == {"workspace", "chosen", "check"}
    assert [(k, v) for k, v in run["axe"].items() if v] == []
    assert [(k, v) for k, v in run["overflow"].items() if v > 0] == []
