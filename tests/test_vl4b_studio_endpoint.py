"""Round VL4b (14 December 2026, experimental): the studio view's read endpoint, POST /app/api/studio (guided_studio.py,
guided_app.App.studio). The read side is AP1's doubles (tests/ap1_support.py: Entra, the synthetic SAP demo) and AP2's
in-memory Fabric (tests/ap2_support.py). Invented names and ids only.

Checked: with KRUSGRAPH_STUDIO_VIEW off the route is the site's own 404 for every method, and every page, the /app page,
the sitemap, robots.txt, llms.txt and the static assets are byte for byte what they are without the round's route and
hooks; nothing is kept for the view. With it on: each of AP1's locks (no allow-listed tenant, another tenant, Origin,
JSON, a session, the rate limit, the body size); the state is what the session already holds (empty, after Check,
after the dry run, after Create and Verify), with no Fabric call, no SQL query and no write to answer it; `unchanged`
when the digest is the same; a definition only by a reference of the current state; a second session cannot read the
first one's state; no token, tenant id or session id in any answer or log line; no row value and no personal-data value.
"""
from __future__ import annotations

import hashlib
import json
import time

import pytest

pytest.importorskip("jwt")
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

import ap1_support as s  # noqa: E402
import ap2_support as s2  # noqa: E402
from fabric_backend import flow_state, guided_app, guided_build, guided_studio, server, studio_state  # noqa: E402

CH = {"workspace": "demo", "source": "demo_lh", "schema": "dbo"}
BUILD = {"workspace": s2.BUILD_WS, "lakehouse": "build_lh"}
METHODS = ("GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS")


@pytest.fixture(scope="module")
def keys():
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return priv, priv.public_key()


def _client(monkeypatch, keys, studio: bool = True, tenants=s.TID):
    flow_state.clear()
    guided_build.BUILDS.clear()
    guided_studio.STUDIO.clear()
    if studio:
        monkeypatch.setenv(guided_studio.ENV, "1")
    else:
        monkeypatch.delenv(guided_studio.ENV, raising=False)
    a, auth, fake = s.entra_app(monkeypatch, keys, tenants)
    fabric = s2.data(monkeypatch)
    return a, fake, fabric


@pytest.fixture
def app(monkeypatch, keys):
    a, fake, fabric = _client(monkeypatch, keys)
    token = s.tok(keys[0])
    c = TestClient(a, base_url=s.ORIGIN, follow_redirects=False)
    c.__enter__()
    assert s.sign_in(c, fake, token).status_code == 302
    yield c, fabric, token, a, fake
    c.__exit__(None, None, None)


def studio(c, body: dict, **headers):
    h = {"Origin": s.ORIGIN, "Content-Type": "application/json", **headers}
    return c.post(guided_app.STUDIO, content=json.dumps(body), headers=h)


def build(c, body: dict):
    return c.post(guided_app.BUILD, content=json.dumps(body), headers={"Origin": s.ORIGIN, "Content-Type": "application/json"})


def dry(c):
    r = build(c, {"action": "dry_run", **CH, "target": BUILD})
    assert r.status_code == 200, r.text
    return r.json()


def create_all(c, v):
    got = build(c, {"action": "confirm", "token": v["token"], "names": [x["name"] for x in v["creates"]]}).json()
    for it in got["items"]:
        op = build(c, {"action": "create", "run": got["run"], "kind": it["kind"]}).json()
        for _ in range(200):
            if build(c, {"action": "state", "operation_id": op["operation_id"]}).json().get("status") == "done":
                break
            time.sleep(0.05)


def stage(st: dict, sid: str) -> dict:
    return next(x for x in st["stages"] if x["id"] == sid)


# ------------------------------------------------------------------ off: nothing changes ----------------------------

def _site(c) -> dict[str, bytes]:
    from fabric_backend.discovery import sitemap_paths
    from fabric_backend.pages import STATIC_DIR
    paths = sitemap_paths() + ["/sitemap.xml", "/robots.txt", "/llms.txt", "/docs.md", guided_app.PATH]
    paths += ["/static/" + p.name for p in sorted(STATIC_DIR.glob("*.js")) + sorted(STATIC_DIR.glob("*.css"))]
    out = {p: c.get(p, headers={"Accept": "text/html"}).content for p in paths}
    for m in METHODS:
        r = c.request(m, guided_app.STUDIO, headers={"Accept": "text/html", "Origin": s.ORIGIN,
                                                     "Content-Type": "application/json"}, content=b"{\"action\": \"state\"}")
        out[f"{m} studio"] = f"{r.status_code} {dict(r.headers).get('content-type')}".encode() + r.content
    return out


