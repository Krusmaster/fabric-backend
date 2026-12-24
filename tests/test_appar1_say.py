"""Round APPAR1: a box under /app's buttons for a typed choice (fabric_backend/static/app_say.js). It matches the typed
text to the buttons shown, by fixed rules (the same label, else the one label that starts with it), and presses that
button; several or none: a line names the buttons and nothing is pressed. No model reads the text, the box sends
nothing itself, and a button that writes still opens its confirm dialog.

Without a browser: the page has the box once, hidden until the script shows it, and loads the script from this site;
the script sets text only. In Chromium (tests/appar1_say_browser.js, AP2's served app with the synthetic SAP demo and
the in-memory Fabric): one box at a time where a list of names has its own; the path typed from Next: Check to the dry
run, each typed choice shown as the button's label; the focus back in the box after an answer; an unknown text and an
ambiguous one press nothing; "create" opens the confirm dialog with the focus on its heading and writes nothing; axe-core
finds nothing in the box; targets at least 44 px; nothing sideways at 390 px."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

pytest.importorskip("jwt")
pytest.importorskip("uvicorn")

from fabric_backend import guided_app  # noqa: E402
from test_ap2_browser import _browser_ready, served  # noqa: E402,F401  (served: AP2's hosted app, reused)

TESTS = Path(__file__).parent
ROOT = TESTS.parent
AXE_JS = TESTS / "fixtures" / "a11y1_axe" / "node_modules" / "axe-core" / "axe.min.js"
SAY_JS = ROOT / "fabric_backend" / "static" / "app_say.js"


def test_the_page_has_the_box_once_hidden_and_the_script_from_this_site():
    page = guided_app.page_html("Alex Example")
    assert page.count('<form class="app-say" id="app-say" hidden>') == 1
    assert '<label for="app-say-t">Or type a choice</label>' in page and 'id="app-say-t"' in page
    assert page.count('<script src="/static/app_say.js?v=') == 1
    assert page.index("/static/app.js?v=") < page.index("/static/app_say.js?v=")


def test_the_script_sets_text_only_and_sends_nothing_itself():
    js = SAY_JS.read_text(encoding="utf-8")
    for bad in ("innerHTML", "insertAdjacentHTML", "eval(", "fetch(", "XMLHttpRequest", "localStorage"):
        assert bad not in js
    assert ".click()" in js and "textContent" in js


RUNS = [("1280", 1280, 900, "light"), ("390", 390, 844, "dark")]


@pytest.fixture(scope="module", params=RUNS, ids=[f"{r[0]}-{r[3]}" for r in RUNS])
def run(request, served):  # noqa: F811
    name, w, h, scheme = request.param
    served["fresh"]()
    shots = os.environ.get("APPAR1_SHOTS", "")
    prefix = str(Path(shots) / f"appar1-say-{name}-{scheme}") if shots else ""
    if shots:
        Path(shots).mkdir(parents=True, exist_ok=True)
    axe = str(AXE_JS) if AXE_JS.is_file() else ""
    r = subprocess.run(["node", str(TESTS / "appar1_say_browser.js"), served["origin"], str(w), str(h), scheme, axe, prefix],
                       capture_output=True, text=True, timeout=300, cwd=ROOT)
    assert r.returncode == 0, r.stderr[-4000:]
    return json.loads(r.stdout)


def test_browser_one_box_at_a_time(run):
    assert run["errors"] == []
    assert run["atWorkspace"] == {"sayHidden": True, "typeBox": True}


def test_browser_the_path_typed_shows_each_buttons_label(run):
    assert run["typed"] == [["next: CHECK", "Next: Check"], ["Next: Decide", "Next: Decide"],
                            ["accept with quarantine", "Accept with quarantine: " + run["typed"][2][1].split(": ", 1)[1]],
                            ["next: dry run", "Next: Dry run"]]
    assert run["focusAfter"] == "app-say-t"


def test_browser_an_unknown_or_ambiguous_text_presses_nothing(run):
    u = run["unknown"]
    assert u["pressed"] is False
    assert u["note"].startswith("No button here is called \u201cbuild me a dashboard\u201d. This path follows its buttons: ")
    assert "\u201cNext: Decide\u201d" in u["note"]
    s = run["several"]
    assert s["pressed"] is None and "Several buttons start with \u201calpha\u201d" in s["note"]
    assert s["exact"] == "Alpha two"


def test_browser_create_still_asks_first_and_writes_nothing(run):
    assert run["dialog"].startswith("Create these") and run["dialog"].endswith("in Fabric?")
    assert run["focusInDialog"] == "app-confirm-h"
    assert run["writes"] == []


def test_browser_accessible_and_fits(run):
    assert run["violations"] == []
    assert run["minTarget"] >= 44
    assert run["overflow"] <= 0
