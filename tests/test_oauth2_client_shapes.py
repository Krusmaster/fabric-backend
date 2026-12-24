"""2026-12-22, round OAUTH2: each AI tool's OAuth client shape, run through the whole flow offline.

For every tool on /docs/connect this file registers (or names itself with a client ID metadata document) with the
metadata that tool sends, then authorizes, approves, passes the faked Entra, redeems the code with PKCE at /oauth/token
and calls /mcp/connect, with the test doubles of tests/test_client_registration.py (Entra faked, a memory store, no
network). Each test says whether the shape signs in, or the reason it is refused.

Where each shape comes from is written above it, with the date it was read. "Documented" means read in the tool's own
source or documentation; "reported" means users' or a vendor's forum posts (read through search excerpts where the host
was not reachable from the build environment); "assumed" means no source was found and the fields are the plain RFC 7591
shape a public client sends, so the live sign-in has to confirm them.
"""
from __future__ import annotations

import json

import pytest

from fabric_backend import registration as reg
from test_client_registration import (BASE, CFG, DOCS, KEY, authorize_params, client, env, fake_fetch, keys,  # noqa: F401
                                      mcp_call, pkce, redeem, sign_in)

GRANTS = ["authorization_code", "refresh_token"]


def register(c, body):
    r = c.post("/oauth/register", json=body)
    return r.status_code, r.json()


def full_flow(c, entra, client_id, redirect_uri, **extra):
    """Authorize, approve, Entra, callback, token with PKCE, one MCP call. Returns the token answer."""
    code, verifier, _ = sign_in(c, entra, client_id, redirect_uri, **extra)
    r = redeem(c, client_id, redirect_uri, code, verifier)
    assert r.status_code == 200, r.text
    assert mcp_call(c, r.json()["access_token"]).status_code == 200
    return r.json()


def refused_on_this_server(c, client_id, redirect_uri, text):
    """The authorize request stops on this server's own page and never sends the browser anywhere."""
    r = c.get("/oauth/authorize", params=authorize_params(client_id, redirect_uri, pkce()[1]))
    assert r.status_code == 400 and "location" not in r.headers, r.text[:300]
    assert text in r.text
    return r


# ------------------------------------------------------------------ Cursor ------------------------------------------
# Reported, read 22 December 2026 through search excerpts (forum.cursor.com is not reachable from the build
# environment): a Cursor staff reply says the desktop app's dynamic registration lists three addresses, the cursor://
# callback, a cursor.com agents callback and http://localhost:8787/callback, and that the cursor.com callback is used
# only if the server's answer returns it ("if the /register response returns only http://localhost:8787/callback, then
# /authorize will also use the loopback callback"); a thread on 3.14.27 reports that application_type is omitted.
# The https callback's exact address is the one Cursor's documentation gives (docs/CLIENT-REGISTRATION.md). The other
# fields are assumed. Older builds registered the cursor:// address alone (forum reports, 2025-2026).
CURSOR_CUSTOM = "cursor://anysphere.cursor-mcp/oauth/callback"
CURSOR_WEB = "https://www.cursor.com/agents/mcp/oauth/callback"
CURSOR_LOCAL = "http://localhost:8787/callback"
CURSOR = {"client_name": "Cursor", "redirect_uris": [CURSOR_CUSTOM, CURSOR_WEB, CURSOR_LOCAL],
          "grant_types": GRANTS, "response_types": ["code"], "token_endpoint_auth_method": "none"}


def test_cursor_registers_with_its_three_addresses_and_the_cursor_scheme_one_is_left_out(env):
    with client(env=env) as c:
        status, out = register(c, CURSOR)
        assert status == 201, out                          # refused with invalid_redirect_uri before round OAUTH2
        assert out["redirect_uris"] == [CURSOR_WEB, CURSOR_LOCAL] and "client_secret" not in out
        full_flow(c, env["entra"], out["client_id"], CURSOR_LOCAL)
        # the dropped address was never registered: asking for it stops on this server's page
        refused_on_this_server(c, out["client_id"], CURSOR_CUSTOM, "is not registered for Cursor")


