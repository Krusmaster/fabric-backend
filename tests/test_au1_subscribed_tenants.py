"""Round AU1 (9 December 2026): a tenant with an active Microsoft Marketplace subscription is answered by the engine
without being on the operator's static allow-list, and the operator's list shows the subscribing tenants that still
need Fabric publishing.

Access (entra.Validator, tenant_access.subscribed): with KRUSGRAPH_MARKETPLACE=1 a tenant outside the static list is
answered while its Marketplace row is Subscribed (free trial included); Suspended, PendingFulfillmentStart,
Unsubscribed and unknown tenants are refused; the static list is unchanged; a store that fails closes access for
tenants outside the list and never touches those on it; with the flag off nothing is read and nothing changes.
The page (/admin/customers): "Needs Fabric publishing" and the operator's "marked published" mark, posted with a key
derived from the metrics token. In-memory store, invented tenant ids, signed with a local key; nothing calls Entra,
Azure or Fabric."""
from tests.changelog_text import changelog_text
import json
import re
import time

import pytest

jwt = pytest.importorskip("jwt")
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

from fabric_backend import activity, entra, marketplace as mp, pages, tenant_access, workload_api  # noqa: E402
from fabric_backend.entra import EntraConfig, TenantNotAllowed, Validator, WorkloadConfig  # noqa: E402

STATIC = "a1a1a1a1-0000-4000-8000-000000000001"       # on the static allow-list (the company tenant, a pilot)
BUYER = "b2b2b2b2-0000-4000-8000-000000000002"        # bought in Marketplace, not on the list
OTHER = "c3c3c3c3-0000-4000-8000-000000000003"        # neither
SUB = "e0e0e0e0-0000-4000-8000-00000000000{}"
WL_ID = "99999999-8888-7777-6666-555555555555"
WL_URI = "https://krusgraph.com/workload/workload/Krusgraph.Modeler"
TOKEN = "au1-test-token-" + "x" * 24


class FakeJWKS:
    def __init__(self, key):
        self.key = key

    def get_signing_key_from_jwt(self, token):
        return type("K", (), {"key": self.key})()


@pytest.fixture(scope="module")
def keys():
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return priv, priv.public_key()


def tok(priv, tid, aud=WL_URI):
    return jwt.encode({"aud": aud, "iss": f"https://login.microsoftonline.com/{tid}/v2.0", "tid": tid,
                       "exp": int(time.time()) + 600, "scp": "user_impersonation", "oid": "user-1"}, priv, algorithm="RS256")


def sub_fields(status="Subscribed", free_trial=False, plan="team"):
    return {"offer": "krusgraph", "plan": plan, "status": status, "free_trial": free_trial, "test": True}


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


@pytest.fixture
def subs(monkeypatch):
    monkeypatch.setenv("KRUSGRAPH_MARKETPLACE", "1")
    tenant_access.forget_failures()
    s = mp.Subscriptions(CountingStore())
    mp.set_store(s)
    yield s
    mp.set_store(None)
    tenant_access.forget_failures()


@pytest.fixture
def wl_cfg():
    return WorkloadConfig(WL_ID, "wl-secret", WL_URI, allowed_tenants={STATIC})


def answered(v, priv, tid) -> bool:
    try:
        return v.validate(tok(priv, tid))["tid"] == tid
    except TenantNotAllowed:
        return False


# ------------------------------------------------------------------ who is answered ---------------------------------

def test_a_subscribed_tenant_is_answered_without_the_static_list(keys, subs, wl_cfg):
    priv, pub = keys
    v = Validator(wl_cfg, FakeJWKS(pub))
    assert not answered(v, priv, BUYER)                       # before the purchase: refused
    subs.record(BUYER, SUB.format(1), sub_fields())
    assert answered(v, priv, BUYER)                           # the replica that wrote the row: at once


def test_a_free_trial_counts_as_subscribed(keys, subs, wl_cfg):
    priv, pub = keys
    subs.record(BUYER, SUB.format(1), sub_fields(free_trial=True, plan="free-trial"))
    assert answered(Validator(wl_cfg, FakeJWKS(pub)), priv, BUYER)


@pytest.mark.parametrize("status", ["Suspended", "PendingFulfillmentStart", "Unsubscribed"])
def test_inactive_subscriptions_are_refused_like_the_entitlement_gate(keys, subs, wl_cfg, status):
    priv, pub = keys
    subs.record(BUYER, SUB.format(1), sub_fields(status=status))
    assert status not in mp.ACTIVE                            # the same set entitlements.check uses
    assert not answered(Validator(wl_cfg, FakeJWKS(pub)), priv, BUYER)
    assert not mp.features(BUYER)


