"""Round FD1 (20 December 2026): "Use it in Foundry" in /app, in Chromium (tests/fd1_foundry_browser.js, AP2's hosted
app with the in-memory Fabric). After a real Create and the read-back, and on the sample shop's dry run (marked as the
sample, no build request made), the chip "Use it in Foundry" is pressed with the keyboard. Checked at 1280 px light and
390 px light and dark: the card names the items as built, says preview and not tested, holds the steps, the
prerequisites and the Learn links (new tab, noopener); the focus lands on its heading and Tab reaches the copy buttons;
Enter copies exactly the instruction text shown; axe-core finds nothing; nothing scrolls sideways; 44 px targets; the
buttons under it are the ones before it, without itself."""
from __future__ import annotations

import json
import os
import subprocess

import pytest

pytest.importorskip("jwt")
pytest.importorskip("uvicorn")

import test_vl4c_studio_view as vl4c  # noqa: E402
from test_ap2_browser import TESTS, served  # noqa: E402,F401  (AP2's hosted app with the in-memory Fabric)

SHOTS = os.environ.get("FD1_SHOTS", "")
RUNS = [(w, s, x) for x in ("built", "sample") for (w, s) in ((1280, "light"), (390, "light"), (390, "dark"))]


@pytest.fixture(scope="module", params=RUNS, ids=[f"{x}-{w}-{s}" for w, s, x in RUNS])
def run(request, served):  # noqa: F811
    if not vl4c.AXE_JS.is_file():
        pytest.skip("the pinned axe-core is not installed")
    w, scheme, which = request.param
    served["fresh"]()
    r = subprocess.run(["node", str(TESTS / "fd1_foundry_browser.js"), served["origin"], str(w), "900" if w > 400 else "844",
                        scheme, str(vl4c.AXE_JS), which] + ([SHOTS] if SHOTS else []),
                       capture_output=True, text=True, timeout=600, cwd=TESTS.parent)
    assert r.returncode == 0, r.stderr[-4000:]
    out = json.loads(r.stdout)
    out["which"] = which
    return out


def test_browser_the_card_names_the_items_and_says_preview_and_not_tested(run):
    assert run["errors"] == []
    assert run["label"] == "Use it in Foundry"
    want = ["shop_agent", "shop_model"] if run["which"] == "sample" else ["demo_lh_agent", "demo_lh_model"]
    assert run["items"] == want
    assert "in preview" in run["card"] and "Not tested by Krusgraph yet" in run["card"]
    assert "Steps in Foundry" in run["card"] and "Before you start" in run["card"]
    assert "DataAgent.Execute.All" in run["card"] and "F2 or higher" in run["card"]
    assert run["steps"] >= 6
    assert all(h.startswith("https://learn.microsoft.com/") and t == "_blank" and "noopener" in r for h, t, r in run["links"])
    for name in want:
        assert name in run["ids"] and name in run["instruction"]


def test_browser_the_sample_is_marked_and_builds_nothing(run):
    if run["which"] == "sample":
        assert run["sample"] == 1 and "nothing was built" in run["card"]
        assert run["builds"] == 0 and "the id Fabric gives it" in run["ids"]
    else:
        assert run["sample"] == 0 and "Endpoint in Learn's pattern: https://api.fabric.microsoft.com/v1/mcp/" in run["ids"]


def test_browser_the_keyboard_reaches_the_heading_and_copies_the_instruction(run):
    assert run["focus"] == "H3:Use it in Foundry"
    assert run["tabbed"][0].startswith("BUTTON:Copy names and ids")
    assert run["tabbed"][1] == "PRE:Names and ids"
    assert run["tabbed"][2].startswith("BUTTON:Copy instruction text")
    assert run["copied"] == run["instruction"]
    assert run["copyStatus"] == "Copied the instruction text."


def test_browser_the_buttons_below_are_the_same_without_the_step_itself(run):
    assert "Use it in Foundry" in run["before"]
    assert run["after"] == [x for x in run["before"] if x != "Use it in Foundry"]


def test_browser_axe_scroll_and_targets(run):
    assert run["violations"] == [], run["violations"]
    assert run["overflow"] <= 0
    assert run["minHeight"] >= 44