def test_an_older_cursor_with_only_the_cursor_scheme_address_is_still_refused(env):
    with client(env=env) as c:
        status, out = register(c, {**CURSOR, "redirect_uris": [CURSOR_CUSTOM]})
        assert status == 400 and out["error"] == "invalid_redirect_uri"
        assert "only https and loopback" in out["error_description"] and CURSOR_CUSTOM in out["error_description"]


def test_cursor_with_a_static_client_id_still_works(env):
    """The route on the Cursor page: registered once with the loopback address, then auth.CLIENT_ID in mcp.json."""
    with client(env=env) as c:
        status, out = register(c, {"client_name": "Cursor", "redirect_uris": [CURSOR_LOCAL]})
        assert status == 201
        full_flow(c, env["entra"], out["client_id"], CURSOR_LOCAL)


# ------------------------------------------------------------------ Codex -------------------------------------------
# Documented, read 22 December 2026: openai/codex main, codex-rs/cli/src/mcp_cmd.rs (`codex mcp login`, registration
# AUTO|CIMD|DCR, scopes from the resource's metadata when none are given) and codex-rs/rmcp-client/src/
# perform_oauth_login.rs (`http://{address}/callback`, bound on 127.0.0.1, port from mcp_oauth_callback_port or a free
# one); the registration body is the Rust MCP SDK's (modelcontextprotocol/rust-sdk main, crates/rmcp/src/transport/
# auth.rs, register_client): one redirect address, these grants, "none", ["code"], application_type "native", and the
# scope when there is one. client_name is assumed ("Codex"). Codex's CIMD client id URL was not found, so the CIMD path
# is not tested here.
def test_codex_registers_one_loopback_address_on_a_random_port(env):
    with client(env=env) as c:
        redirect = "http://127.0.0.1:50731/callback"
        status, out = register(c, {"client_name": "Codex", "redirect_uris": [redirect], "grant_types": GRANTS,
                                   "token_endpoint_auth_method": "none", "response_types": ["code"],
                                   "application_type": "native", "scope": CFG.scope})
        assert status == 201 and out["application_type"] == "native"
        full_flow(c, env["entra"], out["client_id"], redirect)


# ------------------------------------------------------------------ Qwen Code ---------------------------------------
# Documented, read 22 December 2026: QwenLM/qwen-code main, packages/core/src/mcp/oauth-provider.ts (registerClient,
# buildAuthorizationUrl) and constants.ts (MCP_OAUTH_CLIENT_NAME "Qwen Code MCP Client", port 7777, path
# /oauth/callback); oauth-utils.ts buildResourceParameter keeps the server URL's path. It sends code_challenge_method
# and an empty scope in the registration, and no scope in the authorization request when none is configured.
def test_qwen_code_registers_its_default_callback_and_asks_without_a_scope(env):
    with client(env=env) as c:
        redirect = "http://localhost:7777/oauth/callback"
        status, out = register(c, {"client_name": "Qwen Code MCP Client", "redirect_uris": [redirect],
                                   "grant_types": GRANTS, "response_types": ["code"],
                                   "token_endpoint_auth_method": "none", "code_challenge_method": ["S256"], "scope": ""})
        assert status == 201 and out["client_name"] == "Qwen Code MCP Client"
        full_flow(c, env["entra"], out["client_id"], redirect, scope=None, resource=f"{BASE}/mcp/connect")


