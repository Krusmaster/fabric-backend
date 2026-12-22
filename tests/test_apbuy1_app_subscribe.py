"""Round APBUY1 (22 December 2026): from a refused Create in /app to the free month in Microsoft Marketplace, and back
to the same dry run (fabric_backend/app_subscribe.py).

Checked here, with the in-memory store, the fake clock and the fake Entra of tests/test_apmkt1_app_for_subscribers.py:
the refusal's one step (text, the offer link with KRUSGRAPH_MARKETPLACE_OFFER_URL set, /pricing without it, who can
buy, the note to copy); the dry run's inputs kept on a refused Create and the same dry run made again once the
subscription is active ("resume" from the landing page, "Check again" from the step); the expired case; "Check again"
while the purchase is still pending; the entitlement caches dropped, so a row written by another replica counts at once
for /app and for an MCP creating tool; the landing page's "Back to Krusgraph and build"; the sign-in that returns to the
waiting dry run; no token or secret in any answer. Invented tenant ids and names only.
"""
from __future__ import annotations

import json

import pytest

pytest.importorskip("jwt")

import ap1_support as s  # noqa: E402
import test_apmkt1_app_for_subscribers as m  # noqa: E402
from test_apmkt1_app_for_subscribers import _close_clients, calls, keys, world  # noqa: E402,F401  (fixtures)
from fabric_backend import app_subscribe as S, entitlements, guided_app, guided_build as B, marketplace as mp  # noqa: E402

ENDED, SUBD, OFFER = m.ENDED, m.SUBD, m.OFFER
C = {"workspace": "w-demo", "source": "demo_lh", "schema": "dbo"}


@pytest.fixture(autouse=True)
def _clean():
    S.PENDING.clear()
    B.BUILDS.clear()
    yield
    S.PENDING.clear()
    B.BUILDS.clear()


@pytest.fixture
def dry(monkeypatch):
    """guided_build.dry_run as a double that records its inputs and answers a dry run view."""
    seen: list[tuple] = []

    def run(tokens, sid, c, target, update, basis=None):
        seen.append((c, target, update))
        return {"stage": "dry_run", "token": "dry-x", "items": [], "creates": [{"kind": "views", "name": "demo_views",
                                                                               "label": "Views"}], "chosen": c}
    monkeypatch.setattr(B, "dry_run", run)
    return seen


def _sid(c) -> str:
    return guided_app._digest(c.cookies.get(guided_app.SESSION_COOKIE))


def _with_dry(c, basis=None):
    """This session's last dry run, as guided_build.dry_run keeps it."""
    B.BUILDS.put(_sid(c), {"created": [], "dry": {"token": "dry-old", "at": 0, "c": dict(C), "target": {"workspace": "w-b"},
                                                  "update": ["views"], "basis": basis, "items": []}}, 9e12)


def _refused(world, monkeypatch, keys, tid=ENDED):
    m.trial_over(world, tid)
    c, _ = m.signed_in(monkeypatch, keys, tid, tenants=None)
    return c


def _no_secret(c, text: str):
    assert "Bearer" not in text and "access_token" not in text
    assert c.cookies.get(guided_app.SESSION_COOKIE) not in text
    assert "test-client-secret" not in text and "eyJ" not in text       # no JWT, no client secret


# ------------------------------------------------------------------ the step ------------------------------------------

def test_refused_create_answers_one_step_to_the_free_month_with_the_offer_link(world, monkeypatch, keys, calls):
    c = _refused(world, monkeypatch, keys)
    r = m.build(c, "confirm", token="t", names=["x"])
    assert r.status_code == 402 and calls == []                      # nothing behind the gate ran
    v = r.json()
    st = v["subscribe"]
    assert v["kind"] == "upgrade" and st["title"] == "Start the free month to build this"
    assert st["buy_url"] == OFFER and st["marketplace"] is True
    assert st["buy_label"] == "Start the free month in Microsoft Marketplace"
    text = " ".join(st["lines"])
    assert "Microsoft Marketplace, with your Microsoft work sign-in" in text and "never asks for payment details" in text
    assert "Who can buy: someone in your organisation who may buy in Microsoft Marketplace" in text
    assert "usually not every user" in text and "Check again" in text
    assert OFFER in st["note"] and "free month" in st["note"] and st["check_again"] == "Check again"
    _no_secret(c, r.text)


def test_without_the_offer_url_the_step_links_to_the_plans_page(world, monkeypatch, keys, calls):
    monkeypatch.delenv("KRUSGRAPH_MARKETPLACE_OFFER_URL")
    c = _refused(world, monkeypatch, keys)
    st = m.build(c, "confirm", token="t", names=["x"]).json()["subscribe"]
    assert st["buy_url"] == "https://kg.example.com/pricing" and st["marketplace"] is False
    assert st["buy_label"] == "See the plans" and "/pricing" in st["note"]
    assert "Microsoft handles it" not in " ".join(st["lines"])


