"""Round APOPEN1 (22 December 2026): /app for everyone, Create as in the MCP server, an organisation's limits.

The founder's decision: "/app can be used by everyone, and everything after the dry run can be done the same way as in
the MCP server and the workload", with no step of the operator's per organisation. So:
  1. KRUSGRAPH_APP_OPEN unset means open; off (0, false, no) closes it to everyone but KRUSGRAPH_APP_TENANTS; the
     emergency block (KRUSGRAPH_BLOCKED_TENANTS) still ends a tenant's sessions; the site's words follow the switch.
  2. A write's licence is server.create_gate for the MCP tool of each item it builds (the workload's own map).
  3. SEC2's open decision D4: an organisation's bucket and caps on the calls in flight, per tenant and in all, each
     answering rate_limited with retry_after as the MCP tools do.
Invented tenant ids only; nothing reaches Fabric, Entra or Azure.
"""
from __future__ import annotations

import json
import time

import pytest

from fabric_backend import guided_app, server, workload_api as W

pytest.importorskip("jwt")
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

import ap1_support as A  # noqa: E402

NEW = "0e0e0e0e-1111-2222-3333-000000000001"          # invented: an organisation nobody listed
OTHER = "0e0e0e0e-1111-2222-3333-000000000002"        # invented: a second one


@pytest.fixture(scope="module")
def keys():
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return priv, priv.public_key()


@pytest.fixture
def made(monkeypatch):
    """Every App built in the test, with a step that reads nothing (no Fabric)."""
    out = []
    real = guided_app.App.__init__

    def init(self, *a, **k):
        real(self, *a, **k)
        self.run = lambda tokens, args: {"stage": "workspace", "actions": []}
        out.append(self)
    monkeypatch.setattr(guided_app.App, "__init__", init)
    return out


def _app(monkeypatch, keys, tenants=None):
    """The hosted app with KRUSGRAPH_APP_OPEN unset (the default) and, unless given, no list."""
    app, _, fake = A.entra_app(monkeypatch, keys, tenants=tenants, open_all=True)
    monkeypatch.delenv(guided_app.OPEN_ENV, raising=False)
    monkeypatch.delenv("KRUSGRAPH_BLOCKED_TENANTS", raising=False)
    return TestClient(app, base_url=A.ORIGIN, follow_redirects=False), fake


def _session(c, fake, tid: str, oid: str = "person-1", code: str = "c1") -> str:
    r = A.sign_in(c, fake, A.tok(keys_holder[0], tid=tid, oid=oid), code)
    assert r.status_code == 302 and r.headers["location"] == guided_app.PATH, r.status_code
    sid = c.cookies.get(guided_app.SESSION_COOKIE)
    c.cookies.clear()
    return sid


keys_holder: list = []


@pytest.fixture(autouse=True)
def _keys(keys):
    keys_holder[:] = [keys[0]]
    yield
    guided_app.SESSIONS.clear()


def _as(c, sid: str):
    c.cookies.clear()
    c.cookies.set(guided_app.SESSION_COOKIE, sid)
    return c


# ------------------------------------------------------------------ 1. open by default ---------------------------------

def test_a_new_organisation_signs_in_with_nothing_set(monkeypatch, keys, made):
    c, fake = _app(monkeypatch, keys)
    with c:
        assert c.get(guided_app.LOGIN).status_code == 302                 # the page is up with no list and no switch
        sid = _session(c, fake, NEW)
        assert _as(c, sid).get(guided_app.PATH).status_code == 200
        assert A.step(_as(c, sid), {}).status_code == 200


@pytest.mark.parametrize("value", ["off", "0", "false", "no", "OFF"])
def test_off_closes_it_again_to_everyone_but_the_list(monkeypatch, keys, made, value):
    c, fake = _app(monkeypatch, keys, tenants=A.TID)
    monkeypatch.setenv(guided_app.OPEN_ENV, value)
    with c:
        r = A.sign_in(c, fake, A.tok(keys[0], tid=NEW), "c1")
        assert r.status_code == 404 and not c.cookies.get(guided_app.SESSION_COOKIE)
        c.cookies.clear()
        assert A.sign_in(c, fake, A.tok(keys[0], tid=A.TID), "c2").status_code == 302


def test_off_and_no_list_is_the_sites_404(monkeypatch, keys, made):
    c, _ = _app(monkeypatch, keys)
    monkeypatch.setenv(guided_app.OPEN_ENV, "off")
    with c:
        assert c.get(guided_app.LOGIN).status_code == 404


