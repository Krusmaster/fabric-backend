"""Round SELFHOST1 (27 December 2026): single-tenant mode, self-hosted mode and the start check (fabric_backend/self_host.py).

No network: tokens are signed with a key made here and read through a fake JWKS; every HTTP request the server makes is
caught before it leaves the process and its host is recorded.
"""
from __future__ import annotations

import io
import json
import re
import time
from pathlib import Path
from urllib.parse import urlsplit

import pytest

jwt = pytest.importorskip("jwt")
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402

from fabric_backend import self_host  # noqa: E402
from fabric_backend.entra import EntraConfig, TenantNotAllowed, TokenError, Validator, protected_resource_metadata  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = "https://mcp.example.com/mcp"
CID = "11111111-2222-3333-4444-555555555555"
OWN = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
OTHER = "bbbbbbbb-0000-0000-0000-000000000000"
SETTINGS = ("KRUSGRAPH_TENANT_MODE", "KRUSGRAPH_TENANT_ID", "KRUSGRAPH_SELF_HOSTED", "ENTRA_ALLOWED_TENANTS",
            "KRUSGRAPH_WORKLOAD_ALLOWED_TENANTS", "KRUSGRAPH_CLIENT_REGISTRATION", "KRUSGRAPH_REGISTRATION_CLIENT_DOMAINS",
            "KRUSGRAPH_TENANT_ACCESS") + tuple(n for n, _ in self_host.KRUSGRAPH_ONLY + self_host.KRUSGRAPH_ONLY_VALUES)


class FakeJWKS:
    def __init__(self, key):
        self.key = key

    def get_signing_key_from_jwt(self, token):
        return type("K", (), {"key": self.key})()


@pytest.fixture(scope="module")
def keys():
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return priv, priv.public_key()


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    for name in SETTINGS:
        monkeypatch.delenv(name, raising=False)


def tok(priv, tid=OWN, **over):
    claims = {"aud": PUBLIC, "iss": f"https://login.microsoftonline.com/{tid}/v2.0", "tid": tid,
              "exp": int(time.time()) + 600, "scp": "user_impersonation", "oid": "user-1"}
    claims.update(over)
    return jwt.encode(claims, priv, algorithm="RS256")


def cfg():
    return EntraConfig(PUBLIC, CID, "s3cret")


def single(monkeypatch, tid=OWN):
    monkeypatch.setenv("KRUSGRAPH_TENANT_MODE", "single")
    monkeypatch.setenv("KRUSGRAPH_TENANT_ID", tid)
    monkeypatch.setenv("MCP_PUBLIC_URL", PUBLIC)              # SELFHOST5: the whole sign-in, not the client id alone
    monkeypatch.setenv("ENTRA_CLIENT_ID", CID)
    monkeypatch.setenv("ENTRA_CLIENT_SECRET", "s3cret")


def entra_server(monkeypatch, pub, wrap=True):
    """server.auth with the test app's configuration; the validator through Auth.validator, so the mode applies."""
    from fabric_backend import entra, server
    monkeypatch.setenv("MCP_PUBLIC_URL", PUBLIC)
    monkeypatch.setenv("ENTRA_CLIENT_ID", CID)
    monkeypatch.setenv("ENTRA_CLIENT_SECRET", "s3cret")
    monkeypatch.setattr(entra, "Validator", lambda c, *a, **k: Validator(c, FakeJWKS(pub), *a, **k))
    a = server.Auth()
    a.entra = self_host.entra_config(cfg())
    monkeypatch.setattr(server, "auth", a)
    return server


INIT = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}}
ACCEPT = "application/json, text/event-stream"


# ------------------------------------------------------------------ single-tenant --------------------------------------

def test_single_tenant_right_tenant_passes_wrong_tenant_is_refused(monkeypatch, keys):
    priv, pub = keys
    single(monkeypatch)
    v = self_host.validator(Validator(self_host.entra_config(cfg()), FakeJWKS(pub)))
    assert v.validate(tok(priv))["tid"] == OWN
    with pytest.raises(TenantNotAllowed):
        v.validate(tok(priv, tid=OTHER))
    with pytest.raises(TokenError):                       # the inner checks still come first: issuer per tenant
        v.validate(tok(priv, iss=f"https://login.microsoftonline.com/{OTHER}/v2.0"))
    assert v.cfg.allowed_tenants == {OWN}                 # the wrapper hands the rest to entra.Validator


