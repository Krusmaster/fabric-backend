"""Round APBUY1 (22 December 2026): the organisation's trial started from /app's Create step, without Microsoft
Marketplace (fabric_backend/app_trial.py), behind KRUSGRAPH_APP_TRIAL_NO_MARKETPLACE (off by default).

Checked: off by default, and off grants nothing; on, a work account's refused Create offers the trial, the confirm text
says it is for the whole organisation; "start_trial" writes one trial row per tenant in the entitlement store
(billing's shape, first_product "app") and an audit row, and makes the same dry run again; a second start is refused;
the length is a setting; the trial is seen at once by /app, by an MCP creating tool and by the workload's Create
(entitlements.check), and billing.decide reads the same row; no trial on top of a Marketplace subscription; personal
accounts, blocked and revoked tenants are refused; the days left, and near the end and after it the step to buy.
Invented tenant ids only; in-memory store and fake Entra (tests/test_apmkt1_app_for_subscribers.py).
"""
from __future__ import annotations

import time

import pytest

pytest.importorskip("jwt")

import test_apmkt1_app_for_subscribers as m  # noqa: E402
from test_apmkt1_app_for_subscribers import _close_clients, calls, keys, world  # noqa: E402,F401  (fixtures)
from fabric_backend import app_subscribe as S, app_trial as T, billing, entitlements, guided_app, guided_build as B  # noqa: E402
from fabric_backend import marketplace as mp, tenant_access as TA  # noqa: E402

NEW, SUBD = m.NEW, m.SUBD
C = {"workspace": "w-demo", "source": "demo_lh", "schema": "dbo"}
DAY = 86400


@pytest.fixture
def tw(world, monkeypatch):
    """Billing off (KRUSGRAPH_TRIAL unset), the trial switch on."""
    monkeypatch.delenv("KRUSGRAPH_TRIAL", raising=False)
    monkeypatch.delenv(T.DAYS_ENV, raising=False)
    monkeypatch.delenv(TA.BLOCK_ENV, raising=False)
    monkeypatch.setenv(T.SWITCH, "on")
    T._yes.clear()
    S.PENDING.clear()
    B.BUILDS.clear()
    yield world
    T._yes.clear()
    S.PENDING.clear()
    B.BUILDS.clear()


@pytest.fixture
def dry(monkeypatch):
    seen = []

    def run(tokens, sid, c, target, update, basis=None):
        seen.append(c)
        return {"stage": "dry_run", "token": "dry-x", "items": [], "creates": [{"kind": "views", "name": "v", "label": "Views"}]}
    monkeypatch.setattr(B, "dry_run", run)
    return seen


def _sid(c):
    return guided_app._digest(c.cookies.get(guided_app.SESSION_COOKIE))


def _signed(monkeypatch, keys, tid=NEW, with_dry=True):
    c, _ = m.signed_in(monkeypatch, keys, tid, tenants=None)
    if with_dry:
        B.BUILDS.put(_sid(c), {"created": [], "dry": {"token": "d", "at": 0, "c": dict(C), "target": None, "update": [],
                                                      "basis": None, "items": []}}, 9e12)
    return c


def _row(world, tid):
    return world.store.get(TA.TRIAL_PARTITION, tid)[0]


# ------------------------------------------------------------------ the switch ------------------------------------

def test_off_by_default_nothing_is_offered_written_or_granted(tw, monkeypatch, keys, calls):
    monkeypatch.delenv(T.SWITCH)
    assert T.on() is False
    c = _signed(monkeypatch, keys)
    v = m.build(c, "confirm", token="d", names=[]).json()
    assert "trial" not in v["subscribe"] and calls == []
    r = m.build(c, "start_trial")
    assert r.status_code == 409 and r.json()["reason"] == "off" and _row(tw, NEW) is None
    assert 'id="app-trial"' not in c.get(guided_app.PATH, headers=m.HTML).text
    TA.grant_trial(tw.store, NEW, 30, time.time(), product="app")          # a row from elsewhere grants nothing here
    monkeypatch.setenv("KRUSGRAPH_ENTITLEMENTS", "1")
    assert entitlements.check("create_views", False, NEW)["kind"] == "upgrade"


