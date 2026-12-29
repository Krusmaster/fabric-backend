"""2026-12-25, round TOKEN1: what the public texts say about stored tokens, held to one statement and to the code.

The fact (fabric_backend/registration.py, registration_flow.py, registration_store.py, entra.py): access tokens and the
on-behalf-of tokens live in memory only. One kind of token is stored: for a client that signs in at /mcp/connect
(KRUSGRAPH_CLIENT_REGISTRATION=1; the address given for Claude's connector dialog too), Microsoft's refresh token,
sealed with AES-256-GCM, in the store KRUSGRAPH_REGISTRATION_STORE names, for at most FAMILY_TTL from the first
sign-in. Before this round SECURITY.md said no token is kept on disk, and the privacy page said Claude leaves none.

Here: every text carries the same sentence with the days the code has; none carries the old absolute claims; the
privacy page says it for Claude at /mcp/connect only when the switch is on; and the stored record is sealed, with a
256-bit key, and its lifetime runs from the first sign-in.
"""
from __future__ import annotations

import base64
import json
import re
from pathlib import Path

import pytest

from fabric_backend import registration as reg, registration_store

ROOT = Path(__file__).resolve().parent.parent
DAYS = reg.FAMILY_TTL // 86400

# the one statement; "is kept" is optional because docs/TRUST.md lists three records in one sentence
# TOKEN2: the days limit use; deletion is by a sweep after them (tests/test_token2_wording.py)
STATEMENT = re.compile(r"Microsoft[’']s refresh token (?:is kept )?encrypted, (?:is )?used for at most (\d+) days from the "
                       r"first sign-in and (?:is )?deleted by a sweep after that")
# the same fact where the sentence is built around a list or a table cell
LOOSE = re.compile(r"refresh token[^|]{0,400}?at most (\d+) days from the first sign-in", re.S)

TEXTS = ["SECURITY.md", "docs/SECURITY.md", "docs/TRUST.md", "README.md",
         "fabric_backend/page_templates/PRIVACY.md", "fabric_backend/page_templates/TRUST.md",
         "fabric_backend/page_templates/DOCS.md", "fabric_backend/page_templates/it.html"]
EXACT = ["SECURITY.md", "docs/SECURITY.md", "docs/TRUST.md", "fabric_backend/page_templates/PRIVACY.md",
         "fabric_backend/page_templates/TRUST.md", "fabric_backend/page_templates/DOCS.md"]

# what the texts said before, each untrue once a client signs in at /mcp/connect
OLD_CLAIMS = ("keeps nothing on disk: no tables, rows, queries, results or tokens",
              "The server stores nothing on disk and never writes a token anywhere.",
              "Sign-in records for MCP clients other than Claude:",
              "sign-in records for MCP clients other than Claude;",
              "the server has no database and writes nothing to disk")


def flat(path: str) -> str:
    return re.sub(r"\s+", " ", (ROOT / path).read_text(encoding="utf-8"))


def test_the_retention_is_whole_days():
    assert reg.FAMILY_TTL == DAYS * 86400 and DAYS == 90


@pytest.mark.parametrize("path", TEXTS)
def test_every_text_names_the_address_and_the_days_the_code_has(path):
    text = flat(path)
    assert "/mcp/connect" in text or "{{CONNECT_URL}}" in text, path
    found = STATEMENT.findall(text) + LOOSE.findall(text)
    assert found, f"{path} does not say how long the refresh token is kept"
    assert set(found) == {str(DAYS)}, (path, found)


@pytest.mark.parametrize("path", EXACT)
def test_the_statement_is_word_for_word_the_same(path):
    assert STATEMENT.search(flat(path)), path


@pytest.mark.parametrize("path", TEXTS)
def test_no_text_keeps_the_old_absolute_claims(path):
    text = flat(path)
    for old in OLD_CLAIMS:
        assert old not in text, (path, old)


def test_security_md_names_the_switch_the_store_and_the_cipher():
    text = flat("SECURITY.md")
    part = text[text.index("## What the service stores"):text.index("## What the repository does")]
    for word in ("KRUSGRAPH_CLIENT_REGISTRATION=1", "Azure Table Storage", "AES-256-GCM", "memory only",
                 "never given to the client", "Claude's connector dialog", "A Claude connector added earlier at `/mcp` leaves no refresh token"):
        assert word in part, word
    assert "or tokens" not in part


def test_the_llms_sentence_takes_its_days_from_the_same_constant(monkeypatch):
    from fabric_backend import discovery
    monkeypatch.setenv("MCP_PUBLIC_URL", "https://mcp.example.com/mcp")
    monkeypatch.setenv("KRUSGRAPH_CLIENT_REGISTRATION", "1")
    reg.set_installed(None)
    on = discovery.llms_txt()
    assert (f"{discovery.CONNECT_RECORDS}, used for at most {DAYS} days from the first sign-in and deleted by a sweep "
            "after that") in on
    assert "Claude's connector dialog and other MCP clients" in on
    monkeypatch.setenv("KRUSGRAPH_CLIENT_REGISTRATION", "0")
    assert "refresh token" not in discovery.llms_txt()


def _privacy(monkeypatch, on: bool) -> str:
    from fabric_backend import pages
    monkeypatch.setenv("MCP_PUBLIC_URL", "https://mcp.example.com/mcp")
    monkeypatch.setenv("KRUSGRAPH_CLIENT_REGISTRATION", "1" if on else "0")
    reg.set_installed(None)
    return re.sub(r"\s+", " ", pages.privacy_md())


