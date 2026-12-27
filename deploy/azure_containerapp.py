#!/usr/bin/env python3
"""Deploy the existing Entra app from Cloud Shell. Uses Python's standard library.

Hosting incurs charges. --plan is offline; --check reads Azure without mutations.
--update builds a new image from this checkout and points the existing container app at it; it touches no Entra
settings, secrets, domains or certificates and never asks for the client secret.
No Entra registration, permission, DNS or billing-account changes are made here.

deploy/krusgraph.json (see krusgraph.example.json): tenant_id, subscription_id, client_id, domain, location,
resource_group, environment, app, registry, identity, product_name, contact_email, include_www and the optional
company_orgnr, company_address, company_vat (the footer and the privacy page; unset, the registry details in fabric_backend/legal.py apply), key_vault (the name of
a Key Vault for the client secret, read only by --key-vault; leave "" to keep the secret in the container app) and
log_retention_days (0 while console logs go nowhere; the number of days once they go to Log Analytics, which also
turns off the access line with IP addresses; docs/OPERATIONS.md) and log_analytics_workspace (optional: the name of a
Log Analytics workspace; "" or missing leaves the logs where they are).

With log_analytics_workspace set, the full run, --update and --log-analytics keep the console logs (the usage, page-view
and /check lines) in that workspace, in the same resource group and region: the workspace is created when it is
missing (tagged like everything else), its retention set to log_retention_days (30 to 730; it must be set too, so
/privacy says the logs are kept before any are), and the Container Apps environment is pointed at it with
`az containerapp env update --logs-destination log-analytics --logs-workspace-id ... --logs-workspace-key ...`.
Rerunnable. Nothing here ever sets the destination back to none: without the key, a run leaves the environment as it is.

--key-vault moves the client secret into Azure Key Vault: it creates the vault (RBAC, tagged like everything else) if
it does not exist, asks for the secret's value once (hidden), stores it there, gives the container app's identity
"Key Vault Secrets User" on that vault, and points the app at it (ENTRA_CLIENT_SECRET_KEYVAULT_URI, AZURE_CLIENT_ID).
The old secret stays in the container app until you remove it yourself after checking; docs/OPERATIONS.md has the
two commands. Nothing is deleted.

--client-redirects prints the az commands that add Claude Code's, VS Code's and Cursor's redirect addresses to the app as
a public client, and how to try each client (docs/OPERATIONS.md, section 5). It runs nothing and calls nothing.

--client-registration prints the commands that switch on client registration for VS Code, Cursor, Glama and other MCP
clients (fabric_backend/registration.py): the one web redirect address the server's /oauth needs on the Entra app, a
storage account with one table, the server's key, the environment variables, and how to check and to switch it off. It
runs nothing and calls nothing (docs/OPERATIONS.md, section 6).

--from-azure builds that configuration from the container app that already runs, for a Cloud Shell without storage
where deploy/krusgraph.json is missing: the tenant and subscription from `az account show`, the app whose name contains
"krusgraph" (or --app / --resource-group), and the rest from the app's plain environment variables, scale, registry,
environment, identity, custom domains and resource group. It shows the result and writes deploy/krusgraph.json only
when the file is missing (--overwrite-config replaces one). No secret is read, written or shown. With --update the
image and its build tag are all that change: not min_replicas, not another environment variable. When the app is not
in the selected subscription, the others are searched and the run stops with the `az account set` command to use.

--update --workload-host (n168) also sets KRUSGRAPH_WORKLOAD_HOST (default workload.<domain>), prints the CNAME and
asuid TXT records to add at Namecheap, and once the CNAME resolves to the app adds that host name with a managed
certificate (`az containerapp hostname add` and `bind --validation-method CNAME`). The workload keys of
deploy/krusgraph.json (workload_client_id, workload_app_id_uri, workload_allowed_tenants, workload_host) become the
KRUSGRAPH_WORKLOAD_* variables, and those set by hand on the app are kept, like the operator switches.
--update --dry-run reads the app and prints those variables and records; nothing is built, changed or bound.

--doctor reads the running service and prints a table (docs/OPERATIONS.md, section 8): /healthz and its build against
this checkout, the certificate the domain serves and when it expires, when the Entra app's client secrets expire
(`az ad app credential list`: dates only), whether the environment's console logs go to Log Analytics, whether a cost
budget exists on the resource group, and the replicas. DP1: with KRUSGRAPH_MARKETPLACE on in the app, also one
"Marketplace" row (the switches, the two apps' ids, where each secret is held, the table, the offer URL; by name only)
and when the fulfilment and sign-in apps' client secrets expire. Reads only; nothing is changed, no secret is read.

--budget creates (or updates) one cost budget on the resource group, budget-<app>, with e-mail to budget_email when the
month's cost reaches 80 and 100 per cent of budget_amount (in the subscription's currency). Both keys are new in
deploy/krusgraph.json; with either empty nothing is created. `az consumption budget create` takes no notifications, so
the budget is sent with `az rest` to the same API (Microsoft.Consumption/budgets, 2023-05-01).

--backup exports the registration table's consent records (docs/CLIENT-REGISTRATION.md) with
`az storage entity query --auth-mode login` to a git-ignored JSON file (--out, default
deploy/registration-backup-<date>.json), without tokens, keys or anything about a person; the restore is in
docs/OPERATIONS.md, section 8.
"""
from __future__ import annotations

import argparse
import getpass
import hashlib
import json
import os
import re
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen
import uuid

ROOT = Path(__file__).resolve().parents[1]
OWNER_TAG = {"managed-by": "krusgraph-deploy"}
REQUIRED_SCOPES = {
    "00000003-0000-0000-c000-000000000000": {"User.Read"},
    "00000009-0000-0000-c000-000000000000": {
        "Workspace.Read.All", "Item.Read.All", "GraphQLApi.ReadWrite.All", "GraphQLApi.Execute.All",
        "Notebook.ReadWrite.All", "DataPipeline.ReadWrite.All", "Item.ReadWrite.All"},
    "022907d3-0f1b-48f7-badc-1ba6abab6d66": {"user_impersonation"},
}
# n220: opt-in permissions, demanded only when their switch is on in deploy/krusgraph.json. pipeline_execute: run and
# schedule the pipeline create_pipeline makes, from the chat (fabric_backend/pipeline_jobs.py cites the scopes:
# DataPipeline.Execute.All runs pipelines and nothing else; a schedule also needs DataPipeline.ReadWrite.All, above).
OPTIONAL_SCOPES = {"pipeline_execute": {"00000009-0000-0000-c000-000000000000": {"DataPipeline.Execute.All"}}}


def required_scopes(config) -> dict:
    """REQUIRED_SCOPES plus the opt-in permissions whose switch is on."""
    out = {resource: set(scopes) for resource, scopes in REQUIRED_SCOPES.items()}
    for key, extra in OPTIONAL_SCOPES.items():
        if config.get(key) is True:
            for resource, scopes in extra.items():
                out.setdefault(resource, set()).update(scopes)
    return out


class DeploymentError(Exception):
    pass


class Azure:
    def __init__(self, config):
        self.config = config
        self.secret = ""

    def run(self, *args, missing_ok=False, raw=False, subscription=None):
        command = ["az", *args, "--only-show-errors", "--output", "none" if raw else "json"]
        if args[0] not in {"ad", "account", "extension"}:
            command += ["--subscription", subscription or self.config["subscription_id"]]
        result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if result.returncode:
            detail = (result.stderr or result.stdout).strip()
            if self.secret:
                detail = detail.replace(self.secret, "[hemlighet dold]")
            if missing_ok and any(code in detail for code in (
                    "ResourceNotFound", "ResourceGroupNotFound", "could not be found", "was not found", "not found within")):
                return None
            raise DeploymentError(detail[-8000:] or f"Azure-kommandot {args[0]} misslyckades.")
        if raw or not result.stdout.strip():
            return None
        try:
            return json.loads(result.stdout)
        except ValueError as exc:
            raise DeploymentError(f"Oväntat svar från Azure ({args[0]}).") from exc

    def check_context(self):
        account = self.run("account", "show")
        if account.get("tenantId", "").lower() != self.config["tenant_id"].lower():
            where = "katalogen med tenant_id i deploy/krusgraph.json" if self.config.get("self_hosted") is True else "Krusgraphs katalog"
            raise DeploymentError(f"Fel Entra-katalog är vald. Byt till {where} i Azure och öppna Cloud Shell där.")   # SELFHOST1
        if account.get("id", "").lower() != self.config["subscription_id"].lower():
            raise DeploymentError("Fel prenumeration är vald. Kör: az account set --subscription " + self.config["subscription_id"])
        if account.get("state") != "Enabled":
            raise DeploymentError("Azure-prenumerationen är inte aktiv.")


def check_entra(az, config):
    """Read the registration and grants before creating billable resources."""
    app = az.run("ad", "app", "show", "--id", config["client_id"])
    api = app.get("api") or {}
    if config.get("tenant_mode") == "single":       # SELFHOST1: the customer's own app, for one organisation
        if app.get("signInAudience") != "AzureADMyOrg" or api.get("requestedAccessTokenVersion") != 2:
            raise DeploymentError("Appen behöver en enda organisation (AzureADMyOrg) och tokenversion 2.")
    elif app.get("signInAudience") != "AzureADMultipleOrgs" or api.get("requestedAccessTokenVersion") != 2:
        raise DeploymentError("Appen behöver flera Entra-klientorganisationer och tokenversion 2.")
    if f"https://{config['domain']}/mcp" not in app.get("identifierUris", []):
        raise DeploymentError("Appens program-ID-URI stämmer inte med MCP-adressen.")
    if not any(s.get("value") == "user_impersonation" and s.get("isEnabled")
               for s in api.get("oauth2PermissionScopes", [])):
        raise DeploymentError("Appens user_impersonation-omfång behöver vara aktiverat.")
    grants = az.run("ad", "app", "permission", "list-grants", "--id", config["client_id"])
    requested = {r["resourceAppId"]: r["resourceAccess"] for r in app.get("requiredResourceAccess", [])}
    for resource, scopes in required_scopes(config).items():
        sp = az.run("ad", "sp", "show", "--id", resource)
        if not sp.get("accountEnabled"):
            raise DeploymentError(f"Tjänsteappen {sp.get('displayName', resource)} är inaktiverad.")
        scope_ids = {s["value"]: s["id"] for s in sp.get("oauth2PermissionScopes", []) if s.get("isEnabled")}
        configured_ids = {s["id"] for s in requested.get(resource, []) if s.get("type") == "Scope"}
        if not all(scope_ids.get(scope) in configured_ids for scope in scopes):
            raise DeploymentError(f"Behörigheter saknas under {sp['displayName']} i appregistreringen.")
        granted = set()
        for grant in grants:
            if grant.get("resourceId") == sp["id"] and grant.get("consentType") == "AllPrincipals":
                granted.update(grant.get("scope", "").split())
        if not scopes <= granted:
            raise DeploymentError(f"Administratörsmedgivande saknas för {sp['displayName']}: {', '.join(sorted(scopes - granted))}")
    extra = " och DataPipeline.Execute.All (pipeline_execute)" if config.get("pipeline_execute") is True else ""
    print(f"Katalog, prenumeration och de nio API-behörigheterna{extra} är kontrollerade.", flush=True)


def clean_name(value, flag):
    """DP1: --app and --resource-group as Azure names them. Surrounding spaces and line breaks (a value pasted into a
    GitHub variable or a terminal with a trailing newline) are removed; one inside the name stops the run, without
    printing the value. Before DP1 `az containerapp show` accepted "krusgraph\\r\\n" while --from-azure compared names
    exactly and stopped with "Hittade inte container-appen krusgraph"; both now get the same cleaned name."""
    if value is None:
        return None
    text = value.strip()
    if not text:
        raise DeploymentError(f"{flag} är tomt.")
    if any(ch.isspace() or not ch.isprintable() for ch in text):
        raise DeploymentError(f"{flag} innehåller mellanslag, tabb eller radbrytning inuti namnet. Ange namnet utan mellanrum.")
    return text


def assert_owned(resource, name):
    if resource and (resource.get("tags") or {}).get("managed-by") != OWNER_TAG["managed-by"]:
        raise DeploymentError(f"{name} finns redan men tillhör inte denna driftsättning. Avbryter utan att ändra resursen.")


EDITOR_BUILD_FILES = ("package.json", "package-lock.json", "tsconfig.json", "webpack.config.js")


def source_tag(root=ROOT):
    files = [root / name for name in ("Dockerfile", ".dockerignore", "pyproject.toml", "README.md", "deploy/constraints.txt")]
    files += sorted(p for p in (root / "fabric_backend").rglob("*")
                    if p.is_file() and p.suffix != ".pyc" and "__pycache__" not in p.parts)   # css, js, fonts too
    editor = root / "workload" / "Workload"                 # n168: the hosted editor the Dockerfile builds
    files += [editor / name for name in EDITOR_BUILD_FILES if (editor / name).is_file()]
    files += sorted(p for p in (editor / "app").rglob("*") if p.is_file() and not p.name.endswith(".test.ts"))
    digest = hashlib.sha256()
    for path in files:
        digest.update(path.relative_to(root).as_posix().encode() + b"\0" + path.read_bytes())
    return "src-" + digest.hexdigest()[:16]


KEY_VAULT_SECRET = "entra-client-secret"


def key_vault_uri(config):
    """The versionless secret URI the server reads (fabric_backend/keyvault.py), or "" without a key_vault."""
    name = (config.get("key_vault") or "").strip()
    return f"https://{name}.vault.azure.net/secrets/{KEY_VAULT_SECRET}" if name else ""


KEY_VAULT_ENV = ("ENTRA_CLIENT_SECRET_KEYVAULT_URI", "AZURE_CLIENT_ID")
# Client registration (--client-registration) is switched on by hand in the app; a full run keeps these plain settings.
# KRUSGRAPH_REGISTRATION_KEY as a container app secret is not kept (the manifest replaces the secrets): the layer then
# stays off, says so on stderr, and Claude's sign-in is unaffected.
REGISTRATION_ENV = ("KRUSGRAPH_CLIENT_REGISTRATION", "KRUSGRAPH_CLIENT_REGISTRATION_DCR", "KRUSGRAPH_REGISTRATION_STORE",
                    "KRUSGRAPH_REGISTRATION_KEY_KEYVAULT_URI", "KRUSGRAPH_REGISTRATION_CLIENT_DOMAINS",
                    "KRUSGRAPH_REGISTRATION_RATE_IP", "KRUSGRAPH_REGISTRATION_RATE_CLIENT", "KRUSGRAPH_REGISTRATION_RATE_REGISTER")
# Operator switches (n159): a key in deploy/krusgraph.json → the variable set to "1" when the key is true. A switch set by
# hand on the app whose key is missing from the config is carried over by the full run (the manifest replaces the whole
# list) and kept by --update, with one line asking the operator to add the key; an explicit false leaves it out.
OPERATOR_FLAGS = {"mcp_apps": "KRUSGRAPH_MCP_APPS", "read_only": "KRUSGRAPH_READ_ONLY", "no_row_values": "KRUSGRAPH_NO_ROW_VALUES",
                  "pipeline_execute": "KRUSGRAPH_PIPELINE_EXECUTE",     # n220: the app holds DataPipeline.Execute.All
                  "match_records": "KRUSGRAPH_MATCH_RECORDS"}           # MR1: registers match_records (fabric_backend/record_match.py)
