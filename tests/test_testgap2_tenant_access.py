"""2026-12-27, round TESTGAP2: the branches of fabric_backend/tenant_access.py that no test reached.

Test only; no production code changes. Every tenant id is an invented GUID and every row lives in marketplace.MemoryStore
or a local double; nothing reads Azure Table Storage, Microsoft Marketplace or Fabric. The cases are the access rules:
the block list and the static list before the table, a store that fails (closed, and not asked again), the decision
cache, the trial written by another replica first, writes that lose the race, the admin page's list and the refusal.
"""
from __future__ import annotations

import logging
import time

import pytest

from fabric_backend import billing, marketplace as mp, tenant_access as ta

LISTED = "a1a1a1a1-0000-4000-8000-00000000aa01"
BLOCKED = "b2b2b2b2-0000-4000-8000-00000000bb02"
REVOKED = "c3c3c3c3-0000-4000-8000-00000000cc03"
BUYER = "d4d4d4d4-0000-4000-8000-00000000dd04"
ENDED = "e5e5e5e5-0000-4000-8000-00000000ee05"
BARE = "f6f6f6f6-0000-4000-8000-00000000ff06"        # an access row that is not revoked, nothing else
NEW = "07070707-0000-4000-8000-000000000707"
SWITCHES = (ta.TABLE_ENV, ta.AUTO_TRIAL_ENV, ta.TRIAL_DAYS_ENV, ta.BLOCK_ENV, ta.WORKLOAD_LIST_ENV,
            "KRUSGRAPH_MARKETPLACE", "KRUSGRAPH_TRIAL", "KRUSGRAPH_INVOICES", "KRUSGRAPH_SIGNUP_AUTO_ALLOW")
NOW = 1_800_000_000.0


