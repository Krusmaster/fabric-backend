"""2026-12-09, round OT1: the getting-started guide without a purchase (/welcome, fabric_backend/marketplace.py).

The founder's request of 9 December 2026: someone who tries Krusgraph without buying gets OB1's three steps. /welcome
signs in any work account (the same sign-in, cookie and /marketplace/guide as OB1), sends a tenant with an active
subscription to /marketplace/welcome, and otherwise renders OB1's guide_html with the list's own address, a trial line
when the trial switch is on (read, never written) and a quiet "Buy through Microsoft Marketplace" link. A tenant without
a marketplace row keeps its progress in a row of its own (PartitionKey "guide"): flags and dates only, written on the
first marked step. Fakes only: nothing here calls Entra, Azure or Fabric."""
import json
import logging
import re
import time
from urllib.parse import parse_qs, urlsplit

import pytest

pytest.importorskip("jwt")
from starlette.testclient import TestClient  # noqa: E402

from fabric_backend import billing, marketplace as mp, pages, server  # noqa: E402
from test_marketplace import (APP_ID, BUYER_TID, OTHER_TID, OUR_TID, SUB, FakeAPI, FakeSignIn, _paths,  # noqa: E402
                              landing_app)

SECRETS = ("fulfilment-secret-value", "site-secret-value", "c0de")
TRIER = OTHER_TID                                   # an organisation that has bought nothing


@pytest.fixture
def api():
    return FakeAPI()


@pytest.fixture
def subs():
    return mp.Subscriptions(mp.MemoryStore())


@pytest.fixture(autouse=True)
def _no_trial(monkeypatch):
    for name in ("KRUSGRAPH_TRIAL", "KRUSGRAPH_TRIAL_EXEMPT_TENANTS", "KRUSGRAPH_PUBLISHER_TENANT_ID",
                 "KRUSGRAPH_MARKETPLACE_TENANT_ID", "KRUSGRAPH_MARKETPLACE_OFFER_URL"):
        monkeypatch.delenv(name, raising=False)


def _state(loc: str) -> str:
    return parse_qs(urlsplit(loc).query)["state"][0]


def signed_in(api, subs, monkeypatch, tid=TRIER):
    """A browser that opened /welcome and came back from the sign-in."""
    c = landing_app(api, subs, FakeSignIn(tid=tid), monkeypatch)
    r = c.get("/welcome", follow_redirects=False)
    assert r.status_code == 302
    back = c.get("/marketplace/callback", params={"code": "c0de", "state": _state(r.headers["location"])},
                 follow_redirects=False)
    return c, back


def _csrf(text: str) -> str:
    return re.search(r'action="/marketplace/guide"[^>]*><input type="hidden" name="csrf" value="([^"]+)"', text).group(1)


def _consent_link(text: str) -> str:
    return re.search(r'href="(https://login\.microsoftonline\.com/[^"]+/adminconsent\?[^"]+)"', text).group(1).replace("&amp;", "&")


# ------------------------------------------------------------------ access: who sees the list ---------------------

def test_welcome_without_a_cookie_signs_in_and_comes_back_to_welcome(api, subs, monkeypatch):
    c, back = signed_in(api, subs, monkeypatch)
    assert back.status_code == 303 and back.headers["location"] == "/welcome"
    assert mp.GUIDE_COOKIE in back.headers.get("set-cookie", "")
    page = c.get("/welcome")
    assert page.status_code == 200 and TRIER in page.text and "No purchase is needed" in page.text
    for words in ("Get started with Krusgraph", "Approve the app for your organisation", "Choose your way in",
                  "Check your own tables", 'href="/welcome"', "Buy through Microsoft Marketplace"):
        assert words in page.text, words
    assert 'href="/marketplace/welcome"' not in page.text                       # the list's own address, not OB1's
    assert page.headers["cache-control"] == "no-store" and "noindex" in page.text
    assert not any("/subscriptions/" in u for _, u, _ in api.calls)              # no fulfilment call at all


def test_welcome_sign_in_url_is_the_same_app_and_redirect_uri(api, subs, monkeypatch):
    c = landing_app(api, subs, FakeSignIn(), monkeypatch)
    loc = c.get("/welcome", follow_redirects=False).headers["location"]
    assert loc.startswith("https://login.microsoftonline.com/organizations/oauth2/v2.0/authorize?")
    assert "redirect_uri=https%3A%2F%2Ftestserver%2Fmarketplace%2Fcallback" in loc