# MR1: switches that "false" in deploy/krusgraph.json switches off on --update (KEY=0), like the Marketplace switches, so
# the rollback is one edit and one --update. The other operator switches keep n159's rule: false only leaves them out.
OFF_WHEN_FALSE = ("match_records",)
# W3: operator settings that hold a value rather than a switch. KRUSGRAPH_CATALOG_WRITE_WORKSPACES is the comma-separated
# list of workspace ids where "Publish to OneLake catalog" may write (fabric_backend/catalog_publish/writes.py); it is set
# by hand on the app, so a full run carries it over like a hand-set switch (the manifest replaces the whole list) and
# --update keeps it. A key in deploy/krusgraph.json sets it; an empty value there leaves it out of a full run.
# AP1: KRUSGRAPH_APP_TENANTS, the comma-separated tenant ids that may open the guided chat at /app (guided_app.py), is
# set by hand on the app the same way and carried the same way; empty or missing, /app answers 404 for everyone.
# CA1: the demo capacity on demand (fabric_backend/demo_capacity.py, docs/DEMO-CAPACITY-ON-DEMAND.md): the capacity's ARM
# id, its demo workspaces and the idle, wait and keep-awake settings, set by hand on the app and carried the same way.
# AUTO4: and the optional KRUSGRAPH_DEMO_CAPACITY_FABRIC_ID (AUTO3), the same capacity's Fabric id, carried the same way.
OPERATOR_VALUES = {"catalog_write_workspaces": "KRUSGRAPH_CATALOG_WRITE_WORKSPACES", "app_tenants": "KRUSGRAPH_APP_TENANTS",
                   "demo_capacity_id": "KRUSGRAPH_DEMO_CAPACITY_ID",
                   "demo_capacity_workspaces": "KRUSGRAPH_DEMO_CAPACITY_WORKSPACES",
                   "demo_capacity_idle_minutes": "KRUSGRAPH_DEMO_CAPACITY_IDLE_MINUTES",
                   "demo_capacity_wait_seconds": "KRUSGRAPH_DEMO_CAPACITY_WAIT_SECONDS",
                   "demo_capacity_keep_awake_until": "KRUSGRAPH_DEMO_CAPACITY_KEEP_AWAKE_UNTIL",
                   "demo_capacity_fabric_id": "KRUSGRAPH_DEMO_CAPACITY_FABRIC_ID"}


def flag_on(variable: str, value) -> bool:
    """As the server reads it: KRUSGRAPH_MCP_APPS only "1" (mcp_apps.py), the other two 1/true/yes/on (switches.py)."""
    value = (value or "").strip().lower()
    return value == "1" if variable == "KRUSGRAPH_MCP_APPS" else value in {"1", "true", "yes", "on"}


def carried_flags(config, old_env: dict) -> dict:
    """The operator switches that are on in the running app and whose key is absent from the config, as {variable: value}.
    Prints one line per switch so the operator can write it into deploy/krusgraph.json."""
    carried = {}
    for key, variable in OPERATOR_FLAGS.items():
        if key not in config and flag_on(variable, old_env.get(variable)):
            carried[variable] = old_env[variable].strip()
            print(f"Behåller {variable}={carried[variable]} som sattes för hand i appen; lägg till \"{key}\": true i deploy/krusgraph.json.",
                  flush=True)
    for key, variable in OPERATOR_VALUES.items():            # W3: a value set by hand (the catalog's write list)
        if key not in config and (old_env.get(variable) or "").strip():
            carried[variable] = old_env[variable].strip()
            # REV: the name only, never the value: the deploy workflow's log is public (tenant ids, capacity id)
            print(f"Behåller {variable} som sattes för hand i appen (värdet skrivs inte ut); lägg till \"{key}\" med samma "
                  "värde i deploy/krusgraph.json.", flush=True)
    return carried


# The Fabric workload (n166, n168): a key in deploy/krusgraph.json → the server variable (entra.WorkloadConfig,
# fabric_backend/workload_host.py). Like the operator switches, a variable set by hand on the app whose key is missing
# from the config is carried over (full run) or kept (--update), with one line asking the operator to add the key.
# The secret is never here: it is the container-app secret workload-secret, referenced by KRUSGRAPH_WORKLOAD_CLIENT_SECRET.
WORKLOAD_ENV = {"workload_client_id": "KRUSGRAPH_WORKLOAD_CLIENT_ID", "workload_app_id_uri": "KRUSGRAPH_WORKLOAD_APP_ID_URI",
                "workload_scope": "KRUSGRAPH_WORKLOAD_SCOPE", "workload_allowed_tenants": "KRUSGRAPH_WORKLOAD_ALLOWED_TENANTS",
                "workload_host": "KRUSGRAPH_WORKLOAD_HOST"}
WORKLOAD_SECRET_ENV, WORKLOAD_SECRET = "KRUSGRAPH_WORKLOAD_CLIENT_SECRET", "workload-secret"


def workload_env(config) -> dict:
    """The workload variables named in the config (non-empty keys only)."""
    return {variable: str(config[key]).strip() for key, variable in WORKLOAD_ENV.items() if str(config.get(key) or "").strip()}


def carried_workload(config, old_env: dict) -> dict:
    """The workload variables set on the running app whose key is absent or empty in the config, as {variable: value}; one line
    each, so the operator can write them into deploy/krusgraph.json."""
    carried = {}
    for key, variable in WORKLOAD_ENV.items():
        if not str(config.get(key) or "").strip() and (old_env.get(variable) or "").strip():     # "" = not set here
            carried[variable] = old_env[variable].strip()
            print(f"Behåller {variable}={carried[variable]} som sattes för hand i appen; lägg till \"{key}\": \"{carried[variable]}\" "
                  "i deploy/krusgraph.json.", flush=True)
    return carried


def has_workload_secret(app: dict) -> bool:
    """Whether the container app holds the secret workload-secret (names only; `az containerapp show` lists no values)."""
    secrets = ((app.get("properties") or {}).get("configuration") or {}).get("secrets") or []
    return any(x.get("name") == WORKLOAD_SECRET for x in secrets)


def workload_secret_commands(config) -> str:
    """The commands that store the workload app's secret in the container app, typed hidden. They change no environment
    variable, so the running server is unaffected; --update then points KRUSGRAPH_WORKLOAD_CLIENT_SECRET at it together
    with the id and the URI (the server refuses to start with only some of the three)."""
    return (f'  read -rsp "Workload-appens hemlighet (VÄRDE, döljs): " WS; echo\n'
            f'  az containerapp secret set -n {config["app"]} -g {config["resource_group"]} --secrets {WORKLOAD_SECRET}="$WS" --output none; unset WS\n')


# n171: Microsoft Marketplace (fabric_backend/marketplace.py, docs/MARKETPLACE-SETUP.md). Two switches, true -> "1" (an
# explicit false leaves them out, and --update sets "0" when the running app has one on), and the fulfilment app's settings. Like the workload, a
# value set by hand on the app whose key is missing from the config is carried over, with one line asking for the key.
# The secret is never here: it is the container-app secret marketplace-secret (KRUSGRAPH_MARKETPLACE_CLIENT_SECRET) or a
# Key Vault reference (marketplace_secret_keyvault_uri), which also survives a full run.
MARKETPLACE_FLAGS = {"marketplace": "KRUSGRAPH_MARKETPLACE", "entitlements": "KRUSGRAPH_ENTITLEMENTS",
                     "trial": "KRUSGRAPH_TRIAL"}      # n213: the 30-day trial per organisation (fabric_backend/billing.py)
MARKETPLACE_ENV = {"marketplace_tenant_id": "KRUSGRAPH_MARKETPLACE_TENANT_ID", "marketplace_client_id": "KRUSGRAPH_MARKETPLACE_CLIENT_ID",
                   "marketplace_offer_url": "KRUSGRAPH_MARKETPLACE_OFFER_URL",
                   "marketplace_secret_keyvault_uri": "KRUSGRAPH_MARKETPLACE_CLIENT_SECRET_KEYVAULT_URI",
                   "entitlements_source": "KRUSGRAPH_ENTITLEMENTS_SOURCE", "entitlements_table": "KRUSGRAPH_ENTITLEMENTS_TABLE",
                   # n204: the landing page's own sign-in app (work and personal Microsoft accounts, through /common).
                   # Empty keeps the site's app on the landing page. The main app (client_id) keeps AzureADMultipleOrgs.
                   "marketplace_signin_client_id": "KRUSGRAPH_MARKETPLACE_SIGNIN_CLIENT_ID",
                   "marketplace_signin_secret_keyvault_uri": "KRUSGRAPH_MARKETPLACE_SIGNIN_CLIENT_SECRET_KEYVAULT_URI",
                   # n213: the trial. The publisher's own tenant (default marketplace_tenant_id) and the pilot tenants are
                   # exempt; the plan caps are {"<plan id>": <users>} as text.
                   "publisher_tenant_id": "KRUSGRAPH_PUBLISHER_TENANT_ID",
                   "trial_exempt_tenants": "KRUSGRAPH_TRIAL_EXEMPT_TENANTS",
                   "plan_user_caps": "KRUSGRAPH_PLAN_USER_CAPS"}
MARKETPLACE_SECRET_ENV, MARKETPLACE_SECRET = "KRUSGRAPH_MARKETPLACE_CLIENT_SECRET", "marketplace-secret"
SIGNIN_SECRET_ENV, SIGNIN_SECRET = "KRUSGRAPH_MARKETPLACE_SIGNIN_CLIENT_SECRET", "marketplace-signin-secret"   # n204


def marketplace_env(config) -> dict:
    """The Marketplace variables the config names: the two switches when true, the settings when non-empty."""
    env = {variable: "1" for key, variable in MARKETPLACE_FLAGS.items() if config.get(key) is True}
    env.update({variable: str(config[key]).strip() for key, variable in MARKETPLACE_ENV.items() if str(config.get(key) or "").strip()})
    return env


def carried_marketplace(config, old_env: dict) -> dict:
    """The Marketplace variables set on the running app whose key is absent (switches) or empty (settings) in the config."""
    carried = {}
    for key, variable in MARKETPLACE_FLAGS.items():
        if not isinstance(config.get(key), bool) and flag_on(variable, old_env.get(variable)):
            carried[variable] = old_env[variable].strip()
            print(f"Behåller {variable}={carried[variable]} som sattes för hand i appen; lägg till \"{key}\": true i deploy/krusgraph.json.",
                  flush=True)
    for key, variable in MARKETPLACE_ENV.items():
        if not str(config.get(key) or "").strip() and (old_env.get(variable) or "").strip():
            carried[variable] = old_env[variable].strip()
            print(f"Behåller {variable}={carried[variable]} som sattes för hand i appen; lägg till \"{key}\": \"{carried[variable]}\" "
                  "i deploy/krusgraph.json.", flush=True)
    return carried


def has_marketplace_secret(app: dict, name: str = MARKETPLACE_SECRET) -> bool:
    secrets = ((app.get("properties") or {}).get("configuration") or {}).get("secrets") or []
    return any(x.get("name") == name for x in secrets)


def signin_secret_commands(config) -> str:
    """n204: the commands that store the landing page's sign-in app secret in the container app, typed hidden."""
    return (f'  read -rsp "Inloggningsappens klienthemlighet (VÄRDE, döljs): " SS; echo\n'
            f'  az containerapp secret set -n {config["app"]} -g {config["resource_group"]} --secrets {SIGNIN_SECRET}="$SS" --output none; unset SS\n')


def marketplace_secret_commands(config) -> str:
    """The commands that store the fulfilment app's client secret in the container app, typed hidden; nothing else changes."""
    return (f'  read -rsp "Marketplace-appens klienthemlighet (VÄRDE, döljs): " MS; echo\n'
            f'  az containerapp secret set -n {config["app"]} -g {config["resource_group"]} --secrets {MARKETPLACE_SECRET}="$MS" --output none; unset MS\n')


def marketplace_checklist(config, env: dict, has_secret: bool, has_signin_secret: bool = False) -> list[str]:
    """What the founder must set for Marketplace, by name only (never a value): each line "ok" or "saknas"."""
    def state(ok: bool) -> str:
        return "ok     " if ok else "saknas "
    vault = bool(env.get("KRUSGRAPH_MARKETPLACE_CLIENT_SECRET_KEYVAULT_URI"))
    return [
        state(flag_on("KRUSGRAPH_ENTITLEMENTS", env.get("KRUSGRAPH_ENTITLEMENTS"))) + "KRUSGRAPH_ENTITLEMENTS=1 (\"entitlements\": true), annars spärras inget",
        state(bool(env.get("KRUSGRAPH_MARKETPLACE_TENANT_ID"))) + "KRUSGRAPH_MARKETPLACE_TENANT_ID (\"marketplace_tenant_id\"): Entra-katalogens id, samma som i Partner Center",
        state(bool(env.get("KRUSGRAPH_MARKETPLACE_CLIENT_ID"))) + "KRUSGRAPH_MARKETPLACE_CLIENT_ID (\"marketplace_client_id\"): fulfilment-appens id, samma som i Partner Center",
        state(vault or has_secret) + "Klienthemligheten: \"marketplace_secret_keyvault_uri\" (Key Vault) eller container-apphemligheten "
        f"{MARKETPLACE_SECRET}",
        state(bool(env.get("KRUSGRAPH_MARKETPLACE_OFFER_URL"))) + "KRUSGRAPH_MARKETPLACE_OFFER_URL (\"marketplace_offer_url\"): erbjudandets sida, uppgraderingslänken",
        state(env.get("KRUSGRAPH_ENTITLEMENTS_SOURCE") == "table" and bool(env.get("KRUSGRAPH_ENTITLEMENTS_TABLE")))
        + "KRUSGRAPH_ENTITLEMENTS_SOURCE=table och KRUSGRAPH_ENTITLEMENTS_TABLE (\"entitlements_source\", \"entitlements_table\")",
        "manuellt Rollen \"Storage Table Data Contributor\" på tabellen för appens identitet (webhooken skriver)",
    ] + signin_checklist(config, env, has_signin_secret)


def signin_checklist(config, env: dict, has_secret: bool) -> list[str]:
    """n204: the landing page's sign-in. With the separate app: its id, its secret, its redirect URI. Without it: the
    site's app's redirect URI, and a line saying personal Microsoft accounts cannot sign in yet."""
    callback = f"https://{config['domain']}/marketplace/callback"
    if not env.get("KRUSGRAPH_MARKETPLACE_SIGNIN_CLIENT_ID"):
        return ["saknas KRUSGRAPH_MARKETPLACE_SIGNIN_CLIENT_ID (\"marketplace_signin_client_id\"): appen \"Krusgraph Marketplace "
                "sign-in\"; utan den kan köpare med personligt Microsoft-konto inte logga in (docs/MARKETPLACE-SETUP.md 2a)",
                f"manuellt Omdirigerings-URI {callback} (Web) på Entra-appen {config['client_id']}"]
    vault = bool(env.get("KRUSGRAPH_MARKETPLACE_SIGNIN_CLIENT_SECRET_KEYVAULT_URI"))
    return ["ok     KRUSGRAPH_MARKETPLACE_SIGNIN_CLIENT_ID (\"marketplace_signin_client_id\"): inloggningsappen, via /common",
            ("ok     " if vault or has_secret else "saknas ") + "Inloggningsappens hemlighet: \"marketplace_signin_secret_keyvault_uri\" "
            f"(Key Vault) eller container-apphemligheten {SIGNIN_SECRET}",
            f"manuellt Omdirigerings-URI {callback} (Web) på inloggningsappen; kontotyper: alla organisationer och personliga "
            "Microsoft-konton"]


# n213: the trial's two secrets are container-app secrets only (never in the config or in code): the salt the user count
# hashes with, and the optional Teams / Power Automate address for the founder's notices.
SALT_ENV, SALT_SECRET = "KRUSGRAPH_USER_HASH_SALT", "user-hash-salt"
FOUNDER_WEBHOOK_ENV, FOUNDER_WEBHOOK_SECRET = "KRUSGRAPH_FOUNDER_WEBHOOK_URL", "founder-webhook"


