"""Round APFEAT1 (18 December 2026): on a phone (and up to the split width) /app's chat head, with the title, the status,
who is signed in and Sign out, stays in view while a long chat scrolls. From 1100 px with the split view (VL6) nothing
changes: the log scrolls in its own column.

Without a browser: the stylesheet makes the head sticky only below 1100 px, under the site's 80 px header on a phone,
and the chat clips instead of hiding its overflow there (a scroll container would stop the head); the page's scroll
padding is the head's height, which app.js measures.

In Chromium (tests/apfeat1_sticky_browser.js, with tests/test_vl6_split_agent.py's hosted app: the synthetic SAP demo,
the studio view, the split and the agent pane on), driven to the dry run: at 390 px dark, scrolled to the end of the
conversation, the head is right under the site's header, nothing covers it, and a button high up in the conversation,
focused from the end, lands below the head; at 1280 px light the split stands and the head is not sticky. Both: no
axe-core violation, no sideways scroll, targets at least 44 px."""
from __future__ import annotations

import json
import os
import re
import subprocess

import pytest

from test_vl6_split_agent import ROOT, TESTS, served, vl4c  # noqa: F401  (VL6's hosted app with every switch on)

APP_CSS = (ROOT / "fabric_backend" / "static" / "app.css").read_text(encoding="utf-8")
APP_JS = (ROOT / "fabric_backend" / "static" / "app.js").read_text(encoding="utf-8")
SHOTS = os.environ.get("APFEAT1_SHOTS", "")            # a folder for screenshots, when set


def _block(media: str) -> str:
    """The rules of APFEAT1's media block `media` (the first block of that query after APFEAT1's comment)."""
    rest = APP_CSS.split("/* APFEAT1:", 1)[1]
    return re.search(re.escape(media) + r" \{\n(.*?)\n\}", rest, re.S).group(1)


def test_the_head_is_sticky_only_below_the_split_width():
    below = _block("@media (max-width: 1099px)")
    assert ".app-chat > .app-head { position: sticky; top: 0; z-index: 3 }" in below
    assert ".app-chat:not(.app-note) { overflow: clip }" in below          # hidden would make the chat a scroll container
    assert "scroll-padding-top: var(--app-head-h, 0px)" in below
    phone = _block("@media (max-width: 760px)")
    assert ".app-chat > .app-head { top: 80px }" in phone                  # under the site's sticky header (site.css n148)
    assert "calc(80px + var(--app-head-h, 0px))" in phone
    assert "@media (max-width:760px){\n  .site-header{position:sticky;top:0" in (
        ROOT / "fabric_backend" / "static" / "site.css").read_text(encoding="utf-8")
    # outside the two blocks the head and the chat are as before
    head = APP_CSS.split("/* APFEAT1:", 1)[0]
    assert "sticky" not in head and "overflow: hidden;" in head


def test_app_js_only_measures_the_head():
    assert "setProperty('--app-head-h', head.offsetHeight + 'px')" in APP_JS
    assert APP_JS.count("--app-head-h") == 1


# ------------------------------------------------------------------ in Chromium ----------------------------------------

RUNS = [("390-dark", 390, 844, "dark"), ("1280-light", 1280, 900, "light")]


@pytest.fixture(scope="module", params=RUNS, ids=[r[0] for r in RUNS])
def run(request, served):  # noqa: F811
    name, w, h, scheme = request.param
    served["agents"].agents = [{"id": "bbbbbbbb-0000-4000-8000-000000000002", "name": "Alpha sales agent"}]
    r = subprocess.run(["node", str(TESTS / "apfeat1_sticky_browser.js"), served["origin"], str(w), str(h), scheme,
                        str(vl4c.AXE_JS)] + ([SHOTS] if SHOTS else []), capture_output=True, text=True, timeout=600, cwd=ROOT)
    assert r.returncode == 0, r.stderr[-4000:]
    out = json.loads(r.stdout)
    out["width"] = w
    return out


def test_browser_no_console_error_no_axe_violation_no_sideways_scroll(run):
    assert run["errors"] == []
    assert run["violations"] == [], run["violations"]
    assert run["overflow"] <= 0
    assert run["minTarget"] >= 44, run["minTarget"]


def test_browser_the_head_stays_under_the_site_header_on_a_phone(run):
    if run["width"] >= 1100:
        pytest.skip("the split view: see the next test")
    assert run["longer"] and run["scrolled"] > 400                      # a long chat, scrolled to its end
    assert run["position"] == "sticky" and run["headVar"] == f"{run['headHeight']}px"
    bar = run["studioBar"]                                              # APPGAP1 PR 3: the view's tabs stay too
    if bar is None:
        assert abs(run["head"]["top"] - run["siteHeader"]["bottom"]) <= 1, (run["head"], run["siteHeader"])
    else:                                                               # the tabs under the site's header, the head under them
        assert abs(bar["top"] - run["siteHeader"]["bottom"]) <= 1, (bar, run["siteHeader"])
        assert abs(run["head"]["top"] - bar["bottom"]) <= 1, (run["head"], bar)
    assert not run["headCovered"]
    assert run["signOut"]["top"] >= run["head"]["top"] and run["signOut"]["bottom"] <= run["head"]["bottom"]
    if run["phase"] is not None:                                        # the status pill (APPAR1) is in the head
        assert run["head"]["top"] <= run["phase"]["top"] and run["phase"]["bottom"] <= run["head"]["bottom"]
    f = run["focused"]
    assert f is not None and f["top"] >= f["headBottom"] - 1, f          # a focused button is not under the head


def test_browser_the_split_is_unchanged(run):
    if run["width"] < 1100:
        pytest.skip("below the split width: see the test before")
    assert run["split"] is True
    assert run["position"] == "static"
    assert run["logScrolls"] == "auto"
    assert run["head"]["top"] >= 0