def test_single_tenant_over_http_metadata_and_mcp(monkeypatch, keys):
    from starlette.testclient import TestClient
    priv, pub = keys
    single(monkeypatch)
    server = entra_server(monkeypatch, pub)
    with TestClient(server.build_app(), base_url="https://mcp.example.com") as client:
        meta = client.get("/.well-known/oauth-protected-resource").json()
        assert meta["authorization_servers"] == [f"https://login.microsoftonline.com/{OWN}/v2.0"]
        assert meta["resource"] == PUBLIC
        ok = client.post("/mcp", json=INIT, headers={"Authorization": f"Bearer {tok(priv)}", "Accept": ACCEPT})
        assert ok.status_code == 200 and '"serverInfo"' in ok.text
        bad = client.post("/mcp", json=INIT, headers={"Authorization": f"Bearer {tok(priv, tid=OTHER)}", "Accept": ACCEPT})
        assert bad.status_code == 401 and 'error="invalid_token"' in bad.headers["www-authenticate"]


def test_single_tenant_sign_in_and_consent_use_the_tenant(monkeypatch):
    from fabric_backend import pages, server
    assert self_host.authority_tenant() == "organizations"
    single(monkeypatch)
    assert self_host.authority_tenant() == OWN
    assert f"login.microsoftonline.com/{OWN}/adminconsent" in pages.consent_link(CID)
    monkeypatch.setattr(server.auth, "entra", cfg())
    assert urlsplit(server._execute_admin()["consent_url"]).path == f"/{OWN}/adminconsent"
    for name in ("registration_flow", "guided_app"):
        text = (ROOT / "fabric_backend" / f"{name}.py").read_text(encoding="utf-8")
        assert "/organizations/oauth2" not in text and text.count("{_authority_tenant()}/oauth2/v2.0/") == 2, name


def test_workload_validator_is_single_tenant_too(monkeypatch):
    from fabric_backend import workload_api
    src = Path(workload_api.__file__).read_text(encoding="utf-8")
    assert "validator or _single_tenant(Validator(cfg, subscribed=workload_answered))" in src
    single(monkeypatch)
    inner = object()
    assert isinstance(self_host.validator(inner), self_host.SingleTenantValidator)


# ------------------------------------------------------------------ the start check -----------------------------------

