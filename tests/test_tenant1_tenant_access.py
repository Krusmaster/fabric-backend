"""Round TENANT1 (17 December 2026): the Fabric workload's access per tenant from the table, an emergency block list,
an optional trial on the first opening after admin consent, plain texts for the refused editor and /pilot/fabric, and an
admin page under /app (tenant_access.py, tenant_admin.py).

Off by default: with none of the switches set, the validator, the refusal and the page are as before and nothing is
read from the store. Who may see and change what: only a signed-in person whose tenant id and object id are on
KRUSGRAPH_APP_ADMINS reaches the admin page or its API; everyone else gets the site's 404; every change writes an audit
row. Invented tenant and object ids, an in-memory store, tokens signed with a local key; nothing calls Entra or Azure."""
from __future__ import annotations
import codecs as _codecs

from tests.changelog_text import changelog_text
import json
import re
import time

import pytest

def _r(s: str) -> str:
    """Names kept out of the public text: stored in rot13, checked in plain form."""
    return _codecs.decode(s, "rot13")


jwt = pytest.importorskip("jwt")
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402
from starlette.applications import Starlette  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

import ap1_support as s  # noqa: E402
from fabric_backend import billing, marketplace as mp, tenant_access as ta, tenant_admin, workload_api  # noqa: E402
from fabric_backend import guided_app  # noqa: E402
from fabric_backend.entra import EntraConfig, TenantNotAllowed, Validator, WorkloadConfig  # noqa: E402

LISTED = "a1a1a1a1-0000-4000-8000-0000000000a1"       # on the static list
TRIAL = "b2b2b2b2-0000-4000-8000-0000000000b2"        # has a running trial row
ENDED = "c3c3c3c3-0000-4000-8000-0000000000c3"        # trial ended, no subscription
BUYER = "d4d4d4d4-0000-4000-8000-0000000000d4"        # active Marketplace subscription
NEW = "e5e5e5e5-0000-4000-8000-0000000000e5"          # nothing at all
WL_ID = "99999999-8888-7777-6666-555555555555"
WL_URI = "https://krusgraph.com/workload/workload/Krusgraph.Modeler"
ADMIN_OID = "0c0c0c0c-0000-4000-8000-00000000000c"
OTHER_OID = "0d0d0d0d-0000-4000-8000-00000000000d"
BANNED = ("seamless", "one-click", "one click", "proven", "certified", "partner", "official", "the only", "faster",
          "quick", "minutes", "save", "saving", "instant", "speed")
SWITCHES = (ta.TABLE_ENV, ta.AUTO_TRIAL_ENV, ta.TRIAL_DAYS_ENV, ta.BLOCK_ENV, tenant_admin.ADMINS_ENV,
            "KRUSGRAPH_MARKETPLACE", "KRUSGRAPH_WORKLOAD_ALLOWED_TENANTS", "KRUSGRAPH_TRIAL")


class FakeJWKS:
    def __init__(self, key):
        self.key = key

    def get_signing_key_from_jwt(self, token):
        return type("K", (), {"key": self.key})()


class CountingStore(mp.MemoryStore):
    def __init__(self):
        super().__init__()
        self.gets = 0

    def get(self, pk, rk):
        self.gets += 1
        return super().get(pk, rk)


class BrokenStore:
    def get(self, pk, rk):
        raise mp.MarketplaceError("the table answered HTTP 503", 503)

    def put(self, row, etag=""):
        raise mp.MarketplaceError("the table answered HTTP 503", 503)

    def query(self, pk, limit=5000):
        raise mp.MarketplaceError("the table answered HTTP 503", 503)


@pytest.fixture(scope="module")
def keys():
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return priv, priv.public_key()


def wtok(priv, tid, aud=WL_URI):
    return jwt.encode({"aud": aud, "iss": f"https://login.microsoftonline.com/{tid}/v2.0", "tid": tid,
                       "exp": int(time.time()) + 600, "scp": "user_impersonation", "oid": "user-1"}, priv, algorithm="RS256")


def iso(t):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


@pytest.fixture
def store(monkeypatch):
    for k in SWITCHES:
        monkeypatch.delenv(k, raising=False)
    st = CountingStore()
    now = time.time()
    st.put({"PartitionKey": "trial", "RowKey": TRIAL, "first_seen": iso(now - 86400), "trial_ends": iso(now + 5 * 86400),
            "first_product": "workload", "users": "{}", "notice_sent": "", "cap_warned": ""})
    st.put({"PartitionKey": "trial", "RowKey": ENDED, "first_seen": iso(now - 40 * 86400), "trial_ends": iso(now - 86400),
            "first_product": "workload", "users": "{}", "notice_sent": "", "cap_warned": ""})
    st.put({"PartitionKey": "marketplace", "RowKey": BUYER, "status": "Subscribed", "subscriptions": "{}"})
    ta.use_store(st)
    st.gets = 0
    yield st
    ta.use_store(None)
    billing.set_trials(None)


