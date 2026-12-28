"""Round CLEAN1 (28 December 2026): the calm /app page behind KRUSGRAPH_APP_CLEAN, and the map's lines.

The switch: a slim bar in place of the site's header and footer, the conversation from the bar to the bottom of the
window with its next choices under the latest answer, one box to type in, the map's stages as one row, and a button that
hides the map. Off, the page is byte for byte as before. In Chromium (tests/clean1_app_shell_browser.js) the sample's path
is walked at 1920, 1440, 1100 and 390 px, light and dark, and measured at each stop; axe-core reads four of them.

The map's lines (not behind the switch): a line between two tables passes behind no third table. Checked on the sample
and on invented plans, among them ones made with a fixed seed.

Screenshots: set CLEAN1_SHOTS to a folder to keep them.
"""
from __future__ import annotations

import json
import os
import random
import re
import subprocess
from pathlib import Path

import pytest

pytest.importorskip("jwt")
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

import ap1_support as s  # noqa: E402
import test_vl4c_studio_view as vl4c  # noqa: E402
from fabric_backend import guided_agent, guided_app, guided_audit, guided_clean, guided_studio  # noqa: E402
from live_server import ThreadServer  # noqa: E402

TESTS = Path(__file__).parent
ROOT = TESTS.parent
SHOTS = os.environ.get("CLEAN1_SHOTS", "")
STUDIO = (guided_studio.ENV, guided_studio.SPLIT_ENV, guided_agent.ENV)
FILES = ("/static/clean/clean.css", "/static/clean/clean.js")
OPENING = "A few links need you: I show the counts. The count supports it, and you decide."


@pytest.fixture(scope="module")
def keys():
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return priv, priv.public_key()


def _page(monkeypatch, keys, clean: bool, *switches):
    for name in (*STUDIO, guided_clean.ENV, guided_audit.ENV):
        monkeypatch.delenv(name, raising=False)
    for name in (*switches, *((guided_clean.ENV,) if clean else ())):
        monkeypatch.setenv(name, "1")
    monkeypatch.delenv("MCP_PUBLIC_URL", raising=False)
    a, _, fake = s.entra_app(monkeypatch, keys)
    c = TestClient(a, base_url=s.ORIGIN, follow_redirects=False)
    assert s.sign_in(c, fake, s.tok(keys[0])).status_code == 302
    r = c.get(guided_app.PATH)
    assert r.status_code == 200
    return r.text, r.headers["content-security-policy"], c


@pytest.mark.parametrize("switches", [(), STUDIO], ids=["default", "studio"])
def test_off_the_page_is_byte_for_byte_as_without_the_round(monkeypatch, keys, switches):
    off, csp, c = _page(monkeypatch, keys, False, *switches)
    for path in FILES:
        r, other = c.get(path), c.get("/static/no-such-file.js")
        assert r.status_code == other.status_code == 404 and r.text == other.text
    monkeypatch.setattr(guided_clean, "apply", lambda page, name="": page)
    without, csp_without, _ = _page(monkeypatch, keys, False, *switches)
    assert off == without and csp == csp_without
    assert "clean-" not in off and "data-composer" not in off and '<header class="site-header">' in off


@pytest.mark.parametrize("switches", [(), STUDIO], ids=["default", "studio"])
def test_on_only_the_signed_in_app_page_has_the_bar(monkeypatch, keys, switches):
    off, csp_off, _ = _page(monkeypatch, keys, False, *switches)
    on, csp, c = _page(monkeypatch, keys, True, *switches)
    assert csp == csp_off
    assert "site-header" not in on and "site-footer" not in on and on.count('class="clean-bar"') == 1
    assert guided_app.HEADER in on and f'action="{guided_app.LOGOUT}"' in on
    for part in ('id="app-log"', 'id="app-input"', 'id="app-say"', 'id="app-phase"', 'id="app-mode"', "data-theme-toggle", "data-mascot-toggle", "<h1"):
        assert on.count(part) == off.count(part) >= 1, part
    for href in ("/", "/docs", "/privacy", "/cookies", "/trust", "/terms", "/accessibility"):
        assert f'href="{href}"' in on
        assert c.get(href).status_code == 200, href
    for path in FILES:
        assert c.get(path).status_code == 200
    docs = c.get("/docs").text
    assert 'class="site-header"' in docs and "clean-bar" not in docs


