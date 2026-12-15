"""Round VL4c (14 December 2026, experimental): the studio view in /app, read-only (fabric_backend/static/studio/,
guided_studio.page_parts). Invented names and ids only; the data is the synthetic SAP demo (tests/wb15_fake.py) and,
for the fixture states, the synthetic shop.

Without a browser: with KRUSGRAPH_STUDIO_VIEW off the /app page is byte for byte the page without the round, the view's
files are the site's 404, and the site's asset version (pages.asset_version) does not read them; with it on the page
gains exactly one stylesheet, one empty place and one script, the Content-Security-Policy is unchanged, and the files
are served from the subfolder.

In Chromium (tests/vl4c_studio_browser.js, at 1280 and 390 px, light and dark): the map is reached and opened by
keyboard; each node's accessible name holds its number, name, state word and counts, and its mark is hidden from
assistive technology; Enter opens a node's evidence and Escape closes it and returns focus; axe-core finds no
violation on any node state (one fixture state each) with the evidence closed and open; the same state gives the same
DOM; an unknown state is drawn as text; a name with markup is shown as text and runs nothing; a personal-data column
shows its badge and no value; nothing scrolls sideways at 390 and 320 px and every target is at least 44 px high; with
the view's script blocked the chat works as before.
"""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path

import pytest

pytest.importorskip("jwt")
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

import ap1_support as s  # noqa: E402
from fabric_backend import demo, evidence, guided_app, guided_studio, pages, review, seed, studio_state as ss  # noqa: E402
from fabric_backend.infer import plan  # noqa: E402

TESTS = Path(__file__).parent
ROOT = TESTS.parent
AXE_DIR = TESTS / "fixtures" / "a11y1_axe"
AXE_JS = AXE_DIR / "node_modules" / "axe-core" / "axe.min.js"
STUDIO_DIR = pages.STATIC_DIR / guided_studio.STATIC_SUB
ATTACK = '<img src=x onerror="window.__studio_attack=1">'


@pytest.fixture(scope="module")
def keys():
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return priv, priv.public_key()


def _page(monkeypatch, keys, on: bool) -> tuple[str, dict, TestClient]:
    if on:
        monkeypatch.setenv(guided_studio.ENV, "on")
    else:
        monkeypatch.delenv(guided_studio.ENV, raising=False)
    monkeypatch.delenv("MCP_PUBLIC_URL", raising=False)
    a, _, fake = s.entra_app(monkeypatch, keys)
    c = TestClient(a, base_url=s.ORIGIN, follow_redirects=False)
    assert s.sign_in(c, fake, s.tok(keys[0])).status_code == 302
    r = c.get(guided_app.PATH)
    assert r.status_code == 200
    return r.text, dict(r.headers), c


# ------------------------------------------------------------------ without a browser --------------------------------

def test_off_the_page_and_the_files_are_as_without_the_round(monkeypatch, keys):
    off, headers, c = _page(monkeypatch, keys, on=False)
    monkeypatch.setattr(guided_studio, "page_parts", lambda: None)
    without, headers2, _ = _page(monkeypatch, keys, on=False)
    assert off == without and headers["content-security-policy"] == headers2["content-security-policy"]
    assert "studio" not in off
    for name in ("studio.js", "studio.css"):
        assert (STUDIO_DIR / name).is_file()
        r = c.get(f"/static/{guided_studio.STATIC_SUB}/{name}")
        other = c.get("/static/no-such-file.js")
        assert r.status_code == other.status_code == 404 and r.text == other.text


def test_the_views_files_are_package_data():
    # CI installs the package; without this line the view's two files are not in it and the map never draws
    assert '"static/studio/*"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")


def test_the_site_asset_version_does_not_read_the_subfolder():
    import hashlib
    h = hashlib.sha256()
    for p in sorted(pages.STATIC_DIR.glob("*.css")) + sorted(pages.STATIC_DIR.glob("*.js")):
        h.update(p.name.encode() + p.read_bytes())
    assert pages.asset_version() == h.hexdigest()[:10]
    assert STUDIO_DIR.parent == pages.STATIC_DIR and STUDIO_DIR.is_dir()
    assert all(p.parent == STUDIO_DIR for p in STUDIO_DIR.glob("*"))


