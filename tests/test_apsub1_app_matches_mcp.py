"""Round APSUB1 (22 December 2026): /app's write decision is the MCP creating tools' own decision.

APMKT1 refused every /app write unless KRUSGRAPH_TRIAL=1. docs/MARKETPLACE-GO-LIVE.md phase B runs with
KRUSGRAPH_ENTITLEMENTS=1 and KRUSGRAPH_TRIAL=0, so a paying Marketplace subscriber could not create in /app at go-live.
Now guided_app.write_refusal asks server.create_gate, the function the MCP tools' wrapper (server._instrumented) asks.

The table below runs every combination of KRUSGRAPH_ENTITLEMENTS, KRUSGRAPH_TRIAL, KRUSGRAPH_MARKETPLACE, the tenant's
subscription, its trial and KRUSGRAPH_APP_TENANTS, and compares /app's answer with an MCP creating tool's (the real
wrapper around a double of create_backend, dry_run=false), each side in a fresh in-memory store. Rule:
  - a tenant on KRUSGRAPH_APP_TENANTS may write from /app, as before;
  - else, with the trial or the entitlements on, /app allows exactly when the MCP tool does, and refuses with kind upgrade;
  - else (dev or demo: neither on) /app refuses every write, as APMKT1 did, while the MCP tools are ungated.
Invented tenant ids only; nothing reaches Fabric, Entra or Azure.
"""
from __future__ import annotations

import itertools
import json

import pytest

from fabric_backend import billing, entitlements, guided_app, marketplace as mp, server

pytest.importorskip("jwt")
import test_apmkt1_app_for_subscribers as A  # noqa: E402 — APMKT1's sign-in helpers and doubles
from test_apmkt1_app_for_subscribers import calls, keys, world, _close_clients  # noqa: E402,F401 — its fixtures

TID = "0d0d0d0d-1111-2222-3333-000000000001"
OID = "person-0001"
OFFER = "https://marketplace.microsoft.com/product/example.krusgraph-test"
T0 = 1_790_000_000.0
DAY = 86400

ENV = ("KRUSGRAPH_ENTITLEMENTS", "KRUSGRAPH_TRIAL", "KRUSGRAPH_MARKETPLACE", "KRUSGRAPH_MARKETPLACE_OFFER_URL",
       "KRUSGRAPH_ENTITLED_TENANTS", "KRUSGRAPH_ENTITLEMENTS_SOURCE", "KRUSGRAPH_APP_TENANTS",
       "KRUSGRAPH_TRIAL_EXEMPT_TENANTS", "KRUSGRAPH_PUBLISHER_TENANT_ID", "KRUSGRAPH_MARKETPLACE_TENANT_ID",
       "KRUSGRAPH_PLAN_USER_CAPS", "KRUSGRAPH_FOUNDER_WEBHOOK_URL", "KRUSGRAPH_TENANT_BLOCK", "KRUSGRAPH_DEMO_CAPACITY_ID")


class Clock:
    def __init__(self, t=T0):
        self.t = t

    def __call__(self):
        return self.t


def fresh_world(sub: str, trial: str):
    """A new in-memory store: the tenant's subscription (none, active, suspended) and trial (new, running, ended)."""
    store = mp.MemoryStore()
    subs = mp.Subscriptions(store)
    clock = Clock()
    trials = billing.Trials(store, clock=clock, emit=lambda e: None, salt="test-salt-not-secret")
    mp.set_store(subs)
    billing.set_trials(trials)
    if trial in ("running", "ended"):
        trials.touch(TID, None, "mcp")
        clock.t = T0 + (10 if trial == "running" else 31) * DAY
    if sub != "none":
        subs.record(TID, "sub-0001", {"offer": "krusgraph", "plan": "a-plan",
                                      "status": "Subscribed" if sub == "active" else "Suspended"})


@pytest.fixture
def env(monkeypatch):
    for k in ENV:
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(server, "limiter", None)
    yield monkeypatch
    mp.set_store(None)
    billing.set_trials(None)