def test_closing_it_ends_the_sessions_of_tenants_not_on_the_list(monkeypatch, keys, made):
    c, fake = _app(monkeypatch, keys)
    with c:
        sid = _session(c, fake, NEW)
        monkeypatch.setenv(guided_app.ENV, A.TID)                          # the list keeps the page up
        monkeypatch.setenv(guided_app.OPEN_ENV, "off")
        assert A.step(_as(c, sid), {}).status_code == 401


def test_the_block_list_still_ends_a_tenants_sessions(monkeypatch, keys, made):
    c, fake = _app(monkeypatch, keys)
    with c:
        sid = _session(c, fake, NEW)
        keep = _session(c, fake, OTHER, code="c2")
        monkeypatch.setenv("KRUSGRAPH_BLOCKED_TENANTS", NEW)
        assert A.step(_as(c, sid), {}).status_code == 401
        assert A.step(_as(c, keep), {}).status_code == 200


def test_a_personal_microsoft_account_is_still_never_admitted(monkeypatch):
    from fabric_backend.marketplace import MSA_TENANT
    monkeypatch.delenv(guided_app.OPEN_ENV, raising=False)
    monkeypatch.delenv(guided_app.ENV, raising=False)
    assert guided_app.admitted(NEW) == "read"
    assert guided_app.admitted(MSA_TENANT) == "" and guided_app.admitted("not-a-guid") == ""


def test_the_sites_words_follow_the_default(monkeypatch):
    from fabric_backend import marketplace, ways_in
    monkeypatch.delenv(guided_app.OPEN_ENV, raising=False)
    assert ways_in.app_open() and marketplace.app_way_on()
    assert ways_in.app_line().startswith(ways_in.OPEN_LINE) and ways_in.app_short() == ways_in.SHORT_ON
    monkeypatch.setenv(guided_app.OPEN_ENV, "off")
    assert not ways_in.app_open() and not marketplace.app_way_on()
    assert ways_in.app_line() == ways_in.CLOSED_LINE and ways_in.app_short() == ways_in.SHORT_OFF


# ------------------------------------------------------------------ 2. Create decided as the MCP tools decide ------------

def test_every_item_kind_of_app_has_its_mcp_tool_in_the_workloads_map():
    from fabric_backend import guided_build as B
    for kind, _ in B.OUTPUTS + B.OUTPUTS_STUDIO:
        tool = W.KINDS[kind]["tool"]
        assert guided_app.app_tools((kind,)) == (tool,)
        assert callable(getattr(server, tool)), tool
    assert guided_app.app_tools(()) == (guided_app.APP_TOOL,) == guided_app.app_tools(("no-such-kind",))
    assert guided_app.app_tools(("report", "report", "graphql")) == ("create_report", "create_backend")


ENT_ENV = ("KRUSGRAPH_TRIAL", "KRUSGRAPH_MARKETPLACE", "KRUSGRAPH_ENTITLED_TENANTS", "KRUSGRAPH_ENTITLEMENTS_SOURCE",
           "KRUSGRAPH_APP_TENANTS")


@pytest.fixture
def entitlements_only(monkeypatch):
    """The paid-feature check without Marketplace: create_backend free, the other creating tools paid ("create")."""
    for k in ENT_ENV:
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("KRUSGRAPH_ENTITLEMENTS", "1")
    monkeypatch.setattr(server, "limiter", None)
    return monkeypatch


def _mcp_allows(monkeypatch, tool: str, tid: str) -> bool:
    def fn(workspace: str = "", dry_run: bool = True, ctx=None) -> str:
        return json.dumps({"created": True})
    monkeypatch.setattr(server, "_identity", lambda ctx: {"tid": tid, "oid": "person-1"})
    out = json.loads(server._instrumented(fn, tool)(workspace="w", dry_run=False))
    return bool(out.get("created"))