# ------------------------------------------------------------------ starting it -----------------------------------

def test_refused_create_offers_the_trial_for_the_whole_organisation(tw, monkeypatch, keys, calls):
    c = _signed(monkeypatch, keys)
    st = m.build(c, "confirm", token="d", names=[]).json()["subscribe"]
    t = st["trial"]
    assert t["label"] == "Start the 30-day trial for your organisation" and t["days"] == 30
    assert "everyone in your organisation" in t["confirm"] and "one trial per organisation" in t["confirm"]
    assert "Nothing is bought" in t["confirm"] and t["yes"] == "Yes, start the trial"
    assert any("30-day trial for your whole organisation" in x for x in st["lines"])
    assert st["buy_url"] == m.OFFER                                       # the Marketplace step stays


def test_start_trial_writes_one_row_and_an_audit_row_and_makes_the_dry_run_again(tw, monkeypatch, keys, calls, dry):
    c = _signed(monkeypatch, keys)
    m.build(c, "confirm", token="d", names=[])
    before = time.time()
    r = m.build(c, "start_trial", tenant="0c0c0c0c-1111-2222-3333-0000000000ff")    # a tenant in the body is ignored
    v = r.json()
    assert r.status_code == 200 and v["trial"]["started"] is True and v["dry"]["stage"] == "dry_run" and dry == [C]
    assert "30 days left" in v["say"] and "Create asks once more" in v["say"]
    row = _row(tw, NEW)
    assert row["first_product"] == "app"
    assert abs(TA._parse(row["trial_ends"]) - (before + 30 * DAY)) < 120
    assert _row(tw, "0c0c0c0c-1111-2222-3333-0000000000ff") is None
    audit = [a for a in tw.store.query(TA.AUDIT_PARTITION) if a.get("action") == "app_trial"]
    assert len(audit) == 1 and "person" not in str(audit[0]).lower()
    assert m.build(c, "confirm", token="d", names=[]).status_code == 200 and calls == ["confirm"]   # Create runs now
    r = m.build(c, "start_trial")
    assert r.status_code == 409 and r.json()["reason"] == "had_trial"                  # one trial per organisation


def test_the_length_is_a_setting(tw, monkeypatch, keys, dry):
    monkeypatch.setenv(T.DAYS_ENV, "10")
    assert T.days() == 10
    c = _signed(monkeypatch, keys)
    assert m.build(c, "start_trial").json()["trial"]["days_left"] == 10
    for raw, want in (("0", 1), ("999", 366), ("x", T.DEFAULT_DAYS)):
        monkeypatch.setenv(T.DAYS_ENV, raw)
        assert T.days() == want
    assert T.DEFAULT_DAYS == billing.TRIAL_DAYS == 30


def test_no_trial_on_top_of_a_marketplace_subscription(tw, monkeypatch, keys):
    m.subscribe(tw, SUBD)
    assert T.eligible(SUBD) == (False, "subscribed") and T.offer_for(SUBD) is None
    c = _signed(monkeypatch, keys, SUBD, with_dry=False)
    r = m.build(c, "start_trial")
    assert r.status_code == 409 and r.json()["reason"] == "subscribed" and _row(tw, SUBD) is None


def test_personal_accounts_blocked_and_revoked_tenants_are_refused(tw, monkeypatch):
    assert T.eligible(mp.MSA_TENANT) == (False, "personal") and T.eligible("not-a-guid") == (False, "personal")
    assert T.start(mp.MSA_TENANT, "x")["reason"] == "personal"
    TA.grant_trial(tw.store, NEW, 30, time.time(), product="app")
    assert T.allows(NEW) is True
    monkeypatch.setenv(TA.BLOCK_ENV, NEW)
    T._yes.clear()
    assert T.allows(NEW) is False and T.eligible(NEW) == (False, "blocked")
    monkeypatch.delenv(TA.BLOCK_ENV)
    other = "0c0c0c0c-1111-2222-3333-0000000000aa"
    TA.set_revoked(tw.store, other, True, time.time())
    assert T.eligible(other) == (False, "revoked")
    TA.grant_trial(tw.store, other, 30, time.time(), product="admin")
    assert T.allows(other) is False