def workload_cfg(listed=(LISTED,)):
    return WorkloadConfig(WL_ID, "s", WL_URI, "user_impersonation", set(listed))


def validator(keys, cfg=None):
    return Validator(cfg or workload_cfg(), FakeJWKS(keys[1]), subscribed=lambda tid: False)


def refused(v, priv, tid):
    with pytest.raises(TenantNotAllowed) as e:
        v.validate(wtok(priv, tid))
    return e.value


# ------------------------------------------------------------------ off by default --------------------------------------

def test_with_every_switch_off_the_workload_answers_as_before_and_reads_nothing(keys, store):
    v = validator(keys)
    assert v.validate(wtok(keys[0], LISTED))["tid"] == LISTED
    for tid in (TRIAL, ENDED, BUYER, NEW):
        e = refused(v, keys[0], tid)
        assert e.reason == ""
    assert store.gets == 0
    # the refusal is the text it was before TENANT1
    body = workload_api.tenant_refusal(NEW)
    assert body["error"] == "Krusgraph is not turned on for your organisation yet."
    assert "only in Kruse Consulting AB's own tenant" in body["hint"] and "steps" not in body
    # an empty list still means any consenting tenant
    open_v = validator(keys, workload_cfg(listed=()))
    assert open_v.validate(wtok(keys[0], NEW))["tid"] == NEW
    assert ta.pilot_html() == ""


def test_the_pilot_page_is_unchanged_with_the_switch_off_and_has_the_steps_with_it_on(monkeypatch, store):
    from fabric_backend import pages
    off = pages.render("/pilot/fabric")
    assert "How your organisation gets access" not in off and "{{" not in off
    monkeypatch.setenv(ta.TABLE_ENV, "table")
    on = pages.render("/pilot/fabric")
    assert "{{" not in on
    section = re.search(r'<section id="access".*?</section>', on, re.S).group(0)
    text = re.sub(r"<[^>]+>", " ", section).lower()
    for words in ("admin consent", "trial or access", "microsoft marketplace", "what to do next"):
        assert words in text, words
    for word in BANNED:
        assert word not in text, word
    monkeypatch.setenv(ta.AUTO_TRIAL_ENV, "1")
    monkeypatch.setenv(ta.TRIAL_DAYS_ENV, "21")
    text = re.sub(r"<[^>]+>", " ", pages.render("/pilot/fabric")).lower()
    assert "21-day trial starts" in text


# ------------------------------------------------------------------ access from the table ------------------------------

def test_with_the_table_on_a_trial_or_a_subscription_admits_and_an_ended_trial_does_not(monkeypatch, keys, store):
    monkeypatch.setenv(ta.TABLE_ENV, "table")
    v = validator(keys)
    for tid in (LISTED, TRIAL, BUYER):
        assert v.validate(wtok(keys[0], tid))["tid"] == tid
    e = refused(v, keys[0], ENDED)
    assert e.reason == "trial_ended" and e.trial_ends
    assert refused(v, keys[0], NEW).reason == "no_access"
    # nothing was written without the auto-trial switch
    assert store.query("trial") and all(r["RowKey"] != NEW for r in store.query("trial"))
    # an empty static list no longer means everyone while the table is on
    assert refused(validator(keys, workload_cfg(listed=())), keys[0], NEW).reason == "no_access"


def test_the_mcp_servers_validator_is_not_changed_by_the_table_switch(monkeypatch, keys, store):
    monkeypatch.setenv(ta.TABLE_ENV, "table")
    cfg = EntraConfig("https://kg.example.com/mcp", WL_ID, "s")
    v = Validator(cfg, FakeJWKS(keys[1]), subscribed=lambda tid: False)
    assert v.validate(wtok(keys[0], NEW, aud=cfg.public_url))["tid"] == NEW


def test_the_static_list_never_depends_on_the_store_and_others_are_closed_when_it_fails(monkeypatch, keys, store):
    monkeypatch.setenv(ta.TABLE_ENV, "table")
    ta.use_store(BrokenStore())
    v = validator(keys)
    assert v.validate(wtok(keys[0], LISTED))["tid"] == LISTED
    for tid in (TRIAL, BUYER):
        assert refused(v, keys[0], tid).reason == "unavailable"