@pytest.mark.parametrize("env,needle", [
    ({"KRUSGRAPH_TENANT_MODE": "single", "ENTRA_CLIENT_ID": CID}, "needs KRUSGRAPH_TENANT_ID"),
    ({"KRUSGRAPH_TENANT_MODE": "single", "KRUSGRAPH_TENANT_ID": "contoso", "ENTRA_CLIENT_ID": CID}, "a GUID"),
    ({"KRUSGRAPH_TENANT_ID": OWN}, "is not single"),
    ({"KRUSGRAPH_TENANT_MODE": "one"}, "single or multi"),
    ({"KRUSGRAPH_TENANT_MODE": "single", "KRUSGRAPH_TENANT_ID": OWN}, "needs Entra sign-in"),
    ({"KRUSGRAPH_TENANT_MODE": "single", "KRUSGRAPH_TENANT_ID": OWN, "ENTRA_CLIENT_ID": CID,
      "ENTRA_ALLOWED_TENANTS": f"{OWN},{OTHER}"}, "ENTRA_ALLOWED_TENANTS names a tenant other"),
    ({"KRUSGRAPH_TENANT_MODE": "single", "KRUSGRAPH_TENANT_ID": OWN, "ENTRA_CLIENT_ID": CID,
      "KRUSGRAPH_WORKLOAD_ALLOWED_TENANTS": OTHER}, "KRUSGRAPH_WORKLOAD_ALLOWED_TENANTS names"),
    ({"KRUSGRAPH_TENANT_MODE": "single", "KRUSGRAPH_TENANT_ID": OWN, "ENTRA_CLIENT_ID": CID,
      "KRUSGRAPH_MARKETPLACE": "1"}, "KRUSGRAPH_MARKETPLACE is on in single-tenant mode"),
    ({"KRUSGRAPH_SELF_HOSTED": "1", "KRUSGRAPH_TRIAL": "1"}, "KRUSGRAPH_TRIAL is on in self-hosted mode"),
    ({"KRUSGRAPH_SELF_HOSTED": "1", "KRUSGRAPH_MAIL": "yes"}, "KRUSGRAPH_MAIL"),
    ({"KRUSGRAPH_SELF_HOSTED": "1", "KRUSGRAPH_FOUNDER_WEBHOOK_URL": "https://example.com/hook"}, "FOUNDER_WEBHOOK"),
    ({"KRUSGRAPH_SELF_HOSTED": "1", "KRUSGRAPH_DEMO_CAPACITY_ID": "x"}, "demo capacity"),
    ({"KRUSGRAPH_SELF_HOSTED": "1", "KRUSGRAPH_TENANT_ACCESS": "table"}, "KRUSGRAPH_TENANT_ACCESS=table"),
    ({"KRUSGRAPH_SELF_HOSTED": "1", "KRUSGRAPH_CLIENT_REGISTRATION": "1"}, "KRUSGRAPH_REGISTRATION_CLIENT_DOMAINS"),
])
def test_a_contradictory_configuration_stops_the_start(monkeypatch, env, needle):
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    out = io.StringIO()
    with pytest.raises(ValueError, match=re.escape(needle)):
        self_host.check(out=out)
    line = json.loads(out.getvalue())
    assert line["event"] == "modes" and line["ok"] is False and any(needle in p for p in line["problems"])
    from fabric_backend import server
    with pytest.raises(ValueError, match="self-hosting configuration"):
        server.build_app()                                # the server's own start refuses it as well


def test_every_krusgraph_only_switch_is_refused_self_hosted(monkeypatch):
    monkeypatch.setenv("KRUSGRAPH_SELF_HOSTED", "1")
    for name, _ in self_host.KRUSGRAPH_ONLY:
        monkeypatch.setenv(name, "1")
    for name, _ in self_host.KRUSGRAPH_ONLY_VALUES:
        monkeypatch.setenv(name, "x")
    found = " ".join(self_host.problems())
    for name, _ in self_host.KRUSGRAPH_ONLY + self_host.KRUSGRAPH_ONLY_VALUES:
        assert name in found, name


def test_a_consistent_configuration_logs_its_modes(monkeypatch, capsys):
    single(monkeypatch)
    monkeypatch.setenv("KRUSGRAPH_SELF_HOSTED", "1")
    monkeypatch.setenv("ENTRA_ALLOWED_TENANTS", OWN.upper())
    monkeypatch.setenv("KRUSGRAPH_CLIENT_REGISTRATION", "1")
    monkeypatch.setenv("KRUSGRAPH_REGISTRATION_CLIENT_DOMAINS", "vscode.dev")
    line = self_host.check()
    printed = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert printed == line == {"krusgraph": "server", "event": "modes", "tenant_mode": "single", "tenant_id": OWN,
                               "self_hosted": True, "ok": True}


# ------------------------------------------------------------------ self-hosted ----------------------------------------

class Caught(Exception):
    pass


@pytest.fixture
def network(monkeypatch):
    """Every outgoing request is recorded and answered here: requests (and so the OBO exchange and Fabric), urllib and
    raw sockets. Fabric's list of workspaces and Entra's token endpoint get invented answers; anything else raises."""
    import socket
    import urllib.request
    import requests
    hosts: list[str] = []

    class Resp:
        def __init__(self, body):
            self.status_code, self._body, self.headers, self.ok = 200, body, {"content-type": "application/json"}, True
            self.text = json.dumps(body)

        def json(self):
            return self._body

        def raise_for_status(self):
            return None

    def request(self, method, url, *a, **k):
        host = urlsplit(url).hostname or ""
        hosts.append(host)
        if host == "login.microsoftonline.com" and url.endswith("/oauth2/v2.0/token"):
            return Resp({"access_token": "downstream", "expires_in": 3600})
        if host == "api.fabric.microsoft.com" and "/v1/workspaces" in url:
            return Resp({"value": [{"id": "ws-1", "displayName": "Alpha", "type": "Workspace"}]})
        raise Caught(url)

    def urlopen(req, *a, **k):
        hosts.append(urlsplit(req if isinstance(req, str) else req.full_url).hostname or "")
        raise Caught("urlopen")

    def connect(*a, **k):
        hosts.append(str(a[0][0] if a and isinstance(a[0], tuple) else a))
        raise Caught("socket")

    monkeypatch.setattr(requests.sessions.Session, "request", request)
    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(socket, "create_connection", connect)
    return hosts