def test_on_the_page_gains_one_stylesheet_one_place_one_script_and_the_csp_is_unchanged(monkeypatch, keys):
    off, h_off, _ = _page(monkeypatch, keys, on=False)
    on, h_on, c = _page(monkeypatch, keys, on=True)
    parts = guided_studio.page_parts()
    assert on.count(parts["head"]) == on.count(parts["body"]) == on.count(parts["script"].strip()) == 1
    assert on.replace(parts["head"], "").replace("\n" + parts["body"], "").replace(parts["script"], "") == off
    assert h_on["content-security-policy"] == h_off["content-security-policy"]
    v = guided_studio.studio_version()
    assert f"/static/studio/studio.js?v={v}" in on
    js = c.get(f"/static/studio/studio.js?v={v}")
    css = c.get("/static/studio/studio.css")
    assert js.status_code == css.status_code == 200
    assert js.headers["content-type"].startswith(("application/javascript", "text/javascript")) and "text/css" in css.headers["content-type"]
    text = js.text
    assert "innerHTML" not in text and "insertAdjacentHTML" not in text and "eval(" not in text   # names are text only


# ------------------------------------------------------------------ the fixture states ---------------------------------

def _fixtures() -> dict:
    p = plan(seed.schema("shop"))
    v = evidence.validate(p, demo._demo_db(), max_items=200)
    src = {"platform": "lakehouse", "source": "demo_lh", "schema": "shop"}
    rv = review.build(p, plan(seed.schema("shop")), src, checks=v, checked_at="2026-12-14T09:00Z")
    cards = [{"kind": "semantic_model", "name": "shop_model", "type": "SemanticModel", "action": "create", "badge": "New",
              "words": "", "definition": "model Model"},
             {"kind": "report", "name": "shop_report", "type": "Report", "action": "skip", "badge": "Already built", "words": ""}]
    built = [{"id": "11111111-1111-1111-1111-111111111111", "name": "shop_model", "type": "SemanticModel", "output": "semantic_model",
              "url": "https://app.fabric.microsoft.com/groups/22222222-2222-2222-2222-222222222222/datasets/11111111-1111-1111-1111-111111111111"},
             {"id": "33333333-3333-3333-3333-333333333333", "name": "shop_agent", "type": "DataAgent", "output": "data_agent"}]

    def verify(state):
        ln = {"item": "shop_model", "kind": "semantic_model", "state": state, "said": f"shop_model (semantic model): {state}."}
        if state == "differs":
            ln["differences"] = [{"said": "Measure Revenue: the expression differs."}]
        return {"lines": [ln], "summary": "1 item(s)"}
    out = {"empty": ss.empty("shop"),
           "proposed": ss.build(p, review.build(p, plan(seed.schema("shop")), src), version=2),
           "checked_waits": ss.build(p, rv, validation=v, version=2),
           "dry_run_ready": ss.build(p, rv, validation=v, version=2, app_cards=cards),
           "needs_permission": ss.build(p, rv, validation=v, version=2, app_cards=[
               {"kind": "data_agent", "name": "shop_agent", "type": "DataAgent", "action": "refuse", "badge": "Not written",
                "consent": {"error": "The data agent needs a permission the operator has not granted."}}]),
           "started": ss.build(p, rv, validation=v, version=2, app_cards=[{**cards[0], "action": "started", "badge": "Started",
                                                                         "words": "Sent once; Fabric is still working on it."}]),
           "verified": ss.build(p, rv, validation=v, version=2, app_cards=cards, built=built, verify=verify("verified")),
           "differs": ss.build(p, rv, validation=v, version=2, app_cards=cards, built=built, verify=verify("differs"))}
    bad = json.loads(json.dumps(rv))
    rel = next(it for it in bad["items"] if it["type"] == "relationship")
    rel["check"] = {"status": "failed", "checked_at": "2026-12-14T09:00Z", "result": {"rows_with_value": 5824, "orphans": 12}, "verdict": "fails"}
    bad["counts"]["links"]["fails"] = 1
    out["failed"] = ss.build(p, bad, validation=v, version=2)
    odd = json.loads(json.dumps(out["checked_waits"]))
    odd["stages"][0].update(status="mystery_state", word=None, mark="")
    out["unknown"] = odd
    # VL4f: preview answers in the dry run (numbers only) and lineage read in the view, nested lists
    from test_vl3_preview_answers import _executor, _shop_db
    from fabric_backend import preview_answers as pa, semantic_model as sm
    answer = pa.preview(p, sm.draft(p, {"schema": "shop"})["summary"]["measures"], _executor(_shop_db()))
    lineage = {"nodes": [{"id": "semantic_model:shop_model", "kind": "semantic_model", "name": "shop_model"},
                         {"id": "graphql_api:shop_api", "kind": "graphql_api", "name": "shop_api"}],
               "edges": [{"from": "table:orders", "to": "semantic_model:shop_model", "via": "table", "certain": True},
                         {"from": "table:customers", "to": "semantic_model:shop_model", "via": "table", "certain": True},
                         {"from": "table:orders", "to": "graphql_api:shop_api", "via": "type", "certain": False}],
               "unused_tables": ["reviews"], "skipped": [{"item": "x"}], "summary": "2 objects build on the shop's tables"}
    out["preview_lineage"] = ss.build(p, rv, validation=v, version=2, app_cards=cards, preview=answer,
                                      lineage_answer=lineage, lineage_readable=True)
    # VL4h: the Source stage with a pasted list (every object missing: no SAP table in the shop) and its landing drafts
    from fabric_backend import source_landing, source_plan
    sp = source_plan.build("Revenue per customer per month\nOpen orders not yet delivered")
    out["requirements"] = ss.build(p, rv, validation=v, version=2, source_plan=sp, requirements_readable=True,
                                   landing=source_landing.drafts(sp, only=source_landing.NOT_LANDED))
    out["lineage_unread"] = ss.build(p, rv, validation=v, version=2, lineage_readable=True)
    out["lineage_error"] = ss.build(p, rv, validation=v, version=2, lineage_readable=True,
                                    lineage_answer={"error": "You have no access to that workspace.", "kind": "no_access"})
    text = ss.dumps(out["checked_waits"]).replace("addresses", ATTACK.replace('"', '\\"'))
    out["markup"] = json.loads(text)
    return out


