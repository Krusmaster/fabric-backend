"""TXT1 (22 December 2026): public sentences that an independent audit found contradicting the code, kept equal to it.

- What the server stores of a sign-in: Claude's connector dialog signs in at /mcp/connect (n169), where Microsoft's
  refresh token is kept encrypted (AES-256-GCM, a key derived with HKDF from the registration key) for at most
  registration.FAMILY_TTL from the first sign-in. No page says Claude's sign-in keeps nothing, and the pages that say
  how to revoke access say what disconnecting does and does not end.
- The workload's cost: what /pricing says (reading free, Create with a plan), not "not on Pricing yet".
- The ways in: /ways's three (the item, the MCP server, the Krusgraph app) on the architecture page; "four" is the
  products on /choose, never "four ways in".
- /scores with no numbers to show says so in plain words and shows no table.
"""
import re
import html as _html
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from conftest import OnceClient, docs_all
from fabric_backend import pages, registration as reg, server, ways_in

ROOT = Path(__file__).resolve().parents[1]
DAYS = reg.FAMILY_TTL // 86400


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    monkeypatch.setenv("MCP_PUBLIC_URL", "https://krusgraph.test/mcp")
    monkeypatch.setenv("CONTACT_EMAIL", "hello@krusgraph.test")
    monkeypatch.setenv("ENTRA_CLIENT_ID", "cid-123")
    with TestClient(server.build_app()) as c:
        yield c


@pytest.fixture
def once(client):
    """TESTSPEED1: the same client with each GET made once per settings (conftest.OnceClient), for the tests that read
    every docs page and change nothing but environment variables before they do."""
    return OnceClient(client)


def _plain(s: str) -> str:
    return _html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s)))


# ------------------------------------------------------------------ what a sign-in leaves on the server ----------------

def test_the_stated_storage_matches_the_code():
    """The facts the pages state, read from the code: 90 days from the first sign-in (not extended by a renewal),
    AES-GCM under an HKDF-SHA256 sub-key of 32 bytes, the refresh token never in the client's answer."""
    assert DAYS == 90
    flow = (ROOT / "fabric_backend/registration_flow.py").read_text(encoding="utf-8")
    assert '"until": int(time.time()) + reg.FAMILY_TTL}, ttl=reg.FAMILY_TTL' in flow           # set once, at the first sign-in
    assert 'until = int(rec.get("until")' in flow                                              # a renewal keeps that end
    src = (ROOT / "fabric_backend/registration.py").read_text(encoding="utf-8")
    assert "AESGCM(self._sub(\"seal\"))" in src and "HKDF(algorithm=hashes.SHA256(), length=32" in src
    assert pages.CLAUDE_WHY.startswith("Why /mcp/connect: Claude’s connector dialog now registers itself")


@pytest.mark.parametrize("registration", ["", "1"])
def test_no_page_says_claudes_sign_in_keeps_nothing(client, monkeypatch, registration, once):
    monkeypatch.setenv("KRUSGRAPH_CLIENT_REGISTRATION", registration)
    texts = {p: _plain(client.get(p).text) for p in ("/it", "/trust", "/llms.txt")}
    texts["/docs"] = _plain(docs_all(once))
    texts["README.md"] = " ".join((ROOT / "README.md").read_text(encoding="utf-8").split())
    for name in ("docs/TRUST.md", "docs/TRUST-PACK.md"):
        texts[name] = " ".join((ROOT / name).read_text(encoding="utf-8").split())
    for where, t in texts.items():
        for wrong in ("Tokens from Claude's sign-in are held in memory only", "tokens from Claude's sign-in are held in memory only",
                      "Claude's tokens stay in memory", "From Claude, tokens are exchanged", "From Claude, your tokens",
                      "for MCP clients other than Claude, Microsoft's refresh token",
                      "For MCP clients other than Claude, Microsoft's refresh token", "a few short-lived sign-in records"):
            assert wrong not in t, (where, wrong)


def test_with_registration_on_every_page_names_the_connect_address_the_days_and_the_cipher(client, monkeypatch, once):
    monkeypatch.setenv("KRUSGRAPH_CLIENT_REGISTRATION", "1")
    it, trust, llms = (_plain(client.get(p).text) for p in ("/it", "/trust", "/llms.txt"))
    docs = _plain(docs_all(once))
    for where, t in (("/it", it), ("/docs", docs), ("/trust", trust), ("/llms.txt", llms)):
        assert "/mcp/connect" in t and f"at most {DAYS} days from the first sign-in" in t, where
    for where, t in (("/it", it), ("/docs", docs), ("/trust", trust)):
        assert "AES-256-GCM" in t and ("Claude renews that sign-in with Microsoft itself" in t or "leaves no refresh token" in t), where
    assert "Claude’s connector dialog" in it and "AES-256-GCM" in it
    # how to revoke: what ends the refresh token, and what does not
    assert "revokes the person’s sessions in Microsoft Entra ID" in it and "Disconnecting the connector alone does not delete it" in it
    assert "Revoke sessions" in trust and "stays encrypted and unused until it expires" in trust
    assert "Disconnecting the connector alone leaves it" in docs
    readme = " ".join((ROOT / "README.md").read_text(encoding="utf-8").split())
    assert (f"Microsoft's refresh token among them, used for at most {DAYS} days from the first sign-in and deleted by a "
            "sweep after that") in readme


