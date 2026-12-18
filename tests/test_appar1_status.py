"""Round APPAR1: the status in /app's header. By fixed rules in app.js, from the answers the page already has: Draft,
Stopped, Dry run ready, Created, Not created, Read back as the dry run, Differs from the dry run. It asks the server
nothing and needs no switch.

Without a browser: the page carries the status once, as text, starting at Draft; app.js names every phase and sets the
words with textContent only. In Chromium (tests/appar1_status_browser.js, AP2's served app with the synthetic SAP demo
and the in-memory Fabric): Draft at the start and after the Check, Dry run ready on the dry run, Read back as the dry
run (or Differs from the dry run, as verify_build's card counts) after Create, Stopped on an answer that fails, Draft again after Start over; no axe-core
violation in the header, nothing sideways at 390 px."""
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
APP_JS = ROOT / "fabric_backend" / "static" / "app.js"


def test_the_page_starts_at_draft_once_as_text():
    page = guided_app.page_html("Alex Example")
    assert page.count('id="app-phase"') == 1
    assert ('<span class="app-phase" id="app-phase" data-phase="draft"><span class="visually-hidden">Status: </span>'
            '<span class="app-phase-w">Draft</span></span>') in page


def test_app_js_names_each_phase_and_sets_text_only():
    js = APP_JS.read_text(encoding="utf-8")
    for words in ("'Draft'", "'Stopped'", "'Dry run ready'", "'Created'", "'Not created'", "'Read back as the dry run'",
                  "'Differs from the dry run'"):
        assert words in js
    start = js.index("function phase(p)")
    body = js[start:js.index("}", js.index("textContent", start))]
    assert "textContent = PHASES[p]" in body and "innerHTML" not in body
    for hook in ("phase('stopped')", "phase('dry_run')", "phase(made ? 'built' : 'not_built')",
                 "phase(c.differs ? 'differs' : 'read_back')", "phase(v.stopped ? 'stopped' : 'draft')"):
        assert hook in js


RUNS = [("1280", 1280, 900, "light"), ("390", 390, 844, "dark")]


@pytest.fixture(scope="module", params=RUNS, ids=[f"{r[0]}-{r[3]}" for r in RUNS])
def run(request, served):  # noqa: F811
    name, w, h, scheme = request.param
    served["fresh"]()
    shots = os.environ.get("APPAR1_SHOTS", "")
    prefix = str(Path(shots) / f"appar1-status-{name}-{scheme}") if shots else ""
    if shots:
        Path(shots).mkdir(parents=True, exist_ok=True)
    axe = str(AXE_JS) if AXE_JS.is_file() else ""
    r = subprocess.run(["node", str(TESTS / "appar1_status_browser.js"), served["origin"], str(w), str(h), scheme, axe, prefix],
                       capture_output=True, text=True, timeout=300, cwd=ROOT)
    assert r.returncode == 0, r.stderr[-4000:]
    return json.loads(r.stdout)


def test_browser_the_status_follows_the_path(run):
    assert run["errors"] == []
    got = {where: (p, words) for where, p, words in run["phases"]}
    assert got["start"][0] == "draft" and got["start"][1].endswith("Draft")
    assert got["check"][0] == "draft"
    assert got["dry run"][0] == "dry_run" and got["dry run"][1].endswith("Dry run ready")
    # AP2's in-memory Fabric reads one item back as differing (the verify card's tile): the status says so in words
    assert run["differs"] is not None
    if run["differs"]:
        assert got["read back"][0] == "differs" and got["read back"][1].endswith("Differs from the dry run")
    else:
        assert got["read back"][0] == "read_back" and got["read back"][1].endswith("Read back as the dry run")
    assert got["error"][0] == "stopped" and got["error"][1].endswith("Stopped")
    assert got["again"][0] == "draft"


def test_browser_the_header_has_no_axe_violation_and_nothing_scrolls_sideways(run):
    assert run["violations"] == []
    assert run["overflow"] <= 0