def trial_secret_commands(config) -> str:
    """The commands that store the salt (generated, never shown) and, optionally, the founder's webhook address."""
    app, rg = config["app"], config["resource_group"]
    return (f'  az containerapp secret set -n {app} -g {rg} --secrets {SALT_SECRET}="$(openssl rand -hex 32)" --output none\n'
            f'  read -rsp "Teams/Power Automate-adressen för grundarens notiser (VÄRDE, döljs; valfri): " FW; echo\n'
            f'  az containerapp secret set -n {app} -g {rg} --secrets {FOUNDER_WEBHOOK_SECRET}="$FW" --output none; unset FW\n')


def trial_checklist(config, env: dict, has_salt: bool, has_webhook: bool) -> list[str]:
    """n213: what the trial needs, by name only (never a value): each line "ok", "saknas", "valfri" or "manuellt"."""
    def state(ok: bool, word: str = "saknas ") -> str:
        return "ok     " if ok else word
    publisher = env.get("KRUSGRAPH_PUBLISHER_TENANT_ID") or env.get("KRUSGRAPH_MARKETPLACE_TENANT_ID")
    return [
        state(flag_on("KRUSGRAPH_TRIAL", env.get("KRUSGRAPH_TRIAL"))) + "KRUSGRAPH_TRIAL=1 (\"trial\": true), annars startar ingen provperiod och inget spärras",
        state(flag_on("KRUSGRAPH_MARKETPLACE", env.get("KRUSGRAPH_MARKETPLACE"))) + "KRUSGRAPH_MARKETPLACE=1: utan den kan ingen prenumerera, och alla utom undantagen spärras efter 30 dagar",
        state(env.get("KRUSGRAPH_ENTITLEMENTS_SOURCE") == "table" and bool(env.get("KRUSGRAPH_ENTITLEMENTS_TABLE")))
        + "KRUSGRAPH_ENTITLEMENTS_TABLE: provperioderna ligger i samma tabell som prenumerationerna (PartitionKey trial)",
        state(bool(publisher)) + "KRUSGRAPH_PUBLISHER_TENANT_ID (\"publisher_tenant_id\") eller marketplace_tenant_id: Kruse Consultings egen katalog, undantagen",
        state(bool(env.get("KRUSGRAPH_TRIAL_EXEMPT_TENANTS")), "valfri  ") + "KRUSGRAPH_TRIAL_EXEMPT_TENANTS (\"trial_exempt_tenants\"): pilotkundernas katalog-id, undantagna",
        state(bool(env.get("KRUSGRAPH_PLAN_USER_CAPS")), "valfri  ") + "KRUSGRAPH_PLAN_USER_CAPS (\"plan_user_caps\"): {\"<plan-id>\": <användare>}, för varningen över taket",
        state(has_salt) + f"Container-apphemligheten {SALT_SECRET} ({SALT_ENV}): saltet för användarräkningen; utan den räknas inga användare",
        state(has_webhook, "valfri  ") + f"Container-apphemligheten {FOUNDER_WEBHOOK_SECRET} ({FOUNDER_WEBHOOK_ENV}): Teams/Power Automate för grundarens notiser",
        "manuellt Larmet i Azure Monitor på händelserna trial_started, trial_ends_soon och plan_over_cap (docs/OPERATIONS.md)",
    ]


def print_trial_checklist(config, env: dict, has_salt: bool, has_webhook: bool) -> None:
    print("\nProvperioden (KRUSGRAPH_TRIAL=1) – det här ska vara satt (inga värden visas; docs/BILLING-MODEL.md):", flush=True)
    for line in trial_checklist(config, env, has_salt, has_webhook):
        print("  " + line, flush=True)
    if not has_salt:
        print("  Saltet och (valfritt) adressen läggs in så här:\n" + trial_secret_commands(config), flush=True)


def print_marketplace_checklist(config, env: dict, has_secret: bool, has_signin_secret: bool = False) -> None:
    print("\nMarketplace (KRUSGRAPH_MARKETPLACE=1) – det här ska vara satt (inga värden visas; docs/MARKETPLACE-SETUP.md):", flush=True)
    for line in marketplace_checklist(config, env, has_secret, has_signin_secret):
        print("  " + line, flush=True)


def workload_host_name(config, given) -> str:
    """--workload-host with no value → workload.<domain>; a value must be a subdomain of the domain."""
    host = (given if isinstance(given, str) and given.strip() else f"workload.{config['domain']}").strip().lower().rstrip(".")
    if not host.endswith("." + config["domain"].lower()) or not all(c.isalnum() or c in ".-" for c in host):
        raise DeploymentError(f"--workload-host ska vara en underdomän till {config['domain']}, t.ex. workload.{config['domain']}.")
    return host


def workload_dns_records(config, host: str, app: dict) -> list[dict]:
    """What Namecheap needs before the host can be bound: a CNAME to the app and the asuid TXT that proves ownership."""
    props = app["properties"]
    label = host[: -len(config["domain"]) - 1]
    return [{"type": "CNAME", "host": label, "value": props["configuration"]["ingress"]["fqdn"]},
            {"type": "TXT", "host": "asuid." + label, "value": props["customDomainVerificationId"]}]


def print_workload_dns(config, host: str, records) -> None:
    print(f"\nDNS-poster för {host} (Namecheap → Domain List → {config['domain']} → Advanced DNS → Add new record), "
          "innan värdnamnet kan bindas:", flush=True)
    for r in records:
        print(f"  {r['type']:<5} Host: {r['host']:<20} Value: {r['value']}", flush=True)
    print("  TTL: Automatic. Ta inte bort eller ändra de befintliga posterna (@, www, asuid, asuid.www).", flush=True)


def resolves_to_app(host: str, app: dict, environment: dict) -> bool:
    """Whether the CNAME is in place: the host resolves to the environment's IP. The TXT record is checked by Azure."""
    try:
        addresses = {info[4][0] for info in socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)}
    except OSError:
        return False
    return environment["properties"]["staticIp"] in addresses


def bind_workload_host(az, config, host: str, app: dict) -> bool:
    """Adds the host name to the container app with a managed certificate (validation by CNAME). Returns False, with
    the DNS records printed, when the CNAME does not resolve to the app yet; nothing is changed then."""
    rg = config["resource_group"]
    environment = az.run("containerapp", "env", "show", "-n", config["environment"], "-g", rg)
    records = workload_dns_records(config, host, app)
    print_workload_dns(config, host, records)
    if not resolves_to_app(host, app, environment):
        print(f"\n{host} pekar inte på appen ännu. Lägg in posterna ovan, vänta tills `nslookup {host}` svarar med "
              f"{environment['properties']['staticIp']} och kör samma kommando igen. Värdnamnet lades inte till.", flush=True)
        return False
    existing = {d["name"].lower(): d for d in app["properties"]["configuration"]["ingress"].get("customDomains") or []}
    if host not in existing:
        az.run("containerapp", "hostname", "add", "--hostname", host, "--name", config["app"], "--resource-group", rg, raw=True)
    if existing.get(host, {}).get("bindingType") != "SniEnabled":
        print(f"Verifierar {host} och beställer ett hanterat HTTPS-certifikat (några minuter)…", flush=True)
        az.run("containerapp", "hostname", "bind", "--hostname", host, "--name", config["app"], "--resource-group", rg,
               "--environment", config["environment"], "--validation-method", "CNAME", raw=True)
    print(f"Redigeraren: https://{host} (Fabric laddar den därifrån; /close är inloggningens återvändsadress).", flush=True)
    return True


def self_host_env(config) -> dict:
    """SELFHOST1 (fabric_backend/self_host.py): "tenant_mode": "single" sets KRUSGRAPH_TENANT_MODE and KRUSGRAPH_TENANT_ID
    (the config's tenant_id); "self_hosted": true sets KRUSGRAPH_SELF_HOSTED. Neither key: nothing."""
    env = {"KRUSGRAPH_TENANT_MODE": "single", "KRUSGRAPH_TENANT_ID": config["tenant_id"]} if config.get("tenant_mode") == "single" else {}
    if config.get("self_hosted") is True:
        env["KRUSGRAPH_SELF_HOSTED"] = "1"
    return env


def plain_env(config, build=None):
    """The non-secret environment of the container, from the config. Both the full run and --update set these.
    `build` is the source tag of the image being deployed; the server reports it on /healthz so the check below
    can tell the new revision from the old one. The Key Vault settings are not here: only --key-vault sets them, after
    the secret is stored, and the other runs keep what the app has (a key_vault in the config alone changes nothing)."""
    env = {
        "MCP_PUBLIC_URL": f"https://{config['domain']}/mcp", "ENTRA_CLIENT_ID": config["client_id"],
        "ENTRA_REQUIRED": "true", "PRODUCT_NAME": config["product_name"],
        "CONTACT_EMAIL": config["contact_email"], "COMPANY_ORGNR": (config.get("company_orgnr") or "").strip(),
    }
    # G1: the registered address and VAT number in the footer and on /privacy (legal.py), set only when filled in (an
    # empty address shows a marked placeholder on the site)
    for key, variable in (("company_address", "COMPANY_ADDRESS"), ("company_vat", "COMPANY_VAT")):
        if (config.get(key) or "").strip():
            env[variable] = config[key].strip()
    if build:
        env["KRUSGRAPH_BUILD"] = build
    for key, variable in OPERATOR_FLAGS.items():
        if config.get(key) is True:
            env[variable] = "1"
    for key, variable in OPERATOR_VALUES.items():   # W3: e.g. catalog_write_workspaces, set only when filled in
        if str(config.get(key) or "").strip():
            env[variable] = str(config[key]).strip()
    if config.get("ontology_write"):          # offers create_ontology; only useful once the Entra app holds Item.ReadWrite.All
        env["KRUSGRAPH_ONTOLOGY_WRITE"] = "1"
    env.update(workload_env(config))          # n168: the hosted editor and its engine API (workload_client_id, ...)
    env.update(marketplace_env(config))       # n171: Microsoft Marketplace and the licence check (marketplace, entitlements, ...)
    env.update(self_host_env(config))         # SELFHOST1: a customer's own tenant
    days = int(config.get("log_retention_days") or 0)
    if days:                                  # console logs are kept in Log Analytics: say so on /privacy, keep no IP addresses
        env["KRUSGRAPH_LOG_RETENTION_DAYS"] = str(days)
        env["KRUSGRAPH_ACCESS_LOG"] = "0"
    return env


def connect_log_analytics(az, config):
    """The environment's console logs → the Log Analytics workspace named in log_analytics_workspace. Creates the
    workspace when missing, keeps its retention at log_retention_days, and changes the environment only when it does
    not already send to this workspace. Never switches logs off. Returns the workspace's customerId, or None (no key)."""
    name = (config.get("log_analytics_workspace") or "").strip()
    if not name:
        return None
    days = int(config.get("log_retention_days") or 0)
    if not 30 <= days <= 730:
        raise DeploymentError("Sätt log_retention_days (30–730, förslag 30) i deploy/krusgraph.json tillsammans med "
                              "log_analytics_workspace, så att /privacy säger hur länge loggarna sparas.")
    rg = config["resource_group"]
    tags = [f"{key}={value}" for key, value in OWNER_TAG.items()]
    workspace = az.run("monitor", "log-analytics", "workspace", "show", "--resource-group", rg, "--workspace-name", name, missing_ok=True)
    assert_owned(workspace, name)
    if not workspace:
        print(f"Skapar Log Analytics-arbetsytan {name} ({days} dagar)…", flush=True)
        workspace = az.run("monitor", "log-analytics", "workspace", "create", "--resource-group", rg, "--workspace-name", name,
                           "--location", config["location"], "--retention-time", str(days), "--tags", *tags)
    elif int(workspace.get("retentionInDays") or 0) != days:
        workspace = az.run("monitor", "log-analytics", "workspace", "update", "--resource-group", rg, "--workspace-name", name,
                           "--retention-time", str(days))
    customer_id = workspace["customerId"]
    environment = az.run("containerapp", "env", "show", "--name", config["environment"], "--resource-group", rg)
    logs = ((environment or {}).get("properties") or {}).get("appLogsConfiguration") or {}
    if logs.get("destination") == "log-analytics" and (logs.get("logAnalyticsConfiguration") or {}).get("customerId") == customer_id:
        print(f"Loggarna går redan till {name}.", flush=True)
        return customer_id
    keys = az.run("monitor", "log-analytics", "workspace", "get-shared-keys", "--resource-group", rg, "--workspace-name", name)
    earlier, az.secret = az.secret, keys["primarySharedKey"]      # hidden in any error message
    try:
        print(f"Kopplar servermiljön till {name}…", flush=True)
        az.run("containerapp", "env", "update", "--name", config["environment"], "--resource-group", rg,
               "--logs-destination", "log-analytics", "--logs-workspace-id", customer_id,
               "--logs-workspace-key", az.secret, raw=True)
    finally:
        az.secret = earlier
    return customer_id


def make_manifest(config, env_id, identity_id, login_server, image, secret, existing=None, build=None):
    ingress = {"external": True, "targetPort": 8000, "transport": "http", "allowInsecure": False}
    if existing:
        old_ingress = existing["properties"]["configuration"].get("ingress") or {}
        for name in ("customDomains", "ipSecurityRestrictions", "corsPolicy"):
            if name in old_ingress:
                ingress[name] = old_ingress[name]
    env = [{"name": key, "value": value} for key, value in plain_env(config, build).items()]
    env.append({"name": "ENTRA_CLIENT_SECRET", "secretRef": "entra-secret"})
    if existing:                              # keep the Key Vault and registration settings; the manifest replaces the whole list
        old_env = ((existing.get("properties") or {}).get("template") or {}).get("containers", [{}])[0].get("env") or []
        env += [e for e in old_env if e.get("name") in KEY_VAULT_ENV + REGISTRATION_ENV and e.get("value")]
        plain = {e.get("name"): e.get("value") or "" for e in old_env if not e.get("secretRef")}
        env += [{"name": key, "value": value} for key, value in carried_flags(config, plain).items()]
        env += [{"name": key, "value": value} for key, value in carried_workload(config, plain).items()]
        env += [{"name": key, "value": value} for key, value in carried_marketplace(config, plain).items()]
    names = {e["name"] for e in env}
    values = {e["name"]: e.get("value") or "" for e in env}
    if flag_on("KRUSGRAPH_MARKETPLACE", values.get("KRUSGRAPH_MARKETPLACE")) and not values.get("KRUSGRAPH_MARKETPLACE_CLIENT_SECRET_KEYVAULT_URI"):
        # The manifest keeps entra-secret alone, so marketplace-secret is gone after a full run and the server would not
        # start with the switch on. Switch it off for this revision and say what to run next.
        env = [e if e["name"] != "KRUSGRAPH_MARKETPLACE" else {"name": "KRUSGRAPH_MARKETPLACE", "value": "0"} for e in env]
        print("En full körning tar bort container-appens hemlighet marketplace-secret, så KRUSGRAPH_MARKETPLACE sätts till 0 nu. "
              "Kör därefter dessa och sedan --update (eller använd marketplace_secret_keyvault_uri):\n"
              + marketplace_secret_commands(config), flush=True)
    if values.get("KRUSGRAPH_MARKETPLACE_SIGNIN_CLIENT_ID") and not values.get("KRUSGRAPH_MARKETPLACE_SIGNIN_CLIENT_SECRET_KEYVAULT_URI"):
        # n204: the same for the sign-in app's container-app secret: without it the server would not start, so the
        # landing page keeps the site's app for this revision (work accounts only) until --update.
        env = [e for e in env if e["name"] != "KRUSGRAPH_MARKETPLACE_SIGNIN_CLIENT_ID"]
        print(f"En full körning tar bort container-appens hemlighet {SIGNIN_SECRET}, så landningssidan loggar in med webbplatsens "
              "app (bara arbetskonton) tills du kör dessa och sedan --update (eller använder marketplace_signin_secret_keyvault_uri):\n"
              + signin_secret_commands(config), flush=True)
    if flag_on("KRUSGRAPH_TRIAL", values.get("KRUSGRAPH_TRIAL")):
        # n213: the manifest drops the salt and the founder's webhook too; the trial runs without them (no user count, log
        # events only) until --update attaches them again.
        print(f"En full körning tar bort container-apphemligheterna {SALT_SECRET} och {FOUNDER_WEBHOOK_SECRET}: provperioden "
              "fungerar, men användare räknas inte förrän du kört --update (som kopplar dem igen).", flush=True)
    if names & {"KRUSGRAPH_WORKLOAD_CLIENT_ID", "KRUSGRAPH_WORKLOAD_APP_ID_URI"}:
        # The manifest replaces the secret list with entra-secret alone, so workload-secret is gone after a full run; the
        # server refuses to start with a workload id but no secret. Keep only the host (the editor's files) and say so.
        env = [e for e in env if e["name"] not in set(WORKLOAD_ENV.values()) - {"KRUSGRAPH_WORKLOAD_HOST"}]
        print("En full körning tar bort container-appens hemlighet workload-secret, så workload-variablerna (utom "
              "KRUSGRAPH_WORKLOAD_HOST) sätts inte nu. Kör därefter dessa och sedan --update:\n" + workload_secret_commands(config),
              flush=True)
    return {
        "name": config["app"], "location": config["location"], "tags": OWNER_TAG,
        "identity": {"type": "UserAssigned", "userAssignedIdentities": {identity_id: {}}},
        "properties": {
            "environmentId": env_id, "workloadProfileName": "Consumption",
            "configuration": {"activeRevisionsMode": "Single", "ingress": ingress,
                              "secrets": [{"name": "entra-secret", "value": secret}],
                              "registries": [{"server": login_server, "identity": identity_id}]},
            "template": {
                "revisionSuffix": "r" + uuid.uuid4().hex[:12],
                "containers": [{"name": config["app"], "image": image, "env": env,
                                "resources": {"cpu": 0.25, "memory": "0.5Gi"},
                                "probes": probes()}],
                "scale": {"minReplicas": min_replicas(config), "maxReplicas": 2,
                          "rules": [{"name": "http", "http": {"metadata": {"concurrentRequests": "10"}}}]},
            },
        },
    }


