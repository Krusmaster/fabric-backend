"""Round SWV1: /app's Clean up view in Chromium (tests/swv1_cleanup_browser.js), at 1280 px light with the mouse and at
390 px dark with the keyboard only, axe-core (the pinned copy) at every step. The hosted app (server.build_app in Entra
mode) runs on localhost with a test Entra app, the chat's own first step on the synthetic demo (tests/ap1_support.py),
and the view's Fabric and Power BI faked (tests/swv1_support.py: one notebook schedule the token may switch, one
model refresh it may not).

Walked: Read the workspace, Yes on both schedules, Dry run, a wrong typed word, "switch off", the receipt, Undo's dry
run, "switch on", Undone. Checked: no console error and no failed request apart from the one refused typed word's
answer (none: it answers 200 with the reason), no sideways scroll, no axe violation, every control at least 44 px high,
the dry run names the missing permission with its documented call, and only the announced PATCHes reached the fake:
one off, one back on."""
from __future__ import annotations

import json
import os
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
import swv1_support as f  # noqa: E402
from fabric_backend import guided_app, guided_cleanup as C, sweep_apply, sweep_readers, workload_api  # noqa: E402
from test_appol1_app_browser import AXE_JS, TESTS, _browser_ready  # noqa: E402

RUNS = [("1280-light-mouse", 1280, 900, "light", "0"), ("390-dark-keys", 390, 844, "dark", "1")]
SCOPES = {"Fabric": f.ALL["Fabric"], "Power BI": {"Dataset.Read.All"}}      # the model's refresh needs a permission


@pytest.fixture(scope="module")
def served():
    if not _browser_ready():
        if os.environ.get("CI"):
            pytest.fail("SWV1: Chromium did not start in CI")
        pytest.skip("Chromium (playwright) is not available here; CI runs this test")
    import uvicorn
    mp = pytest.MonkeyPatch()
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    mp.setenv(sweep_readers.FLAG, "1")
    mp.setenv(sweep_apply.FLAG, "1")
    app, _, fake = s.entra_app(mp, (priv, priv.public_key()))
    s.data(mp)
    token = s.tok(priv)
    mp.setattr(guided_app.App, "_entra_post", lambda self, data: (fake.codes.__setitem__(data.get("code"), token),
                                                                  fake.post(None, data))[1])
    box = {}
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
        box["backend"] = f.Backend(scopes=SCOPES)
        mp.setattr(C, "BACKEND", box["backend"])
        C.HELD.clear()
        return box["backend"]
    try:
        yield {"origin": f"http://localhost:{port}", "fresh": fresh}
    finally:
        srv.should_exit = True
        t.join(timeout=10)
        mp.undo()
        guided_app.SESSIONS.clear()
        C.HELD.clear()


@pytest.fixture(scope="module", params=RUNS, ids=[r[0] for r in RUNS])
def run(request, served):
    name, w, h, scheme, keys = request.param
    backend = served["fresh"]()
    shots = os.environ.get("SWV1_SHOTS", "")
    prefix = ""
    if shots:
        Path(shots).mkdir(parents=True, exist_ok=True)
        prefix = str(Path(shots) / f"swv1-{name}")
    r = subprocess.run(["node", str(TESTS / "swv1_cleanup_browser.js"), served["origin"], str(w), str(h), scheme, keys,
                        str(AXE_JS), prefix], capture_output=True, text=True, timeout=600, cwd=TESTS.parent)
    assert r.returncode == 0, r.stderr[-4000:]
    out = json.loads(r.stdout)
    assert not out.get("fatal"), out.get("fatal")
    out["service"] = backend.service
    return out


def test_the_view_is_walked_without_a_console_error_or_a_failed_request(run):
    assert [x["where"] for x in run["steps"]] == ["workspace", "findings", "dry-run", "receipt", "undo-dry-run", "undone"]
    assert run["errors"] == [] and run["failed"] == []


def test_the_findings_their_choices_and_the_dry_run_are_the_servers(run):
    t = run["texts"]
    assert t["cards"][:3] == ["1. Background load with no users", "2. Schedule that runs for nothing downstream",
                              "3. Semantic model refreshed with no use Krusgraph can see"]
    assert t["choices"] == ["Switch off its schedule (Daily, 02:00)?", "Switch off its scheduled refresh?"] and t["yes"] == 2
    assert "Nothing was written" in t["status"]
    assert "Missing permission: Your sign-in does not carry Dataset.ReadWrite.All" in t["dry"]
    assert "PATCH https://api.powerbi.com/v1.0/myorg/groups/" in t["dry"]                  # the documented call, opened
    assert "Type switch off to confirm" in t["dry"] and "Switch off 1 schedule(s)" in t["dry"]
    assert t["focusAfterDry"] == "Dry run: switching off"
    assert t["wrong"] == "Type switch off to confirm. Nothing was sent."


def test_only_the_announced_patches_were_sent_and_undo_put_it_back(run):
    svc = run["service"]
    writes = svc.writes()
    assert [(m, u, j["enabled"]) for m, u, j in writes] == [("patch", f.URL_NB, False), ("patch", f.URL_NB, True)]
    assert svc.store[f.URL_NB]["enabled"] is True and svc.store[f.URL_NB]["configuration"] == f.NB_CONFIG
    assert svc.store[f.URL_SM]["enabled"] is True                                      # never sent: no permission
    assert "Switched off: load_orders (Notebook)" in run["texts"]["receipt"] and "Read back: as expected." in run["texts"]["receipt"]
    assert "| switch_off |" in run["texts"]["receipt"] and "Switched on: load_orders (Notebook)" in run["texts"]["undone"]


