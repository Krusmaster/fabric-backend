"""Round SELFHOST1 (27 December 2026): the same image in a customer's own Azure tenant. Two operator switches, off by default.

KRUSGRAPH_TENANT_MODE=single with KRUSGRAPH_TENANT_ID=<the customer's tenant id> (single-tenant mode):
  - the protected resource metadata names the customer's own tenant as the authorization server,
    https://login.microsoftonline.com/<tenant>/v2.0, instead of /organizations: an Entra app registered for one
    organisation (signInAudience AzureADMyOrg) signs in through its own tenant's endpoints;
  - a token from any other tenant is refused (entra.TenantNotAllowed), after the signature, audience and issuer checks of
    entra.Validator, for /mcp, /mcp/read, /mcp/connect, /app and the workload's /workload/v1;
  - the admin consent link and the sign-in of /mcp/connect and /app use the same tenant;
  - ENTRA_ALLOWED_TENANTS and KRUSGRAPH_WORKLOAD_ALLOWED_TENANTS may be empty or name that tenant only.

KRUSGRAPH_SELF_HOSTED=1 (self-hosted mode): the server answers only what a self-hosted MCP server and the Fabric editor's
engine need, and answers every other path with a plain 404:
  /mcp, /mcp/read, /healthz, /health, /.well-known/oauth-protected-resource (and its /mcp and /mcp/read forms),
  /workload/v1/*, and, while client registration is on, /mcp/connect, its metadata and /oauth/*.
  The website (home page, docs, blog, /check, /signup, /app, /admin, /metrics, sitemap, llms.txt), Microsoft Marketplace,
  the trial, the signup form, e-mail, the founder's webhook and the demo capacity are not served or are refused at start.
  The server then calls only Microsoft's endpoints (Entra, Fabric, OneLake, Power BI, SQL, and, when the operator set
  them, Key Vault and Table Storage in the customer's own subscription) and nothing at Krusgraph.

Start check (check()): with either switch on, the server logs one line naming the modes, and refuses to start when the
configuration contradicts itself (single without a tenant id, a tenant id without single, a second tenant in an allow
list, Marketplace, the trial or the signup in single-tenant mode, a Krusgraph-only service in self-hosted mode).
SELFHOST5: in either mode it also refuses to start while a setting of the Entra sign-in is missing or blank
(missing_sign_in()), and names it. Without that sign-in the server would answer with its own service principal
(FABRIC_TENANT_ID, FABRIC_CLIENT_ID, FABRIC_CLIENT_SECRET) instead of the caller's rights. There is no setting that
allows it: `fabric-backend-server --stdio` and a server with both modes off use the service principal as before.

With both switches unset nothing here runs: every answer, the tool listing, the metadata and the routes are byte for byte
as before (tests/test_selfhost1_self_hosting.py).
"""
from __future__ import annotations

import json
import os
import re
import sys

TENANT_MODE = "KRUSGRAPH_TENANT_MODE"
TENANT_ID = "KRUSGRAPH_TENANT_ID"
SELF_HOSTED = "KRUSGRAPH_SELF_HOSTED"
AUTHORITY = "https://login.microsoftonline.com"
_ON = {"1", "true", "yes", "on"}
_GUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")

# The paths a self-hosted server answers; everything else is a plain 404 (served()).
SERVED_PATHS = frozenset({"/mcp", "/mcp/read", "/healthz", "/health", "/.well-known/oauth-protected-resource",
                          "/.well-known/oauth-protected-resource/mcp", "/.well-known/oauth-protected-resource/mcp/read"})
SERVED_PREFIXES = ("/workload/v1/",)
REGISTRATION_PATHS = frozenset({"/mcp/connect", "/.well-known/oauth-protected-resource/mcp/connect",
                                "/.well-known/oauth-authorization-server/oauth", "/oauth/.well-known/oauth-authorization-server"})
REGISTRATION_PREFIXES = ("/oauth/",)

# Switches of services that belong to Krusgraph's own hosted site. Self-hosted, a set one stops the start: (variable, why).
KRUSGRAPH_ONLY = (
    ("KRUSGRAPH_MARKETPLACE", "Microsoft Marketplace is Krusgraph's own offer"),
    ("KRUSGRAPH_TRIAL", "the trial is Krusgraph's own"),
    ("KRUSGRAPH_SIGNUP", "the signup form is part of Krusgraph's website"),
    ("KRUSGRAPH_MAIL", "the onboarding e-mails are Krusgraph's own"),
    ("KRUSGRAPH_ENTITLEMENTS", "the paid-plan check is Krusgraph's own"),
    ("KRUSGRAPH_INVOICES", "invoiced organisations are Krusgraph's own"),
    ("KRUSGRAPH_APP_TRIAL_NO_MARKETPLACE", "the trial is Krusgraph's own"),
    ("KRUSGRAPH_SIGNUP_AUTO_ALLOW", "the signup is part of Krusgraph's website"),
    ("KRUSGRAPH_RENEWAL_WATCH", "Microsoft Marketplace is Krusgraph's own offer"),
)
KRUSGRAPH_ONLY_VALUES = (
    ("KRUSGRAPH_FOUNDER_WEBHOOK_URL", "it posts to Krusgraph's own Teams or Power Automate address"),
    ("KRUSGRAPH_MAIL_CONNECTION_STRING", "the onboarding e-mails are Krusgraph's own"),
    ("KRUSGRAPH_MAIL_ENDPOINT", "the onboarding e-mails are Krusgraph's own"),
    ("KRUSGRAPH_DEMO_CAPACITY_ID", "the demo capacity is Krusgraph's own"),
    ("KRUSGRAPH_APP_TENANTS", "/app is part of Krusgraph's website and is not served"),
)
# Single-tenant: switches whose whole point is other organisations.
OTHER_TENANTS_ONLY = (
    ("KRUSGRAPH_MARKETPLACE", "Marketplace buyers are other organisations"),
    ("KRUSGRAPH_TRIAL", "a trial is for other organisations"),
    ("KRUSGRAPH_SIGNUP", "a signup is for other organisations"),
)