# ------------------------------------------------------------------ VS Code with GitHub Copilot ---------------------
VSCODE_CIMD = "https://vscode.dev/oauth/client-metadata.json"
# Documented, read 22 December 2026: microsoft/vscode main, src/vs/base/common/oauth.ts fetchDynamicRegistration
# (client_uri https://code.visualstudio.com, grants filtered to the server's grant_types_supported, "none", ["code"],
# application_type "native", four redirect addresses). VS Code prefers its metadata document
# (https://vscode.dev/oauth/client-metadata.json), which tests/test_client_registration.py runs; this is the
# registration it falls back to.
def test_vs_code_falls_back_to_registration_with_its_four_addresses(env):
    with client(env=env) as c:
        uris = ["https://insiders.vscode.dev/redirect", "https://vscode.dev/redirect", "http://127.0.0.1/",
                "http://127.0.0.1:33418/"]
        status, out = register(c, {"client_name": "Visual Studio Code", "client_uri": "https://code.visualstudio.com",
                                   "grant_types": GRANTS, "response_types": ["code"],
                                   "token_endpoint_auth_method": "none", "application_type": "native",
                                   "redirect_uris": uris, "scope": CFG.scope})
        assert status == 201 and out["redirect_uris"] == uris
        full_flow(c, env["entra"], out["client_id"], "http://127.0.0.1:33418/")
        full_flow(c, env["entra"], VSCODE_CIMD, "http://127.0.0.1:41000/")


# ------------------------------------------------------------------ ChatGPT -----------------------------------------
# Reported, read 22 December 2026 through search excerpts (developers.openai.com is not reachable from the build
# environment): OpenAI's Authentication page lists CIMD, dynamic registration and PKCE; the changelog gives the stable
# callback https://chatgpt.com/connector_platform_oauth_redirect (with RFC 9207 iss, which this server sends) and the
# stable CIMD client id https://chatgpt.com/oauth/client.json. Copies of the document posted on the Auth0 community
# forum show token_endpoint_auth_method "private_key_jwt", token_endpoint_auth_methods_supported ["none",
# "private_key_jwt"], a jwks_uri, and redirect addresses of the form https://chatgpt.com/connector/oauth/<id>. The
# exact document is assumed from those posts. Since the founder's decision of 22 December 2026 such a document is taken as a
# public client because "none" is among its supported methods.
CHATGPT = "https://chatgpt.com/oauth/client.json"
CHATGPT_CB = "https://chatgpt.com/connector_platform_oauth_redirect"
CHATGPT_DOC = {"client_id": CHATGPT, "client_name": "ChatGPT", "redirect_uris": [CHATGPT_CB,
                                                                                 "https://chatgpt.com/connector/oauth/abc123"],
               "grant_types": GRANTS, "response_types": ["code"], "token_endpoint_auth_method": "private_key_jwt",
               "token_endpoint_auth_methods_supported": ["none", "private_key_jwt"],
               "jwks_uri": "https://chatgpt.com/oauth/jwks.json"}


def with_docs(env, extra):
    env["monkeypatch"].setattr(reg, "fetch_https", fake_fetch({**DOCS, **extra}, env["fetches"]))


def test_chatgpt_s_document_as_reported_signs_in_as_a_public_client(env):
    """The founder's decision of 22 December 2026: a document that prefers private_key_jwt but lists "none" among its
    supported methods is taken as a public client (PKCE, no key, no secret). Refused before that decision."""
    with_docs(env, {CHATGPT: CHATGPT_DOC})
    with client(env=env) as c:
        out = full_flow(c, env["entra"], CHATGPT, CHATGPT_CB)
        assert "refresh_token" in out
        r = c.post("/oauth/token", data={"grant_type": "refresh_token", "refresh_token": out["refresh_token"], "client_id": CHATGPT})
        assert r.status_code == 200


@pytest.mark.parametrize("doc", [
    {k: v for k, v in CHATGPT_DOC.items() if k != "token_endpoint_auth_methods_supported"},
    {**CHATGPT_DOC, "token_endpoint_auth_methods_supported": ["private_key_jwt"]},
    {**CHATGPT_DOC, "token_endpoint_auth_methods_supported": "none"},
    {**CHATGPT_DOC, "client_secret": "s"},
])
def test_a_document_without_none_among_its_methods_is_still_refused(env, doc):
    with_docs(env, {CHATGPT: doc})
    with client(env=env) as c:
        r = c.get("/oauth/authorize", params=authorize_params(CHATGPT, CHATGPT_CB, pkce()[1]))
        assert r.status_code == 400 and "location" not in r.headers
        assert "public clients only" in r.text or "secret" in r.text