def test_the_fixtures_cover_every_node_state():
    got = {st["status"] for f in _fixtures().values() for st in f["stages"]}
    assert set(ss.STATUS) <= got, set(ss.STATUS) - got


# ------------------------------------------------------------------ in Chromium ----------------------------------------

def _browser_ready() -> bool:
    if not shutil.which("node"):
        return False
    r = subprocess.run(["node", "-e", "require('playwright').chromium.launch().then(b => b.close())"],
                       capture_output=True, cwd=ROOT, timeout=60)
    return r.returncode == 0


@pytest.fixture(scope="module")
def served(tmp_path_factory):
    if not _browser_ready():
        if os.environ.get("CI"):
            pytest.fail("VL4c: Chromium did not start in CI")
        pytest.skip("Chromium (playwright) is not available here; CI runs this test")
    if not AXE_JS.is_file():
        npm = shutil.which("npm")
        r = subprocess.run([npm, "ci", "--ignore-scripts", "--no-audit", "--no-fund"], cwd=AXE_DIR, capture_output=True,
                           text=True, timeout=300) if npm else None
        if not AXE_JS.is_file():
            if os.environ.get("CI"):
                pytest.fail(f"VL4c: the pinned axe-core is not installed ({r.stderr[-500:] if r else 'no npm'})")
            pytest.skip("the pinned axe-core is not installed")
    import uvicorn
    mp = pytest.MonkeyPatch()
    mp.setenv(guided_studio.ENV, "1")
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    app, auth, fake = s.entra_app(mp, (priv, priv.public_key()))
    s.data(mp)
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
    fixtures = tmp_path_factory.mktemp("vl4c") / "fixtures.json"
    fixtures.write_text(json.dumps(_fixtures()), encoding="utf-8")
    try:
        yield {"origin": f"http://localhost:{port}", "token": token, "fixtures": str(fixtures)}
    finally:
        srv.should_exit = True
        t.join(timeout=10)
        mp.undo()
        guided_app.SESSIONS.clear()