def _env(environ=None):
    return os.environ if environ is None else environ


def _get(name: str, environ=None) -> str:
    return str(_env(environ).get(name, "") or "").strip()


def _flag(name: str, environ=None) -> bool:
    return _get(name, environ).lower() in _ON


def single_tenant(environ=None) -> bool:
    return _get(TENANT_MODE, environ).lower() == "single"


def tenant_id(environ=None) -> str:
    """The configured tenant id in lower case, only in single-tenant mode with a valid GUID; else ""."""
    tid = _get(TENANT_ID, environ).lower()
    return tid if single_tenant(environ) and _GUID.match(tid) else ""


def self_hosted(environ=None) -> bool:
    return _flag(SELF_HOSTED, environ)


def any_on(environ=None) -> bool:
    """Whether any SELFHOST1 setting is present at all (a stray KRUSGRAPH_TENANT_ID counts, so check() can refuse it)."""
    return bool(_get(TENANT_MODE, environ) or _get(TENANT_ID, environ) or self_hosted(environ))


def authority_tenant(environ=None) -> str:
    """The path segment for Entra's authorize and token endpoints: the tenant id in single-tenant mode, else organizations."""
    return tenant_id(environ) or "organizations"


# ------------------------------------------------------------------ the start check -----------------------------------

def missing_sign_in(environ=None) -> list[str]:
    """SELFHOST5: in single-tenant or self-hosted mode, the names (never the values) of the Entra sign-in settings that
    are unset or blank; [] when they are all there, and with both modes off. The same settings entra.EntraConfig needs."""
    if not (single_tenant(environ) or self_hosted(environ)):
        return []
    out = [name for name in ("MCP_PUBLIC_URL", "ENTRA_CLIENT_ID") if not _get(name, environ)]
    if not (_get("ENTRA_CLIENT_SECRET", environ) or _get("ENTRA_CLIENT_SECRET_KEYVAULT_URI", environ)):
        out.append("ENTRA_CLIENT_SECRET (or ENTRA_CLIENT_SECRET_KEYVAULT_URI)")
    return out


def _sign_in_problem(environ=None) -> str:
    missing = missing_sign_in(environ)
    if not missing:
        return ""
    on = [text for text, is_on in ((f"{TENANT_MODE}=single", single_tenant(environ)),
                                   (f"{SELF_HOSTED}=1", self_hosted(environ))) if is_on]
    return (f"{' with '.join(on)} needs Entra sign-in, so that each call runs with the caller's own rights; "
            f"missing or empty: {', '.join(missing)}")


def read_sign_in(from_env):
    """entra.EntraConfig.from_env(), called when the server module loads, before check(). It already refuses a partly
    filled configuration; in the two modes that refusal names the settings that are missing. Everything else is its own
    answer or its own error, unchanged: with no setting at all it answers None, and check() then stops the HTTP server."""
    try:
        return from_env()
    except ValueError:
        problem = _sign_in_problem()
        if not problem:
            raise
    raise ValueError("self-hosting configuration: " + problem)


def _tenants(raw: str) -> set[str]:
    return {t.strip().lower() for t in (raw or "").split(",") if t.strip()}