def mcp_tool():
    """The real wrapper of the MCP tools around a double of create_backend: the double never reaches Fabric."""
    def create_backend(workspace: str = "", source: str = "", dry_run: bool = True, ctx=None) -> str:
        return json.dumps({"created": True})
    return server._instrumented(create_backend, "create_backend")


def mcp_allows(monkeypatch) -> bool:
    monkeypatch.setattr(server, "_identity", lambda ctx: {"tid": TID, "oid": OID})
    out = json.loads(mcp_tool()(workspace="w", source="s", dry_run=False))
    if out.get("created"):
        return True
    assert out.get("kind") == "upgrade", out
    return False


def app_answer():
    return guided_app.write_refusal(TID, OID)


FLAGS = ("0", "1")
CASES = list(itertools.product(FLAGS, FLAGS, FLAGS, ("none", "active", "suspended"), ("new", "running", "ended"),
                               (False, True)))


@pytest.mark.parametrize("ent,trial_on,market,sub,trial,listed", CASES)
def test_app_decides_as_the_mcp_creating_tools(env, ent, trial_on, market, sub, trial, listed):
    env.setenv("KRUSGRAPH_ENTITLEMENTS", ent)
    env.setenv("KRUSGRAPH_TRIAL", trial_on)
    env.setenv("KRUSGRAPH_MARKETPLACE", market)
    env.setenv("KRUSGRAPH_MARKETPLACE_OFFER_URL", OFFER)
    if listed:
        env.setenv("KRUSGRAPH_APP_TENANTS", TID)
    fresh_world(sub, trial)
    mcp = mcp_allows(env)
    fresh_world(sub, trial)                                      # the same state again: MCP's call may start a trial
    answer = app_answer()
    app = answer is None
    gated = ent == "1" or trial_on == "1"
    if listed:
        assert app
    elif gated:
        assert app == mcp
    else:
        assert not app and mcp                                   # dev/demo: APMKT1's refusal, the MCP tools ungated
    if answer is not None:
        assert answer["kind"] == "upgrade" and answer["upgrade_url"]
        assert "Nothing was created" in answer["error"] or "nothing was created" in answer["error"]
        assert answer["hint"].startswith("Finding the relationships in your data stays free")


def test_go_live_phase_b_a_subscriber_may_create_and_a_non_subscriber_may_not(env):
    """docs/MARKETPLACE-GO-LIVE.md phase B: Marketplace on, entitlements on, trial off."""
    for k, v in (("KRUSGRAPH_MARKETPLACE", "1"), ("KRUSGRAPH_ENTITLEMENTS", "1"), ("KRUSGRAPH_TRIAL", "0"),
                 ("KRUSGRAPH_MARKETPLACE_OFFER_URL", OFFER)):
        env.setenv(k, v)
    fresh_world("active", "ended")
    assert app_answer() is None
    fresh_world("none", "new")
    r = app_answer()
    assert r["kind"] == "upgrade" and r["upgrade_url"] == OFFER and OFFER in r["hint"]
    assert r["error"].endswith("Nothing was created or changed.")
    fresh_world("suspended", "ended")
    assert app_answer()["kind"] == "upgrade"


def test_an_unreadable_subscription_store_refuses_the_write(env):
    for k, v in (("KRUSGRAPH_MARKETPLACE", "1"), ("KRUSGRAPH_ENTITLEMENTS", "1"), ("KRUSGRAPH_TRIAL", "0")):
        env.setenv(k, v)
    fresh_world("active", "ended")

    def broken(*a, **k):
        raise mp.MarketplaceError("the table answered HTTP 503", 503)
    env.setattr(mp.store(), "active", broken)
    r = app_answer()
    assert r is not None and r["kind"] == "upgrade"
    assert mcp_allows(env) is False