def test_two_replicas_starting_at_once_write_one_trial(tw):
    assert T.start(NEW, "a")["started"] is True
    T._yes.clear()
    got = T.start(NEW, "b")
    assert got.get("started") is None and got["reason"] == "had_trial"


# ------------------------------------------------------------------ the same rule everywhere ----------------------

def test_mcp_and_the_workload_see_the_trial_at_once(tw, monkeypatch):
    monkeypatch.setenv("KRUSGRAPH_ENTITLEMENTS", "1")
    monkeypatch.setenv("KRUSGRAPH_ENTITLED_TENANTS", "{}")
    assert entitlements.check("create_views", False, NEW)["kind"] == "upgrade"
    assert entitlements.check("create_backend", False, NEW)["kind"] == "upgrade"   # the workload's Create (Marketplace on)
    assert T.start(NEW, "who")["started"] is True                     # say, on another replica: the "no" is not cached
    assert entitlements.check("create_views", False, NEW) is None
    assert entitlements.check("create_backend", False, NEW) is None
    assert entitlements.check("plan_backend", None, NEW) is None      # reading was always free


def test_a_row_written_by_another_replica_counts_on_this_one_at_once(tw):
    assert T.allows(NEW) is False
    TA.grant_trial(tw.store, NEW, 30, time.time(), product="app")    # written straight to the store
    assert T.allows(NEW) is True


def test_billing_reads_the_same_row_as_its_own_trial(tw, monkeypatch):
    assert T.start(NEW, "who")["started"] is True
    monkeypatch.setenv("KRUSGRAPH_TRIAL", "1")
    tw.clock.t = time.time()
    TA.forget(NEW)
    got = billing.decide(NEW, None, write=True, product="mcp")
    assert got["allowed"] is True and got["state"] == "trial"


def test_an_ended_trial_closes_create_and_offers_no_second_trial(tw, monkeypatch, keys, calls):
    old = time.time() - 40 * DAY
    TA.grant_trial(tw.store, NEW, 30, old, product="app")
    c = _signed(monkeypatch, keys)
    v = m.build(c, "confirm", token="d", names=[]).json()
    assert calls == [] and "trial" not in v["subscribe"]
    assert any("trial ended on" in x for x in v["subscribe"]["lines"])


# ------------------------------------------------------------------ days left and near the end --------------------

def _plan(tw, monkeypatch, keys, left_days: float):
    TA.grant_trial(tw.store, NEW, 30, time.time() - (30 - left_days) * DAY, product="app")
    c = _signed(monkeypatch, keys, with_dry=False)
    page = c.get(guided_app.PATH, headers=m.HTML).text                 # in the page: opening /app asks no endpoint
    import json
    import re
    return json.loads(re.search(r'<script type="application/json" id="app-trial">(.*?)</script>', page).group(1))


def test_the_page_shows_the_days_left(tw, monkeypatch, keys):
    v = _plan(tw, monkeypatch, keys, 20)
    assert v["running"] is True and v["days_left"] == 20 and "20 days left" in v["words"] and "subscribe" not in v


def test_near_the_end_the_page_shows_the_step_to_buy_and_the_note(tw, monkeypatch, keys):
    v = _plan(tw, monkeypatch, keys, 3)
    st = v["subscribe"]
    assert v["near_end"] is True and "ends soon" in st["title"] and "3 days left" in st["lines"][0]
    assert st["buy_url"] == m.OFFER and m.OFFER in st["note"]


def test_after_the_end_the_page_shows_the_step_to_buy(tw, monkeypatch, keys):
    v = _plan(tw, monkeypatch, keys, -2)
    assert v["running"] is False and "has ended" in v["subscribe"]["title"] and "ended on" in v["words"]