def problems(environ=None) -> list[str]:
    """Every contradiction in the configuration, in plain words; [] when it is consistent (or both switches are unset)."""
    out: list[str] = []
    mode = _get(TENANT_MODE, environ).lower()
    raw_tid = _get(TENANT_ID, environ).lower()
    if mode not in ("", "single", "multi"):
        out.append(f"{TENANT_MODE} must be single or multi (or unset), not {mode!r}")
    if mode == "single":
        if not raw_tid:
            out.append(f"{TENANT_MODE}=single needs {TENANT_ID}, the customer's own tenant id")
        elif not _GUID.match(raw_tid):
            out.append(f"{TENANT_ID} must be a tenant id (a GUID)")
        for name in ("ENTRA_ALLOWED_TENANTS", "KRUSGRAPH_WORKLOAD_ALLOWED_TENANTS"):
            extra = _tenants(_get(name, environ)) - {raw_tid}
            if extra:
                out.append(f"{name} names a tenant other than {TENANT_ID} in single-tenant mode")
        for name, why in OTHER_TENANTS_ONLY:
            if _flag(name, environ):
                out.append(f"{name} is on in single-tenant mode: {why}")
    elif raw_tid:
        out.append(f"{TENANT_ID} is set but {TENANT_MODE} is not single")
    if sign_in := _sign_in_problem(environ):              # SELFHOST5: never the service principal in these two modes
        out.append(sign_in)
    if self_hosted(environ):
        for name, why in KRUSGRAPH_ONLY:
            if _flag(name, environ) and not any(name in p for p in out):
                out.append(f"{name} is on in self-hosted mode: {why}")
        for name, why in KRUSGRAPH_ONLY_VALUES:
            if _get(name, environ):
                out.append(f"{name} is set in self-hosted mode: {why}")
        if _get("KRUSGRAPH_TENANT_ACCESS", environ).lower() == "table":
            out.append("KRUSGRAPH_TENANT_ACCESS=table is set in self-hosted mode: the trial and subscription rows are Krusgraph's own")
        if _flag("KRUSGRAPH_CLIENT_REGISTRATION", environ) and not _get("KRUSGRAPH_REGISTRATION_CLIENT_DOMAINS", environ):
            out.append("KRUSGRAPH_CLIENT_REGISTRATION is on in self-hosted mode without KRUSGRAPH_REGISTRATION_CLIENT_DOMAINS: "
                       "the server would fetch a client's metadata from any https host")
    return out


def modes(environ=None) -> dict:
    """What the start line says: the two modes and the tenant (never a secret)."""
    return {"tenant_mode": "single" if single_tenant(environ) else "multi", "tenant_id": tenant_id(environ) or None,
            "self_hosted": self_hosted(environ)}


def check(environ=None, out=None) -> dict | None:
    """At start (server.build_app): None with both switches unset, and nothing is logged. Otherwise one JSON line on
    stdout naming the modes, and ValueError, which stops the start, when the configuration contradicts itself."""
    if not any_on(environ):
        return None
    found = problems(environ)
    line = {"krusgraph": "server", "event": "modes", **modes(environ), "ok": not found}
    if found:
        line["problems"] = found
    (out or sys.stdout).write(json.dumps(line, separators=(",", ":")) + "\n")
    (out or sys.stdout).flush()
    if found:
        raise ValueError("self-hosting configuration: " + "; ".join(found))
    return line


# ------------------------------------------------------------------ single-tenant sign-in -----------------------------

def entra_config(cfg):
    """In single-tenant mode, the MCP app's allowed tenants become the one tenant; otherwise cfg unchanged (same object)."""
    tid = tenant_id()
    if cfg is not None and tid:
        cfg.allowed_tenants = {tid}
    return cfg


def metadata(meta: dict, environ=None) -> dict:
    """The protected resource metadata (entra.protected_resource_metadata): in single-tenant mode its authorization server
    is the tenant's own; otherwise the same dict, unchanged."""
    tid = tenant_id(environ)
    if not tid:
        return meta
    return {**meta, "authorization_servers": [f"{AUTHORITY}/{tid}/v2.0"]}


class SingleTenantValidator:
    """entra.Validator, then: the token's tenant must be the configured one. Anything else it has is the inner's."""

    def __init__(self, inner, tenant: str) -> None:
        self._inner = inner
        self.tenant = tenant

    def validate(self, token: str) -> dict:
        from .entra import TenantNotAllowed
        claims = self._inner.validate(token)
        tid = str(claims.get("tid", "")).lower()
        if tid != self.tenant:
            raise TenantNotAllowed(tid, "single_tenant")
        return claims

    def __getattr__(self, name):
        return getattr(self._inner, name)


def validator(inner):
    """The validator to use: wrapped in single-tenant mode, else the inner one itself."""
    tid = tenant_id()
    return SingleTenantValidator(inner, tid) if tid else inner


# ------------------------------------------------------------------ self-hosted routes ---------------------------------

def served(path: str, registration: bool = False) -> bool:
    p = path if path == "/" else path.rstrip("/")
    if p in SERVED_PATHS or any(path.startswith(x) for x in SERVED_PREFIXES):
        return True
    return registration and (p in REGISTRATION_PATHS or any(path.startswith(x) for x in REGISTRATION_PREFIXES))


def wrap(app, registration: bool = False):
    """Self-hosted mode: an ASGI layer that passes only the served paths to `app` and answers the rest with a plain 404
    (no page of Krusgraph's website). Off: `app` itself."""
    if not self_hosted():
        return app

    async def only_served(scope, receive, send):
        if scope.get("type") == "http" and not served(scope.get("path", ""), registration):
            from starlette.responses import PlainTextResponse
            return await PlainTextResponse("not found", status_code=404)(scope, receive, send)
        return await app(scope, receive, send)
    return only_served