@pytest.mark.parametrize("entitled", [False, True])
def test_each_item_is_decided_as_its_mcp_creating_tool(entitlements_only, entitled):
    if entitled:
        entitlements_only.setenv("KRUSGRAPH_ENTITLED_TENANTS", json.dumps({NEW: ["create"]}))
    from fabric_backend import guided_build as B
    for kind, _ in B.OUTPUTS + B.OUTPUTS_STUDIO:
        tool = W.KINDS[kind]["tool"]
        app = guided_app.write_refusal(NEW, "person-1", (kind,)) is None
        assert app == _mcp_allows(entitlements_only, tool, NEW), (kind, entitled)
    # before APOPEN1 /app asked for create_backend only, which is free here: a paid item went through to the inner call
    assert (guided_app.write_refusal(NEW, "person-1", ("graphql",)) is None) is True
    one_paid = guided_app.write_refusal(NEW, "person-1", ("graphql", "semantic_model"))
    assert (one_paid is None) is entitled
    if one_paid is not None:
        assert one_paid["kind"] == "upgrade" and one_paid["upgrade_url"].endswith("/pricing")
        assert one_paid["error"].endswith("Nothing was created or changed.")
        assert one_paid["hint"].startswith("Finding the relationships in your data stays free")


def test_with_the_trial_the_decision_is_asked_once(monkeypatch):
    from fabric_backend import billing
    monkeypatch.setattr(billing, "enabled", lambda: True)
    monkeypatch.delenv(guided_app.ENV, raising=False)
    asked = []
    monkeypatch.setattr(server, "create_gate", lambda tool, *a, **k: (asked.append(tool), (None, None))[1])
    assert guided_app.write_refusal(NEW, "person-1", ("silver_notebook", "report", "semantic_model")) is None
    assert asked == [guided_app.APP_TOOL]                                   # billing.decide records each call it gets


def test_the_build_gate_names_the_items_of_the_confirmed_dry_run(monkeypatch):
    from fabric_backend import guided_build as B
    sid = "apopen1-session"
    B.BUILDS.put(sid, {"created": [], "dry": {"items": [{"kind": "silver_notebook"}, {"kind": "report"}]}},
                 time.time() + 60)
    try:
        assert guided_app.App._kinds(sid, "confirm", {}) == ("silver_notebook", "report")
        assert guided_app.App._kinds(sid, "create", {"kind": "report"}) == ("report",)
        assert guided_app.App._kinds(sid, "create", {"kind": 3}) == ()
        assert guided_app.App._kinds(sid, "shortcuts_create", {}) == ()
        assert guided_app.App._kinds("no-such-session", "confirm", {}) == ()
    finally:
        B.BUILDS.drop(sid)


def test_the_gate_passes_the_kinds_to_write_refusal(monkeypatch):
    seen = []
    monkeypatch.setattr(guided_app, "write_refusal", lambda tid, oid, kinds=(): seen.append(kinds) or
                        {"error": "no", "kind": "upgrade", "hint": "h"})
    with pytest.raises(guided_app.WriteRefused) as e:
        guided_app.App._gate({"tid": NEW, "oid": "o"}, "create", ("report",))()
    assert seen == [("report",)] and e.value.answer["kind"] == "upgrade"


# ------------------------------------------------------------------ 3. the organisation's limits (SEC2 D4) ---------------

def test_the_defaults_are_named_and_sensible():
    from fabric_backend.limits import parse
    assert parse(guided_app.ORG_RATE) == [(600, 60), (12000, 3600)]
    assert guided_app.INFLIGHT_TENANT < guided_app.INFLIGHT_TOTAL
    assert guided_app.INFLIGHT_TOTAL >= guided_app.APP_THREADS and guided_app.INFLIGHT_RETRY >= 1


def test_people_of_one_organisation_share_its_bucket_and_others_keep_theirs(monkeypatch, keys, made):
    monkeypatch.setenv(guided_app.ORG_RATE_ENV, "3/minute")
    c, fake = _app(monkeypatch, keys)
    with c:
        one, two = _session(c, fake, NEW, "person-1", "c1"), _session(c, fake, NEW, "person-2", "c2")
        other = _session(c, fake, OTHER, "person-3", "c3")
        assert [A.step(_as(c, one), {}).status_code for _ in range(2)] == [200, 200]
        assert A.step(_as(c, two), {}).status_code == 200
        r = A.step(_as(c, two), {})                                         # a new person, the organisation's 4th
        assert r.status_code == 429
        body = r.json()
        assert body["kind"] == "rate_limited" and isinstance(body["retry_after"], int) and body["retry_after"] >= 1
        assert "your organisation" in body["error"] and body["hint"].startswith("Try again in")
        assert A.step(_as(c, other), {}).status_code == 200                  # another organisation: its own bucket