def iso(t: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


class CountingStore(mp.MemoryStore):
    def __init__(self):
        super().__init__()
        self.gets = 0

    def get(self, pk, rk):
        self.gets += 1
        return super().get(pk, rk)


class BrokenStore:
    def __init__(self):
        self.gets = 0

    def get(self, pk, rk):
        self.gets += 1
        raise mp.MarketplaceError("the table answered HTTP 503", 503)

    def put(self, row, etag=""):
        raise mp.MarketplaceError("the table answered HTTP 503", 503)

    def query(self, pk, limit=5000):
        raise mp.MarketplaceError("the table answered HTTP 503", 503)


class LosingStore(mp.MemoryStore):
    """Every put loses the race (another replica wrote first), as an etag mismatch answers."""

    def __init__(self):
        super().__init__()
        self.puts = 0

    def put(self, row, etag=""):
        self.puts += 1
        return False


@pytest.fixture
def clean(monkeypatch):
    for k in SWITCHES:
        monkeypatch.delenv(k, raising=False)
    ta.forget_failures()
    ta.forget()
    yield
    ta.use_store(None)
    ta.forget_failures()
    ta.forget()
    billing.set_trials(None)


@pytest.fixture
def store(clean):
    st = CountingStore()
    st.put({"PartitionKey": "access", "RowKey": REVOKED, "revoked": True, "changed_at": iso(NOW - 10)})
    st.put({"PartitionKey": "marketplace", "RowKey": REVOKED, "status": "Subscribed", "subscriptions": "{}"})
    st.put({"PartitionKey": "marketplace", "RowKey": BUYER, "status": "Subscribed", "subscriptions": "{}"})
    st.put({"PartitionKey": "trial", "RowKey": ENDED, "first_seen": iso(NOW - 40 * 86400), "trial_ends": iso(NOW - 86400),
            "first_product": "workload", "users": "{}", "notice_sent": "", "cap_warned": ""})
    st.put({"PartitionKey": "access", "RowKey": BARE, "revoked": False, "changed_at": iso(NOW - 10)})
    ta.use_store(st)
    st.gets = 0
    return st


# ------------------------------------------------------------------ admit: the order of the rules ---------------------

def test_admit_refuses_a_blocked_tenant_before_the_list_and_without_reading_the_store(monkeypatch, store):
    monkeypatch.setenv(ta.BLOCK_ENV, f"  {BLOCKED.upper()} ; not-a-guid,{BUYER}")
    assert ta.blocked_tenants() == frozenset({BLOCKED, BUYER})            # case, separators and junk entries
    assert ta.admit(BLOCKED, listed=frozenset({BLOCKED})) == {"allowed": False, "reason": "blocked"}
    assert ta.admit(f" {BUYER.upper()} ") == {"allowed": False, "reason": "blocked"}     # a subscription does not help
    assert store.gets == 0


def test_admit_takes_the_static_list_without_reading_the_store(store):
    assert ta.admit(LISTED.upper(), listed=frozenset({LISTED})) == {"allowed": True, "via": "setting"}
    assert store.gets == 0


@pytest.mark.parametrize("tid", [None, "", "contoso.onmicrosoft.com", "1234", "../access"])
def test_admit_refuses_anything_that_is_not_a_tenant_id_without_reading_the_store(store, tid):
    assert ta.admit(tid) == {"allowed": False, "reason": "no_access"}
    assert store.gets == 0


def test_a_revoked_tenant_is_refused_even_with_an_active_subscription(store):
    assert ta.admit(REVOKED) == {"allowed": False, "reason": "revoked"}


def test_an_access_row_that_is_not_revoked_admits_nothing_by_itself(store):
    assert ta.admit(BARE) == {"allowed": False, "reason": "no_access"}


def test_a_decision_is_cached_and_read_again_after_its_ttl(store):
    clock = [NOW]
    assert ta.admit(BUYER, clock=lambda: clock[0]) == {"allowed": True, "via": "subscription"}
    row, etag = store.get("marketplace", BUYER)
    store.put({**row, "status": "Suspended"}, etag)
    first = store.gets
    clock[0] += ta.DECISION_TTL - 1
    assert ta.admit(BUYER, clock=lambda: clock[0])["allowed"] is True       # the cached decision
    assert store.gets == first                                              # and no read of the store
    clock[0] += 2
    assert ta.admit(BUYER, clock=lambda: clock[0]) == {"allowed": False, "reason": "no_access"}


def test_the_cached_decision_is_a_copy_the_caller_cannot_change(store):
    got = ta.admit(BUYER, clock=lambda: NOW)
    got["allowed"] = False
    assert ta.admit(BUYER, clock=lambda: NOW)["allowed"] is True


def test_a_failing_store_closes_access_and_is_not_asked_again_for_that_tenant(clean, caplog):
    broken = BrokenStore()
    ta.use_store(broken)
    with caplog.at_level(logging.WARNING, logger="krusgraph.tenant_access"):
        assert ta.admit(NEW) == {"allowed": False, "reason": "unavailable"}
    assert broken.gets == 1
    assert ta.admit(NEW) == {"allowed": False, "reason": "unavailable"}     # within ERROR_TTL: not asked again
    assert broken.gets == 1
    assert NEW not in caplog.text and "MarketplaceError" in caplog.text     # the log line names no tenant id
    assert ta.admit(LISTED, listed=frozenset({LISTED})) == {"allowed": True, "via": "setting"}


def test_the_memory_of_failed_tenants_is_cleared_when_it_is_full(monkeypatch, clean):
    monkeypatch.setattr(ta, "MAX_REMEMBERED", 2)
    ta.use_store(BrokenStore())
    ids = [f"0000000{i}-0000-4000-8000-000000000000" for i in range(3)]
    for tid in ids:
        assert ta.admit(tid)["reason"] == "unavailable"
    assert set(ta._failed) == {ids[2]}


def test_the_decision_cache_is_cleared_when_it_is_full(monkeypatch, store):
    monkeypatch.setattr(ta, "MAX_REMEMBERED", 1)
    ta.admit(BUYER, clock=lambda: NOW)
    ta.admit(ENDED, clock=lambda: NOW)
    assert set(ta._decisions) == {ENDED}


def test_forget_one_tenant_drops_only_its_decision(store):
    ta.admit(BUYER, clock=lambda: NOW)
    ta.admit(ENDED, clock=lambda: NOW)
    ta.forget(BUYER.upper())
    assert set(ta._decisions) == {ENDED}


def test_forget_survives_a_billing_cache_that_cannot_be_cleared(monkeypatch, clean):
    class Odd:                        # no _lock: the billing cache expires by itself, forget() must not raise
        pass
    monkeypatch.setattr(billing, "_trials", Odd())
    ta.forget()
    ta.forget(NEW)


# ------------------------------------------------------------------ the automatic trial --------------------------------

def test_auto_trial_when_another_replica_wrote_the_trial_first_is_not_audited_twice(monkeypatch, store):
    monkeypatch.setenv(ta.TABLE_ENV, "table")
    monkeypatch.setenv(ta.AUTO_TRIAL_ENV, "yes")
    first = iso(NOW + 9 * 86400)
    real_status = ta._status

    def racing_status(st, tid, now):                     # the row did not exist when read, and exists when written
        got = real_status(st, tid, now)
        st.put({"PartitionKey": "trial", "RowKey": tid, "first_seen": iso(now), "trial_ends": first,
                "first_product": "workload", "users": "{}", "notice_sent": "", "cap_warned": ""})
        return got
    monkeypatch.setattr(ta, "_status", racing_status)
    got = ta.admit(NEW, clock=lambda: NOW)
    assert got == {"allowed": True, "via": "trial", "trial_ends": first}
    assert store.query(ta.AUDIT_PARTITION) == []
    assert store.get("trial", NEW)[0]["trial_ends"] == first          # left as the other replica wrote it


def test_auto_trial_needs_the_table_switch(monkeypatch, store):
    monkeypatch.setenv(ta.AUTO_TRIAL_ENV, "1")
    assert ta.auto_trial_on() is False
    assert ta.admit(NEW, clock=lambda: NOW) == {"allowed": False, "reason": "no_access"}
    assert store.get("trial", NEW)[0] is None


def test_an_ended_trial_gets_no_second_automatic_trial(monkeypatch, store):
    monkeypatch.setenv(ta.TABLE_ENV, "table")
    monkeypatch.setenv(ta.AUTO_TRIAL_ENV, "1")
    got = ta.admit(ENDED, clock=lambda: NOW)
    assert got == {"allowed": False, "reason": "trial_ended", "trial_ends": iso(NOW - 86400)}


@pytest.mark.parametrize("raw, want", [("abc", billing.TRIAL_DAYS), ("", billing.TRIAL_DAYS), ("0", 1), ("-5", 1),
                                       ("9999", ta.MAX_TRIAL_DAYS), (" 21 ", 21)])
def test_trial_days_falls_back_and_stays_between_one_and_366(monkeypatch, clean, raw, want):
    monkeypatch.setenv(ta.TRIAL_DAYS_ENV, raw)
    assert ta.trial_days() == want


# ------------------------------------------------------------------ the writes -----------------------------------------

def test_grant_trial_with_only_new_leaves_an_existing_row(store):
    before = store.get("trial", ENDED)[0]
    assert ta.grant_trial(store, ENDED.upper(), 30, NOW, only_new=True) == (iso(NOW - 86400), iso(NOW - 86400))
    assert store.get("trial", ENDED)[0] == before


def test_grant_trial_extends_from_now_when_the_trial_already_ended_and_from_its_end_when_running(store):
    assert ta.grant_trial(store, ENDED, 10, NOW) == (iso(NOW - 86400), iso(NOW + 10 * 86400))
    assert ta.grant_trial(store, ENDED, 5, NOW) == (iso(NOW + 10 * 86400), iso(NOW + 15 * 86400))


def test_grant_trial_extends_from_now_when_the_end_cannot_be_read(store):
    store.put({"PartitionKey": "trial", "RowKey": NEW, "trial_ends": "not a date"})
    assert ta.grant_trial(store, NEW, 3, NOW) == ("not a date", iso(NOW + 3 * 86400))


def test_grant_trial_clamps_the_days(store):
    assert ta.grant_trial(store, NEW, 0, NOW)[1] == iso(NOW + 86400)
    assert ta.grant_trial(store, BUYER, 10_000, NOW)[1] == iso(NOW + ta.MAX_TRIAL_DAYS * 86400)


def test_writes_that_keep_losing_the_race_give_up_and_write_nothing(clean):
    st = LosingStore()
    with pytest.raises(RuntimeError, match="trial row kept changing"):
        ta.grant_trial(st, NEW, 7, NOW)
    assert st.puts == 5
    with pytest.raises(RuntimeError, match="access row kept changing"):
        ta.set_revoked(st, NEW, True, NOW)
    assert st.puts == 10
    with pytest.raises(RuntimeError, match="audit row could not be written"):
        ta.audit(st, {"name": "admin-1", "ref": "x"}, "revoke", NEW, {}, NOW)
    assert st.rows == {}


def test_set_revoked_says_what_it_was_and_restores(store):
    assert ta.set_revoked(store, NEW, True, NOW) is False
    assert ta.set_revoked(store, NEW.upper(), True, NOW) is True
    assert ta.admit(NEW, clock=lambda: NOW) == {"allowed": False, "reason": "revoked"}
    assert ta.set_revoked(store, NEW, False, NOW + 1) is True       # forget() drops the cached refusal
    assert ta.admit(NEW, clock=lambda: NOW + 1) == {"allowed": False, "reason": "no_access"}


def test_audit_rows_are_bounded_sort_newest_first_and_update_their_outcome(store):
    old = ta.audit(store, {"name": "A" * 500, "ref": "r" * 99}, "grant_trial", NEW.upper(), {"d": "x" * 2000}, NOW)
    new = ta.audit(store, {}, "revoke", NEW, {}, NOW + 5)
    assert len(old["actor"]) == 120 and len(old["actor_ref"]) == 40 and len(old["detail"]) == 1000
    assert old["tenant"] == NEW and new["actor"] == "" and old["outcome"] == "requested"
    assert [r["action"] for r in ta.recent_audit(store)] == ["revoke", "grant_trial"]
    ta.update_audit(store, old, "done")
    assert store.get(ta.AUDIT_PARTITION, old["RowKey"])[0]["outcome"] == "done"
    assert len(ta.recent_audit(store, limit=1)) == 1


def test_update_audit_writes_the_row_again_when_it_is_gone(store):
    row = ta.audit(store, {"name": "admin-1"}, "revoke", NEW, {}, NOW)
    store.delete(ta.AUDIT_PARTITION, row["RowKey"])
    ta.update_audit(store, row, "failed")
    assert store.get(ta.AUDIT_PARTITION, row["RowKey"])[0]["outcome"] == "failed"


def test_update_audit_gives_up_quietly_after_three_lost_races(clean):
    st = LosingStore()
    ta.update_audit(st, {"PartitionKey": ta.AUDIT_PARTITION, "RowKey": "r1", "outcome": "requested"}, "done")
    assert st.puts == 3 and st.rows == {}


# ------------------------------------------------------------------ the admin page's list ------------------------------

def test_tenants_lists_every_reason_in_the_order_admit_uses(monkeypatch, store):
    monkeypatch.setenv(ta.WORKLOAD_LIST_ENV, f"{LISTED},{REVOKED}")
    monkeypatch.setenv(ta.BLOCK_ENV, f"{BLOCKED},{LISTED}")
    got = {r["tenant"]: r for r in ta.tenants(store, NOW)}
    assert {t: (r["access"], r["why"]) for t, r in got.items()} == {
        LISTED: (False, "blocked by setting"),       # the block list wins over the static list
        BLOCKED: (False, "blocked by setting"),
        REVOKED: (True, "on the setting list"),      # the static list wins over a revocation, as in admit
        BUYER: (True, "subscription"),
        ENDED: (False, "trial ended"),
        BARE: (False, "no access"),
    }
    assert got[LISTED]["listed"] and got[LISTED]["blocked"] and got[REVOKED]["revoked"]
    assert got[BUYER]["subscription"] == "Subscribed" and got[ENDED]["trial_ends"] == iso(NOW - 86400)


def test_tenants_shows_a_revocation_and_a_running_trial(store):
    ta.grant_trial(store, NEW, 5, NOW)
    got = {r["tenant"]: r["why"] for r in ta.tenants(store, NOW)}
    assert got[REVOKED] == "revoked" and got[NEW] == "trial"


def test_tenants_agrees_with_admit_for_every_row(monkeypatch, store):
    monkeypatch.setenv(ta.TABLE_ENV, "table")
    ta.grant_trial(store, NEW, 5, NOW)
    for r in ta.tenants(store, NOW):
        assert ta.admit(r["tenant"], clock=lambda: NOW)["allowed"] is r["access"], r


# ------------------------------------------------------------------ the AU1 and SU2 checks -----------------------------

def test_subscribed_clears_its_memory_of_failures_when_it_is_full(monkeypatch, clean):
    monkeypatch.setenv("KRUSGRAPH_MARKETPLACE", "1")
    monkeypatch.setattr(ta, "MAX_REMEMBERED", 1)

    class Failing:
        def active(self, tid):
            raise mp.MarketplaceError("the table answered HTTP 503", 503)
    monkeypatch.setattr(mp, "store", lambda: Failing())
    assert ta.subscribed(NEW) is False
    assert ta.subscribed(BUYER) is False
    assert set(ta._failed) == {BUYER}


def test_workload_answered_admits_a_subscription_without_asking_the_signup_store(monkeypatch, clean):
    monkeypatch.setenv("KRUSGRAPH_MARKETPLACE", "1")
    asked = []

    class Active:
        def active(self, tid):
            return tid == BUYER
    monkeypatch.setattr(mp, "store", lambda: Active())
    from fabric_backend import onboarding
    monkeypatch.setattr(onboarding, "signup_allowed", lambda tid: asked.append(tid) or False)
    assert ta.workload_answered(BUYER) is True and asked == []
    assert ta.workload_answered(NEW) is False and asked == [NEW]


# ------------------------------------------------------------------ the words ------------------------------------------

def test_the_refusal_names_the_offer_only_when_it_is_an_https_address(monkeypatch, clean):
    monkeypatch.setenv("KRUSGRAPH_MARKETPLACE", "1")
    monkeypatch.setattr(mp, "offer_url", lambda: "https://example.invalid/offer")
    got = ta.refusal(NEW, "trial_ended", iso(NOW - 86400), "/pilot/fabric")
    assert got["upgrade_url"] == "https://example.invalid/offer" and got["trial_ends"] == iso(NOW - 86400)
    assert "(https://example.invalid/offer)" in got["hint"]
    monkeypatch.setattr(mp, "offer_url", lambda: "http://example.invalid/offer")
    assert "upgrade_url" not in ta.refusal(NEW, "trial_ended", "", "/pilot/fabric")


def test_the_refusal_turns_an_unknown_reason_into_no_access_and_an_unreadable_end_into_words(clean):
    got = ta.refusal(NEW, "something else", "", "/pilot/fabric")
    assert got["reason"] == "no_access" and got["kind"] == "tenant_not_allowed" and NEW in got["hint"]
    ended = ta.refusal(NEW, "trial_ended", "not a date", "/pilot/fabric")
    assert "an earlier date" in ended["hint"] and ended["trial_ends"] == "not a date"
    assert ta._parse(None) is None and ta._parse("2026-13-40T00:00:00Z") is None


def test_tenants_shows_an_active_invoice_as_access(monkeypatch, store):
    from fabric_backend import invoice_entitlements as inv
    monkeypatch.setenv(inv.ENV, "1")
    inv.forget()
    store.put({"PartitionKey": inv.PARTITION, "RowKey": f"entra:{ENDED}", "start": "2020-01-01", "end": "2999-12-31"})
    try:
        got = {r["tenant"]: r["why"] for r in ta.tenants(store, NOW)}
        assert got[ENDED] == "invoice"
        assert ta.admit(ENDED, clock=lambda: NOW) == {"allowed": True, "via": "invoice"}
    finally:
        inv.forget()