def min_replicas(config) -> int:
    """0 = scale to zero when idle (cheapest; the first request after a quiet spell waits for a cold start).
    1 = always one warm instance, so MCP clients that give up after ~30 s never see a cold start."""
    value = int(config.get("min_replicas", 0))
    if value not in (0, 1, 2):
        raise DeploymentError("min_replicas ska vara 0, 1 eller 2.")
    return value


def probes():
    """Probe /healthz quickly after start so a scaled-from-zero instance takes traffic in seconds, not after 10–20 s."""
    timing = {"Startup": (1, 2, 60), "Readiness": (1, 5, 3), "Liveness": (10, 10, 3)}
    return [{"type": kind, "httpGet": {"path": "/healthz", "port": 8000}, "initialDelaySeconds": delay,
             "periodSeconds": period, "timeoutSeconds": 3, "failureThreshold": failures}
            for kind, (delay, period, failures) in timing.items()]


def apply_manifest(az, config, manifest, exists):
    # JSON is valid YAML. Keep the secret out of history, process arguments and the build context.
    fd, filename = tempfile.mkstemp(prefix="krusgraph-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            json.dump(manifest, out)
        az.run("containerapp", "update" if exists else "create", "--name", config["app"],
               "--resource-group", config["resource_group"], "--yaml", filename, raw=True)
    finally:
        Path(filename).unlink(missing_ok=True)


def http_response(url, method="GET"):
    request = Request(url, data=b"{}" if method == "POST" else None, method=method)
    try:
        response = urlopen(request, timeout=30)
    except HTTPError as exc:
        response = exc
    with response:
        return response.status, response.headers, response.read().decode("utf-8")


def verify_server(base_url, config, build=None):
    """The deployed server answers as the Entra-protected Krusgraph. With `build` (the source tag just deployed),
    the check also waits until /healthz reports that build, so an old revision still answering cannot pass."""
    served = None
    for attempt in range(18):
        try:
            status, _, body = http_response(base_url + "/healthz")
            if status == 200:
                health = json.loads(body)
                if not isinstance(health, dict) or health.get("ok") is not True or health.get("auth") != "entra":
                    raise DeploymentError("Servern svarar men Microsoft-inloggningen är inte aktiverad.")
                served = health.get("build")
                if not build or served == build:
                    break
        except (URLError, TimeoutError, ValueError):
            pass
        if attempt == 17:
            if build and served is not None and served != build:
                raise DeploymentError(f"Servern svarar fortfarande med den gamla bilden ({served or 'utan byggmärke'}, väntade {build}). "
                                      "Kontrollera att den nya revisionen startade i Azure Container Apps.")
            raise DeploymentError("Servern blev inte klar. Kontrollera revisionen i Azure Container Apps och kör om efter rättning.")
        time.sleep(10)
    # Right after an update the old revision can still answer /healthz for a while; wait until the new pages
    # are served instead of failing on the first 404.
    paths = ("/", "/explore", "/start", "/docs", "/privacy", "/demo/plan.json", "/static/site.css",
             "/.well-known/oauth-protected-resource", "/.well-known/oauth-protected-resource/mcp")
    for attempt in range(18):
        failing = None
        for path in paths:
            try:
                status, _, body = http_response(base_url + path)
            except (URLError, TimeoutError):
                status = 0
            if status != 200:
                failing = (path, status)
                break
        if failing is None:
            break
        if attempt == 17:
            raise DeploymentError(f"Kontrollen av {failing[0]} gav HTTP {failing[1]}.")
        time.sleep(10)
    for path in paths:
        status, _, body = http_response(base_url + path)
        if "oauth-protected-resource" in path and json.loads(body).get("resource") != f"https://{config['domain']}/mcp":
            raise DeploymentError("Serverns OAuth-adress stämmer inte med domänen.")
    status, headers, _ = http_response(base_url + "/mcp", "POST")
    if status != 401 or f"https://{config['domain']}/.well-known/oauth-protected-resource" not in headers.get("WWW-Authenticate", ""):
        raise DeploymentError("MCP-kontrollen fick inte det förväntade inloggningskravet.")
    print("Hemsida, dokumentation, sekretessida och MCP-inloggningskrav svarar korrekt.", flush=True)


def dns_records(config, app, environment):
    ip = environment["properties"]["staticIp"]
    props = app["properties"]
    verification = props["customDomainVerificationId"]
    fqdn = props["configuration"]["ingress"]["fqdn"]
    records = [{"type": "A", "host": "@", "value": ip}, {"type": "TXT", "host": "asuid", "value": verification}]
    if config.get("include_www"):
        records += [{"type": "CNAME", "host": "www", "value": fqdn},
                    {"type": "TXT", "host": "asuid.www", "value": verification}]
    return records


def report(az, config, verify=True, first_run=True, build=None):
    app = az.run("containerapp", "show", "-n", config["app"], "-g", config["resource_group"])
    env = az.run("containerapp", "env", "show", "-n", config["environment"], "-g", config["resource_group"])
    url = "https://" + app["properties"]["configuration"]["ingress"]["fqdn"]
    if verify:
        verify_server(url, config, build)
    result = {"preview_url": url, "domain": config["domain"], "dns": dns_records(config, app, env)}
    if build:
        result["build"] = build
    (ROOT / "azure-result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")   # git-ignored
    if first_run:
        print("\nSTART KLART – kopiera följande offentliga värden till chatten:")
        print(json.dumps(result, indent=2))
        print("\nNästa steg: lägg in DNS-posterna i Namecheap. Därefter kör du scriptet med --bind-domain.")
    else:
        served = f" med bygget {build}" if build else ""
        print(f"\nKLART: {url} svarar{served}; domänen {config['domain']} är oförändrad. DNS-värdena finns i azure-result.json.")
        if not build:
            print(build_status(url))
        print(switches_line(app_env(app)), flush=True)        # MR1: which operator switches the running app has on
    return result


def build_status(url):
    """--status: is the live server built from this checkout? One line, from /healthz and the local source tag."""
    try:
        status, _, body = http_response(url + "/healthz")
        live = json.loads(body).get("build") if status == 200 else None
    except (URLError, TimeoutError, ValueError):
        live = None
    local = source_tag()
    if not live:
        return f"Servern rapporterar inget byggmärke (äldre bild). Denna utcheckning är {local}; kör --update för att driftsätta den."
    if live == local:
        return f"Servern kör bygget {live}, samma som denna utcheckning."
    return f"Servern kör bygget {live}; denna utcheckning är {local}. Kör --update för att driftsätta den."


def deploy(az, config):
    check_entra(az, config)
    show_plan(config)
    if not sys.stdin.isatty() and not os.environ.get("ENTRA_CLIENT_SECRET"):
        raise DeploymentError("Kör i en interaktiv Cloud Shell-terminal så att hemligheten kan anges dolt.")
    secret = os.environ.get("ENTRA_CLIENT_SECRET") or getpass.getpass("Klistra in klienthemlighetens VÄRDE och tryck Enter (texten döljs): ")
    if not secret.strip():
        raise DeploymentError("Ingen klienthemlighet angavs.")
    try:
        uuid.UUID(secret)
    except ValueError:
        pass
    else:
        raise DeploymentError("Det ser ut som ett hemlighets-ID. Använd kolumnen Värde från Entra.")
    az.secret = secret
    print("Förbereder Azure Container Apps…", flush=True)
    az.run("extension", "add", "--name", "containerapp", "--upgrade", "--yes", raw=True)
    for provider in ("Microsoft.CloudShell", "Microsoft.App", "Microsoft.ContainerRegistry", "Microsoft.ManagedIdentity"):
        state = az.run("provider", "show", "--namespace", provider)
        if state.get("registrationState") != "Registered":
            print(f"Aktiverar {provider}…", flush=True)
            az.run("provider", "register", "--namespace", provider, "--wait", raw=True)
    rg = config["resource_group"]
    tags = [f"{key}={value}" for key, value in OWNER_TAG.items()]
    if az.run("group", "exists", "--name", rg):
        assert_owned(az.run("group", "show", "--name", rg), rg)
    else:
        az.run("group", "create", "--name", rg, "--location", config["location"], "--tags", *tags, raw=True)
    registry = az.run("acr", "show", "--name", config["registry"], "--resource-group", rg, missing_ok=True)
    assert_owned(registry, config["registry"])
    if not registry:
        print("Skapar bildregistret (Basic)…", flush=True)
        registry = az.run("acr", "create", "--name", config["registry"], "--resource-group", rg,
                          "--location", config["location"], "--sku", "Basic", "--admin-enabled", "false",
                          "--role-assignment-mode", "rbac", "--tags", *tags)
    if registry.get("roleAssignmentMode") not in (None, "LegacyRegistryPermissions"):
        raise DeploymentError("Registret har en annan behörighetsmodell än denna driftsättning. Kontrollera dess rollinställningar.")
    az.run("acr", "config", "authentication-as-arm", "update", "--registry", config["registry"], "--status", "enabled", raw=True)
    identity = az.run("identity", "show", "--name", config["identity"], "--resource-group", rg, missing_ok=True)
    assert_owned(identity, config["identity"])
    if not identity:
        identity = az.run("identity", "create", "--name", config["identity"], "--resource-group", rg,
                          "--location", config["location"], "--tags", *tags)
    roles = az.run("role", "assignment", "list", "--scope", registry["id"])
    if not any(r.get("principalId") == identity["principalId"] and r.get("roleDefinitionName") == "AcrPull" for r in roles):
        az.run("role", "assignment", "create", "--name", str(uuid.uuid5(uuid.NAMESPACE_URL, registry["id"] + identity["principalId"] + "AcrPull")),
               "--assignee-object-id", identity["principalId"], "--assignee-principal-type", "ServicePrincipal",
               "--role", "AcrPull", "--scope", registry["id"], raw=True)
    tag = source_tag()
    image_uri = build_image(az, config, registry, tag)
    environment = az.run("containerapp", "env", "show", "--name", config["environment"], "--resource-group", rg, missing_ok=True)
    assert_owned(environment, config["environment"])
    if not environment:
        print("Skapar servermiljön i Sweden Central…", flush=True)
        environment = az.run("containerapp", "env", "create", "--name", config["environment"], "--resource-group", rg,
                             "--location", config["location"], "--logs-destination", "none", "--enable-workload-profiles", "true", "--tags", *tags)
    existing = az.run("containerapp", "show", "--name", config["app"], "--resource-group", rg, missing_ok=True)
    assert_owned(existing, config["app"])
    print("Startar hemsidan och MCP-servern…", flush=True)
    manifest = make_manifest(config, environment["id"], identity["id"], registry["loginServer"], image_uri, secret, existing, tag)
    apply_manifest(az, config, manifest, bool(existing))
    manifest["properties"]["configuration"]["secrets"][0].pop("value")
    connect_log_analytics(az, config)         # after the app, so /privacy already says the logs are kept
    report(az, config, build=tag)


def source_commit(root=ROOT):
    """HEALTH1: the checkout's HEAD as a 40-character hex id, or "" (no repository, no commit, anything unexpected).
    Read from the .git files, with no git command (HEAD, then the branch's ref file or packed-refs; a linked worktree's
    .git file is followed). The image build passes it as KRUSGRAPH_COMMIT and /healthz shows it as "commit";
    uncommitted changes are not reflected."""
    def valid(text):
        text = text.strip().lower()
        return text if re.fullmatch(r"[0-9a-f]{40}", text) else ""
    try:
        git = Path(root) / ".git"
        if git.is_file():                         # a linked worktree: "gitdir: <path>"
            pointer = git.read_text(encoding="utf-8").strip()
            if not pointer.startswith("gitdir:"):
                return ""
            git = (Path(root) / pointer[len("gitdir:"):].strip()).resolve()
        head = (git / "HEAD").read_text(encoding="utf-8").strip()
        if not head.startswith("ref:"):
            return valid(head)                    # detached, as in the deploy workflow's checkout of one commit
        ref = head[len("ref:"):].strip()
        common = git / "commondir"                # branches of a linked worktree live in the main repository
        if common.is_file():
            git = (git / common.read_text(encoding="utf-8").strip()).resolve()
        if (git / ref).is_file():
            return valid((git / ref).read_text(encoding="utf-8"))
        for line in (git / "packed-refs").read_text(encoding="utf-8").splitlines():
            if line.endswith(" " + ref):
                return valid(line.split(" ", 1)[0])
    except (OSError, UnicodeDecodeError):
        pass
    return ""


def build_image(az, config, registry, tag):
    """`az acr build` of this checkout as krusgraph:<tag>; returns the immutable image reference (by digest)."""
    print(f"Bygger servern i Azure ({tag}). Detta kan ta flera minuter…", flush=True)
    commit = source_commit()
    commit_arg = ["--build-arg", f"KRUSGRAPH_COMMIT={commit}"] if commit else []     # HEALTH1: baked into the image
    az.run("acr", "build", "--registry", config["registry"], "--image", f"krusgraph:{tag}",
           "--file", str(ROOT / "Dockerfile"), "--platform", "linux/amd64", *commit_arg, str(ROOT), raw=True)
    image = az.run("acr", "repository", "show", "--name", config["registry"], "--image", f"krusgraph:{tag}")
    return f"{registry['loginServer']}/krusgraph@{image['digest']}"


def update(az, config, keep_settings=False, workload_host=None, dry_run=False):
    """New image from this checkout → the existing container app. Nothing else: no Entra, no secrets, no domains,
    no certificates, and the client secret is never requested (the app keeps its secret reference).
    With keep_settings (--from-azure: the configuration was read from this app) the image and KRUSGRAPH_BUILD are all
    that change; min_replicas and the other environment variables are not sent, so they stay as the app has them.
    n168: the workload variables (workload_* keys, or kept from the app) go with the others. With workload_host
    (--workload-host) KRUSGRAPH_WORKLOAD_HOST is set and, once its CNAME resolves to the app, the host name is added with
    a managed certificate; before that only the DNS records are printed. With dry_run (--dry-run) the app is read and
    the plan printed, and nothing is built, changed or bound."""
    rg = config["resource_group"]
    existing = az.run("containerapp", "show", "--name", config["app"], "--resource-group", rg, missing_ok=True)
    if not existing:
        raise DeploymentError("Container-appen finns inte ännu. Kör en full körning (utan flagga) först.")
    assert_owned(existing, config["app"])
    host = workload_host_name(config, workload_host) if workload_host else ""
    old_env = app_env(existing)
    # --set-env-vars adds and replaces only these; the Key Vault settings --key-vault made stay as they are
    env = plain_env(config, "<bygget>" if dry_run else None)
    if keep_settings:
        env = {}
    else:                                     # a hand-set switch stays (--set-env-vars removes nothing); say so once
        env.update(carried_flags(config, old_env))
        env.update(carried_workload(config, old_env))
        env.update(carried_marketplace(config, old_env))
        for key in OFF_WHEN_FALSE:                          # MR1: false switches off what the app has on
            variable = OPERATOR_FLAGS[key]
            if config.get(key) is False and flag_on(variable, old_env.get(variable)):
                env[variable] = "0"
                print(f"Stänger av {variable} (\"{key}\": false i deploy/krusgraph.json).", flush=True)
        for key, variable in MARKETPLACE_FLAGS.items():     # false in the config switches off what the app has on
            if config.get(key) is False and flag_on(variable, old_env.get(variable)):
                env[variable] = "0"
                print(f"Stänger av {variable} (\"{key}\": false i deploy/krusgraph.json).", flush=True)
    if host:
        env["KRUSGRAPH_WORKLOAD_HOST"] = host
    after = {**old_env, **env}
    if not keep_settings and flag_on("KRUSGRAPH_MARKETPLACE", after.get("KRUSGRAPH_MARKETPLACE")):
        secret = has_marketplace_secret(existing)
        if not after.get("KRUSGRAPH_MARKETPLACE_CLIENT_SECRET_KEYVAULT_URI"):
            if not secret:
                message = ("KRUSGRAPH_MARKETPLACE=1 men varken marketplace_secret_keyvault_uri eller container-apphemligheten "
                           f"{MARKETPLACE_SECRET} finns, och servern startar inte utan den. Kör först (värdet skrivs dolt):\n"
                           + marketplace_secret_commands(config))
                if not dry_run:
                    print_marketplace_checklist(config, after, secret)
                    raise DeploymentError(message)
                print("OBS: " + message, flush=True)
            else:
                env[MARKETPLACE_SECRET_ENV] = f"secretref:{MARKETPLACE_SECRET}"
        signin_secret = has_marketplace_secret(existing, SIGNIN_SECRET)
        if after.get("KRUSGRAPH_MARKETPLACE_SIGNIN_CLIENT_ID") and not after.get("KRUSGRAPH_MARKETPLACE_SIGNIN_CLIENT_SECRET_KEYVAULT_URI"):
            if not signin_secret:                 # n204: the server refuses to start with the id and no secret
                message = ("marketplace_signin_client_id är satt men varken marketplace_signin_secret_keyvault_uri eller "
                           f"container-apphemligheten {SIGNIN_SECRET} finns, och servern startar inte utan den. Kör först "
                           "(värdet skrivs dolt):\n" + signin_secret_commands(config))
                if not dry_run:
                    print_marketplace_checklist(config, after, secret, signin_secret)
                    raise DeploymentError(message)
                print("OBS: " + message, flush=True)
            else:
                env[SIGNIN_SECRET_ENV] = f"secretref:{SIGNIN_SECRET}"
        print_marketplace_checklist(config, {**after, **env}, secret, signin_secret)
    if not keep_settings and flag_on("KRUSGRAPH_TRIAL", after.get("KRUSGRAPH_TRIAL")):     # n213
        salt, webhook = has_marketplace_secret(existing, SALT_SECRET), has_marketplace_secret(existing, FOUNDER_WEBHOOK_SECRET)
        if salt:
            env[SALT_ENV] = f"secretref:{SALT_SECRET}"
        if webhook:
            env[FOUNDER_WEBHOOK_ENV] = f"secretref:{FOUNDER_WEBHOOK_SECRET}"
        print_trial_checklist(config, {**after, **env}, salt, webhook)
    engine = ("KRUSGRAPH_WORKLOAD_CLIENT_ID", "KRUSGRAPH_WORKLOAD_APP_ID_URI")
    if any(env.get(v) or old_env.get(v) for v in engine):
        if not all(env.get(v) or old_env.get(v) for v in engine):
            raise DeploymentError("Ange både workload_client_id och workload_app_id_uri i deploy/krusgraph.json (eller ingen av dem).")
        if not has_workload_secret(existing):
            message = ("Workload-appens id är satt men container-appen har ingen hemlighet workload-secret, och servern startar inte "
                       "utan den. Kör först (värdet skrivs dolt):\n" + workload_secret_commands(config))
            if not dry_run:
                raise DeploymentError(message)
            print("OBS: " + message, flush=True)
        env[WORKLOAD_SECRET_ENV] = f"secretref:{WORKLOAD_SECRET}"     # id, URI and secret arrive in the same revision
    if dry_run:
        print("\nTORRKÖRNING (--dry-run): ingenting byggs, ändras eller binds.", flush=True)
        print("Miljövariabler som --update skulle sätta (utöver KRUSGRAPH_BUILD):", flush=True)
        for key, value in sorted(env.items()):
            if key != "KRUSGRAPH_BUILD":
                print(f"  {key}={value}", flush=True)
        if host:
            print_workload_dns(config, host, workload_dns_records(config, host, existing))
            print(f"Därefter: az containerapp hostname add --hostname {host} -n {config['app']} -g {rg}\n"
                  f"          az containerapp hostname bind --hostname {host} -n {config['app']} -g {rg} "
                  f"--environment {config['environment']} --validation-method CNAME", flush=True)
        return None
    registry = az.run("acr", "show", "--name", config["registry"], "--resource-group", rg, missing_ok=True)
    if not registry:
        raise DeploymentError("Bildregistret finns inte. Kör en full körning (utan flagga) först.")
    assert_owned(registry, config["registry"])
    if host:                                  # before the build, so the records are on screen while it runs
        print_workload_dns(config, host, workload_dns_records(config, host, existing))
    az.run("extension", "add", "--name", "containerapp", "--upgrade", "--yes", raw=True)     # no interactive install prompt later
    tag = source_tag()
    image_uri = build_image(az, config, registry, tag)
    print("Uppdaterar container-appen till den nya bilden…", flush=True)
    env["KRUSGRAPH_BUILD"] = tag
    env_args = [f"{key}={value}" for key, value in env.items()]     # KEY= sets an empty value; the server treats it as unset
    scale = [] if keep_settings else ["--min-replicas", str(min_replicas(config))]
    az.run("containerapp", "update", "--name", config["app"], "--resource-group", rg, "--image", image_uri,
           "--revision-suffix", "r" + uuid.uuid4().hex[:12], *scale, "--set-env-vars", *env_args, raw=True)
    connect_log_analytics(az, config)         # only with log_analytics_workspace; never switches logs off
    result = report(az, config, first_run=False, build=tag)
    if host:
        bind_workload_host(az, config, host, existing)
    return result


def move_secret_to_key_vault(az, config):
    """--key-vault: the client secret in Azure Key Vault, read by the container app's own identity. Creates the vault
    when it is missing (never touches one that is not ours), stores the secret, grants the roles, sets the two
    environment variables. Rerunnable; deletes nothing; the old container-app secret stays until removed by hand."""
    name = (config.get("key_vault") or "").strip()
    if not name:
        raise DeploymentError("Ange key_vault (namnet på ett Key Vault) i deploy/krusgraph.json först.")
    rg = config["resource_group"]
    app = az.run("containerapp", "show", "--name", config["app"], "--resource-group", rg, missing_ok=True)
    if not app:
        raise DeploymentError("Container-appen finns inte ännu. Kör en full körning (utan flagga) först.")
    assert_owned(app, config["app"])
    identity = az.run("identity", "show", "--name", config["identity"], "--resource-group", rg)
    state = az.run("provider", "show", "--namespace", "Microsoft.KeyVault")
    if state.get("registrationState") != "Registered":
        print("Aktiverar Microsoft.KeyVault…", flush=True)
        az.run("provider", "register", "--namespace", "Microsoft.KeyVault", "--wait", raw=True)
    vault = az.run("keyvault", "show", "--name", name, "--resource-group", rg, missing_ok=True)
    assert_owned(vault, name)
    if not vault:
        print(f"Skapar Key Vault {name} (RBAC-behörigheter)…", flush=True)
        vault = az.run("keyvault", "create", "--name", name, "--resource-group", rg, "--location", config["location"],
                       "--enable-rbac-authorization", "true", "--tags", *[f"{k}={v}" for k, v in OWNER_TAG.items()])
    if not (vault.get("properties") or {}).get("enableRbacAuthorization", True):
        raise DeploymentError("Key Vault använder åtkomstprinciper i stället för RBAC. Använd ett annat namn eller slå på RBAC.")
    me = az.run("ad", "signed-in-user", "show")
    grant(az, vault["id"], me["id"], "User", "Key Vault Secrets Officer")              # so this run may write the secret
    grant(az, vault["id"], identity["principalId"], "ServicePrincipal", "Key Vault Secrets User")   # so the app may read it
    if not sys.stdin.isatty() and not os.environ.get("ENTRA_CLIENT_SECRET"):
        raise DeploymentError("Kör i en interaktiv Cloud Shell-terminal så att hemligheten kan anges dolt.")
    secret = os.environ.get("ENTRA_CLIENT_SECRET") or getpass.getpass("Klistra in klienthemlighetens VÄRDE och tryck Enter (texten döljs): ")
    if not secret.strip():
        raise DeploymentError("Ingen klienthemlighet angavs.")
    az.secret = secret
    fd, filename = tempfile.mkstemp(prefix="krusgraph-", suffix=".txt")       # the value never appears in a process argument
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            out.write(secret)
        for attempt in range(12):                                           # a new role assignment takes a minute or two to apply
            try:
                az.run("keyvault", "secret", "set", "--vault-name", name, "--name", KEY_VAULT_SECRET, "--file", filename,
                       "--encoding", "utf-8", raw=True)
                break
            except DeploymentError as exc:
                if attempt == 11 or "Forbidden" not in str(exc):
                    raise
                print("Väntar på att rollen Key Vault Secrets Officer ska gälla…", flush=True)
                time.sleep(15)
    finally:
        Path(filename).unlink(missing_ok=True)
    print("Hemligheten är sparad i Key Vault. Pekar appen dit…", flush=True)
    az.run("containerapp", "update", "--name", config["app"], "--resource-group", rg, "--revision-suffix", "r" + uuid.uuid4().hex[:12],
           "--set-env-vars", f"ENTRA_CLIENT_SECRET_KEYVAULT_URI={key_vault_uri(config)}", f"AZURE_CLIENT_ID={identity['clientId']}", raw=True)
    report(az, config, first_run=False)
    print("Appen läser nu klienthemligheten från Key Vault. När inloggningen fungerar: ta bort den gamla hemligheten ur "
          "container-appen med de två kommandona i docs/OPERATIONS.md (avsnittet Key Vault).", flush=True)


def grant(az, scope, principal_id, principal_type, role):
    """A role assignment at `scope`, once (a deterministic name makes a rerun a no-op)."""
    roles = az.run("role", "assignment", "list", "--scope", scope, "--assignee", principal_id) or []
    if any(r.get("roleDefinitionName") == role for r in roles):
        return
    az.run("role", "assignment", "create", "--name", str(uuid.uuid5(uuid.NAMESPACE_URL, scope + principal_id + role)),
           "--assignee-object-id", principal_id, "--assignee-principal-type", principal_type, "--role", role, "--scope", scope, raw=True)


def bind_domains(az, config):
    rg = config["resource_group"]
    app = az.run("containerapp", "show", "--name", config["app"], "--resource-group", rg)
    assert_owned(app, config["app"])
    existing = {d["name"]: d for d in app["properties"]["configuration"]["ingress"].get("customDomains") or []}
    domains = [(config["domain"], "HTTP")]
    if config.get("include_www"):
        domains.append(("www." + config["domain"], "CNAME"))
    for domain, method in domains:
        if domain not in existing:
            az.run("containerapp", "hostname", "add", "--hostname", domain, "--name", config["app"], "--resource-group", rg, raw=True)
        if existing.get(domain, {}).get("bindingType") != "SniEnabled":
            print(f"Verifierar {domain} och beställer HTTPS-certifikat…", flush=True)
            az.run("containerapp", "hostname", "bind", "--hostname", domain, "--name", config["app"], "--resource-group", rg,
                   "--environment", config["environment"], "--validation-method", method, raw=True)
        verify_server("https://" + domain, config)
    print(f"\nDomänen är ansluten: https://{config['domain']}\nMCP: https://{config['domain']}/mcp")


# Redirect addresses for MCP clients that sign in to a remote server themselves (round n12; sources in
# docs/OPERATIONS.md, "More MCP clients"). On Entra the port of an http://localhost redirect address is ignored
# (entra-docs reply-url.md), so one address covers a client's random or fixed port; they are public clients (PKCE, no
# secret), so they belong under publicClient, never under web next to claude.ai's callback.
CLIENT_REDIRECTS = {
    "Claude Code": ["http://localhost/callback"],          # http://localhost:<port>/callback; --callback-port fixes the port
    "VS Code (GitHub Copilot agent mode)": ["http://localhost"],   # MSAL's loopback, http://localhost:<random port>
    "Cursor": ["http://localhost/callback"],               # http://localhost:8787/callback (desktop)
}
CLIENT_REDIRECTS_OPTIONAL = {
    "Cursor, äldre versioner": "cursor://anysphere.cursor-mcp/oauth/callback",
    "VS Code på Windows med kontomäklaren (WAM)": "ms-appx-web://Microsoft.AAD.BrokerPlugin/{client_id}",
}


def client_redirects(config) -> str:
    """The az commands that add the MCP clients' redirect addresses to the existing app, and how to try each client.
    Printed only: nothing is run, nothing is read from Azure."""
    app_id, mcp = config["client_id"], f"https://{config['domain']}/mcp"
    needed = sorted({u for us in CLIENT_REDIRECTS.values() for u in us})
    lines = [
        "# Kör själv i Cloud Shell (bash). Inget av detta körs av skriptet.",
        f'APP_ID="{app_id}"',
        "",
        "# 1. Läs vad appen har i dag (ändrar inget).",
        'az ad app show --id "$APP_ID" --query "{web:web.redirectUris, publicClient:publicClient.redirectUris, fallback:isFallbackPublicClient}"',
        "",
        "# 2. Lägg till klienternas adresser som offentlig klient. --public-client-redirect-uris ersätter hela listan, så den",
        "#    befintliga listan läses först och slås ihop; går läsningen fel ändras ingenting. Rör inte --web-redirect-uris",
        "#    (där ligger claude.ai:s adress).",
        "NEW=(" + " ".join(f'"{u}"' for u in needed) + ")",
        "# Valfritt: " + "; ".join(f"{k}: {v.format(client_id=app_id)}" for k, v in CLIENT_REDIRECTS_OPTIONAL.items()),
        'if CUR=$(az ad app show --id "$APP_ID" --query "publicClient.redirectUris[]" -o tsv); then',
        '  mapfile -t ALL < <({ printf \'%s\\n\' "$CUR"; printf \'%s\\n\' "${NEW[@]}"; } | grep -v \'^$\' | sort -u)',
        '  az ad app update --id "$APP_ID" --public-client-redirect-uris "${ALL[@]}"',
        "else",
        '  echo "Kunde inte läsa appens lista; inget ändrades."',
        "fi",
        "",
        "# 3. Kontrollera: webblistan oförändrad, de nya adresserna under publicClient, fallback fortfarande false/null.",
        'az ad app show --id "$APP_ID" --query "{web:web.redirectUris, publicClient:publicClient.redirectUris, fallback:isFallbackPublicClient}"',
        "",
        "# 4. Prova varje klient (offentlig klient: ingen hemlighet ges ut).",
        f"#    Claude Code:  claude mcp add --transport http --client-id $APP_ID --callback-port 8080 krusgraph {mcp}",
        "#                  claude mcp login krusgraph   (eller /mcp i en session), sedan: Which Fabric workspaces can I see?",
        "#    VS Code:      .vscode/mcp.json eller MCP: Open User Configuration:",
        f'#                  {{"servers": {{"krusgraph": {{"type": "http", "url": "{mcp}", "oauth": {{"clientId": "{app_id}"}}}}}}}}',
        "#                  MCP: List Servers -> krusgraph -> Start, logga in; i Copilot agent mode: Which Fabric workspaces can I see?",
        "#    Cursor:       ~/.cursor/mcp.json:",
        f'#                  {{"mcpServers": {{"krusgraph": {{"url": "{mcp}", "auth": {{"CLIENT_ID": "{app_id}"}}}}}}}}',
        "#                  logga in från Cursors MCP-inställningar och kontrollera redirect_uri i adressen som öppnas.",
        "#    Skriv resultatet i docs/LIVE-TEST.md (avsnittet om klienter). Sajten fortsätter säga Claude tills dess.",
    ]
    return "\n".join(lines) + "\n"


REGISTRATION_TABLE = "krusgraphoauth"
REGISTRATION_KEY_SECRET = "krusgraph-registration-key"


def registration_storage_account(config) -> str:
    """registration_storage_account from the config, else st + the app's name + 6 hex of the subscription and group
    (storage account names are global, 3 to 24 lower-case letters and digits)."""
    name = (config.get("registration_storage_account") or "").strip().lower()
    if name:
        return name
    stem = "".join(c for c in config["app"].lower() if c.isalnum())[:14]
    return "st" + stem + hashlib.sha256(f"{config['subscription_id']}/{config['resource_group']}".encode()).hexdigest()[:6]


def client_registration(config) -> str:
    """The commands that switch on client registration (fabric_backend/registration.py) for the app in the config.
    Printed only: nothing is run, nothing is read from Azure. Entra: one web redirect address is added, merged into the
    list that holds claude.ai's; scopes, publicClient and everything else on the app are left alone."""
    domain, vault = config["domain"], (config.get("key_vault") or "").strip()
    callback = f"https://{domain}/oauth/callback"
    if vault:
        key_lines = [
            f'az keyvault secret set --vault-name "{vault}" --name {REGISTRATION_KEY_SECRET} --value "$(openssl rand -base64 32)" --output none',
            f'KEYENV="KRUSGRAPH_REGISTRATION_KEY_KEYVAULT_URI=https://{vault}.vault.azure.net/secrets/{REGISTRATION_KEY_SECRET}"',
            "#    (appens identitet har redan rollen Key Vault Secrets User på valvet sedan --key-vault)",
        ]
    else:
        key_lines = [
            'az containerapp secret set -n "$APP" -g "$RG" --secrets registration-key="$(openssl rand -base64 32)" --output none',
            'KEYENV="KRUSGRAPH_REGISTRATION_KEY=secretref:registration-key"',
            "#    (en full körning av skriptet, inte --update, tar bort den hemligheten; lagret stängs då av tills steg 3-4 körs igen.",
            "#    Med key_vault i deploy/krusgraph.json läggs nyckeln i valvet i stället och följer med.)",
        ]
    lines = [
        "# Kör själv i Cloud Shell (bash). Inget av detta körs av skriptet. Claudes inloggning ändras inte av något steg.",
        f'APP_ID="{config["client_id"]}"; RG="{config["resource_group"]}"; APP="{config["app"]}"; LOC="{config["location"]}"',
        f'IDENTITY="{config["identity"]}"; ST="{registration_storage_account(config)}"; TABLE="{REGISTRATION_TABLE}"',
        "",
        "# 1. Entra: serverns egen svarsadress under Web, där claude.ai:s adress redan ligger. --web-redirect-uris ersätter",
        "#    hela listan, så den befintliga läses först och slås ihop; går läsningen fel ändras ingenting. Rör inte scopes",
        "#    eller --public-client-redirect-uris.",
        'az ad app show --id "$APP_ID" --query "{web:web.redirectUris, publicClient:publicClient.redirectUris}"',
        f'NEW="{callback}"',
        'if CUR=$(az ad app show --id "$APP_ID" --query "web.redirectUris[]" -o tsv); then',
        '  mapfile -t ALL < <({ printf \'%s\\n\' "$CUR"; printf \'%s\\n\' "$NEW"; } | grep -v \'^$\' | sort -u)',
        '  az ad app update --id "$APP_ID" --web-redirect-uris "${ALL[@]}"',
        "else",
        '  echo "Kunde inte läsa appens lista; inget ändrades."',
        "fi",
        'az ad app show --id "$APP_ID" --query "web.redirectUris"     # claude.ai:s adress ska stå kvar, och den nya',
        "",
        "# 2. Lagring: ett lagringskonto (Standard_LRS, inga delade nycklar, ingen publik åtkomst) med en tabell, och rätten",
        "#    för appens identitet att läsa och skriva just den tabellen. Kostnad: per användning, öre i månaden vid väntad volym.",
        'az storage account create -n "$ST" -g "$RG" -l "$LOC" --sku Standard_LRS --kind StorageV2 --min-tls-version TLS1_2 \\',
        '  --allow-blob-public-access false --allow-shared-key-access false --tags managed-by=krusgraph-deploy --output none',
        'STID=$(az storage account show -n "$ST" -g "$RG" --query id -o tsv)',
        'az rest --method put --url "https://management.azure.com$STID/tableServices/default/tables/$TABLE?api-version=2023-05-01" --body "{}" --output none',
        'PRINCIPAL=$(az identity show -n "$IDENTITY" -g "$RG" --query principalId -o tsv)',
        'az role assignment create --assignee-object-id "$PRINCIPAL" --assignee-principal-type ServicePrincipal \\',
        '  --role "Storage Table Data Contributor" --scope "$STID/tableServices/default/tables/$TABLE" --output none',
        "",
        "# 3. Serverns nyckel: 32 slumpade byte som bara servern känner. Värdet visas aldrig.",
        *key_lines,
        "",
        "# 4. Slå på (en ny revision). En ofullständig inställning lämnar lagret avstängt och säger varför i loggen.",
        'CLIENT=$(az identity show -n "$IDENTITY" -g "$RG" --query clientId -o tsv)',
        'az containerapp update -n "$APP" -g "$RG" --set-env-vars KRUSGRAPH_CLIENT_REGISTRATION=1 KRUSGRAPH_CLIENT_REGISTRATION_DCR=1 \\',
        '  "KRUSGRAPH_REGISTRATION_STORE=https://$ST.table.core.windows.net/$TABLE" "$KEYENV" "AZURE_CLIENT_ID=$CLIENT" --output none',
        "",
        "# 5. Kontrollera.",
        f"curl -s https://{domain}/.well-known/oauth-authorization-server/oauth      # issuer https://{domain}/oauth",
        f"curl -s https://{domain}/.well-known/oauth-protected-resource             # oförändrad: Entra, som i dag (Claude)",
        f"curl -si https://{domain}/mcp/connect | grep -i www-authenticate          # .../oauth-protected-resource/mcp/connect",
        "",
        "# 6. Prova med testkontot (docs/OPERATIONS.md, avsnitt 6). Adressen för alla klienter utom Claude:",
        f"#    https://{domain}/mcp/connect",
        "",
        "# Stänga av igen (Claude påverkas inte):",
        'az containerapp update -n "$APP" -g "$RG" --set-env-vars KRUSGRAPH_CLIENT_REGISTRATION=0 --output none',
    ]
    return "\n".join(lines) + "\n"


CONTAINER_APPS = "Microsoft.App/containerApps"
REQUIRED_APP_ENV = ("ENTRA_CLIENT_ID", "MCP_PUBLIC_URL", "PRODUCT_NAME", "CONTACT_EMAIL")


def _last(resource_id):
    return (resource_id or "").rstrip("/").split("/")[-1]


def _group_of(resource_id):
    parts = (resource_id or "").split("/")
    lowered = [p.lower() for p in parts]
    return parts[lowered.index("resourcegroups") + 1] if "resourcegroups" in lowered[:-1] else ""


def find_app(az, account, app=None, resource_group=None):
    """--from-azure: the container app to read, in the selected subscription: the one named --app, or the one whose
    name contains "krusgraph". Not there: the user's other subscriptions are listed one by one, and the run stops with
    the `az account set` command to use. The subscription is never changed here."""
    def matches(resource):
        name = resource.get("name", "").lower()
        if (app and name != app.lower()) or (not app and "krusgraph" not in name):
            return False
        return not resource_group or resource.get("resourceGroup", "").lower() == resource_group.lower()

    here = [r for r in az.run("resource", "list", "--resource-type", CONTAINER_APPS) or [] if matches(r)]
    if len(here) == 1:
        return here[0]
    if here:
        raise DeploymentError("Flera container-appar passar: " + ", ".join(f"{r['name']} ({r['resourceGroup']})" for r in here)
                              + ". Ange vilken med --app och --resource-group.")
    elsewhere = []
    for sub in az.run("account", "list") or []:
        if sub.get("id", "").lower() == account["id"].lower():
            continue
        try:
            found = az.run("resource", "list", "--resource-type", CONTAINER_APPS, subscription=sub["id"]) or []
        except DeploymentError:          # a subscription this account may not list is not where the app runs
            continue
        elsewhere += [(sub, r) for r in found if matches(r)]
    wanted = f"container-appen {app}" if app else "någon container-app med krusgraph i namnet"
    if not elsewhere:
        raise DeploymentError(f"Hittade inte {wanted} i någon av dina prenumerationer. Heter den något annat: ange --app och --resource-group.")
    lines = [f"Hittade inte {wanted} i den valda prenumerationen {account.get('name', '')} ({account['id']}). Den finns här:"]
    for sub, r in elsewhere:
        lines += [f"  {r['name']} i {r['resourceGroup']}, prenumerationen {sub.get('name', '')} ({sub['id']}). Byt till den med:",
                  f"  az account set --subscription {sub['id']}"]
    lines.append("Kör sedan samma kommando igen. Skriptet byter inte prenumeration själv.")
    raise DeploymentError("\n".join(lines))


def config_from_azure(az, app=None, resource_group=None):
    """--from-azure: the fields of deploy/krusgraph.json, read from the container app that already runs. Only names, ids
    and plain environment variables are read: `az containerapp show` lists the secrets' names, never their values, and a
    variable that refers to a secret is skipped."""
    account = az.run("account", "show")
    az.config = {"subscription_id": account["id"]}
    found = find_app(az, account, app, resource_group)
    rg = found["resourceGroup"]
    live = az.run("containerapp", "show", "--name", found["name"], "--resource-group", rg)
    name = live.get("name") or found["name"]
    props = live.get("properties") or {}
    configuration, template = props.get("configuration") or {}, props.get("template") or {}
    containers = template.get("containers") or [{}]
    container = next((c for c in containers if c.get("name") == name), containers[0])
    env = {e["name"]: e.get("value") or "" for e in container.get("env") or [] if not e.get("secretRef")}
    missing = [key for key in REQUIRED_APP_ENV if not env.get(key)]
    if missing:
        raise DeploymentError(f"Container-appen {name} saknar {', '.join(missing)}, så konfigurationen kan inte läsas ur den. "
                              "Utgå från deploy/krusgraph.example.json.")
    image_host = (container.get("image") or "").split("/")[0]
    registries = configuration.get("registries") or [{}]
    registry = next((r for r in registries if r.get("server") == image_host), registries[0])
    identities = list((live.get("identity") or {}).get("userAssignedIdentities") or {})
    identity = next((i for i in identities if i.lower() == (registry.get("identity") or "").lower()), identities[0] if identities else "")
    environment = props.get("environmentId") or props.get("managedEnvironmentId") or ""
    if not (registry.get("server") and identity and environment):
        raise DeploymentError(f"Container-appen {name} saknar bildregister, användartilldelad identitet eller miljö; den är inte gjord av denna driftsättning.")
    for what, resource_id in (("Container Apps-miljön", environment), ("Identiteten", identity)):
        if _group_of(resource_id).lower() != rg.lower():
            raise DeploymentError(f"{what} {_last(resource_id)} ligger i en annan resursgrupp än appen; denna driftsättning förutsätter en enda.")
    domain = urlparse(env["MCP_PUBLIC_URL"]).hostname or ""
    domains = {d.get("name", "").lower() for d in (configuration.get("ingress") or {}).get("customDomains") or []}
    vault = urlparse(env.get("ENTRA_CLIENT_SECRET_KEYVAULT_URI", "")).hostname or ""
    days = env.get("KRUSGRAPH_LOG_RETENTION_DAYS", "").strip()
    return {
        "tenant_id": account["tenantId"], "subscription_id": account["id"], "client_id": env["ENTRA_CLIENT_ID"],
        "domain": domain, "location": az.run("group", "show", "--name", rg)["location"], "resource_group": rg,
        "environment": _last(environment), "app": name, "registry": registry["server"].split(".")[0],
        "identity": _last(identity), "product_name": env["PRODUCT_NAME"], "contact_email": env["CONTACT_EMAIL"],
        "company_orgnr": env.get("COMPANY_ORGNR", ""), "company_address": env.get("COMPANY_ADDRESS", ""),
        "company_vat": env.get("COMPANY_VAT", ""), "include_www": "www." + domain.lower() in domains,
        "min_replicas": int((template.get("scale") or {}).get("minReplicas") or 0),
        "ontology_write": env.get("KRUSGRAPH_ONTOLOGY_WRITE", "").lower() in {"1", "true", "yes"},
        "key_vault": vault.split(".")[0], "log_retention_days": int(days) if days.isdigit() else 0, "log_analytics_workspace": "",
        "budget_amount": 0, "budget_email": "",            # --budget's keys; a budget is not read back from Azure
        **{key: flag_on(variable, env.get(variable)) for key, variable in OPERATOR_FLAGS.items()},
        **{key: env.get(variable, "").strip() for key, variable in WORKLOAD_ENV.items() if key != "workload_scope"},
        **{key: flag_on(variable, env.get(variable)) for key, variable in MARKETPLACE_FLAGS.items()},
        **{key: env.get(variable, "").strip() for key, variable in MARKETPLACE_ENV.items()},
    }


MASKED = "(satt, visas inte)"
_GUID_IN = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")


def shown_config(config) -> dict:
    """REV (S1): the configuration as it is printed. --from-azure --update runs in the public deploy workflow, so a
    tenant, subscription or client id, a tenant list and any value holding an id are shown as set, never as the value;
    the file deploy/krusgraph.json keeps the values."""
    def hidden(key, value) -> bool:
        return isinstance(value, str) and bool(value.strip()) and (
            key.endswith(("_id", "_tenants")) or bool(_GUID_IN.search(value)))
    return {k: (MASKED if hidden(k, v) else v) for k, v in config.items()}


def save_config(path, config, overwrite=False):
    """deploy/krusgraph.json from --from-azure: written when it is missing, or with --overwrite-config. An existing file
    is left byte for byte as it is, and the fields where it differs from the app are named."""
    print(f"\nKonfiguration läst ur container-appen {config['app']} ({config['resource_group']}):")
    print(json.dumps(shown_config(config), indent=2, ensure_ascii=False), flush=True)
    if path.exists() and not overwrite:
        try:
            old = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            old = {}
        differs = [key for key in config if old.get(key) != config[key]]
        print(f"{path} finns redan och skrevs inte över"
              + (f"; den skiljer sig från appen i {', '.join(differs)}." if differs else "; den stämmer med appen.")
              + " Denna körning använder appens värden; --overwrite-config ersätter filen.", flush=True)
        return False
    path.write_text(json.dumps(config, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Sparade {path} (ignoreras av git).", flush=True)
    return True


def show_plan(config):
    print(f"\nKrusgraph i {config['location']}: {config['resource_group']}")
    print("Container Apps Consumption, 0–2 instanser, 0,25 CPU och 0,5 GiB per instans.")
    print("Bildregister Basic: cirka 5 USD/månad. Byggen, trafik och serveranvändning kan tillkomma.")
    print("Beloppen beror på ditt Azure-avtal och eventuell skatt. Ingen Fabric-kapacitet eller databas skapas.")
    print(f"Befintlig Entra-app: {config['client_id']}\nPlanerad adress: https://{config['domain']}\n", flush=True)


# ---- Operations as code (round n65): --doctor, --budget, --backup. Reads only, except --budget's one PUT. -------------

BUDGET_API = "2023-05-01"                  # Microsoft.Consumption/budgets, the version `az consumption budget` itself uses
BUDGET_YEARS = 5                           # a budget needs an end date; this one is renewed by running --budget again
BUDGET_THRESHOLDS = (80, 100)              # per cent of the amount at which an e-mail goes out (actual cost)
CERT_WARN_DAYS, SECRET_WARN_DAYS = 14, 30
ENTITY_METADATA = {"Timestamp", "etag", "odata.etag", "odata.metadata", "odata.type", "odata.id", "odata.editLink"}
BACKUP_KIND = "consent"                    # the only record kind without an expiry and without token material


def budget_name(config) -> str:
    return f"budget-{config['app']}"


def served_certificate(domain: str) -> dict:
    """The certificate https://<domain> serves right now, from a TLS handshake (standard library, no Azure call)."""
    import socket
    import ssl
    context = ssl.create_default_context()
    with socket.create_connection((domain, 443), timeout=15) as sock:
        with context.wrap_socket(sock, server_hostname=domain) as tls:
            return tls.getpeercert()


def _days_until(when: float, now: float) -> int:
    return int((when - now) // 86400)


def _parse_iso(text: str) -> float:
    """Entra's endDateTime ("2027-10-30T12:00:00Z", sometimes with fractions) as Unix seconds."""
    from datetime import datetime, timezone
    text = text.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    head, _, tail = text.partition(".")
    if tail and "+" in tail:                                    # fractions longer than six digits are not ISO
        fraction, _, zone = tail.partition("+")
        text = f"{head}.{fraction[:6]}+{zone}"
    stamp = datetime.fromisoformat(text)
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return stamp.timestamp()


def _date(seconds: float) -> str:
    from datetime import datetime, timezone
    return datetime.fromtimestamp(seconds, timezone.utc).strftime("%Y-%m-%d")


def app_env(app: dict) -> dict:
    """The plain environment variables of the container (never a value that refers to a secret)."""
    containers = ((app.get("properties") or {}).get("template") or {}).get("containers") or [{}]
    return {e["name"]: e.get("value") or "" for e in containers[0].get("env") or [] if not e.get("secretRef")}


def doctor(az, config, now=None) -> list[tuple[str, str, str]]:
    """--doctor: the state of the running service as (check, status, detail) rows, from reads only: /healthz over
    HTTPS, the served certificate over TLS, `az ad app credential list` (dates only, never a hint or a value),
    `az containerapp show`, `az containerapp env show`, `az consumption budget list`, `az containerapp replica list` and,
    with Marketplace on, `az ad sp show` for the fulfilment app.
    Every check runs even when an earlier one fails, so the table is complete; a failed check is a FEL row."""
    now = time.time() if now is None else now
    rg, domain = config["resource_group"], config["domain"]
    rows = []

    def row(check, status, detail):
        rows.append((check, status, detail))

    def attempt(check, fn):
        try:
            fn()
        except (DeploymentError, OSError, ValueError, KeyError, TypeError) as exc:
            row(check, "FEL", str(exc).strip().splitlines()[0][:160] if str(exc).strip() else exc.__class__.__name__)

    def health():
        status, _, body = http_response(f"https://{domain}/healthz")
        if status != 200:
            raise DeploymentError(f"/healthz svarade HTTP {status}")
        health = json.loads(body)
        if health.get("ok") is not True or health.get("auth") != "entra":
            raise DeploymentError("servern svarar men Microsoft-inloggningen är inte aktiverad")
        live, local = health.get("build"), source_tag()
        if not live:
            row("Server (/healthz)", "VARNING", "svarar, men utan byggmärke (äldre bild); kör --update")
        elif live == local:
            row("Server (/healthz)", "OK", f"svarar med bygget {live}, samma som denna utcheckning")
        else:
            row("Server (/healthz)", "VARNING", f"svarar med bygget {live}; denna utcheckning är {local} (--update driftsätter den)")

    def certificate():
        cert = served_certificate(domain)
        import ssl
        expires = ssl.cert_time_to_seconds(cert["notAfter"])
        days = _days_until(expires, now)
        status = "OK" if days > CERT_WARN_DAYS else ("VARNING" if days >= 0 else "FEL")
        row("Certifikat", status, f"https://{domain} går ut {_date(expires)} ({days} dagar kvar)")

    def expiry(check, app_id, missing):
        """One row for an Entra app's client secrets: dates only, never a hint, an id or a value."""
        credentials = az.run("ad", "app", "credential", "list", "--id", app_id) or []
        ends = sorted(_parse_iso(c["endDateTime"]) for c in credentials if c.get("endDateTime"))
        if not ends:
            row(check, "FEL", missing)
            return
        latest = ends[-1]
        days = _days_until(latest, now)
        status = "OK" if days > SECRET_WARN_DAYS else ("VARNING" if days >= 0 else "FEL")
        dates = ", ".join(_date(e) for e in ends)
        word = "hemlighet" if len(ends) == 1 else "hemligheter"
        row(check, status, f"{len(ends)} {word}, går ut {dates}; den senaste om {days} dagar")

    def secret():
        expiry("Entra-klienthemlighet", config["client_id"], "appen har ingen klienthemlighet; inloggningen kan inte fungera")

    app_holder = {}

    def container_app():
        app = az.run("containerapp", "show", "--name", config["app"], "--resource-group", rg, missing_ok=True)
        if not app:
            raise DeploymentError(f"container-appen {config['app']} finns inte i {rg}")
        app_holder["app"] = app
        props = app.get("properties") or {}
        scale = (props.get("template") or {}).get("scale") or {}
        replicas = az.run("containerapp", "replica", "list", "--name", config["app"], "--resource-group", rg) or []
        running = len(replicas)
        minimum, maximum = int(scale.get("minReplicas") or 0), int(scale.get("maxReplicas") or 0)
        detail = f"{running} kör nu; min {minimum}, max {maximum} (min_replicas {min_replicas(config)} i konfigurationen)"
        row("Repliker", "OK" if running >= minimum else "VARNING", detail)
        domains = {d.get("name", "").lower(): d.get("bindingType") for d in
                   ((props.get("configuration") or {}).get("ingress") or {}).get("customDomains") or []}
        wanted = [domain.lower()] + (["www." + domain.lower()] if config.get("include_www") else [])
        missing = [d for d in wanted if domains.get(d) != "SniEnabled"]
        row("Domänbindning", "OK" if not missing else "VARNING",
            "HTTPS bundet för " + ", ".join(wanted) if not missing else "saknar HTTPS-bindning för " + ", ".join(missing) + " (--bind-domain)")
        store = app_env(app).get("KRUSGRAPH_REGISTRATION_STORE", "")
        if store.startswith("https://"):
            row("Registreringslager", "OK", f"Table Storage {urlparse(store).hostname} (exporteras med --backup)")
        else:
            row("Registreringslager", "OK", "inget Table Storage (klientregistrering av eller i minnet); inget att säkerhetskopiera")
        for check, status, detail in marketplace_rows(app):
            row(check, status, detail)
        for check, status, detail in switch_rows(config, app_env(app)):
            row(check, status, detail)

    def logs():
        environment = az.run("containerapp", "env", "show", "--name", config["environment"], "--resource-group", rg, missing_ok=True)
        if not environment:
            raise DeploymentError(f"miljön {config['environment']} finns inte i {rg}")
        logs = ((environment.get("properties") or {}).get("appLogsConfiguration") or {})
        destination = logs.get("destination") or "none"
        if destination == "log-analytics":
            name = (config.get("log_analytics_workspace") or "").strip()
            row("Log Analytics", "OK", "konsolloggarna går till Log Analytics" + (f" ({name})" if name else ""))
        else:
            row("Log Analytics", "VARNING", f"konsolloggarna sparas inte (destination {destination}); --log-analytics kopplar dem")

    def budget():
        budgets = az.run("consumption", "budget", "list", "--resource-group", rg) or []
        if budgets:
            names = ", ".join(f"{b.get('name')} ({b.get('amount')} per {str(b.get('timeGrain') or '').lower() or 'period'})" for b in budgets)
            row("Budgetlarm", "OK", names)
        else:
            row("Budgetlarm", "VARNING", "inget budgetlarm på resursgruppen; sätt budget_amount och budget_email och kör --budget")

    attempt("Server (/healthz)", health)
    attempt("Certifikat", certificate)
    attempt("Entra-klienthemlighet", secret)
    attempt("Repliker", container_app)
    attempt("Log Analytics", logs)
    attempt("Budgetlarm", budget)
    env = app_env(app_holder.get("app") or {})
    if flag_on("KRUSGRAPH_MARKETPLACE", env.get("KRUSGRAPH_MARKETPLACE")):     # DP1: the two Marketplace apps' secrets
        for check, variable, missing in (
                ("Fulfilment-apphemlighet", "KRUSGRAPH_MARKETPLACE_CLIENT_ID",
                 "fulfilment-appen har ingen klienthemlighet; landningssidan och webhooken kan inte fungera"),
                ("Inloggningsapphemlighet", "KRUSGRAPH_MARKETPLACE_SIGNIN_CLIENT_ID",
                 "inloggningsappen har ingen klienthemlighet; köpare kan inte logga in på landningssidan")):
            if env.get(variable, "").strip():
                attempt(check, lambda c=check, v=variable, m=missing: expiry(c, env[v].strip(), m))
        fulfil_id = env.get("KRUSGRAPH_MARKETPLACE_CLIENT_ID", "").strip()
        if fulfil_id:                                  # DP2: without the app's service principal Entra refuses its token
            attempt(FULFIL_SP_CHECK, lambda: row(FULFIL_SP_CHECK, *fulfilment_service_principal(az, fulfil_id)))
    return rows


def switch_rows(config, env: dict) -> list[tuple[str, str, str]]:
    """MR1: --doctor's row for each switch in OFF_WHEN_FALSE that is on in the app or true in the config (no row when
    both are off, so the table stays as it was). OK when the two agree, VARNING when they differ: --update closes it."""
    rows = []
    for key in OFF_WHEN_FALSE:
        variable = OPERATOR_FLAGS[key]
        live, wanted = flag_on(variable, env.get(variable)), config.get(key) is True
        if not (live or wanted):
            continue
        if live and wanted:
            rows.append((f"Brytare {key}", "OK", f"{variable}=1 i appen och \"{key}\": true i konfigurationen"))
        elif live:
            rows.append((f"Brytare {key}", "VARNING", f"{variable} är på i appen men inte true i konfigurationen; "
                         f"\"{key}\": false och --update stänger av den, \"{key}\": true behåller den"))
        else:
            rows.append((f"Brytare {key}", "VARNING", f"\"{key}\": true i konfigurationen men {variable} är inte på i appen; "
                         "--update slår på den"))
    return rows


def switches_line(env: dict) -> str:
    """MR1: --status's line on the operator switches, from the app's environment (names only)."""
    on = [key for key, variable in OPERATOR_FLAGS.items() if flag_on(variable, env.get(variable))]
    return "Operatörsbrytare på: " + (", ".join(on) if on else "inga") + "."


FULFIL_SP_CHECK = "Fulfilment-appens tjänsthuvudnamn"
SP_MISSING = ("does not exist", "doesn't exist", "Request_ResourceNotFound", "ResourceNotFound", "was not found")


def fulfilment_service_principal(az, app_id: str) -> tuple[str, str]:
    """DP2: does the fulfilment app have a service principal (enterprise application) in this tenant? Found live on
    8 December 2026: an app registration without one gets AADSTS7000229 on every client-credentials token request, so the
    landing page cannot resolve a purchase and the webhook cannot confirm one. Reads only `az ad sp show`; no secret."""
    try:
        found = az.run("ad", "sp", "show", "--id", app_id)
    except DeploymentError as exc:
        if not any(code in str(exc) for code in SP_MISSING):
            raise
        found = None
    if found and str(found.get("appId", "")).lower() == app_id.lower():
        return "OK", f"fulfilment-appen {app_id} har ett tjänsthuvudnamn i katalogen"
    return "FEL", (f"fulfilment-appen {app_id} saknar tjänsthuvudnamn i katalogen: Entra nekar dess token (AADSTS7000229) och "
                   f"landningssidan och webhooken fungerar inte; rätta med az ad sp create --id {app_id}")


def marketplace_rows(app: dict) -> list[tuple[str, str, str]]:
    """DP1: --doctor's Marketplace rows, from the app's environment only (names and ids, never a secret's value).
    Nothing while KRUSGRAPH_MARKETPLACE is off. "Marketplace" is FEL when the server would refuse to start or the webhook
    could not write (an id, the fulfilment secret or the table missing), VARNING when it runs but a buyer would be
    turned away (no sign-in app: no personal Microsoft accounts) or the licence check has no offer to link to."""
    env = app_env(app)
    if not flag_on("KRUSGRAPH_MARKETPLACE", env.get("KRUSGRAPH_MARKETPLACE")):
        return []
    containers = ((app.get("properties") or {}).get("template") or {}).get("containers") or [{}]
    refs = {e["name"] for e in containers[0].get("env") or [] if e.get("secretRef")}
    entitlements, trial = (flag_on(v, env.get(v)) for v in ("KRUSGRAPH_ENTITLEMENTS", "KRUSGRAPH_TRIAL"))

    def secret_source(vault_variable, ref_variable):
        return "Key Vault" if env.get(vault_variable, "").strip() else ("container-app" if ref_variable in refs else "")

    fulfilment = secret_source("KRUSGRAPH_MARKETPLACE_CLIENT_SECRET_KEYVAULT_URI", MARKETPLACE_SECRET_ENV)
    signin_id = env.get("KRUSGRAPH_MARKETPLACE_SIGNIN_CLIENT_ID", "").strip()
    signin = secret_source("KRUSGRAPH_MARKETPLACE_SIGNIN_CLIENT_SECRET_KEYVAULT_URI", SIGNIN_SECRET_ENV)
    table = (env.get("KRUSGRAPH_MARKETPLACE_TABLE", "").strip() or env.get("KRUSGRAPH_ENTITLEMENTS_TABLE", "").strip())
    offer = bool(env.get("KRUSGRAPH_MARKETPLACE_OFFER_URL", "").strip())
    missing = [name for name, ok in (
        ("KRUSGRAPH_MARKETPLACE_TENANT_ID", env.get("KRUSGRAPH_MARKETPLACE_TENANT_ID", "").strip()),
        ("KRUSGRAPH_MARKETPLACE_CLIENT_ID", env.get("KRUSGRAPH_MARKETPLACE_CLIENT_ID", "").strip()),
        ("fulfilment-appens hemlighet", fulfilment),
        ("KRUSGRAPH_ENTITLEMENTS_TABLE", table.startswith("https://")),
        ("inloggningsappens hemlighet", signin or not signin_id)) if not ok]
    warnings = []
    if not signin_id:
        warnings.append("KRUSGRAPH_MARKETPLACE_SIGNIN_CLIENT_ID saknas: personliga Microsoft-konton kan inte logga in")
    if entitlements and not offer:
        warnings.append("licenskontrollen är på men KRUSGRAPH_MARKETPLACE_OFFER_URL saknas: uppgraderingslänken går till /pricing")
    parts = [f"licenskontroll {'på' if entitlements else 'av'}", f"provperiod {'på' if trial else 'av'}",
             f"fulfilment-app {env.get('KRUSGRAPH_MARKETPLACE_CLIENT_ID', '').strip() or '-'}"
             + (f" (hemlighet i {fulfilment})" if fulfilment else ""),
             f"inloggningsapp {signin_id or '-'}" + (f" (hemlighet i {signin})" if signin else ""),
             f"tabell {urlparse(table).hostname or '-'}{urlparse(table).path if table else ''}",
             f"erbjudande-URL {'satt' if offer else 'saknas'}"]
    if missing:
        return [("Marketplace", "FEL", "saknas: " + ", ".join(missing) + "; " + "; ".join(parts))]
    if warnings:
        return [("Marketplace", "VARNING", "; ".join(warnings + parts))]
    return [("Marketplace", "OK", "på; " + "; ".join(parts))]


def format_rows(rows) -> str:
    widths = [max(len(r[i]) for r in rows + [("Kontroll", "Status", "Detalj")]) for i in range(3)]
    lines = [" | ".join(h.ljust(widths[i]) for i, h in enumerate(("Kontroll", "Status", "Detalj"))).rstrip()]
    lines.append("-+-".join("-" * w for w in widths))
    lines += [" | ".join(c.ljust(widths[i]) for i, c in enumerate(r)).rstrip() for r in rows]
    return "\n".join(lines) + "\n"


def budget_settings(config) -> tuple[float, str] | None:
    """budget_amount and budget_email from the config, or None when either is empty: then --budget does nothing."""
    amount, email = config.get("budget_amount"), (config.get("budget_email") or "").strip()
    if amount in (None, "", 0, "0") or not email:
        return None
    try:
        amount = float(amount)
    except (TypeError, ValueError) as exc:
        raise DeploymentError("budget_amount ska vara ett tal (beloppet per månad i prenumerationens valuta).") from exc
    if amount <= 0:
        raise DeploymentError("budget_amount ska vara större än noll.")
    if "@" not in email or " " in email:
        raise DeploymentError("budget_email ska vara en e-postadress.")
    return amount, email


def budget_body(config, amount, email, today=None) -> dict:
    """The budget as the Consumption API takes it: monthly, on the resource group, with e-mail at each threshold of
    the actual cost. `az consumption budget create` cannot set notifications, so --budget sends this with `az rest`."""
    from datetime import date
    today = date.today() if today is None else today
    start = today.replace(day=1)
    end = start.replace(year=start.year + BUDGET_YEARS)
    notifications = {
        f"actual-{threshold}": {"enabled": True, "operator": "GreaterThanOrEqualTo", "threshold": threshold,
                                "thresholdType": "Actual", "contactEmails": [email]}
        for threshold in BUDGET_THRESHOLDS}
    return {"properties": {"category": "Cost", "amount": amount, "timeGrain": "Monthly",
                           "timePeriod": {"startDate": start.isoformat() + "T00:00:00Z", "endDate": end.isoformat() + "T00:00:00Z"},
                           "notifications": notifications}}


def budget_url(config) -> str:
    return (f"https://management.azure.com/subscriptions/{config['subscription_id']}/resourceGroups/{config['resource_group']}"
            f"/providers/Microsoft.Consumption/budgets/{budget_name(config)}?api-version={BUDGET_API}")


def create_budget(az, config, today=None) -> bool:
    """--budget: one cost budget on the resource group, named budget-<app>, with e-mail to budget_email at 80 and 100
    per cent of budget_amount per month. Without both keys nothing is created and the run says so. Rerunnable: an
    existing budget with the same amount and address is left alone; a different one is replaced (same name)."""
    settings = budget_settings(config)
    if not settings:
        print("Inget budgetlarm skapas: sätt budget_amount (belopp per månad i prenumerationens valuta) och budget_email "
              "i deploy/krusgraph.json först. Inget ändrades.", flush=True)
        return False
    amount, email = settings
    name, rg = budget_name(config), config["resource_group"]
    existing = az.run("consumption", "budget", "show", "--budget-name", name, "--resource-group", rg, missing_ok=True)
    if existing:
        current = {str(t): sorted((n.get("contactEmails") or [])) for t, n in
                   ((existing.get("notifications") or {}).items()) if n.get("enabled", True)}
        same_amount = float(existing.get("amount") or 0) == amount
        same_mail = all(sorted([email]) == current.get(f"actual-{t}") for t in BUDGET_THRESHOLDS)
        if same_amount and same_mail and str(existing.get("timeGrain") or "").lower() == "monthly":
            print(f"Budgetlarmet {name} finns redan: {amount:g} per månad, e-post till {email}. Inget ändrades.", flush=True)
            return True
        print(f"Budgetlarmet {name} finns men skiljer sig; uppdaterar det.", flush=True)
    else:
        print(f"Skapar budgetlarmet {name} på {rg}: {amount:g} per månad, e-post till {email} vid "
              + " och ".join(f"{t} %" for t in BUDGET_THRESHOLDS) + "…", flush=True)
    body = budget_body(config, amount, email, today)
    fd, filename = tempfile.mkstemp(prefix="krusgraph-budget-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            json.dump(body, out)
        az.run("rest", "--method", "put", "--url", budget_url(config), "--body", "@" + filename, raw=True)
    finally:
        Path(filename).unlink(missing_ok=True)
    print(f"Klart. Kontrollera med: az consumption budget show --budget-name {name} --resource-group {rg}", flush=True)
    return True


def registration_store_of(app: dict) -> tuple[str, str]:
    """(storage account, table) from the running app's KRUSGRAPH_REGISTRATION_STORE, or DeploymentError when the
    layer keeps its records in memory or is off: then there is nothing to export."""
    store = app_env(app).get("KRUSGRAPH_REGISTRATION_STORE", "").strip()
    parts = urlparse(store) if store.startswith("https://") else None
    host, table = (parts.hostname or "") if parts else "", (parts.path.strip("/") if parts else "")
    if not host or not host.endswith(".table.core.windows.net") or not table:
        raise DeploymentError("Klientregistreringen använder inget Table Storage (KRUSGRAPH_REGISTRATION_STORE är "
                              f"{store or 'inte satt'}), så det finns ingen registreringstabell att exportera.")
    return host.split(".")[0], table


def backup_registration(az, config, out_path: Path, now=None) -> int:
    """--backup: the consent records of the registration table (who approved which client for which redirect address,
    as the server stores them: a keyed user hash, a client id, a client name, an https address, a date) to a JSON file,
    with `az storage entity query --auth-mode login`, page by page. Only that kind is exported: the other four hold
    encrypted Entra tokens and expire within minutes or days, and a restore does not need them (a sign-in replaces
    them). No key, token, name or address of a person is in the file. docs/OPERATIONS.md says how to restore it."""
    now = time.time() if now is None else now
    app = az.run("containerapp", "show", "--name", config["app"], "--resource-group", config["resource_group"], missing_ok=True)
    if not app:
        raise DeploymentError(f"Container-appen {config['app']} finns inte i {config['resource_group']}.")
    account, table = registration_store_of(app)
    entities, marker = [], None
    for _ in range(1000):                                              # pages; the table is far smaller
        args = ["storage", "entity", "query", "--account-name", account, "--table-name", table, "--auth-mode", "login",
                "--filter", f"PartitionKey eq '{BACKUP_KIND}'", "--num-results", "1000"]
        if marker:
            args += ["--marker", f"nextpartitionkey={marker['nextpartitionkey']}", f"nextrowkey={marker['nextrowkey']}"]
        page = az.run(*args) or {}
        for entity in page.get("items") or []:
            if entity.get("PartitionKey") != BACKUP_KIND:            # never another kind, whatever the service answers
                continue
            entities.append({k: v for k, v in entity.items() if k not in ENTITY_METADATA})
        marker = page.get("nextMarker") or {}
        if not marker.get("nextpartitionkey") and not marker.get("nextrowkey"):
            break
    out_path.parent.mkdir(parents=True, exist_ok=True)
    document = {"exported": _date(now), "account": account, "table": table, "kind": BACKUP_KIND,
                "count": len(entities), "entities": entities}
    out_path.write_text(json.dumps(document, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Exporterade {len(entities)} {BACKUP_KIND}-poster från {account}/{table} till {out_path} (ignoreras av git). "
          "Filen innehåller inga nycklar, tokens, namn eller adresser till personer. Återställning: docs/OPERATIONS.md.", flush=True)
    return len(entities)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path(__file__).with_name("krusgraph.json"))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--plan", action="store_true", help="Visa resurser och kostnadsbild utan Azure-anrop")
    mode.add_argument("--check", action="store_true", help="Kontrollera katalog och Entra-behörigheter utan att skapa resurser")
    mode.add_argument("--status", action="store_true", help="Visa serveradress och DNS-poster igen")
    mode.add_argument("--bind-domain", action="store_true", help="Anslut domänen efter att DNS-posterna har lagts in")
    mode.add_argument("--update", action="store_true", help="Bygg en ny bild av denna utcheckning och uppdatera den befintliga appen (rör inte Entra, hemligheter eller domäner)")
    mode.add_argument("--key-vault", action="store_true", help="Flytta klienthemligheten till Azure Key Vault (valfritt; tar inte bort något)")
    mode.add_argument("--log-analytics", action="store_true",
                      help="Spara konsolloggarna (användning, sidvisningar) i Log Analytics-arbetsytan i log_analytics_workspace (valfritt; stänger aldrig av)")
    mode.add_argument("--client-redirects", action="store_true",
                      help="Skriv ut az-kommandona som lägger till Claude Code, VS Code och Cursor som klienter (kör inget, inga Azure-anrop)")
    mode.add_argument("--client-registration", action="store_true",
                      help="Skriv ut kommandona som slår på klientregistrering för VS Code, Cursor och Glama (kör inget, inga Azure-anrop)")
    mode.add_argument("--doctor", action="store_true",
                      help="Läs tjänstens tillstånd (server, certifikat, klienthemlighet, loggar, budgetlarm, repliker) och skriv en tabell; ändrar inget")
    mode.add_argument("--budget", action="store_true",
                      help="Skapa ett budgetlarm på resursgruppen med budget_amount och budget_email ur deploy/krusgraph.json (tomma = inget görs)")
    mode.add_argument("--backup", action="store_true",
                      help="Exportera registreringstabellens consent-poster till en JSON-fil utan hemligheter (--out; ignoreras av git)")
    parser.add_argument("--workload-host", nargs="?", const=True, default=None, metavar="HOST",
                        help="Med --update: sätt KRUSGRAPH_WORKLOAD_HOST (standard workload.<domain>), skriv DNS-posterna och "
                             "bind värdnamnet med hanterat certifikat när CNAME-posten pekar på appen")
    parser.add_argument("--dry-run", action="store_true",
                        help="Med --update: läs appen och skriv vad som skulle sättas (miljövariabler, DNS-poster); ändrar inget")
    parser.add_argument("--out", type=Path, help="Med --backup: filen att skriva (standard deploy/registration-backup-<datum>.json)")
    parser.add_argument("--from-azure", action="store_true",
                        help="Bygg konfigurationen ur den container-app som redan kör, när deploy/krusgraph.json saknas; "
                             "ensam sparar den filen, med --update (eller --check, --status) körs det steget sedan med den")
    parser.add_argument("--app", help="Med --from-azure: container-appens namn (annars den vars namn innehåller krusgraph)")
    parser.add_argument("--resource-group", help="Med --from-azure: appens resursgrupp")
    parser.add_argument("--overwrite-config", action="store_true", help="Med --from-azure: ersätt en befintlig deploy/krusgraph.json")
    args = parser.parse_args()
    if args.from_azure and (args.plan or args.client_redirects or args.client_registration):
        parser.error("--from-azure läser Azure; --plan, --client-redirects och --client-registration gör inga Azure-anrop.")
    if not args.from_azure and (args.app or args.resource_group or args.overwrite_config):
        parser.error("--app, --resource-group och --overwrite-config hör till --from-azure.")
    try:
        args.app = clean_name(args.app, "--app")
        args.resource_group = clean_name(args.resource_group, "--resource-group")
    except DeploymentError as exc:
        parser.error(str(exc))
    if args.out and not args.backup:
        parser.error("--out hör till --backup.")
    if (args.workload_host or args.dry_run) and not args.update:
        parser.error("--workload-host och --dry-run hör till --update.")
    if not args.from_azure and not args.config.exists():
        print(f"STOPP: {args.config} saknas. Kör med --from-azure för att bygga den ur den körande appen "
              "(bash deploy/krusgraph.sh --from-azure --update), eller utgå från deploy/krusgraph.example.json.", file=sys.stderr)
        sys.exit(1)
    config = {} if args.from_azure else json.loads(args.config.read_text(encoding="utf-8"))
    if args.plan:
        show_plan(config)
        return
    if args.client_redirects:
        print(client_redirects(config), end="")
        return
    if args.client_registration:
        print(client_registration(config), end="")
        return
    az = Azure(config)
    try:
        if args.from_azure:
            config = config_from_azure(az, args.app, args.resource_group)
            save_config(args.config, config, args.overwrite_config)
            az.config = config
            if not (args.check or args.status or args.bind_domain or args.update or args.key_vault
                    or args.doctor or args.budget or args.backup):
                return
        az.check_context()
        if args.check:
            check_entra(az, config)
        elif args.status:
            report(az, config, first_run=False)
        elif args.bind_domain:
            bind_domains(az, config)
        elif args.update:
            update(az, config, keep_settings=args.from_azure, workload_host=args.workload_host, dry_run=args.dry_run)
        elif args.key_vault:
            move_secret_to_key_vault(az, config)
        elif args.log_analytics:
            if not connect_log_analytics(az, config):
                raise DeploymentError("Ange log_analytics_workspace (och log_retention_days) i deploy/krusgraph.json först.")
        elif args.doctor:
            rows = doctor(az, config)
            print(format_rows(rows), end="", flush=True)
            if any(status == "FEL" for _, status, _ in rows):
                raise DeploymentError("Minst en kontroll gav FEL; se tabellen ovan. Inget ändrades.")
        elif args.budget:
            create_budget(az, config)
        elif args.backup:
            out = args.out or Path(__file__).with_name(f"registration-backup-{_date(time.time())}.json")
            backup_registration(az, config, out)
        else:
            deploy(az, config)
    except (DeploymentError, FileNotFoundError) as exc:
        message = str(exc).replace(az.secret, "[hemlighet dold]") if az.secret else str(exc)
        print("\nSTOPP: " + message, file=sys.stderr)
        print("Resurser som redan skapats finns kvar. Spara felmeddelandet; samma paket kan köras igen.", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        print("\nAvbrutet. Redan skapade Azure-resurser finns kvar.", file=sys.stderr)
        sys.exit(130)
    finally:
        az.secret = ""


if __name__ == "__main__":
    main()
