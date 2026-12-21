"""Round APDL1 (21 December 2026): /app's Check shows the links between two systems' documents read-only, in Chromium
(tests/apdl1_links_browser.js). The hosted app (server.build_app in Entra mode, AP2's pattern) runs on localhost with
the synthetic multi-system demo behind the doubles (tests/apdl1_fake.py over tests/ap1_support.data): four schemas,
d365, sfdc, m3 and ebs, checked as one plan.

Checked, at 1280 px light and 390 px dark: the one link that can be accepted (D1, Salesforce Order.OrderReferenceNumber
to Infor M3 OOHEAD) drawn in full with its bridge in gold and its lines per company by rank, the five findings folded
under one line, each with the engine's reason; the pointer to the Krusgraph item's Decide step; no button, field or link
in the section; the question chip that moves the focus to the pointer; axe-core with every disclosure open; nothing
scrolls sideways. Then the sample shop's Check draws no section. Set APDL1_SHOTS to a folder to keep a screenshot."""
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
import apdl1_fake  # noqa: E402
from fabric_backend import document_links as DL, flow_state, guided_app  # noqa: E402
from test_ap2_browser import _browser_ready  # noqa: E402

TESTS = Path(__file__).parent
AXE_JS = TESTS / "fixtures" / "a11y1_axe" / "node_modules" / "axe-core" / "axe.min.js"
SHOTS = os.environ.get("APDL1_SHOTS", "")
M3_LINK = "dlink:sfdc.Order.OrderReferenceNumber>m3.OOHEAD.ORNO"


@pytest.fixture(scope="module")
def served():
    if not _browser_ready():
        if os.environ.get("CI"):
            pytest.fail("APDL1: Chromium did not start in CI")
        pytest.skip("Chromium (playwright) is not available here; CI runs this test")
    if not AXE_JS.is_file():
        if os.environ.get("CI"):
            pytest.fail("APDL1: the pinned axe-core is not installed")
        pytest.skip("the pinned axe-core is not installed")
    import uvicorn
    mp = pytest.MonkeyPatch()
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    app, auth, fake = s.entra_app(mp, (priv, priv.public_key()))
    s.data(mp)
    apdl1_fake.swap(mp)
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
    try:
        yield {"origin": f"http://localhost:{port}"}
    finally:
        srv.should_exit = True
        t.join(timeout=10)
        mp.undo()
        guided_app.SESSIONS.clear()
        flow_state.clear()


RUNS = [("1280-light", 1280, 900, "light"), ("390-dark", 390, 844, "dark")]


@pytest.fixture(scope="module", params=RUNS, ids=[r[0] for r in RUNS])
def run(request, served):
    name, w, h, scheme = request.param
    flow_state.clear()
    prefix = []
    if SHOTS:
        Path(SHOTS).mkdir(parents=True, exist_ok=True)
        prefix = [str(Path(SHOTS) / f"APDL1-{name}")]
    r = subprocess.run(["node", str(TESTS / "apdl1_links_browser.js"), served["origin"], str(w), str(h), scheme, str(AXE_JS)] + prefix,
                       capture_output=True, text=True, timeout=300, cwd=TESTS.parent)
    assert r.returncode == 0, r.stderr[-4000:]
    out = json.loads(r.stdout)
    assert not out.get("fatal"), out.get("fatal")
    return out


def test_browser_the_one_link_to_accept_is_drawn_in_full(run):
    d = run["links"]
    assert d["sections"] == 1
    assert d["line"] == "Between documents: 1 link to accept, 5 findings."
    assert d["where"] == f"{DL.WHERE} {DL.APP_NOTE}"
    [m] = d["firstCards"]
    assert m["id"] == M3_LINK and m["offer"] == "accept"
    assert m["head"] == ("Accept is offered D1 (reference field): Salesforce sfdc.Order.OrderReferenceNumber \u2192 "
                         "Infor M3 m3.OOHEAD")
    assert m["line"] == "15 of 15 distinct sfdc.Order.OrderReferenceNumber values find one m3.OOHEAD (100 %). Accept is offered."
    assert m["bridge"] == "gold.link_sfdc_order_m3_order"
    assert m["saidKind"] == "builds" and m["said"].startswith("Accept builds the bridge link_sfdc_order_m3_order")
    assert [c["text"].split(":")[0] for c in m["companies"]] == ["CONO company 1", "CONO company 2"]
    assert not any(c["below"] for c in m["companies"])
    assert len(m["counts"]) == 3


def test_browser_the_findings_are_folded_with_the_engines_reason(run):
    d = run["links"]
    assert d["moreSummary"] == "5 more candidates, not offered" and d["moreOpen"] is False
    assert len(d["moreCards"]) == 5
    for m in d["moreCards"]:
        assert m["offer"] == "finding" and m["bridge"] is None
        assert m["saidKind"] == "why-not" and m["said"].startswith("Not offered:")
        assert m["line"].endswith("A finding, not a link.")


def test_browser_nothing_in_the_section_can_be_pressed(run):
    assert run["links"]["buttons"] == 0
    assert "Where do I accept a document link?" in run["links"]["ask"]
    assert "app-dlink-where" in run["askFocus"]


def test_browser_axe_and_no_sideways_scroll(run):
    assert run["errors"] == []
    assert run["axe"] == [], run["axe"]
    assert run["overflow"] <= 0 and run["links"]["widest"] <= 0
    assert run["links"]["beyond"] <= 1, run["links"]["beyond"]


def test_browser_the_sample_shop_draws_no_section(run):
    sm = run["sample"]
    assert sm["mode"].endswith("Sample shop") and sm["check"] and sm["sections"] == 0
    assert sm["earlier"]                                             # the own-Fabric Check above, folded, keeps its section
    assert "Where do I accept a document link?" not in sm["ask"]
