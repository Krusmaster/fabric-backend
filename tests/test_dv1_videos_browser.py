"""DV1: the docs page "Videos" and the pages with a tutorial or a Krusgraph for Fabric film, in Chromium
(tests/dv1_videos_browser.js) at 390 x 844 and 1280 x 800: no sideways scroll, nothing requested from another host,
no film or track fetched and nothing playing before a play, every player with controls, captions and a poster that
loads, every player reached with Tab, and the transcript opened from the keyboard. Skipped where Node and Playwright are
missing, as tests/test_browser.py is. axe-core covers the same pages through the sitemap (tests/test_a11y1_axe.py)."""
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

from tests.test_browser import CHROMIUM, _playwright_available

ROOT = Path(__file__).resolve().parents[1]
PAGES = ["/docs/get-started/videos", "/docs/get-started/connect", "/docs/answers/why-is-my-power-bi-total-doubled",
         "/docs/krusgraph-for-fabric/what-the-krusgraph-model-item-does"]
COUNT = {PAGES[0]: 9, PAGES[1]: 1, PAGES[2]: 1, PAGES[3]: 2}                  # APFILM1: the app film first on Videos
pytestmark = pytest.mark.skipif(not _playwright_available(), reason="node + playwright not available")


@pytest.fixture(scope="module")
def result():
    sock = socket.socket(); sock.bind(("127.0.0.1", 0)); port = sock.getsockname()[1]; sock.close()
    env = os.environ | {"PRODUCT_NAME": "Krusgraph", "MCP_PUBLIC_URL": "https://krusgraph.test/mcp", "CONTACT_EMAIL": "hello@krusgraph.test",
                        "ENTRA_CLIENT_ID": "00000000-0000-0000-0000-000000000000", "ENTRA_CLIENT_SECRET": "test-only",
                        "KRUSGRAPH_CLIENT_REGISTRATION": "1", "KRUSGRAPH_REGISTRATION_STORE": "memory",   # as at krusgraph.com
                        "KRUSGRAPH_REGISTRATION_KEY": "dHdlbnR5LXR3by1ieXRlcy1vZi10ZXN0LW9ubHkta2V5IQ=="}
    proc = subprocess.Popen([sys.executable, "-m", "fabric_backend.server", "--host", "127.0.0.1", "--port", str(port)], env=env,
                            cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{port}"
    try:
        for _ in range(120):
            try:
                urllib.request.urlopen(base + "/healthz", timeout=1); break
            except Exception:
                time.sleep(0.25)
        else:
            pytest.fail("server did not start")
        cmd = ["node", str(ROOT / "tests" / "dv1_videos_browser.js"), base, json.dumps(PAGES)] + ([CHROMIUM] if CHROMIUM else [])
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        assert out.returncode == 0, out.stderr[-2000:]
        yield json.loads(out.stdout.strip().splitlines()[-1])
    finally:
        proc.terminate(); proc.wait(timeout=10)


def test_no_errors(result):
    assert result["errors"] == []


@pytest.mark.parametrize("width", [390, 1280])
@pytest.mark.parametrize("path", PAGES)
def test_the_page_and_its_players(result, path, width):
    s = result["pages"][f"{path} {width}"]
    assert s["scrollWidth"] <= s["width"], (path, width)                   # no sideways scroll
    assert s["foreign"] == [], s["foreign"]                                 # nothing from another host
    assert s["media"] == [], s["media"]                                     # no film or track before a play
    assert len(s["players"]) == COUNT[path]
    for p in s["players"]:
        assert p["controls"] and not p["autoplay"] and p["paused"] and p["preload"] == "none" and p["track"] and p["poster"], p
        assert p["left"] >= 0 and p["right"] <= s["width"] and abs(p["ratio"] - 16 / 9) < 0.05, p
    assert all(s["postersLoaded"])
    assert s["keyboard"] == [p["id"] for p in s["players"]]                # Tab reaches each player, in order
    if path == PAGES[0]:
        assert s["transcriptOpen"] is True