def test_with_registration_off_no_refresh_token_is_said_to_be_kept(client, monkeypatch, once):
    monkeypatch.setenv("KRUSGRAPH_CLIENT_REGISTRATION", "")
    it, docs = _plain(client.get("/it").text), _plain(docs_all(once))
    assert "Claude renews its sign-in with Microsoft itself, so the service holds no refresh token." in it
    assert "Claude renews its sign-in with Microsoft itself, so the service holds no refresh token." in docs
    assert "Revoke sessions" not in it and "Disconnecting the connector alone" not in it


# ------------------------------------------------------------------ free, and what needs a plan -----------------------

def test_the_workload_cost_says_what_pricing_says(client, once):
    docs = _plain(docs_all(once))
    pricing = _plain(client.get("/pricing").text)
    assert "not on Pricing yet" not in docs and "Cost: not on" not in docs
    assert ("Plan: reading, the check, drafts and dry runs in the item are free. Create needs a Team or Business plan, the "
            "same Microsoft Marketplace subscription that covers the MCP server") in docs
    # /pricing itself: free without a plan in Fabric too, and a plan adds creating in Fabric
    assert "in Microsoft Fabric, reading, checks, drafts and dry runs" in pricing and "Adds creating items in Microsoft Fabric" in pricing
    assert "once Krusgraph is sold in Microsoft Marketplace" not in docs


def test_the_why_line_does_not_call_the_connector_free_without_the_plan(client):
    t = " ".join(_plain(client.get("/").text).split())
    src = (ROOT / "fabric_backend/why.py").read_text(encoding="utf-8")
    assert "the connector for Claude and the open-source code are free today" not in src
    assert "reading, checks, drafts and dry runs " in src and "creating items in Fabric needs a Team or Business plan" in src
    assert "the connector for Claude and the open-source code are free today" not in t


# ------------------------------------------------------------------ how many ways in -----------------------------------

def test_no_page_counts_four_ways_in_and_the_architecture_has_the_ways_page_three(client, monkeypatch):
    choose = _plain(client.get("/choose").text)
    assert "four ways in" not in choose.lower() and "four products" in choose.lower()
    monkeypatch.setattr(ways_in, "app_open", lambda: False)
    art = client.get("/docs/hosting-and-permissions/architecture").text
    texts = [_html.unescape(t) for t in re.findall(r"<text[^>]*>(.*?)</text>", art)]
    assert "The Krusgraph app" in texts and "Open source, run by you" not in texts
    words = _plain(art)
    assert "Three ways in: Krusgraph for Fabric, the hosted MCP server, and the Krusgraph app." in words
    assert f"({ways_in.SHORT_OFF})" in words and ways_in.SHORT_ON not in words     # switch off
    monkeypatch.setattr(ways_in, "app_open", lambda: True)
    words = _plain(client.get("/docs/hosting-and-permissions/architecture").text)
    assert f"({ways_in.SHORT_ON})" in words and ways_in.SHORT_OFF not in words     # switch on (KRUSGRAPH_APP_OPEN)
    docs = _plain(docs_all(client))
    assert "comes in two ways" not in docs and "shows the two ways in" not in docs and "four ways to use" not in docs


# ------------------------------------------------------------------ /scores with nothing to show ----------------------

@pytest.mark.parametrize("content", [None, '{"corpora": []}'])
def test_scores_without_numbers_says_so_plainly(client, monkeypatch, tmp_path, content):
    f = tmp_path / "scores.json"
    if content is not None:
        f.write_text(content, encoding="utf-8")
    monkeypatch.setattr(pages, "SCORES_JSON", f)
    main = re.search(r"<main.*?</main>", client.get("/scores").text, re.S).group(0)
    t = _plain(main)
    assert "There are no scores on this site yet" in t and "<table" not in main
    assert "The numbers below" not in t                                     # the lede no longer promises numbers


def test_scores_with_numbers_still_say_where_they_are_read_from(client):
    main = re.search(r"<main.*?</main>", client.get("/scores").text, re.S).group(0)
    assert "The numbers below are read from" in _plain(main) and "<table" in main