RUNS = [("desktop", 1280, 900, "light"), ("desktop", 1280, 900, "dark"), ("390", 390, 844, "light"), ("390", 390, 844, "dark")]


def _node(served, w, h, scheme, block="0") -> dict:
    r = subprocess.run(["node", str(TESTS / "vl4c_studio_browser.js"), served["origin"], str(w), str(h), scheme,
                        served["fixtures"], str(AXE_JS), block], capture_output=True, text=True, timeout=600, cwd=ROOT)
    assert r.returncode == 0, r.stderr[-3000:]
    return json.loads(r.stdout)


@pytest.fixture(scope="module", params=RUNS, ids=[f"{r[0]}-{r[3]}" for r in RUNS])
def run(request, served):
    name, w, h, scheme = request.param
    out = _node(served, w, h, scheme)
    out["width"], out["token"] = w, served["token"]
    return out


def test_the_map_opens_by_keyboard_beside_the_chat(run):
    assert run["errors"] == []
    assert run["check"] == 200
    assert run["tabsToMap"] < 40
    assert run["mapPressed"] == "true" and run["chatHidden"] and run["live"] == "polite"
    assert len(run["nodes"]) == 7
    plan_node = run["nodes"][1]
    assert plan_node["name"].startswith("Stage 2 of 7, 2 Plan") and "hold" in plan_node["name"]
    assert any(w in plan_node["name"] for w in ("Checked", "Failed"))       # the SAP demo has one link that fails
    assert all(n["controls"] and n["expanded"] == "false" for n in run["nodes"])
    assert run["markHidden"]


def test_evidence_opens_and_escape_returns_focus(run):
    assert run["keyboard"] == {"opened": "true", "closed": "false", "focus": "studio-node-plan"}
    assert any(c.startswith("Keys") for c in run["planKeys"]) and any(c.startswith("Links") for c in run["planKeys"])
    assert run["liveAfterSame"] == ""                                   # nothing changed, nothing said


def test_no_axe_violation_on_any_node_state(run):
    seen = sorted({f"{v['rule']} ({v['impact']}) {v['where']}: {v['target']} {v['html'][:80]}" for v in run["violations"]})
    assert seen == [], seen[:20]


def test_the_same_state_gives_the_same_dom_and_unknown_is_text(run):
    assert all(f["sameDom"] for f in run["fixtures"].values())
    assert run["fixtures"]["unknown"]["words"][0] == "mystery_state"
    assert run["fixtures"]["failed"]["words"][1] == "Failed" and "Why:" in run["fixtures"]["failed"]["text"]


def test_preview_answers_and_lineage_are_drawn_as_text_lists(run):
    f = run["fixtures"]["preview_lineage"]
    assert "Preview answers" in f["text"] and "Numbers only" in f["text"]
    assert "shop_model builds on:" in f["text"] and "Used by nothing we can see: reviews." in f["text"]
    assert f["words"][6] == "Checked" and "Read lineage again" in f["text"]
    assert run["fixtures"]["lineage_unread"]["words"][6] == "Not started" and "Read lineage" in run["fixtures"]["lineage_unread"]["text"]
    assert run["fixtures"]["lineage_error"]["words"][6] == "Failed"
    assert run["lineageRead"]["focus"] == "studio-node-lineage" and run["lineageRead"]["word"] in ("Checked", "Failed")


def test_the_source_stage_takes_a_list_and_shows_the_drafts_as_text(run):
    f = run["fixtures"]["requirements"]
    assert "Requirements read (2)" in f["text"] and "Landing drafts" in f["text"] and "SAP order-to-cash only" in f["text"]
    assert f["words"][0] == "Failed" and "Why: missing:" in f["text"]
    assert run["requirementsRead"]["focus"] == "studio-node-source" and run["requirementsRead"]["rows"] >= 1


