"""Round APPOL1: /app/api/step offers "Continue with ws › source › schema" on the page's first step once this session has
checked a place (guided_app.LAST, in memory with the session), through the test client (tests/ap1_support.py, the
synthetic SAP demo). The browser side: tests/test_appol1_resume_browser.py."""
from __future__ import annotations

import pytest

pytest.importorskip("jwt")
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

import ap1_support as s  # noqa: E402
from fabric_backend import guided_app  # noqa: E402

PLACE = "demo › demo_lh › dbo"


@pytest.fixture()
def client(monkeypatch):
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    app, _, fake = s.entra_app(monkeypatch, (priv, priv.public_key()))
    s.data(monkeypatch)
    guided_app.LAST.clear()
    c = TestClient(app, base_url=s.ORIGIN, follow_redirects=False)
    s.sign_in(c, fake, s.tok(priv))
    return c


def test_the_first_step_offers_the_place_only_after_a_check(client):
    assert "resume" not in s.step(client, {}).json()
    checked = s.step(client, {"workspace": "demo", "source": "demo_lh", "schema": "dbo", "step": "check"}).json()
    assert checked["stage"] == "check"
    first = s.step(client, {}).json()
    assert first["stage"] == "workspace"
    assert first["resume"] == {"label": "Continue with " + PLACE, "hint": first["resume"]["hint"], "primary": True,
                               "arguments": {"workspace": "demo", "source": "demo_lh", "schema": "dbo", "step": "check"}}
    assert "resume" not in s.step(client, {"step": "workspace"}).json()             # Start over starts over
    assert "resume" not in s.step(client, {"text": "dem"}).json()                     # a typed name is not a first step



def test_another_session_is_offered_nothing(client):
    s.step(client, {"workspace": "demo", "source": "demo_lh", "schema": "dbo", "step": "check"})
    sid = guided_app._digest(client.cookies.get(guided_app.SESSION_COOKIE))
    assert guided_app.resume_button(sid)["label"] == "Continue with " + PLACE
    assert guided_app.resume_button(guided_app._digest("another session")) is None
    assert guided_app.resume_button("") is None