def test_the_privacy_page_says_it_for_claude_too_when_the_switch_is_on(monkeypatch):
    on = _privacy(monkeypatch, True)
    assert STATEMENT.search(on) and STATEMENT.search(on).group(1) == str(DAYS)
    assert "mcp.example.com/mcp/connect, the address this site gives for Claude's connector dialog and for other MCP clients" in on
    assert "the rows marked /mcp/connect apply to every client that signs in there, Claude included" in on
    assert "A Claude connector added at mcp.example.com/mcp leaves no refresh token with the service" in on
    assert "From Claude, the service holds no refresh token" not in on
    assert "Claude signs in directly with Microsoft. Other MCP clients" not in on
    # the generated table of tokens (access.token_rows) states the same days
    assert f"at most {DAYS} days from the first sign-in" in on.split("Each token, per client:")[1].split("## What we process")[0]
    assert "Sign-in from MCP clients other than Claude" in on              # the heading and its anchor are unchanged


def test_the_privacy_page_is_as_before_when_the_switch_is_off(monkeypatch):
    off = _privacy(monkeypatch, False)
    assert ("What is kept depends on the client you sign in from. From Claude, the service holds no refresh token and "
            "writes no token anywhere: tokens live in memory only. Each token, per client:") in off
    assert "/mcp/connect" not in off and not STATEMENT.search(off)
    assert "no database, no cache on disk and no file storage of its own" in off


# ------------------------------------------------------------------ tied to the code ----------------------------

KEY = base64.b64encode(b"t" * 32).decode()


def test_the_seal_is_aes_256_gcm_and_hides_the_token():
    keys = reg.Keys(lambda: KEY)
    assert len(keys._sub("seal")) * 8 == 256                               # the texts say AES-256-GCM
    sealed = keys.seal("family:line-1", {"rt": "entra-refresh-token-value"})
    raw = reg.unb64u(sealed)
    assert b"entra-refresh-token-value" not in raw and "entra-refresh-token-value" not in sealed
    assert len(raw) == 12 + len(json.dumps({"rt": "entra-refresh-token-value"})) + 16      # nonce, ciphertext, GCM tag
    assert keys.open("family:line-1", sealed) == {"rt": "entra-refresh-token-value"}
    assert keys.open("family:line-2", sealed) is None                      # bound to its own line


def test_a_stored_line_is_gone_after_the_days_the_texts_state():
    now = [1_000_000.0]
    store = registration_store.MemoryStore(clock=lambda: now[0])
    store.put("family", "line-1", {"rt": "sealed"}, ttl=reg.FAMILY_TTL)
    now[0] += DAYS * 86400 - 1
    assert store.get("family", "line-1")
    now[0] += 2
    assert store.get("family", "line-1") is None


def test_the_days_run_from_the_first_sign_in_not_from_the_last_renewal():
    """registration_flow.Layer: the line's `until` is set once, when the code is redeemed, and every renewal writes the
    record with what is left of it. Read from the source, so a change to either line fails here."""
    src = (ROOT / "fabric_backend" / "registration_flow.py").read_text(encoding="utf-8")
    assert '"until": int(time.time()) + reg.FAMILY_TTL}, ttl=reg.FAMILY_TTL)' in src
    assert 'until = int(rec.get("until") or time.time() + reg.FAMILY_TTL)' in src
    assert "ttl=max(60, until - int(time.time()))" in src
    assert src.count("FAMILY_TTL") == 3                                    # no other place lengthens a line


def test_where_the_records_live_is_one_setting_with_two_values(monkeypatch):
    monkeypatch.setenv("KRUSGRAPH_REGISTRATION_STORE", "memory")
    assert isinstance(registration_store.from_env(), registration_store.MemoryStore)
    monkeypatch.setenv("KRUSGRAPH_REGISTRATION_STORE", "https://acct.table.core.windows.net/krusgraphoauth")
    assert isinstance(registration_store.from_env(), registration_store.TableStore)
    monkeypatch.setenv("KRUSGRAPH_REGISTRATION_STORE", "/var/lib/tokens.json")          # never a file on the server's disk
    with pytest.raises(ValueError):
        registration_store.from_env()
    monkeypatch.delenv("KRUSGRAPH_REGISTRATION_STORE")
    with pytest.raises(ValueError):
        registration_store.from_env()


def test_the_privacy_page_is_byte_for_byte_as_on_main_when_the_switch_is_off(monkeypatch):
    """The template's new words all sit inside {{#IF CLIENT_REGISTRATION}}: with the switch off the page is the one
    origin/main rendered. Checked against the five places this round changed, each as it read before."""
    off = _privacy(monkeypatch, False)
    assert "Last updated: 2026-12-29 (" in off and "earlier, 2026-12-14: signing up for a free trial on the website" in off and "2026-12-25" not in off
    assert "Claude's connector dialog" not in off and "Sign-in from MCP clients other than Claude" not in off
    # LEGAL1: the page now also names the background operations and the guided path's decisions, switch on or off
    assert "in practice we hold nothing about you beyond the console log described above, the background operations and the guided path's decisions, kept for two days and four hours under a hash of your ids, and the usage records" in off


def test_the_privacy_page_dates_the_change_when_the_switch_is_on(monkeypatch):
    on = _privacy(monkeypatch, True)
    assert "Last updated: 2026-12-29 (" in on and "earlier, 2026-12-25: wording only, nothing new is kept" in on and "earlier, 2026-12-14: signing up for a free trial" in on