def test_a_revoked_tenant_is_refused_whatever_its_trial_or_subscription_says(monkeypatch, keys, store):
    monkeypatch.setenv(ta.TABLE_ENV, "table")
    v = validator(keys)
    for tid in (TRIAL, BUYER):
        ta.set_revoked(store, tid, True, time.time())
        assert refused(v, keys[0], tid).reason == "revoked"
        ta.set_revoked(store, tid, False, time.time())
        assert v.validate(wtok(keys[0], tid))["tid"] == tid


def test_the_block_list_wins_over_the_list_the_table_and_the_mcp_server(monkeypatch, keys, store):
    monkeypatch.setenv(ta.BLOCK_ENV, f"{LISTED}, {BUYER}")
    v = validator(keys)
    assert refused(v, keys[0], LISTED).reason == "blocked"               # the table switch is not needed for it
    monkeypatch.setenv(ta.TABLE_ENV, "table")
    assert refused(v, keys[0], BUYER).reason == "blocked"
    cfg = EntraConfig("https://kg.example.com/mcp", WL_ID, "s")
    mcp = Validator(cfg, FakeJWKS(keys[1]), subscribed=lambda tid: True)
    with pytest.raises(TenantNotAllowed):
        mcp.validate(wtok(keys[0], LISTED, aud=cfg.public_url))
    body = workload_api.tenant_refusal(LISTED, "blocked")
    assert body["reason"] == "blocked" and body["error"] == "Krusgraph is turned off for your organisation."


def test_auto_trial_starts_once_on_the_first_opening_with_the_set_length_and_is_audited(monkeypatch, keys, store):
    monkeypatch.setenv(ta.TABLE_ENV, "table")
    monkeypatch.setenv(ta.AUTO_TRIAL_ENV, "1")
    monkeypatch.setenv(ta.TRIAL_DAYS_ENV, "14")
    v = validator(keys)
    before = time.time()
    assert v.validate(wtok(keys[0], NEW))["tid"] == NEW
    row = store.get("trial", NEW)[0]
    ends = ta._parse(row["trial_ends"])
    assert before + 14 * 86400 - 5 <= ends <= time.time() + 14 * 86400 + 5
    assert row["users"] == "{}" and row["notice_sent"] == ""            # billing's own row shape
    ta.forget()
    assert v.validate(wtok(keys[0], NEW))["tid"] == NEW
    audits = store.query(ta.AUDIT_PARTITION)
    assert [a["action"] for a in audits] == ["auto_trial"] and audits[0]["tenant"] == NEW and audits[0]["at"]
    # an ended trial does not get a second one, and a revoked tenant gets none
    assert refused(v, keys[0], ENDED).reason == "trial_ended"
    other = "f6f6f6f6-0000-4000-8000-0000000000f6"
    ta.set_revoked(store, other, True, time.time())
    assert refused(v, keys[0], other).reason == "revoked" and store.get("trial", other)[0] is None
    # without the table switch the auto-trial switch does nothing
    monkeypatch.delenv(ta.TABLE_ENV)
    assert not ta.auto_trial_on()


def test_billing_reads_the_same_trial_row(monkeypatch, store):
    monkeypatch.setenv("KRUSGRAPH_TRIAL", "1")
    billing.set_trials(billing.Trials(store, emit=lambda e: None))
    assert billing.decide(TRIAL, None, write=True, product="workload")["state"] == "trial"
    ta.grant_trial(store, ENDED, 10, time.time())
    assert billing.decide(ENDED, None, write=True, product="workload")["state"] == "trial"


# ------------------------------------------------------------------ the texts -------------------------------------------