def test_with_the_audit_on_the_page_scrolls_as_a_page(monkeypatch, keys):
    assert "clean-fit" in _page(monkeypatch, keys, True, *STUDIO)[0]
    page = _page(monkeypatch, keys, True, guided_audit.ENV, *STUDIO)[0]
    assert "clean-bar" in page and "clean-fit" not in page


def test_the_accounts_letters_and_a_name_that_is_markup():
    assert [guided_clean.initials(x) for x in ("Alex Example", "alex", "", "<b> 42", "Åsa von Example")] == ["AE", "A", "", "", "ÅE"]
    bar = guided_clean.bar_html('<img src=x onerror="1">', "", "")
    assert "<img src=x" not in bar and "&lt;img" in bar


def test_the_files_name_no_colour_and_send_nothing():
    css = re.sub(r"/\*.*?\*/", "", (ROOT / "fabric_backend/static/clean/clean.css").read_text(encoding="utf-8"), flags=re.S)
    assert not re.search(r"#[0-9a-f]{3,8}\b", css)
    js = (ROOT / "fabric_backend/static/clean/clean.js").read_text(encoding="utf-8")
    assert not re.search(r"fetch\(|XMLHttpRequest|innerHTML|localStorage|sendBeacon", js)


# ------------------------------------------------------------------ in Chromium ----------------------------------------

def need_axe() -> None:
    """The pinned axe-core, installed when it is missing; without it a run in CI fails and is never skipped."""
    if vl4c.AXE_JS.is_file():
        return
    r = subprocess.run(["npm", "ci", "--ignore-scripts", "--no-audit", "--no-fund"], cwd=vl4c.AXE_DIR, capture_output=True, text=True, timeout=300)
    if not vl4c.AXE_JS.is_file():
        if os.environ.get("CI"):
            pytest.fail(f"CLEAN1: the pinned axe-core is not installed ({r.stderr[-500:]})")
        pytest.skip("the pinned axe-core is not installed")


@pytest.fixture(scope="module")
def served():
    if not vl4c._browser_ready():
        if os.environ.get("CI"):
            pytest.fail("CLEAN1: Chromium did not start in CI")
        pytest.skip("Chromium (playwright) is not available here; CI runs this test")
    need_axe()
    mp = pytest.MonkeyPatch()
    for name in (*STUDIO, guided_clean.ENV):
        mp.setenv(name, "1")
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    app, _, fake = s.entra_app(mp, (priv, priv.public_key()))
    s.data(mp)
    token = s.tok(priv)

    def redeem(self, data):
        fake.codes[data.get("code")] = token
        return s.FakeEntra.post(fake, None, data)
    mp.setattr(guided_app.App, "_entra_post", redeem)
    srv = ThreadServer(app, log_level="warning", lifespan="on")
    try:
        yield f"http://localhost:{srv.start()}"
    finally:
        srv.stop()
        mp.undo()
        guided_app.SESSIONS.clear()


def _node(origin, w, h, scheme, mode="sample", stdin="") -> dict:
    r = subprocess.run(["node", str(TESTS / "clean1_app_shell_browser.js"), origin, str(w), str(h), scheme, str(vl4c.AXE_JS), mode, SHOTS],
                       capture_output=True, text=True, timeout=300, cwd=ROOT, input=stdin)
    assert r.returncode == 0, r.stderr[-3000:]
    return json.loads(r.stdout)