def test_an_unknown_tenant_is_refused_with_the_usual_answer(keys, subs, wl_cfg, monkeypatch):
    from starlette.applications import Starlette
    from fabric_backend import server
    priv, pub = keys
    subs.record(BUYER, SUB.format(1), sub_fields())
    v = Validator(wl_cfg, FakeJWKS(pub))
    with pytest.raises(TenantNotAllowed) as e:
        v.validate(tok(priv, OTHER))
    assert e.value.tenant == OTHER
    monkeypatch.setattr(server, "limiter", None)

    class NoOBO:
        def token(self, *a):
            raise AssertionError("no exchange for a refused tenant")

    c = TestClient(Starlette(routes=workload_api.routes(wl_cfg, v, NoOBO())))
    r = c.post(workload_api.PREFIX + "/review", json={}, headers={"Authorization": f"Bearer {tok(priv, OTHER)}",
                                                                   "Origin": "https://app.fabric.microsoft.com"})
    assert r.status_code == 403 and r.json()["kind"] == "tenant_not_allowed"
    assert BUYER not in r.text and STATIC not in r.text


def test_an_unsubscribe_stops_the_answer(keys, subs, wl_cfg):
    priv, pub = keys
    v = Validator(wl_cfg, FakeJWKS(pub))
    subs.record(BUYER, SUB.format(1), sub_fields())
    assert answered(v, priv, BUYER)
    subs.record(BUYER, SUB.format(1), {"status": "Unsubscribed"})
    assert not answered(v, priv, BUYER)


def test_the_static_list_is_unaffected(keys, subs, wl_cfg):
    priv, pub = keys
    v = Validator(wl_cfg, FakeJWKS(pub))
    before = subs.store.gets
    assert answered(v, priv, STATIC) and answered(v, priv, STATIC.upper().lower())
    assert subs.store.gets == before                          # a tenant on the list never reads the store


def test_the_mcp_validator_takes_the_same_rule(keys, subs):
    priv, pub = keys
    mcp = EntraConfig("https://krusgraph.test/mcp", "11111111-2222-3333-4444-555555555555", "s", allowed_tenants={STATIC})
    v = Validator(mcp, FakeJWKS(pub))
    aud = "https://krusgraph.test/mcp"
    subs.record(BUYER, SUB.format(1), sub_fields())
    assert v.validate(tok(priv, BUYER, aud=aud))["tid"] == BUYER
    assert v.validate(tok(priv, STATIC, aud=aud))["tid"] == STATIC
    with pytest.raises(TenantNotAllowed):
        v.validate(tok(priv, OTHER, aud=aud))


def test_an_empty_static_list_still_means_every_consenting_tenant(keys, subs):
    priv, pub = keys
    v = Validator(WorkloadConfig(WL_ID, "s", WL_URI), FakeJWKS(pub))
    before = subs.store.gets
    assert answered(v, priv, OTHER) and subs.store.gets == before


# ------------------------------------------------------------------ cache and failure ------------------------------

def test_lookups_are_cached_for_a_minute(keys, subs, wl_cfg):
    priv, pub = keys
    clock = [1000.0]
    subs.clock = lambda: clock[0]
    v = Validator(wl_cfg, FakeJWKS(pub))
    assert not answered(v, priv, OTHER)
    n = subs.store.gets
    for _ in range(5):
        assert not answered(v, priv, OTHER)
    assert subs.store.gets == n                               # the refusal is cached too
    # another replica records the purchase: this one sees it once the cached "no row" is older than the TTL
    other_replica = mp.Subscriptions(subs.store)
    other_replica.record(OTHER, SUB.format(3), sub_fields())
    assert not answered(v, priv, OTHER)
    clock[0] += mp.SUBSCRIPTION_TTL + 1
    assert answered(v, priv, OTHER)
    assert mp.SUBSCRIPTION_TTL <= 120


def test_a_store_failure_fails_closed_and_spares_the_static_list(keys, wl_cfg, monkeypatch, caplog):
    priv, pub = keys
    monkeypatch.setenv("KRUSGRAPH_MARKETPLACE", "1")
    tenant_access.forget_failures()
    broken = BrokenStore()
    mp.set_store(mp.Subscriptions(broken))
    try:
        v = Validator(wl_cfg, FakeJWKS(pub))
        with caplog.at_level("WARNING", logger="krusgraph.tenant_access"):
            assert not answered(v, priv, BUYER)
        assert "MarketplaceError" in caplog.text and BUYER not in caplog.text
        n = broken.gets
        assert not answered(v, priv, BUYER) and broken.gets == n          # not asked again for ERROR_TTL
        assert answered(v, priv, STATIC) and broken.gets == n             # the static list never reads it
        clock = [time.monotonic() + tenant_access.ERROR_TTL + 1]
        assert tenant_access.subscribed(BUYER, clock=lambda: clock[0]) is False and broken.gets == n + 1
    finally:
        mp.set_store(None)
        tenant_access.forget_failures()