def test_an_offer_url_that_is_not_https_is_not_used(monkeypatch):
    monkeypatch.setenv("KRUSGRAPH_MARKETPLACE_OFFER_URL", "javascript:alert(1)")
    assert S.offer_url().endswith("/pricing") and not S.in_marketplace()


def test_the_step_names_no_price_and_no_banned_claim():
    st = S.step()
    text = " ".join([st["title"], *st["lines"], st["note"], st["buy_label"], S.EXPIRED, S.NOT_YET]).lower()
    import re
    assert not re.search(r"[$€£]|\d", text) and not re.search(r"\b(kr|sek|usd|eur|per month|per user)\b", text)
    for word in ("seamless", "one-click", "verified", "official", "partner", "certified", "proven", "integrated with",
                 "works with", "the only"):
        assert word not in text, word


# ------------------------------------------------------------------ the way back ----------------------------------

def test_a_refused_create_keeps_the_dry_runs_inputs_and_resume_makes_it_again(world, monkeypatch, keys, calls, dry):
    c = _refused(world, monkeypatch, keys)
    _with_dry(c)
    assert m.build(c, "confirm", token="dry-old", names=[]).status_code == 402
    who = guided_app.SESSIONS.get(_sid(c))["who"]
    kept = S.pending(who)
    assert kept["c"] == C and kept["target"] == {"workspace": "w-b"} and kept["update"] == ["views"]
    assert set(kept) == {"c", "target", "update", "at"}                 # inputs only: no token, no plan
    m.subscribe(world, ENDED)
    r = m.build(c, "resume")
    v = r.json()
    assert r.status_code == 200 and v["active"] is True and v["dry"]["creates"][0]["name"] == "demo_views"
    assert dry == [(C, {"workspace": "w-b"}, ["views"])] and calls == []     # a dry run again; Create not run
    assert "Create asks once more" in v["say"] and S.pending(who) is None
    _no_secret(c, r.text)


def test_an_update_in_place_is_not_kept(world, monkeypatch, keys, calls):
    c = _refused(world, monkeypatch, keys)
    _with_dry(c, basis={"key": "p"})
    m.build(c, "confirm", token="dry-old", names=[])
    assert len(S.PENDING) == 0


def test_resume_when_nothing_is_kept_says_so_and_offers_the_check_again(world, monkeypatch, keys, calls, dry):
    c = _refused(world, monkeypatch, keys)
    m.subscribe(world, ENDED)
    v = m.build(c, "resume").json()
    assert v["expired"] is True and dry == []
    assert "no longer kept here" in v["say"] and "Nothing was lost in Fabric" in v["say"]
    assert "nothing was created" in v["say"]
    assert v["again"] == {"label": "Start with the workspace", "arguments": {}}
    _with_dry(c)                                       # the session still knows where it was: one click to the check
    v = m.build(c, "resume").json()
    assert v["again"] == {"label": "Run the check again", "arguments": {"step": "check", **C}}


def test_check_again_while_the_purchase_is_pending_and_then_once_it_is_active(world, monkeypatch, keys, calls, dry):
    c = _refused(world, monkeypatch, keys)
    _with_dry(c)
    m.build(c, "confirm", token="dry-old", names=[])
    r = m.build(c, "check_again")
    v = r.json()
    assert r.status_code == 402 and v["pending"] is True and v["subscribe"]["title"] == S.TITLE
    assert "not active for your organisation yet" in v["say"] and dry == []
    m.subscribe(world, ENDED)                        # the webhook arrives
    v = m.build(c, "check_again").json()
    assert v["active"] is True and v["dry"]["stage"] == "dry_run" and len(dry) == 1


def test_check_again_reads_past_the_cache_a_row_another_replica_wrote(world, monkeypatch, keys, calls, dry):
    c = _refused(world, monkeypatch, keys)
    _with_dry(c)
    m.build(c, "confirm", token="dry-old", names=[])
    assert world.subs.tenant(ENDED) is None                            # cached here: no subscription
    world.store.put(mp.tenant_row(ENDED, {"sub-1": {"status": "Subscribed", "plan": "a-plan"}}), "")   # another replica
    assert world.subs.tenant(ENDED) is None                            # this replica's cache still says no
    v = m.build(c, "check_again").json()
    assert v.get("active") is True, v


def test_a_new_sign_in_returns_to_the_waiting_dry_run(world, monkeypatch, keys, calls):
    c = _refused(world, monkeypatch, keys)
    _with_dry(c)
    m.build(c, "confirm", token="dry-old", names=[])
    guided_app.SESSIONS.clear()                       # the session expired while the purchase was made
    r = m.again(c, keys, ENDED)
    assert r.status_code == 302 and r.headers["location"] == S.BACK_PATH
    S.PENDING.clear()
    guided_app.SESSIONS.clear()
    r = m.again(c, keys, ENDED, code="code-3")
    assert r.headers["location"] == guided_app.PATH