def test_a_persons_limit_answers_with_retry_after_as_mcp(monkeypatch, keys, made):
    from fabric_backend.limits import Limiter, parse
    c, fake = _app(monkeypatch, keys)
    with c:
        sid = _session(c, fake, NEW)
        made[-1].step_limit = Limiter(parse("1/minute"), [])
        assert A.step(_as(c, sid), {}).status_code == 200
        r = A.step(_as(c, sid), {})
        assert r.status_code == 429 and r.json()["kind"] == "rate_limited" and r.json()["retry_after"] >= 1
        assert "your account" in r.json()["error"]


def test_a_bad_override_stops_the_app_at_startup(monkeypatch, keys):
    for env, bad in ((guided_app.ORG_RATE_ENV, "lots"), (guided_app.INFLIGHT_TENANT_ENV, "0"),
                     (guided_app.INFLIGHT_TOTAL_ENV, "many")):
        monkeypatch.setenv(env, bad)
        with pytest.raises(ValueError):
            A.entra_app(monkeypatch, keys)
        monkeypatch.delenv(env)


def test_the_overrides_are_read(monkeypatch, keys, made):
    monkeypatch.setenv(guided_app.INFLIGHT_TENANT_ENV, "2")
    monkeypatch.setenv(guided_app.INFLIGHT_TOTAL_ENV, "5")
    _app(monkeypatch, keys)
    assert (made[-1].inflight.per_tenant, made[-1].inflight.total) == (2, 5)


def test_inflight_counts_per_tenant_and_in_all():
    f = guided_app.InFlight(2, 3)
    assert f.enter(NEW) is None and f.enter(NEW) is None
    no = f.enter(NEW)
    assert no["kind"] == "rate_limited" and no["retry_after"] == guided_app.INFLIGHT_RETRY and "your organisation" in no["error"]
    assert f.enter(OTHER) is None                                           # 3 in all
    full = f.enter("0e0e0e0e-1111-2222-3333-000000000003")
    assert full["kind"] == "rate_limited" and "everyone" in full["error"]
    f.leave(NEW)
    assert f.running(NEW) == 1 and f.running() == 2 and f.enter(OTHER) is None
    for t in (NEW, OTHER, OTHER):
        f.leave(t)
    assert f.running() == 0 and f._by == {}
    f.leave(NEW)                                                            # never below zero
    assert f.running() == 0


def test_a_call_over_the_tenants_cap_runs_nothing_and_says_when_to_come_back(monkeypatch, keys, made):
    c, fake = _app(monkeypatch, keys)
    ran = []
    with c:
        sid, other = _session(c, fake, NEW), _session(c, fake, OTHER, "person-2", "c2")
        app = made[-1]
        app.run = lambda tokens, args: ran.append(1) or {"stage": "workspace", "actions": []}
        for _ in range(app.inflight.per_tenant):
            assert app.inflight.enter(NEW) is None                          # the organisation's calls still running
        r = A.step(_as(c, sid), {})
        assert r.status_code == 429 and r.json()["kind"] == "rate_limited" and ran == []
        assert r.headers["Retry-After"] == str(guided_app.INFLIGHT_RETRY) and r.headers["Cache-Control"] == "no-store"
        assert A.step(_as(c, other), {}).status_code == 200 and ran == [1]  # another organisation is not held up
        app.inflight.leave(NEW)
        assert A.step(_as(c, sid), {}).status_code == 200
        for _ in range(app.inflight.per_tenant - 1):
            app.inflight.leave(NEW)
    assert app.inflight.running() == 0                                      # every call gave its place back


def test_a_call_that_fails_gives_its_place_back(monkeypatch, keys, made):
    c, fake = _app(monkeypatch, keys)
    with TestClient(c.app, base_url=A.ORIGIN, follow_redirects=False, raise_server_exceptions=False) as c2:
        sid = _session(c2, fake, NEW)
        app = made[-1]

        def boom(tokens, args):
            raise RuntimeError("boom")
        app.run = boom
        assert A.step(_as(c2, sid), {}).status_code == 500
    assert app.inflight.running() == 0


def test_without_a_session_no_place_is_taken(monkeypatch, keys, made):
    c, _ = _app(monkeypatch, keys)
    with c:
        assert A.step(c, {}).status_code == 401
        for path in (guided_app.BUILD, guided_app.CARE):
            assert c.post(path, content="{}", headers={"Origin": A.ORIGIN, "Content-Type": "application/json"}).status_code == 401
    assert made[-1].inflight.running() == 0