@pytest.mark.parametrize("reason", ["no_access", "trial_ended", "revoked", "unavailable"])
def test_the_refusal_explains_the_three_steps_and_what_to_do_next(monkeypatch, keys, store, reason):
    monkeypatch.setenv(ta.TABLE_ENV, "table")
    body = workload_api.tenant_refusal(NEW, reason, iso(time.time() - 86400) if reason == "trial_ended" else "")
    assert body["kind"] == "tenant_not_allowed" and body["reason"] == reason and body["tenant"] == NEW
    hint = body["hint"].lower()
    for words in ("admin consent", "trial", "microsoft marketplace", "what to do next", "nothing was read or changed"):
        assert words in hint, words
    for word in BANNED:
        assert word not in hint and word not in body["error"].lower(), word
    ids = set(re.findall(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", json.dumps(body)))
    assert ids <= {NEW}                                                   # only the user's own tenant id
    assert _r("xehfr") not in json.dumps(body).lower()


def test_the_editor_gets_the_reason_from_the_workload_route(monkeypatch, keys, store):
    monkeypatch.setenv(ta.TABLE_ENV, "table")

    class NoOBO:
        def token(self, *a):
            raise AssertionError("no exchange for a refused tenant")
    c = TestClient(Starlette(routes=workload_api.routes(workload_cfg(), validator(keys), NoOBO())))
    r = c.post(workload_api.PREFIX + "/review", json={},
               headers={"Authorization": f"Bearer {wtok(keys[0], ENDED)}", "Origin": "https://app.fabric.microsoft.com"})
    assert r.status_code == 403 and r.json()["reason"] == "trial_ended"
    assert r.json()["error"] == "Your organisation's Krusgraph trial has ended."


# ------------------------------------------------------------------ the admin page: who may see and change what ---------

def client(app):
    return TestClient(app, base_url=s.ORIGIN, follow_redirects=False)


def admin_app(monkeypatch, keys, admins: str | None):
    app, _, fake = s.entra_app(monkeypatch, keys)
    if admins is None:
        monkeypatch.delenv(tenant_admin.ADMINS_ENV, raising=False)
    else:
        monkeypatch.setenv(tenant_admin.ADMINS_ENV, admins)
    return app, fake


def api(c, body, **headers):
    return c.post(guided_app.ADMIN_API, content=json.dumps(body),
                  headers={"Origin": s.ORIGIN, "Content-Type": "application/json", **headers})


def key_of(page: str) -> str:
    return re.search(r'name="key" value="([0-9a-f]{32})"', page).group(1)


@pytest.mark.parametrize("admins", [None, "", f"{s.OTHER}:{ADMIN_OID}", f"{s.TID}:{OTHER_OID}", "not-a-pair"])
def test_the_admin_page_and_api_are_the_sites_404_for_anyone_not_named(monkeypatch, keys, store, admins):
    app, fake = admin_app(monkeypatch, keys, admins)
    with client(app) as c:
        for method, path in (("GET", guided_app.ADMIN), ("POST", guided_app.ADMIN_FORM), ("POST", guided_app.ADMIN_API)):
            assert c.request(method, path, headers={"Origin": s.ORIGIN}).status_code == 404, (method, path)   # signed out
        assert s.sign_in(c, fake, s.tok(keys[0], oid=ADMIN_OID)).status_code == 302
        assert c.get(guided_app.ADMIN, headers={"Accept": "text/html"}).status_code == 404
        assert api(c, {"action": "list"}).status_code == 404
        assert api(c, {"action": "trial", "tenant": NEW, "days": 5}).status_code == 404
        r = c.post(guided_app.ADMIN_FORM, data={"action": "trial", "tenant": NEW, "days": "5"}, headers={"Origin": s.ORIGIN})
        assert r.status_code == 404
    assert store.get("trial", NEW)[0] is None and not store.query(ta.AUDIT_PARTITION)


def test_a_signed_in_person_who_is_not_an_admin_gets_404(monkeypatch, keys, store):
    app, fake = admin_app(monkeypatch, keys, f"{s.TID}:{ADMIN_OID}")
    with client(app) as c:
        s.sign_in(c, fake, s.tok(keys[0], oid=OTHER_OID))
        assert c.get(guided_app.PATH).status_code == 200                  # the app itself still works for them
        assert c.get(guided_app.ADMIN).status_code == 404
        assert api(c, {"action": "revoke", "tenant": BUYER}).status_code == 404
    assert store.get(ta.ACCESS_PARTITION, BUYER)[0] is None


def test_an_admin_lists_grants_extends_revokes_and_restores_and_each_change_is_audited(monkeypatch, keys, store):
    monkeypatch.setenv(ta.TABLE_ENV, "table")
    monkeypatch.setenv("KRUSGRAPH_WORKLOAD_ALLOWED_TENANTS", LISTED)
    app, fake = admin_app(monkeypatch, keys, f"{s.TID}:{ADMIN_OID.upper()}")
    wv = validator(keys)
    with client(app) as c:
        s.sign_in(c, fake, s.tok(keys[0], oid=ADMIN_OID))
        listed = api(c, {"action": "list"}).json()
        by = {t["tenant"]: t for t in listed["tenants"]}
        assert by[LISTED]["why"] == "on the setting list" and by[TRIAL]["access"] and not by[ENDED]["access"]
        assert by[BUYER]["why"] == "subscription" and listed["switches"]["table"] is True
        # grant: a new tenant gets in at once, without a restart
        assert refused(wv, keys[0], NEW).reason == "no_access"
        r = api(c, {"action": "trial", "tenant": NEW, "days": 7, "note": "invented pilot"})
        assert r.status_code == 200 and r.json()["trial_ends"]
        assert wv.validate(wtok(keys[0], NEW))["tid"] == NEW
        # extend: from the later of now and the current end
        first = ta._parse(store.get("trial", NEW)[0]["trial_ends"])
        api(c, {"action": "trial", "tenant": NEW, "days": 3})
        assert abs(ta._parse(store.get("trial", NEW)[0]["trial_ends"]) - (first + 3 * 86400)) < 2
        # revoke and restore
        assert api(c, {"action": "revoke", "tenant": NEW}).json()["revoked"] is True
        assert refused(wv, keys[0], NEW).reason == "revoked"
        assert api(c, {"action": "restore", "tenant": NEW}).status_code == 200
        assert wv.validate(wtok(keys[0], NEW))["tid"] == NEW
        # a tenant on the setting list is not revoked here; bad input is refused
        assert api(c, {"action": "revoke", "tenant": LISTED}).status_code == 409
        assert api(c, {"action": "trial", "tenant": "nope", "days": 3}).status_code == 400
        assert api(c, {"action": "trial", "tenant": NEW, "days": 0}).status_code == 400
        assert api(c, {"action": "delete", "tenant": NEW}).status_code == 400
        # the JSON API takes this site's JSON only
        assert api(c, {"action": "list"}, Origin="https://evil.example").status_code == 403
        assert c.post(guided_app.ADMIN_API, data={"action": "list"}, headers={"Origin": s.ORIGIN}).status_code == 403
    audits = store.query(ta.AUDIT_PARTITION)
    assert [a["action"] for a in audits] == ["restore", "revoke", "trial", "trial"]      # newest first
    for a in audits:
        assert a["actor"] == s.NAME and a["tenant"] == NEW and a["at"] and a["outcome"].startswith("done")
    assert json.loads(audits[-1]["detail"]) == {"days": 7, "note": "invented pilot"}


def test_the_admin_page_shows_the_tenants_and_its_forms_need_the_session_key(monkeypatch, keys, store):
    app, fake = admin_app(monkeypatch, keys, f"{s.TID}:{ADMIN_OID}")
    with client(app) as c:
        s.sign_in(c, fake, s.tok(keys[0], oid=ADMIN_OID))
        page = c.get(guided_app.ADMIN, headers={"Accept": "text/html"})
        assert page.status_code == 200 and "noindex" in page.headers["x-robots-tag"]
        assert TRIAL in page.text and BUYER in page.text and "<script" not in page.text
        key = key_of(page.text)
        form = {"action": "trial", "tenant": NEW, "days": "5"}
        assert c.post(guided_app.ADMIN_FORM, data=form, headers={"Origin": s.ORIGIN}).status_code == 403       # no key
        assert c.post(guided_app.ADMIN_FORM, data={**form, "key": "0" * 32}, headers={"Origin": s.ORIGIN}).status_code == 403
        assert c.post(guided_app.ADMIN_FORM, data={**form, "key": key},
                      headers={"Origin": "https://evil.example"}).status_code == 403
        assert store.get("trial", NEW)[0] is None
        r = c.post(guided_app.ADMIN_FORM, data={**form, "key": key}, headers={"Origin": s.ORIGIN})
        assert r.status_code == 200 and f"Done: trial for {NEW}." in r.text
        assert store.get("trial", NEW)[0] is not None and NEW in r.text


def test_nothing_changes_without_an_audit_row_and_an_unreachable_store_is_a_503(monkeypatch, store):
    class NoAudit(mp.MemoryStore):
        def put(self, row, etag=""):
            if row["PartitionKey"] == ta.AUDIT_PARTITION:
                raise mp.MarketplaceError("the table answered HTTP 503", 503)
            return super().put(row, etag)
    st = NoAudit()
    got, status = tenant_admin.handle({"action": "trial", "tenant": NEW, "days": 5}, {"name": "x"}, store=st)
    assert status == 503 and st.get("trial", NEW)[0] is None
    got, status = tenant_admin.handle({"action": "list"}, {"name": "x"}, store=BrokenStore())
    assert status == 503 and got["kind"] == "unavailable"


def test_the_changelog_names_the_round():
    from pathlib import Path
    log = changelog_text()
    head = log.split("## ", 2)[1]
    assert "Round TENANT1:" in head