def test_a_name_with_markup_is_text_and_runs_nothing(run):
    f = run["fixtures"]["markup"]
    assert ATTACK in f["text"] and f["imgs"] == 0 and run["attack"]


def test_a_personal_data_column_shows_its_badge_and_no_value(run):
    badges = run["fixtures"]["checked_waits"]["personal"]
    assert any(b.endswith("personal data (P5)") for b in badges)
    from fabric_backend import seed as _seed
    values = {str(v) for t in _seed.rows().values() for r in t for v in r if isinstance(v, str) and len(v) > 3}
    assert not [x for x in values if x in run["fixtures"]["checked_waits"]["text"]]


def test_it_fits_a_phone_and_every_target_is_big_enough(run):
    assert run["overflow"] <= 0 and run["overflow320"] <= 0, run["width"]
    assert run["minTarget"] >= 44
    assert run["token"] not in run["html"] and s.TID not in run["html"]


def test_with_the_script_blocked_the_chat_works_as_before(served):
    out = _node(served, 390, 844, "light", block="1")
    assert out["bar"] == 0 and out["chatVisible"] and out["chips"] >= 1


# ------------------------------------------------------------------ VL5: the prototype's palette, in Chromium ----------

MASCOT = {"source": "onto", "plan": "onto", "lineage": "onto", "decisions": "thinker", "dry_runs": "thinker",
          "built": "builder", "read_back": "builder"}
UNMARKED = {"not_started", "mystery_state"}                 # the states without a coloured left edge


def test_vl5_every_text_and_state_colour_meets_aa(run):
    """Contrast as Chromium computes it, on every fixture state: the stage's number on its mascot fill, the state's word
    and mark 4.5:1 (text); the accent line on top, the state's left edge, the selected tab's edge and the focus ring
    3:1 (WCAG 1.4.11)."""
    low = []
    for name, f in run["fixtures"].items():
        c = f["colours"]
        for st in c["stages"]:
            for k, need in (("number", 4.5), ("word", 4.5), ("mark", 4.5), ("top", 3), ("left", 3)):
                if k == "left" and st["status"] in UNMARKED:          # no coloured edge: the plain 1 px border
                    continue
                if st[k] < need:
                    low.append((name, st["id"], st["status"], k, st[k]))
        low += [(name, "primary action", p) for p in c["primary"] if p < 4.5]
        if c["ring"]["contrast"] < 3 or c["ring"]["style"] == "none" or c["ring"]["width"] < 2:
            low.append((name, "focus ring", c["ring"]))
    assert low == [], low[:20]
    tab = run["fixtures"]["empty"]["colours"]["tab"]
    assert tab["text"] >= 4.5 and tab["edge"] >= 3, tab
    assert any(f["colours"]["primary"] for f in run["fixtures"].values())   # a primary action was measured


def test_vl5_each_stage_has_its_mascot_accent(run):
    stages = run["fixtures"]["checked_waits"]["colours"]["stages"]
    assert [st["id"] for st in stages] == [sid for sid, _ in ss.STAGES]
    by = {}
    for st in stages:
        by.setdefault(MASCOT[st["id"]], set()).add((st["accent"], st["ink"]))
    assert all(len(v) == 1 for v in by.values()), by                  # one accent per mascot
    assert len({v for s_ in by.values() for v in s_}) == 3             # and three different ones


def test_vl5_forced_colours_keep_borders_and_focus(run):
    f = run["forced"]
    assert f["forced"] and f["focus"] == "studio-node-plan"
    assert f["outline"] != "none" and f["outlineWidth"] >= 2
    assert all(b == "solid" for b in f["borders"]), f


def test_vl5_each_stage_title_keeps_one_line(run):
    # the state word sits on its own row under the title, so at 1280 and 390 px no title wraps under it
    wrapped = {(st["id"], st["titleLines"]) for f in run["fixtures"].values() for st in f["colours"]["stages"] if st["titleLines"] != 1}
    assert wrapped == set(), (run["width"], wrapped)
