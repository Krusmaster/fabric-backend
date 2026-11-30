"""FX2: the browser tests wait for a page to be ready, not for a quiet network, and each runs against its own server.

On 29 November 2026 three browser tests timed out in CI after 30 s on goto(..., waitUntil="networkidle") and passed on a
rerun (tests/test_n217_replay_flow.py on PR #238's head, tests/test_g1_legal_site.py under -n 4) or measured a card
before it had caught up (tests/test_wb13_chat_cards.py). Now tests/page_ready.js waits for the load event, the fonts
and html[data-ready] (site.js), tests/wb13_card_browser.js waits for the card's own messages, and
tests/server_support.py starts a server only on a port that server holds.
"""
import os
import re
import urllib.request

from tests import server_support
from tests.server_support import ROOT, start_server

TESTS = ROOT / "tests"
SITE_JS = (ROOT / "fabric_backend" / "static" / "site.js").read_text(encoding="utf-8")


def test_no_browser_script_waits_for_a_quiet_network():
    # fx1_home_idle_browser.js measures when the home page goes quiet on a slow line: that is what it tests
    waits = {p.name for p in TESTS.glob("*.js") if re.search(r"waitUntil: *'networkidle'", p.read_text(encoding="utf-8"))}
    waits |= {p.name for p in TESTS.glob("test_*.py") if re.search(r"waitUntil: *'networkidle'", p.read_text(encoding="utf-8"))}
    assert waits - {"page_ready.js"} == {"fx1_home_idle_browser.js"}, waits      # page_ready.js quotes the old wait
    ready = (TESTS / "page_ready.js").read_text(encoding="utf-8")
    assert "'domcontentloaded'" in ready and "'load'" in ready and "document.fonts.ready" in ready and "dataset.ready" in ready
    assert "waitForTimeout" not in (TESTS / "wb13_card_browser.js").read_text(encoding="utf-8")


def test_site_js_says_when_its_start_up_is_done():
    assert "document.documentElement.dataset.ready = '1'" in SITE_JS
    load_plan = SITE_JS.split("function loadPlan(cb) {", 1)[1].split("\n  }\n", 1)[0]
    assert "starting++" in load_plan and ".then(started)" in load_plan      # drawn or failed: either way it is done
    assert SITE_JS.rstrip().endswith("started();\n})();")                   # the last thing the script does


def test_a_server_that_loses_its_port_is_started_again_on_another(monkeypatch):
    env = os.environ | {"PRODUCT_NAME": "Krusgraph"}
    first, base = start_server(env)
    try:
        taken = int(base.rsplit(":", 1)[1])
        ports = iter([taken])                       # another worker's server holds the first port offered
        real = server_support._free_port
        monkeypatch.setattr(server_support, "_free_port", lambda: next(ports, None) or real())
        second, base2 = start_server(env)
        try:
            assert base2 != base and second.poll() is None
            assert urllib.request.urlopen(base2 + "/healthz", timeout=10).status == 200
        finally:
            second.terminate(); second.wait(timeout=10)
    finally:
        first.terminate(); first.wait(timeout=10)