def test_resume_needs_a_session(world, monkeypatch, keys):
    c, _ = m.app_for(monkeypatch, keys, tenants=None)
    with c:
        r = c.post(guided_app.BUILD, content=json.dumps({"action": "resume"}), headers=m.JSON)
        assert r.status_code == 401


def test_check_again_needs_the_sites_origin(world, monkeypatch, keys):
    c = _refused(world, monkeypatch, keys)
    r = c.post(guided_app.BUILD, content=json.dumps({"action": "check_again"}),
               headers={"Origin": "https://elsewhere.example", "Content-Type": "application/json"})
    assert r.status_code == 403


# ------------------------------------------------------------------ the caches ------------------------------------

def test_mcp_creating_tool_sees_a_purchase_recorded_on_another_replica_at_once(world, monkeypatch):
    monkeypatch.setenv("KRUSGRAPH_ENTITLEMENTS", "1")
    monkeypatch.setenv("KRUSGRAPH_ENTITLED_TENANTS", "{}")
    assert entitlements.check("create_views", False, SUBD)["kind"] == "upgrade"    # cached: no row
    world.store.put(mp.tenant_row(SUBD, {"sub-2": {"status": "Subscribed"}}), "")  # another replica's webhook
    assert entitlements.check("create_views", False, SUBD) is None


def test_forget_drops_the_table_cache_and_the_marketplace_row():
    rows = {"a": "", "n": 0}

    def get(url, headers=None, params=None):
        rows["n"] += 1
        return type("R", (), {"status_code": 200, "json": lambda self: {"features": rows["a"]}})()
    src = entitlements.TableSource("https://acct.table.core.windows.net/ent", get=get, token=lambda: "x")
    src._kind = "table"
    keep = entitlements._source
    entitlements._source = src
    subs = mp.Subscriptions(mp.MemoryStore())
    mp.set_store(subs)
    try:
        assert src.features(SUBD) == set()
        rows["a"] = "create"
        assert src.features(SUBD) == set()                 # five minutes of cache
        assert subs.tenant(SUBD) is None
        subs.store.put(mp.tenant_row(SUBD, {"sub-3": {"status": "Subscribed"}}), "")
        assert subs.tenant(SUBD) is None                   # a minute of cache
        entitlements.forget(SUBD.upper())
        assert src.features(SUBD) == {"create"} and subs.active(SUBD)
    finally:
        entitlements._source = keep
        mp.set_store(None)


def test_forget_never_builds_a_store(monkeypatch):
    mp.set_store(None)
    monkeypatch.delenv("KRUSGRAPH_ENTITLEMENTS_TABLE", raising=False)
    entitlements.forget("0c0c0c0c-1111-2222-3333-000000000009")
    assert mp._subs is None
    entitlements.forget("")


# ------------------------------------------------------------------ the landing page ------------------------------

SUB = {"id": "11111111-0000-0000-0000-000000000001", "offerId": "krusgraph", "planId": "a-plan",
       "saasSubscriptionStatus": "Subscribed", "beneficiary": {"tenantId": SUBD}, "purchaser": {"tenantId": SUBD}}


def _landing(**kw) -> str:
    return mp._subscription_page(dict(SUB), SUBD, "csrf-x", **kw).body.decode()


def test_the_landing_page_offers_the_way_back_once_subscribed(monkeypatch):
    monkeypatch.setenv(guided_app.OPEN_ENV, "on")
    for page in (_landing(activated=True), _landing()):
        assert "Back to Krusgraph and build" in page and f'href="{S.BACK_PATH}"' in page
    pending = mp._subscription_page({**SUB, "saasSubscriptionStatus": "PendingFulfillmentStart"}, SUBD, "c").body.decode()
    assert "Back to Krusgraph and build" not in pending               # first Activate
    other = mp._subscription_page(dict(SUB), "0c0c0c0c-1111-2222-3333-00000000000f", "c").body.decode()
    assert "Back to Krusgraph and build" not in other                 # an account of a third organisation


def test_the_landing_page_has_no_way_back_while_app_is_closed(monkeypatch):
    monkeypatch.setenv(guided_app.OPEN_ENV, "off")
    monkeypatch.delenv(guided_app.ENV, raising=False)
    assert "Back to Krusgraph and build" not in _landing(activated=True)


# ------------------------------------------------------------------ the page ------------------------------------

def test_the_page_draws_the_step_with_text_only():
    js = (s.__file__.rsplit("/", 1)[0] + "/../fabric_backend/static/app.js")
    text = open(js, encoding="utf-8").read()
    body = text[text.index("function subscribeSection"):text.index("function checkAgain")]
    assert "innerHTML" not in body
    assert "rel: 'noopener noreferrer'" in body and "/^https:" in body
    assert "checkAgain('resume')" in text and "back=build" in text
