"""Round CONSENT1 (29 December 2026): the answer when Microsoft Entra says the app is not approved (AADSTS65001).

Before: "Your organisation has not consented to this app yet" and "An administrator ... has to grant consent once", with
no link and nothing to send. Now the answer holds the approval link (entra.admin_consent_url, for the app that made the
exchange), a text ready to send and, where the operator has set one, the contact address; the start path, /app, the
sign-in pages, /start's e-mail and the docs page use the same words (fabric_backend/approval.py).

Fake configurations and invented ids; nothing reaches the network.
"""
from __future__ import annotations

import hashlib
import html as _html
import json

import pytest

pytest.importorskip("jwt")
from starlette.testclient import TestClient  # noqa: E402

from fabric_backend import (access, approval, errors, guided_app, mcp_apps_next, missing, pages, registration_flow,  # noqa: E402
                            server, start_guide, workload_api)
from fabric_backend.entra import EntraConfig, TokenError, admin_consent_url  # noqa: E402

OWN = "11111111-2222-3333-4444-555555555555"
WORKLOAD = "99999999-8888-7777-6666-555555555555"
HOSTED_APP = "6b92ed27-66e7-4767-8e72-eeb4b66da277"
TENANT = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
CFG = EntraConfig("https://mcp.example.com/mcp", OWN, "s3cret")
REFUSED = ("on-behalf-of failed: invalid_grant — AADSTS65001: The user or administrator has not consented to use the "
           "application with ID 'x'")


@pytest.fixture(autouse=True)
def own_app(monkeypatch):
    for k in ("KRUSGRAPH_SELF_HOSTED", "KRUSGRAPH_TENANT_MODE", "KRUSGRAPH_TENANT_ID", access.PIPELINE_EXECUTE_ENV,
              access.TABLE_COMPARE_ENV):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    monkeypatch.setenv("MCP_PUBLIC_URL", CFG.public_url)
    monkeypatch.setenv("ENTRA_CLIENT_ID", OWN)
    monkeypatch.setenv("ENTRA_CLIENT_SECRET", "s3cret")
    monkeypatch.setenv("CONTACT_EMAIL", "help@example.com")
    a = server.Auth()
    a.entra = CFG
    monkeypatch.setattr(server, "auth", a)

    def refuse(ctx):
        raise TokenError(REFUSED)
    monkeypatch.setattr(server, "_headers", refuse)


def ask() -> dict:
    return json.loads(server.list_workspaces())


def test_the_answer_says_what_happened_and_holds_the_link_and_the_text():
    a = ask()
    assert list(a) == ["error", "kind", "hint", "approval_link", "message_to_admin", "help"] and a["kind"] == "consent"
    assert a["error"].startswith("Your organisation has not approved Krusgraph yet (Entra AADSTS65001).")
    assert a["approval_link"] == admin_consent_url(CFG)
    assert a["approval_link"] in a["hint"] and a["approval_link"] in a["message_to_admin"]
    assert a["hint"].endswith(errors.docs_url("first-time-errors"))
    assert "help@example.com" in a["help"]
    m = a["message_to_admin"]
    for part in ("What it is: Krusgraph connects", "delegated permissions only", "runs as the signed-in person, with that "
                 "person's own Fabric permissions", "no application permissions", "https://mcp.example.com/it"):
        assert part in m, part


def test_every_permission_has_one_reason_and_an_opt_in_one_only_when_on(monkeypatch):
    rows = [s for names, _ in approval.WHY for s in names]
    assert sorted(rows) == sorted({g.scope for g in access.table_grants()} | {o.scope for o in access.OPT_IN})
    granted = {g.scope for g in access.table_grants()}
    text = ask()["message_to_admin"]
    assert all(s in text for s in granted) and not any(o.scope in text for o in access.OPT_IN)
    monkeypatch.setenv(access.PIPELINE_EXECUTE_ENV, "1")
    assert "DataPipeline.Execute.All" in ask()["message_to_admin"]


def test_entras_own_code_is_named_and_none_is_made_up():
    said = errors.explain(TokenError("on-behalf-of failed: interaction_required — AADSTS90094: Admin consent is required."))
    assert said["kind"] == "consent" and "(Entra AADSTS90094)" in said["error"] and "65001" not in said["error"]
    said = errors.explain(TokenError("on-behalf-of failed: consent_required"))
    assert said["kind"] == "consent" and "AADSTS" not in said["error"]


def test_a_text_client_reads_the_text_with_its_line_breaks_and_the_next_step_names_it():
    a = ask()
    steps = mcp_apps_next.error_steps("list_workspaces", {}, a)
    assert steps[0]["label"] == "Show the text for our administrator" and "the permission" not in steps[0]["say"]
    lead = mcp_apps_next.lead("list_workspaces", a, steps)
    assert a["message_to_admin"] in lead and a["approval_link"] in lead.split("Text to send", 1)[0] and a["help"] in lead


def test_an_answer_that_names_a_scope_is_as_before():
    out = server._consent({"http": 403, "body": json.dumps({"errorCode": "InsufficientScopes"})}, "Item.ReadWrite.All", "creating the semantic model 'm'")
    assert out["kind"] == "consent" and "Item.ReadWrite.All" in out["scope"]
    assert not {"approval_link", "message_to_admin", "help"} & set(out)
    assert mcp_apps_next.error_steps("create_semantic_model", {}, out)[0]["label"] == "What the admin must add"
    assert "Text to send" not in mcp_apps_next.lead("create_semantic_model", out, [])


# ------------------------------------------------------------------ whose app ---------------------------------------

