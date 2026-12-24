"""Round APFEAT2 (3) (18 December 2026): "Copy definition" in /app's dry run. Each item's "Show definition" opens with a
Copy definition button (named "Copy definition of <item>") above the text; it puts the text shown on the clipboard and a
status line beside it (role status) says "Copied the definition of <item>."; the button says "Copied" for a moment. A
browser that does not allow copying gets the text selected and focused, and the line says so. Text is set with
textContent only; nothing is sent anywhere.

In Chromium (tests/apfeat2_copy_browser.js, AP2's hosted app with the in-memory Fabric) at 1280 px light and 390 px
light and dark: the clipboard holds exactly the definition shown, the status line, the refusal path, axe-core, no
sideways scroll, a 44 px target."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

pytest.importorskip("jwt")
pytest.importorskip("uvicorn")

import test_vl4c_studio_view as vl4c  # noqa: E402
from test_ap2_browser import NAMES, TESTS, served  # noqa: E402,F401  (AP2's hosted app with the in-memory Fabric)

JS = (Path(__file__).parents[1] / "fabric_backend" / "static" / "app.js").read_text(encoding="utf-8")
SHOTS = os.environ.get("APFEAT2_SHOTS", "")


def test_the_button_copies_the_text_shown_and_says_so_with_text_only():
    body = JS.split("function copyButton(", 1)[1].split("\n  }\n\n", 1)[0]
    assert "navigator.clipboard.writeText(text)" in body and "role: 'status'" in body
    assert "innerHTML" not in body and "fetch(" not in body
    assert "copyButton(x.definition, pre, 'Copy definition', 'of ' + x.name, 'the definition of ' + x.name)" in JS


RUNS = [("1280-light", 1280, 900, "light"), ("390-light", 390, 844, "light"), ("390-dark", 390, 844, "dark")]


@pytest.fixture(scope="module", params=RUNS, ids=[r[0] for r in RUNS])
def run(request, served):  # noqa: F811
    if not vl4c.AXE_JS.is_file():
        pytest.skip("the pinned axe-core is not installed")
    name, w, h, scheme = request.param
    served["fresh"]()
    r = subprocess.run(["node", str(TESTS / "apfeat2_copy_browser.js"), served["origin"], str(w), str(h), scheme,
                        str(vl4c.AXE_JS)] + ([SHOTS] if SHOTS else []), capture_output=True, text=True, timeout=600,
                       cwd=TESTS.parent)
    assert r.returncode == 0, r.stderr[-4000:]
    return json.loads(r.stdout)


def test_browser_each_definition_has_a_named_copy_button(run):
    assert run["errors"] == []
    assert run["names"] == [f"Copy definition of {n}" for n in NAMES]
    assert run["byRole"] == 1


def test_browser_the_clipboard_holds_the_definition_shown(run):
    assert run["copied"] == run["shown"] and "definition/" in run["copied"]
    assert run["status"] == "Copied the definition of demo_lh_model." and run["statusRole"] == "status"
    assert run["word"] == "Copied" and run["wordLater"] == "Copy definition of demo_lh_model"


def test_browser_a_refused_copy_selects_the_text_and_says_so(run):
    assert run["refused"].startswith("This browser did not allow copying")
    assert run["selectedOk"] is True


def test_browser_axe_scroll_and_targets(run):
    assert run["violations"] == [], run["violations"]
    assert run["overflow"] <= 0
    assert run["minHeight"] >= 44