def test_a_gate_that_raises_refuses_the_write(env):
    env.setenv("KRUSGRAPH_ENTITLEMENTS", "1")
    env.setattr(server, "create_gate", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    r = app_answer()
    assert r["kind"] == "upgrade" and "could not check" in r["error"]


def test_no_flags_keeps_apmkt1s_answer(env):
    r = app_answer()
    assert r["kind"] == "upgrade" and "neither can be checked on this server" in r["error"]


@pytest.mark.parametrize("sub,refused", [("active", False), ("none", True), ("suspended", True)])
def test_inside_the_app_or_workload_call_a_paid_item_reads_that_calls_tenant(env, sub, refused):
    """A paid creating tool called by /app's or the workload's Create (no MCP sign-in on the request, the tenant in
    server.workload_tokens): with the entitlements on, a subscriber's item is not refused (before APSUB1 every paid item
    was), a non-subscriber's still is."""
    for k, v in (("KRUSGRAPH_MARKETPLACE", "1"), ("KRUSGRAPH_ENTITLEMENTS", "1"), ("KRUSGRAPH_TRIAL", "0")):
        env.setenv(k, v)
    fresh_world(sub, "ended")
    env.setattr(server, "_identity", lambda ctx: None)

    def create_semantic_model(workspace: str = "", dry_run: bool = True, ctx=None) -> str:
        return json.dumps({"created": True})
    tool = server._instrumented(create_semantic_model, "create_semantic_model")

    class Tokens:
        tenant = TID
    with server.workload_tokens(Tokens()):
        out = json.loads(tool(workspace="w", dry_run=False))
    assert (out.get("kind") == "upgrade") is refused
    assert json.loads(tool(workspace="w", dry_run=False)).get("kind") == "upgrade"      # outside: no tenant, refused


def test_the_trial_decision_inside_a_workload_call_is_unchanged(env):
    """With KRUSGRAPH_TRIAL=1 the inner call keeps the MCP sign-in's tenant only (none here): allowed, as before; the
    route's own gate (workload /build, /app's write_refusal) decides for the tenant."""
    env.setenv("KRUSGRAPH_TRIAL", "1")
    fresh_world("none", "ended")
    env.setattr(server, "_identity", lambda ctx: None)

    class Tokens:
        tenant = TID
    with server.workload_tokens(Tokens()):
        assert server.create_gate("create_semantic_model", False, None) == (None, None)
    assert entitlements.enabled() is False


# ------------------------------------------------------------------ through /app's routes --------------------------------
@pytest.fixture
def phase_b(world, monkeypatch):
    """APMKT1's world (in-memory store, fake clock) at go-live: Marketplace on, entitlements on, the trial off."""
    monkeypatch.setenv("KRUSGRAPH_TRIAL", "0")
    monkeypatch.setenv("KRUSGRAPH_ENTITLEMENTS", "1")
    monkeypatch.delenv("KRUSGRAPH_ENTITLED_TENANTS", raising=False)
    monkeypatch.delenv("KRUSGRAPH_ENTITLEMENTS_SOURCE", raising=False)
    return world


def test_at_go_live_a_subscriber_creates_from_app(phase_b, monkeypatch, keys, calls):
    A.subscribe(phase_b, A.SUBD)
    c, _ = A.signed_in(monkeypatch, keys, A.SUBD, tenants=None)
    assert all(x["status"] == 200 for x in A.writes_refused(c)) and calls == A.ALL_WRITES


def test_at_go_live_a_non_subscriber_reads_and_every_write_is_refused(phase_b, monkeypatch, keys, calls):
    c, r = A.signed_in(monkeypatch, keys, A.NEW, tenants=None)
    assert r.status_code == 302 and A.admitted(c)
    for x in A.writes_refused(c):
        assert x["status"] == 402 and x["kind"] == "upgrade" and x["upgrade_url"] == A.OFFER
        assert "Nothing was created or changed" in x["error"]
        assert x["hint"].startswith("Finding the relationships in your data stays free") and A.OFFER in x["hint"]
    assert calls == [] and A.no_trial(phase_b, A.NEW)
    assert A.build(c, "places").status_code == 200
