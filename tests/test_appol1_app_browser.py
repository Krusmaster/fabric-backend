"""Round APPOL1: the whole happy path of /app in Chromium (tests/appol1_app_browser.js), audited at every step, at
1280 px and at 390 px (device scale 2), light and dark, with the mouse and with the keyboard only, and with
prefers-reduced-motion. The hosted app (server.build_app in Entra mode) runs on localhost with a test Entra app, the
synthetic SAP demo behind the doubles of tests/wb15_fake.py and an in-memory Fabric (tests/ap2_support.py), exactly as
tests/test_ap2_browser.py runs it.

Walked: workspace, Check (map and rules opened), Decide, Accept with quarantine, Dry run, Change where to build, the
build lakehouse (definitions opened), Create -> Cancel, Create -> Yes, verify_build (item by item opened).

Checked at every step: no console error and no failed request; nothing scrolls sideways; axe-core finds no WCAG 2.1
A/AA violation (before APPOL1: the log's list items under role="log", and the map's sideways-scrolling tables that a
keyboard could not reach); every control in the chat and the confirm dialog is at least 44 px high (before APPOL1:
Sign out 37 px, the "Show definition" and other summaries 32 px, the "Open ... in Fabric" links 35 px); with the
keyboard only, every step is reached with Tab and Enter and the focused control draws the site's focus outline.

Screenshots: set APPOL1_SHOTS to a folder to keep them (one per step and run)."""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path

import pytest

pytest.importorskip("jwt")
pytest.importorskip("uvicorn")
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402

import ap1_support as s  # noqa: E402
import ap2_support as s2  # noqa: E402
from fabric_backend import flow_state, guided_app, guided_build, operations  # noqa: E402

TESTS = Path(__file__).parent
AXE_JS = TESTS / "fixtures" / "a11y1_axe" / "node_modules" / "axe-core" / "axe.min.js"
STEPS = ["workspace", "chosen", "check", "decide", "decided", "dry-run", "dry-run-build", "confirm", "cancelled", "verified"]


def _browser_ready() -> bool:
    if not shutil.which("node") or not AXE_JS.exists():
        return False
    r = subprocess.run(["node", "-e", "require('playwright').chromium.launch().then(b => b.close())"],
                       capture_output=True, cwd=TESTS.parent, timeout=60)
    return r.returncode == 0


@pytest.fixture(scope="module")
def served():
    if not _browser_ready():
        if os.environ.get("CI"):
            pytest.fail("APPOL1: Chromium did not start in CI")
        pytest.skip("Chromium (playwright) is not available here; CI runs this test")
    import uvicorn
    mp = pytest.MonkeyPatch()
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    app, auth, fake = s.entra_app(mp, (priv, priv.public_key()))
    box = {"fabric": s2.data(mp)}
    token = s.tok(priv)

    def redeem(url, data):
        fake.codes[data.get("code")] = token
        return s.FakeEntra.post(fake, url, data)
    mp.setattr(guided_app.App, "_entra_post", lambda self, data: redeem(None, data))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", lifespan="on"))
    t = threading.Thread(target=srv.run, daemon=True)
    t.start()
    for _ in range(200):
        if srv.started:
            break
        time.sleep(0.05)

    def fresh():
        """Each run starts from an empty build workspace and an undecided path."""
        import requests
        box["fabric"] = s2.Workspaces(box["fabric"].lakehouse_get)
        for verb in ("get", "post", "patch", "put", "delete"):
            mp.setattr(requests, verb, getattr(box["fabric"], verb))
        flow_state.clear()
        guided_build.BUILDS.clear()
        return box["fabric"]
    try:
        yield {"origin": f"http://localhost:{port}", "fresh": fresh}
    finally:
        srv.should_exit = True
        t.join(timeout=10)
        mp.undo()
        guided_app.SESSIONS.clear()
        operations.use_store(None)


# (name, width, height, scheme, reduced motion, keyboard only)
RUNS = [("1280-light-mouse", 1280, 900, "light", "0", "0"), ("390-dark-keys", 390, 844, "dark", "1", "1"),
        ("390-light-mouse", 390, 844, "light", "0", "0"), ("1280-dark-keys", 1280, 900, "dark", "1", "1")]


@pytest.fixture(scope="module", params=RUNS, ids=[r[0] for r in RUNS])
def run(request, served):
    name, w, h, scheme, reduce, keys = request.param
    served["fresh"]()
    shots = os.environ.get("APPOL1_SHOTS", "")
    prefix = ""
    if shots:
        Path(shots).mkdir(parents=True, exist_ok=True)
        prefix = str(Path(shots) / f"appol1-{name}")
    r = subprocess.run(["node", str(TESTS / "appol1_app_browser.js"), served["origin"], str(w), str(h), scheme, reduce, keys,
                        str(AXE_JS), prefix], capture_output=True, text=True, timeout=600, cwd=TESTS.parent)
    assert r.returncode == 0, r.stderr[-4000:]
    out = json.loads(r.stdout)
    # APTEST1: a walk that broke off says where, in every test that uses it (under xdist each worker walks on its own)
    assert not out.get("fatal"), out.get("fatal")
    out["keys"] = keys == "1"
    return out


def test_the_whole_path_is_walked_without_a_console_error_or_a_failed_request(run):
    assert not run.get("fatal"), run.get("fatal")
    assert [x["where"] for x in run["steps"]] == STEPS
    assert run["errors"] == [] and run["failed"] == []
    assert "Checked by rules, not by AI" in run["log"]
    assert "Start over" in run["buttons"]


def test_nothing_scrolls_sideways_at_any_step(run):
    assert [(x["where"], x["overflow"]) for x in run["steps"] if x["overflow"] > 0] == []


def test_axe_finds_no_wcag_violation_at_any_step(run):
    assert [(x["where"], v) for x in run["steps"] for v in x["axe"]] == []


def test_every_control_in_the_chat_is_at_least_44px_high(run):
    assert [(x["where"], v) for x in run["steps"] for v in x["small"]] == []


def test_with_the_keyboard_every_step_is_reached_and_the_focus_is_drawn(run):
    if not run["keys"]:
        pytest.skip("this run uses the mouse")
    assert len(run["tabs"]) >= 12                                   # every press above went through the keyboard
    focused = [x["focus"] for x in run["steps"] if x["focus"] and x["focus"]["tag"] == "BUTTON"]
    assert focused, run["steps"]
    assert all(not f["outline"].startswith("none") and not f["outline"].endswith(" 0px") for f in focused), focused
