"""2026-12-09, round OB1: the getting-started guide after a Microsoft Marketplace purchase (fabric_backend/marketplace.py).

The founder's request of 9 December 2026: from the purchase to the first real use with as few steps as possible. The
landing page shows three steps once the subscription is Subscribed (after activation, or at once with auto activation);
/marketplace/welcome shows the same list later, after a sign-in, for the tenant of the ID token; /marketplace/guide marks
a step done; the admin consent link's signed state lets /consent/done mark step 1. The progress is two flags and their
dates in the tenant's existing row, nothing about who. Fakes only: nothing here calls Entra, Azure or Fabric."""
import json
import logging
import re
from urllib.parse import parse_qs, urlsplit

import pytest

pytest.importorskip("jwt")
from starlette.testclient import TestClient  # noqa: E402

from fabric_backend import marketplace as mp, pages, server  # noqa: E402
from test_marketplace import (APP_ID, BUYER_TID, ENTRA, OTHER_TID, OUR_TID, SITE_APP, SUB, FakeAPI, FakeSignIn,  # noqa: E402
                              _paths, event, hook, landing_app, subscription)

ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]
SECRETS = ("fulfilment-secret-value", "site-secret-value", "publisher-access-token", "mt-1", "mt-2", "c0de")


@pytest.fixture
def api():
    return FakeAPI()


@pytest.fixture
def subs():
    return mp.Subscriptions(mp.MemoryStore())


def _state(loc: str) -> str:
    return parse_qs(urlsplit(loc).query)["state"][0]


def subscribed_landing(api, subs, monkeypatch, token="mt-2", tid=BUYER_TID):
    """The landing page of a subscription that is already Subscribed (auto activation)."""
    api.subs[token] = subscription(status="Subscribed")
    c = landing_app(api, subs, FakeSignIn(tid=tid), monkeypatch)
    loc = c.get("/marketplace/landing", params={"token": token}, follow_redirects=False).headers["location"]
    return c, c.get("/marketplace/callback", params={"code": "c0de", "state": _state(loc)})


def _consent_link(text: str) -> str:
    return re.search(r'href="(https://login\.microsoftonline\.com/[^"]+/adminconsent\?[^"]+)"', text).group(1).replace("&amp;", "&")


def _csrf(text: str) -> str:
    return re.search(r'action="/marketplace/guide"[^>]*><input type="hidden" name="csrf" value="([^"]+)"', text).group(1)


# ------------------------------------------------------------------ the guide on the landing page -----------------

def test_guide_after_activation(api, subs, monkeypatch):
    api.subs["mt-1"] = subscription()
    c = landing_app(api, subs, FakeSignIn(), monkeypatch)
    loc = c.get("/marketplace/landing", params={"token": "mt-1"}, follow_redirects=False).headers["location"]
    page = c.get("/marketplace/callback", params={"code": "c0de", "state": _state(loc)})
    assert "Get started" not in page.text and "guide.js" not in page.text          # not before activation
    csrf = page.text.split('name="csrf" value="', 1)[1].split('"', 1)[0]
    done = c.post("/marketplace/activate", data={"csrf": csrf}, headers={"Origin": "https://testserver"})
    for words in ("Activated.", "Get started", "Approve the app for your organisation", "Choose your way in",
                  "In Microsoft Fabric", "With your AI assistant", "Check your own tables",
                  "Or try it on the sample data first", 'href="/marketplace/welcome"'):
        assert words in done.text, words
    assert mp.GUIDE_COOKIE in done.headers.get("set-cookie", "")
    assert done.text.count('class="btn primary"') == 3      # one primary button per step (CF1: the assistant's in step 2)


def test_guide_at_once_when_already_subscribed(api, subs, monkeypatch):
    _, page = subscribed_landing(api, subs, monkeypatch)
    assert "nothing to activate" in page.text and "Choose your way in" in page.text
    assert not any(u.split("?")[0].endswith("/activate") for _, u, _ in api.calls)


def test_a_third_organisation_sees_no_guide(api, subs, monkeypatch):
    _, page = subscribed_landing(api, subs, monkeypatch, tid=OTHER_TID)
    assert "another organisation" in page.text and "Choose your way in" not in page.text
    assert mp.GUIDE_COOKIE not in page.headers.get("set-cookie", "")