MICROSOFT = re.compile(r"(^|\.)(microsoftonline\.com|fabric\.microsoft\.com|powerbi\.com|windows\.net|azure\.net)$")


def test_self_hosted_serves_only_mcp_and_calls_only_microsoft(monkeypatch, keys, network):
    from starlette.testclient import TestClient
    priv, pub = keys
    single(monkeypatch)
    monkeypatch.setenv("KRUSGRAPH_SELF_HOSTED", "1")
    monkeypatch.setenv("PRODUCT_NAME", "Krusgraph")
    server = entra_server(monkeypatch, pub)
    with TestClient(server.build_app(), base_url="https://mcp.example.com") as client:
        assert client.get("/healthz").json()["ok"] is True
        assert client.get("/health").status_code == 200
        for path in ("/.well-known/oauth-protected-resource", "/.well-known/oauth-protected-resource/mcp",
                     "/.well-known/oauth-protected-resource/mcp/read"):
            assert client.get(path).status_code == 200, path
        assert client.post("/mcp", json=INIT).status_code == 401
        for path in ("/", "/docs", "/privacy", "/pricing", "/blog", "/signup", "/app", "/check", "/metrics",
                     "/admin/customers", "/llms.txt", "/sitemap.xml", "/robots.txt", "/mcp/server-card",
                     "/marketplace/landing", "/static/site.css", "/.well-known/security.txt", "/mcp/connect", "/oauth/token"):
            r = client.get(path, headers={"Accept": "text/html"})
            assert r.status_code == 404 and r.text == "not found", path
        head = {"Authorization": f"Bearer {tok(priv)}", "Accept": ACCEPT}
        assert client.post("/mcp", json=INIT, headers=head).status_code == 200
        call = {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "list_workspaces", "arguments": {}}}
        r = client.post("/mcp", json=call, headers=head)
        assert r.status_code == 200 and "Alpha" in r.text, r.text[:400]
    assert network, "the tool call should have reached the (faked) Microsoft endpoints"
    assert not [h for h in network if "krusgraph" in h]
    assert all(MICROSOFT.search(h) for h in network), network


def test_self_hosted_with_registration_serves_its_paths(monkeypatch):
    assert self_host.served("/mcp/connect", registration=True) and self_host.served("/oauth/authorize", registration=True)
    assert not self_host.served("/mcp/connect") and not self_host.served("/oauth/authorize")
    assert self_host.served("/workload/v1/review") and self_host.served("/mcp/") and not self_host.served("/workload")


OUTGOING = {   # every module that can open a connection, and what self-hosted mode does with it (the PR's table)
    "__init__.py": "Fabric REST", "server.py": "Entra token, Fabric REST, GraphQL", "entra.py": "Entra token, JWKS",
    "platforms/fabric.py": "Fabric REST, SQL endpoint (TDS)", "data_agent.py": "Fabric REST, Power BI",
    "workload_api.py": "Fabric REST", "deploy.py": "Fabric REST", "ignite.py": "Fabric REST", "report.py": "Fabric REST",
    "lineage.py": "Fabric REST", "table_gap.py": "Fabric REST", "csn_onelake.py": "OneLake", "lifecycle.py": "OneLake",
    "sap_landing.py": "OneLake (command line)", "guided_agent.py": "Fabric data agent", "keyvault.py": "Key Vault",
    "registration_store.py": "Table Storage", "entitlements.py": "Table Storage (refused)", "registration.py": "CIMD hosts",
    "registration_flow.py": "Entra token", "guided_app.py": "Entra token (/app not served)",
    "marketplace.py": "Marketplace (refused)", "billing.py": "founder webhook (refused)", "mail.py": "e-mail (refused)",
    "signup.py": "Entra discovery (not served)", "demo_capacity.py": "ARM (refused)", "health.py": "notebook code",
    "monitor.py": "notebook code", "platforms/databricks.py": "customer's Databricks (local server)",
    "platforms/snowflake.py": "customer's Snowflake (local server)", "platforms/local.py": "ODBC (local server)",
    "change_demo.py": "none (replaces requests offline)", "errors.py": "none (text)",
}