def test_off_the_route_is_the_sites_404_for_every_method(monkeypatch, keys):
    a, fake, _ = _client(monkeypatch, keys, studio=False)
    with TestClient(a, base_url=s.ORIGIN, follow_redirects=False) as c:
        assert s.sign_in(c, fake, s.tok(keys[0])).status_code == 302
        for m in METHODS:
            for accept in ("text/html", "application/json"):
                r = c.request(m, guided_app.STUDIO, headers={"Accept": accept, "Origin": s.ORIGIN, "Content-Type": "application/json"},
                              content=b"{\"action\": \"state\"}")
                other = c.request(m, "/app/api/no-such-address", headers={"Accept": accept, "Origin": s.ORIGIN,
                                                                         "Content-Type": "application/json"}, content=b"{}")
                assert r.status_code == other.status_code == 404, m
                assert r.text == other.text.replace("/app/api/no-such-address", guided_app.STUDIO)


def test_off_every_page_and_asset_is_byte_for_byte_what_it_is_without_the_round(monkeypatch, keys):
    a, fake, _ = _client(monkeypatch, keys, studio=False)
    with TestClient(a, base_url=s.ORIGIN, follow_redirects=False) as c:
        assert s.sign_in(c, fake, s.tok(keys[0])).status_code == 302
        off = _site(c)
        assert b"studio" not in off[guided_app.PATH]
    # the same site with the round's route and hooks taken out of the code path altogether
    monkeypatch.setattr(guided_app.App, "routes", lambda self, _r=guided_app.App.routes: [
        r for r in _r(self) if r.path != guided_app.STUDIO])
    monkeypatch.setattr(guided_studio, "saw_review", lambda rv: None)
    monkeypatch.setattr(guided_studio, "remember_dry", lambda sid, cards: None)
    monkeypatch.delenv("MCP_PUBLIC_URL")                       # server.Auth() reads the environment again
    a, fake, _ = _client(monkeypatch, keys, studio=False)
    with TestClient(a, base_url=s.ORIGIN, follow_redirects=False) as c:
        assert s.sign_in(c, fake, s.tok(keys[0])).status_code == 302
        without = _site(c)
    assert {k: hashlib.sha256(v).hexdigest() for k, v in off.items()} == \
           {k: hashlib.sha256(v).hexdigest() for k, v in without.items()}


def test_off_nothing_is_kept_for_the_view(monkeypatch, keys):
    a, fake, _ = _client(monkeypatch, keys, studio=False)
    with TestClient(a, base_url=s.ORIGIN, follow_redirects=False) as c:
        s.sign_in(c, fake, s.tok(keys[0]))
        s.step(c, {**CH, "step": "check"})
        dry(c)
        assert len(guided_studio.STUDIO) == 0
        assert all("studio" not in (guided_build.BUILDS.get(k) or {}) for k in list(guided_build.BUILDS._d))


def test_on_but_app_closed_is_the_sites_404(monkeypatch, keys):
    a, _, _ = _client(monkeypatch, keys, tenants=None)
    with TestClient(a, base_url=s.ORIGIN, follow_redirects=False) as c:
        r = studio(c, {"action": "state"})
        assert r.status_code == 404 and r.text == "not found"


# ------------------------------------------------------------------ on: AP1's locks -----------------------------------

def test_another_tenant_gets_no_session_and_no_state(monkeypatch, keys):
    a, fake, _ = _client(monkeypatch, keys)
    with TestClient(a, base_url=s.ORIGIN, follow_redirects=False) as c:
        r = s.sign_in(c, fake, s.tok(keys[0], tid=s.OTHER))
        assert r.status_code == 404
        assert not any(x.startswith(guided_app.SESSION_COOKIE + "=") for x in r.headers.get_list("set-cookie"))
        assert studio(c, {"action": "state"}).status_code == 401


def test_origin_json_session_size_and_rate_limit(app):
    c = app[0]
    assert studio(c, {"action": "state"}, Origin="https://evil.example").status_code == 403
    r = c.post(guided_app.STUDIO, content=json.dumps({"action": "state"}), headers={"Sec-Fetch-Site": "cross-site",
                                                                                     "Content-Type": "application/json"})
    assert r.status_code == 403                                     # no Origin, and the browser says cross-site
    r = c.post(guided_app.STUDIO, content=json.dumps({"action": "state"}), headers={"Origin": s.ORIGIN, "Content-Type": "text/plain"})
    assert r.status_code == 403
    assert studio(c, {"action": "state", "pad": "x" * 5000}).status_code == 400
    assert studio(c, {"action": "write"}).status_code == 400
    assert studio(c, {"action": "state", "product": ["x"]}).status_code == 400
    r = studio(c, {"action": "state"})
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store" and "noindex" in r.headers["x-robots-tag"]
    other = TestClient(app[3], base_url=s.ORIGIN, follow_redirects=False)            # no session
    assert studio(other, {"action": "state"}).status_code == 401
    got = [studio(c, {"action": "state"}).status_code for _ in range(70)]       # 60 a minute per session
    assert got[-1] == 429 and 200 in got


# ------------------------------------------------------------------ on: the state from what the session holds ---------

def test_empty_before_anything_is_read(app):
    st = studio(app[0], {"action": "state"}).json()
    assert st["format"] == studio_state.FORMAT and st["version"] == 2
    assert {x["status"] for x in st["stages"]} == {"not_started"}
    assert stage(st, "source")["next"]["action"] == "choose_data"


