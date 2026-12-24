"""Round APCONS1 (22 December 2026): /app's callback explains why Microsoft Entra stopped a sign-in.

Before: any error from Entra gave "Sign-in stopped. Microsoft Entra did not complete the sign-in." Now the callback reads
error and error_description (the AADSTS codes) and, for a missing admin consent (consent_required, AADSTS65001,
AADSTS90094, AADSTS90095, AADSTS65004), a cancelled or declined sign-in (access_denied) or a step Entra could not ask
for here (interaction_required), shows the MCP sign-in's help (round n80, registration_flow.admin_consent_html): what
happened, the note for the admin with the admin consent link for /app's own app registration, and the way back.
Entra's words are always escaped; the page keeps the site's CSP and runs no script of its own.

Fake Entra and invented ids (tests/ap1_support.py); nothing reaches the network.
"""
from __future__ import annotations

import re
from types import SimpleNamespace
from urllib.parse import parse_qs, unquote, urlsplit

import pytest

pytest.importorskip("jwt")
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

import ap1_support as s  # noqa: E402
from fabric_backend import guided_app, registration as reg, registration_flow as flow  # noqa: E402

EVIL = '<script>alert(1)</script>"&\'<img src=x onerror=alert(2)>'


@pytest.fixture(scope="module")
def keys():
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return priv, priv.public_key()


@pytest.fixture
def app(monkeypatch, keys):
    monkeypatch.delenv("ENTRA_CLIENT_ID", raising=False)      # the site's link would say "<client id>"; /app's uses CFG's
    built, _, fake = s.entra_app(monkeypatch, keys, open_all=True)
    return TestClient(built, base_url=s.ORIGIN, follow_redirects=False), fake


def entra_stop(client, error: str, description: str | None = None):
    _, _, q = s.start_login(client)
    params = {"error": error, "state": q["state"]}
    if description is not None:
        params["error_description"] = description
    return client.get(guided_app.CALLBACK, params=params)


def text_of(body: str) -> str:
    return re.sub(r"\s+", " ", body)


def consent_url(body: str) -> str:
    m = re.search(r"Admin consent link \(sign in with an administrator account\): (\S+)", body)
    assert m, "no consent link in the note"
    return m.group(1).replace("&amp;", "&")


CASES = [
    ("consent_required", "AADSTS65001: The user or administrator has not consented to use the application", "admin_consent"),
    ("invalid_request", "AADSTS65001: The user or administrator has not consented", "admin_consent"),
    ("access_denied", "AADSTS90094: Admin consent is required for the permissions requested by this application.", "admin_consent"),
    ("access_denied", "AADSTS90095: An administrator has been asked for approval.", "admin_consent"),
    ("access_denied", "AADSTS65004: User declined to consent to access the app.", "admin_consent"),
    ("consent_required", None, "admin_consent"),
    ("access_denied", "The user has cancelled the sign-in.", "declined"),
    ("access_denied", None, "declined"),
    ("interaction_required", "AADSTS50076: a further sign-in step is required", "interaction"),
    ("interaction_required", "AADSTS65001: consent is missing", "admin_consent"),
]


@pytest.mark.parametrize("error,description,kind", CASES)
def test_each_code_gets_its_help(app, error, description, kind):
    client, _ = app
    assert guided_app.consent_help_kind(error, description or "") == kind
    r = entra_stop(client, error, description)
    assert r.status_code == 400
    body, t = r.text, text_of(r.text)
    heading = {"admin_consent": "Your organisation has not approved Krusgraph yet",
               "declined": "The sign-in was cancelled or declined",
               "interaction": "Microsoft Entra needs one more step"}[kind]
    assert f"<h1>{heading}</h1>" in body
    assert "Send this note to your admin" in t and 'class="oauth-note" readonly' in body
    assert "When your admin has approved Krusgraph, sign in again here." in t
    assert f'href="{guided_app.LOGIN}">Sign in again</a>' in body and 'href="/">Back to the home page</a>' in body
    assert f"Microsoft Entra answered {error}" in t
    if description:
        assert description.split(":")[0] in t
    # the consent link is for /app's own app registration, to /organizations, never a tenant id
    url = consent_url(body)
    p = urlsplit(url)
    assert p.netloc == "login.microsoftonline.com" and p.path == "/organizations/adminconsent"
    qs = parse_qs(p.query)
    assert qs["client_id"] == [s.CFG.client_id]
    assert unquote(qs["redirect_uri"][0]).endswith("/consent/done")
    assert s.TID not in url
    assert "Sign-in stopped" in body                      # the kicker, as on the MCP page
    assert guided_app.FLOW_COOKIE in r.headers.get("set-cookie", "")   # the sign-in's cookie is cleared