def test_every_module_that_can_call_out_is_in_the_table():
    pattern = re.compile(r"requests\.(get|post|put|patch|delete|request|Session)|urlopen|urllib\.request|smtplib|"
                         r"http\.client|aiohttp|pyodbc\.connect|PyJWKClient|import requests")
    found = {str(p.relative_to(ROOT / "fabric_backend")) for p in (ROOT / "fabric_backend").rglob("*.py")
             if pattern.search(p.read_text(encoding="utf-8"))}
    assert found <= set(OUTGOING), sorted(found - set(OUTGOING))


# ------------------------------------------------------------------ switches off ---------------------------------------

def test_switches_off_change_nothing(monkeypatch, capsys):
    c = cfg()
    meta = protected_resource_metadata(c)
    assert self_host.metadata(meta) is meta and meta["authorization_servers"] == [
        "https://login.microsoftonline.com/organizations/v2.0"]
    inner = object()
    assert self_host.validator(inner) is inner
    assert self_host.entra_config(c) is c and c.allowed_tenants == set()
    app = object()
    assert self_host.wrap(app) is app and self_host.wrap(app, registration=True) is app
    assert self_host.check() is None and capsys.readouterr().out == ""
    assert self_host.authority_tenant() == "organizations" and self_host.problems() == []
    monkeypatch.setenv("KRUSGRAPH_TENANT_MODE", "multi")       # multi is the default said out loud: nothing changes
    assert self_host.metadata(meta) is meta and self_host.validator(inner) is inner


def test_switches_off_the_hosted_app_is_as_before(monkeypatch, keys):
    from starlette.testclient import TestClient
    priv, pub = keys
    server = entra_server(monkeypatch, pub)
    with TestClient(server.build_app(), base_url="https://mcp.example.com") as client:
        assert client.get("/.well-known/oauth-protected-resource").json()["authorization_servers"] == [
            "https://login.microsoftonline.com/organizations/v2.0"]
        for path in ("/", "/docs", "/llms.txt", "/mcp/server-card"):
            assert client.get(path).status_code == 200, path
        head = {"Authorization": f"Bearer {tok(priv, tid=OTHER)}", "Accept": ACCEPT}
        assert client.post("/mcp", json=INIT, headers=head).status_code == 200     # any consenting tenant, as before


# ------------------------------------------------------------------ the operations tool --------------------------------

def test_operations_tool_accepts_an_app_for_one_organisation_only_in_single_mode():
    import importlib.util
    spec = importlib.util.spec_from_file_location("azure_containerapp", ROOT / "deploy" / "azure_containerapp.py")
    d = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(d)

    class Az:
        def run(self, *args, **kw):
            if args[:2] == ("ad", "app") and args[2] == "show":
                return {"signInAudience": "AzureADMyOrg", "api": {"requestedAccessTokenVersion": 2}, "identifierUris": []}
            raise AssertionError(args)

    base = {"client_id": CID, "domain": "mcp.example.com", "tenant_id": OWN}
    with pytest.raises(d.DeploymentError, match="flera Entra-klientorganisationer"):
        d.check_entra(Az(), base)
    with pytest.raises(d.DeploymentError, match="program-ID-URI"):              # past the audience check
        d.check_entra(Az(), {**base, "tenant_mode": "single"})
    assert d.self_host_env(base) == {}
    assert d.self_host_env({**base, "tenant_mode": "single", "self_hosted": True}) == {
        "KRUSGRAPH_TENANT_MODE": "single", "KRUSGRAPH_TENANT_ID": OWN, "KRUSGRAPH_SELF_HOSTED": "1"}