def test_a_used_or_foreign_sign_in_state_is_refused(api, subs, monkeypatch):
    c = landing_app(api, subs, FakeSignIn(tid=TRIER), monkeypatch)
    loc = c.get("/welcome", follow_redirects=False).headers["location"]
    assert c.get("/marketplace/callback", params={"code": "c0de", "state": "not-this-one"}).status_code == 400
    c2 = landing_app(api, subs, FakeSignIn(tid=TRIER), monkeypatch)              # another browser, no flow cookie
    assert c2.get("/marketplace/callback", params={"code": "c0de", "state": _state(loc)}).status_code == 400


def test_a_hand_made_cookie_is_refused(api, subs, monkeypatch):
    c = landing_app(api, subs, FakeSignIn(), monkeypatch)
    c.cookies.set(mp.GUIDE_COOKIE, mp._seal({"tid": TRIER, "csrf": "x", "at": int(time.time())}, b"wrong key"),
                  domain="testserver")
    assert c.get("/welcome", follow_redirects=False).status_code == 302          # back to the sign-in
    assert c.post("/marketplace/guide", data={"csrf": "x", "step": "consented"}).status_code == 400
    assert subs.guide_row(TRIER) is None


def test_a_personal_account_is_asked_for_a_work_account(api, subs, monkeypatch):
    _, page = signed_in(api, subs, monkeypatch, tid=mp.MSA_TENANT)
    assert page.status_code == 200 and "personal Microsoft account" in page.text and "work" in page.text
    assert 'href="/welcome"' in page.text and "/check?example=sample" in page.text
    assert mp.GUIDE_COOKIE not in page.headers.get("set-cookie", "")
    assert "Choose your way in" not in page.text