@pytest.mark.parametrize("w,h,scheme", [(1920, 1080, "light"), (1440, 900, "light"), (1440, 900, "dark"), (1100, 800, "dark"), (390, 844, "light"), (390, 844, "dark")])
def test_the_calm_page_on_the_samples_path(served, w, h, scheme):
    got = _node(served, w, h, scheme)
    split = w >= 1100
    assert got["errors"] == []
    for name, m in got["stops"].items():
        where = f"{name} at {w}"
        assert m["page"]["x"] <= 0 and m["page"]["y"] <= 0, where                    # the page itself never scrolls
        assert not m["header"] and not m["footer"] and m["note"] == guided_app.HEADER, where
        assert m["bar"]["height"] <= (60 if split else 90), where
        assert len(m["scrollers"]["map"]) <= 1, (where, m["scrollers"])
        if m["chat"] is None:                                                          # the Map tab on a phone
            assert name == "map" and not split
            continue
        assert len(m["scrollers"]["chat"]) <= 1, (where, m["scrollers"])
        assert m["chat"]["bottom"] == pytest.approx(h, abs=1), where
        if split:
            assert m["chat"]["top"] == pytest.approx(m["bar"]["bottom"], abs=1), where
        assert m["talk"]["height"] >= 0.75 * m["chat"]["height"], where                # the conversation has the column
        assert m["inputs"] == 1, where                                                 # one box to type in
        assert m["live"] == 0, where                                                   # an old answer has no choice left to press
        if name == "start":
            continue
        if name == "decide":                                                           # a card waits: its question and its answers
            assert m["card"]["top"] >= 0 and m["card"]["bottom"] >= 0, (where, m["card"])
        else:
            assert m["chips"] and all(c["visible"] for c in m["chips"]), (where, m["chips"])
        # the first is filled when the step has a primary choice, and no other is
        filled = [i for i, c in enumerate(m["chips"]) if c["bg"] != "rgba(0, 0, 0, 0)"]
        assert filled == ([0] if any(c["primary"] for c in m["chips"]) else []), (where, m["chips"])
        assert all(c["height"] >= (32 if split else 44) for c in m["chips"]), where
        rows: dict[int, set] = {}
        for c in m["chips"]:
            rows.setdefault(round(c["top"]), set()).add(round(c["height"]))
        assert all(len(x) == 1 for x in rows.values()), (where, m["chips"])            # one height in a row
        assert len(m["cards"]) == len(set(m["cards"])), (where, m["cards"])            # no decision card twice
    st = got["stops"]
    assert st["check"]["asks"].count("The rules behind the links") == 1
    assert st["answered"]["chips"][0]["text"] == "Next: Dry run" and len(st["answered"]["cards"]) == 1
    assert {c["text"] for c in st["dryrun"]["chips"]} >= {"Use my own Fabric", "Create", "Back to Decide", "Start the sample again"}
    assert st["answered"]["lines"].count(OPENING) == 1
    for name in ("check", "answered", "menu", "map"):
        assert got["axe_" + name] == [], (name, got["axe_" + name])

    menu = got["menu"]
    assert menu["open"] and menu["fits"] and menu["tab"] == "Sign out" and menu["closed"]
    assert menu["name"] == "AE, account and links: Alex Example" and "Alex Example" in menu["text"]
    assert ("/docs" in menu["links"]) is (w <= 760)                                    # else Help stands in the bar
    assert {"/privacy", "/terms", "/cookies", "/trust", "/accessibility", "/support"} <= set(menu["links"])

    assert got["graph"] == {"tables": 7, "lines": 7, "bad": [], "clash": []}
    assert got["stage"]["open"] == ["true"] + ["false"] * 6
    assert "Next step" not in got["stage"]["plan"]                                     # closed: its name and its state
    for words in ("7 tables read", "requirements list", "MCP client"):                 # open: everything it says
        assert words in got["stage"]["text"]
    m = st["map"]
    assert len(m["stages"]) == 7
    if split:
        assert len({round(x["top"]) for x in m["stages"]}) == 1 and max(x["h"] for x in m["stages"]) <= 72      # one slim row
        assert m["svg"]["bottom"] <= m["stages"][0]["top"] + 1                                                    # under the drawing
        off, again, back = (got["hide"][k] for k in ("off", "again", "back"))
        for x in (off, again):
            assert not x["map"] and x["chat"] == pytest.approx(w, abs=1) and x["word"] == "Show map" and x["said"] == "false"
        assert off["focus"]
        assert back["map"] and back["chat"] < w * 0.6 and back["word"] == "Hide map" and back["said"] == "true"