def test_no_store_configured_fails_closed(keys, wl_cfg, monkeypatch):
    priv, pub = keys
    monkeypatch.setenv("KRUSGRAPH_MARKETPLACE", "1")
    for k in ("KRUSGRAPH_MARKETPLACE_STORE", "KRUSGRAPH_MARKETPLACE_TABLE", "KRUSGRAPH_ENTITLEMENTS_TABLE"):
        monkeypatch.delenv(k, raising=False)
    tenant_access.forget_failures()
    mp.set_store(None)
    try:
        v = Validator(wl_cfg, FakeJWKS(pub))
        assert not answered(v, priv, BUYER) and answered(v, priv, STATIC)
    finally:
        tenant_access.forget_failures()


# ------------------------------------------------------------------ the flag off -----------------------------------

@pytest.mark.parametrize("flag", [None, "0", "off"])
def test_with_the_marketplace_off_nothing_changes_and_nothing_is_read(keys, wl_cfg, monkeypatch, flag):
    priv, pub = keys
    if flag is None:
        monkeypatch.delenv("KRUSGRAPH_MARKETPLACE", raising=False)
    else:
        monkeypatch.setenv("KRUSGRAPH_MARKETPLACE", flag)
    store = CountingStore()
    s = mp.Subscriptions(store)
    s.record(BUYER, SUB.format(1), sub_fields())
    mp.set_store(s)
    try:
        before = store.gets
        v = Validator(wl_cfg, FakeJWKS(pub))
        assert not answered(v, priv, BUYER) and not answered(v, priv, OTHER) and answered(v, priv, STATIC)
        assert store.gets == before
        assert tenant_access.subscribed(BUYER) is False
    finally:
        mp.set_store(None)


def test_not_a_tenant_id_is_never_looked_up(subs):
    before = subs.store.gets
    for value in ("", None, "not-a-guid", "' or 1 eq 1"):
        assert tenant_access.subscribed(value) is False
    assert subs.store.gets == before


def test_the_validator_takes_a_double():
    seen = []
    v = Validator(WorkloadConfig(WL_ID, "s", WL_URI, allowed_tenants={STATIC}), jwks_client=object(),
                  subscribed=lambda t: seen.append(t) or t == BUYER)
    assert v.subscribed(BUYER) and not v.subscribed(OTHER) and seen == [BUYER, OTHER]


# ------------------------------------------------------------------ the operator's list ----------------------------

def test_needs_publishing_lists_active_tenants_until_marked(subs):
    subs.record(BUYER, SUB.format(1), sub_fields())
    subs.record(OTHER, SUB.format(3), sub_fields(status="Suspended"))
    rep = activity.report(subs.store)
    today = activity.day_of(time.time())
    assert [(e["tenant"], e["since"]) for e in rep["needs_publishing"]] == [(BUYER, today)]
    assert rep["published"] == [] and rep["counts"]["needs_publishing"] == 1
    assert "Selected tenants" in rep["publish_notice"] and "sends nothing" in rep["publish_notice"]
    assert activity.mark_published(subs.store, BUYER.upper()) is True
    rep = activity.report(subs.store)
    assert rep["needs_publishing"] == [] and [e["tenant"] for e in rep["published"]] == [BUYER]
    assert rep["published"][0]["fabric_published_at"] == today
    # the mark survives a rewrite of the row (a webhook, a guide step) and can be cleared
    subs.record(BUYER, SUB.format(1), {"plan": "business"})
    subs.mark_step(BUYER, "consented")
    row = subs.tenant(BUYER, cached=False)
    assert row["fabric_published_at"] == today and row["consented"] and row["plan"] == "business"
    assert json.loads(row["subscriptions"])[SUB.format(1)]["since"] == today
    assert activity.mark_published(subs.store, BUYER, on=False) is True
    assert "fabric_published_at" not in subs.tenant(BUYER, cached=False)
    assert [e["tenant"] for e in activity.report(subs.store)["needs_publishing"]] == [BUYER]
    # a tenant without a Marketplace row gets nothing
    assert activity.mark_published(subs.store, OTHER.replace("c3", "d4")) is False
    assert activity.mark_published(subs.store, "not-a-tenant") is False


def test_a_row_from_before_au1_says_since_not_recorded(subs):
    subs.store.put(mp.tenant_row(BUYER, {SUB.format(1): {"status": "Subscribed", "plan": "team"}}))
    rep = activity.report(subs.store)
    assert rep["needs_publishing"][0]["since"] is None
    assert "not recorded" in activity.report_html(rep)