def test_after_check_the_plan_is_shown_without_a_second_read(app):
    c, fabric = app[0], app[1]
    s.step(c, {**CH, "step": "check"})
    queries = []
    orig = server._execute_factory
    server_calls = len(fabric.calls)
    try:
        server._execute_factory = lambda item, token: queries.append(1) or orig(item, token)
        st = studio(c, {"action": "state"}).json()
    finally:
        server._execute_factory = orig
    assert queries == [] and len(fabric.calls) == server_calls              # no SQL, no Fabric call, no write
    assert stage(st, "plan")["status"] in ("checked", "failed") and stage(st, "source")["status"] == "checked"
    assert stage(st, "dry_runs")["next"]["action"] == "dry_run"
    assert any(n["type"] == "table" for n in st["graph"]["nodes"])


def test_a_decision_shows_and_the_dry_run_gives_cards_with_references(app):
    c, fabric = app[0], app[1]
    s.step(c, {**CH, "step": "check"})
    item = "rel:sap_vbap.MANDT+VBELN>sap_vbak"
    s.step(c, {**CH, "step": "decide", "decide": {"item": item, "review": "accepted"}})
    v = dry(c)
    before = list(fabric.calls)
    st = studio(c, {"action": "state"}).json()
    assert fabric.calls == before
    assert {"id": item, "review": "accepted", "reason": "decided on the start card"} in st["decisions"]["made"]
    d = stage(st, "dry_runs")
    assert d["status"] == "dry_run_ready" and d["line"].startswith(f"{len(v['items'])} items")
    b = stage(st, "built")
    assert b["next"]["action"] == "create" and b["next"]["writes"] is True
    card = next(x for x in st["dry_runs"] if x.get("ref"))
    assert "definition" not in card
    got = studio(c, {"action": "definition", "ref": card["ref"]["id"], "state_id": st["state_id"]}).json()
    assert got["text"] and hashlib.sha256(got["text"].encode()).hexdigest()[:16] == card["ref"]["digest"]
    assert studio(c, {"action": "definition", "ref": card["ref"]["id"], "state_id": "state-old"}).json()["kind"] == "stale"
    assert studio(c, {"action": "definition", "ref": "def:nothing", "state_id": st["state_id"]}).json()["kind"] == "not_found"
    same = studio(c, {"action": "state", "since": st["state_id"]}).json()
    assert same == {"unchanged": True, "state_id": st["state_id"]}


def test_after_create_and_verify_built_and_read_back(app):
    c, fabric = app[0], app[1]
    create_all(c, dry(c))
    st = studio(c, {"action": "state"}).json()
    assert stage(st, "built")["status"] == "built" and stage(st, "read_back")["next"]["action"] == "verify"
    assert all(b["url"].startswith("https://app.fabric.microsoft.com/") for b in st["built"])
    assert build(c, {"action": "verify"}).status_code == 200
    writes = list(fabric.writes)
    st = studio(c, {"action": "state"}).json()
    assert fabric.writes == writes and not any(m == "DELETE" for m, _ in fabric.calls)
    r = stage(st, "read_back")
    assert r["status"] in ("verified", "drift", "built") and st["verify"]["status"] == "read"
    agent = [x for x in st["verify"]["items"] if x["kind"] == "data_agent"]
    assert agent and agent[0]["state"] == "not checked"


def test_a_second_session_cannot_read_the_first_ones_state(app, keys):
    c = app[0]
    s.step(c, {**CH, "step": "check"})
    dry(c)
    mine = studio(c, {"action": "state"}).json()
    assert stage(mine, "dry_runs")["status"] != "not_started"
    other = TestClient(app[3], base_url=s.ORIGIN, follow_redirects=False)
    assert s.sign_in(other, app[4], s.tok(keys[0], oid="person-2"), code="code-9").status_code == 302
    theirs = studio(other, {"action": "state"}).json()
    assert {x["status"] for x in theirs["stages"]} == {"not_started"}
    assert studio(c, {"action": "state", "product": "p-not-mine"}).json()["kind"] == "not_found"


def test_no_token_tenant_or_session_id_and_no_row_value(app, capsys):
    c, _, token, _, _ = app
    s.step(c, {**CH, "step": "check"})
    create_all(c, dry(c))
    build(c, {"action": "verify"})
    st = studio(c, {"action": "state"})
    sid = c.cookies.get(guided_app.SESSION_COOKIE)
    text = st.text + capsys.readouterr().out
    assert token not in text and s.TID not in text and "obo|" not in text and sid not in text and "person-1" not in text
    body = st.json()
    for n in body["graph"]["nodes"]:
        for p in n.get("personal") or []:
            assert set(p) == {"column", "rule"}
    from fabric_backend import sap_demo
    values = {str(v) for _, _, rows in sap_demo.tables().values() for r in rows for v in r if isinstance(v, str) and len(v) > 3}
    assert not [x for x in values if f'"{x}"' in st.text]
