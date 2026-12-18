"""CN1: /start's client picker in a browser (before: n80, the Connect menu; n149: on /start, step 3, "Choose your client") with client registration on, at 375 and 1280 px, by keyboard
(tests/connect_browser.js): Claude first and open with one large button and Copy URL beside it, a first question to
copy, Lovable under it, "Other clients" closed at the bottom (VS Code, then Cursor), the admin line last with its note;
no address printed; each copy button puts its client's address, the question or the admin note on the clipboard."""
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request

import pytest

from test_browser import CHROMIUM, ROOT, _playwright_available
from fabric_backend import pages

pytestmark = pytest.mark.skipif(not _playwright_available(), reason="node + playwright not available")
ENV = {"PRODUCT_NAME": "Krusgraph", "MCP_PUBLIC_URL": "https://krusgraph.test/mcp", "CONTACT_EMAIL": "hello@krusgraph.test",
       "ENTRA_CLIENT_ID": "00000000-0000-0000-0000-000000000000", "ENTRA_CLIENT_SECRET": "test-only", "KRUSGRAPH_PREVIEW": "1",
       "KRUSGRAPH_CLIENT_REGISTRATION": "1", "KRUSGRAPH_REGISTRATION_KEY": "k" * 43, "KRUSGRAPH_REGISTRATION_STORE": "memory"}


@pytest.fixture(scope="module")
def report():
    sock = socket.socket(); sock.bind(("127.0.0.1", 0)); port = sock.getsockname()[1]; sock.close()
    proc = subprocess.Popen([sys.executable, "-m", "fabric_backend.server", "--host", "127.0.0.1", "--port", str(port)], env=os.environ | ENV,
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
        out = subprocess.run(["node", str(ROOT / "tests" / "connect_browser.js"), base] + ([CHROMIUM] if CHROMIUM else []),
                             capture_output=True, text=True, timeout=300)
        assert out.returncode == 0, out.stderr[-2000:]
        return json.loads(out.stdout.strip().splitlines()[-1])
    finally:
        proc.terminate(); proc.wait(timeout=10)


@pytest.fixture(scope="module")
def note():
    env = os.environ.copy()
    try:
        os.environ.update(ENV)
        return pages.admin_note()
    finally:
        os.environ.clear(); os.environ.update(env)


@pytest.mark.parametrize("width", ["375", "1280"])
def test_the_menu_by_keyboard(report, note, width):
    """CN1: /start's client picker by keyboard (the chooser that was here became the guide's tabs): reached by Tab,
    #step-3 opens Claude, the arrow key moves to Cursor and VS Code and the hash follows; every copy button puts the
    real address, the JSON for the client, the start phrase or the IT e-mail on the clipboard; no horizontal scroll."""
    import json as _json
    from fabric_backend import start_guide
    assert report["errors"] == []
    r = report[width]
    assert r["reachedByTab"] and r["focused"] == "claude", r
    assert r["first"]["selected"] == ["claude"] and r["first"]["shown"] == ["claude"] and r["first"]["wide"] <= int(width), r["first"]
    for c in ("cursor", "vscode"):
        s = r["after-" + c]
        assert s["selected"] == [c] and s["shown"] == [c] and s["hash"] == "#" + c and s["wide"] <= int(width), s
    c = r["copies"]
    assert c["Claude: Copy URL"]["clip"] == "https://krusgraph.test/mcp/connect" and c["Claude: Copy URL"]["after"] == "Copied"
    assert c["Claude: Copy “Start Krusgraph”"]["clip"] == start_guide.START_PHRASE
    assert _json.loads(c["cursor: Copy the JSON"]["clip"]) == {"mcpServers": {"krusgraph": {"url": "https://krusgraph.test/mcp/connect"}}}
    assert _json.loads(c["vscode: Copy the JSON"]["clip"]) == {"servers": {"krusgraph": {"type": "http", "url": "https://krusgraph.test/mcp/connect"}}}
    msg = c["IT: Copy the message"]["clip"]
    assert "adminconsent?client_id=00000000-0000-0000-0000-000000000000" in msg and msg.rstrip().endswith("[your name]")
    assert c["IT: Copy the subject"]["clip"].startswith("Approval request: Krusgraph")
    assert c["IT: Copy the link"]["clip"].startswith("https://login.microsoftonline.com/organizations/adminconsent?client_id=")   # ONB1
    assert "adminconsent?client_id=00000000-0000-0000-0000-000000000000" in note          # the admin note of other pages
    cd = report["consent" + width]
    assert cd["clip"] == pages.FIRST_QUESTION and cd["wide"] <= int(width) and cd["next"].startswith("Next step")


@pytest.mark.parametrize("width", ["375", "1280"])
def test_the_home_page_has_no_hub_and_no_chooser(report, width):
    """n91's hub node by keyboard went with the hub (n206: one diagram on the home page, the four products); the home
    page still has no Connect chooser of its own (n149)."""
    r = report[width]
    assert r["homeHubs"] == 0 and r["homeChoosers"] == 0
