"""Round DEMOBTN1 (16 December 2026): the site's floating "Try a demo" button never covers something to read or press
at a phone's width.

On /check at 390 px it sat over the heading under the guided panel ("Enough to start · 4 things"). Under 720 px the
button is now the mascot alone (its words stay its accessible name) and steps aside, as n154 made it do over /check's
drop area, while it would cover a heading, a line of text, a picture or a control (site.js, site.css). Stepped aside it
is transparent and lets taps through, but stays in the tab order; with the keyboard's focus it shows.

In Chromium (tests/demobtn1_launch_browser.js) at 390 and 360 px, light and dark, /check (after the sample's guided
demo has run), /, /sources and /docs are scrolled from top to bottom: wherever the button can be seen, its box meets no
heading, control, picture or line of text, and at the end of each page it is there. At 1280 px it keeps its words.
"""
from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

from fabric_backend import pages

TESTS = Path(__file__).parent
ROOT = TESTS.parent
SHOTS = os.environ.get("DEMOBTN1_SHOTS", "")


def test_the_style_steps_aside_without_leaving_the_tab_order():
    css = (pages.STATIC_DIR / "site.css").read_text(encoding="utf-8")
    assert ".kgc-launch.kgc-aside{opacity:0;pointer-events:none}" in css
    assert ".kgc-launch.kgc-aside:focus-visible{opacity:1;pointer-events:auto}" in css
    assert not re.search(r"\.kgc-aside\{[^}]*visibility:hidden", css)            # hidden would drop it from the tab order
    narrow = re.search(r"@media \(max-width:719px\)\{\s*html:not\(\[data-mascots=off\]\) \.kgc-launch\{([^}]*)\}", css)
    assert narrow and "font-size:0" in narrow.group(1), "under 720 px the button is the mascot alone"
    assert "@media (prefers-reduced-motion:reduce){.kgc-launch,.kgc-launch:hover{transition:none;transform:none}}" in css
    js = (pages.STATIC_DIR / "site.js").read_text(encoding="utf-8")
    assert "matchMedia('(max-width: 719px)')" in js and "document.activeElement !== kgc" in js
    # the words stay in the button: its accessible name
    assert ">Try a demo</button>" in pages.chat_launch_html()


# ------------------------------------------------------------------ in Chromium ----------------------------------------

def _browser_ready() -> bool:
    import shutil
    if not shutil.which("node"):
        return False
    r = subprocess.run(["node", "-e", "require('playwright').chromium.launch().then(b => b.close())"],
                       capture_output=True, cwd=ROOT, timeout=60)
    return r.returncode == 0


@pytest.fixture(scope="module")
def site():
    if not _browser_ready():
        if os.environ.get("CI"):
            pytest.fail("DEMOBTN1: Chromium did not start in CI")
        pytest.skip("Chromium (playwright) is not available here; CI runs this test")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = os.environ | {"PRODUCT_NAME": "Krusgraph", "MCP_PUBLIC_URL": "https://krusgraph.test/mcp", "CONTACT_EMAIL": "hello@krusgraph.test",
                        "ENTRA_CLIENT_ID": "00000000-0000-0000-0000-000000000000", "ENTRA_CLIENT_SECRET": "test-only",
                        "COMPANY_ORGNR": "123456-7890", "KRUSGRAPH_PREVIEW": "1", "KRUSGRAPH_CHECK_CHIPS": "1"}
    proc = subprocess.Popen([sys.executable, "-m", "fabric_backend.server", "--host", "127.0.0.1", "--port", str(port)], env=env,
                            cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{port}"
    try:
        for _ in range(120):
            try:
                urllib.request.urlopen(base + "/healthz", timeout=1)
                break
            except Exception:
                time.sleep(0.25)
        else:
            pytest.fail("server did not start")
        yield base
    finally:
        proc.terminate()
        proc.wait(timeout=10)


RUNS = [(390, 844, "light"), (390, 844, "dark"), (360, 780, "light"), (1280, 900, "light")]


@pytest.fixture(scope="module", params=RUNS, ids=[f"{r[0]}-{r[2]}" for r in RUNS])
def run(request, site):
    w, h, scheme = request.param
    exe = os.environ.get("PLAYWRIGHT_CHROMIUM") or ("/opt/pw-browsers/chromium" if Path("/opt/pw-browsers/chromium").exists() else "")
    r = subprocess.run(["node", str(TESTS / "demobtn1_launch_browser.js"), site, str(w), str(h), scheme, SHOTS, "after"],
                       capture_output=True, text=True, timeout=900, cwd=ROOT, env=os.environ | {"PLAYWRIGHT_CHROMIUM": exe})
    assert r.returncode == 0, r.stderr[-3000:]
    out = json.loads(r.stdout)
    out["width"] = w
    return out


def test_the_button_covers_nothing_to_read_or_press_at_a_phones_width(run):
    assert run["errors"] == [], run["errors"]
    if run["width"] >= 720:
        pytest.skip("wider than 720 px the page has room beside its column; n154's rule applies (test_n154_replay_and_widget)")
    for path, r in run["pages"].items():
        assert r["steps"] > 5, (path, r)
        assert r["off"] == [], (path, "the page was not where the step scrolled it", r["off"][:5])   # WEBT1
        assert r["hits"] == [], (path, r["hits"][:5])
        assert r["shownAtEnd"], (path, "the button is there at the end of the page")


def test_the_button_is_the_mascot_alone_on_a_phone_and_keeps_its_name(run):
    for path, r in run["pages"].items():
        b = r["button"]
        assert b["name"] == "Try a demo" and b["fig"] == "block", (path, b)
        if run["width"] < 720:
            assert not b["words"] and b["w"] <= 64 and b["h"] <= 64, (path, b)
        else:
            assert b["words"] and b["w"] > 120, (path, b)


def test_with_the_focus_the_button_shows_wherever_the_page_is(run):
    f = run["focused"]
    assert f == {"active": True, "opacity": 1, "events": "auto", "visibility": "visible"}, f