def test_a_client_assertion_at_the_token_endpoint_is_refused_with_a_hint(env):
    """This server never checks a client's key: a private_key_jwt client that authenticates anyway is refused, even
    with a valid code and verifier, before the code is looked at."""
    with_docs(env, {CHATGPT: CHATGPT_DOC})
    with client(env=env) as c:
        code, verifier, _ = sign_in(c, env["entra"], CHATGPT, CHATGPT_CB)
        r = redeem(c, CHATGPT, CHATGPT_CB, code, verifier, client_assertion="eyJhbGciOiJSUzI1NiJ9.e30.sig",
                   client_assertion_type="urn:ietf:params:oauth:client-assertion-type:jwt-bearer")
        assert r.status_code == 400 and r.json()["error"] == "invalid_client"
        assert "never checks a client's key" in r.json()["error_description"]
        assert "access_token" not in r.json()


def test_registration_with_another_preferred_method_needs_none_among_the_supported_ones(env):
    with client(env=env) as c:
        body = {"client_name": "ChatGPT", "redirect_uris": [CHATGPT_CB], "token_endpoint_auth_method": "private_key_jwt"}
        status, out = register(c, body)
        assert status == 400 and out["error"] == "invalid_client_metadata"
        status, out = register(c, {**body, "token_endpoint_auth_methods_supported": ["private_key_jwt"]})
        assert status == 400
        status, out = register(c, {**body, "token_endpoint_auth_methods_supported": ["none", "private_key_jwt"],
                                   "jwks_uri": "https://chatgpt.com/oauth/jwks.json"})
        assert status == 201 and out["token_endpoint_auth_method"] == "none" and "jwks_uri" not in out
        full_flow(c, env["entra"], out["client_id"], CHATGPT_CB)
        status, out = register(c, {**body, "token_endpoint_auth_methods_supported": ["none"], "client_secret": "s"})
        assert status == 400


def test_chatgpt_s_document_with_none_signs_in(env):
    with_docs(env, {CHATGPT: {**CHATGPT_DOC, "token_endpoint_auth_method": "none"}})
    with client(env=env) as c:
        full_flow(c, env["entra"], CHATGPT, CHATGPT_CB)
        full_flow(c, env["entra"], CHATGPT, "https://chatgpt.com/connector/oauth/abc123")


def test_chatgpt_s_callback_must_be_listed_in_its_document(env):
    """Reported on the Auth0 forum: ChatGPT went to the stable callback while its document listed only the
    per-connector one. This server refuses that on its own page."""
    with_docs(env, {CHATGPT: {**CHATGPT_DOC, "token_endpoint_auth_method": "none",
                              "redirect_uris": ["https://chatgpt.com/connector/oauth/abc123"]}})
    with client(env=env) as c:
        refused_on_this_server(c, CHATGPT, CHATGPT_CB, "is not registered for ChatGPT")


# Assumed, 22 December 2026: ChatGPT's dynamic registration (OpenAI's page says it registers once per connector and
# reuses the client id; the body fields are not documented in what could be read).
def test_chatgpt_registers_dynamically_with_its_stable_callback(env):
    with client(env=env) as c:
        status, out = register(c, {"client_name": "ChatGPT", "redirect_uris": [CHATGPT_CB], "grant_types": GRANTS,
                                   "response_types": ["code"], "token_endpoint_auth_method": "none"})
        assert status == 201 and out["application_type"] == "web"
        full_flow(c, env["entra"], out["client_id"], CHATGPT_CB)


# ------------------------------------------------------------------ Le Chat -----------------------------------------
# Assumed, 22 December 2026: Mistral's MCP connector page (docs.mistral.ai, le-chat/knowledge-integrations/connectors/
# mcp-connectors) says a custom connector can sign in with OAuth, but no callback address or registration method was
# found. The shape is plain dynamic registration with an https callback on Mistral's own domain; the address is made up.
def test_le_chat_assumed_registration_with_an_https_callback(env):
    with client(env=env) as c:
        redirect = "https://chat.mistral.ai/connectors/oauth/callback"
        status, out = register(c, {"client_name": "Le Chat", "redirect_uris": [redirect], "grant_types": GRANTS,
                                   "response_types": ["code"], "token_endpoint_auth_method": "none"})
        assert status == 201
        full_flow(c, env["entra"], out["client_id"], redirect)


