"""Round APSAMPLE1: "Try the sample" in /app, the page. Next to the workspaces at the first step, "Try the sample" walks
the start tool's synthetic shop through the step endpoint (tests/test_apsample1_lock.py: the lock and the server). A
pill beside the status says which data the chat is on, "Sample shop" or "Your Fabric", in the status pill's shape. On
the shop's dry run Create is shown as not available, with the words "This is the sample shop, not your Fabric. Nothing
is created."; "Use my own Fabric" goes back to the workspaces; a reload offers "Continue with the sample shop" and comes
back in the same mode.

Without a browser: the page carries the mode pill once, as text, at "Your Fabric"; app.js sets its words with
textContent only and never sends the shop to the build endpoint. In Chromium (tests/apsample1_app_browser.js, AP2's
served app): at 390 and 1280 px, light and dark, the path end to end, no request to /app/api/build on the sample, no
axe-core violation on the chat at the first step, the Check and the dry run, nothing sideways.

Screenshots: set APSAMPLE1_SHOTS to a folder to keep them."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

pytest.importorskip("jwt")
pytest.importorskip("uvicorn")

from fabric_backend import guided_app  # noqa: E402
from test_ap2_browser import served  # noqa: E402,F401  (served: AP2's hosted app, reused)

TESTS = Path(__file__).parent
ROOT = TESTS.parent
AXE_JS = TESTS / "fixtures" / "a11y1_axe" / "node_modules" / "axe-core" / "axe.min.js"
APP_JS = ROOT / "fabric_backend" / "static" / "app.js"
APP_CSS = ROOT / "fabric_backend" / "static" / "app.css"


def test_the_page_starts_on_your_fabric_once_as_text():
    page = guided_app.page_html("Alex Example")
    assert page.count('id="app-mode"') == 1
    assert ('<span class="app-mode" id="app-mode" data-mode="fabric"><span class="visually-hidden">Data: </span>'
            '<span class="app-mode-w">Your Fabric</span></span>') in page
    assert guided_app.SAMPLE_LINE in page                       # the lines the page draws, as data


def test_app_js_names_both_modes_sets_text_only_and_keeps_the_shop_off_the_build_endpoint():
    js = APP_JS.read_text(encoding="utf-8")
    assert "sample: 'Sample shop', fabric: 'Your Fabric'" in js
    start = js.index("function mode(m)")
    body = js[start:js.index("function here()", start)]
    assert "textContent = MODES[m]" in body and "innerHTML" not in body
    assert "if (a.step === 'dry_run' && !a.sample) { dryRun(); return; }" in js
    dry = js[js.index("function showSampleDry(v)"):js.index("var lastDry = null;")]
    assert "api(" not in dry and "askConfirm" not in dry and "disabled:" in dry


def test_the_mode_pill_has_the_status_pills_shape():
    css = APP_CSS.read_text(encoding="utf-8")
    assert ".app-phase, .app-mode {" in css
    assert '.app-mode[data-mode="sample"] { background: var(--mustard-soft); color: var(--mustard-ink)' in css


RUNS = [("1280", 1280, 900, "light"), ("1280", 1280, 900, "dark"), ("390", 390, 844, "light"), ("390", 390, 844, "dark")]


@pytest.fixture(scope="module", params=RUNS, ids=[f"{r[0]}-{r[3]}" for r in RUNS])
def run(request, served):  # noqa: F811
    name, w, h, scheme = request.param
    served["fresh"]()
    guided_app.LAST.clear()
    guided_app.SAMPLE.clear()
    shots = os.environ.get("APSAMPLE1_SHOTS", "")
    prefix = str(Path(shots) / f"APSAMPLE1-{name}-{scheme}") if shots else ""
    if shots:
        Path(shots).mkdir(parents=True, exist_ok=True)
    axe = str(AXE_JS) if AXE_JS.is_file() else ""
    r = subprocess.run(["node", str(TESTS / "apsample1_app_browser.js"), served["origin"], str(w), str(h), scheme, axe, prefix],
                       capture_output=True, text=True, timeout=300, cwd=ROOT)
    assert r.returncode == 0, r.stderr[-4000:]
    return json.loads(r.stdout)


def test_browser_try_the_sample_sits_next_to_the_workspaces(run):
    assert run["errors"] == []
    assert run["firstButtons"][-1] == "Try the sample" and "demo" in run["firstButtons"]
    assert run["legend"] == "Choose a workspace"                          # APPGAP3 (d6): the sample in a group of its own
    assert run["apartLegend"] == guided_app.SAMPLE_APART and run["apartButtons"] == ["Try the sample"]


def test_browser_the_mode_pill_follows_the_data_the_chat_is_on(run):
    got = {where: (m, words) for where, m, words in run["modes"]}
    assert got["start"] == ("fabric", "Your Fabric")
    for where in ("check", "decide", "dry run", "resumed"):
        assert got[where] == ("sample", "Sample shop"), where
    assert got["reload"] == ("fabric", "Your Fabric")         # the first step after a reload lists your own workspaces
    assert got["mine"] == ("fabric", "Your Fabric") and got["mine reload"] == ("fabric", "Your Fabric")


def test_browser_the_shop_is_walked_end_to_end_and_nothing_is_built(run):
    assert "7 tables, 6 links, 1 needs you." in run["checkText"]
    assert guided_app.SAMPLE_LINE in run["checkText"]
    assert "Check another schema" not in run["checkButtons"] and "Use my own Fabric" in run["checkButtons"]
    assert run["phase"] == "dry_run"
    for words in ("Dry run done on the shop. Nothing was created.", "shop_pipeline", "shop_model", "shop_agent",
                  "7 tables, 7 relationships.", guided_app.SAMPLE_LINE):
        assert words in run["dryText"], words
    assert run["createChip"]["disabled"] is True and run["createChip"]["title"] == guided_app.SAMPLE_LINE
    assert run["dryButtons"][:2] == ["Create", "Use my own Fabric"]
    assert run["builds"] == 0                                  # the build endpoint was never asked
    shop = [json.loads(x) for x in run["steps"] if x and '"sample"' in x]
    assert shop and all(x["sample"] is True and not set(x) & {"workspace", "source", "schema"} for x in shop)


def test_browser_a_reload_continues_on_the_shop_and_your_own_fabric_forgets_it(run):
    assert run["afterReload"][0] == "Continue with the sample shop" and run["resumePrimary"] is True
    assert "Dry run done on the shop" in run["resumedText"]
    assert "demo" in run["mineButtons"] and "Try the sample" in run["mineButtons"]
    assert not any(x.startswith("Continue with") for x in run["afterMineReload"])


def test_browser_no_axe_violation_and_nothing_scrolls_sideways(run):
    assert run["violations"] == []
    assert run["overflow"] <= 0
