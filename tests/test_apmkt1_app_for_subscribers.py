"""Round APMKT1 (21 December 2026): /app for everyone who can sign in; creating needs a subscription or a trial.

The founder's decision of 21 December 2026: "/app works for everyone who can sign in: we can find relationships in the
data, but not create anything." With KRUSGRAPH_APP_OPEN on (the default; "off" closes it) every signed-in work
account may use /app's reading steps; opening /app starts no trial. A write to Fabric from /app needs billing.decide
(KRUSGRAPH_TRIAL=1): the first one starts the organisation's trial and is allowed; after the trial without an active
subscription, with billing off or with the store unreadable it is refused with kind upgrade and the offer link.
KRUSGRAPH_APP_TENANTS keeps full access, ungated, as before. Personal Microsoft accounts stay out.

In-memory store, fake clock, fake Entra (tests/ap1_support.py); the functions behind /app/api/build and /app/api/care
are doubles that record the call, so nothing reaches Fabric, Entra or Azure.
"""
from __future__ import annotations

import json
import re
from types import SimpleNamespace

import pytest

pytest.importorskip("jwt")
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

import ap1_support as s  # noqa: E402
from fabric_backend import billing, guided_app, marketplace as mp  # noqa: E402

# Invented tenant ids (GUIDs), none of them a real organisation's.
LISTED = s.TID                                         # on KRUSGRAPH_APP_TENANTS
NEW = "0c0c0c0c-1111-2222-3333-000000000001"           # never seen: its first sign-in starts its trial
SUBD = "0c0c0c0c-1111-2222-3333-000000000002"          # an active subscription
SUSP = "0c0c0c0c-1111-2222-3333-000000000003"          # a suspended subscription, trial over
UNSUB = "0c0c0c0c-1111-2222-3333-000000000004"         # an unsubscribed subscription, trial over
ENDED = "0c0c0c0c-1111-2222-3333-000000000005"         # trial over, never subscribed
PUB = "0c0c0c0c-1111-2222-3333-000000000006"           # the publisher's own tenant
PILOT = "0c0c0c0c-1111-2222-3333-000000000007"         # KRUSGRAPH_TRIAL_EXEMPT_TENANTS
OFFER = "https://marketplace.microsoft.com/product/example.krusgraph-test"
T0 = 1_790_000_000.0
DAY = 86400
JSON = {"Origin": s.ORIGIN, "Content-Type": "application/json"}
HTML = {"Accept": "text/html"}


@pytest.fixture(scope="module")
def keys():
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return priv, priv.public_key()


class Clock:
    def __init__(self, t=T0):
        self.t = t

    def __call__(self):
        return self.t


@pytest.fixture
def world(monkeypatch):
    """Billing on (KRUSGRAPH_TRIAL=1, Marketplace on) with an in-memory store and a fake clock; the switch at its
    on (KRUSGRAPH_APP_OPEN=on; on by default since round APOPEN1, 22 December 2026)."""
    monkeypatch.setenv(guided_app.OPEN_ENV, "on")
    for k, v in (("KRUSGRAPH_TRIAL", "1"), ("KRUSGRAPH_MARKETPLACE", "1"), ("KRUSGRAPH_MARKETPLACE_OFFER_URL", OFFER),
                 ("KRUSGRAPH_MARKETPLACE_TENANT_ID", PUB), ("KRUSGRAPH_TRIAL_EXEMPT_TENANTS", PILOT)):
        monkeypatch.setenv(k, v)
    for k in ("KRUSGRAPH_ENTITLEMENTS", "KRUSGRAPH_PUBLISHER_TENANT_ID", "KRUSGRAPH_PLAN_USER_CAPS",
              "KRUSGRAPH_FOUNDER_WEBHOOK_URL", "KRUSGRAPH_TENANT_BLOCK"):
        monkeypatch.delenv(k, raising=False)
    store = mp.MemoryStore()
    subs = mp.Subscriptions(store)
    clock, events = Clock(), []
    trials = billing.Trials(store, clock=clock, emit=events.append, salt="test-salt-not-secret")
    mp.set_store(subs)
    billing.set_trials(trials)
    yield SimpleNamespace(store=store, subs=subs, clock=clock, events=events, trials=trials)
    mp.set_store(None)
    billing.set_trials(None)


