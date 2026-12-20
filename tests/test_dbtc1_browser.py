"""Round DBTC1: "How do you build today?" in /app, clicked through in Chromium (tests/dbtc1_app_browser.js), at a desktop
width and at 390 px, light and dark, with KRUSGRAPH_BUILD_PATH on, and once with it off. The hosted app runs on
localhost as in tests/test_ap1_browser.py (a test Entra app, the synthetic SAP demo behind the doubles of
tests/wb15_fake.py).

Checked: with the switch on, the check's buttons end with "How do you build today?"; from the page's first focusable
element the keyboard reaches it with Tab and opens it with Enter; the focus lands on the first of the four ways; Tab and
Enter on "Spark notebooks" bring the Builder's answer naming silver_notebook_draft and the guide; nothing scrolls
sideways at 390 px; every button is at least 44 px high; no script error. With the switch off the check's buttons are
the ones AP1 and AP2 have, and the question is not there.

Screenshots: set DBTC1_SHOTS to a folder to keep them."""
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
from fabric_backend import build_path, guided_app  # noqa: E402

TESTS = Path(__file__).parent


def _browser_ready() -> bool:
    if not shutil.which("node"):
        return False
    r = subprocess.run(["node", "-e", "require('playwright').chromium.launch().then(b => b.close())"],
                       capture_output=True, cwd=TESTS.parent, timeout=60)
    return r.returncode == 0


@pytest.fixture(scope="module")
def served():
    if not _browser_ready():
        if os.environ.get("CI"):
            pytest.fail("DBTC1: Chromium did not start in CI")
        pytest.skip("Chromium (playwright) is not available here; CI runs this test")
    import uvicorn
    mp = pytest.MonkeyPatch()
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    app, auth, fake = s.entra_app(mp, (priv, priv.public_key()))
    s.data(mp)
    token = s.tok(priv)

    def redeem(url, data):                           # every sign-in of the browser runs gets the same test token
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
    try:
        yield {"origin": f"http://localhost:{port}", "token": token}
    finally:
        srv.should_exit = True
        t.join(timeout=10)
        mp.undo()
        guided_app.SESSIONS.clear()


RUNS = [("desktop", 1280, 900, "light", "1"), ("390", 390, 844, "light", "1"), ("390", 390, 844, "dark", "1"),
        ("off", 1280, 900, "light", "0")]


@pytest.fixture(scope="module", params=RUNS, ids=[f"{r[0]}-{r[3]}-{'on' if r[4] == '1' else 'off'}" for r in RUNS])
def run(request, served):
    name, w, h, scheme, on = request.param
    mp = pytest.MonkeyPatch()
    if on == "1":
        mp.setenv(build_path.ENV, "1")                 # read on every request by the server in this process
    else:
        mp.delenv(build_path.ENV, raising=False)
    shots = os.environ.get("DBTC1_SHOTS", "")
    shot = ""
    if shots:
        Path(shots).mkdir(parents=True, exist_ok=True)
        shot = str(Path(shots) / f"dbtc1-{name}-{scheme}-{on}.png")
    try:
        r = subprocess.run(["node", str(TESTS / "dbtc1_app_browser.js"), served["origin"], str(w), str(h), scheme, on, shot],
                           capture_output=True, text=True, timeout=240, cwd=TESTS.parent)
    finally:
        mp.undo()
    assert r.returncode == 0, r.stderr[-3000:]
    out = json.loads(r.stdout)
    out["on"] = on == "1"
    return out


def test_no_script_error_and_it_fits_a_phone(run):
    assert run["errors"] == []
    assert run["overflow"] <= 0
    assert run["chipMin"] >= 44


def test_the_question_is_there_only_when_switched_on(run):
    assert run["afterCheck"][0] == "Next: Decide"
    if run["on"]:
        assert run["afterCheck"][1] == build_path.QUESTION
    else:
        assert build_path.QUESTION not in run["afterCheck"]
        # APFEAT2: /app offers its review file after the check, between the start tool's Next and its own Check another
        assert run["afterCheck"] == ["Next: Decide", "Download the review file", "Check another schema", "Start over"]


def test_the_keyboard_reaches_the_question_and_a_way_from_the_first_focusable_element(run):
    if not run["on"]:
        assert "tabsToQuestion" not in run and "route" not in run       # switched off: the walk stopped at the check
        return
    assert run["firstFocus"]["isActive"]
    assert run["tabsToQuestion"] > 1                      # walked from the top of the page, not focused directly
    assert build_path.QUESTION in run["question"] and build_path.ONLY_ROUTES in run["question"]
    labels = [c.split(" ")[0] for c in run["choices"]]
    assert labels[:4] == ["SQL", "Spark", "Views", "Low-code"]
    assert run["focusAfterQuestion"].startswith("SQL and Git")      # the focus moves to the first way
    assert run["tabsToSpark"] == 1
    assert "silver_notebook_draft" in run["route"] and "gold_views_draft" in run["route"]
    assert build_path.GUIDE + "#pyspark-notebooks-on-a-lakehouse" in run["route"]
    assert "builder" in run["routeWho"]
    assert run["buttonsAfter"][:3] == ["Next: Decide", "Choose another way", "Back to the check"]
    assert run["focusAfterRoute"].startswith("Next: Decide")
