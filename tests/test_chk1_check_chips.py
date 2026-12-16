"""Round CHK1 (15 December 2026, experimental): next-step chips and a sign-in path in /check's guided demo, behind
KRUSGRAPH_CHECK_CHIPS (check_chips.py, static/chips/, docs/CHECK-CHIPS.md).

Without a browser: with the switch off /check is byte for byte the page without the round, the chips' files are the
site's 404 and pages.asset_version is the same; with it on, /check gains exactly the stylesheet, the hidden card (one
link, to /app) and the script, under the same Content-Security-Policy; the script holds no count and no word about a
key or a link of its own, makes no request and writes no HTML string; the words avoid the banned list.

In Chromium (tests/chk1_chips_browser.js) at 1280 and 390 px, light and dark: the chips per step, each chip's message
and its answer read from the engine's result, the card only after the dry run (the Power BI model draft) with its link
to /app, the keyboard, axe-core on the guide, the chips and the card, no sideways scroll, reduced motion, no request.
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
from starlette.testclient import TestClient

from fabric_backend import check_chips as C, pages, server

TESTS = Path(__file__).parent
ROOT = TESTS.parent
CHIPS_DIR = pages.STATIC_DIR / C.STATIC_SUB
AXE_JS = TESTS / "fixtures" / "a11y1_axe" / "node_modules" / "axe-core" / "axe.min.js"
SHOTS = os.environ.get("CHK1_SHOTS", "")
BANNED = ("seamless", "one-click", "one click", "instant", "proven", "faster", "saves", "cost", "lovable", "partner",
          "certified", "endorsed", "generally available", "hallucinat", "safer", "integrated with", "together with", "minute", "second")


@pytest.fixture
def client():
    with TestClient(server.build_app(), base_url="https://testserver") as c:
        yield c


def _without_round(monkeypatch) -> str:
    monkeypatch.setattr(C, "apply", lambda body, head: (body, head))
    return pages.render("/check")


def test_off_check_is_byte_for_byte_as_without_the_round(monkeypatch, client):
    monkeypatch.delenv(C.ENV, raising=False)
    off = pages.render("/check")
    assert "chips" not in off and "check-own" not in off and "chk-" not in off
    for value in ("", "0", "no", "off", "false"):
        monkeypatch.setenv(C.ENV, value)
        assert pages.render("/check") == off
    monkeypatch.delenv(C.ENV, raising=False)
    assert off == _without_round(monkeypatch)
    r = client.get("/check")
    assert r.status_code == 200 and "/static/chips/" not in r.text
    for name in ("chips.js", "chips.css"):
        assert client.get(f"/static/chips/{name}").status_code == 404


def test_the_site_asset_version_ignores_the_chips_files():
    import hashlib
    h = hashlib.sha256()
    for p in sorted(pages.STATIC_DIR.glob("*.css")) + sorted(pages.STATIC_DIR.glob("*.js")):
        h.update(p.name.encode() + p.read_bytes())
    assert pages.asset_version() == h.hexdigest()[:10]
    assert {p.name for p in CHIPS_DIR.iterdir()} == {"chips.js", "chips.css"}
    assert '"static/chips/*"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")


def test_on_check_gains_exactly_its_three_parts(monkeypatch, client):
    monkeypatch.delenv(C.ENV, raising=False)
    off = pages.render("/check")
    off_csp = client.get("/check").headers["content-security-policy"]
    monkeypatch.setenv(C.ENV, "1")
    on = pages.render("/check")
    v = C.chips_version()
    css = f'<link rel="stylesheet" href="/static/chips/chips.css?v={v}">'
    js = f'<script src="/static/chips/chips.js?v={v}" defer></script>'
    assert on.count(css) == 1 and on.count(js) == 1 and on.count(C.card_html()) == 1
    assert on.replace(css, "").replace("\n" + C.card_html(), "").replace("\n" + js, "") == off
    assert on.index(css) < on.index("</head>")
    assert on.index('id="check-build"') < on.index('id="check-own"') < on.index('class="wrap demo-next"')
    assert on.index('src="/static/check.js') < on.index(js)
    card = C.card_html()
    assert " hidden>" in card.split("\n")[0]
    assert re.findall(r'href="([^"]+)"', card) == ["/app"]
    assert C.CARD_TITLE in card and C.CARD_LINE in card and C.CARD_BUTTON in card
    assert "<form" not in card and "<input" not in card and "<script" not in card       # no fake sign-in
    r = client.get("/check")
    assert 'id="check-own"' in r.text and r.headers["content-security-policy"] == off_csp
    assert "connect-src 'none'" in off_csp and "script-src 'self' " in off_csp
    for name, kind in (("chips.js", "javascript"), ("chips.css", "css")):
        got = client.get(f"/static/chips/{name}")
        assert got.status_code == 200 and kind in got.headers["content-type"]


def test_the_script_holds_no_count_no_request_and_no_html_string():
    js = (CHIPS_DIR / "chips.js").read_text(encoding="utf-8")
    code = "\n".join(line for line in js.splitlines() if not line.lstrip().startswith("//"))
    for bad in ("innerHTML", "outerHTML", "insertAdjacentHTML", "eval(", "new Function", "fetch(", "XMLHttpRequest",
                "sendBeacon", "WebSocket", "localStorage", "sessionStorage", "document.cookie", "http://", "https://"):
        assert bad not in code, bad
    strings = re.findall(r'"([^"\\]*)"', code)
    words = [s for s in strings if " " in s and not s.startswith(("#", "[", "."))]
    for s in words:                                                   # what the script says itself: no count, no key or rule
        assert not re.search(r"\d", s.replace("K0", "").replace("R0", "")) or s.startswith(("Keys", "Relationships")), s
        assert not re.search(r"\b(?:rule [KR]\d|order_id|customer_id|ship_to_id|addresses|orders)\b", s), s
    labels = {"Check the keys", "Explain this link", "Show what would be built", "Explain the semantic model", "Try on my own tables"}
    assert all(f'"{x}"' in code for x in labels)
    assert '"Ask the data agent"' not in code                       # /check has no data agent: no answer, no chip


def test_the_words_are_plain_and_calm():
    text = " ".join([C.CARD_TITLE, C.CARD_LINE, C.CARD_BUTTON, (CHIPS_DIR / "chips.js").read_text(encoding="utf-8"),
                     (ROOT / "docs" / "CHECK-CHIPS.md").read_text(encoding="utf-8")]).lower()
    for w in BANNED:
        assert not re.search(r"\b" + re.escape(w), text), w


def test_the_style_uses_the_sites_tokens_and_honours_reduced_motion():
    css = (CHIPS_DIR / "chips.css").read_text(encoding="utf-8")
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(|oklch\(", css)
    used = set(re.findall(r"var\(--([a-z0-9-]+)", css))
    site = (pages.STATIC_DIR / "site.css").read_text(encoding="utf-8")
    assert used and all(f"--{u}:" in site for u in used), used
    assert {"coral-soft", "ink", "focus", "radius-s"} <= used
    assert "overflow-x:auto" in css and "flex-wrap:nowrap" in css
    assert "@media (prefers-reduced-motion:reduce){.chk-chip,.chk-chip:hover{transition:none;transform:none}}" in css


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
            pytest.fail("CHK1: Chromium did not start in CI")
        pytest.skip("Chromium (playwright) is not available here; CI runs this test")
    if not AXE_JS.is_file():
        import test_vl4c_studio_view as vl4c                      # its fixture installs the pinned axe-core with npm ci
        npm = __import__("shutil").which("npm")
        if npm:
            subprocess.run([npm, "ci", "--ignore-scripts", "--no-audit", "--no-fund"], cwd=vl4c.AXE_DIR, capture_output=True, timeout=300)
        if not AXE_JS.is_file():
            if os.environ.get("CI"):
                pytest.fail("CHK1: the pinned axe-core is not installed")
            pytest.skip("the pinned axe-core is not installed")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = os.environ | {"PRODUCT_NAME": "Krusgraph", "MCP_PUBLIC_URL": "https://krusgraph.test/mcp", "CONTACT_EMAIL": "hello@krusgraph.test",
                        "ENTRA_CLIENT_ID": "00000000-0000-0000-0000-000000000000", "ENTRA_CLIENT_SECRET": "test-only",
                        "COMPANY_ORGNR": "123456-7890", "KRUSGRAPH_PREVIEW": "1", C.ENV: "1"}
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


RUNS = [(1280, 900, "light"), (1280, 900, "dark"), (390, 844, "light"), (390, 844, "dark")]


@pytest.fixture(scope="module", params=RUNS, ids=[f"{r[0]}-{r[2]}" for r in RUNS])
def run(request, site):
    w, h, scheme = request.param
    exe = os.environ.get("PLAYWRIGHT_CHROMIUM") or ("/opt/pw-browsers/chromium" if Path("/opt/pw-browsers/chromium").exists() else "")
    r = subprocess.run(["node", str(TESTS / "chk1_chips_browser.js"), site, str(w), str(h), scheme, str(AXE_JS), SHOTS],
                       capture_output=True, text=True, timeout=600, cwd=ROOT, env=os.environ | {"PLAYWRIGHT_CHROMIUM": exe})
    assert r.returncode == 0, r.stderr[-3000:]
    out = json.loads(r.stdout)
    out["width"] = w
    return out


def test_browser_chips_per_step_from_the_engine(run):
    s = run["steps"]
    assert s["map"]["chips"] == ["Check the keys", "Explain this link", "Show what would be built"]
    assert s["map"]["afterKeys"] == ["Explain this link", "Show what would be built"]
    assert s["map"]["afterLink"] == ["Show what would be built", "What should I check first?"]
    assert s["map"]["focusAfter"] == "build"                          # the focus stays in the row, on the next chip
    assert s["total"]["title"] == "Here the total doubles" and s["total"]["log"] == 0       # a new step starts a fresh log
    assert s["total"]["chips"] == ["Why does this total come out twice?", "Show what would be built"]
    assert s["decide"]["title"] == "A suggestion to decide on"
    assert s["decide"]["chips"] == ["Why is ship_to_id unsure?", "Show what would be built"]
    assert s["decide"]["after"] == ["Show what would be built", "What should I check first?"]
    assert s["build"]["chips"] == ["Explain the semantic model", "Try on my own tables"]
    assert s["build"]["after"] == ["What should I check first?"]
    assert s["last"]["chips"] == ["Explain the semantic model", "Try on my own tables"]
    assert all(2 <= len(x["chips"]) <= 4 for x in (s["map"], s["total"], s["decide"], s["last"]))


def test_browser_an_answered_chip_leaves_the_row_and_no_answer_comes_twice(run):
    s = run["steps"]
    for step in ("map", "decide"):
        assert len(s[step]["sent"]) == len(set(s[step]["sent"])), s[step]["sent"]
    assert s["map"]["sent"] == ["Check the keys", "Explain this link", "What should I check first?"]
    assert s["decide"]["sent"] == ["Why is ship_to_id unsure?", "Show what would be built", "Explain the semantic model", "Try on my own tables"]
    assert s["map"]["first"]["you"] == "YouWhat should I check first?" and s["map"]["first"]["onto"].startswith("Onto")


def test_browser_each_chip_sends_its_text_and_answers_from_the_page(run):
    s, p = run["steps"], run["page"]
    for label, said in (("Check the keys", s["map"]["keys"]), ("Explain this link", s["map"]["link"]),
                        ("Why does this total come out twice?", s["total"]["answer"]), ("Why is ship_to_id unsure?", s["decide"]["answer"]),
                        ("Show what would be built", s["build"]["answer"]), ("Explain the semantic model", s["build"]["model"]),
                        ("Try on my own tables", s["build"]["own"])):
        assert said["you"] == "You" + label and said["onto"].startswith("Onto"), (label, said)
    keys = s["map"]["keys"]["onto"]
    assert all(t in keys for t in p["tables"]) and "6 of 6 keys unique" in keys and "Keys (rules K0–K5)" in keys
    assert "rule R1: marked on the map." in s["map"]["link"]["onto"] and "Relationships (rules R0–R4)" in s["map"]["link"]["onto"]
    assert "2,000" in s["total"]["answer"]["onto"] and "1,000" in s["total"]["answer"]["onto"]
    assert "60 rows with a value" in s["decide"]["answer"]["onto"] and "Accepted is your decision" in s["decide"]["answer"]["onto"]
    assert s["build"]["answer"]["onto"] == "OntoThe Power BI model draft is shown below."
    assert "7 tables and 6 relationships from the plan" in s["build"]["model"]["onto"]
    assert s["build"]["own"]["onto"] == "Onto" + C.CARD_LINE and s["build"]["focus"] == "check-own-h"


def test_browser_the_card_only_after_the_dry_run_and_to_app(run):
    s = run["steps"]
    assert s["map"]["card"] is False and s["decide"]["card"] is False and s["build"]["card"] is True
    assert run["card"] == {"title": C.CARD_TITLE, "line": C.CARD_LINE, "links": [[C.CARD_BUTTON, "/app"]], "afterBuild": True}


def test_browser_keyboard_axe_no_sideways_scroll_reduced_motion_no_request(run):
    p = run["page"]
    assert p["buttons"] and p["focusIn"] and run["steps"]["map"]["keyboard"] and p["keyLog"] == "log/polite"
    assert p["row"] == "auto" and p["wrap"] == "nowrap" and p["transition"] == "0s"
    assert run["violations"] == [], run["violations"]
    assert all(o["px"] <= 0 for o in run["overflow"]), run["overflow"]
    assert len(run["inView"]) == 5 and all(not o["bad"] and not o["covered"] for o in run["inView"]), run["inView"]
    assert not run["errors"], run["errors"]
    assert run["requests"] == [] and run["allGet"] and run["foreign"] == []