@pytest.fixture
def calls(monkeypatch):
    """The functions /app/api/build and /app/api/care call behind the gate, as doubles that record the call."""
    from fabric_backend import guided_build as B, guided_care as C, guided_lakehouses as L
    seen: list[str] = []

    def rec(name):
        def f(*a, gate=None, **k):
            if gate is not None:                 # SEC3: the real action calls its gate after its own checks pass
                gate()
            seen.append(name)
            return {"done": name}
        return f
    for name in ("confirm", "create_item", "dry_run", "places", "verify"):
        monkeypatch.setattr(B, name, rec(name))
    monkeypatch.setattr(B, "chosen", lambda data: {"workspace": "w", "source": "s", "schema": "dbo"})
    monkeypatch.setattr(B, "target_of", lambda tokens, c, t: None)
    monkeypatch.setattr(L, "create", rec("shortcuts_create"))
    monkeypatch.setattr(L, "dry_run", rec("shortcuts"))
    for name in ("reject", "undo_confirm", "confirm"):
        monkeypatch.setattr(C, name, rec("care_" + name))
    monkeypatch.setattr(C, "find_products", lambda tokens, sid: [])
    return seen


_OPEN: list = []


@pytest.fixture(autouse=True)
def _close_clients():
    yield
    while _OPEN:
        _OPEN.pop().__exit__(None, None, None)


def app_for(monkeypatch, keys, tenants: str | None = LISTED, open_all: bool = True):
    """The hosted app in Entra mode. Built with the Marketplace routes off (they need a fulfilment app); the switch is
    read on every call, so it is set again after the build, for billing.decide's subscription read."""
    import os
    market = os.environ.pop("KRUSGRAPH_MARKETPLACE", None)
    monkeypatch.setattr(billing, "start_sweeper", lambda *a, **k: False)       # no background thread in a test
    app, _, fake = s.entra_app(monkeypatch, keys, tenants, open_all=open_all)
    if market is not None:
        monkeypatch.setenv("KRUSGRAPH_MARKETPLACE", market)
    return TestClient(app, base_url=s.ORIGIN, follow_redirects=False), fake


def signed_in(monkeypatch, keys, tid: str, tenants: str | None = LISTED, open_all: bool = True):
    """A browser that signed in to /app as a person of `tid`: (client, the callback's answer)."""
    c, fake = app_for(monkeypatch, keys, tenants, open_all)
    c.__enter__()
    _OPEN.append(c)
    c.fake = fake
    return c, s.sign_in(c, fake, s.tok(keys[0], tid=tid, oid="person-" + tid[-4:]))


def session_cookie(r) -> bool:
    return any(x.startswith(guided_app.SESSION_COOKIE + "=") for x in r.headers.get_list("set-cookie"))


def again(c, keys, tid: str, code: str = "code-2"):
    """A second sign-in in the same browser, as a person of `tid`."""
    return s.sign_in(c, c.fake, s.tok(keys[0], tid=tid, oid="person-" + tid[-4:]), code=code)


def build(c, action: str, **body):
    return c.post(guided_app.BUILD, content=json.dumps({"action": action, **body}), headers=JSON)


def care(c, action: str, **body):
    return c.post(guided_app.CARE, content=json.dumps({"action": action, **body}), headers=JSON)


def subscribe(world, tid, status="Subscribed"):
    world.subs.record(tid, "sub-" + tid[-4:], {"offer": "krusgraph", "plan": "a-plan", "status": status})


def trial_over(world, tid):
    """A trial row that ended a day ago (first use 31 days ago)."""
    world.trials.touch(tid, None, "mcp")
    world.clock.t = T0 + 31 * DAY


def admitted(c) -> bool:
    r = c.get(guided_app.PATH, headers=HTML)
    return r.status_code == 200 and "app.js" in r.text