def test_other_errors_keep_the_plain_page_with_entra_answer(app):
    client, _ = app
    r = entra_stop(client, "server_error", "AADSTS50105: The signed in user is not assigned to a role")
    assert r.status_code == 400
    t = text_of(r.text)
    assert "Microsoft Entra did not complete the sign-in." in t
    assert "Microsoft Entra answered server_error: AADSTS50105" in t
    assert "Send this note to your admin" not in t
    assert guided_app.consent_help_kind("server_error", "AADSTS50105") is None
    assert guided_app.consent_help_kind("temporarily_unavailable") is None


@pytest.mark.parametrize("error,description", [
    ("consent_required", EVIL), ("access_denied", EVIL), ("interaction_required", EVIL), ("server_error", EVIL),
    ("access_denied", "AADSTS90094 " + EVIL), (EVIL, "AADSTS65001"), (EVIL, None),
])
def test_entra_words_are_escaped(app, error, description):
    client, _ = app
    r = entra_stop(client, error, description)
    assert r.status_code == 400
    body = r.text
    assert "<script>alert(1)" not in body and "<img src=x" not in body
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in body
    csp = r.headers["content-security-policy"]
    assert csp == guided_app.page_headers()["Content-Security-Policy"]
    assert "script-src 'self' " in csp and "'unsafe-inline'" not in csp.split("script-src")[1].split(";")[0]
    assert r.headers["x-frame-options"] == "DENY" and r.headers["cache-control"] == "no-store"
    # no script of its own on the page beyond the site's shell
    assert "onerror=" not in body.replace("&lt;img src=x onerror=alert(2)&gt;", "")


def test_a_long_description_is_cut(app):
    client, _ = app
    r = entra_stop(client, "consent_required", "AADSTS65001: " + "x" * 5000 + "\nsecond line")
    assert "x" * 400 not in r.text and "second line" not in r.text


def test_code_redemption_refused_for_want_of_consent(app, keys, monkeypatch):
    """Entra can refuse at the token step too (AADSTS65001 in the token answer): the same help, 403 as before."""
    client, fake = app

    def refuse(self, data):
        raise guided_app.EntraAnswer("invalid_grant", "AADSTS65001: The user or administrator has not consented")
    monkeypatch.setattr(guided_app.App, "_entra_post", refuse)
    _, _, q = s.start_login(client)
    r = client.get(guided_app.CALLBACK, params={"code": "c", "state": q["state"]})
    assert r.status_code == 403
    assert "Your organisation has not approved Krusgraph yet" in r.text
    assert "Microsoft Entra answered invalid_grant: AADSTS65001" in text_of(r.text)
    assert str(guided_app.EntraAnswer("invalid_grant", "x")) == "invalid_grant"     # the code alone, as before
    assert isinstance(guided_app.EntraAnswer("e"), guided_app.TokenError)


def test_other_token_errors_keep_the_plain_page(app, monkeypatch):
    client, _ = app

    def refuse(self, data):
        raise guided_app.EntraAnswer("invalid_grant", "AADSTS70008: The code has expired")
    monkeypatch.setattr(guided_app.App, "_entra_post", refuse)
    _, _, q = s.start_login(client)
    r = client.get(guided_app.CALLBACK, params={"code": "c", "state": q["state"]})
    assert r.status_code == 403 and "The sign-in could not be completed." in r.text
    assert "Send this note" not in r.text