# ------------------------------------------------------------------ 4. tenants the workload or MCP server already allow ---

@pytest.fixture
def closed(monkeypatch):
    """The switch off, no /app list, no other list, no subscriptions."""
    from fabric_backend import tenant_access
    monkeypatch.setenv(guided_app.OPEN_ENV, "off")
    for k in (guided_app.ENV, tenant_access.WORKLOAD_LIST_ENV, tenant_access.BLOCK_ENV):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(tenant_access, "subscribed", lambda tid, *a, **k: False)
    return monkeypatch


class Cfg:
    allowed_tenants: set = set()


def test_a_tenant_the_workload_allows_is_admitted_with_the_switch_off(closed):
    from fabric_backend import tenant_access
    assert guided_app.admitted(NEW) == ""
    closed.setenv(tenant_access.WORKLOAD_LIST_ENV, f"{OTHER}, {NEW.upper()}")
    assert guided_app.admitted(NEW) == "known" and guided_app.admitted(OTHER) == "known"
    assert guided_app.admitted("0e0e0e0e-1111-2222-3333-000000000009") == ""


def test_a_tenant_the_mcp_server_allows_is_admitted_with_the_switch_off(closed):
    cfg = Cfg()
    cfg.allowed_tenants = {NEW}
    assert guided_app.admitted(NEW, cfg) == "known" and guided_app.admitted(OTHER, cfg) == ""
    assert guided_app.known_tenants(cfg) == frozenset({NEW})


def test_a_marketplace_subscriber_is_admitted_with_the_switch_off(closed):
    from fabric_backend import tenant_access
    closed.setattr(tenant_access, "subscribed", lambda tid, *a, **k: tid == NEW)
    assert guided_app.admitted(NEW) == "known" and guided_app.admitted(OTHER) == ""


def test_the_block_list_wins_over_every_list_and_the_switch(closed):
    from fabric_backend import tenant_access
    cfg = Cfg()
    cfg.allowed_tenants = {NEW}
    closed.setenv(tenant_access.WORKLOAD_LIST_ENV, NEW)
    closed.setenv(guided_app.ENV, NEW)
    closed.setattr(tenant_access, "subscribed", lambda tid, *a, **k: True)
    closed.setenv(tenant_access.BLOCK_ENV, NEW)
    assert guided_app.admitted(NEW, cfg) == ""
    closed.delenv(guided_app.OPEN_ENV)
    assert guided_app.admitted(NEW, cfg) == "" and guided_app.admitted(OTHER, cfg) == "read"


def test_a_known_tenants_create_is_still_the_mcp_tools_decision(closed):
    from fabric_backend import tenant_access
    closed.setenv(tenant_access.WORKLOAD_LIST_ENV, NEW)
    for k in ("KRUSGRAPH_TRIAL", "KRUSGRAPH_ENTITLEMENTS"):
        closed.delenv(k, raising=False)
    assert guided_app.admitted(NEW) == "known"
    assert guided_app.write_refusal(NEW, "person-1", ("report",))["kind"] == "upgrade"   # not the /app list's free pass


def test_the_page_is_up_and_a_workload_tenant_signs_in_with_the_switch_off(monkeypatch, keys, made):
    from fabric_backend import tenant_access
    c, fake = _app(monkeypatch, keys)
    monkeypatch.setenv(guided_app.OPEN_ENV, "off")
    monkeypatch.setattr(tenant_access, "subscribed", lambda tid, *a, **k: False)
    monkeypatch.setattr("fabric_backend.marketplace.enabled", lambda: False)
    with c:
        assert c.get(guided_app.LOGIN).status_code == 404                  # nothing names anyone: the site's 404
        monkeypatch.setenv(tenant_access.WORKLOAD_LIST_ENV, NEW)
        sid = _session(c, fake, NEW)
        assert A.step(_as(c, sid), {}).status_code == 200
        c.cookies.clear()
        r = A.sign_in(c, fake, A.tok(keys[0], tid=OTHER), "c2")
        assert r.status_code == 404 and not c.cookies.get(guided_app.SESSION_COOKIE)
        monkeypatch.setenv(tenant_access.BLOCK_ENV, NEW)                    # the block list still wins
        assert A.step(_as(c, sid), {}).status_code == 401