CARE_WRITES = [("confirm", {"token": "t", "names": ["x"]}), ("reject", {"product": "p", "proposal": "a", "reason": "no"}),
               ("undo_confirm", {"token": "t", "names": ["x"]})]
WRITES = [("confirm", {"token": "t", "names": ["x"]}), ("create", {"run": "r", "kind": "views"}),
          ("shortcuts_create", {"workspace": "w", "lakehouses": ["a"], "confirm": True})]
READS = [("dry_run", {"workspace": "w", "source": "s", "schema": "dbo"}), ("places", {}), ("verify", {}),
         ("shortcuts", {"workspace": "w", "lakehouses": ["a"]})]


def writes_refused(c) -> list[dict]:
    out = []
    for act, body in WRITES:
        r = build(c, act, **body)
        out.append({"status": r.status_code, **r.json()})
    for act, body in CARE_WRITES:
        r = care(c, act, **body)
        out.append({"status": r.status_code, **r.json()})
    return out


ALL_WRITES = ["confirm", "create_item", "shortcuts_create", "care_confirm", "care_reject", "care_undo_confirm"]


def no_trial(world, tid) -> bool:
    return world.store.get(billing.PARTITION, tid)[0] is None


# ------------------------------------------------------------------ the switch -----------------------------------------

def test_the_switch_is_on_by_default_and_off_closes_it(monkeypatch):
    """APOPEN1 (22 December 2026): unset means open; off closes it again (APMKT1 had it the other way round)."""
    monkeypatch.delenv(guided_app.OPEN_ENV, raising=False)
    assert guided_app.open_to_all() is True                               # open to everyone, no step of the operator's
    for value in ("", "on", "1", "true", "YES", " on "):
        monkeypatch.setenv(guided_app.OPEN_ENV, value)
        assert guided_app.open_to_all() is True, value
    for value in ("off", "0", "false", "no", " OFF ", "billing", "anything"):     # an unknown value closes it
        monkeypatch.setenv(guided_app.OPEN_ENV, value)
        assert guided_app.open_to_all() is False, value


def test_switch_off_a_work_account_not_on_the_list_is_refused_as_before(world, monkeypatch, keys):
    c, r = signed_in(monkeypatch, keys, ENDED, open_all=False)  # the list names another tenant, so /app is up
    assert r.status_code == 404 and not session_cookie(r)


def test_switch_off_a_marketplace_subscriber_still_gets_in(world, monkeypatch, keys):
    """APOPEN1: an organisation with an active Marketplace subscription (tenant_access.subscribed) is admitted with the
    switch off, with no list of /app's own; one whose subscription is suspended is not."""
    subscribe(world, SUBD)
    c, r = signed_in(monkeypatch, keys, SUBD, tenants=None, open_all=False)
    assert r.status_code == 302 and r.headers["location"] == guided_app.PATH and session_cookie(r)
    subscribe(world, SUSP, "Suspended")
    assert guided_app.admitted(SUBD) == "known" and guided_app.admitted(SUSP) == ""


def test_switch_off_no_list_and_no_marketplace_every_app_address_is_the_404(world, monkeypatch, keys):
    monkeypatch.setenv("KRUSGRAPH_MARKETPLACE", "0")                 # APOPEN1: with it on, a subscriber may sign in
    c, _ = app_for(monkeypatch, keys, tenants=None, open_all=False)
    with c:
        for method, path in [("GET", guided_app.PATH), ("GET", guided_app.LOGIN), ("POST", guided_app.BUILD)]:
            assert c.request(method, path, headers=HTML).status_code == 404, path


# ------------------------------------------------------------------ reading for everyone ----------------------------

def test_a_signed_in_non_subscriber_finds_relationships_and_opening_app_starts_no_trial(world, monkeypatch, keys, calls):
    c, r = signed_in(monkeypatch, keys, NEW, tenants=None)     # the list empty: everyone who can sign in
    assert r.status_code == 302 and r.headers["location"] == guided_app.PATH and admitted(c)
    for act, body in READS:
        assert build(c, act, **body).status_code == 200, act
    assert calls == ["dry_run", "places", "verify", "shortcuts"]
    assert care(c, "products").status_code != 402
    assert no_trial(world, NEW) and world.events == []          # opening /app, reading and dry runs start no trial