def test_the_checks_before_the_error_still_come_first(app):
    """An answer without a known sign-in, or from another browser, is refused as before, whatever Entra says."""
    client, _ = app
    r = client.get(guided_app.CALLBACK, params={"error": "consent_required", "state": "x" * 43})
    assert r.status_code == 400 and "This sign-in has expired" in r.text and "Send this note" not in r.text


# ------------------------------------------------------------------ the MCP page is unchanged -----------------------

MCP_TEXT = [
    '<span class="kicker">Sign-in stopped</span>\n<h1>Your organisation has not approved Krusgraph yet</h1>',
    """<p class="lede">Microsoft Entra stopped the sign-in at the approval step. An administrator of your organisation’s
Microsoft Entra tenant approves Krusgraph once for everyone (admin consent); until then nobody in the organisation can sign in,
or the approval was declined. Nothing was shared.</p>""",
    '<p class="muted">Microsoft Entra answered: <code>Microsoft Entra answered consent_required: AADSTS65001: &lt;b&gt;x&lt;/b&gt;</code></p>',
    "<h2>Send this note to your admin</h2>",
    """<p>Select the note and paste it into an email or a chat; this page sends nothing. It has the consent link, what the
admin approves, and the page for your IT department.</p>""",
    '<textarea class="oauth-note" readonly rows="12" aria-label="A note to your admin">Hi, could you approve Krusgraph',
    "<p>When your admin has approved Krusgraph, start the sign-in again from VS &lt;Code&gt;.</p>",
    '<div class="ctas"><a class="btn secondary" href="http://127.0.0.1:5555/cb?error=access_denied&amp;error_description=',
    '&amp;state=s&amp;iss=https%3A%2F%2Fkg.example.com%2Foauth">Back to VS &lt;Code&gt;</a></div></main></body></html>',
]


def test_mcp_admin_consent_page_is_unchanged(monkeypatch):
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    monkeypatch.setenv("ENTRA_CLIENT_ID", "11111111-2222-3333-4444-555555555555")
    monkeypatch.setenv("MCP_PUBLIC_URL", "https://kg.example.com/mcp")
    monkeypatch.setattr(reg, "log", lambda *a, **k: None)
    layer = flow.Layer.__new__(flow.Layer)
    layer.product, layer.cfg = "Krusgraph", SimpleNamespace(public_url="https://kg.example.com/mcp", client_id="x")
    text = flow.entra_answer("consent_required", "AADSTS65001: <b>x</b>\nmore")
    assert text == "Microsoft Entra answered consent_required: AADSTS65001: <b>x</b>"
    r = layer._admin_consent_page({"redirect_uri": "http://127.0.0.1:5555/cb", "state": "s", "client_name": "VS <Code>"},
                                  "access_denied", text)
    body = r.body.decode()
    for part in MCP_TEXT:
        assert part in body, part
    assert "client_id=11111111-2222-3333-4444-555555555555&amp;redirect_uri=" in body   # the env's app, as before
    assert r.headers["content-security-policy"] == (
        "default-src 'none'; style-src 'self'; font-src 'self'; img-src 'self' data:; "
        "form-action 'self' https://login.microsoftonline.com; frame-ancestors 'none'; base-uri 'none'")
    assert flow.entra_answer("access_denied") == "Microsoft Entra answered access_denied"


def test_both_pages_share_the_words(app):
    """/app's admin consent page holds the same n80 sentences as the MCP page (one helper writes both)."""
    client, _ = app
    t = text_of(entra_stop(client, "consent_required", "AADSTS65001: x").text)
    for sentence in ("Microsoft Entra stopped the sign-in at the approval step.",
                     "approves Krusgraph once for everyone (admin consent); until then nobody in the organisation can sign in, "
                     "or the approval was declined. Nothing was shared.",
                     "Select the note and paste it into an email or a chat; this page sends nothing.",
                     "What you approve: delegated Fabric permissions only."):
        assert sentence in t, sentence


def test_the_note_is_styled_on_app():
    from pathlib import Path
    css = (Path(__file__).parents[1] / "fabric_backend" / "static" / "app.css").read_text(encoding="utf-8")
    assert ".app-consent .oauth-note" in css
