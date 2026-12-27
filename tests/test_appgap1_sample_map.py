"""Round APPGAP1 (27 December 2026): the studio view's map on the sample shop, and the stage the chat has reached.

Before: with KRUSGRAPH_STUDIO_VIEW and KRUSGRAPH_STUDIO_SPLIT on, the map beside the chat stayed on "Not started" through
the sample's Check, Decide and dry run while the chat said "7 tables, 6 links, 1 needs you": the sample's steps ran
outside the studio capture, so the state had nothing to build from. Now each sample step keeps its decisions and, after
its dry run, its items (fabric_backend/studio_sample.py), and the state says what the chat says: 6 of 6 keys, 6 of 6 links
hold and 1 to decide (the proposed link; MAPCOUNT1), 1 waits for you, then 3 items in the dry run. The Built stage says the sample
builds nothing, and Lineage that there is no workspace to read. A step on your own data drops the shop from the map.
With the switch off nothing is kept and the step's answer is as before.

PR 2 adds the drawn map above the counts: one box per table and one line per link from the state's own graph, the
line's look by its check (solid holds, dashed waits for you, dotted not counted, red fails), the open link thicker while
Decide asks; a caption and the image's label say the same counts in words, and a legend names only the looks drawn.

The map also marks the stage the chat has reached (the furthest started stage, by a fixed rule) with "Now" and
aria-current="step", and scrolls it into view in the map's column when it changes.

In Chromium (tests/appgap1_sample_map_browser.js): at 1280 px light (split) and 390 px dark (Chat | Map), the sample's
path with the map read at each stop, axe-core on the map, nothing sideways, no request to the build endpoint.
Screenshots: set APPGAP1_SHOTS to a folder to keep them.
"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

pytest.importorskip("jwt")
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

import ap1_support as s  # noqa: E402
from fabric_backend import guided_app, guided_studio, start_flow as sf, studio_sample as S  # noqa: E402

TESTS = Path(__file__).parent
ROOT = TESTS.parent
STUDIO_JS = ROOT / "fabric_backend" / "static" / "studio" / "studio.js"
STUDIO_CSS = ROOT / "fabric_backend" / "static" / "studio" / "studio.css"
PROPOSED = "rel:orders.ship_to_id>addresses"
ACCEPT = {"decisions": [{"item": PROPOSED, "review": "accepted", "reason": "decided on the start card"}]}


def _by_id(st):
    return {x["id"]: x for x in st["stages"]}


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv(guided_studio.ENV, "1")
    guided_studio.STUDIO.clear()
    yield
    guided_studio.STUDIO.clear()


def test_the_sample_check_fills_the_map_with_the_chats_counts(on):
    out = sf._sample("check", {})
    S.saw("sid-a", "", None, out)
    st = guided_studio.state("sid-a", "who")
    by = _by_id(st)
    assert st["sample"] is True
    assert by["plan"]["status"] == "checked" and by["plan"]["line"] == "Keys 6 of 6 hold. Links 6 of 6 hold, 1 to decide."   # MAPCOUNT1
    assert by["decisions"]["status"] == "waits" and by["decisions"]["line"].startswith("1 waits for you.")
    assert [d["id"] for d in st["decisions"]["open"]] == [PROPOSED] and st["decisions"]["questions"] == []
    assert by["dry_runs"]["status"] == "not_started"
    assert by["built"]["next"] is None and by["built"]["why"] == S.BUILT_WHY
    assert by["lineage"]["next"] is None and by["lineage"]["why"] == S.LINEAGE_WHY
    edge = next(e for e in st["graph"]["edges"] if e["id"] == PROPOSED)
    assert edge["check"] == "not_checked" and edge.get("open") is True and edge["rule"] == "R5"


def test_a_decision_and_the_dry_run_move_the_map_on(on):
    S.saw("sid-b", "dry_run", ACCEPT, sf._sample("dry_run", ACCEPT, run=True))
    st = guided_studio.state("sid-b", "who")
    by = _by_id(st)
    assert by["decisions"]["status"] == "checked" and st["decisions"]["made"][0]["id"] == PROPOSED
    assert by["dry_runs"]["status"] == "dry_run_ready" and by["dry_runs"]["line"] == "3 items, 3 new"
    assert [(c["name"], c["kind"], c["badge"]) for c in st["dry_runs"]] == [
        ("shop_pipeline", "pipeline", "Sample"), ("shop_model", "semantic_model", "Sample"), ("shop_agent", "data_agent", "Sample")]
    assert all("ref" not in c for c in st["dry_runs"])            # nothing to fetch: the sample has no definition text
    assert by["built"]["next"] is None                            # Create is not offered on the sample
    assert st["state_id"] != guided_studio.state("sid-b-none", "who").get("state_id")


def test_the_same_inputs_give_the_same_state_and_a_step_on_your_own_data_drops_the_shop(on):
    S.saw("sid-c", "", None, sf._sample("check", {}))
    assert guided_studio.state("sid-c", "who") == guided_studio.state("sid-c", "who")
    S.drop("sid-c")
    st = guided_studio.state("sid-c", "who")
    assert "sample" not in st and all(x["status"] == "not_started" for x in st["stages"])


def test_with_the_switch_off_nothing_is_kept(monkeypatch):
    monkeypatch.delenv(guided_studio.ENV, raising=False)
    guided_studio.STUDIO.clear()
    S.saw("sid-d", "", None, sf._sample("check", {}))
    assert S.held("sid-d") is None and len(guided_studio.STUDIO) == 0


def test_an_error_keeps_nothing(on):
    S.saw("sid-e", "", None, {"error": "boom"})
    assert S.held("sid-e") is None


def test_the_kept_entry_holds_no_row_value_only_decisions_and_item_names(on):
    S.saw("sid-f", "dry_run", ACCEPT, sf._sample("dry_run", ACCEPT, run=True))
    kept = S.held("sid-f")
    assert set(kept) == {"decisions", "cards", "at"}
    assert {k for c in kept["cards"] for k in c} == {"kind", "name", "type", "action", "badge", "words"}


def _signed_in(monkeypatch, view=True):
    if view:
        monkeypatch.setenv(guided_studio.ENV, "1")
    else:
        monkeypatch.delenv(guided_studio.ENV, raising=False)
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    hosted, auth, fake = s.entra_app(monkeypatch, (priv, priv.public_key()))
    s.data(monkeypatch)
    guided_app.LAST.clear()
    guided_app.SAMPLE.clear()
    guided_studio.STUDIO.clear()
    c = TestClient(hosted, base_url=s.ORIGIN, follow_redirects=False)
    s.sign_in(c, fake, s.tok(priv))
    return c


def _studio(c):
    return c.post("/app/api/studio", json={"action": "state"}, headers={"Origin": s.ORIGIN}).json()


def test_through_the_routes_the_sample_fills_the_map_and_your_own_data_empties_it(monkeypatch):
    c = _signed_in(monkeypatch)
    assert all(x["status"] == "not_started" for x in _studio(c)["stages"])
    v = s.step(c, {"sample": True}).json()
    assert v["say"] == "7 tables, 6 links, 1 needs you."
    st = _studio(c)
    assert st["sample"] is True and _by_id(st)["decisions"]["status"] == "waits"
    v = s.step(c, {"sample": True, "step": "dry_run"}).json()
    assert v["stage"] in ("dry_run", "create") and _by_id(_studio(c))["dry_runs"]["status"] == "dry_run_ready"
    s.step(c, {})                                                 # "Use my own Fabric": the first step on your data
    st = _studio(c)
    assert "sample" not in st and all(x["status"] == "not_started" for x in st["stages"])


def test_with_the_view_off_the_sample_steps_answer_as_before(monkeypatch):
    c = _signed_in(monkeypatch, view=False)
    off = s.step(c, {"sample": True}).json()
    assert len(guided_studio.STUDIO) == 0
    monkeypatch.setenv(guided_studio.ENV, "1")
    assert s.step(c, {"sample": True}).json() == off               # the step's own answer is the same with the view on
    assert len(guided_studio.STUDIO) == 1


def test_the_view_marks_the_current_stage_by_a_fixed_rule_and_says_the_sample():
    js = STUDIO_JS.read_text(encoding="utf-8")
    body = js[js.index("function currentStage(st)"):js.index("function draw(st)")]
    assert "s.status !== 'not_started'" in body and "prefers-reduced-motion: reduce" in body
    assert "setAttribute('aria-current', 'step')" in js and "el('span', 'studio-now', 'Now')" in js
    assert "if (st.sample) when.textContent = 'The sample shop: counted on its synthetic rows, not your Fabric.';" in js
    css = STUDIO_CSS.read_text(encoding="utf-8")
    assert ".studio-stage.is-current { box-shadow: 0 0 0 3px var(--studio-stage-ink) }" in css
    rule = css[css.index(".studio-now {"):css.index("}", css.index(".studio-now {"))]
    assert "#" not in rule and "rgb" not in rule                  # the stage's own tokens, no new colour


def test_the_drawing_draws_names_as_text_and_counts_nothing():
    js = STUDIO_JS.read_text(encoding="utf-8")
    body = js[js.index("function drawGraph(st, cur)"):js.index("// APPGAP1: the stage the chat has reached")]
    assert "innerHTML" not in body and "tx.textContent = " in body and "t.textContent = " in body
    assert "e.review !== 'rejected'" in body and "GRAPH_MAX = 24" in js
    assert "fetch(" not in body and "post(" not in body                     # draws the state it was given, reads nothing
    css = STUDIO_CSS.read_text(encoding="utf-8")
    part = css[css.index(".studio-graph { margin"):css.index("@media (forced-colors: active) {", css.index(".studio-graph { margin"))]
    assert "#" not in part.replace("#studio", "") and "rgb" not in part     # the view's own tokens only
    assert ".studio-graph-svg .g-edge.g-open { stroke: var(--studio-warning); stroke-dasharray: 6 4 }" in css


# ------------------------------------------------------------------ in Chromium ----------------------------------------

import test_vl4c_studio_view as vl4c  # noqa: E402
from live_server import ThreadServer  # noqa: E402


@pytest.fixture(scope="module")
def served():
    if not vl4c._browser_ready():
        if os.environ.get("CI"):
            pytest.fail("APPGAP1: Chromium did not start in CI")
        pytest.skip("Chromium (playwright) is not available here; CI runs this test")
    if not vl4c.AXE_JS.is_file():
        if os.environ.get("CI"):
            pytest.fail("APPGAP1: the pinned axe-core is not installed")
        pytest.skip("the pinned axe-core is not installed")
    mp = pytest.MonkeyPatch()
    for name in (guided_studio.ENV, guided_studio.SPLIT_ENV):
        mp.setenv(name, "1")
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    app, auth, fake = s.entra_app(mp, (priv, priv.public_key()))
    s.data(mp)
    token = s.tok(priv)

    def redeem(url, data):
        fake.codes[data.get("code")] = token
        return s.FakeEntra.post(fake, url, data)
    mp.setattr(guided_app.App, "_entra_post", lambda self, data: redeem(None, data))
    srv = ThreadServer(app, log_level="warning", lifespan="on")
    try:
        port = srv.start()
    except BaseException:
        mp.undo()
        raise
    try:
        yield {"origin": f"http://localhost:{port}"}
    finally:
        srv.stop()
        mp.undo()
        guided_app.SESSIONS.clear()


RUNS = [("1280", 1280, 900, "light"), ("1440", 1440, 900, "dark"), ("390", 390, 844, "dark")]


@pytest.fixture(scope="module", params=RUNS, ids=[f"{r[0]}-{r[3]}" for r in RUNS])
def run(request, served):
    name, w, h, scheme = request.param
    guided_app.LAST.clear()
    guided_app.SAMPLE.clear()
    shots = os.environ.get("APPGAP1_SHOTS", "")
    prefix = str(Path(shots) / f"APPGAP1-{name}-{scheme}") if shots else ""
    if shots:
        Path(shots).mkdir(parents=True, exist_ok=True)
    r = subprocess.run(["node", str(TESTS / "appgap1_sample_map_browser.js"), served["origin"], str(w), str(h), scheme,
                        str(vl4c.AXE_JS), prefix], capture_output=True, text=True, timeout=300, cwd=ROOT)
    assert r.returncode == 0, r.stderr[-4000:]
    out = json.loads(r.stdout)
    out["width"] = w
    return out


def test_browser_the_map_follows_the_sample_shop(run):
    assert run["errors"] == []
    assert run["split"] is (run["width"] >= 1100)
    check, decided, dry = run["stops"]["check"], run["stops"]["decided"], run["stops"]["dry run"]
    assert check["stages"]["plan"] == "checked" and check["stages"]["decisions"] == "waits"
    assert check["when"] == "The sample shop: counted on its synthetic rows, not your Fabric."
    assert decided["stages"]["decisions"] == "checked" and decided["stages"]["dry_runs"] == "not_started"
    assert dry["stages"]["dry_runs"] == "dry_run_ready" and dry["stages"]["built"] == "not_started"
    assert run["builds"] == 0


def test_browser_the_stage_the_chat_reached_is_marked_now_and_in_view(run):
    want = {"check": "decisions", "decided": "decisions", "dry run": "dry_runs"}
    for where, stage in want.items():
        got = run["stops"][where]
        assert (got["now"], got["nowCurrent"], got["nowTag"]) == (stage, "step", "Now"), where
        if where == "dry run":
            assert got["nowVisible"] is True, where
        else:                                                       # PR 2: at Check and Decide the drawing comes into view
            assert got["graphVisible"] is True, where


def test_browser_your_own_fabric_empties_the_map(run):
    mine = run["stops"]["mine"]
    assert set(mine["stages"].values()) == {"not_started"} and mine["now"] is None


def test_browser_no_axe_violation_on_the_map_and_nothing_sideways(run):
    assert run["violations"] == []
    assert run["overflow"] <= 0


def test_browser_the_drawn_map_has_a_box_per_table_and_a_line_per_link(run):
    """APPGAP1 PR 2: one box per table, one line per link that is not rejected, each line's look by its check; the open
    link is thicker while Decide asks about it, and holds no longer waits once accepted."""
    check, decided = run["stops"]["check"]["graph"], run["stops"]["decided"]["graph"]
    assert check["boxes"] == 7 and sorted(check["names"]) == sorted(
        ["addresses", "audit_log", "categories", "customers", "order_items", "orders", "products"])
    looks = sorted(c.replace("g-edge ", "") for c in check["edges"])
    assert looks == ["g-open is-asked"] + ["g-pass"] * 6
    assert check["caption"] == "Tables and links7 tables, 6 links that hold, 1 that waits for you."
    assert check["label"] == "Drawn map: 7 tables, 6 links that hold, 1 that waits for you."
    assert check["legend"] == ["holds", "waits for you"] and check["html"] == -1
    assert sorted(c.replace("g-edge ", "") for c in decided["edges"]) == ["g-decided"] + ["g-pass"] * 6   # MAPCOUNT1: accepted by you
    assert run["stops"]["mine"]["graph"] is None                    # nothing read on your own data yet: no drawing
    if run["width"] >= 1100:
        assert check["scrolls"] is False                            # the shop fits beside the chat


def test_browser_decides_answers_are_in_view_and_the_phone_keeps_its_tabs(run):
    """APPGAP1 PR 3: the waiting card's Accept is inside the chat log's visible part (it was cut off at 1440x900); below
    1100 px, scrolled down a long chat, the view's tabs stay under the site's header and the chat's head stays under
    them, not over them."""
    assert run["decideOpts"] == {"inLog": True, "aboveInput": True}
    if run["width"] < 1100:
        st = run["sticky"]
        assert st["scrolled"] > 200
        assert st["barTop"] == 80                                        # under the site's sticky header (site.css)
        assert abs(st["headTop"] - st["barBottom"]) <= 1                 # the chat's head right under the tabs
        assert run["mapFromBelow"] == {"below": True, "seen": True}      # a tab pressed far down shows its view's top


def test_the_tabs_are_sticky_only_below_the_split_and_measured():
    css = STUDIO_CSS.read_text(encoding="utf-8")
    part = css[css.index("/* APPGAP1 PR 3"):css.index(".app-chat[hidden], .studio[hidden]")]
    assert "@media (max-width: 1099px)" in part and ".studio-bar:not([hidden]) { position: sticky; top: 0;" in part
    assert ".app-chat > .app-head { top: calc(80px + var(--studio-bar-h, 0px)) }" in part
    js = STUDIO_JS.read_text(encoding="utf-8")
    assert "setProperty('--studio-bar-h', b + 'px')" in js and "'--studio-pad-h'" in js
    app = (ROOT / "fabric_backend" / "static" / "app.js").read_text(encoding="utf-8")
    assert "var opts = log.querySelector('li:last-child .app-dec:not(.folded) .app-dec-opts');\n    if (opts) scrollDown(opts);" in app
