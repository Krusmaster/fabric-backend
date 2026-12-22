"""MB2 (the founder, 7 December 2026, "kör mobilrundan"): on a phone every diagram keeps the desktop's format, stacked top to
bottom, and nothing scrolls sideways. In a real browser (tests/mb2_mobile_browser.js) at 390 x 844, every public page
(discovery.PUBLIC_PAGES, the docs pages, /pilot/fabric): the page does not scroll sideways, no element runs past the
screen's edge, and no diagram box (a sketch, a relationship map, an architecture frame) scrolls sideways inside itself.
On /demo the relationship map is drawn tall with every label at 13 px or more. Tables and code blocks keep their own
sideways scroll inside their box; they are not diagrams. Skipped where Node and Playwright are missing, as
tests/test_browser.py is."""
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

from fabric_backend.discovery import PUBLIC_PAGES
from fabric_backend.pages import docs_pages
from tests.test_browser import CHROMIUM, _playwright_available

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(not _playwright_available(), reason="node + playwright not available")


def _paths() -> list[str]:
    paths = list(PUBLIC_PAGES)
    paths += [d["path"] for d in docs_pages() if d["path"] not in paths]
    return paths + ["/pilot/fabric"]


@pytest.fixture(scope="module")
def phone():
    sock = socket.socket(); sock.bind(("127.0.0.1", 0)); port = sock.getsockname()[1]; sock.close()
    env = os.environ | {"PRODUCT_NAME": "Krusgraph", "MCP_PUBLIC_URL": "https://krusgraph.test/mcp", "CONTACT_EMAIL": "hello@krusgraph.test",
                        "ENTRA_CLIENT_ID": "00000000-0000-0000-0000-000000000000", "ENTRA_CLIENT_SECRET": "test-only",
                        "COMPANY_ORGNR": "123456-7890", "KRUSGRAPH_PREVIEW": "1"}
    proc = subprocess.Popen([sys.executable, "-m", "fabric_backend.server", "--host", "127.0.0.1", "--port", str(port)], env=env,
                            cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{port}"
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen(base + "/healthz", timeout=1); break
            except Exception:
                time.sleep(0.25)
        else:
            pytest.fail("server did not start")
        cmd = ["node", str(ROOT / "tests" / "mb2_mobile_browser.js"), base, json.dumps(_paths())] + ([CHROMIUM] if CHROMIUM else [])
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=1200, cwd=ROOT)
        assert out.returncode == 0, out.stderr[-2000:]
        yield json.loads(out.stdout.strip().splitlines()[-1])
    finally:
        proc.terminate(); proc.wait(timeout=10)


def test_every_public_page_was_measured(phone):
    assert phone["errors"] == []
    assert sorted(phone["pages"]) == sorted(_paths())


def test_no_public_page_scrolls_sideways_or_cuts_anything_off_at_390(phone):
    bad = {p: m for p, m in phone["pages"].items() if m["scrollWidth"] > m["width"] or m["cut"]}
    assert not bad, bad


def test_no_diagram_scrolls_sideways_in_its_own_box_at_390(phone):
    bad = {p: m["diagramScroll"] for p, m in phone["pages"].items() if m["diagramScroll"]}
    assert not bad, bad


def test_the_relationship_map_is_drawn_tall_and_readable_on_a_phone(phone):
    m = phone["demoMap"]
    assert m and m["texts"] > 0, m
    assert m["tall"] and m["minFont"] >= 13 and m["scroll"] <= 0 and m["right"] <= m["width"], m