def test_guide_wording_has_no_time_or_exclusive_claims(api, subs, monkeypatch):
    _, page = subscribed_landing(api, subs, monkeypatch)
    guide = page.text.split('<section class="guide"', 1)[1].split("</section>", 1)[0]
    for banned in ("minute", "seconds", "instantly", "in no time", "the only", "certified", "partner", "free of charge",
                   "faster", "quick"):
        assert banned not in guide.lower(), banned
    assert "Global Administrator, Privileged Role Administrator, Cloud Application Administrator or Application" in guide
    assert "Create runs only after you have seen the dry\nrun and said yes" in guide
    assert "Reading, checks, drafts and dry runs never change anything in Fabric" in guide
    assert "Tried with Claude and with GitHub Copilot in VS Code" in guide or "Add custom connector" in guide
    assert "/docs/tutorials/turn-on-krusgraph" in guide and 'href="/choose"' in guide and "/check?example=sample" in guide
    assert "Start Krusgraph" in guide and "start Krusgraph with the sample" in guide


# ------------------------------------------------------------------ the admin consent link ------------------------

def test_admin_consent_link_is_for_the_beneficiary_tenant(api, subs, monkeypatch):
    _, page = subscribed_landing(api, subs, monkeypatch)
    link = _consent_link(page.text)
    parts = urlsplit(link)
    q = parse_qs(parts.query)
    assert parts.netloc == "login.microsoftonline.com" and parts.path == f"/{BUYER_TID}/adminconsent"
    assert q["client_id"] == [SITE_APP] and q["redirect_uri"] == ["https://testserver/consent/done"]
    assert q["state"][0].startswith(mp.CONSENT_STATE_PREFIX)
    assert f'value="{link}"'.replace("&", "&amp;") in page.text                   # the same link to copy for the admin
    assert 'data-copy="guide-consent-link" hidden' in page.text                     # the button guide.js shows