# ------------------------------------------------------------------ Lovable -----------------------------------------
# Reported, read 22 December 2026 through a search excerpt: a post on the Square developer forum ("MCP Allowlist
# Request - Lovable") says Lovable registers https://lovable.dev/oauth/callback by dynamic registration. Lovable's own
# page (docs.lovable.dev/integrations/custom-mcp) is cited on the Lovable docs page; the other fields are assumed.
def test_lovable_registers_its_https_callback(env):
    with client(env=env) as c:
        redirect = "https://lovable.dev/oauth/callback"
        status, out = register(c, {"client_name": "Lovable", "redirect_uris": [redirect], "grant_types": GRANTS,
                                   "response_types": ["code"], "token_endpoint_auth_method": "none"})
        assert status == 201
        full_flow(c, env["entra"], out["client_id"], redirect)


# ------------------------------------------------------------------ DeepSeek Harness --------------------------------
# Reported, read 22 December 2026 through a search excerpt: a guide on composio.dev ("How to Connect MCP Servers to
# DeepSeek Harness") shows remote MCP servers mounted over streamable HTTP with a key in a header, and no OAuth sign-in.
# No OAuth client shape was found, so this locks what such a client meets: a 401 that names this address's metadata.
def test_deepseek_harness_without_an_oauth_client_gets_the_challenge_and_nothing_else(env):
    with client(env=env) as c:
        r = c.post("/mcp/connect", json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
                   headers={"Accept": "application/json, text/event-stream", "Authorization": "Bearer an-api-key"})
        assert r.status_code == 401 and "resource_metadata=" in r.headers["www-authenticate"]


# ------------------------------------------------------------------ what dropping does not loosen -------------------

@pytest.mark.parametrize("bad", [
    "https://tool.example/cb#frag", "https://user:pw@tool.example/cb", "http://tool.example/cb",
    "https://203.0.113.5/cb", "https://*.tool.example/cb", "https://tool.example/" + "a" * 600,
])
def test_a_bad_address_next_to_a_good_one_still_refuses_the_whole_registration(bad):
    status, out = reg.register({"client_name": "A tool", "redirect_uris": ["http://localhost:8787/callback", bad]},
                               reg.Keys(lambda: KEY))
    assert status == 400 and out["error"] == "invalid_redirect_uri", out


@pytest.mark.parametrize("other", ["cursor://anysphere.cursor-mcp/oauth/callback", "com.example.tool:/oauth2redirect",
                                   "javascript:alert(1)", "file:///etc/passwd", "ftp://tool.example/cb"])
def test_other_schemes_are_left_out_never_signed_into_the_client_id(other):
    k = reg.Keys(lambda: KEY)
    status, out = reg.register({"client_name": "A tool", "redirect_uris": [other, "http://127.0.0.1/cb"]}, k)
    assert status == 201 and out["redirect_uris"] == ["http://127.0.0.1/cb"] and out["application_type"] == "native"
    body = json.loads(reg.unb64u(out["client_id"][len(reg.DCR_PREFIX):].split(".")[0]))
    assert body["r"] == ["http://127.0.0.1/cb"]
    assert not reg.dcr_client(out["client_id"], k).allows(other)


def test_a_registration_that_drops_an_address_says_so_in_the_operator_log(env, capsys):
    with client(env=env) as c:
        register(c, CURSOR)
    lines = [json.loads(x) for x in capsys.readouterr().out.splitlines() if "client_registration.registered" in x]
    assert lines and lines[-1]["dropped"] == 1 and "cursor" not in json.dumps(lines[-1])


def test_the_registration_rate_limit_still_applies_with_dropping(env):
    env["monkeypatch"].setenv("KRUSGRAPH_REGISTRATION_RATE_REGISTER", "2/hour")
    with client(env=env) as c:
        assert [register(c, CURSOR)[0] for _ in range(3)] == [201, 201, 429]