def test_axe_no_sideways_scroll_and_44px_targets(run):
    assert [(x["where"], v) for x in run["steps"] for v in x["axe"]] == []
    assert [(x["where"], x["overflow"]) for x in run["steps"] if x["overflow"] > 0] == []
    assert [(x["where"], v) for x in run["steps"] for v in x["small"]] == []


# ------------------------------------------------------------------ the item's Clean up tab ---------------------------
# CleanupView.tsx bundled on its own (tests/swv1_item/bundle.js, esbuild from workload/Workload/node_modules, as
# tests/test_a11y1_axe.py's editor check does), served with POST /cleanup answered by guided_cleanup.act on the doubles.
# Skipped where workload/Workload/node_modules is not installed: CI's test job does not install it.
ITEM_DIR = TESTS / "swv1_item"
WORKLOAD_MODULES = TESTS.parent / "workload" / "Workload" / "node_modules"
ITEM_RUNS = [("item-1280", 1280, 900), ("item-390", 390, 844)]


@pytest.fixture(scope="module")
def item_served(tmp_path_factory):
    if not (WORKLOAD_MODULES / "esbuild").is_dir():
        pytest.skip("workload/Workload/node_modules is not installed (npm ci there); CI's test job does not install it")
    if not _browser_ready():
        if os.environ.get("CI"):
            pytest.fail("SWV1: Chromium did not start in CI")
        pytest.skip("Chromium (playwright) is not available here; CI runs this test")
    import uvicorn
    from starlette.applications import Starlette
    from starlette.responses import JSONResponse
    from starlette.routing import Mount, Route
    from starlette.staticfiles import StaticFiles
    out = tmp_path_factory.mktemp("swv1_item")
    r = subprocess.run(["node", str(ITEM_DIR / "bundle.js"), str(out)], capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr[-3000:]
    mp = pytest.MonkeyPatch()
    mp.setenv(sweep_readers.FLAG, "1")
    mp.setenv(sweep_apply.FLAG, "1")
    box = {}

    async def cleanup(request):                     # as workload_api's endpoint calls it, after the sign-in
        req = C.workload_request({"workspace": f.WS, "item_id": "1e1e1e1e-0000-0000-0000-000000000001",
                                  **json.loads(await request.body())})
        got = C.workload_run({**req, "sid": "wl-test", "actor": {"name": "Alpha Tester", "oid": "o"}})
        status = {"bad_request": 400, "stale": 409, "feature_disabled": 403, "not_found": 404}.get(got.get("kind"), 200) \
            if "error" in got else 200
        return JSONResponse(got, status_code=status)

    app = Starlette(routes=[Route("/cleanup", cleanup, methods=["POST"]), Mount("/", StaticFiles(directory=out, html=True))])
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    t = threading.Thread(target=srv.run, daemon=True)
    t.start()
    for _ in range(200):
        if srv.started:
            break
        time.sleep(0.05)

    def fresh():
        box["backend"] = f.Backend(scopes=SCOPES)
        mp.setattr(C, "BACKEND", box["backend"])
        C.HELD.clear()
        return box["backend"]
    try:
        yield {"origin": f"http://127.0.0.1:{port}", "fresh": fresh}
    finally:
        srv.should_exit = True
        t.join(timeout=10)
        mp.undo()
        C.HELD.clear()


@pytest.fixture(scope="module", params=ITEM_RUNS, ids=[r[0] for r in ITEM_RUNS])
def item_run(request, item_served):
    name, w, h = request.param
    backend = item_served["fresh"]()
    shots = os.environ.get("SWV1_SHOTS", "")
    prefix = str(Path(shots) / f"swv1-{name}") if shots else ""
    r = subprocess.run(["node", str(ITEM_DIR / "walk.js"), item_served["origin"], str(w), str(h), str(AXE_JS), prefix],
                       capture_output=True, text=True, timeout=600, cwd=TESTS.parent)
    assert r.returncode == 0, r.stderr[-4000:]
    out = json.loads(r.stdout)
    assert not out.get("fatal"), out.get("fatal")
    out["service"] = backend.service
    return out


def test_the_item_tab_is_walked_without_an_error(item_run):
    assert [x["where"] for x in item_run["steps"]] == ["open", "findings", "dry-run", "receipt", "undo-dry-run", "undone"]
    assert item_run["errors"] == [] and item_run["failed"] == []


def test_the_item_tab_names_the_workload_app_and_sends_only_the_announced(item_run):
    dry = item_run["texts"]["dry"]
    assert "Missing permission:" in dry and workload_api.WORKLOAD_APP_NAME in dry and "Reload the Fabric tab" in dry
    assert "PATCH https://api.powerbi.com/v1.0/myorg/groups/" in dry
    svc = item_run["service"]
    assert [(m, u, j["enabled"]) for m, u, j in svc.writes()] == [("patch", f.URL_NB, False), ("patch", f.URL_NB, True)]
    assert svc.store[f.URL_NB]["configuration"] == f.NB_CONFIG and svc.store[f.URL_SM]["enabled"] is True
    assert "Switched off: load_orders (Notebook)" in item_run["texts"]["receipt"]
    assert "Switched on: load_orders (Notebook)" in item_run["texts"]["undone"]


def test_the_item_tab_axe_no_sideways_scroll_and_44px_targets(item_run):
    assert [(x["where"], v) for x in item_run["steps"] for v in x["axe"]] == []
    assert [(x["where"], x["overflow"]) for x in item_run["steps"] if x["overflow"] > 0] == []
    assert [(x["where"], v) for x in item_run["steps"] for v in x["small"]] == []