def test_a_self_hosted_server_names_its_own_app_tenant_and_no_page_of_ours(monkeypatch):
    monkeypatch.setenv("KRUSGRAPH_SELF_HOSTED", "1")
    monkeypatch.setenv("KRUSGRAPH_TENANT_MODE", "single")
    monkeypatch.setenv("KRUSGRAPH_TENANT_ID", TENANT)
    monkeypatch.delenv("CONTACT_EMAIL")
    monkeypatch.delenv("PRODUCT_NAME")
    a = ask()
    assert a["approval_link"] == f"https://login.microsoftonline.com/{TENANT}/adminconsent?client_id={OWN}"
    said = json.dumps(a)
    assert HOSTED_APP not in said and "krusgraph.com" not in said and "help" not in a
    assert "mcp.example.com" not in said                         # its site pages are not served in this mode
    assert "/docs/SCOPES.md" in a["message_to_admin"]


def test_without_a_client_id_there_is_no_link_and_no_text(monkeypatch):
    monkeypatch.setattr(server.auth, "entra", None)
    a = ask()
    assert list(a) == ["error", "kind", "hint"] and "login.microsoftonline.com" not in json.dumps(a)
    row = missing.rows(failed={"kind": "consent"})[0]
    assert row["state"] == "missing" and "approval_link" not in row and "login.microsoftonline.com" not in json.dumps(row)


def test_the_item_in_fabric_names_the_workload_app_not_the_connectors():
    with server.workload_tokens(workload_api.Tokens(None, "t", TENANT, WORKLOAD)):
        a = workload_api.for_editor(ask())
    assert a["approval_link"].endswith(f"client_id={WORKLOAD}") and OWN not in json.dumps(a)
    assert "reload the page in Fabric" in a["hint"] and "Claude" not in a["hint"] + a["message_to_admin"]
    assert "Workspace.ReadWrite.All" in a["message_to_admin"]
    with server.workload_tokens(guided_app.SessionTokens(None, "t", TENANT, "w")):       # /app: the site's own app
        assert ask()["approval_link"].endswith(f"client_id={OWN}")


# ------------------------------------------------------------------ start, /app, the pages and the docs --------------

def test_start_and_app_carry_the_link_and_the_text():
    out = json.loads(server.start())
    row = out["missing"]["rows"][0]
    want = ask()
    assert out["stopped"] == "consent" and row["message_to_admin"] == want["message_to_admin"]
    assert want["approval_link"] in out["say"]
    lead = mcp_apps_next.start_lead(out)
    assert want["message_to_admin"] in lead and want["approval_link"] in lead.split("Text to send", 1)[0]
    v = guided_app.view(out)
    assert v["approval"] == {k: want[k] for k in ("approval_link", "message_to_admin", "help")}


def test_the_app_shows_the_whole_hint(monkeypatch):
    """guided_app.view cuts a hint at 400 characters: the longest one, with a tenant id in the link, fits."""
    monkeypatch.setenv("KRUSGRAPH_TENANT_MODE", "single")
    monkeypatch.setenv("KRUSGRAPH_TENANT_ID", TENANT)
    monkeypatch.setenv("MCP_PUBLIC_URL", "https://krusgraph.com/mcp")
    a = ask()
    assert guided_app.view(a)["hint"] == a["hint"]


def test_one_source_for_every_text_to_an_administrator():
    same = approval.permission_lines()
    core = "What you approve: delegated permissions only."
    docs = _html.unescape(TestClient(server.build_app()).get("/docs/get-started/first-time-errors").text)
    texts = {"tool": ask()["message_to_admin"], "note": pages.admin_note(), "e-mail": start_guide.it_email()[1]}
    for where, text in texts.items():
        assert same in text and core in text, where
    assert texts["note"] == approval.note(pages.consent_link(), "https://mcp.example.com/it")
    assert 'id="the-text-for-your-administrator"' in docs and core in docs
    assert all(line in docs for line in same.splitlines()) and f"client_id={OWN}" in docs


def test_the_sign_in_page_names_the_contact_address_only_when_there_is_one(monkeypatch):
    page = registration_flow.admin_consent_html("Krusgraph", "AADSTS65001", "sign in again here.", "")
    assert "you can write to help@example.com" in page
    monkeypatch.delenv("CONTACT_EMAIL")
    page = registration_flow.admin_consent_html("Krusgraph", "AADSTS65001", "sign in again here.", "")
    assert "you can write to" not in page and "contact@" not in page


# ------------------------------------------------------------------ every other kind is as before -------------------

def test_every_other_answer_is_byte_for_byte_as_before():
    """The digest was made from the code before this round (origin/main b6180398) with the same inputs."""
    said = [errors.explain(TokenError(f"on-behalf-of failed: x — AADSTS{c}: refused")) for c in
            ("50076", "50079", "53003", "530032", "7000215", "700016", "50173", "70008", "12345")]
    said += [errors.explain(e, "workspace 'w'") for e in (TokenError("invalid token"), PermissionError("x"), TimeoutError("x"),
                                                          LookupError("no such item"), RuntimeError("no SQL analytics endpoint yet"),
                                                          ValueError("x"), KeyError("id"))]
    said += [errors.classify_http(s, b, "workspace 'w'") for s in (400, 401, 403, 404, 429, 500)
             for b in ("", json.dumps({"errorCode": "CapacityNotActive", "message": "not active"}))]
    said += [errors._answer(k, "x") for k in errors.HINTS if k != "consent"]
    said += [missing.block(failed={"kind": k, "error": "x"}) for k in ("sign_in", "mfa", "no_access", "capacity")]
    said += [missing.block(workspace={"id": "w", "capacity_id": "c"}, sources=[{"name": "s"}])]
    assert hashlib.sha256(json.dumps(said, sort_keys=True).encode()).hexdigest() == DIGEST


DIGEST = "96bc1951f4a656c2d344a201f9ee2d6c0956045126a5028e30743d0fa1224afb"