def test_consent_return_marks_step_one_only_for_the_signed_tenant(api, subs, monkeypatch):
    _, page = subscribed_landing(api, subs, monkeypatch)
    state = parse_qs(urlsplit(_consent_link(page.text)).query)["state"][0]
    assert not mp.consent_returned({"admin_consent": "True", "tenant": OTHER_TID, "state": state})    # another tenant
    assert not mp.consent_returned({"admin_consent": "True", "tenant": BUYER_TID, "state": "mp.forged.AAAA"})
    assert not mp.consent_returned({"error": "access_denied", "tenant": BUYER_TID, "state": state})   # not granted
    assert not subs.tenant(BUYER_TID, cached=False).get("consented")
    assert mp.consent_returned({"admin_consent": "True", "tenant": BUYER_TID, "state": state})
    row = subs.tenant(BUYER_TID, cached=False)
    assert row["consented"] is True and re.match(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$", row["consented_at"])


def test_consent_done_page_says_step_one_is_done(monkeypatch):
    monkeypatch.setenv("KRUSGRAPH_MARKETPLACE", "1")
    monkeypatch.setenv("KRUSGRAPH_MARKETPLACE_TENANT_ID", OUR_TID)
    monkeypatch.setenv("KRUSGRAPH_MARKETPLACE_CLIENT_ID", APP_ID)
    monkeypatch.setenv("KRUSGRAPH_MARKETPLACE_CLIENT_SECRET", "x")
    seen = []
    monkeypatch.setattr(mp, "consent_return", lambda params, cookies: seen.append(dict(params))      # CF1
                        or {"list": "/marketplace/welcome", "marked": True})
    c = TestClient(server.build_app())
    r = c.get("/consent/done", params={"admin_consent": "True", "tenant": BUYER_TID, "state": "mp.x.y"})
    assert r.status_code == 200 and "Step 1 of your getting-started list is marked done" in r.text
    assert seen and seen[0]["tenant"] == BUYER_TID
    plain = c.get("/consent/done", params={"admin_consent": "True", "tenant": BUYER_TID})
    assert "getting-started list" not in plain.text and len(seen) == 1             # /start's own link: unchanged
    assert "getting-started list" not in pages.consent_done_html({"admin_consent": "True"})


# ------------------------------------------------------------------ what is stored --------------------------------

def test_progress_is_flags_and_dates_only_and_survives_webhooks(api, subs, monkeypatch):
    c, page = subscribed_landing(api, subs, monkeypatch)
    r = c.post("/marketplace/guide", data={"csrf": _csrf(page.text), "step": "way_chosen", "way": "fabric"},
               headers={"Origin": "https://testserver"}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/docs/tutorials/first-item"
    r = c.post("/marketplace/guide", data={"csrf": _csrf(page.text), "step": "consented"}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/marketplace/welcome#step-1"
    row = subs.tenant(BUYER_TID, cached=False)
    assert set(row) - {"_etag"} == {"PartitionKey", "RowKey", "subscription_id", "offer", "plan", "status", "active",
                                    "updated_at", "subscriptions", "consented", "consented_at", "way_chosen", "way_chosen_at"}
    flat = json.dumps(row)
    for personal in ("buyer@contoso.example", "obj-1", "someone", "puid", "emailId", "objectId"):
        assert personal not in flat, personal
    hook(api, subs, event("ChangePlan", plan="enterprise"))                         # a webhook rewrites the row
    after = subs.tenant(BUYER_TID, cached=False)
    assert after["plan"] == "enterprise" and after["consented"] is True and after["way_chosen"] is True
    assert after["consented_at"] == row["consented_at"]
    assert subs.mark_step(BUYER_TID, "consented")["consented_at"] == row["consented_at"]   # the first date stays
    assert subs.mark_step(OTHER_TID, "consented") is None and subs.tenant(OTHER_TID, cached=False) is None
    with pytest.raises(ValueError):
        subs.mark_step(BUYER_TID, "email")


def test_guide_post_needs_the_cookie_and_csrf(api, subs, monkeypatch):
    c, page = subscribed_landing(api, subs, monkeypatch)
    csrf = _csrf(page.text)
    assert c.post("/marketplace/guide", data={"csrf": "wrong", "step": "consented"}).status_code == 400
    assert c.post("/marketplace/guide", data={"csrf": csrf, "step": "consented"},
                  headers={"Origin": "https://evil.example"}).status_code == 400
    assert c.post("/marketplace/guide", data={"csrf": csrf, "step": "way_chosen", "way": "https://evil.example"},
                  follow_redirects=False).status_code == 400
    fresh = landing_app(api, subs, FakeSignIn(), monkeypatch)                       # another browser: no cookie
    assert fresh.post("/marketplace/guide", data={"csrf": csrf, "step": "consented"}).status_code == 400
    assert not subs.tenant(BUYER_TID, cached=False).get("consented")
    r = c.post("/marketplace/guide", data={"csrf": csrf, "step": "way_chosen", "way": "assistant"}, follow_redirects=False)
    assert r.headers["location"] in ("/mcp/connect", "/start#step-3")


# ------------------------------------------------------------------ /marketplace/welcome --------------------------

def test_welcome_requires_sign_in_and_shows_the_tenants_progress(api, subs, monkeypatch):
    subs.record(BUYER_TID, SUB, {"offer": "krusgraph-dev", "plan": "team", "status": "Subscribed"})
    subs.mark_step(BUYER_TID, "way_chosen")
    signin = FakeSignIn()
    c = landing_app(api, subs, signin, monkeypatch)
    r = c.get("/marketplace/welcome", follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"].startswith(
        "https://login.microsoftonline.com/organizations/oauth2/v2.0/authorize?")
    assert "redirect_uri=https%3A%2F%2Ftestserver%2Fmarketplace%2Fcallback" in r.headers["location"]
    back = c.get("/marketplace/callback", params={"code": "c0de", "state": _state(r.headers["location"])},
                 follow_redirects=False)
    assert back.status_code == 303 and back.headers["location"] == "/marketplace/welcome"
    assert c.get("/marketplace/callback", params={"code": "c0de", "state": _state(r.headers["location"])}).status_code == 400
    page = c.get("/marketplace/welcome")
    assert page.status_code == 200 and BUYER_TID in page.text and "subscription is active" in page.text
    step1 = page.text.split('id="step-1"', 1)[1].split('id="step-2"', 1)[0]
    step2 = page.text.split('id="step-2"', 1)[1].split('id="step-3"', 1)[0]
    assert "To do." in step1 and "Mark this step done" in step1
    assert "<strong>Done</strong>" in step2
    assert page.headers["cache-control"] == "no-store" and "noindex" in page.text
    assert not any("/subscriptions/resolve" in u for _, u, _ in api.calls)          # no purchase token involved


def test_welcome_for_a_personal_account_and_for_a_tenant_without_subscription(api, subs, monkeypatch):
    c = landing_app(api, subs, FakeSignIn(tid=mp.MSA_TENANT), monkeypatch)
    loc = c.get("/marketplace/welcome", follow_redirects=False).headers["location"]
    page = c.get("/marketplace/callback", params={"code": "c0de", "state": _state(loc)})
    assert "personal Microsoft account" in page.text and "work account" in page.text
    assert mp.GUIDE_COOKIE not in page.headers.get("set-cookie", "")
    c = landing_app(api, subs, FakeSignIn(tid=OTHER_TID), monkeypatch)
    loc = c.get("/marketplace/welcome", follow_redirects=False).headers["location"]
    page = c.get("/marketplace/callback", params={"code": "c0de", "state": _state(loc)})
    assert "no Krusgraph subscription for your organisation" in page.text and "Choose your way in" not in page.text


def test_a_hand_made_guide_cookie_is_refused(api, subs, monkeypatch):
    subs.record(BUYER_TID, SUB, {"status": "Subscribed"})
    c = landing_app(api, subs, FakeSignIn(), monkeypatch)
    c.cookies.set(mp.GUIDE_COOKIE, mp._seal({"tid": BUYER_TID, "csrf": "x", "at": 10**10}, b"wrong key"), domain="testserver")
    r = c.get("/marketplace/welcome", follow_redirects=False)
    assert r.status_code == 302                                                       # back to the sign-in
    assert c.post("/marketplace/guide", data={"csrf": "x", "step": "consented"}).status_code == 400


# ------------------------------------------------------------------ secrets, scripts, the flag ---------------------

def test_nothing_renders_or_logs_a_token_or_secret(api, subs, monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)
    c, page = subscribed_landing(api, subs, monkeypatch)
    c.post("/marketplace/guide", data={"csrf": _csrf(page.text), "step": "consented"})
    welcome = c.get("/marketplace/welcome")
    log = "\n".join(r.getMessage() for r in caplog.records if r.name.startswith("krusgraph"))
    for text in (page.text, welcome.text, log):
        for secret in SECRETS:
            assert secret not in text, secret
    assert "id_token" not in page.text and "access_token" not in page.text


def test_guide_script_is_local_and_sends_nothing(api, subs, monkeypatch):
    _, page = subscribed_landing(api, subs, monkeypatch)
    assert re.findall(r"<script[^>]*>", page.text) == ['<script src="/static/guide.js" defer>']
    assert page.headers["content-security-policy"].startswith("default-src 'none'; script-src 'self';")
    js = (ROOT / "fabric_backend" / "static" / "guide.js").read_text(encoding="utf-8")
    for call in ("fetch(", "XMLHttpRequest", "sendBeacon", "WebSocket", "http://", "https://", "mailto:"):
        assert call not in js, call
    assert "navigator.clipboard.writeText" in js
    r = TestClient(server.build_app()).get("/static/guide.js")
    assert r.status_code == 200 and "javascript" in r.headers["content-type"]


def test_routes_absent_with_marketplace_off(monkeypatch):
    monkeypatch.delenv("KRUSGRAPH_MARKETPLACE", raising=False)
    paths = _paths(server.build_app())
    assert "/consent/done" in paths and not any(p.startswith("/marketplace") for p in paths)
    monkeypatch.setenv("KRUSGRAPH_MARKETPLACE", "1")
    monkeypatch.setenv("KRUSGRAPH_MARKETPLACE_TENANT_ID", OUR_TID)
    monkeypatch.setenv("KRUSGRAPH_MARKETPLACE_CLIENT_ID", APP_ID)
    monkeypatch.setenv("KRUSGRAPH_MARKETPLACE_CLIENT_SECRET", "x")
    assert {mp.WELCOME_PATH, mp.GUIDE_PATH} <= _paths(server.build_app())


def test_without_the_site_app_step_one_points_to_the_it_page(monkeypatch):
    html = mp.guide_html(BUYER_TID, None, "csrf-value")
    assert "adminconsent" not in html and 'href="/it"' in html and html.count("To do.") == 2
    assert ENTRA.client_id == SITE_APP


def test_step_one_done_leaves_no_button_but_keeps_the_link():
    html = mp.guide_html(BUYER_TID, {"consented": True, "consented_at": "2026-12-09T10:00:00Z"}, "c", SITE_APP, "mp.s")
    step1 = html.split('id="step-1"', 1)[1].split('id="step-2"', 1)[0]
    assert "<strong>Done</strong> (2026-12-09)" in step1 and "btn primary" not in step1 and "Mark this step done" not in step1
    assert f"/{BUYER_TID}/adminconsent?client_id={SITE_APP}" in step1