def test_the_read_steps_run_for_a_non_subscriber_and_start_no_trial(world, monkeypatch, keys):
    seen = []

    def run(tokens, args):
        seen.append(args.get("step", ""))
        return {"stage": "workspace", "actions": [], "say": "x"}
    monkeypatch.setattr(guided_app, "run_start", run)
    c, _ = signed_in(monkeypatch, keys, ENDED, tenants=None)
    for step in ("", "check", "decide"):
        r = c.post(guided_app.STEP, content=json.dumps({"step": step, "workspace": "w", "source": "s", "schema": "dbo"}),
                   headers=JSON)
        assert r.status_code == 200, step
    assert no_trial(world, ENDED)


def test_the_first_create_starts_the_trial_and_is_allowed(world, monkeypatch, keys, calls):
    c, _ = signed_in(monkeypatch, keys, NEW, tenants=None)
    assert no_trial(world, NEW)
    assert all(x["status"] == 200 for x in writes_refused(c))
    assert calls == ALL_WRITES
    row = world.store.get(billing.PARTITION, NEW)[0]
    assert row["first_product"] == "app" and [e["event"] for e in world.events] == ["trial_started"]


def test_signed_out_app_sends_the_browser_to_sign_in(world, monkeypatch, keys):
    c, _ = app_for(monkeypatch, keys, tenants=None)
    with c:
        r = c.get(guided_app.PATH, headers=HTML)
        assert r.status_code == 302 and r.headers["location"] == guided_app.LOGIN


# ------------------------------------------------------------------ creating ----------------------------------------

def test_a_subscriber_creates(world, monkeypatch, keys, calls):
    trial_over(world, SUBD)
    subscribe(world, SUBD)
    c, _ = signed_in(monkeypatch, keys, SUBD, tenants=None)
    assert all(x["status"] == 200 for x in writes_refused(c)) and calls == ALL_WRITES


def test_a_running_trial_creates(world, monkeypatch, keys, calls):
    world.trials.touch(ENDED, None, "mcp")
    world.clock.t = T0 + 10 * DAY
    c, _ = signed_in(monkeypatch, keys, ENDED, tenants=None)
    assert all(x["status"] == 200 for x in writes_refused(c)) and calls == ALL_WRITES


@pytest.mark.parametrize("tid,status", [(ENDED, None), (SUSP, "Suspended"), (UNSUB, "Unsubscribed")])
def test_after_the_trial_without_a_subscription_reading_stays_and_every_write_is_refused(world, monkeypatch, keys, calls,
                                                                                       tid, status):
    trial_over(world, tid)
    if status:
        subscribe(world, tid, status)
    c, r = signed_in(monkeypatch, keys, tid, tenants=None)
    assert r.status_code == 302 and admitted(c)
    for x in writes_refused(c):
        assert x["status"] == 402 and x["kind"] == "upgrade" and x["upgrade_url"] == OFFER
        assert "Nothing was created or changed" in x["error"]
        assert x["hint"].startswith("Finding the relationships in your data stays free") and OFFER in x["hint"]
    assert calls == []                                          # nothing behind the gate ran
    for act, body in READS:
        assert build(c, act, **body).status_code == 200, act
    assert calls == ["dry_run", "places", "verify", "shortcuts"]


def test_billing_off_reading_is_open_and_creating_is_refused(world, monkeypatch, keys, calls):
    monkeypatch.setenv("KRUSGRAPH_TRIAL", "0")
    c, r = signed_in(monkeypatch, keys, NEW, tenants=None)
    assert r.status_code == 302 and admitted(c)
    for x in writes_refused(c):
        assert x["status"] == 402 and x["kind"] == "upgrade" and "subscription or trial" in x["error"]
    assert calls == [] and no_trial(world, NEW)
    assert build(c, "places").status_code == 200


