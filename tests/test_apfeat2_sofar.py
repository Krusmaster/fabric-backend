"""Round APFEAT2 (2) (18 December 2026): "Your choices so far" in /app. A folded list between the chat and its buttons
names the workspace, the source and the schema chosen, the decisions recorded (once Decide or a dry run said so) and
where the dry run builds, each with a Change button that goes back to that step by the start tool's own steps (step
workspace, source or schema with the names before it, as each choosing step's Change does; Decide; Change where to
build). It is drawn by app.js from the answers the page already has, asks the server nothing to draw it, and Change
only asks for a step, as a button does: nothing is written.

In Chromium (tests/apfeat2_sofar_browser.js, AP2's hosted app with the in-memory Fabric) at 1280 px light and 390 px
light and dark: hidden before the first choice, the rows after the dry run, each Change named "Change <what>" and
bringing back its step, axe-core with the list open, no sideways scroll, 44 px targets, nothing written to Fabric."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

pytest.importorskip("jwt")
pytest.importorskip("uvicorn")

import ap1_support as s  # noqa: E402
import test_vl4c_studio_view as vl4c  # noqa: E402
from test_ap2_browser import TESTS, served  # noqa: E402,F401  (AP2's hosted app with the in-memory Fabric)

JS = (Path(__file__).parents[1] / "fabric_backend" / "static" / "app.js").read_text(encoding="utf-8")
CSS = (Path(__file__).parents[1] / "fabric_backend" / "static" / "app.css").read_text(encoding="utf-8")
SHOTS = os.environ.get("APFEAT2_SHOTS", "")


def test_change_uses_the_start_tools_own_steps_and_never_writes():
    body = JS.split("function sofarRows() {", 1)[1].split("\n  }\n", 1)[0]
    assert "run({ step: 'workspace' })" in body
    assert "run({ workspace: c.workspace, step: 'source' })" in body
    assert "run({ workspace: c.workspace, source: c.source, step: 'schema' })" in body
    assert "step: 'decide' })" in body and ", places]" in body
    assert "api(" not in body and "fetch(" not in body and "askConfirm" not in body and "create(" not in body
    draw = JS.split("function sofarDraw() {", 1)[1].split("\n  }\n", 1)[0]
    assert "innerHTML" not in draw and "if (busy) return;" in draw
    assert ".kg-split > .app-chat > .app-sofar { flex: none }" in CSS
    assert "cls: 'app-sofar-c'" in draw                # not a chat chip: the chat's own buttons stay the only .app-chip


RUNS = [("1280-light", 1280, 900, "light"), ("390-light", 390, 844, "light"), ("390-dark", 390, 844, "dark")]


@pytest.fixture(scope="module", params=RUNS, ids=[r[0] for r in RUNS])
def run(request, served):  # noqa: F811
    if not vl4c.AXE_JS.is_file():
        pytest.skip("the pinned axe-core is not installed")
    name, w, h, scheme = request.param
    fabric = served["fresh"]()
    r = subprocess.run(["node", str(TESTS / "apfeat2_sofar_browser.js"), served["origin"], str(w), str(h), scheme,
                        str(vl4c.AXE_JS)] + ([SHOTS] if SHOTS else []), capture_output=True, text=True, timeout=600,
                       cwd=TESTS.parent)
    assert r.returncode == 0, r.stderr[-4000:]
    out = json.loads(r.stdout)
    out["fabric"], out["token"] = fabric, served["token"]
    return out


def test_browser_the_list_follows_the_path(run):
    assert run["errors"] == []
    assert run["before"] is False                                     # nothing chosen, nothing shown
    assert ["Workspace", "demo"] in run["early"]
    assert run["openBefore"] is False                                 # folded until opened
    assert run["summary"].startswith("Your choices so far")
    assert run["rows"] == [["Workspace", "demo"], ["Source", "demo_lh"], ["Schema", "dbo"], ["Decisions", "1 recorded"],
                           ["Builds in", "demo › demo_lh"]]


def test_browser_each_change_is_named_and_brings_back_its_step(run):
    assert run["names"] == ["Change the workspace", "Change the source", "Change the schema", "Change the decisions",
                            "Change where to build"]
    assert run["roleNames"] == [1, 1, 1, 1, 1]
    ch = run["changes"]
    assert ch["Change where to build"]["legend"] == "Choose the build workspace"
    assert run["decideCard"] >= 1 and ch["Change the decisions"]["legend"] == "What now?"
    assert ch["Change the schema"]["legend"] in ("Choose a schema", "Your answer")
    assert ch["Change the source"]["legend"] in ("Choose a source", "Your answer")
    # APSAMPLE1: where the sample is offered, the workspace question names it
    assert ch["Change the workspace"]["legend"] in ("Choose a workspace", "Choose a workspace, or try the sample")
    assert all(x["you"] == k for k, x in ch.items())                  # the person's own bubble says what they chose
    assert run["fabric"].writes == []


def test_browser_axe_scroll_and_targets(run):
    assert run["violations"] == [], run["violations"]
    assert run["overflow"] <= 0
    assert run["minHeight"] >= 44
    assert run["token"] not in run["html"] and s.TID not in run["html"]