@pytest.mark.parametrize("w,h", [(360, 225), (844, 390)], ids=["zoomed to 400%", "a phone on its side"])
def test_a_low_window_scrolls_as_a_page_and_shows_the_next_choice(served, w, h):
    got = _node(served, w, h, "light", "low")
    assert got["errors"] == [] and got["stops"]["check"]["page"]["x"] <= 0 < got["stops"]["check"]["page"]["y"]
    assert got["low"]["y"] > 0 and 0 <= got["low"]["top"] and got["low"]["bottom"] <= h, got["low"]


@pytest.mark.parametrize("w,h", [(1440, 900), (390, 844)])
def test_long_names_wrap_and_nothing_goes_sideways(served, w, h):
    names = [["ship_to_id", "ship_to_party_address_identifier_of_the_ordering_company"], ["addresses", "customer_delivery_addresses_with_history_and_country"]]
    got = _node(served, w, h, "light", "long", json.dumps(names))
    assert got["errors"] == [] and got["axe_decide"] == []
    for name, m in got["stops"].items():
        assert m["page"]["x"] <= 0 and m["page"]["y"] <= 0 and m["wide"] == [], (name, m["wide"])
        assert m["talk"]["height"] >= 0.75 * m["chat"]["height"], name
    assert any(names[1][1] in x for x in got["stops"]["decide"]["cards"])


# ------------------------------------------------------------------ the map's lines ---------------------------------------

def _plan(links: list[tuple[str, str]], alone: tuple[str, ...] = ()) -> dict:
    names = list(dict.fromkeys([x for link in links for x in link] + list(alone)))
    return {"graph": {"nodes": [{"id": "t:" + n, "type": "table", "name": n, "key": {"columns": ["id"], "rule": "K2"}} for n in names],
                      "edges": [{"id": f"rel:{i}", "type": "relationship", "from": "t:" + a, "to": "t:" + b, "columns": ["ref"], "rule": "R2", "check": "passed"}
                                for i, (a, b) in enumerate(links)]}}


def _plans() -> dict:
    chain = [("a", "b"), ("b", "c"), ("c", "d"), ("d", "e")]
    got = {
        "chain with every short cut": _plan(chain + [("a", "c"), ("a", "d"), ("a", "e"), ("b", "d"), ("b", "e"), ("c", "e")]),
        "star": _plan([("sales", x) for x in ("customer", "product", "store", "day", "campaign", "currency")] + [("store", "region"), ("sales", "region")]),
        "two facts": _plan([(f, d) for f in ("orders", "invoices") for d in ("customer", "product", "company")] + [("invoices", "orders"), ("customer", "company")]),
        "a cycle and a link to itself": _plan([("employee", "team"), ("team", "employee"), ("employee", "employee"), ("task", "team"), ("task", "employee")]),
        "tables without a link": _plan([("a", "b")], alone=("log", "notes", "tmp")),
    }
    rng = random.Random(20261228)
    for n in (6, 10, 15, 20, 24):
        names = [f"t{i:02d}" for i in range(n)]
        links = sorted({tuple(sorted(rng.sample(names, 2))) for _ in range(int(n * 1.4))})
        got[f"seeded, {n} tables"] = _plan(links, alone=tuple(names))
    return got


def test_no_line_passes_behind_a_table_it_does_not_touch(served):
    plans = _plans()
    got = _node(served, 1440, 900, "light", "plans", json.dumps(plans))
    assert got["errors"] == []
    for name, g in got["plans"].items():
        assert g["tables"] == len(plans[name]["graph"]["nodes"]), name
        assert g["lines"] >= 1 and g["bad"] == [] and g["clash"] == [], (name, g)