def test_an_active_subscription_goes_to_the_marketplace_list(api, subs, monkeypatch):
    subs.record(TRIER, SUB, {"offer": "krusgraph-dev", "plan": "team", "status": "Subscribed"})
    c, _ = signed_in(api, subs, monkeypatch)
    r = c.get("/welcome", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/marketplace/welcome"
    assert "subscription is active" in c.get("/marketplace/welcome").text


def test_an_inactive_subscription_sees_the_trial_list_with_its_row(api, subs, monkeypatch):
    subs.record(TRIER, SUB, {"status": "Unsubscribed"})
    subs.mark_step(TRIER, "way_chosen")
    c, _ = signed_in(api, subs, monkeypatch)
    page = c.get("/welcome")
    step2 = page.text.split('id="step-2"', 1)[1].split('id="step-3"', 1)[0]
    assert page.status_code == 200 and "<strong>Done</strong>" in step2
    r = c.post("/marketplace/guide", data={"csrf": _csrf(page.text), "step": "consented"}, follow_redirects=False)
    assert r.headers["location"] == "/welcome#step-1"
    assert subs.tenant(TRIER, cached=False)["consented"] is True and subs.guide_row(TRIER) is None


def test_marketplace_welcome_without_a_subscription_points_to_welcome(api, subs, monkeypatch):
    c = landing_app(api, subs, FakeSignIn(tid=TRIER), monkeypatch)
    loc = c.get("/marketplace/welcome", follow_redirects=False).headers["location"]
    page = c.get("/marketplace/callback", params={"code": "c0de", "state": _state(loc)})
    assert "no Krusgraph subscription for your organisation" in page.text and 'href="/welcome"' in page.text
    assert "Choose your way in" in c.get("/welcome").text                        # the same cookie opens /welcome


# ------------------------------------------------------------------ marking steps, what is stored -----------------

def test_opening_the_list_stores_nothing(api, subs, monkeypatch):
    c, _ = signed_in(api, subs, monkeypatch)
    c.get("/welcome")
    assert subs.store.rows == {}


def test_steps_are_stored_in_a_guide_row_with_flags_and_dates_only(api, subs, monkeypatch):
    c, _ = signed_in(api, subs, monkeypatch)
    page = c.get("/welcome")
    csrf = _csrf(page.text)
    r = c.post("/marketplace/guide", data={"csrf": csrf, "step": "way_chosen", "way": "fabric"},
               headers={"Origin": "https://testserver"}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/docs/tutorials/first-item"
    r = c.post("/marketplace/guide", data={"csrf": csrf, "step": "consented"}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/welcome#step-1"
    row = subs.guide_row(TRIER)
    assert set(row) - {"_etag"} == {"PartitionKey", "RowKey", "consented", "consented_at", "way_chosen", "way_chosen_at"}
    assert row["PartitionKey"] == mp.GUIDE_PARTITION and row["RowKey"] == TRIER
    assert re.match(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$", row["consented_at"])
    assert subs.tenant(TRIER, cached=False) is None                               # no row pretending a subscription
    assert {k[0] for k in subs.store.rows} == {mp.GUIDE_PARTITION}
    flat = json.dumps(row)
    for personal in ("someone", "oid", "email", "name", "puid"):
        assert personal not in flat, personal
    again = c.get("/welcome").text
    assert again.count("<strong>Done</strong>") == 2 and "Mark this step done" not in again
    assert subs.mark_guide(TRIER, "consented")["consented_at"] == row["consented_at"]   # the first date stays
    with pytest.raises(ValueError):
        subs.mark_guide(TRIER, "email")
    with pytest.raises(ValueError):
        subs.mark_guide("not-a-tenant", "consented")


def test_marking_needs_the_cookie_csrf_and_origin(api, subs, monkeypatch):
    c, _ = signed_in(api, subs, monkeypatch)
    csrf = _csrf(c.get("/welcome").text)
    assert c.post("/marketplace/guide", data={"csrf": "wrong", "step": "consented"}).status_code == 400
    assert c.post("/marketplace/guide", data={"csrf": csrf, "step": "consented"},
                  headers={"Origin": "https://evil.example"}).status_code == 400
    assert c.post("/marketplace/guide", data={"csrf": csrf, "step": "way_chosen", "way": "https://evil.example"}).status_code == 400
    assert c.post("/marketplace/guide", data={"csrf": csrf, "step": "subscribed"}).status_code == 400
    other = landing_app(api, subs, FakeSignIn(tid=TRIER), monkeypatch)            # another browser: no cookie
    assert other.post("/marketplace/guide", data={"csrf": csrf, "step": "consented"}).status_code == 400
    assert subs.guide_row(TRIER) is None


def test_one_tenants_cookie_marks_only_that_tenant(api, subs, monkeypatch):
    c, _ = signed_in(api, subs, monkeypatch, tid=TRIER)
    c.post("/marketplace/guide", data={"csrf": _csrf(c.get("/welcome").text), "step": "consented"})
    assert subs.guide_row(TRIER)["consented"] is True
    assert subs.guide_row(BUYER_TID) is None and subs.tenant(BUYER_TID, cached=False) is None


def test_admin_consent_return_marks_the_guide_row_and_links_back_to_welcome(api, subs, monkeypatch):
    c, _ = signed_in(api, subs, monkeypatch)
    link = _consent_link(c.get("/welcome").text)
    q = parse_qs(urlsplit(link).query)
    assert urlsplit(link).path == f"/{TRIER}/adminconsent" and q["redirect_uri"] == ["https://testserver/consent/done"]
    state = q["state"][0]
    assert not mp.consent_returned({"admin_consent": "True", "tenant": BUYER_TID, "state": state})   # another tenant
    assert not mp.consent_returned({"error": "access_denied", "tenant": TRIER, "state": state})
    assert subs.guide_row(TRIER) is None
    assert mp.consent_returned({"admin_consent": "True", "tenant": TRIER, "state": state}) == "/welcome"
    assert subs.guide_row(TRIER)["consented"] is True and subs.tenant(TRIER, cached=False) is None
    page = pages.consent_done_html({"admin_consent": "True", "tenant": TRIER}, guide="/welcome")
    assert 'href="/welcome">Back to the list' in page
    assert 'href="/marketplace/welcome">Back to the list' in pages.consent_done_html({"admin_consent": "True"}, guide=True)
    assert 'href="/marketplace/welcome">' in pages.consent_done_html({"admin_consent": "True"}, guide="https://evil.example")


def test_admin_consent_for_a_subscriber_still_marks_the_marketplace_row(api, subs, monkeypatch):
    subs.record(BUYER_TID, SUB, {"status": "Subscribed"})
    landing_app(api, subs, FakeSignIn(), monkeypatch)                              # sets the consent hook
    key = mp.hmac.new(b"fulfilment-secret-value", b"krusgraph marketplace landing cookies", mp.hashlib.sha256).digest()
    state = mp.consent_state(BUYER_TID, key)
    assert mp.consent_returned({"admin_consent": "True", "tenant": BUYER_TID, "state": state}) == "/marketplace/welcome"
    assert subs.tenant(BUYER_TID, cached=False)["consented"] is True and subs.guide_row(BUYER_TID) is None


# ------------------------------------------------------------------ the trial line and the buy pointer ------------

def test_trial_line_reads_the_trial_row_and_never_writes(api, subs, monkeypatch):
    monkeypatch.setenv("KRUSGRAPH_TRIAL", "1")
    c, _ = signed_in(api, subs, monkeypatch)
    assert "trial starts with its first sign-in" in c.get("/welcome").text
    assert subs.store.get(billing.PARTITION, TRIER)[0] is None                    # opening the list starts no trial
    future = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + 10 * 86400))
    subs.store.put({"PartitionKey": billing.PARTITION, "RowKey": TRIER, "first_seen": "2026-12-01T00:00:00Z",
                    "trial_ends": future, "users": "{}"})
    assert "trial runs until " + billing.date_words(future) in c.get("/welcome").text
    row, etag = subs.store.get(billing.PARTITION, TRIER)
    subs.store.put({**row, "trial_ends": "2020-01-31T00:00:00Z"}, etag)
    text = c.get("/welcome").text
    assert "trial ended on 31 January 2020" in text and "creating in Fabric needs a subscription" in text
    monkeypatch.setenv("KRUSGRAPH_TRIAL_EXEMPT_TENANTS", TRIER)
    assert "Your organisation's trial" not in c.get("/welcome").text


def test_no_trial_line_with_the_switch_off(api, subs, monkeypatch):
    c, _ = signed_in(api, subs, monkeypatch)
    assert "Your organisation's trial" not in c.get("/welcome").text


def _without_hidden_values(html: str) -> str:
    """The page with the value of every hidden input removed: those values are machine tokens, not words a reader sees."""
    def strip(tag: re.Match) -> str:
        t = tag.group(0)
        return re.sub(r'\svalue="[^"]*"', "", t) if re.search(r'\stype="hidden"', t) else t
    return re.sub(r"<input\b[^>]*>", strip, html)


def test_buy_pointer_uses_the_offer_url_and_names_no_price(api, subs, monkeypatch):
    monkeypatch.setenv("KRUSGRAPH_MARKETPLACE_OFFER_URL", "https://marketplace.microsoft.com/en-us/product/x")
    c, _ = signed_in(api, subs, monkeypatch)
    text = c.get("/welcome").text
    assert '<a href="https://marketplace.microsoft.com/en-us/product/x">Buy through Microsoft Marketplace</a>' in text
    assert pages.marketplace_url() in text
    # Hidden inputs carry random tokens (csrf) that can spell "usd" or "eur" by chance; scan everything else.
    lower = _without_hidden_values(text).lower()
    for banned in ("$", "€", "sek", "usd", "eur", "per user", "per month", "/month", "price", "minute", "seconds",
                   "instantly", "quick", "faster", "the only", "certified", "partner", "endorsed", "free of charge"):
        assert banned not in lower, banned


# ------------------------------------------------------------------ secrets, scripts, the flag, /start ------------

def test_nothing_renders_or_logs_a_token_or_secret(api, subs, monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)
    c, _ = signed_in(api, subs, monkeypatch)
    page = c.get("/welcome")
    c.post("/marketplace/guide", data={"csrf": _csrf(page.text), "step": "consented"})
    log = "\n".join(r.getMessage() for r in caplog.records if r.name.startswith("krusgraph"))
    for text in (page.text, log, json.dumps(list(subs.store.rows.values()))):
        for secret in SECRETS:
            assert secret not in text, secret
    assert TRIER not in log                                                        # the log names no tenant either
    assert re.findall(r"<script[^>]*>", page.text) == ['<script src="/static/guide.js" defer>']
    assert page.headers["content-security-policy"].startswith("default-src 'none'; script-src 'self';")


def test_welcome_exists_only_with_the_marketplace_routes(monkeypatch):
    monkeypatch.delenv("KRUSGRAPH_MARKETPLACE", raising=False)
    assert "/welcome" not in _paths(server.build_app())
    assert 'href="/welcome"' not in pages.render("/start")
    monkeypatch.setenv("KRUSGRAPH_MARKETPLACE", "1")
    monkeypatch.setenv("KRUSGRAPH_MARKETPLACE_TENANT_ID", OUR_TID)
    monkeypatch.setenv("KRUSGRAPH_MARKETPLACE_CLIENT_ID", APP_ID)
    monkeypatch.setenv("KRUSGRAPH_MARKETPLACE_CLIENT_SECRET", "x")
    assert mp.TRIAL_WELCOME_PATH in _paths(server.build_app())
    start = pages.render("/start")
    assert 'href="/welcome"' in start and "no purchase is needed" in start


def test_consent_done_route_links_back_to_the_list_it_was_given(monkeypatch):
    monkeypatch.setenv("KRUSGRAPH_MARKETPLACE", "1")
    monkeypatch.setenv("KRUSGRAPH_MARKETPLACE_TENANT_ID", OUR_TID)
    monkeypatch.setenv("KRUSGRAPH_MARKETPLACE_CLIENT_ID", APP_ID)
    monkeypatch.setenv("KRUSGRAPH_MARKETPLACE_CLIENT_SECRET", "x")
    monkeypatch.setattr(mp, "consent_return", lambda params, cookies: {"list": "/welcome", "marked": True})   # CF1
    r = TestClient(server.build_app()).get("/consent/done", params={"admin_consent": "True", "tenant": TRIER, "state": "mp.x"})
    assert r.status_code == 200 and 'href="/welcome">Back to the list' in r.text