def test_an_unreadable_store_keeps_reading_and_refuses_writing(world, monkeypatch, keys, calls):
    def broken(*a, **k):
        raise mp.MarketplaceError("the table answered HTTP 503", 503)
    monkeypatch.setattr(world.store, "get", broken)
    monkeypatch.setattr(world.subs, "tenant", broken)
    c, r = signed_in(monkeypatch, keys, NEW, tenants=None)
    assert r.status_code == 302 and admitted(c)
    for x in writes_refused(c):
        assert x["status"] == 402 and x["kind"] == "upgrade" and "Try again" in x["hint"]
    assert calls == []
    assert build(c, "places").status_code == 200


def test_a_personal_microsoft_account_stays_out(world, monkeypatch, keys):
    c, r = signed_in(monkeypatch, keys, mp.MSA_TENANT, tenants=None)
    assert r.status_code == 404 and not session_cookie(r)
    assert no_trial(world, mp.MSA_TENANT) and world.events == []
    assert guided_app.admitted(mp.MSA_TENANT) == "" and guided_app.admitted("not-a-guid") == ""


@pytest.mark.parametrize("open_all", [True, False])
def test_the_list_keeps_full_access_ungated_as_before(world, monkeypatch, keys, calls, open_all):
    trial_over(world, LISTED)
    c, r = signed_in(monkeypatch, keys, LISTED, open_all=open_all)
    assert r.status_code == 302 and admitted(c)
    assert all(x["status"] == 200 for x in writes_refused(c)) and calls == ALL_WRITES


@pytest.mark.parametrize("tid", [PUB, PILOT])
def test_the_publisher_and_an_exempt_tenant_create_and_are_never_written(world, monkeypatch, keys, calls, tid):
    world.clock.t = T0 + 400 * DAY
    c, _ = signed_in(monkeypatch, keys, tid, tenants=None)
    assert all(x["status"] == 200 for x in writes_refused(c)) and calls == ALL_WRITES
    assert no_trial(world, tid) and world.events == []


def test_switching_off_after_the_sign_in_ends_the_session(world, monkeypatch, keys):
    c, _ = signed_in(monkeypatch, keys, NEW)                    # the list names LISTED, so /app stays up
    assert admitted(c)
    monkeypatch.setenv(guided_app.OPEN_ENV, "off")
    assert c.get(guided_app.PATH, headers=HTML).headers.get("location") == guided_app.LOGIN
    assert build(c, "places").status_code == 401


def test_app_keeps_its_protections_for_an_open_session(world, monkeypatch, keys, calls):
    c, r = signed_in(monkeypatch, keys, NEW, tenants=None)
    cookie = next(x for x in r.headers.get_list("set-cookie") if x.startswith(guided_app.SESSION_COOKIE + "="))
    for flag in ("httponly", "secure", "samesite=lax", "path=/"):
        assert flag in cookie.lower(), flag
    page = c.get(guided_app.PATH, headers=HTML)
    assert page.headers["cache-control"] == "no-store" and page.headers["x-robots-tag"] == "noindex, nofollow"
    assert '<meta name="robots" content="noindex,nofollow">' in page.text and NEW not in page.text
    evil = {**JSON, "Origin": "https://evil.example"}
    assert c.post(guided_app.BUILD, content=json.dumps({"action": "confirm"}), headers=evil).status_code == 403
    assert c.post(guided_app.BUILD, content="{}", headers={"Origin": s.ORIGIN, "Content-Type": "text/plain"}).status_code == 403
    assert c.request("DELETE", guided_app.PATH).status_code == 404
    assert calls == []


def test_the_rate_limits_are_unchanged():
    src = __import__("inspect").getsource(guided_app.App.__init__)
    for rule in ('"30/minute,300/hour"', '"60/minute,1200/hour"', '"120/minute,2400/hour"', '"60/minute,600/hour"',
                 '"20/minute,200/hour"'):
        assert rule in src, rule


def test_a_refused_create_is_logged_without_ids(world, monkeypatch, keys, capsys, calls):
    # SEC3: the gate runs after create's own checks, so the double (whose checks pass) stands in for a valid run
    trial_over(world, ENDED)
    c, _ = signed_in(monkeypatch, keys, ENDED, tenants=None)
    capsys.readouterr()
    build(c, "create", run="r", kind="views")
    out = capsys.readouterr().out
    assert '"event":"krusgraph.app.create_refused"' in out and '"reason":"billing"' in out
    assert ENDED not in out and "person-" not in out


