"""CL1 (7 December 2026): the browser tests wait for a ready page, not for a quiet network.

goto(url, waitUntil="networkidle") timed out after 30 s on the home page in CI under `pytest -n auto` (n217/n224, g1,
connect_menu, n177, n161 and test_browser, 21 November to 1 December 2026) while the page was drawn: when the film
under the headline does not arrive at once, Chromium suspends its request half way and Playwright counts it as in
flight, and six seconds later site.js fetches /check's engine ahead. tests/page_ready.js waits for the load event, the
fonts and html[data-ready], which site.js sets when its start-up work is done. The second test drives a real browser
on a line throttled to 1 Mbit/s, where networkidle does not come within 30 s.
"""
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TESTS = ROOT / "tests"
SITE_JS = (ROOT / "fabric_backend" / "static" / "site.js").read_text(encoding="utf-8")
CHAT_JS = (ROOT / "fabric_backend" / "static" / "chat-demo.js").read_text(encoding="utf-8")
CHROMIUM = os.environ.get("PLAYWRIGHT_CHROMIUM") or ""


def test_no_browser_script_waits_for_a_quiet_network():
    # fx1_home_idle_browser.js measures when the home page goes quiet on a slow line: that is what its test is for
    wait = re.compile(r"waitUntil: *'networkidle'")
    waits = {p.name for p in [*TESTS.glob("*.js"), *TESTS.glob("test_*.py")] if wait.search(p.read_text(encoding="utf-8"))}
    assert waits == {"fx1_home_idle_browser.js"}, waits
    ready = (TESTS / "page_ready.js").read_text(encoding="utf-8")
    assert "waitUntil: 'load'" in ready and "document.fonts.ready" in ready and "dataset.ready === '1'" in ready


def test_site_js_says_when_its_start_up_is_done():
    assert "document.documentElement.dataset.ready = '1'" in SITE_JS
    load_plan = SITE_JS.split("function loadPlan(cb) {", 1)[1].split("\n  }\n", 1)[0]
    assert "starting++" in load_plan and ".then(started)" in load_plan       # drawn or failed: either way it is done
    assert SITE_JS.rstrip().endswith("started();\n})();")                    # the last thing the script does
    assert "window.KrusgraphChat.restore(kgc, started); else started();" in SITE_JS
    restore = CHAT_JS.split("restore: function (button, done) {", 1)[1].split("\n    }", 1)[0]
    assert restore.count("if (done) done();") == 2                           # back, or not coming back


def _playwright() -> bool:
    return bool(shutil.which("node")) and subprocess.run(["node", "-e", "require('playwright')"], capture_output=True,
                                                         cwd=ROOT).returncode == 0


SLOW_LINE_JS = r"""
const { chromium } = require('playwright');
const { open } = require('./tests/page_ready');
const [base, executablePath] = process.argv.slice(1);
(async () => {
  const browser = await chromium.launch(executablePath ? { executablePath } : {});
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 720 } });
  const page = await ctx.newPage();
  const cdp = await ctx.newCDPSession(page);
  await cdp.send('Network.enable');
  const bps = 1024 * 1024 / 8;                                   // 1 Mbit/s
  await cdp.send('Network.emulateNetworkConditions', { offline: false, latency: 20, downloadThroughput: bps, uploadThroughput: bps });
  const t0 = Date.now();
  await open(page, base + '/');
  const out = { ready_s: (Date.now() - t0) / 1000 };
  out.drawn = await page.evaluate(() => ({ home: !!document.querySelector('[data-page="home"]'), ready: document.documentElement.dataset.ready,
                                           film: !!document.querySelector('#film video') }));
  await browser.close();
  console.log(JSON.stringify(out));
})().catch(e => { console.error(e); process.exit(1); });
"""


@pytest.mark.skipif(not _playwright(), reason="node + playwright not available")
def test_the_home_page_is_ready_on_a_slow_line_where_the_network_never_goes_quiet():
    sock = socket.socket(); sock.bind(("127.0.0.1", 0)); port = sock.getsockname()[1]; sock.close()
    env = os.environ | {"PRODUCT_NAME": "Krusgraph", "MCP_PUBLIC_URL": "https://krusgraph.test/mcp", "CONTACT_EMAIL": "hello@krusgraph.test",
                        "ENTRA_CLIENT_ID": "00000000-0000-0000-0000-000000000000", "ENTRA_CLIENT_SECRET": "test-only"}
    proc = subprocess.Popen([sys.executable, "-m", "fabric_backend.server", "--host", "127.0.0.1", "--port", str(port)], env=env,
                            cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{port}"
    try:
        for _ in range(80):
            try:
                urllib.request.urlopen(base + "/healthz", timeout=1); break
            except Exception:
                time.sleep(0.25)
        else:
            pytest.fail("server did not start")
        out = subprocess.run(["node", "-e", SLOW_LINE_JS, base] + ([CHROMIUM] if CHROMIUM else []), capture_output=True,
                             text=True, timeout=120, cwd=ROOT)
        assert out.returncode == 0, out.stderr[-2000:]
        r = json.loads(out.stdout.strip().splitlines()[-1])
        assert r["drawn"] == {"home": True, "ready": "1", "film": True}, r
        assert r["ready_s"] < 30, r                                     # Playwright's own limit; networkidle missed it here
    finally:
        proc.terminate(); proc.wait(timeout=10)