def test_the_publish_key_is_derived_and_short_lived():
    now = time.time()
    k = activity.publish_key(TOKEN, activity.day_of(now))
    assert TOKEN not in k and len(k) == 40
    assert activity.publish_key_ok(TOKEN, k, now) and activity.publish_key_ok(TOKEN, k, now + 86400)
    assert not activity.publish_key_ok(TOKEN, k, now + 2 * 86400)
    assert not activity.publish_key_ok(TOKEN, "", now) and not activity.publish_key_ok("short", k, now)
    assert not activity.publish_key_ok("other-" + TOKEN, k, now)


@pytest.fixture
def client(subs, monkeypatch):
    monkeypatch.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    monkeypatch.setenv("ENTRA_CLIENT_ID", "cid-123")
    monkeypatch.setenv("KRUSGRAPH_METRICS_TOKEN", TOKEN)
    for k in ("KRUSGRAPH_TRIAL", "KRUSGRAPH_ENTITLEMENTS", "KRUSGRAPH_MARKETPLACE"):   # the list reads the rows either way
        monkeypatch.delenv(k, raising=False)
    subs.record(BUYER, SUB.format(1), sub_fields())
    from fabric_backend.server import build_app
    with TestClient(build_app()) as c:
        yield c


def test_only_the_operator_reads_and_marks(client, subs):
    for h in ({}, {"Authorization": "Bearer wrong"}, {"Accept": "text/html"}):
        r = client.get("/admin/customers", headers=h)
        assert r.status_code == 403 and BUYER not in r.text, h
    r = client.post("/admin/customers", data={"token": TOKEN})
    assert r.status_code == 200 and "Needs Fabric publishing (1)" in r.text and BUYER in r.text
    assert TOKEN not in r.text and "Marked published" in r.text
    key = re.search(r'name="publish_key" value="([0-9a-f]{40})"', r.text).group(1)
    # another site's page cannot post the mark: no token, no key, a wrong key, or a key from another token
    for data in ({"tenant": BUYER, "published": "1"},
                 {"publish_key": "0" * 40, "tenant": BUYER, "published": "1"},
                 {"publish_key": activity.publish_key("z" * 40, activity.day_of(time.time())), "tenant": BUYER,
                  "published": "1"}):
        r = client.post("/admin/customers", data=data)
        assert r.status_code == 403 and BUYER not in r.text
    assert "fabric_published_at" not in subs.tenant(BUYER, cached=False)
    r = client.post("/admin/customers", data={"publish_key": key, "tenant": BUYER, "published": "1"})
    assert r.status_code == 200 and "Marked published in Fabric: saved" in r.text
    assert "Needs Fabric publishing (0)" in r.text and "Marked published in Fabric (1)" in r.text
    assert subs.tenant(BUYER, cached=False)["fabric_published_at"] == activity.day_of(time.time())
    r = client.post("/admin/customers", data={"publish_key": key, "tenant": BUYER, "published": "0"})
    assert "Needs Fabric publishing (1)" in r.text
    # JSON with the bearer token: the same list, no key in it
    r = client.get("/admin/customers", headers={"Authorization": "Bearer " + TOKEN})
    body = r.json()
    assert [e["tenant"] for e in body["needs_publishing"]] == [BUYER] and "publish_key" not in r.text
    r = client.post("/admin/customers", headers={"Authorization": "Bearer " + TOKEN},
                    data={"tenant": BUYER, "published": "1"})
    assert r.json()["marked"] == "saved" and r.json()["needs_publishing"] == []


def test_the_page_still_sends_nothing():
    for mod in (activity, tenant_access):
        src = open(mod.__file__, encoding="utf-8").read().lower()
        for word in ("urlopen", "import requests", "smtp", ".emit(", "_http("):
            assert word not in src, (mod.__name__, word)


# ------------------------------------------------------------------ docs ------------------------------------------

def test_privacy_names_the_published_mark():
    md = " ".join(pages.privacy_md().split())
    assert "the day the subscription was first recorded" in md
    assert "added your organisation to the workload's publish list in Fabric" in md


def test_the_docs_say_how_access_is_decided():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    publish = " ".join((root / "docs" / "WORKLOAD-PUBLISH.md").read_text(encoding="utf-8").split())
    assert "KRUSGRAPH_MARKETPLACE=1" in publish and "active Marketplace subscription" in publish
    assert "Needs Fabric publishing" in publish
    assert "AU1" in changelog_text()
    assert entra.__doc__ and "AU1" in entra.__doc__