# ------------------------------------------------------------------ the getting-started list -------------------------

def _guide(**kw) -> str:
    return mp.guide_html(NEW, {}, "csrf-x", **kw)


def test_the_list_offers_the_browser_while_the_switch_is_on(world, monkeypatch):
    on = _guide()
    assert "<h4>In the browser</h4>" in on and 'href="/app"' in on and 'name="way" value="browser"' in on
    assert "Find the relationships in your data for free; create with a subscription or trial." in on
    assert "<h4>In the browser</h4>" in _guide(welcome=mp.TRIAL_WELCOME_PATH)
    monkeypatch.setenv(guided_app.OPEN_ENV, "off")
    off = _guide()
    assert "In the browser" not in off and "/app" not in off and 'value="browser"' not in off
    assert off.count('class="btn primary"') == on.count('class="btn primary"')        # the card adds no primary button


def test_the_browser_card_makes_no_new_claims_and_names_no_price(world):
    card = re.search(r"<h4>In the browser</h4>(.*?)</div>", _guide(), re.S).group(1).lower()
    for banned in ("fast", "quick", "saving", "proven", "verified", "integrated with", "seamless", "one-click", "partner",
                   "certified", "official", "the only", "self-learning", "minutes", "€", "$", "sek", "per month", "price"):
        assert banned not in card, banned
    assert "create runs only after you have seen the dry run and said yes" in card


def test_the_trial_line_says_reading_in_the_browser_starts_no_trial(world, monkeypatch):
    line = mp.trial_line(NEW, world.store)
    assert "or with its first Create in the browser" in line
    monkeypatch.setenv(guided_app.OPEN_ENV, "off")
    line = mp.trial_line(NEW, world.store)
    assert "browser" not in line and "in your assistant or in the Krusgraph item." in line


def _landing(monkeypatch):
    from test_ob1_getting_started_guide import FakeAPI, subscribed_landing
    api, subs = FakeAPI(), mp.Subscriptions(mp.MemoryStore())
    return subscribed_landing(api, subs, monkeypatch)


def _csrf(text: str) -> str:
    return re.search(r'action="/marketplace/guide"[^>]*><input type="hidden" name="csrf" value="([^"]+)"', text).group(1)


def test_at_purchase_the_landing_page_offers_app_and_the_choice_leads_there(world, monkeypatch):
    c, page = _landing(monkeypatch)
    assert "Choose your way in" in page.text and "<h4>In the browser</h4>" in page.text
    for way in ("With your AI assistant", "In Microsoft Fabric"):
        assert way in page.text
    r = c.post("/marketplace/guide", data={"csrf": _csrf(page.text), "step": "way_chosen", "way": "browser"},
               follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == guided_app.PATH


def test_switch_off_the_landing_page_has_two_ways_and_refuses_browser(world, monkeypatch):
    monkeypatch.setenv(guided_app.OPEN_ENV, "off")
    c, page = _landing(monkeypatch)
    assert "Choose your way in" in page.text and "In the browser" not in page.text
    r = c.post("/marketplace/guide", data={"csrf": _csrf(page.text), "step": "way_chosen", "way": "browser"},
               follow_redirects=False)
    assert r.status_code == 400


def test_the_trial_welcome_offers_app_while_the_switch_is_on(world, monkeypatch):
    from test_ot1_trial_getting_started import FakeAPI, signed_in as welcome_signed_in
    c, back = welcome_signed_in(FakeAPI(), mp.Subscriptions(mp.MemoryStore()), monkeypatch)
    page = c.get(back.headers["location"]) if back.status_code in (302, 303) else back
    assert "Choose your way in" in page.text and "<h4>In the browser</h4>" in page.text
    monkeypatch.setenv(guided_app.OPEN_ENV, "off")
    assert "In the browser" not in c.get(mp.TRIAL_WELCOME_PATH).text
