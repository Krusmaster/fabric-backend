"""Remote MCP server (Streamable HTTP): your Fabric tables, with keys, relationships and rules,
for Claude, Cursor and Lovable.

    fabric-backend-server                      # http://0.0.0.0:8000/mcp
    FABRIC_TENANT_ID / FABRIC_CLIENT_ID / FABRIC_CLIENT_SECRET   a service principal with access to the workspaces

Authentication, in order:
  0. Entra sign-in (when MCP_PUBLIC_URL / ENTRA_CLIENT_ID / ENTRA_CLIENT_SECRET are set) — the directory path:
     each user signs in with their own work account, the server validates the token and exchanges it
     on-behalf-of for Fabric and SQL tokens. Unauthenticated calls get the 401 Claude needs. See entra.py.
  1. `Authorization: Bearer <token>` on the request — a Fabric API token (audience api.fabric.microsoft.com);
     `X-Fabric-SQL-Token` carries the SQL analytics endpoint token (audience database.windows.net) when the
     caller has one. This is what an OAuth front (Entra on-behalf-of) will supply.
  2. Otherwise the server's own service principal mints both tokens (client credentials). This is the
     "custom connection" model Lovable's Fabric connector uses: one principal, no per-user identity.
The server keeps no table contents and no query results. What it does keep (usage records, sign-in state, decisions
where an operator switches them on) is listed in page_templates/PRIVACY.md.

Tools (all annotated for the Claude directory): fifty, from start to directlake_move_draft; docs page
/docs lists them. Around every tool: fair-use limits (limits.py), anonymous usage counts (usage.py) and the dormant paid-plan
check (entitlements.py).
"""
from __future__ import annotations

from .hardening_c import next_page as _next_page  # SEC4c: KRUSGRAPH_PAGE_HOST, off by default

import contextlib
import contextvars
import inspect
import json
import re

import requests
import os
import time

from .infer import check_tables, plan as make_plan
from .schema import Schema
from .graphql import definition
from .deploy import FABRIC, deploy, connection_card, find_item_by_name, source_for, SOURCE_ITEM_TYPES, ENDPOINT_ITEM_ROUTES
from .rayfin import rayfin_files
from . import ontology as _ontology
from . import rule_ids as _rule_ids                               # RULES2: rule ranges read from infer.RULES
from . import plain_states as _plain_states                       # WORD2: KRUSGRAPH_PLAIN_STATES, shown words only
from . import tool_result as _tool_result                         # MCPERR1: isError and progress, both off by default
from .deploy import create_ontology as _create_ontology
from .errors import HINTS, SchemaEmpty, TimeLimit, _fabric_body, capacity_answer, classify_http, safe
from .errors import note_schema as _note_schema
from . import evidence as _evidence
from . import semantic_model as _semantic_model, paths as _paths, dictionary as _dictionary, dbt as _dbt, quality_suites as _quality, drift as _drift
from . import views as _views, data_agent as _data_agent, app_starter as _app_starter, graphs as _graphs, readiness as _readiness
from . import lineage as _lineage, compact as _compact, sap_pack as _sap_pack
from . import security_roles as _security_roles                   # BL46: role candidates in the model dry run
from . import coverage as _coverage
from . import draft_totals as _draft_totals                       # DRAFTSUM1: KRUSGRAPH_TRUE_TOTALS in the other drafts
from . import multi_schema as _multi_schema  # SM5: a plan over several schemas of one item
from . import refused_names as _refused_names  # HARDEN1: tables and columns left out for their names
from . import perf1 as _perf1  # PERF1: one source lookup and one SQL connection per workload request
from . import combine as _combine  # SM7: several sources in one data product, matched by rules with counts
from . import domains as _domains
from . import product_about as _product_about  # DPO1: the owner's About section in a data agent's instructions
from . import limits as _limits, usage as _usage, entitlements as _entitlements
from . import usage_metrics as _usage_metrics  # UM1: anonymous daily counts for /metrics
from . import activity as _activity  # RT1: four activity days per tenant, and the operator's list (/admin/customers)
from . import onboarding_funnel as _onboarding  # ONB1: the onboarding funnel per tenant (off by default)
from . import org_log as _org_log  # ORGLOG1: which organisations have used Krusgraph (off by default)
from . import billing as _billing
from . import invoice_entitlements as _invoices          # INV1: an invoiced organisation answers as subscribed
from . import demo_capacity as _demo_capacity  # CA1: the demo capacity on demand, off unless KRUSGRAPH_DEMO_CAPACITY_ID is set
from .deploy import create_semantic_model as _create_semantic_model
from . import ignite as _ignite  # IGF1: three Ignite 2026 additions, off unless KRUSGRAPH_IGNITE is on
from . import ai_reach as _ai_reach  # COPREAD1: who can ask AI about a semantic model, off unless KRUSGRAPH_AI_REACH is on
from . import direct_lake as _direct_lake  # DLK1: "Is it still Direct Lake?", off unless KRUSGRAPH_DLK1 is on
from . import draft_subset as _draft_subset                       # LEFT1: a model draft over one answer's limit
from . import table_gap as _table_gap  # TBL1: tables the SQL analytics endpoint does not show yet, and the explicit sync
from . import key_constraints as _key_constraints  # FK1: keys for the data agent as a T-SQL draft, off unless KRUSGRAPH_FK1 is on
from . import time_links as _time_links  # IOT1: a link through a machine and a time, off unless KRUSGRAPH_TIME_LINKS is on
from . import late_payers as _late_payers  # DSO1: who pays late and who to call first, off unless KRUSGRAPH_LATE_PAYERS is on
from . import counting_notebooks as _counting  # VALUE2: three counting notebooks, each off unless its own switch is on
from . import link_evidence as _link_evidence  # EVID1: joins observed in views, and a trail per link, off unless KRUSGRAPH_LINK_EVIDENCE is on
from .deploy import answer_by as _answer_by  # noqa: E402  (n227: a Create answers before the host stops waiting)
from .deploy import find_item as _find_item
from . import report as _report
from .platforms import fabric as _fabric

try:
    from mcp.server.mcpserver import MCPServer, Context
    from mcp.types import ToolAnnotations
except ImportError as e:  # pragma: no cover
    raise SystemExit("pip install 'fabric-backend[server] @ git+https://github.com/Krusmaster/fabric-backend'") from e

FABRIC_SCOPE = "https://api.fabric.microsoft.com/.default"
SQL_SCOPE = "https://database.windows.net/.default"
POWERBI_SCOPE = "https://analysis.windows.net/powerbi/api/.default"     # n229: refresh history, DAX queries, one refresh
# W4 (the founder's tenant test, 24 November 2026: the refresh history answered HTTP 401): the two Power BI reads ask for the
# delegated permission they need by name, Dataset.Read.All, and fall back to .default (a consented
# Dataset.ReadWrite.All reads too). Without either, verify_build answers kind consent naming Dataset.Read.All.
POWERBI_READ_SCOPE = "https://analysis.windows.net/powerbi/api/Dataset.Read.All"
POWERBI = "https://api.powerbi.com/v1.0/myorg"

from .discovery import package_version as _package_version  # noqa: E402
from . import tool_status as _tool_status  # noqa: E402
from . import tool_params as _p  # noqa: E402
from . import mcp_apps as _mcp_apps  # noqa: E402  (n119: off unless KRUSGRAPH_MCP_APPS=1)
from . import flow_state as _flow_state  # noqa: E402  (WB15: the guided path's shared state)
from . import switches as _switches  # noqa: E402  (n123: both off unless the operator sets them)
from . import mcp_apps_review as _mcp_apps_review  # noqa: E402  (n124: same flag)
from . import mcp_apps_build as _mcp_apps_build  # noqa: E402  (n169: same flag)
from . import mcp_apps_pictures as _pictures  # noqa: E402  (n170: the cards' pictures; keeps nothing unless a card listens)
from . import mcp_apps_words as _mcp_apps_words  # noqa: E402  (n172: the cards' words; computed only while a card listens)
from . import mcp_apps_next as _mcp_apps_next  # noqa: E402  (n218: next steps and the check rows; only while a card listens)
from . import start_flow as _start_flow  # noqa: E402  (n219: Start Krusgraph)
from . import after_create as _after_create, verify_build as _verify  # noqa: E402  (n229: next steps, the gate, the verifier)
from . import model_binding as _model_binding  # noqa: E402  (BIND1: does the model point where you think; KRUSGRAPH_BIND1)
from . import confirm_writes as _confirm_writes  # noqa: E402  (CONFIRM1: a yes before a write; KRUSGRAPH_CONFIRM_WRITES)
from . import directory as _directory  # noqa: E402  (DIR1: answers describe options, and are bounded in size)
from . import tool_listing as _tool_listing  # noqa: E402  (SM4: about 15 tools listed by default)

def _migration_sentence() -> str:
    """MIGHOST1: with KRUSGRAPH_MIGRATION_TOOLS=1 the instructions name migration_plan and migration_compare; off, ''."""
    from . import migration_tools as _mt
    return (" " + _mt.SENTENCE) if _mt.on() else ""


# DIR1 (20 Nov 2026): the instructions describe the server, its tools and their order as facts. They tell the model
# nothing about how to behave (claude.com/docs/connectors/building/review-criteria, "Avoid prompt-injection patterns").
mcp = MCPServer("fabric-backend", version=_package_version(), extensions=_mcp_apps.extensions(), instructions=(
    "Krusgraph reads tables in Microsoft Fabric (lakehouse, warehouse, SQL database, mirrored database), infers their "
    "keys and relationships by fixed rules, checks them against the rows, and builds Fabric items from that plan: an API "
    "for GraphQL, a Power BI semantic model and report, a Fabric IQ ontology, T-SQL views, silver and gold notebooks with a "
    "pipeline, and a Fabric data agent. It runs with the signed-in user's own Microsoft sign-in and permissions. "
    "Start Krusgraph (the start tool, also the prompt of that name) is a guided path for a first or vague message "
    "('start', 'start Krusgraph', 'help', 'what can you do', 'check my data', 'help me with my SAP data in Fabric'): "
    "workspace, source, schema, map, check, decisions, doubled totals, dry run, and creating only after the user confirms "
    "the names; each start answer holds one step, its choices and a Coach block with the step in plain words and the "
    "possible next step. A user without Fabric data can see the path on the synthetic shop sample (start with sample=true). "
    "The usual order of the tools: list_workspaces, list_sources (start reads the same names itself), plan_backend (proposes keys and relationships; nothing "
    "is deployed), validate_plan (counts keys and references against the rows; create_backend does not run it), then a "
    "creating tool. sample_rows shows a few rows when a column's meaning is unclear; describe_backend gives the exact "
    "field names for query_graphql. Every inferred key or relationship carries the rule that produced it (" + _rule_ids.every("-") + ", "
    "or \"SAP pack\" for SAP tables such as VBAK/VBAP: the SAP pack is Krusgraph's list of known SAP keys and links; "
    "sap_pack_draft shows what it recognises and what is missing); ambiguous columns are reported, never guessed. "
    "Drafts from the same plan create nothing: semantic_model_draft (TMDL, Direct Lake), semantic_view_draft (YAML for a "
    "lakehouse's semantic view, preview), ontology_draft, join_path (how "
    "two tables connect, with the SQL), data_dictionary (hand-over documentation), dbt_schema, gold_views_draft, "
    "silver_notebook_draft, drift_monitor_draft, export_item_definitions (Fabric's Git format), analyze_schema (table "
    "roles, subject areas), suggest_relationships (candidate links counted against the data), plan_drift (what a re-run "
    "of create_backend on an existing API would change), lineage (what builds on a source's tables) and review_plan "
    "(the plan, the decisions and the checks as a file for the user's own repository). "
    "The creating tools (create_backend, create_semantic_model, create_report, create_ontology, create_views, "
    "create_data_agent, create_silver_notebook, create_gold_views, create_pipeline, create_drift_monitor, "
    "publish_catalog) answer with a dry run of what they would create, and change Fabric only with dry_run=false; none "
    "deletes an item. A create that answered started (kind timeout) was sent once; the same tool with check set reads how "
    "it went. After a create that succeeded, the answer's next_steps list what the data product still lacks, in order, "
    "and already_built what exists. verify_build reads back what was built and compares it with the dry run, by rules, not "
    "by AI. A dry run with a gate states why the build would be of little use and which step comes first. Creating a "
    "semantic model, ontology, data agent, notebook or pipeline needs a permission the operator may not have granted; "
    "without it the tool answers kind consent naming the scope, and the dry run still works. app_starter and "
    "app_readiness cover an app on a created API. Columns that look like personal data by name are masked in sample_rows "
    "and left out of drafted queries and gold views unless show_personal_data=true. Krusgraph is independent and works "
    "next to Microsoft's own Fabric MCP servers; it is the part that works out how the tables relate and builds from "
    "that plan. A call that cannot be completed answers with error (plain words), kind (a stable code such as "
    "not_found, no_access, capacity, sign_in, consent, schema_not_found, timeout, rate_limited with retry_after) and hint "
    "(what fixes it). Words: \"check shop\", \"run a check\" or \"check the keys\" mean validate_plan on that schema "
    "(plan_backend makes the plan when there is none yet); app_readiness is for an API for GraphQL or what an app needs. "
    "A word that could be a schema, a source or an API is ambiguous until the user says which. Shared parameters: "
    "workspace (list_workspaces), source (list_sources) and api take a name or an id; confirmed lists relationships the "
    "user confirmed and is not an approval flag (an entry has source, source_cols, target, target_cols and optional "
    "field_name and reverse_name); tables narrows what is shown or included while the plan is still made from the whole "
    "schema. "
    + _mcp_apps_next.AFTER_RESULT + " "
    + _tool_status.instructions_sentence() + " " + _switches.SENTENCE + " " + _tool_listing.sentence()
    + _migration_sentence()))


# ------------------------------------------------------------------ auth ---------------------

_WORKLOAD_TOKENS = contextvars.ContextVar("krusgraph_workload_tokens", default=None)


@contextlib.contextmanager
def workload_tokens(tokens):
    """n166: inside this block every Fabric and SQL token comes from `tokens` (the Fabric workload's on-behalf-of
    exchange, workload_api.py) instead of the MCP request. Outside it, and for every MCP call, nothing changes."""
    mark = _WORKLOAD_TOKENS.set(tokens)
    try:
        yield
    finally:
        _WORKLOAD_TOKENS.reset(mark)


_PLAN_SCOPE = contextvars.ContextVar("krusgraph_plan_scope", default=None)
# APPDL1: the most characters of one draft while /app makes it a file to download (guided_drafts.py); None for every
# other call, where a draft stays within MAX_RESULT_CHARS as before.
DRAFT_CHARS: contextvars.ContextVar = contextvars.ContextVar("krusgraph_draft_chars", default=None)
# SCAN2: the checked repo_hints of a plan_backend or validate_plan call (repo_hints.parse_hints), set only while that call
# runs and only with KRUSGRAPH_REPO_HINTS on. None for every other call: the plan is made exactly as before.
REPO_HINTS = contextvars.ContextVar("krusgraph_repo_hints", default=None)
# n185: the Model editor's create_pipeline call: no wait for the run (the editor reads it on its own, so no other card
# waits) and the schedule ids outputs.json records as Krusgraph's. None for an MCP call: wait up to two minutes.
PIPELINE_JOBS = contextvars.ContextVar("krusgraph_pipeline_jobs", default=None)
# DPM1: set by the Krusgraph item's build when it has gold views and a semantic model ({silver_schema, gold_schema,
# target_lakehouse, gold_lakehouse}): the gold notebook adds the dimension views, and the model reads the gold views,
# grouped by data product (semantic_model.draft_on_gold). Not a tool argument: the tools' signatures stay as they are.
MODEL_ON_GOLD = contextvars.ContextVar("krusgraph_model_on_gold", default=None)
# LC1: a dict while /app's caretaker makes an update's dry run: the notebook texts a dry run built, by name, kept before an
# answer leaves a long one out (MAX_RESULT_CHARS), so the dry run can show each notebook's change against Fabric now
NOTEBOOK_TEXTS = contextvars.ContextVar("krusgraph_notebook_texts", default=None)


def _keep_texts(notebooks) -> None:
    kept = NOTEBOOK_TEXTS.get()
    if kept is None:
        return
    for n in notebooks or []:
        if isinstance(n, dict) and isinstance(n.get("content"), str) and n.get("name"):
            kept[str(n["name"])] = n["content"]
# MLC2: set by the Krusgraph item's build (and its verify) when the person accepted links between the systems of a plan
# over several schemas and the build has a gold step: the review's accepted matches ({"matches", "gold_schema"}). The gold
# notebook then builds the shared customer (cross_match.build_spec), the model on gold relates the re-keyed order tables
# to dim_customer, and the ontology binds Customer and the order tables to the conformed gold. None: each system apart.
SHARED_CUSTOMER = contextvars.ContextVar("krusgraph_shared_customer", default=None)
# DL1: set by the Krusgraph item's build when the person accepted links between two systems' documents (document_links.py):
# {"links", "gold_schema"}. The gold notebook then builds one bridge table per accepted link (document_links.build_spec),
# nothing else: no relationship of the plan, no measure across it. None: no bridge.
DOCUMENT_LINKS = contextvars.ContextVar("krusgraph_document_links", default=None)


@contextlib.contextmanager
def plan_scope(adjust):
    """n174: inside this block every plan a tool makes (_hosted_plan) goes through `adjust` (the Fabric workload's
    review: what the person rejected is left out), and _plan's answers are kept for the block, so a build of several
    outputs reads the lakehouse once. Outside it, and for every MCP call, nothing changes."""
    mark = _PLAN_SCOPE.set({"adjust": adjust, "memo": {}})
    try:
        yield
    finally:
        _PLAN_SCOPE.reset(mark)


class Auth:
    """Tokens for the two audiences the server talks to. Request headers win; else client credentials."""

    def __init__(self) -> None:
        self.tenant = os.environ.get("FABRIC_TENANT_ID")
        self.client = os.environ.get("FABRIC_CLIENT_ID")
        self.secret = os.environ.get("FABRIC_CLIENT_SECRET")
        self._cache: dict[str, tuple[str, float]] = {}
        from .entra import EntraConfig
        from . import self_host as _self_host            # SELFHOST1: single-tenant mode narrows the allowed tenants
        self.entra = _self_host.entra_config(_self_host.read_sign_in(EntraConfig.from_env))   # SELFHOST5: names what is missing
        self._validator = self._obo = None

    @property
    def validator(self):
        if self._validator is None:
            from .entra import Validator
            from . import self_host as _self_host        # SELFHOST1: single-tenant mode refuses every other tenant
            self._validator = _self_host.validator(Validator(self.entra))
        return self._validator

    @property
    def obo(self):
        if self._obo is None:
            from .entra import OnBehalfOf
            self._obo = OnBehalfOf(self.entra)
        return self._obo

    @staticmethod
    def _bearer(ctx) -> str | None:
        h = (ctx.headers if ctx is not None else {}) or {}
        a = h.get("authorization") or h.get("Authorization") or ""
        return a[7:].strip() if a.lower().startswith("bearer ") else None

    def _user_token(self, ctx, scope: str) -> str:
        """Entra mode: the request's token is for *this app*; exchange it for the downstream audience."""
        tok = self._bearer(ctx)
        if not tok:
            raise PermissionError("sign-in required")
        claims = self.validator.validate(tok)
        return self.obo.token(tok, claims["tid"], scope)

    def _client_credentials(self, scope: str) -> str:
        if not (self.tenant and self.client and self.secret):
            raise RuntimeError("no bearer token on the request and no FABRIC_TENANT_ID/CLIENT_ID/CLIENT_SECRET on the server")
        tok, exp = self._cache.get(scope, (None, 0.0))
        if tok and exp - 60 > time.time():
            return tok
        import requests
        r = requests.post(f"https://login.microsoftonline.com/{self.tenant}/oauth2/v2.0/token", timeout=30, data={
            "grant_type": "client_credentials", "client_id": self.client, "client_secret": self.secret, "scope": scope})
        r.raise_for_status()
        body = r.json()
        self._cache[scope] = (body["access_token"], time.time() + int(body.get("expires_in", 3600)))
        return body["access_token"]

    def fabric(self, ctx: Context | None) -> str:
        if (w := _WORKLOAD_TOKENS.get()) is not None:
            return w.fabric()
        if self.entra:
            return self._user_token(ctx, FABRIC_SCOPE)
        tok = self._bearer(ctx)
        return tok if tok else self._client_credentials(FABRIC_SCOPE)

    def sql(self, ctx: Context | None) -> str:
        if (w := _WORKLOAD_TOKENS.get()) is not None:
            return w.sql()
        if self.entra:
            return self._user_token(ctx, SQL_SCOPE)
        h = (ctx.headers if ctx is not None else {}) or {}
        t = h.get("x-fabric-sql-token") or h.get("X-Fabric-SQL-Token")
        return t.strip() if t else self._client_credentials(SQL_SCOPE)


    def onelake(self, ctx: Context | None) -> str | None:
        """CSN2: a token for OneLake's DFS API (Azure Storage audience), to read CSN files in the lakehouse's Files as
        the signed-in user: the workload's own exchange inside a workload request; in Entra mode the on-behalf-of
        exchange (the app needs Azure Storage user_impersonation); else only an X-OneLake-Token header, never the
        server's own credentials. None when there is none."""
        from .csn_onelake import STORAGE_SCOPE
        if (w := _WORKLOAD_TOKENS.get()) is not None:
            return w.onelake() if hasattr(w, "onelake") else None
        if self.entra:
            return self._user_token(ctx, STORAGE_SCOPE)
        h = (ctx.headers if ctx is not None else {}) or {}
        t = h.get("x-onelake-token") or h.get("X-OneLake-Token")
        return t.strip() if t else None

    def powerbi(self, ctx: Context | None, read: bool = False) -> str:
        """n229: a token for the Power BI REST API (a model's refresh history and its DAX queries, verify_build; one
        refresh, create_semantic_model refresh=true). The workload's own exchange inside a workload request; in Entra
        mode the same on-behalf-of exchange as fabric() for the Power BI audience; else the request's bearer, or client
        credentials. A caller treats a failure as "not read", never as a pass."""
        if (w := _WORKLOAD_TOKENS.get()) is not None:
            return w.powerbi()
        if self.entra:
            if read:                                       # W4: Dataset.Read.All by name, else what .default carries
                from .entra import TokenError
                try:
                    return self._user_token(ctx, POWERBI_READ_SCOPE)
                except TokenError:
                    pass
            return self._user_token(ctx, POWERBI_SCOPE)
        tok = self._bearer(ctx)
        return tok if tok else self._client_credentials(POWERBI_SCOPE)


auth = Auth()


def _headers(ctx) -> dict:
    return {"Authorization": f"Bearer {auth.fabric(ctx)}", "Content-Type": "application/json"}


# ------------------------------------------------------------------ fabric helpers -----------
# Reading Fabric and opening the SQL endpoint is the Fabric adapter's (platforms/fabric.py). These wrappers keep the
# names the tools (and the tests) use, and pass the server's own patchable readers in.

_GUID = _fabric.GUID
LOGIN_TIMEOUT = _fabric.LOGIN_TIMEOUT      # seconds to log in to the SQL analytics endpoint
QUERY_TIMEOUT = _fabric.QUERY_TIMEOUT      # seconds per metadata query


def _workspaces(headers: dict) -> list[dict]:
    """Every workspace the signed-in account can see: id, name, type, capacity."""
    return _fabric.workspaces(headers)


def _workspace_id(workspace: str, headers: dict) -> str:
    """Tools take a workspace id or its display name; a name is looked up (case does not matter)."""
    return _fabric.workspace_id(workspace, headers, _workspaces)


def _workspace_id_ctx(workspace: str, ctx) -> str:
    """n169: the workspace's id for the card's "Open in Fabric" address."""
    return _workspace_id(workspace, _headers(ctx))


def _item_names(workspace: str, ctx) -> list[str]:
    """n169: the display names of every item in the workspace, any type, so a suggested name is never one taken.
    Raises when the list cannot be read; the card then offers no name (mcp_apps_build.with_actions)."""
    import requests
    headers = _headers(ctx)
    url, names = f"{FABRIC}/v1/workspaces/{_workspace_id(workspace, headers)}/items", []
    while url:
        r = requests.get(url, headers=headers, timeout=30)
        r.raise_for_status()
        body = r.json()
        names += [it["displayName"] for it in body.get("value", []) if it.get("displayName")]
        url = _next_page(body, url)
    return names


def _resolve_source(workspace: str, source: str, headers: dict) -> dict:
    """Lakehouse / warehouse / SQL database by name or id → item dict with sql endpoint host. PERF1: once per workload
    request for the same arguments and sign-in (perf1.source); outside a workload request, as before."""
    return _perf1.source(workspace, source, headers, lambda w, n, h: _fabric.resolve_source(w, n, h, find_item_by_name))


def _execute_factory(item: dict, sql_token: str):
    """DB-API over the SQL analytics endpoint with an Entra access token (ODBC Driver 18). PERF1: inside a workload
    request one connection per endpoint and token, given back on close() (perf1.connection); else a new one, as before."""
    return _perf1.connection(item, sql_token, lambda: _fabric.connect(item, sql_token, LOGIN_TIMEOUT, QUERY_TIMEOUT))


R5_SAMPLE, R5_MAX_QUERIES = 200, 20        # R5: the first 200 distinct values of a candidate column, at most 20 counting queries


def _lakehouse_csn(workspace_id: str, item: dict, ctx, csn_path: str | None = None):
    """CSN2: the CSN files in the lakehouse's Files (csn_onelake.find): Files/krusgraph/csn/ by default, or csn_path.
    Read-only, as the signed-in user, in this call only; nothing is kept or logged but counts. None when there is
    nothing to say (no lakehouse, the default folder switched off or absent, no OneLake sign-in for the default folder).
    A failure here never fails the plan: the plan is then made without the CSN, and an asked-for path says why."""
    from . import csn_onelake as _co
    given = bool((csn_path or "").strip())
    try:
        target = _co.clean_path(csn_path)
    except ValueError as e:
        raise _p_error(str(e)) from None
    if not given and not _co.enabled():
        return None
    if item.get("type") not in _co.LAKEHOUSE_TYPES:
        return _co.Found(target, given, not_read={"kind": "not_a_lakehouse", "why": f"a {item.get('type')} has no Files area",
                                                  "hint": "Upload the CSN file to a lakehouse's Files and plan that lakehouse."}) if given else None
    try:
        token = auth.onelake(ctx)
    except Exception as e:  # noqa: BLE001 — no OneLake sign-in: the plan goes on without the CSN
        token, why = None, type(e).__name__
    else:
        why = "no OneLake sign-in on this call"
    if not token:
        return _co.Found(target, given, not_read={"kind": "no_sign_in", "why": why, "hint": _co._hint("denied")}) if given else None
    try:
        found = _co.find(_co.OneLake(workspace_id, item["id"], token), csn_path)
    except Exception as e:  # noqa: BLE001 — a network failure reading Files never fails the plan
        found = _co.Found(target, given, not_read={"kind": "error", "why": f"OneLake could not be read ({type(e).__name__})",
                                                   "hint": _co._hint("error")})
    import logging
    logging.getLogger("krusgraph.csn").info("csn_onelake files_used=%d skipped=%d not_read=%s given=%s", len(found.used), len(found.skipped),
             (found.not_read or {}).get("kind"), given)
    return found


def _lakehouse_unused(workspace_id: str, item: dict, ctx):
    """MK2 (I-47): the lists of unused measures and columns in the lakehouse's Files (unused_objects.find), by default
    Files/krusgraph/unused/, found the way CSN files are (_lakehouse_csn). Read-only, as the signed-in user, in this call
    only; only counts are logged. None when there is nothing to read (not a lakehouse, switched off, no OneLake sign-in,
    a failure): the plan is then made as before."""
    from . import csn_onelake as _co, unused_objects as _uo
    if not _uo.enabled() or item.get("type") not in _co.LAKEHOUSE_TYPES:
        return None
    try:
        token = auth.onelake(ctx)
    except Exception:  # noqa: BLE001 - no OneLake sign-in: the plan goes on without the list
        token = None
    if not token:
        return None
    try:
        found = _uo.find(_co.OneLake(workspace_id, item["id"], token))
    except Exception:  # noqa: BLE001 - a network failure reading Files never fails the plan
        return None
    import logging
    logging.getLogger("krusgraph.unused").info("unused_objects files_used=%d rows=%d skipped=%d", len(found.used),
                                                len(found.entries), len(found.skipped))
    return found


def _p_error(msg: str):
    from .infer import PlanInputError
    return PlanInputError(msg)


def _attach_csn(execute, found, unused=None) -> None:
    try:
        execute.csn_found = found
        execute.unused_found = unused                      # MK2: the unused-objects lists, which _hosted_plan proposes
    except AttributeError:
        pass


def _hosted_plan(s, keys, confirmed, execute):
    """The one way the hosted tools make a plan (n87): the names rules and R5, which counts the code and role columns
    the names left unlinked over the call's open connection, bounded by R5_SAMPLE and R5_MAX_QUERIES. Every tool that
    builds on the plan sees the same relationships as plan_backend. Nothing is kept between calls: the counting runs
    again on every call, over the connection the call opened and closes."""
    from . import propose                                      # F2: keys counted in this call, K6 and R6 from the rows
    n = propose.max_queries()
    from . import csn_onelake, unused_objects as _uo
    confirmed, leave = _uo.split_confirmed(confirmed)          # MK2: {"leave_out": ...} confirms leaving listed objects out
    confirmed, _ = _time_links.split_confirmed(confirmed)      # IOT1: {"time": ...} is no key relationship (KRUSGRAPH_TIME_LINKS)
    found = getattr(execute, "csn_found", None)

    def make(sch, k, c, **kw):                                 # CSN2 first
        return csn_onelake.plan_with(sch, found, make_plan, k, c, **kw)
    kw = dict(execute=execute, sample=R5_SAMPLE, max_queries=R5_MAX_QUERIES, profile=n > 0, profile_queries=n)
    hints = REPO_HINTS.get()
    if hints:                                                  # SCAN2: the repo's declarations, below CSN, above the pack
        from . import repo_hints as _repo
        p = _repo.plan_with(s, hints, make, keys, confirmed, **kw)
    else:
        p = make(s, keys, confirmed, **kw)
    scope = _PLAN_SCOPE.get()                                  # n174: the workload's review applied (plan_scope)
    p = scope["adjust"](p) if scope else p
    return _uo.apply(p, getattr(execute, "unused_found", None), leave)   # MK2: proposed, refused, or left out when confirmed


def _within_call(execute):
    """The connection with its answers remembered for this call only, so two plans in one call (review_plan's plan and
    its base) count R5 once. Dropped when the call ends."""
    seen: dict = {}

    def run(sql, *a, **k):
        if a or k:
            return execute(sql, *a, **k)
        if sql not in seen:
            seen[sql] = list(execute(sql))
        return seen[sql]
    run.remembers = lambda sql: sql in seen                    # PERF1: what this call already answered
    for name in ("close", "source_item", "dialect", "csn_found", "unused_found"):
        if hasattr(execute, name):
            try:
                setattr(run, name, getattr(execute, name))
            except AttributeError:
                pass
    return run


def _plan(workspace: str, source: str, schema: str, keys, confirmed, ctx, rows: bool = True, csn_path: str | None = None):
    """The plan of a source, R5 included (_hosted_plan), over a connection that does not outlive the call. `rows` is
    kept for callers that still pass it; every plan counts R5."""
    scope = _PLAN_SCOPE.get()
    if scope is not None:                                      # n174: one read per distinct question within a workload build
        memo_key = json.dumps([workspace, source, schema, keys, confirmed] + ([csn_path] if csn_path else [])
                              + ([REPO_HINTS.get()] if REPO_HINTS.get() else []), sort_keys=True, default=str)
        if memo_key not in scope["memo"]:
            scope["memo"][memo_key] = _plan_read(workspace, source, schema, keys, confirmed, ctx, **({"csn_path": csn_path} if csn_path else {}))
            exact = scope["memo"][memo_key][0].schema.schema                # n175: the build's later calls use the exact name
            scope["memo"].setdefault(json.dumps([workspace, source, exact, keys, confirmed], sort_keys=True, default=str),
                                     scope["memo"][memo_key])
        else:
            _note_schema(schema, scope["memo"][memo_key][0].schema.schema)
            _refused_names.note(scope["memo"][memo_key][0].schema.left_out)     # HARDEN1
        return scope["memo"][memo_key]
    return _plan_read(workspace, source, schema, keys, confirmed, ctx, **({"csn_path": csn_path} if csn_path else {}))


# TBL1: the table names the last metadata read of this call saw through the SQL analytics endpoint (_plan_read), so
# plan_backend can compare them with Fabric's own list without reading again. None until a read has happened.
_SEEN_TABLES: contextvars.ContextVar = contextvars.ContextVar("krusgraph_seen_tables", default=None)
# SEE2 (endpoint_cases.py, KRUSGRAPH_SEE2): a Fabric SQL database's mirroring list, read on that same connection. None
# when the switch is off, the source is not a SQL database, or no read has happened.
_SEE2_FEED: contextvars.ContextVar = contextvars.ContextVar("krusgraph_see2_feed", default=None)


def _see2_feed(item: dict, execute) -> None:
    """SEE2 case 3: with KRUSGRAPH_SEE2 on and a SQL database as the source, sp_help_change_feed on the read's own
    connection (read-only, never raises). Otherwise nothing is read and nothing is set."""
    _SEE2_FEED.set(None)
    from . import endpoint_cases as _see2
    if _see2.on() and (item or {}).get("type") == "SQLDatabase":
        _SEE2_FEED.set(_see2.read_feed(execute))


def _plan_read(workspace: str, source: str, schema: str, keys, confirmed, ctx, csn_path: str | None = None):
    headers = _headers(ctx)
    workspace = _workspace_id(workspace, headers)
    item = _resolve_source(workspace, source, headers)
    found = _lakehouse_csn(workspace, item, ctx, csn_path)                 # CSN2: before the SQL connection opens
    unused = _lakehouse_unused(workspace, item, ctx)                       # MK2
    execute = _execute_factory(item, auth.sql(ctx))
    _attach_csn(execute, found, unused)
    try:
        s = _multi_schema.read(_fabric.PLATFORM.read_schema, execute, schema)   # SM5: "sap+crm" reads both
        _SEEN_TABLES.set([t.name for t in s])                                # TBL1: what the SQL endpoint showed
        _see2_feed(item, execute)                                            # SEE2: nothing with the switch off
        if len(s) == 0:
            raise SchemaEmpty(f"Schema {schema!r} has no tables in {source!r} (workspace {workspace}); it may not exist in this source.")
        _note_schema(schema, s.schema)                                     # n175: "Shop" typed, "shop" read and queried
        p = _hosted_plan(s, keys, confirmed, execute)
    finally:
        getattr(execute, "close", lambda: None)()                          # the connection does not outlive the call
    return p, item, headers


# ------------------------------------------------------------------ tools --------------------

RO = ToolAnnotations(read_only_hint=True, destructive_hint=False, open_world_hint=True)
WRITE = ToolAnnotations(read_only_hint=False, destructive_hint=True, idempotent_hint=True, open_world_hint=True)   # the creating tools: dry run by default, never delete


limiter = _limits.Limiter.from_env()          # None when KRUSGRAPH_RATE_LIMITS=0; applies only to signed-in (Entra) calls


def _identity(ctx) -> dict | None:
    """oid and tid of the signed-in user on this call, from the token the 401 guard accepted; None outside Entra mode
    or without a valid token (the tool itself then answers sign_in, as before)."""
    if not auth.entra:
        return None
    tok = Auth._bearer(ctx)
    if not tok:
        return None
    try:
        claims = auth.validator.validate(tok)
    except Exception:  # noqa: BLE001 — not ours to answer here; the tool's own sign-in check does
        return None
    return {"oid": claims.get("oid") or claims.get("sub"), "tid": claims.get("tid")}


def _demo_capacity_call(fn, name: str, sig, args, kwargs, dry_run):
    """CA1: the tool, around which demo_capacity.py wakes the operator's demo capacity on demand and records its use.
    Off unless KRUSGRAPH_DEMO_CAPACITY_ID is set, and only for a call on one of KRUSGRAPH_DEMO_CAPACITY_WORKSPACES."""
    run = lambda: _with_flow(fn, name, sig, args, kwargs)    # noqa: E731
    if not os.environ.get(_demo_capacity.ENV_ID, "").strip():
        return run()
    try:
        workspace = sig.bind_partial(*args, **kwargs).arguments.get("workspace")
    except TypeError:
        workspace = kwargs.get("workspace")
    return _demo_capacity.around(name, workspace, dry_run is False, run)


def _workload_tenant() -> str | None:
    """APSUB1: the tenant of the Fabric workload's or the /app page's own call (server.workload_tokens), whose tokens
    come from a validated sign-in and its on-behalf-of exchange; None outside such a call."""
    w = _WORKLOAD_TOKENS.get()
    t = getattr(w, "tenant", None) if w is not None else None
    return t if isinstance(t, str) and t else None


def create_gate(name: str, dry_run: bool | None, who: dict | None, product: str = "mcp") -> tuple[dict | None, str | None]:
    """The licence decision of a tool call, as (refusal, notice); (None, None) lets it run. With KRUSGRAPH_TRIAL=1 the
    trial and subscription decision (billing.decide, n213: writing refused after the trial without an active
    subscription, reading never); else with KRUSGRAPH_ENTITLEMENTS=1 the paid-feature check (entitlements.check: an
    entitled tenant or, with KRUSGRAPH_MARKETPLACE=1, an active Marketplace subscription); with neither nothing is
    gated. APSUB1: the /app page asks this same function for its writes (guided_app.write_refusal), so the page and
    the MCP creating tools decide alike. Inside the workload's or /app's own call there is no MCP sign-in on the
    request, so the paid-feature check reads the tenant of that call's tokens (before APSUB1 it read none and refused
    every paid item, a subscriber's too); the trial decision keeps the MCP sign-in's tenant only, as before. INV1: with
    KRUSGRAPH_INVOICES=1 a write by a tenant revoked on the admin page is refused first, whatever else it holds."""
    tid, oid = (who or {}).get("tid"), (who or {}).get("oid")
    if _billing.tool_writes(name, dry_run) and _invoices.revoked(tid or _workload_tenant()):
        # INV1: a revoked tenant is refused before any licence decision (tenant_access's order: revoked, then a
        # subscription, an invoice or a trial), so an active invoiced row never reopens what the operator turned off.
        from . import tenant_access as _ta
        from .workload_api import PILOT_PAGE
        r = _ta.refusal(str(tid or _workload_tenant() or ""), "revoked", "", PILOT_PAGE)
        r["hint"] = r["hint"].replace(" Nothing was read or changed.", " Nothing was created or changed.")
        return r, None
    if _billing.enabled():
        got = _invoices.decide(tid, oid, write=_billing.tool_writes(name, dry_run), product=product)   # INV1: invoices
        return got.get("refusal"), got.get("notice")
    if _entitlements.enabled():
        return _entitlements.check(name, dry_run, tid or _workload_tenant()), None
    return None, None


def _instrumented(fn, name: str):
    """Around every tool: the fair-use limit per user and organisation (limits.py), the paid-feature check when
    KRUSGRAPH_ENTITLEMENTS=1 (entitlements.py), or with KRUSGRAPH_TRIAL=1 instead the trial and subscription decision
    (billing.py, n213: writing refused after the trial, reading never), and one anonymous usage record (usage.py: tool, outcome kind,
    duration, dry run). A refused call answers in the tool's own error format and runs nothing. The signature is
    the tool's own (functools.wraps), so the MCP schema and the ctx injection are unchanged."""
    import functools
    import inspect
    sig = inspect.signature(fn)
    dry_default = sig.parameters["dry_run"].default if "dry_run" in sig.parameters else None

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        start = time.monotonic()
        who = _identity(kwargs.get("ctx"))
        dry_run = None
        if dry_default is not None:
            try:
                dry_run = bool(sig.bind_partial(*args, **kwargs).arguments.get("dry_run", dry_default))
            except TypeError:
                dry_run = bool(dry_default)
        refusal = None
        if who and limiter is not None:
            hit = limiter.check(who.get("oid"), who.get("tid"))
            refusal = _limits.answer(hit) if hit else None
        notice = None
        if refusal is None:                                # n213 / APSUB1: the one licence decision (create_gate)
            refusal, notice = create_gate(name, dry_run, who, product="mcp")
        text = (json.dumps(refusal, indent=2) if refusal is not None
                else _billing.with_notice(_demo_capacity_call(fn, name, sig, args, kwargs, dry_run), notice))
        if dry_run is False and _confirm_writes.held(text):   # CONFIRM1: not confirmed, nothing written: counted as a dry run
            dry_run = True
        if refusal is None:
            text = _card_events(name, sig, args, kwargs, text)     # SC2: what a card's buttons did, said once to Claude
        try:
            if _usage_metrics.enabled():                   # UM1: KRUSGRAPH_METRICS=off counts nothing at all
                outcome = _usage.outcome_of(text)
                _usage.usage.record(name, outcome, time.monotonic() - start, dry_run, (who or {}).get("tid"))
                _usage_metrics.counts.tool_call(name, outcome, (who or {}).get("tid"), (who or {}).get("oid"))
        except Exception:  # noqa: BLE001 — counting must never break a call
            pass
        if refusal is None and _activity.enabled():        # RT1: the day of a check or a Create, per tenant (activity.py)
            try:
                kind = _activity.tool_kind(name, dry_run, _usage.outcome_of(text))
                if kind:
                    _activity.note(_activity_tenant(who), kind)
            except Exception:  # noqa: BLE001 — recording must never break a call
                pass
        if who and who.get("tid"):                          # SU2: the onboarding page's steps, for signed-up tenants only
            try:
                from . import onboarding as _su2_onboarding
                _su2_onboarding.note(who["tid"], "consented")
                if refusal is None and _activity.tool_kind(name, dry_run, _usage.outcome_of(text)) == "create":
                    _su2_onboarding.note(who["tid"], "built")
            except Exception:  # noqa: BLE001 — recording must never break a call
                pass
        if _onboarding.enabled():                          # ONB1: the first day of each onboarding step, per tenant
            try:
                _onboarding.after_call(_activity_tenant(who), name,
                                       refusal is None and _usage.outcome_of(text) == "ok")
            except Exception:  # noqa: BLE001 — recording must never break a call
                pass
        if _org_log.enabled():                             # ORGLOG1: the call in its organisation's row (org_log.py)
            try:
                outcome, (tid, oid) = _usage.outcome_of(text), _org_log_caller(who)
                _org_log.called(tid, oid, outcome, _activity.tool_kind(name, dry_run, outcome) if refusal is None else None)
            except Exception:  # noqa: BLE001 — recording must never break a call
                pass
        return text
    return wrapper


def _activity_tenant(who) -> str | None:
    """RT1: whose day a tool call is: the tenant of the MCP sign-in; inside the /app page's call (AP1) the session's
    tenant. The Fabric workload's own calls carry no `who` and are recorded by their route (workload_api), not here."""
    if who and who.get("tid"):
        return who["tid"]
    w = _WORKLOAD_TOKENS.get()
    if w is not None and isinstance(getattr(w, "who", None), str) and w.who:
        return getattr(w, "tenant", None)
    return None


# ORGLOG1: the request's context for a tool that takes no `ctx` (_known_caller), so its call has an organisation too
_CALL_CTX = contextvars.ContextVar("krusgraph_call_ctx", default=None)


def _known_caller(fn):
    """ORGLOG1: a tool without a `ctx` parameter (the two Qlik drafts) gets no context from the SDK, so _instrumented
    cannot see who called. This form takes `ctx`, which the SDK leaves out of the listed schema, and keeps it for the
    organisation's row alone: the tool, its answer, the limits and the usage record are as before."""
    import functools
    if "ctx" in inspect.signature(fn).parameters:
        return fn
    sig = inspect.signature(fn, eval_str=True)              # the SDK reads the types from this signature

    @functools.wraps(fn)
    def wrapper(*args, ctx=None, **kwargs):
        mark = _CALL_CTX.set(ctx)
        try:
            return fn(*args, **kwargs)
        finally:
            _CALL_CTX.reset(mark)
    wrapper.__signature__ = sig.replace(parameters=[*sig.parameters.values(), inspect.Parameter(
        "ctx", inspect.Parameter.KEYWORD_ONLY, default=None, annotation=Context)])
    wrapper.__annotations__ = {**fn.__annotations__, "ctx": Context}
    return wrapper


def _org_log_caller(who) -> tuple[str | None, str | None]:
    """ORGLOG1: (tenant id, person's object id) of a tool call for org_log.called. The MCP sign-in's; in /app's call the
    session's tenant (its person was counted at the sign-in); (None, None) for a call the Fabric item made, which its
    route counts (its tokens carry the workload's app_id); (NOBODY, None) for a call with no sign-in at all."""
    who = who or _identity(_CALL_CTX.get())
    if who and who.get("tid"):
        return who["tid"], who.get("oid")
    w = _WORKLOAD_TOKENS.get()
    if w is None:
        return _org_log.NOBODY, None
    return (None if hasattr(w, "app_id") else getattr(w, "tenant", None)), None


# SC2: a card's button runs a tool through the host (tools/call); Claude does not see that answer, and the cards may not
# tell it (no ui/update-model-context, docs/MCP-APPS-BUTTONS.md). The cards mark their calls with this _meta key
# (mcp_apps.CALL_JS). A create (or a check) a card ran is kept for the person (flow_state.card_did), and the next answer
# to a call without the mark, Claude's own, says it once under `from_the_card` and forgets it.
CARD_META = "io.krusgraph/from"
CARD_KIND = {"create_semantic_model": "semantic model", "create_ontology": "ontology", "create_backend": "API for GraphQL",
             "create_report": "report", "create_pipeline": "pipeline", "create_data_agent": "data agent",
             "create_views": "views", "create_gold_views": "gold views", "create_silver_notebook": "silver notebook",
             "create_drift_monitor": "drift monitor"}


def _from_card(ctx) -> bool:
    """True when the call came from a card's button: its request's _meta says {"io.krusgraph/from": "card"}."""
    try:
        meta = ctx.request_context.meta if ctx is not None else None
    except Exception:  # noqa: BLE001 - no request (a direct call, a test): not a card
        return False
    if meta is None:
        return False
    return (meta.get(CARD_META) if isinstance(meta, dict) else getattr(meta, CARD_META, None)) == "card"


def _card_lines(name: str, call: dict, data: dict) -> list[str]:
    """What a card's call did, in short lines: a create that succeeded (or was seen by Check status), a create still
    running, and verify_build's verdict per item. A dry run, a refusal and an error did nothing worth saying."""
    if data.get("error"):
        return []
    if name == "verify_build":
        return [f"checked {ln['item']} ({_verify.WORD_OF.get(ln.get('kind'), ln.get('kind'))}): {_plain_states.word(ln.get('state'))}"
                for ln in data.get("lines") or [] if isinstance(ln, dict) and ln.get("item")][:4]
    if name not in CARD_KIND:
        return []
    what = f"{call.get('name') or data.get('name') or 'an item'} ({CARD_KIND[name]})"
    r = data.get("result") if isinstance(data.get("result"), dict) else {}
    if r.get("status") == "Succeeded" and (data.get("dry_run") is False or data.get("checked") is True):
        return [f"created {what}"]
    if isinstance(data.get("started"), dict):
        return [f"started creating {what}, not finished when the card last looked"]
    return []


def _card_events(name: str, sig, args, kwargs, text: str) -> str:
    """SC2: keep what a card's call did; or, on a call that is not a card's, add what the cards did since to the answer
    once (`from_the_card`). Anything that fails here leaves the answer as it was."""
    try:
        call = sig.bind_partial(*args, **kwargs).arguments
        ctx = call.get("ctx")
        if _WORKLOAD_TOKENS.get() is not None:                     # the Fabric workload's own calls: no chat to tell
            return text
        who = _flow_who(ctx)
        if _from_card(ctx):
            try:
                data = json.loads(text)
            except (TypeError, ValueError):
                return text
            for line in _card_lines(name, call, data) if isinstance(data, dict) else []:
                _flow_state.card_did(who, line)
            return text
        lines = _flow_state.card_take(who)
        if not lines:
            return text
        said = {"note": _flow_state.card_note(lines), "events": lines}
        try:
            data = json.loads(text)
        except (TypeError, ValueError):
            data = None
        if isinstance(data, dict):
            return json.dumps({"from_the_card": said, **data}, indent=2, default=str)
        return said["note"] + "\n\n" + text
    except Exception:  # noqa: BLE001 - the answer stands
        return text


def _flow_who(ctx) -> str:
    """WB15: who the guided path's shared state belongs to (flow_state.who_of). AP1: inside the /app page's call the
    session names the person (guided_app.SessionTokens.who); the workload's tokens carry no `who`, so nothing changes there."""
    w = _WORKLOAD_TOKENS.get()
    if w is not None and isinstance(getattr(w, "who", None), str) and w.who:
        return w.who
    try:
        return _flow_state.who_of(_identity(ctx), Auth._bearer(ctx))
    except Exception:  # noqa: BLE001 - no identity: the local state
        return "local"


def _with_flow(fn, name: str, sig, args, kwargs):
    """WB15 (G): a building tool runs on the plan with the decisions made on the path: a rejected link or key is left
    out (plan_scope, as the Fabric workload's review), an accepted link is passed as `confirmed` when the call gave
    none, and the answer says it ("1 relationship left out by your decision"). Any other tool, or a call with no kept
    decision, runs as it is."""
    if name not in _flow_state.BUILD_TOOLS or _PLAN_SCOPE.get() is not None:
        return fn(*args, **kwargs)
    try:
        bound = sig.bind_partial(*args, **kwargs).arguments
    except TypeError:
        return fn(*args, **kwargs)
    who = _flow_who(bound.get("ctx"))
    schema = bound.get("schema") or (sig.parameters["schema"].default if "schema" in sig.parameters else "dbo")
    ws, src = bound.get("workspace"), bound.get("source")
    gone = _flow_state.rejected(who, ws, src, schema)
    links = _flow_state.accepted_links(who, ws, src, schema)
    if not gone and not links:
        return fn(*args, **kwargs)
    if links and "confirmed" in sig.parameters and not bound.get("confirmed") \
            and len(args) <= list(sig.parameters).index("confirmed"):
        kwargs = {**kwargs, "confirmed": links}
    left: list[str] = []

    def adjust(plan):
        kept, out = _flow_state.leave_out(plan, gone)
        for x in out:
            if x not in left:
                left.append(x)
        return kept
    with plan_scope(adjust):
        text = fn(*args, **kwargs)
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        return text
    if not isinstance(data, dict) or data.get("error"):
        return text
    said = _flow_state.note(left, len(links))
    if not said:
        return text
    data["your_decisions"] = {"left_out": left, "accepted": len(links), "note": said[:1].upper() + said[1:] + "."}
    if isinstance(data.get("summary"), str):
        head = data["summary"].rstrip()
        data["summary"] = head + ("" if head.endswith((".", "!", "?")) else ".") + " " + data["your_decisions"]["note"]
    return json.dumps(data, indent=2)


def _directory_bounded(fn, name=None):
    """DIR1: what the host receives from a tool without a card: the same text, with each instruction to call a tool said
    as an option and an answer past directory.ANSWER_MAX folded (directory.py). The module's function is unchanged."""
    import functools
    params = _directory.takes(fn)

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        return _directory.bounded(fn(*args, **kwargs), name, params)
    return wrapper


def _titled_tool(register):
    """The Claude directory reads a tool's name from annotations.title, not only from the tool's title: copy the
    title into the annotations of every tool, so each listing shows a human-readable name. Every tool is registered
    through _instrumented (limits, entitlements, usage). n123: a tool the server-wide switches remove (switches.py,
    KRUSGRAPH_READ_ONLY and KRUSGRAPH_NO_ROW_VALUES) is not registered; with both off nothing changes. n205: the title
    ends in "(experimental)" when tool_status.experimental() says so (tool_status.titled); the name never changes.
    MCPERR1: the registered form goes through tool_result.registered (progress with KRUSGRAPH_PROGRESS=1 and a
    progressToken); isError is set on the finished result (tool_result.serve, below).
    FOLLOW1: confirm=True opts a creating tool into confirmed writes (confirm_writes.opt_in; KRUSGRAPH_CONFIRM_WRITES=1).
    Only the MCP tool asks; the module's function stays the tool as before, so the Fabric workload's editor, which calls
    it with its own review and Create, is unchanged. Off, opt_in gives fn back and both are the same object."""
    def tool(*args, title: str | None = None, annotations: ToolAnnotations | None = None, confirm: bool = False, **kwargs):
        def wrap(fn):
            nonlocal title, annotations
            name = kwargs.get("name") or fn.__name__
            if title:                                       # n205: "(experimental)" from tool_status, at the end of the title
                title = _tool_status.titled(name, title)
                annotations = (annotations or ToolAnnotations()).model_copy(update={"title": title})
            guarded = _switches.guard(_instrumented(fn, name), name, annotations)
            if not _switches.register(name, annotations):
                return guarded
            asked = _confirm_writes.opt_in(name, fn) if confirm else fn
            served = guarded if asked is fn else _switches.guard(_instrumented(asked, name), name, annotations)
            served = _known_caller(served)                      # ORGLOG1: a tool without ctx, for the organisation's row
            extra = _mcp_apps.registration(name)                # n137: structuredContent for the cards, flag on only
            if extra:
                shown = served                                  # DIR1: mcp_apps.structured makes it neutral and bounded
                if name in _mcp_apps_build.ACTION_TOOLS:        # n169: the Builder's and the Thinker's buttons
                    shown = _mcp_apps_build.with_actions(name, served, _item_names, _workspace_id_ctx)
                kw = {**kwargs, **extra}
                register(*args, title=title, annotations=annotations, **kw)(_tool_result.registered(_mcp_apps.structured(shown, name)))
                return guarded                                  # the module's function still answers text
            register(*args, title=title, annotations=annotations, **kwargs)(_tool_result.registered(_directory_bounded(served, name)))
            return guarded
        return wrap
    return tool


mcp.tool = _titled_tool(mcp.tool)
_tool_result.serve(mcp)                                  # MCPERR1: isError on a failure, KRUSGRAPH_TOOL_IS_ERROR=1 only

# SM4 (fewer doors, docs/SMOOTH/PLAN.md row 3): tools/list holds tool_listing.DEFAULT unless KRUSGRAPH_ADVANCED_TOOLS=1.
# Every tool stays registered, so a tools/call by name (a card's button, an old prompt) still answers. The setting is
# read at every listing.
_list_every_tool = mcp.list_tools


async def _list_tools_sm4():
    from . import repo_hints as _repo                          # SCAN2: off, repo_hints is not listed
    tools = _repo.listing(_ignite.listing(_tool_listing.filter_tools(await _list_every_tool())))   # IGF1: off, its parameters are not listed
    from . import topic_drafts                                 # TOPICS1: off, topics is not listed
    tools = topic_drafts.listing(tools)
    from .migrate import metrics as _metrics                   # OSSMIG2: off, metrics and by are not listed
    tools = _metrics.listing(tools)
    from . import short_schemas                                # SWALL3: KRUSGRAPH_SHORT_SCHEMAS, off: the same list
    tools = short_schemas.listing(tools)
    # OSSIE2: a description is a docstring. Python 3.12 (the image) keeps its indentation and 3.13 does not: the spaces are left
    # out of the listing in both, and no word changes
    return [t.model_copy(update={"description": inspect.cleandoc(t.description)}) if t.description else t for t in tools]


mcp.list_tools = _list_tools_sm4


# n219: Start Krusgraph, a guided path through the tools (start_flow.py). The tool reads no rows and runs no other tool: it
# answers where the user is, what was chosen and the next step as a call of an existing tool; the prompt starts it.
# WB12 (#76): on steps 1-3 it reads the names to choose from (workspaces, sources, schemas with table counts), so it
# reaches Fabric: open_world_hint is true, as for list_workspaces.
START = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=True)


def _start_options(workspace: str, source: str, schema: str, sample: bool, ctx, step: str = "") -> dict | None:
    """WB12 (#76): what step 1, 2 or 3 offers as buttons, read with the user's own sign-in: names and counts only, no
    row values. None on the sample or from step 4 on; {step, error} when it cannot be read (the step then offers the
    listing tool's button, as before)."""
    if sample:
        return None
    now = _start_flow.current(step, {"workspace": (workspace or "").strip() or None,
                                     "source": (source or "").strip() or None, "schema": (schema or "").strip() or None})
    if now not in ("workspace", "source", "schema"):
        return None
    try:
        if now == "workspace":
            headers = _headers(ctx)
            listed = [w for w in _workspaces(headers) if w.get("name")]
            items = [{"name": w["name"], "hint": "" if w.get("capacity_id") else "no capacity: nothing can run here",
                      "id": w.get("id")} for w in listed]
            items.sort(key=lambda x: (bool(x["hint"]), str(x["name"]).lower()))
            hints = _workspace_hints([x["id"] for x in items if not x["hint"] and x.get("id")][:HINT_MAX], headers)
            for x in items:                                      # WB13 (#76): "1 lakehouse, 17 tables" where known
                wid = x.pop("id", None)
                if not x["hint"] and hints.get(wid):
                    x["hint"] = hints[wid]
        elif now == "source":
            listed = json.loads(list_sources(workspace, ctx=ctx))
            if not isinstance(listed, dict) or listed.get("error"):
                return {"step": now, "error": str((listed or {}).get("error") or "could not list the sources"),
                        **({k: listed[k] for k in ("kind", "capacity_case") if listed.get(k)} if isinstance(listed, dict) else {})}
            words = {"Lakehouse": "lakehouse", "Warehouse": "warehouse", "MirroredDatabase": "mirrored database",
                     "SQLDatabase": "SQL database", "MirroredAzureDatabricksCatalog": "mirrored catalog"}
            items = [{"name": x["name"], "hint": words.get(x.get("type"), str(x.get("type") or ""))}
                     for x in listed.get("sources") or []]
        else:
            items = [{"name": x["schema"], "tables": x["tables"]}
                     for x in _candidate_schemas(_source_schemas(workspace, source, ctx))]
            full = [x for x in items if x["tables"]]
            if 2 <= len(full) <= 4:                              # SM5 (G4): the source schemas together, as one plan
                items.append({"name": _multi_schema.SEP.join(x["name"] for x in full),
                              "tables": sum(x["tables"] for x in full)})
    except Exception as e:                                       # noqa: BLE001 - the step keeps its listing button
        from .errors import explain
        said = explain(e)                                        # AUTO2: the kind, for "What is missing?"
        return {"step": now, "error": str(said.get("error") or "could not be read")[:200], "kind": said.get("kind"),   # CAP2: never the raw exception (a URL)
                **({"capacity_case": said["capacity_case"]} if said.get("capacity_case") else {})}
    return {"step": now, "items": items}


def _missing_reads(workspace: str, source: str | None, ctx) -> tuple[dict | None, dict | None]:
    """AUTO2: (the workspace as the list reads it, with capacity_id; the chosen source's item with schemas_enabled), each
    None when it cannot be read. Two metadata reads with the user's own sign-in; the source only on a capacity."""
    ws = item = None
    try:
        headers = _headers(ctx)
        w = workspace.lower()
        hits = [x for x in _workspaces(headers) if w in (str(x.get("id") or "").lower(), str(x.get("name") or "").lower())]
        ws = hits[0] if len(hits) == 1 else None
        if source and ws and ws.get("capacity_id"):
            item = _resolve_source(ws["id"], source, headers)
    except Exception:                                            # noqa: BLE001 - not read: that row stays "not verified"
        pass
    return ws, item


def _start_missing(workspace: str, source: str, schema: str, step: str, options: dict | None, sample: bool, ctx) -> dict | None:
    """AUTO2: "What is missing?" on the Your data stage (workspace, source, schema, data), before any table is read:
    missing.block from the workspace's capacityId (the workspace list), the sources listed, the chosen source's
    schemas flag, and the kind of a read that failed. Read-only, the scopes the app already has. None on the sample and
    from Check on. A read that fails here leaves its row "not verified"; only what was read, or an error a read of the
    step answered, is called missing."""
    from . import missing as _missing
    c = {"workspace": (workspace or "").strip() or None, "source": (source or "").strip() or None,
         "schema": (schema or "").strip() or None}
    now = _start_flow.current((step or "").strip().lower() or None, c)
    if sample or now not in ("workspace", "source", "schema", "data"):
        return None
    failed = None
    if isinstance(options, dict) and options.get("error") and options.get("kind"):
        failed = {k: options.get(k) for k in ("kind", "error", "capacity_case") if options.get(k)}
    if now == "workspace":                                       # the list itself marks a workspace without capacity
        return _missing.block(failed=failed) if failed else None
    ws, item = _missing_reads(c["workspace"], c["source"] if now in ("schema", "data") and not failed else None, ctx)
    sources = None
    if now == "source" and isinstance(options, dict) and isinstance(options.get("items"), list):
        sources = options["items"]
    return _missing.block(workspace=ws, sources=sources, item=item, failed=failed,
                          source=c["source"] if now in ("schema", "data") else None)


# WB13 (#76): what each workspace holds, said under its name on step 1 ("1 lakehouse, 17 tables"). Only documented Fabric
# REST APIs: Core "Items - List Items" (GET /v1/workspaces/{workspaceId}/items) and Lakehouse "Tables - List Tables"
# (GET /v1/workspaces/{workspaceId}/lakehouses/{lakehouseId}/tables). Microsoft Learn says List Tables does not support
# a lakehouse with schemas, and no documented REST call lists a warehouse's tables: there the hint names the items only,
# never a guessed table count. At most HINT_MAX workspaces, HINT_WORKERS calls at a time, HINT_BUDGET seconds in all;
# what is not answered by then gets no hint. Kept HINT_TTL seconds per sign-in (a digest of the token, in memory only).
HINT_MAX, HINT_WORKERS, HINT_BUDGET, HINT_TTL = 12, 4, 4.0, 120
_HINTS: dict = {}
_HINT_WORDS = {"Lakehouse": ("lakehouse", "lakehouses"), "Warehouse": ("warehouse", "warehouses"),
               "SQLDatabase": ("SQL database", "SQL databases"), "MirroredDatabase": ("mirrored database", "mirrored databases"),
               "MirroredAzureDatabricksCatalog": ("mirrored catalog", "mirrored catalogs")}


def _workspace_hint(wid: str, headers: dict) -> str:
    """One workspace's hint, or "" when it cannot be said for sure."""
    import requests
    r = requests.get(f"{FABRIC}/v1/workspaces/{wid}/items", headers=headers, timeout=3)
    if r.status_code != 200:
        return ""
    body = r.json() if r.content else {}
    if body.get("continuationUri"):                       # a long workspace: one page only, so no count is promised
        return ""
    items = [it for it in body.get("value") or [] if it.get("type") in _HINT_WORDS]
    if not items:
        return "no lakehouse or warehouse"
    counts: dict[str, int] = {}
    for it in items:
        counts[it["type"]] = counts.get(it["type"], 0) + 1
    words = [f"{counts[t]} {_HINT_WORDS[t][0 if counts[t] == 1 else 1]}" for t in _HINT_WORDS if t in counts]
    tables = 0
    if set(counts) == {"Lakehouse"} and counts["Lakehouse"] <= 3:
        for it in items:
            t = requests.get(f"{FABRIC}/v1/workspaces/{wid}/lakehouses/{it['id']}/tables", headers=headers, timeout=3)
            data = t.json() if t.status_code == 200 and t.content else None
            if not isinstance(data, dict) or not isinstance(data.get("data"), list) or data.get("continuationUri"):
                tables = None                               # schemas, an error or a long list: no number
                break
            tables += len(data["data"])
    else:
        tables = None
    return ", ".join(words) + (f", {tables} {'table' if tables == 1 else 'tables'}" if tables is not None else "")


HINT_THREADS = "krusgraph-hint"           # the name of a hint thread, which may outlive the call that started it


def _workspace_hints(ids: list[str], headers: dict) -> dict[str, str]:
    """{workspace id: hint} for the ids answered within HINT_BUDGET; nothing for the others."""
    import hashlib
    import time
    from concurrent.futures import ThreadPoolExecutor, wait
    who = hashlib.sha256(str(headers.get("Authorization", "")).encode()).hexdigest()[:16]
    now, out, todo = time.monotonic(), {}, []
    for wid in ids:
        hit = _HINTS.get((who, wid))
        if hit and now - hit[0] < HINT_TTL:
            out[wid] = hit[1]
        else:
            todo.append(wid)
    if not todo:
        return out
    pool = ThreadPoolExecutor(max_workers=HINT_WORKERS, thread_name_prefix=HINT_THREADS)   # tests/conftest.py joins them
    futures = {pool.submit(_workspace_hint, wid, headers): wid for wid in todo}
    done, _ = wait(futures, timeout=HINT_BUDGET)
    pool.shutdown(wait=False, cancel_futures=True)
    for f in done:
        try:
            hint = f.result()
        except Exception:                                    # noqa: BLE001 - no hint rather than a wrong one
            continue
        _HINTS[(who, futures[f])] = (time.monotonic(), hint)
        if hint:
            out[futures[f]] = hint
    if len(_HINTS) > 2000:
        _HINTS.clear()
    return out


@mcp.tool(title="Start Krusgraph: a guided path", annotations=START, structured_output=False)
@safe
def start(workspace: _p.StartPick = "", source: _p.StartPick = "", schema: _p.StartPick = "", step: _p.StartStep = "",
          plan: _p.StartPlan = None, create: _p.StartCreate = None, confirm: _p.StartConfirm = False,
          sample: _p.StartSample = False, sync_sql_endpoint: _p.SyncSqlEndpoint = False, ctx: Context = None) -> str:
    """A guided path for a first or vague message ('start', 'start Krusgraph', 'help', 'what can you do', 'check my
    data', 'help me with my SAP data in Fabric'): five steps: your data (workspace, source, schema), check (map, rows, doubled totals),
    decide, dry run, create once names are confirmed.
    Returns JSON {step, path, actions, after}: each action is an existing tool; after is
    the next start call. Changes nothing. Errors: {error, kind, hint}."""
    if (step or "").strip().lower() == _start_flow.LATEST:  # BL47 (#104): the card asks whether it is still the latest
        return json.dumps(_start_latest(workspace, source, schema, bool(sample), ctx))
    from . import outside_fabric as _outside                # DBSTART1: data not in Fabric yet; off, a step like any other
    if _outside.on() and not sample and _outside.is_step(step):
        return json.dumps(_outside.answer(step, workspace, source, schema, plan), indent=2)
    plan = dict(plan) if isinstance(plan, dict) else {}
    kept = {"seq": 0}
    if not sample:                                         # WB15 (E, G): the shared state; the latest tap wins
        who = _flow_who(ctx)
        tapped = (step or "").strip().lower() == "decide" and bool(plan.get("decisions"))
        if workspace and source and schema:
            kept = _flow_state.record(who, workspace, source, schema, (step or "").strip().lower() or None,
                                      plan.get("decisions"), plan.get("confirmed"), tapped)
            plan["decisions"], plan["confirmed"] = kept["decisions"], kept["confirmed"]
    options, picked, suggested = _start_options(workspace, source, schema, bool(sample), ctx, step), [], None
    while not sample and not (step or "").strip() and options and len(picked) < 3:
        # SM2: a choosing stage with one usable option is chosen here, and the next one is read, so a workspace with
        # one source and one schema shows "demo › demo_lh › dbo ✓" on the first card instead of three taps of Next
        one = _start_flow.only_choice(options.get("step"), options)
        if not one:
            break
        picked.append(options["step"])
        if options["step"] == "source":                  # SM5: several sources, one suggested by the name rules
            suggested = _start_flow.suggest_source(options.get("items") or [])
        workspace, source, schema = (one, source, schema) if options["step"] == "workspace" else \
            (workspace, one, schema) if options["step"] == "source" else (workspace, source, one)
        options = _start_options(workspace, source, schema, False, ctx, step)
    if picked and workspace and source and schema:
        kept = _flow_state.record(_flow_who(ctx), workspace, source, schema, None, plan.get("decisions"),
                                  plan.get("confirmed"), False)
        plan["decisions"], plan["confirmed"] = kept["decisions"], kept["confirmed"]
    saved = _start_saved(workspace, source, schema, step, plan, bool(sample), ctx)     # CS1: the saved plan, on Check
    if saved and saved.get("carried") and not plan.get("keys") and not plan.get("confirmed"):
        plan["keys"], plan["confirmed"] = saved["carried"].get("keys") or None, saved["carried"].get("confirmed") or None
    at_check = (not sample and all((workspace, source, schema))
                and _start_flow.current((step or "").strip().lower() or None,
                                        {"workspace": workspace, "source": source, "schema": schema}) == "check")
    synced = _sql_sync(workspace, source, ctx) if sync_sql_endpoint and at_check else None   # TBL1: only when asked
    _SEEN_TABLES.set(None)
    review = _start_review(workspace, source, schema, step, plan, bool(sample), ctx)
    dry_links = _start_dry_links(workspace, source, schema, step, plan, bool(sample), ctx)     # APDL2
    since = _start_since(saved, review, workspace, ctx)
    combined = _start_combine(workspace, source, schema, step, plan, bool(sample), ctx)
    taken, taken_error = _start_taken(workspace, source, schema, step, bool(sample), ctx)
    out = _start_flow.guide(workspace=workspace, source=source, schema=schema, step=step,
                            keys=plan.get("keys"), confirmed=plan.get("confirmed"),
                            decisions=plan.get("decisions"), create=create, confirm=confirm,
                            sample=sample, options=options, review=review, picked=picked, suggested=suggested,
                            targets=_start_targets(workspace, source, schema, step, bool(sample), ctx),
                            combine=combined, taken=taken, taken_error=taken_error,
                            flat=_start_flat(workspace, source, schema, step, bool(sample), ctx), since=since,
                            document_links=dry_links)
    missing = _start_missing(workspace, source, schema, step, options, bool(sample), ctx)
    if missing:                                            # AUTO2: what blocks this workspace, said before any table is read
        out["missing"] = missing
        if missing["blocking"] and missing["blocking"] != (["source"] if out.get("stage") == "source" else None):
            _start_stop(out, missing)
    out["seq"] = kept.get("seq") or 0
    if at_check and out.get("stage") == "check":                # TBL1: what the endpoint did not show, and the sync
        _start_gap(out, workspace, source, schema, ctx, bool(sync_sql_endpoint), synced)
    if _outside.on():
        _outside.offer(out, plan)
    return json.dumps(out, indent=2)


def _start_gap(out: dict, workspace: str, source: str, schema: str, ctx, asked: bool, synced: dict | None) -> None:
    """TBL1: on Check of a lakehouse, table_gap (table_gap.compare against the names this Check's read saw) and the
    action Sync SQL endpoint, which is this same step again with sync_sql_endpoint=true; with the sync asked, its
    outcome as sql_endpoint_sync. A short list is said on the card, never left silent."""
    seen = _SEEN_TABLES.get()
    gap = _table_gap_of(workspace, source, seen if seen is not None else [], ctx, asked,
                        schema=schema) if seen is not None or synced else None   # quiet: no_gap, skipped, not_read
    if synced:
        out["sql_endpoint_sync"] = synced
    if not gap:
        return
    out["table_gap"] = gap
    if gap.get("offer"):                                        # SEE1: whenever something is missing
        args = {"workspace": workspace, "source": source, "schema": schema, "step": "check", "sync_sql_endpoint": True}
        out.setdefault("actions", []).append({**_start_flow._call(_table_gap.LABEL, _start_flow.TOOL, args),
                                              "hint": gap["offer"]["does"]})


STOP_LINE = "I stop here: the next step would read the tables and stop on the same thing."


def _start_stop(out: dict, missing: dict) -> None:
    """CAP2: what blocks reading the tables stops the path at this step. The answer says what is missing and who fixes
    it, and not the step's own question ("Which schema ... shall I read?"); the choices are Check again (this step once
    more, after the fix), Choose another workspace and Start over; the next step (`after`) and the step's own choices
    and read error are left out: the block says it in plain words."""
    now = str(out.get("stage") or "")
    chosen = {k: v for k, v in (out.get("chosen") or {}).items() if k in ("workspace", "source", "schema") and v}
    again = {**{k: v for k, v in chosen.items() if now != "workspace"}, "step": now}
    buttons = [_start_flow._call("Check again", _start_flow.TOOL, again, kind="choose")]
    if now != "workspace":
        buttons.append(_start_flow._call("Choose another workspace", _start_flow.TOOL, {"step": "workspace"}, kind="choose"))
    buttons.append(_start_flow._call("Start over", _start_flow.TOOL, {}, kind="choose"))
    buttons[0]["hint"] = "Once it is fixed"
    out["say"] = f"{missing['say']} {STOP_LINE}"
    out["actions"] = buttons + [a for a in out.get("actions") or [] if isinstance(a, dict) and a.get("kind") == "sample"]
    out["stopped"] = missing["blocking"][0]
    out["then"] = ("Stopped: once what is missing is fixed, call start again with the same arguments (Check again), or "
                   "with step=\"workspace\" to choose another workspace.")
    for k in ("after", "choices", "choices_error"):
        out.pop(k, None)


def _propose_error_text(e: BaseException) -> str:
    """SEC3: a driver's or the service's error in a few words for an answer (propose.error_text: no values, hosts,
    addresses or logins)."""
    from .propose import error_text
    return error_text(e)


def _start_saved(workspace: str, source: str, schema: str, step: str, plan: dict, sample: bool, ctx) -> dict | None:
    """CS1: on Check, the plan this source was saved with: review_plan's file when the user passes it as plan.previous
    (the file they keep in their repository), else the drift monitor's latest snapshot in krusgraph.plans on the
    source lakehouse, read through its SQL analytics endpoint as the user. None elsewhere and on the sample;
    {previous, origin, saved_at, carried} when found; {none} when there is none; {error, origin} when it cannot be read."""
    from . import review as _review, since_last as _since
    c = {"workspace": (workspace or "").strip() or None, "source": (source or "").strip() or None,
         "schema": (schema or "").strip() or None}
    if sample or not all(c.values()) or _start_flow.current((step or "").strip().lower() or None, c) != "check":
        return None
    given = plan.get("previous")
    if given is not None:
        try:
            prev = _review.read(given)
        except _review.ReviewFileError as e:
            return {"error": f"the review file passed as previous cannot be read ({e})", "origin": "review_file"}
        return {"previous": prev, "origin": "review_file", "saved_at": _since.saved_at(prev),
                "carried": _review.carried_arguments(prev)}
    if _multi_schema.SEP in c["schema"]:
        return {"none": "A plan over several schemas has no saved plan in krusgraph.plans; pass review_plan's file as "
                        "plan.previous to compare with it."}
    try:
        headers = _headers(ctx)
        item = _resolve_source(_workspace_id(c["workspace"], headers), c["source"], headers)
        if item.get("type", "Lakehouse") != "Lakehouse":
            return {"none": _since.NO_SAVED}
        execute = _execute_factory(item, auth.sql(ctx))
        try:
            got = _since.read_saved(execute, bool(item.get("schemas_enabled", True)), f"{item.get('id')}/{c['schema']}")
        finally:
            getattr(execute, "close", lambda: None)()
    except Exception as e:                                       # noqa: BLE001 - said in the block, never guessed
        return {"error": "the drift monitor's saved plan (krusgraph.plans) could not be read ("
                         + _propose_error_text(e) + ")", "origin": "plans_table"}
    if not got:
        return {"none": _since.NO_SAVED}
    return {"previous": _since.from_snapshot(got, {"source": c["source"]}), "origin": "plans_table", "saved_at": got.get("saved_at")}


def _start_since(saved: dict | None, review: dict | None, workspace: str, ctx) -> dict | None:
    """CS1: since_last.compare of the saved plan with Check's review (counted against the rows just now); with the
    workspace's item names when something changed, for the dry run of the update."""
    from . import since_last as _since
    if saved is None:
        return None
    if saved.get("error"):
        return _since.not_compared(saved["error"], saved.get("origin"))
    if saved.get("none"):
        return _since.no_saved_plan(saved["none"])
    if not isinstance(review, dict) or not isinstance(review.get("items"), list):
        return _since.not_compared("today's plan could not be read" + (f" ({review['error']})" if isinstance(review, dict)
                                                                       and review.get("error") else ""), saved.get("origin"))
    out = _since.compare(saved["previous"], review, origin=saved["origin"], saved_at=saved.get("saved_at"), counted=True)
    if out.get("changed"):
        try:
            out["taken"] = list(_item_names(workspace, ctx))
        except Exception as e:                                   # noqa: BLE001 - said on the card; no update offered
            out["taken_error"] = (str(e) or type(e).__name__).splitlines()[0][:200]
    return out


def _start_taken(workspace: str, source: str, schema: str, step: str, sample: bool, ctx) -> tuple[list | None, str | None]:
    """SC1: on the dry run, Create and Done, the workspace's item names (as the build card reads them), so a suggested name
    is never one an item has (it moves to _2) and Done can list what was made. (None, None) elsewhere and on the sample;
    (None, why) when the names cannot be read: then step 5 offers no Create."""
    c = {"workspace": (workspace or "").strip() or None, "source": (source or "").strip() or None,
         "schema": (schema or "").strip() or None}
    if sample or not all(c.values()) or _start_flow.current((step or "").strip().lower() or None, c) not in ("dry_run", "create", "done"):
        return None, None
    try:
        return list(_item_names(c["workspace"], ctx)), None
    except Exception as e:                                       # noqa: BLE001 - said on step 5, no Create offered
        return None, (str(e) or type(e).__name__).splitlines()[0][:200]


def _start_flat(workspace: str, source: str, schema: str, step: str, sample: bool, ctx) -> bool:
    """LS1 (XA1): on the dry run, Create and Done, whether the source is a lakehouse created without schemas (the REST
    flag _resolve_source reads), where gold views cannot be built. False elsewhere, and when it cannot be read: the path
    is then the one with the pipeline, as before."""
    c = {"workspace": (workspace or "").strip() or None, "source": (source or "").strip() or None,
         "schema": (schema or "").strip() or None}
    if sample or not all(c.values()) or _start_flow.current((step or "").strip().lower() or None, c) not in ("dry_run", "create", "done"):
        return False
    try:
        headers = _headers(ctx)
        item = _resolve_source(_workspace_id(c["workspace"], headers), c["source"], headers)
    except Exception:                                            # noqa: BLE001 - not known: the usual path
        return False
    return item.get("type", "Lakehouse") == "Lakehouse" and item.get("schemas_enabled") is False


def _start_latest(workspace: str, source: str, schema: str, sample: bool, ctx) -> dict:
    """BL47 (issue #104, second part): step "latest". Only reads the flow's newest sequence number and step
    (flow_state.latest), so an older start card can fold to one line when the path has moved on in a newer card, also
    where two cards cannot talk to each other. Records nothing, reads nothing from Fabric, names no row value."""
    c = [(x or "").strip() for x in (workspace, source, schema)]
    got = None if sample or not all(c) else _flow_state.latest(_flow_who(ctx), *c)
    return {"latest": got, "changes_nothing": True,
            "note": "Only for the start card: whether a newer card has moved the path on. Nothing was recorded."}


def _start_targets(workspace: str, source: str, schema: str, step: str, sample: bool, ctx) -> dict | None:
    """SM6 (G2): on the dry run and Create, where the build writes when the workspace has one lakehouse per layer
    (start_flow.layer_targets, by names only). None elsewhere, and when the sources cannot be listed: the build then
    writes into the source, as before."""
    c = {"workspace": (workspace or "").strip() or None, "source": (source or "").strip() or None,
         "schema": (schema or "").strip() or None}
    if sample or not all(c.values()) or _start_flow.current((step or "").strip().lower() or None, c) not in ("dry_run", "create"):
        return None
    if _start_flow.layer_of(c["source"]) != "bronze":            # the rule needs a source named as the raw layer
        return None
    try:
        listed = json.loads(list_sources(c["workspace"], ctx=ctx)).get("sources") or []
    except Exception:                                            # noqa: BLE001 - not known: no targets, said nowhere
        return None
    names = [str(x.get("name")) for x in listed if isinstance(x, dict) and x.get("type", "Lakehouse") == "Lakehouse" and x.get("name")]
    return _start_flow.layer_targets(c["source"], names)


def _combine_counts(workspace: str, source: str, schema: str, ctx):
    """SM7: (plan, combine.count's answer) for a plan over several schemas of one item: the match rules counted on the
    rows of the one connection (counts only, no row value)."""
    p, item, headers = _plan(workspace, source, schema, None, None, ctx)
    execute = _execute_factory(item, auth.sql(ctx))
    try:
        from .dialects import of as _dialect_of
        return p, _combine.count(p, execute, _dialect_of(execute))
    finally:
        getattr(execute, "close", lambda: None)()


def _start_combine(workspace: str, source: str, schema: str, step: str, plan: dict, sample: bool, ctx) -> dict | None:
    """SM7 (COMBINE-SOURCES.md): on Check, Decide and the dry run of a plan over several schemas, the proposed match of
    their customers with its counts, and whether the person accepted it (the flow state's decisions). None elsewhere,
    on one schema, or when no party table is found in two schemas; {error} when the rows cannot be counted."""
    c = {"workspace": (workspace or "").strip() or None, "source": (source or "").strip() or None,
         "schema": (schema or "").strip() or None}
    if sample or not all(c.values()) or not _multi_schema.is_multi(c["schema"]):
        return None
    if _start_flow.current((step or "").strip().lower() or None, c) not in ("check", "decide", "dry_run", "create"):
        return None
    try:
        p, found = _combine_counts(c["workspace"], c["source"], c["schema"], ctx)
    except Exception as e:                                       # noqa: BLE001 - the card says it, nothing is joined
        return {"error": (str(e) or type(e).__name__).splitlines()[0][:200]}
    return _combine_view(p, found, plan.get("decisions"))


def _combine_view(p, found: dict, decisions) -> dict | None:
    """What start_flow.guide shows of a counted match (combine.py): the proposed candidate in words, and the accepted one."""
    if len(found.get("party") or {}) < 2:
        return None
    best = next((x for x in found["candidates"] if x["id"] == found.get("proposed")), None)
    chosen = _combine.accepted(found, decisions)
    out = {"sources": sorted(found["party"]), "candidates": len(found["candidates"]), "queries": found["queries"]}
    if best:
        out["proposed"] = {"id": best["id"], "rule": best["rule"], "line": _combine.card_line(best),
                           "evidence": _combine.evidence(best), "counts": best["counts"], "certainty": best["certainty"],
                           "customers": _combine.customers(best)}
    if chosen:
        out["accepted"] = {"id": chosen["id"], "rule": chosen["rule"], "line": _combine.model_line(chosen, found["facts"]),
                           "customers": _combine.customers(chosen)}
    return out


def _combined_model(workspace: str, source: str, schema: str, name: str, dry_run: bool, ctx) -> str | None:
    """SM7: create_semantic_model over a plan of several schemas whose customer match the person accepted on the path
    (the flow state): one Direct Lake model over the product lakehouse's conformed gold (dim_customer and each source's
    facts re-keyed to it, no link between facts), with the gold SQL it reads. None when no match is accepted: the model
    is drafted as before, each source apart."""
    if not _multi_schema.is_multi(schema):
        return None
    decided = (_flow_state.state(_flow_who(ctx), workspace, source, schema) or {}).get("decisions") or []
    if not any(str(d.get("item", "")).startswith(_combine.PREFIX) and d.get("review") == "accepted" for d in decided):
        return None
    p, found = _combine_counts(workspace, source, schema, ctx)
    chosen = _combine.accepted(found, decided)
    if chosen is None:
        return json.dumps({"error": "The match you accepted is no longer found by the rules on these rows, so nothing is "
                                    "combined.", "kind": "stale", "hint": "Open Decide on the start card again."}, indent=2)
    if not dry_run:
        return json.dumps({"error": "The combined model is a dry run in this version: its conformed gold is not built by "
                                    "the pipeline yet.", "kind": "not_yet",
                           "hint": "Run the gold SQL of the dry run in the product lakehouse first, or build each source "
                                   "apart (reject the match)."}, indent=2)
    _, info = _source_inputs(workspace, source, schema, None, None, ctx)
    gold = "gold"
    gs = _combine.model_schema(chosen, p, found["facts"], gold)
    gp = make_plan(gs, packs=False)
    ginfo = {**info, "schema": gold, "schemas_enabled": True}
    draft = _semantic_model.draft(gp, ginfo, name)
    rels = [{"from": f"{r.source}.{r.source_cols[0]}", "to": f"{r.target}.{r.target_cols[0]}"} for r in gp.relationships]
    out = {"dry_run": True, "layers_to": f"model \u2192 {info['item_name']} ({gold})",
           "combined": {"line": _combine.model_line(chosen, found["facts"]), "match": chosen["id"], "rule": chosen["rule"],
                        "match_line": _combine.card_line(chosen), "customers": _combine.customers(chosen),
                        "dimension": "dim_customer",
                        "facts": [{"name": f["name"], "from": f["table"], "source": f["schema"]} for f in found["facts"]],
                        "relationships": rels,
                        "fact_to_fact": [x for x in rels if not x["to"].startswith("dim_customer.")],
                        "personal_left_out": _combine.personal_left_out(p, chosen)},
           "first": (f"Build the conformed gold first: the model reads {gold}.dim_customer and the fact views in "
                     f"{info['item_name']}, which the gold SQL below creates. The pipeline does not run it yet."),
           "gold_sql": _combine.gold_sql(chosen, p, found["facts"], gold),
           **({"true_totals": x} if (x := _draft_totals.said(p, {t: _draft_totals.source_sql(p, t, str, str) for t in dict.fromkeys(
               [chosen["to"]["table"], chosen["from"]["table"], *(f["table"] for f in found["facts"])])})) else {}),   # DRAFTSUM1
           "summary": draft["summary"],
           **({"ai_reach": _ai_reach.part(gp, draft["parts"], name, _out_ws(info["workspace_id"]))} if _ai_reach.on() else {}),   # COPREAD1
           "rest": {"method": "POST", "url": f"{FABRIC}/v1/workspaces/{_out_ws(info['workspace_id'])}/semanticModels",
                    "delegated_scope": "SemanticModel.ReadWrite.All or Item.ReadWrite.All"},
           "parts": draft["parts"],
           "note": "Matched by rules and counted on the rows; nothing is joined on a match you did not accept."}
    text = json.dumps(out, indent=2)
    if len(text) > MAX_RESULT_CHARS:
        out["omitted"] = sorted(k for k in draft["parts"] if k.startswith("definition/tables/"))
        out["parts"] = {k: v for k, v in draft["parts"].items() if not k.startswith("definition/tables/")}
        text = json.dumps(out, indent=2)
    return text


def _combine_concepts(workspace: str, source: str, schema: str, ctx, read_gold: str = ""):
    """ON1: (plan, {concept: combine.count's answer}) for the customer and the product match, on one connection. ON2:
    `read_gold` also reads that schema of the product lakehouse on the same connection (as the SQL analytics endpoint
    lists it) and returns (plan, found, Schema, or the reason it could not be read)."""
    p, item, headers = _plan(workspace, source, schema, None, None, ctx)
    execute = _execute_factory(item, auth.sql(ctx))
    try:
        from .dialects import of as _dialect_of
        d = _dialect_of(execute)
        found = {k: _combine.count(p, execute, d, concept=k) for k in _combine.CONCEPTS}
        if not read_gold:
            return p, found
        try:
            gold = _fabric.PLATFORM.read_schema(execute, read_gold)
        except Exception as e:                                          # noqa: BLE001 - said as the reason, nothing created
            gold = (str(e) or type(e).__name__).splitlines()[0][:200]
        return p, found, gold
    finally:
        getattr(execute, "close", lambda: None)()


def _shared_decided(workspace: str, source: str, schema: str, ctx) -> list | None:
    """ON1: the flow state's decisions when the schema is several and a match is accepted on the path, else None."""
    if not _multi_schema.is_multi(schema):
        return None
    decided = (_flow_state.state(_flow_who(ctx), workspace, source, schema) or {}).get("decisions") or []
    if not any(str(d.get("item", "")).startswith(_combine.PREFIX) and d.get("review") == "accepted" for d in decided):
        return None
    return decided


SHARED_STALE = {"error": "The match you accepted is no longer found by the rules on these rows, so nothing is shared.",
                "kind": "stale", "hint": "Open Decide on the start card again."}


def _shared_pipeline_step(workspace: str, source: str, schema: str, name: str = "") -> dict:
    """ON2: the step that comes before the shared ontology: the pipeline that builds its gold, as a create_pipeline call."""
    return {"label": "Build the shared gold (pipeline)", "tool": "create_pipeline",
            "arguments": {"workspace": workspace, "source": source, "schema": schema,
                          "name": f"{name}_gold" if name else "shared_gold"},
            "ask": "Show me the pipeline that builds the shared gold (dry run), then create it and run it once."}


def _combined_ontology(workspace: str, source: str, schema: str, name: str, dry_run: bool, ctx) -> str | None:
    """ON1 (issue #152): create_ontology over a plan of several schemas once the person has accepted a match on the
    path (the flow state): one shared ontology, shared_ontology.py. None when no match is accepted: the ontology is
    drafted as before. ON2: dry_run=false reads the product lakehouse's gold schema; when every table and column the
    shared entity types bind is there (the pipeline of create_pipeline built it, shared_gold.py), it creates the
    ontology through the same create path as every ontology; otherwise kind not_yet, naming the pipeline."""
    decided = _shared_decided(workspace, source, schema, ctx)
    if decided is None:
        return None
    from . import shared_gold as _sgold
    from . import shared_ontology as _shared
    began = time.monotonic()
    got = _combine_concepts(workspace, source, schema, ctx, read_gold="" if dry_run else _shared.GOLD)
    p, found = got[0], got[1]
    model = _shared.draft(p, found, decided)
    if not model["summary"]["shared"]:
        return json.dumps(SHARED_STALE, indent=2)
    _, info = _source_inputs(workspace, source, schema, None, None, ctx)
    parts = _shared.parts(model, name, workspace_id=info["workspace_id"], item_id=info["item_id"],
                          item_name=info["item_name"], item_kind=info["item_kind"], sql_endpoint=info["sql_endpoint"])
    actions = []
    for m in model["matches"]:
        if m["state"] != "accepted":
            kept = [d for d in decided if isinstance(d, dict) and d.get("item") != m["id"]]
            args = {"workspace": workspace, "source": source, "schema": schema, "step": "decide",
                    "plan": {"decisions": kept + [{"item": m["id"], "review": "accepted", "reason": "accepted for the shared ontology"}]}}
            actions.append({"label": f"Accept the {m['concept'].lower()} match", "tool": "start", "arguments": args,
                            "ask": f"Are these the same {m['concept'].lower()}s? {m['line']}"})
    ws_out = _out_ws(info["workspace_id"])
    out = {"dry_run": dry_run, "layers_to": f"ontology → {info['item_name']} ({_shared.GOLD} and the sources' schemas)",
           "combined": {"line": _shared.line(model), "shared": model["summary"]["shared"],
                        "single_source": model["summary"]["single_source"], "matches": model["matches"]},
           "summary": {**model["summary"], "notes": model["notes"]},
           "entities": [{k: v for k, v in e.items() if k != "properties"} | {"properties": len(e["properties"])}
                        for e in model["entities"]],
           "relationships": model["relationships"],
           "first": (f"Build the conformed gold first: the shared entity types read {_shared.GOLD}.dim_* and the re-keyed "
                     f"facts in {info['item_name']}. create_pipeline on this path builds them (one notebook, the gold SQL "
                     "below, ambiguous rows kept apart); run it once, then create the ontology."),
           "gold_tables": sorted(_sgold.bound(model)),
           "gold_sql": model["gold_sql"],
           "rest": {"method": "POST", "url": f"{FABRIC}/v1/workspaces/{ws_out}/ontologies",
                    "update": f"{FABRIC}/v1/workspaces/{ws_out}/ontologies/{{id}}/updateDefinition",
                    "delegated_scope": "Item.ReadWrite.All", "workspace_role": "Contributor", "parts": list(parts)},
           "parts": parts,
           "note": ("Matched by rules and counted on the rows; nothing is shared on a match you did not accept, no ambiguous "
                    "row is merged, and no relationship is written that the plan does not prove. Not run against Fabric: "
                    "unit-tested with a fake Fabric that records writes; the definition follows ontology.py's "
                    "generation-2 layout.")}
    if actions:
        out["actions"] = actions
    if not dry_run:
        gold = got[2]
        gone = _sgold.missing(gold, model) if not isinstance(gold, str) else None
        if gone is None or gone:
            why = (f"the gold schema of {info['item_name']} could not be read ({gold})" if gone is None else
                   f"{info['item_name']} does not have {', '.join(gone[:6])}{' and more' if len(gone) > 6 else ''} yet")
            return json.dumps({"error": f"The shared ontology binds to the conformed gold, and {why}. Nothing was created.",
                               "kind": "not_yet", "first": "Run the pipeline that builds the shared gold.",
                               "hint": ("create_pipeline with the same workspace, source and schema builds it (dry run, then "
                                        "dry_run=false with run_once after your yes); when its run has succeeded, "
                                        "create_ontology again."),
                               "next_steps": [_shared_pipeline_step(workspace, source, schema, name)],
                               "missing": gone or []}, indent=2)
        body = _ontology.envelope(name, parts, description=f"Created by Krusgraph from {source} ({schema}): one shared "
                                                            f"ontology, {', '.join(model['summary']['shared'])} shared")
        again = _still_running("create_ontology", ws_out, name, body)
        if again:
            return json.dumps({"dry_run": False, **again}, indent=2)
        out.pop("parts")
        out.pop("gold_sql")
        out["gold"] = {"read": f"{info['item_name']}.{_shared.GOLD}", "bound": sorted(_sgold.bound(model)), "missing": []}
        with _answer_by(began + CREATE_ANSWER_SECONDS):
            result = _create_ontology(body, ws_out, token_provider=lambda: auth.fabric(ctx))
        _remember("create_ontology", ws_out, name, body, result)
        return _finish_create(out, result, "Item.ReadWrite.All", f"creating the ontology {name!r}", "create_ontology", name)
    _confirm_writes.unshown("parts", parts)                    # HASHGAP1: the shared ontology's parts, also those left out below
    text = json.dumps(out, indent=2)
    if len(text) > MAX_RESULT_CHARS:
        out["omitted"] = sorted(k for k in parts if k.startswith(("entities/", "tables/")))
        out["parts"] = {k: v for k, v in parts.items() if not k.startswith(("entities/", "tables/"))}
        text = json.dumps(out, indent=2)
    return text


def _shared_parts(workspace: str, source: str, schema: str, name: str, ctx) -> dict | None:
    """ON2: the shared ontology's definition as create_ontology writes it on this path, for verify_build; None when the
    path has no accepted match (the ontology is then compared as before)."""
    decided = _shared_decided(workspace, source, schema, ctx)
    if decided is None:
        return None
    from . import shared_ontology as _shared
    p, found = _combine_concepts(workspace, source, schema, ctx)
    model = _shared.draft(p, found, decided)
    if not model["summary"]["shared"]:
        return None
    _, info = _source_inputs(workspace, source, schema, None, None, ctx)
    return _shared.parts(model, name, workspace_id=info["workspace_id"], item_id=info["item_id"],
                         item_name=info["item_name"], item_kind=info["item_kind"], sql_endpoint=info["sql_endpoint"])


def _combined_pipeline(workspace: str, source: str, schema: str, name: str, dry_run: bool, run_once: bool, spec,
                       confirm_jobs: str, ctx) -> str | None:
    """ON2: create_pipeline over a plan of several schemas once a match is accepted on the path: the pipeline that
    builds the shared ontology's gold (shared_gold.py), one notebook and one pipeline in the product lakehouse's
    workspace, by the same create path and the same run-once and schedule rules as every pipeline. None otherwise."""
    decided = _shared_decided(workspace, source, schema, ctx)
    if decided is None:
        return None
    from . import notebook as _notebook
    from . import pipeline_jobs as _jobs
    from . import shared_gold as _sgold
    from . import shared_ontology as _shared
    from .deploy import create_item_with_definition
    p, found = _combine_concepts(workspace, source, schema, ctx)
    model = _shared.draft(p, found, decided)
    if not model["summary"]["shared"]:
        return json.dumps(SHARED_STALE, indent=2)
    _, info = _source_inputs(workspace, source, schema, None, None, ctx)
    ws = info["workspace_id"]
    nb_name = f"{name}_shared_gold"
    label = f"{info['item_name']}.{schema}"
    content = _sgold.notebook_source(model, label=label, workspace_id=ws, item_id=info["item_id"],
                                     item_name=info["item_name"], owner=f"{info['item_id']}/{schema}")
    desc = f"Shared gold for {label}, generated by Krusgraph from the matches you accepted"
    checks = _sgold.checks(model)
    out = {"summary": (f"{_shared.line(model)} The pipeline {name} runs {nb_name}: it builds "
                       f"{len(model['gold_sql'])} gold tables, ambiguous rows kept apart, then checks them."),
           "dry_run": dry_run,
           "combined": {"shared": model["summary"]["shared"], "matches": [m for m in model["matches"] if m["state"] == "accepted"],
                        "builds": [f"{_shared.GOLD}.{t}" for t in model["gold_sql"]],
                        "binds": sorted(_sgold.bound(model)),
                        "checks": [{"entity": c["entity"], "accepted": c["accepted"],
                                    "fails_the_run": [x[0] for x in c["invariants"]]} for c in checks]},
           "steps": [f"{_sgold.STEP}: {nb_name}"],
           "runs": " ".join(w + "." for w in _jobs.describe(name, run_once, spec)) or _pipeline_not_run(),
           "notebooks": [{"step": _sgold.STEP, "name": nb_name, "path": "notebook-content.py", "format": "fabricGitSource",
                          "description": desc, "content": content}],
           "pipeline": {"name": name, "path": "pipeline-content.json", "description": f"Krusgraph shared gold pipeline for {label}",
                        "content": _sgold.pipeline_content(nb_name, label, {nb_name: _pipeline_placeholder(nb_name)}, ws)},
           "rest": [{"step": nb_name, "method": "POST", "url": f"{FABRIC}/v1/workspaces/{ws}/notebooks",
                     "or_update": f"{FABRIC}/v1/workspaces/{ws}/notebooks/{{id}}/updateDefinition", "delegated_scope": NOTEBOOK_SCOPE},
                    {"step": name, "method": "POST", "url": f"{FABRIC}/v1/workspaces/{ws}/dataPipelines",
                     "or_update": f"{FABRIC}/v1/workspaces/{ws}/dataPipelines/{{id}}/updateDefinition", "delegated_scope": PIPELINE_SCOPE}],
           "then": "When the run has succeeded, create_ontology with dry_run=false creates the shared ontology over this gold.",
           "note": ("Not run against Fabric: unit-tested with a fake Fabric that records writes, and the gold SQL on SQLite "
                    "over the synthetic SAP + Dynamics 365 pair.")}
    if run_once or spec:
        code = _jobs.confirm_code(ws, name, run_once, spec)
        out["jobs"] = {"run_once": bool(run_once), "schedule": spec, "words": _jobs.describe(name, run_once, spec),
                       "confirm": code,
                       "ask": ("What runs and when is in jobs.words, for the person to confirm. After their yes, the same "
                               f"call with dry_run=false and confirm_jobs={code!r} starts it; without it nothing runs.")}
        if not dry_run and PIPELINE_JOBS.get() is None and str(confirm_jobs or "").strip() != code:
            return json.dumps({"error": "Run once and Schedule start only after a dry run that shows them and the person's "
                                        "confirmation; confirm_jobs " + ("does not match these jobs" if confirm_jobs else "is missing")
                                        + ". Nothing was created, run or scheduled.", "kind": "needs_confirmation",
                               "jobs": {k: out["jobs"][k] for k in ("words", "confirm", "ask")},
                               "hint": "Run the dry run with the same run_once and schedule, show jobs.words, and on a yes "
                                       "pass jobs.confirm as confirm_jobs."}, indent=2)
    if dry_run:
        _confirm_writes.unshown("notebooks", {nb_name: content})   # HASHGAP1: before the answer leaves it out
        if len(json.dumps(out, indent=2)) > MAX_RESULT_CHARS:
            out["notebooks"][0]["omitted"] = f"the notebook ({len(out['notebooks'][0].pop('content'))} characters) did not fit in one answer"
        return json.dumps(out, indent=2)
    def token():
        return auth.fabric(ctx)
    out["notebooks"][0].pop("content", None)
    out["result"] = {}
    r = create_item_with_definition("notebooks", "Notebook", _notebook.envelope(nb_name, content, desc), ws, token_provider=token)
    out["result"][nb_name] = {k: v for k, v in r.items() if k != "body"}
    if r.get("status") != "Succeeded" or not r.get("id"):
        if r.get("status") == "Succeeded":
            out.update({"error": f"Fabric created the notebook {nb_name!r} but its id could not be read, so the pipeline was not created.",
                        "kind": "timeout", "hint": "create_pipeline again in a minute finds the notebook by name and updates it in place."})
            return json.dumps(out, indent=2, default=str)
        return _step_failed(out, nb_name, r, NOTEBOOK_SCOPE, f"creating the notebook {nb_name!r}")
    out["pipeline"]["content"] = _sgold.pipeline_content(nb_name, label, {nb_name: r["id"]}, ws)
    pl = create_item_with_definition("dataPipelines", "DataPipeline",
                                     _notebook.pipeline_envelope(name, out["pipeline"]["content"], out["pipeline"]["description"]),
                                     ws, token_provider=token)
    out["result"][name] = {k: v for k, v in pl.items() if k != "body"}
    if pl.get("status") != "Succeeded":
        return _step_failed(out, name, pl, PIPELINE_SCOPE, f"creating the pipeline {name!r}")
    out["result"]["status"] = "Succeeded"
    if (run_once or spec) and pl.get("id"):
        from .deploy import send
        headers = {"Authorization": f"Bearer {token()}", "Content-Type": "application/json"}

        def http(method, url, **kw):
            return send(method, url, headers, write=method != "get", timeout=30, **kw)
        jobs_ctx = PIPELINE_JOBS.get() or {}
        out["result"].update(_jobs.apply(http, ws, pl["id"], name, run_once, spec, ours=jobs_ctx.get("schedule_ids") or (),
                                         wait_seconds=jobs_ctx.get("wait", _jobs.RUN_WAIT_SECONDS),
                                         scopes=_jobs.token_scopes(token()), **_execute_admin()))
    return json.dumps(out, indent=2, default=str)


def _pipeline_placeholder(notebook: str) -> str:
    from . import pipeline as _pipeline
    return _pipeline.placeholder(notebook)


def _pipeline_not_run() -> str:
    from . import pipeline as _pipeline
    return _pipeline.NOT_RUN


def _start_review(workspace: str, source: str, schema: str, step: str, plan: dict, sample: bool, ctx) -> dict | None:
    """WB13 (#66, #71): step 6 on your own data reads review_plan's file with the checks counted (counts only, no row
    values), so the card can ask about each open link with its evidence; step 4 reads it without counting, for the small
    map. None elsewhere; {error} when it cannot be read (the step
    then keeps its Record my decisions button)."""
    if sample:
        return None
    c = {"workspace": (workspace or "").strip() or None, "source": (source or "").strip() or None,
         "schema": (schema or "").strip() or None}
    now = _start_flow.current((step or "").strip().lower() or None, c)
    if now not in ("check", "decide"):                      # SM2: Check counts the map, the rows and the totals itself
        return None
    try:
        rv = _review_file(c["workspace"], c["source"], c["schema"], plan.get("keys"), plan.get("confirmed"), None, None,
                          True, None, 60, ctx, products=now == "check", documents=now == "check")
        from . import guided_studio                         # VL4b: kept for /app's studio view only while it is on
        guided_studio.saw_review(rv)
        return rv
    except Exception as e:                                       # noqa: BLE001 - the step keeps its review_plan button
        return {"error": (str(e) or type(e).__name__).splitlines()[0][:200]}


def _start_dry_links(workspace: str, source: str, schema: str, step: str, plan: dict, sample: bool, ctx) -> list | None:
    """APDL2: the document links the dry run's line names, on a plan over several schemas only. With review_plan's file
    as plan.previous (the file the Krusgraph item's Decide step keeps), its counted links and their decisions; else the
    D0 and D1 candidates by name (plan_backend's, nothing counted). None elsewhere, on the sample, and when it cannot be
    read: the dry run stays as it was. Read-only: nothing here accepts a link."""
    from . import cross_match as _X, document_links as _DL, review as _review
    c = {"workspace": (workspace or "").strip() or None, "source": (source or "").strip() or None,
         "schema": (schema or "").strip() or None}
    if sample or not all(c.values()) or _multi_schema.SEP not in c["schema"]:
        return None
    if _start_flow.current((step or "").strip().lower() or None, c) != "dry_run":
        return None
    try:
        if plan.get("previous") is not None:
            prev = _review.read(plan["previous"])
            got = [m for m in prev.get("document_links") or [] if isinstance(m, dict) and m.get("id")]
            if got:
                return _DL.merge(got, got)
        s, execute = _connected(c["workspace"], c["source"], c["schema"], ctx)
        try:
            if not _multi_schema.is_multi(s.schema):
                return None
            return [{**m, "type": "document_link", "review": "proposed"} for m in _DL.candidates(_X.dotted(s))] or None
        finally:
            getattr(execute, "close", lambda: None)()
    except Exception:                                                    # noqa: BLE001 - the dry run is never broken by it
        return None


@mcp.prompt(name=_start_flow.PROMPT, title=_start_flow.PROMPT_TITLE,
            description="A guided path from your workspace to a checked plan and a dry run of what would be built; "
                        "nothing is created until you confirm the names. Leave the field empty for your own Fabric "
                        "data, or type yes for the synthetic shop sample.")
def start_prompt(use_sample: _p.StartPromptSample = "") -> str:
    # WB12 (#75): the dialog showed a bare "Sample" field; the argument is named and described as the question it is
    return _start_flow.prompt_text(_start_flow.wants_sample(use_sample))


from . import stuck as _stuck  # noqa: E402  (COACH1: three ways on for a person who does not get further)
_stuck.identity = _identity
if _stuck.on():                                              # KRUSGRAPH_STUCK_COACH, off by default, read here at start
    @mcp.prompt(name=_stuck.PROMPT, title=_stuck.PROMPT_TITLE, description=_stuck.PROMPT_ABOUT)
    def stuck_prompt(ctx: Context = None) -> str:
        return _stuck.prompt_text(ctx)


@mcp.tool(title="List workspaces", annotations=RO)
@safe
def list_workspaces(ctx: Context = None) -> str:
    """Lists the Fabric workspaces the signed-in account can see. Takes no arguments. Returns JSON {workspaces: [{id, name,
    capacity}]}; the name or id is the `workspace` of the other tools. Read-only. Errors: {error, kind, hint}."""
    return json.dumps({"workspaces": _workspaces(_headers(ctx))}, indent=2)


@mcp.tool(title="List data sources in a workspace", annotations=RO)
@safe
def list_sources(workspace: _p.Workspace, ctx: Context = None) -> str:
    """Lists the data sources in one workspace (lakehouses, warehouses, SQL databases, mirrored databases and catalogs) and
    its API for GraphQL items. Requires a workspace. Returns JSON {workspace, sources: [{name, id, type}],
    graphql_apis: [{name, id}]}; a source's name is the `source`, an API's name the `api` of the other tools.
    Read-only. Errors: {error, kind, hint}."""
    import requests
    headers = _headers(ctx)
    workspace = _workspace_id(workspace, headers)
    out = {"workspace": workspace, "sources": [], "graphql_apis": []}
    url = f"{FABRIC}/v1/workspaces/{workspace}/items"
    while url:
        r = requests.get(url, headers=headers, timeout=30)
        r.raise_for_status()
        body = r.json()
        for it in body.get("value", []):
            if it.get("type") in SOURCE_ITEM_TYPES:
                out["sources"].append({"name": it["displayName"], "id": it["id"], "type": it["type"]})
            elif it.get("type") == "GraphQLApi":
                out["graphql_apis"].append({"name": it["displayName"], "id": it["id"]})
        url = _next_page(body, url)
    return json.dumps(out, indent=2)


@mcp.tool(title="List tables and columns", annotations=RO)
@safe
def list_tables(workspace: _p.Workspace, source: _p.Source, schema: _p.Schema = "dbo", tables: _p.TablesShown = None, detail: _p.Detail = "auto",
                sync_sql_endpoint: _p.SyncSqlEndpoint = False, ctx: Context = None) -> str:
    """Lists the tables and columns with types in one schema of a source, and every schema of the source (schemas).
    Requires workspace and source. Returns JSON (a column count per table in summary form). Read-only. Errors:
    {error, kind, hint}."""
    synced = _sql_sync(workspace, source, ctx) if sync_sql_endpoint else None   # TBL1: only when asked
    try:
        p, _, _ = _plan(workspace, source, schema, None, None, ctx)
    except SchemaEmpty:                                        # n218: dbo empty in a schema-enabled lakehouse: list them
        gap = _table_gap_of(workspace, source, [], ctx, bool(sync_sql_endpoint), schema=schema)
        if gap and gap["state"] == "gap":                      # TBL1: none visible yet, but Fabric lists Delta tables
            return json.dumps({"schema": schema, "tables": [], "summary": " ".join(gap["words"]), "table_gap": gap,
                               **({"sql_endpoint_sync": synced} if synced else {})}, indent=2)
        schemas = _candidate_schemas(_schemas_or_none(workspace, source, ctx) or [])
        if schemas:
            return json.dumps({**_schema_choice(source, schemas),
                               "summary": f"{schema!r} has no tables in {source}. "
                                          + _schema_choice(source, schemas)["summary"].replace("Which one should be planned?", "Which one should be listed?"),
                               "hint": "The schema is the user's choice; list_tables with schema set to one of these lists its tables."}, indent=2)
        raise
    schema = p.schema.schema                                   # n175: the name the metadata returns
    keep = _compact.match_tables(p.schema, tables)
    if _compact.pick_detail(detail, len(keep) if keep is not None else len(p.schema)) == "summary":
        text = _bounded(_compact.tables_summary(p.schema, keep), MAX_RESULT_CHARS, _compact.NARROW_HINT)
    else:
        text = _bounded(_compact.tables_full(p.schema, keep), MAX_RESULT_CHARS, _compact.NARROW_HINT)
    return _with_gap(_with_schemas(text, _schemas_or_none(workspace, source, ctx)), workspace, source,
                     [t.name for t in p.schema], ctx, bool(sync_sql_endpoint), synced, schema)


def _sql_sync(workspace: str, source: str, ctx) -> dict:
    """TBL1 (table_gap.sync): the explicit sync of the source's SQL analytics endpoint, with the signed-in person's
    token, before the read. Never raises: a failure is the answer's sql_endpoint_sync, and the read goes ahead."""
    import requests
    try:
        headers = _headers(ctx)
        ws = _workspace_id(workspace, headers)
        item = _resolve_source(ws, source, headers)
    except Exception as e:  # noqa: BLE001 — the read that follows answers any error about the source itself
        return {"state": "failed", "kind": "not_found", "error": f"The source could not be found to sync ({type(e).__name__}).",
                "hint": "Check the workspace and source names."}
    from .workload_api import token_scopes                   # the workload's token says its permissions; else None
    from . import endpoint_cases as _see2
    scopes = token_scopes()
    if _see2.on():                                           # SEE2: one more try after a temporary failure
        return _see2.sync(lambda: _table_gap.sync(requests, headers, ws, item, scopes))
    return _table_gap.sync(requests, headers, ws, item, scopes)


def _table_gap_of(workspace: str, source: str, visible, ctx, asked: bool = False, quiet=("no_gap", "skipped", "not_read"),
                  schema: str | None = None) -> dict | None:
    """TBL1 (table_gap.compare): Fabric's own table list of a lakehouse against the names its SQL analytics endpoint
    showed, or None when there is nothing to say (not a lakehouse, no gap and nothing asked). Never raises."""
    import requests
    try:
        headers = _headers(ctx)
        ws = _workspace_id(workspace, headers)
        item = _resolve_source(ws, source, headers)
        from . import endpoint_cases as _see2
        if item.get("type") == "SQLDatabase" and _see2.on():  # SEE2 case 3: the mirroring list this call's read saw
            return _see2.sqldb_gap(_SEE2_FEED.get(), schema or "dbo", list(visible or []), asked)
        if item.get("type") != "Lakehouse":
            return None
        lake = None
        if item.get("schemas_enabled") is not True:
            try:
                from .csn_onelake import OneLake
                tok = auth.onelake(ctx)
                lake = OneLake(ws, item["id"], tok) if tok else None
            except Exception:  # noqa: BLE001 — no OneLake sign-in: Fabric's own list only
                lake = None
        others = None
        if item.get("schemas_enabled") is True and schema:     # SEE1: the tables in the lakehouse's other schemas
            others = [x for x in _schemas_or_none(workspace, source, ctx) or []
                      if str(x.get("schema", "")).lower() not in {p.lower() for p in _multi_schema.parts(schema)}
                      and str(x.get("schema", "")).lower() not in ("sys", "information_schema", "queryinsights", "_rsc")]
        gap = _table_gap.compare(item, visible, requests, headers, ws, lake, others)
        if _see2.on():                                          # SEE2 case 2: the OneLake security line after a sync
            gap = _see2.extend(gap, None, asked)
    except Exception:  # noqa: BLE001 — the comparison never fails the read
        return None
    if gap and gap.get("causes"):                               # SEE1: a named cause is always said
        return gap
    return gap if _table_gap.worth_saying(gap, asked, quiet) else None


def _with_gap(text: str, workspace: str, source: str, visible, ctx, asked: bool, synced: dict | None,
              schema: str | None = None) -> str:
    """An answer (JSON text) with TBL1's table_gap and, when asked, sql_endpoint_sync."""
    text = _ignite.with_key(text, "sql_endpoint_sync", synced)
    return _ignite.with_key(text, "table_gap", _table_gap_of(workspace, source, visible, ctx, asked, schema=schema))


def _schemas_or_none(workspace: str, source: str, ctx) -> list[dict] | None:
    """n218: every schema of the source that holds tables, or None when they cannot be read (the answer stands)."""
    try:
        return _source_schemas(workspace, source, ctx)
    except Exception:  # noqa: BLE001
        return None


def _with_schemas(text: str, schemas: list[dict] | None) -> str:
    """list_tables' answer with `schemas` (every schema of the source and its table count) when there is more than one."""
    if not schemas or len(schemas) < 2:
        return text
    try:
        data = json.loads(text)
    except ValueError:
        return text
    if not isinstance(data, dict):
        return text
    return json.dumps({**data, "schemas": schemas}, indent=2)


@mcp.tool(title="Plan keys and relationships (nothing deployed)", annotations=RO)
@safe
def plan_backend(workspace: _p.Workspace, source: _p.Source, schema: _p.PlanSchema = None, keys: _p.Keys = None,
                 confirmed: _p.Confirmed = None, tables: _p.TablesShown = None, detail: _p.Detail = "auto",
                 mermaid: _p.Mermaid = True, drawio: _p.Drawio = "", csn_path: _p.CsnPath = None,
                 refresh_metadata: _p.RefreshMetadata = False, repo_hints: _p.RepoHints = None, ctx: Context = None) -> str:
    """Infers primary and foreign keys for a lakehouse, warehouse or SQL database schema, SAP
    tables included. Requires workspace and source. Returns JSON: keys and relationships each with its
    rule (K0–K6, R0–R6, SAP pack), ambiguous columns, keyless tables, suggested composite keys and a Mermaid ER
    diagram. R5 counts code and role columns on the rows (at most 20 read-only queries); candidates stay proposed.
    Changes nothing. Without schema, several schemas get {choose_schema, schemas}. Errors: {error, kind, hint}."""
    mark = _repo_hints_set(repo_hints)                                 # SCAN2: None with KRUSGRAPH_REPO_HINTS off
    try:
        return _plan_backend_call(workspace, source, schema, keys, confirmed, tables, detail, mermaid, drawio, csn_path,
                                  refresh_metadata, ctx)
    finally:
        if mark is not None:
            REPO_HINTS.reset(mark)


def _plan_backend_call(workspace, source, schema, keys, confirmed, tables, detail, mermaid, drawio, csn_path,
                       refresh_metadata, ctx) -> str:
    # TBL1: plan_backend says table_gap; the sync itself is list_tables' and start's sync_sql_endpoint (the read-only
    # listing's size cap, tests/test_tool_descriptions.py, leaves no room for a third parameter). PERM1: IGF1's
    # refresh_metadata, never listed (ignite.HIDDEN), is accepted as an alias that does exactly what sync_sql_endpoint does.
    sync_sql_endpoint = bool(refresh_metadata)
    synced = _sql_sync(workspace, source, ctx) if sync_sql_endpoint else None
    _SEEN_TABLES.set(None)
    try:
        text = _plan_backend(workspace, source, schema, keys, confirmed, tables, detail, mermaid, drawio, csn_path, ctx)
    except SchemaEmpty:                                       # TBL1: none visible yet; Fabric may list Delta tables
        gap = _table_gap_of(workspace, source, [], ctx, sync_sql_endpoint, schema=schema)
        if not gap or gap["state"] != "gap":
            raise
        return json.dumps({"error": f"No table of {source!r} is visible through its SQL analytics endpoint yet. "
                                    + " ".join(gap["words"]), "kind": "source_not_ready",
                           "hint": "Call list_tables with sync_sql_endpoint=true, then plan again; or sync the endpoint in Fabric.",
                           "table_gap": gap, **({"sql_endpoint_sync": synced} if synced else {})}, indent=2)
    return _plan_gap(text, workspace, source, schema, ctx, sync_sql_endpoint, synced)


def _plan_gap(text: str, workspace: str, source: str, schema, ctx, asked: bool, synced: dict | None) -> str:
    """TBL1: plan_backend's answer with table_gap (a lakehouse's tables its SQL analytics endpoint does not show yet)
    and sql_endpoint_sync. The names the endpoint showed are those of this call's own read (_SEEN_TABLES); an answer
    without a read (a schema choice) or an error gets only the sync's outcome."""
    seen = _SEEN_TABLES.get()
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        data = None
    if seen is None or not isinstance(data, dict) or "error" in data or "choose_schema" in data:
        return _ignite.with_key(text, "sql_endpoint_sync", synced)
    return _with_gap(text, workspace, source, seen, ctx, asked, synced, schema)


def _repo_hints_set(given):
    """SCAN2: with KRUSGRAPH_REPO_HINTS on and repo_hints given, the checked hints for the plans this call makes (a token
    to reset); None otherwise, and the call is what it was before (off, the parameter is not listed and is ignored)."""
    from . import repo_hints as _repo
    if not _repo.on() or not given:
        return None
    return REPO_HINTS.set(_repo.parse_hints(given))


def _plan_backend(workspace, source, schema, keys, confirmed, tables, detail, mermaid, drawio, csn_path, ctx) -> str:
    chosen = None
    if not (schema or "").strip():                                    # n169: the call named no schema
        schemas = _candidate_schemas(_source_schemas(workspace, source, ctx))   # n227: never krusgraph_quarantine
        if len(schemas) > 1:
            return json.dumps(_schema_choice(source, schemas), indent=2)
        schema = chosen = schemas[0]["schema"] if schemas else "dbo"
    if (drawio or "").strip():                                        # n228: the map, the model draft or the data flow as a file
        return _with_schema_chosen(_drawio_file(drawio, workspace, source, schema, keys, confirmed, tables, ctx), chosen)
    p, item, _ = _plan(workspace, source, schema, keys, confirmed, ctx, rows=True, **({"csn_path": csn_path} if csn_path else {}))
    schema = p.schema.schema                                   # n175: the name the metadata returns
    from . import landing as _landing
    landed = _landing.for_plan(p, (item or {}).get("type"))   # AM1 (I-41): what landed the tables, a hint (DV1: applied for Link to Fabric)
    from . import csn_onelake as _csn_onelake
    csn_digest = _csn_onelake.digest(p)                        # CSN2: which file each CSN key and link came from
    keep = _compact.match_tables(p.schema, tables)
    shown = _compact.sub_plan(p, keep)
    _pictures.keep("map", lambda: _pictures.map_from_plan(shown))                # n170: the map on the card
    _pictures.keep("words", lambda: _mcp_apps_words.plan_facts(p))              # n172: the card's summary in short sentences
    suggested = [s for s in _evidence.suggest_composite_keys(p) if keep is None or s["table"] in keep]
    products = _data_products(p)                                     # DP2: catalog data products, names and keys only
    cross = _cross_schema(p)                                         # MLD/MLE: X2 and X4 candidates between the schemas, names only
    docs = _document_links(p)                                        # DL1: D0 and D1 between the systems' documents, names only
    same = _plan_matches.section(p)                                  # E2E1: only with KRUSGRAPH_PLAN_MATCHES
    if _compact.pick_detail(detail, len(shown.schema)) == "summary":
        body = _coverage.attach(_compact.plan_summary(shown, suggested, f"{len(shown.schema)} of {len(p.schema)} tables shown" if keep else ""),
                                p, first=_coverage.EVIDENCE_FIRST, keep=keep)          # n226: evidence state and coverage
        if csn_digest:
            body["csn"] = csn_digest
        if (repo := _repo_digest(p)):                               # SCAN2: only with repo_hints
            body["repo"] = repo
        if landed:
            body["landing"] = landed
        _with_products(body, _products_short(products))                  # JPATH1: names and counts; detail="full" has the rest
        if cross:
            body["cross_schema"] = cross
        if docs:
            body["document_links"] = docs
        if same:
            body["same_across_systems"] = same
        text = _bounded(body, MAX_RESULT_CHARS, _compact.NARROW_HINT)
    else:
        body = _coverage.attach(_compact.plan_full(shown, suggested, mermaid=bool(mermaid), states=_coverage.entry_states(p)),
                                p, per_item=False)
        if csn_digest:
            body["csn"] = csn_digest
        if (repo := _repo_digest(p)):                               # SCAN2: only with repo_hints
            body["repo"] = repo
        if landed:
            body["landing"] = landed
        _with_products(body, products)
        if cross:
            body["cross_schema"] = cross
        if docs:
            body["document_links"] = docs
        if same:
            body["same_across_systems"] = same
        text = _bounded(body, MAX_RESULT_CHARS, _compact.NARROW_HINT, drop=("mermaid",))
    return _with_schema_chosen(text, chosen)


def _repo_digest(p) -> dict | None:
    """SCAN2: what the repo's declarations put in the plan, with file and line; None for a plan without repo_hints."""
    if not getattr(p, "repo_hints", None):
        return None
    from . import repo_hints as _repo
    return _repo.digest(p)


def _cross_schema(p, execute=None, limit: int | None = None) -> dict | None:
    """MLD: on a plan over several schemas, the links between them (cross_links.py): X2 candidates by name and key and
    MLE's X4 by a weaker name (plan_backend), or with `execute` each counted on the rows (validate_plan, at most
    cross_links.MAX_COUNTED X2 and cross_links.MAX_WEAK X4
    statements). None for a plan over one schema, or with no candidate: its answer stays exactly as it was."""
    from . import cross_links as _XL
    if not _multi_schema.is_multi(p.schema.schema):
        return None
    if execute is None:
        found = _XL.candidates(p)
        counted = False
    else:
        from .dialects import of as _dialect
        found = _XL.count(p, execute, _dialect(execute), limit=_XL.MAX_COUNTED if limit is None else limit)
        counted = True
    if not found["candidates"] and not found["not_same_type"]:
        return None
    return _XL.answer(found, counted)


from . import plan_matches as _plan_matches  # noqa: E402  (E2E1)
from . import sie_ledger as _sie_ledger  # noqa: E402  (REPAMT1)


def _document_links(p, execute=None) -> dict | None:
    """DL1: on a plan over several schemas, the links between the systems' documents (document_links.py): D0 and D1
    candidates by name (plan_backend), or with `execute` each counted on the rows (validate_plan, at most
    document_links.MAX_COUNTED statements). None for a plan over one schema or with no candidate: the answer stays as
    it was. A document link is never a relationship of the plan; a person accepts it in the item's Decide step."""
    from . import cross_match as _X, document_links as _DL
    if not _multi_schema.is_multi(p.schema.schema):
        return None
    s = _X.dotted(p.schema)
    try:
        if execute is None:
            found, counted = {"candidates": _DL.candidates(s)}, False
        else:
            from .dialects import of as _dialect
            found, counted = _DL.count(s, execute, _dialect(execute)), True
    except Exception:                                                    # noqa: BLE001 - never breaks the plan or check
        return None
    if not found["candidates"]:
        return None
    return _DL.answer(found, counted)


def _data_products(p, validation: dict | None = None, execute=None) -> dict | None:
    """DP2: which catalog data products the tables are, with confidence and evidence, and what each process can and
    cannot answer (data_product_match.py). FIX6: when the catalog cannot be read the field says so and names the file.
    None when the match itself fails: the answer it sits in stands without it."""
    from . import data_product_catalog as _dpc, data_product_match as _dpm
    try:
        return _dpm.brief(_dpm.suggest(p, validation, execute), max_tables=25)
    except _dpc.CatalogUnreadable as e:
        return _dpc.not_read(e)
    except Exception:                                                    # noqa: BLE001 - never breaks the plan or check
        return None


def _products_short(products: dict | None) -> dict | None:
    """JPATH1: data_products for plan_backend's summary: the line, each process by name with its counts, and each table's
    product. The processes' questions and each table's role, confidence and evidence stay in detail="full" and in
    validate_plan's answer (measured in examples/graph_map_measure: most of the summary on a small schema)."""
    if not products or products.get("catalog"):                            # FIX6: not read, said as it is
        return products
    out = {"line": products.get("line", "")}
    procs = products.get("processes") or []
    if procs:
        out["processes"] = {p["title"]: (f"{len(p.get('present') or [])} of "
                                         f"{len(p.get('present') or []) + len(p.get('partial') or []) + len(p.get('missing') or [])} present"
                                         + (f", {len(p['partial'])} partial" if p.get("partial") else "")
                                         + (f"; missing: {', '.join(p['missing'])}" if p.get("missing") else ""))
                            for p in procs}
    tables = products.get("tables") or []
    if tables:
        out["tables"] = {t["table"]: t["product"] for t in tables}
    if products.get("tables_not_shown"):
        out["tables_not_shown"] = products["tables_not_shown"]
    if products.get("suggestions"):                                        # DPROD1: one sentence per suggested product
        from . import product_suggestions as _more
        out["suggestions"] = _more.lines(products["suggestions"])
    out["more"] = ("detail=\"full\" (or validate_plan) has each process's questions and each table's role, confidence "
                   "and evidence")
    return out


def _with_products(body: dict, products: dict | None) -> None:
    """DP2: `data_products` in an answer only where it fits; on a large schema its line alone, so the keys and links the
    answer is for are never pushed out."""
    if not products:
        return
    size = len(json.dumps(body, indent=2, default=str))
    if size + len(json.dumps(products, indent=2)) < MAX_RESULT_CHARS - 2000:
        body["data_products"] = products
    elif products.get("suggestions") and size + len(json.dumps(_products_short(products), indent=2)) < MAX_RESULT_CHARS - 2000 \
            and "products" in products:
        body["data_products"] = _products_short(products)                  # DPROD1: the sentences before the line alone
    elif size + 600 < MAX_RESULT_CHARS - 2000:
        body["data_products"] = {"line": products["line"], "more": "validate_plan's answer has each table's product, "
                                                                   "confidence and evidence; tables=[...] narrows it"}


def _drawio_file(which: str, workspace: str, source: str, schema: str, keys, confirmed, tables, ctx) -> str:
    """n228: plan_backend(drawio=...): one of Krusgraph's diagrams as a draw.io file (drawio.py), from the same plan the
    JSON answer gives. Read-only: the map needs the plan; the model draft and the data flow also what the drafts read of
    the source item (its name, its SQL endpoint, whether it has schemas). Answers {filename, mime_type, content, ...}."""
    from . import drawio as _drawio
    from .infer import PlanInputError
    if str(which).strip().lower() not in _drawio.WHICH:
        raise PlanInputError('drawio: "map", "model" or "flow"')
    if _drawio.WHICH[str(which).strip().lower()] == "map":
        p, _, _ = _plan(workspace, source, schema, keys, confirmed, ctx, rows=True)
        info = None
    else:
        p, info = _source_inputs(workspace, source, schema, keys, confirmed, ctx)
    keep = _compact.match_tables(p.schema, tables)
    return json.dumps(_drawio.export(which, p, info, f"{source}.{p.schema.schema}", keep, MAX_RESULT_CHARS - 1500), indent=2)


# n169: the schemas of a source that hold tables, for plan_backend called without a schema. INFORMATION_SCHEMA.TABLES
# on the SQL endpoint; base tables only (a views schema such as krusgraph is not a choice), system schemas left out.
SCHEMAS_SQL = """
SELECT TABLE_SCHEMA, COUNT(*) AS TABLE_COUNT
FROM INFORMATION_SCHEMA.TABLES
WHERE TABLE_TYPE = 'BASE TABLE' AND TABLE_SCHEMA NOT IN ('sys', 'INFORMATION_SCHEMA', 'queryinsights', 'guest')
GROUP BY TABLE_SCHEMA
ORDER BY TABLE_SCHEMA
"""


def _source_schemas(workspace: str, source: str, ctx) -> list[dict]:
    """[{schema, tables}] of the source, most tables first is not implied: in name order."""
    headers = _headers(ctx)
    workspace = _workspace_id(workspace, headers)
    item = _resolve_source(workspace, source, headers)
    execute = _execute_factory(item, auth.sql(ctx))
    try:
        rows = list(execute(SCHEMAS_SQL))
    finally:
        getattr(execute, "close", lambda: None)()
    return [{"schema": str(r["TABLE_SCHEMA"]), "tables": int(r["TABLE_COUNT"] or 0)} for r in rows
            if r.get("TABLE_SCHEMA") and int(r.get("TABLE_COUNT") or 0) > 0]


# n227: Krusgraph's own quarantine tables are never something to plan (mcp_apps_build.OWN_SCHEMAS).
def _candidate_schemas(schemas: list[dict]) -> list[dict]:
    kept = [s for s in schemas if str(s.get("schema", "")).lower() not in _mcp_apps_build.OWN_SCHEMAS]
    return kept or schemas


def _schema_choice(source: str, schemas: list[dict]) -> dict:
    listed = ", ".join(f"{s['schema']} ({s['tables']} {'table' if s['tables'] == 1 else 'tables'})" for s in schemas)
    return {"choose_schema": True,
            "summary": f"{source} has {len(schemas)} {'schema' if len(schemas) == 1 else 'schemas'} with tables: {listed}. "
                       "Which one should be planned?",
            "schemas": schemas,
            "hint": "The schema is the user's choice; plan_backend with schema set to one of these plans it. Nothing was "
                    "planned: picking one would plan tables the user may not mean."}


def _with_schema_chosen(text: str, chosen: str | None) -> str:
    """plan_backend's answer with `schema_chosen` when the call named no schema and the source has one (or none)."""
    if chosen is None:
        return text
    try:
        data = json.loads(text)
    except ValueError:
        return text
    if not isinstance(data, dict):
        return text
    return json.dumps({"schema_chosen": chosen, **data}, indent=2)


def _connected(workspace: str, source: str, schema: str, ctx, csn_path: str | None = None):
    """(plan inputs) the source's schema plus an open SQL connection; the caller closes it. CSN2: the connection carries
    the CSN files found in the lakehouse's Files (csn_found), which _hosted_plan plans with."""
    headers = _headers(ctx)
    workspace = _workspace_id(workspace, headers)
    item = _resolve_source(workspace, source, headers)
    found = _lakehouse_csn(workspace, item, ctx, csn_path)
    unused = _lakehouse_unused(workspace, item, ctx)                       # MK2
    execute = _execute_factory(item, auth.sql(ctx))
    _attach_csn(execute, found, unused)
    try:
        execute.source_item = item                                         # the sensitivity label, for the answers that show values
    except AttributeError:
        pass
    try:
        s = _multi_schema.read(_fabric.PLATFORM.read_schema, execute, schema)   # SM5: "sap+crm" reads both
    except Exception:
        getattr(execute, "close", lambda: None)()
        raise
    _SEEN_TABLES.set([t.name for t in s])                                  # TBL1: what the SQL endpoint showed
    _see2_feed(item, execute)                                              # SEE2: nothing with the switch off
    if len(s) == 0:
        getattr(execute, "close", lambda: None)()
        raise SchemaEmpty(f"Schema {schema!r} has no tables in {source!r} (workspace {workspace}); it may not exist in this source.")
    _note_schema(schema, s.schema)                                         # n175: "Shop" typed, "shop" read and queried
    return s, execute


_EVIDENCE_COUNTS = re.compile(r"^\d+ of \d+ keys unique, \d+ of \d+ relationships hold without orphans")


def _one_count_summary(plan, out: dict, keep) -> str:
    """BL39 (C-31): validate_plan's summary says counts.summary's numbers, the same the review, the receipt and the cards
    say: a link to a table whose key is not unique fails, and what this call did not count is "not counted", never
    left out of the total. What follows the counts in evidence.validate's line (checked n of m, the time budget,
    resume_from) is kept after it."""
    from . import counts as _counts
    sentence = _counts.summary(plan, out, tables=sorted(keep) if keep is not None else None)["sentence"]
    old = str(out.get("summary") or "")
    m = _EVIDENCE_COUNTS.match(old)
    if not m:
        return sentence
    rest = old[m.end():].strip().lstrip(";").strip()
    if rest.startswith("(") and rest.endswith(")"):
        rest = rest[1:-1]
    elif rest.startswith("(") and ")" in rest:
        rest = rest[1:].replace(")", "", 1)
    return sentence + (f" {rest[0].upper()}{rest[1:]}." if rest else "")


@mcp.tool(title="Check a schema's keys and links against the rows", annotations=RO, meta=_mcp_apps.tool_meta())
@safe
def validate_plan(workspace: _p.Workspace, source: _p.Source, schema: _p.Schema = "dbo", keys: _p.Keys = None,
                  confirmed: _p.Confirmed = None, max_items: _p.MaxItems = 60, detail: _p.ValidateDetail = "summary",
                  profile: _p.Profile = False, sql_sums: _p.SqlSums = False, fixes: _p.Fixes = False, review: _p.Review = None,
                  tables: _p.CheckTables = None, resume_from: _p.ResumeFrom = 0, csn_path: _p.CsnPath = None,
                  query: _p.CheckQuery = None, refresh_metadata: _p.RefreshMetadata = False, receipt: _p.Receipt = False,
                  repo_hints: _p.RepoHints = None, ossie: _p.OssieText = None, ctx: Context = None) -> str:
    """Checks the plan against the rows: whether each key is unique and non-null, references with no target (orphans),
    and header amounts a join would repeat on lines (doubled totals).
    For "check shop", "run a check". Requires workspace and source; keys, confirmed as in plan_backend. Returns
    counts and each item's evidence state, never row values; past the time budget, "not checked (time)" and a
    resume_from. Read-only. Errors: {error, kind, hint}."""
    if ossie is not None:                                              # OSSIE2: the document's keys and links, not the plan's
        unused = [n for n, v in (("profile", profile), ("sql_sums", sql_sums), ("fixes", fixes), ("review", review), ("query", query),
                                 ("refresh_metadata", refresh_metadata), ("receipt", receipt), ("repo_hints", repo_hints)) if v]
        return _validate_ossie(workspace, source, schema, keys, confirmed, max_items, tables, resume_from, csn_path, ossie, unused, ctx)
    mark = _repo_hints_set(repo_hints)                                 # SCAN2: None with KRUSGRAPH_REPO_HINTS off
    try:
        return _validate_plan(workspace, source, schema, keys, confirmed, max_items, detail, profile, sql_sums, fixes, review,
                              tables, resume_from, csn_path, query, refresh_metadata, receipt, ctx)
    finally:
        if mark is not None:
            REPO_HINTS.reset(mark)


def _validate_ossie(workspace, source, schema, keys, confirmed, max_items, tables, resume_from, csn_path, document, unused, ctx) -> str:
    """OSSIE2: validate_plan(ossie=...), an Ossie document's or a Fabric semantic view's declared keys and links counted
    against the rows (ossie_check.py). The document is read before anything in Fabric is, so a document that cannot be
    read costs no query."""
    from . import ossie_check as _ossie_check
    from .infer import PlanInputError
    try:
        _ossie_check.read(document)
    except _ossie_check.DocumentError as e:
        raise PlanInputError(f"ossie: {e}") from None
    s, execute = _connected(workspace, source, schema, ctx, **({"csn_path": csn_path} if csn_path else {}))
    try:
        p = _hosted_plan(s, keys, confirmed, execute)
        out = _ossie_check.check(p, execute, document, max_items, resume_from, _compact.match_tables(p.schema, tables))
    finally:
        getattr(execute, "close", lambda: None)()
    if unused:
        out["arguments_not_used"] = {"names": unused, "note": "With ossie, only the document's keys and links are counted."}
    return _bounded(out, MAX_RESULT_CHARS, "Pass tables=[...] for the items of fewer tables.")


PATH_AGREEMENT = "KRUSGRAPH_PATH_AGREEMENT"


def _path_agreement_on() -> bool:
    """GRAPH2b: KRUSGRAPH_PATH_AGREEMENT=1 or true counts, in validate_plan, whether two paths between the same tables
    lead to the same row (path_agreement.py). Off (unset, empty, 0, false): every answer is as before."""
    return os.environ.get(PATH_AGREEMENT, "").strip().lower() in {"1", "true"}


def _with_path_agreement(p, execute, validation: dict | None, tables=None, max_items: int = 200) -> dict | None:
    """GRAPH2b: validation with path_agreement added when the switch is on (the counts it needs are validation's keys);
    validation unchanged otherwise. Never changes which relationship is active."""
    if validation is None or not _path_agreement_on():
        return validation
    from . import path_agreement as _pa
    validation["path_agreement"] = _pa.check(p, execute, validation, tables=tables,
                                             limit=min(_pa.MAX_PAIRS, max(1, int(max_items))))
    return validation


def _validate_plan(workspace, source, schema, keys, confirmed, max_items, detail, profile, sql_sums, fixes, review, tables,
                   resume_from, csn_path, query, refresh_metadata, receipt, ctx) -> str:
    from . import privacy as _privacy, profile as _profile
    detail = _evidence.pick_detail(detail)
    _profile.options(profile)
    if review is not None and fixes:                                    # n155: the review file's keys and decisions
        from . import review as _review
        rv = _review.read(review)
        keys, confirmed = _review.merge_arguments(_review.carried_arguments(rv), keys, confirmed)
    synced = _sql_sync(workspace, source, ctx) if refresh_metadata else None   # PERM1: the alias of sync_sql_endpoint
    s, execute = _connected(workspace, source, schema, ctx, **({"csn_path": csn_path} if csn_path else {}))
    schema = s.schema                                   # n175: the name the metadata returns
    try:
        p = _hosted_plan(s, keys, confirmed, execute)
        if query and not tables:                                        # AG1: count the tables the query names
            from . import query_check as _query_check
            tables = _query_check.tables_named(p, query) or None
        keep = _compact.match_tables(p.schema, tables)                  # n226: tables= scopes the check
        stepped = _tool_result.counted("keys and relationships counted")   # MCPERR1: None unless KRUSGRAPH_PROGRESS and a token
        out, prof = _profile.validate_with_profile(p, execute, max(1, min(int(max_items), 200)), profile,   # n132
                                                   tables=sorted(keep) if keep is not None else None,
                                                   resume_from=max(0, int(resume_from or 0)),
                                                   **({"on_step": stepped} if stepped else {}))
        label = _privacy.label_of(getattr(execute, "source_item", None))
        products = _data_products(p, out, execute)                      # DP2: confirmed by the same counts
        cross = _cross_schema(p, execute) if not resume_from else None   # MLD: the links between the schemas, counted (X3)
        docs = _document_links(p, execute) if not resume_from else None  # DL1: the document links, counted
        same = _plan_matches.section(p, execute) if not resume_from else None   # E2E1: only with KRUSGRAPH_PLAN_MATCHES
        books = _sie_ledger.section(p, execute) if not resume_from else None    # REPAMT1: L7, only with KRUSGRAPH_SIE4
        from . import sap_bw as _sap_bw, sap_move as _sap_move          # SAPMIG1: old and new compared; only with KRUSGRAPH_SAP_MOVE
        moved = _sap_move.section(p, execute, keep) if not resume_from else None
        bw_logs = _sap_bw.section(p, execute) if not resume_from else None
        from . import sap_flow as _sap_flow                             # SR3: the SAP process flow, F1 to F8, counted
        flow = _sap_flow.check(p, execute) if not resume_from and _sap_flow.applies(p) else None
        if not resume_from:                                             # GRAPH2b: only with KRUSGRAPH_PATH_AGREEMENT on
            _with_path_agreement(p, execute, out, tables=keep, max_items=max_items)
        from . import row_checks as _row_checks
        marks = _row_checks.check(p, execute, keep) if not resume_from else None   # E2E2: only with KRUSGRAPH_ROW_CHECKS
        used = (_link_evidence.validate(p, execute, out, cross, same, keep, only_open=detail == "summary")   # EVID1
                if _link_evidence.on() and not resume_from else None)
        if sql_sums:                                                    # n134: view definitions only, no rows
            from . import sql_sums as _sql_sums
            sums = _sql_sums.check_connection(p, execute)
        if fixes:                                                       # n155: proposes; applies nothing
            from . import fix_plan as _fix_plan
            proposal = _fix_plan.propose(p, out, execute, review=review,
                                         tables=sorted(keep) if keep is not None else None)
    finally:
        getattr(execute, "close", lambda: None)()
    checked = {(k["table"], c.lower()) for k in out["keys"] for c in k["columns"]} | \
              {(r[t], c.lower()) for r in out["relationships"] for t, cs in (("source", r["columns"]), ("target", r["target_columns"])) for c in cs}
    _pictures.keep("map", lambda: _pictures.map_from_plan(p, out))              # n170: the map with each check's state
    _pictures.keep("checks", lambda: _mcp_apps_next.check_rows(p, out))        # n218: every key and link, passed/failed/not checked
    flagged = [f for f in _privacy.findings(_privacy.personal_columns(p.schema)) if (f["table"], f["column"].lower()) in checked]
    if flagged or label:
        out["personal_data"] = {"columns": flagged, "sensitivity_label": label,
                                "note": "validate_plan returns counts and verdicts only, never a value, so nothing here is masked."
                                        + (" The exception is sie_and_ledger: account sums and voucher numbers." if books else "")}
    out["summary"] = _one_count_summary(p, out, keep)                  # BL39: the numbers are counts.summary's
    full_checks = out
    if query:                                                           # AG1: the query against the plan and these counts
        from . import query_check as _query_check
        checked_query = _query_check.check(p, query, full_checks)
    if detail == "summary":
        out = _evidence.summarize(out, p)
    out = _coverage.attach(out, p, full_checks, first=_coverage.EVIDENCE_FIRST if detail == "summary" else None,
                           keep=keep)                                  # n226: evidence state and coverage
    if prof is not None:
        out["column_profile"] = prof
    _with_products(out, products)
    if cross:
        out["cross_schema"] = cross
    if marks:
        out["row_checks"] = marks
    if docs:
        out["document_links"] = docs
    if same:
        out["same_across_systems"] = same
    if books:
        out["sie_and_ledger"] = books
    if moved:
        out["sap_move"] = moved
    if bw_logs:
        out["sap_bw"] = bw_logs
    if (warned := _graphs.confirmed_without_match(p, full_checks)):   # BL63: a confirmed link with no match, said loudly
        out["confirmed_without_match"] = warned
    if (decided := _graphs.r3_targets(p, full_checks)):            # E5 (XB1): several R3 targets, the counts decide
        out["r3_targets"] = {"rule": _graphs.R3_TARGETS_RULE, "groups": decided}
    from . import csn_onelake as _csn_onelake
    if (csn_digest := _csn_onelake.digest(p)):                         # CSN2: the CSN's keys and links, and their files
        out["csn"] = csn_digest
    if getattr(p, "repo_hints", None):                                  # SCAN2: code says, data says (only with repo_hints)
        from . import repo_hints as _repo
        out["repo"] = _repo.compare(p, full_checks)
    if flow:                                                            # SR3: only on a plan with VBAP and VBFA
        out["sap_flow"] = flow if detail != "summary" else _sap_flow.digest(flow)
    if getattr(p, "sap_terms", None):                                   # SR4: counted when the plan was made
        from . import sap_terms as _sap_terms
        out["sap_terms"] = p.sap_terms if detail != "summary" else _sap_terms.digest(p.sap_terms)
    if used:                                                            # EVID1: only with KRUSGRAPH_LINK_EVIDENCE
        out["link_evidence"] = used
    if sql_sums:
        out["sql_sums"] = sums
    if query:
        out["query_check"] = checked_query
    if synced is not None:                                              # PERM1 (TBL1's sync, asked as refresh_metadata)
        out["sql_endpoint_sync"] = synced
    if receipt:                                                         # RCPT1: the same counts, each with its SQL
        out["receipt"] = _receipt_answer(p, full_checks, execute, f"{source}, schema {schema}", out)
    if fixes:
        out["fix_plan"] = proposal
        text = json.dumps(out, indent=2, default=str)
        if len(text) > MAX_RESULT_CHARS:                               # the snippets go first; ids, counts and questions stay
            for e in proposal["fixes"]:
                e["snippet"] = {k: v for k, v in e["snippet"].items() if k in ("parameter", "pyspark")}
            proposal["omitted"] = "the counting queries were left out to fit one answer; pass tables=[...] for them"
        return json.dumps(out, indent=2, default=str)
    return json.dumps(out, indent=2, default=str)


def _receipt_answer(plan, validation: dict, execute, source: str, rest: dict) -> dict:
    """RCPT1: validate_plan(receipt=true)'s krusgraph-receipt.md (receipt.py, docs/RECEIPTS.md), built from the answer
    this call counted: every number with the statement that counted it, in the source's dialect (T-SQL on Fabric's SQL
    endpoint), and every item not counted with no number. No query runs here; counts and names only, never a row value.
    The Markdown is cut on a line boundary when the whole answer would pass MAX_RESULT_CHARS."""
    from . import receipt as _receipt
    from .dialects import of as dialect_of
    rows = _receipt.build(plan, validation, dialect=dialect_of(execute))
    body = {"filename": _receipt.FILENAME, "numbers": sum(1 for r in rows if r["sql"]),
            "not_counted": sum(1 for r in rows if not r["sql"]), "dialect": rows[0]["dialect"] if rows else None,
            "markdown": _receipt.markdown(rows, source),
            "note": "Counts and names only, never a row value. Each statement re-runs read-only to its counts "
                    "(docs/RECEIPTS.md)."}
    room = MAX_RESULT_CHARS - len(json.dumps(rest, indent=2, default=str)) - 200
    return json.loads(_compact.bounded_text(body, "markdown", max(room, 2000),
                                            "Pass tables=[...] for a receipt of fewer tables."))


@mcp.tool(title="Keep the reviewed plan as a file (nothing in Fabric changes)", annotations=RO,
          meta=_mcp_apps_review.tool_meta())
@safe
def review_plan(workspace: _p.Workspace, source: _p.Source, schema: _p.Schema = "dbo", keys: _p.Keys = None,
                confirmed: _p.Confirmed = None, decisions: _p.Decisions = None, previous: _p.Previous = None,
                validate: _p.Validate = False, tables: _p.TablesShown = None, max_items: _p.MaxItems = 60,
                ossie: _p.AsOssie = False, ctx: Context = None) -> str:
    """Builds a review file of the plan: each key and relationship with a review status and a check status, plus a
    Markdown report. Requires workspace and source. Returns JSON with the file, the report and what needs attention
    first, no row values. Changes nothing. Errors: {error, kind, hint}."""
    from . import review as _review
    if ossie:                                              # OSSIE2: the plan as an Ossie file, the rejected items left out
        return _plan_as_ossie(workspace, source, schema, keys, confirmed, decisions, previous, validate, tables, max_items, ctx)
    rv = _review_file(workspace, source, schema, keys, confirmed, decisions, previous, validate, tables, max_items, ctx,
                      documents=True)                      # APDL2: the file's "Document links" section, read-only
    return _review.answer(rv, MAX_RESULT_CHARS)


def _review_file(workspace, source, schema, keys, confirmed, decisions, previous, validate, tables, max_items, ctx,
                 products: bool = False, documents: bool = False) -> dict:
    """review_plan's file (review.build), the one way it is made: review_plan's answer and, since WB13 (#66), the start
    card's step 6 on your own data, which asks about the same items with the same evidence. APDL1: with `documents`
    (the start tool's Check), a plan over several schemas also counts the links between the systems' documents, as the
    Krusgraph item's Check does (workload_api.count_document_links), into the file's `document_links`; read-only.
    APDL2: review_plan and /app's dry run and review download count them too; a decision taken in the item's Decide step
    comes with `previous` (merge carries it), and without a count the previous file's links are carried as they were."""
    from . import review as _review
    prev = _review.read(previous) if previous else None
    k, c = _review.merge_arguments(_review.carried_arguments(prev), keys, confirmed) if prev else (keys, confirmed)
    s, execute = _connected(workspace, source, schema, ctx)
    schema = s.schema                                   # n175: the name the metadata returns
    try:
        counted = _within_call(execute)
        p, base = _hosted_plan(s, k, c, counted), _hosted_plan(s, None, None, counted)
        keep = _compact.match_tables(p.schema, tables)
        checks = _evidence.validate(p, execute, max_items=max(1, min(int(max_items), 200))) if validate else None
        checks = _with_path_agreement(p, execute, checks, tables=keep, max_items=max_items)   # GRAPH2b: switch on only
        if checks is not None:                                         # SR5: the flow's findings for the review
            from . import sap_flow as _sap_flow
            if _sap_flow.applies(p):
                checks["sap_flow"] = _sap_flow.check(p, execute)
        found = _data_products(p, checks, execute) if products else None     # DP2: the start card's check step
        docs = _start_document_links(p, execute) if documents and checks is not None else None   # APDL1
    finally:
        getattr(execute, "close", lambda: None)()
    rv = _review.build(p, base, {"platform": "fabric", "workspace": workspace, "source": source, "schema": schema},
                         decisions=decisions, checks=checks, previous=prev, tables=sorted(keep) if keep is not None else None,
                         checked_at=_review.now_minute())
    if found:
        rv["data_products"] = found
    old_docs = [m for m in (prev or {}).get("document_links") or [] if isinstance(m, dict) and m.get("id")]
    if docs or (documents and old_docs and _multi_schema.is_multi(p.schema.schema)):
        from . import document_links as _DL
        rv["document_links"] = _DL.merge(docs["cards"] if docs else old_docs, old_docs)
    return rv


def _plan_as_ossie(workspace, source, schema, keys, confirmed, decisions, previous, validate, tables, max_items, ctx) -> str:
    """OSSIE2: review_plan(ossie=true), the plan as one Apache Ossie YAML file (ossie.export). The decisions are applied as
    a build applies them (workload_api.apply_review), so a rejected key or link is not in the file; with validate=true the
    counts are, and a key the rows show is not unique is not. Column names that look personal stay out, as in every draft."""
    from . import ossie as _ossie, review as _review, workload_api as _workload_api
    rejected_only = bool(decisions or previous)
    prev = _review.read(previous) if previous else None
    k, c = _review.merge_arguments(_review.carried_arguments(prev), keys, confirmed) if prev else (keys, confirmed)
    s, execute = _connected(workspace, source, schema, ctx)
    try:
        counted = _within_call(execute)
        p = _hosted_plan(s, k, c, counted)
        base = _hosted_plan(s, None, None, counted) if rejected_only else p
        checks = _evidence.validate(p, execute, max_items=max(1, min(int(max_items), 200))) if validate else None
    finally:
        getattr(execute, "close", lambda: None)()
    left: list = []
    if rejected_only:
        rv = _review.build(p, base, {"platform": "fabric", "workspace": workspace, "source": source, "schema": s.schema},
                           decisions=decisions, checks=checks, previous=prev, checked_at=_review.now_minute())
        p, left = _workload_api.apply_review(p, rv)
    keep = _compact.match_tables(p.schema, tables)
    out = _ossie.export(p, checks, name=source, tables=sorted(keep) if keep is not None else None, info={"schema": s.schema})
    path, text = next(iter(out["parts"].items()))
    body = {"file": {"path": path, "format": "Apache Ossie (incubating), " + _ossie.VERSION + ", a draft"}, "ossie": text,
            "counted": bool(checks), **({"left_out_by_review": left} if left else {}),
            **{key: out[key] for key in ("not_exported", "not_unique", "personal_data", "limits") if out.get(key)},
            "note": "Save the text in ossie as a file; nothing was written. " + ("The counts are in the file." if checks else
                    "Nothing was counted: validate=true adds the counts and leaves out a key the rows refute.")}
    return _compact.bounded_text(body, "ossie", DRAFT_CHARS.get() or MAX_RESULT_CHARS, "The file is cut and not complete: pass tables=[...] for fewer tables.")


def _start_document_links(p, execute) -> dict | None:
    """APDL1: the document links of the start tool's Check, counted exactly as the Krusgraph item's Check counts them
    (D0 and D1, at most document_links.MAX_COUNTED statements). None for a plan over one schema, with no candidate, or
    when counting fails: the Check is never broken by it."""
    from . import workload_api as _W, document_links as _DL
    try:
        return _W.count_document_links(p, execute, _DL.MAX_COUNTED)
    except Exception:                                                    # noqa: BLE001 - the Check stays as it was
        return None


@mcp.tool(title="Show a few rows of a table", annotations=RO)
@safe
def sample_rows(workspace: _p.Workspace, source: _p.Source, table: _p.SampleTable, schema: _p.Schema = "dbo", n: _p.SampleN = 10, show_personal_data: _p.ShowPersonalData = False,
                ctx: Context = None) -> str:
    """Returns the first rows of one table so that a column's meaning can be checked. Requires workspace, source and table.
    Returns JSON {table, columns, rows, personal_data}; long text is shortened, and columns that look like personal
    data are masked unless show_personal_data=true. Read-only. Errors: {error, kind, hint}."""
    from . import privacy as _privacy
    s, execute = _connected(workspace, source, schema, ctx)
    schema = s.schema                                   # n175: the name the metadata returns
    try:
        t = next((x for x in s if x.name.lower() == table.lower()), None)
        if t is None:
            return json.dumps({"error": f"no table {table!r} in schema {schema!r} of {source!r}",
                               "kind": "table_not_found", "hint": "list_tables shows the tables in a schema."}, indent=2)
        asked = int(n)
        n = max(1, min(asked, 20))
        types = {c.name: c.data_type for c in t.columns}           # binary as its size, CLR types as text (as the local server does)
        rows = execute(_evidence.sample_sql(schema, t.name, t.column_names, n, types))
    finally:
        getattr(execute, "close", lambda: None)()

    def short(v):
        v = v if isinstance(v, (int, float, bool)) or v is None else str(v)
        return v[:200] + "…" if isinstance(v, str) and len(v) > 200 else v
    out = _privacy_rows(t.name, t.column_names, [{k: short(v) for k, v in r.items()} for r in rows], s, show_personal_data,
                        getattr(execute, "source_item", None))
    if asked != n:                                                          # n87: never cut without a word
        out["limited"] = (f"{asked} rows were asked for; sample_rows returns 1 to 20 rows, so {n} were read. "
                          "validate_plan counts every row without returning any.")
    return json.dumps(out, indent=2, default=str)


def _privacy_rows(table: str, columns: list[str], rows: list[dict], schema, show: bool, item: dict | None = None) -> dict:
    """sample_rows' answer: rows with the columns the privacy rules flag masked unless `show`, the findings, the notice
    and the item's sensitivity label (fabric_backend/privacy.py)."""
    from . import privacy as _privacy
    flagged = _privacy.personal_columns(schema, [table])
    if not show:
        rows, _ = _privacy.mask_rows(table, rows, flagged)
    out = {"table": table, "columns": columns, "rows": rows}
    found = _privacy.findings(flagged)
    label = _privacy.label_of(item)
    if found or label:
        out["personal_data"] = {"columns": found, "masked": bool(found) and not show, "notice": _privacy.notice(found, show),
                                "sensitivity_label": label}
    return out


# ------------------------------------------------------------------ GR1: match records across systems ---------------
_CROSS_WORKSPACE_HINT = ("match_records counts all sides in one T-SQL query over one SQL connection, and one query cannot "
                         "read two workspaces. Create a OneLake shortcut to the other workspace's table in a lakehouse of "
                         "this workspace (Lakehouse, Tables, New shortcut, Microsoft OneLake), then name that lakehouse as "
                         "the side's source.")
_CROSS_HOST_HINT = ("These sources have different SQL endpoint hosts (a Fabric SQL database has its own), so one T-SQL query "
                    "cannot read them together. Create a OneLake shortcut to the table in a lakehouse of the workspace, or "
                    "mirror the database, then name that lakehouse as the side's source.")


# Registered only with KRUSGRAPH_MATCH_RECORDS=1 (record_match.on; off by default, so every listing, count and golden
# stays as it is until the maintainer switches it on). The function exists either way, for the tests.
@safe
def match_records(sides: _p.MatchSides = None, workspace: _p.MatchWorkspace = "", entity: _p.MatchEntity = "customer",
                  sample: _p.MatchSample = False, show_personal_data: _p.ShowPersonalData = False, ctx: Context = None) -> str:
    """Returns counts of the same records (customers) in 2-3 systems on a key normalised by rules N1-N4: matched, only in
    one, duplicated, conflicts on compare columns, per pair and for all; masked example keys and each count's SQL. Never
    merges or fuzzy-matches. Read-only. Errors: {error, kind, hint}."""
    from . import record_match as _rm
    from .dialects import TSQL, of as _dialect_of
    try:
        if sample:
            parsed = _rm.parse_sides(sides or _rm.SAMPLE_SIDES, sample=True)
            bound = []
            for sd in parsed:
                t = _rm.sample_table(sd["schema"], sd["table"])
                if t is None:
                    raise _rm.MatchInputError("table_not_found", f"{sd['label']}: no table {sd['schema']}.{sd['table']} in the sample",
                                              "The sample holds crm.accounts, erp.KNA1 and mdm.customer.")
                bound.append(_rm.bind(sd, t, TSQL.table(sd["schema"], t.name)))
            execute = _rm.sample_db()
            try:
                out = _rm.match(_rm.align_rules(bound), execute, TSQL, bool(show_personal_data), entity or "customer")
            finally:
                execute.close()
            out["where"] = {"sample": "the synthetic CRM, ERP and MDM customers (fabric_backend/seed.py RECORDS, SQLite, offline)"}
            return json.dumps(out, indent=2, default=str)
        parsed = _rm.parse_sides(sides)
        headers = _headers(ctx)
        ids = []
        for sd in parsed:
            w = str(sd.get("workspace") or workspace or "").strip()
            if not w:
                raise _rm.MatchInputError("bad_input", f"{sd['label']}: no workspace", "Pass workspace, or sample=true for the synthetic set.")
            ids.append(_workspace_id(w, headers))
        if len(set(ids)) > 1:
            return json.dumps({"error": "The sides are in different workspaces; nothing was read or counted.",
                               "kind": "cross_workspace", "hint": _CROSS_WORKSPACE_HINT}, indent=2)
        wid = ids[0]
        items: dict[str, dict] = {}
        for sd in parsed:
            if sd["source"].lower() not in items:
                items[sd["source"].lower()] = _resolve_source(wid, sd["source"], headers)
        distinct = list({it["id"]: it for it in items.values()}.values())
        if len({str(it.get("sql_host") or "").lower() for it in distinct}) > 1:
            return json.dumps({"error": "The sources do not share one SQL endpoint host; nothing was read or counted.",
                               "kind": "cross_source", "hint": _CROSS_HOST_HINT,
                               "sources": [it.get("displayName") for it in distinct]}, indent=2)
        first = items[parsed[0]["source"].lower()]
        token = auth.sql(ctx)
        execute = _execute_factory(first, token)
        try:
            read: dict[tuple, object] = {}
            for sd in parsed:
                it = items[sd["source"].lower()]
                k = (it["id"], sd["schema"].lower())
                if k not in read:
                    if it["id"] == first["id"]:
                        read[k] = _fabric.PLATFORM.read_schema(execute, sd["schema"])
                    else:                                              # its metadata on its own connection, closed at once
                        other = _execute_factory(it, token)
                        try:
                            read[k] = _fabric.PLATFORM.read_schema(other, sd["schema"])
                        finally:
                            getattr(other, "close", lambda: None)()
            d = _dialect_of(execute)
            bound = []
            for sd in parsed:
                it = items[sd["source"].lower()]
                sch = read[(it["id"], sd["schema"].lower())]
                if len(sch) == 0:
                    return json.dumps({"error": f"{sd['label']}: schema {sd['schema']!r} has no tables in {sd['source']!r}.",
                                       "kind": "schema_not_found", "hint": HINTS["schema_not_found"]}, indent=2)
                t = next((x for x in sch if x.name.lower() == sd["table"].lower()), None)
                if t is None:
                    return json.dumps({"error": f"{sd['label']}: no table {sd['table']!r} in schema {sd['schema']!r} of {sd['source']!r}.",
                                       "kind": "table_not_found", "hint": "list_tables shows the tables in a schema."}, indent=2)
                dd = d if len(distinct) == 1 else d.with_catalog(it.get("sql_db") or it.get("displayName"))
                bound.append(_rm.bind(sd, t, dd.table(sch.schema, t.name), sch))
            out = _rm.match(_rm.align_rules(bound), execute, d, bool(show_personal_data), entity or "customer")
        finally:
            getattr(execute, "close", lambda: None)()
        out["where"] = {"connection": f"one SQL connection to {first.get('displayName')}",
                        "names": ("three-part names [item].[schema].[table], one item per side" if len(distinct) > 1
                                  else "two-part names [schema].[table]")}
        return json.dumps(out, indent=2, default=str)
    except _rm.MatchInputError as e:
        return json.dumps(e.answer(), indent=2)


from . import record_match as _record_match  # noqa: E402  (GR1)
if _record_match.on():
    match_records = mcp.tool(title="Match records across systems (counted, nothing merged)", annotations=RO)(match_records)


# SCAN2: read a team's dbt and TMDL files for the keys and links they declare. Registered only with KRUSGRAPH_REPO_HINTS=1
# (repo_hints.on; off by default, so every listing, count and golden stays as it is). The function exists either way, for
# the tests. Files only: the hosted server reads no folder, no Git host and no upload (docs/REPO-HINTS.md).
@safe
def analyze_repo(files: _p.RepoFiles = None, workspace: _p.RepoWorkspace = None, source: _p.RepoSource = None,
                 schema: _p.RepoSchema = None, ctx: Context = None) -> str:
    """Reads a repository's dbt schema files (unique, not_null, relationships, accepted_values, sources, exposures) and
    TMDL relationships for the keys and links they declare, each with file and line; with workspace and source, matches
    the names to the source's tables. Returns hints for plan_backend's repo_hints. Runs nothing, renders no Jinja, keeps
    nothing; answers hold names and line numbers, never file text. Errors: {error, kind, hint}."""
    from . import repo_hints as _repo
    if not files:
        raise _p_error("files: give the repository's files as {path: text} (dbt YAML, dbt_project.yml, TMDL)")
    reading = _repo.read(files)
    s = None
    if (workspace or "").strip() and (source or "").strip():
        s, execute = _connected(workspace, source, (schema or "dbo"), ctx)
        getattr(execute, "close", lambda: None)()                        # names only: no row is read
    elif (workspace or "").strip() or (source or "").strip():
        raise _p_error("workspace and source: give both to match the names to a source's tables, or neither")
    import logging
    logging.getLogger("krusgraph.repo").info("analyze_repo files_read=%d refused=%d skipped=%d", len(reading.files_read),
                                             len(reading.refused), len(reading.skipped))
    return _bounded(_repo.analyze(reading, s), MAX_RESULT_CHARS, "Pass fewer files.")


from . import repo_hints as _repo_hints  # noqa: E402  (SCAN2)
if _repo_hints.on():
    analyze_repo = mcp.tool(title="Read a repository's declared keys and links (nothing run)", annotations=RO)(analyze_repo)


# MIGHOST1: the Snowflake or Databricks migration plan and the before/after comparison (migration_tools.py), the same
# code as the local plan_migration (migrate/). Registered only with KRUSGRAPH_MIGRATION_TOOLS=1 (off by default, so every
# listing, count and golden stays as it is). The functions exist either way, for the tests.
@safe
def migration_plan(export: _p.MigExport, source_system: _p.MigSourceSystem, source_schema: _p.MigSourceSchema = None,
                   target: _p.MigTarget = "lakehouse", detail: _p.MigDetail = "summary", report: _p.MigReport = None,
                   ctx: Context = None) -> str:
    """Returns a plan of a Snowflake or Databricks schema's move to Fabric from its metadata export: per object the target and
    landing, what does not carry over, view SQL by fixed rules, the declared keys and links as candidates (not
    counted), the source's counting query for migration_compare. Reads nothing in Fabric; creates nothing.
    Errors: {error, kind, hint}."""
    from . import migration_tools as _mt
    return _bounded(_mt.plan_answer(export, source_system, source_schema, target, detail, report), MAX_RESULT_CHARS,
                    "Export fewer tables, or use detail=\"summary\".")


@safe
def migration_compare(workspace: _p.Workspace, source: _p.Source, export: _p.MigExport, source_system: _p.MigSourceSystem,
                      before: _p.MigBefore, schema: _p.MigSchema = "dbo", source_schema: _p.MigSourceSchema = None,
                      detail: _p.MigDetail = "summary", by: _p.MigBy = None, ctx: Context = None) -> str:
    """Compares the source's counts (migration_plan's source_sql result) with the same counts on the landed tables
    in Fabric, read with the user's permissions: rows, distinct keys, NULLs, totals, orphans per link, and
    validate_plan's checks. Returns the differences; counts and sums only; equal counts do not prove equal values.
    Creates nothing. Errors: {error, kind, hint}."""
    from . import migration_tools as _mt
    source_system = _mt.check_source(source_system)
    export = _mt.check_export(export)
    before = _mt.check_before(before)
    by = _mt.check_by(by)                                        # OSSMIG2: None with its switch off
    s, execute = _connected(workspace, source, schema or "dbo", ctx)
    try:
        out = _mt.compare_answer(export, source_system, before, s, execute, source_schema, detail, **({"by": by} if by else {}))
    finally:
        getattr(execute, "close", lambda: None)()
    import logging
    logging.getLogger("krusgraph.migration").info("migration_compare tables=%d differences=%d", len(out.get("tables") or []),
                                                  len(out.get("differences") or []))
    return _bounded(out, MAX_RESULT_CHARS, "Export fewer tables, or use detail=\"summary\".")


from . import migration_tools as _migration_tools  # noqa: E402  (MIGHOST1)
if _migration_tools.on():
    migration_plan = mcp.tool(title="Plan a Snowflake or Databricks migration to Fabric (dry run)", annotations=RO)(migration_plan)
    migration_compare = mcp.tool(title="Compare a migration's counts before and after (nothing created)",
                                 annotations=RO)(migration_compare)


# SRC2: the ingest plan (ingest_plan.py, docs/INGEST-PLAN.md): a draft by fixed rules from a need and the systems it names;
# reads nothing, creates nothing, needs no scope. Registered only with KRUSGRAPH_INGEST_PLAN=1 (ingest_plan.on; off by
# default, like cost_sweep, so every listing, count and golden stays as it is until the maintainer switches it on).
@safe
def ingest_plan_draft(need: _p.IngestNeed, systems: _p.IngestSystems = None, has: _p.IngestHas = None,
                      landed: _p.IngestLanded = None, ctx: Context = None) -> str:
    """Returns a plan to get the data a need reads into Fabric: per system the objects and keys, the route by rules I1-I8 with
    its reason, who does what first, credentials the customer creates (never Krusgraph), API limits, cost notes; the
    same customer across systems. Draft: reads and creates nothing. Errors: {error, kind, hint}."""
    from . import ingest_plan as _ip
    if not str(need or "").strip():
        return json.dumps({"error": "No need was given.", "kind": "bad_input",
                           "hint": "Write the need in a sentence, for example: revenue per customer from Fortnox and HubSpot."},
                          indent=2)
    from . import packs_together as _together
    out = _together.fit(_ip.build(need, systems, has, landed), MAX_RESULT_CHARS)   # SWALL1: no system cut for a notebook
    text = json.dumps(out, indent=2, ensure_ascii=False)
    if len(text) <= MAX_RESULT_CHARS:
        return text
    return _bounded(_ip.shorten(out, MAX_RESULT_CHARS), MAX_RESULT_CHARS, "Name fewer systems per call.")


from . import ingest_plan as _ingest_plan  # noqa: E402  (SRC2)
if _ingest_plan.on():
    ingest_plan_draft = mcp.tool(title="Ingest plan (draft)", annotations=RO)(ingest_plan_draft)


# ------------------------------------------------------------------ n229: after a Create ------------------------------
# The founder, 12 November 2026: "no more suggestions after we built what was proposed". A Create that succeeded now ends
# with the next steps of the data product (after_create.next_steps): verify what was built first, then what it still
# lacks, each with one sentence of reason; what already exists from this plan is listed as already built, not offered
# again. No step writes. The steps are in the tool's own JSON, so a text client reads them too; the cards draw them as
# buttons (mcp_apps_build.actions_for).

_BUILT_FROM = re.compile(r"(?i)created by krusgraph from (.+?) \((.+?)\)")


def _created_ok(data: dict) -> bool:
    r = data.get("result")
    return data.get("dry_run") is False and not data.get("error") and isinstance(r, dict) and r.get("status") == "Succeeded"


def _lifecycle(kind: str):
    """The decorator of a creating tool: its answer after a Create that succeeded gets next_steps, more and
    already_built. A dry run, a refusal and an error are returned as they are; a failure here never changes the answer."""
    import functools
    import inspect

    def wrap(fn):
        sig = inspect.signature(fn)

        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            text = fn(*args, **kwargs)
            try:
                data = json.loads(text) if isinstance(text, str) else None
                if not isinstance(data, dict) or not _created_ok(data) or "next_steps" in data or _WORKLOAD_TOKENS.get() is not None:
                    return text                                            # the Model editor has its own list (workload_api.run_verify)
                call = sig.bind_partial(*args, **kwargs).arguments
                found = re.search(r"/workspaces/([0-9a-fA-F-]{36})", text)   # the Create's own answer names the workspace's id
                health = data.get("health") if isinstance(data.get("health"), dict) else {}
                mark = {k: health[k] for k in ("plan_id", "schema_fingerprint") if health.get(k)} or None   # WB2 (#55)
                data.update(_next_after(kind, dict(call), found.group(1) if found else None, mark))
                hand = _create_handover(kind, data, call, text)                # OC10
                if hand:
                    data["handover"] = hand
                return json.dumps(data, indent=2, default=str)
            except Exception:                                              # noqa: BLE001 - the Create's answer stands
                return text
        return wrapper
    return wrap


def _create_handover(kind: str, data: dict, call: dict, text: str) -> dict | None:
    """OC10: after a Create that succeeded, the Hand-over block (handover.block) for the item just built, when it is a
    semantic model, an ontology or a data agent and the answer names its id and the workspace's (the build's: the
    BUILD_IN workspace when one is set, else the one the Create's own answer names); else None."""
    from . import handover as _handover
    if kind not in _handover.KINDS:
        return None
    r = data.get("result") if isinstance(data.get("result"), dict) else {}
    found = re.search(r"/(?:workspaces|groups)/([0-9a-fA-F-]{36})", text)
    ws = BUILD_IN.get() or (found.group(1) if found else None)
    if not r.get("id") or not ws:
        return None
    return _handover.block(ws, {kind: {"id": r["id"], "name": call.get("name") or r.get("name") or ""}})


def _next_after(kind: str, call: dict, workspace_id: str | None = None, mark: dict | None = None) -> dict:
    ctx = call.get("ctx")
    args = {k: call.get(k) for k in ("workspace", "source", "schema", "keys", "confirmed")}
    name = call.get("name")
    items, taken, lakehouse, source_name = None, None, True, None
    try:
        headers = _headers(ctx)
        ws = _out_ws(workspace_id or _workspace_id(str(call["workspace"]), headers))   # no second lookup of a name
        items = _list_items(ws, headers)
        taken = [i.get("displayName") for i in items if i.get("displayName")]
    except Exception:                                                      # noqa: BLE001 - then only this Create counts as built
        items = None
    if kind == "report" and items:                                         # a report names its model; the model names its source
        model = str(call.get("model") or "")
        m = next((i for i in items if i.get("type") == "SemanticModel" and model.lower() in (str(i.get("displayName") or "").lower(),
                                                                                           str(i.get("id") or "").lower())), None)
        hit = _BUILT_FROM.search(str((m or {}).get("description") or ""))
        if hit:
            args.update(source=hit.group(1), schema=hit.group(2))
    if args.get("source") and items is not None:
        src = next((i for i in items if str(args["source"]).lower() in (str(i.get("displayName") or "").lower(), str(i.get("id") or "").lower())
                    and i.get("type") in SOURCE_ITEM_TYPES), None)
        if src:
            source_name, lakehouse = src.get("displayName"), src.get("type") == "Lakehouse"
    built = (_after_create.built_from_plan(items, str(args.get("source") or ""), str(args.get("schema") or ""), source_name, mark)
             if items is not None else None)
    if kind == "report" and call.get("model") and built is not None and not _GUID.match(str(call["model"])):
        built.setdefault("semantic_model", [])
        if str(call["model"]).lower() not in {n.lower() for n in built["semantic_model"]}:
            built["semantic_model"].append(str(call["model"]))
    return _after_create.next_steps(kind, args, built, name, lakehouse=lakehouse, taken=taken)


def _verify_built_instead(found: dict, items: dict, refs: dict, listing, source: str, schema: str, info: dict) -> list[str]:
    """SC1 (the founder's live run: verify_build was asked for shop_report, the default name, and said "no item with that
    name", while "Already built" named the product's report shop_overview): a name given without an id that is not in
    the workspace is looked up where "Already built" looks (after_create.built_from_plan). Exactly one item of that kind
    built from this source and schema is verified instead, and said; several are named and none is picked. Changes
    `found` in place; returns the sentences."""
    said = []
    try:
        built = _after_create.built_from_plan(listing, str(source or ""), str(schema or ""), info.get("item_name"))
    except Exception:                                              # noqa: BLE001 - then only the names given are looked up
        return said
    for kind, name in items.items():
        if found.get(kind) or (refs.get(kind) or {}).get("id"):
            continue
        cand = built.get(kind) or []
        if len(cand) == 1:
            typ = _verify.TYPE_OF[kind]
            hit = next((i for i in listing if i.get("type") == typ and str(i.get("displayName") or "").lower() == cand[0].lower()), None)
            if hit is not None:
                found[kind] = hit
                said.append(f"No {_verify.WORD_OF[kind]} is named {name}; checked {cand[0]}, the {_verify.WORD_OF[kind]} "
                            f"built from {source} ({schema}).")
        elif len(cand) > 1:
            said.append(f"No {_verify.WORD_OF[kind]} is named {name}; built from {source} ({schema}): "
                        f"{', '.join(cand)}. Name one in items to check it.")
    return said


def _verify_which(out: dict, items: dict, listing, source: str, schema: str, info: dict) -> None:
    """SC1 (the founder's live run of 26 November 2026: verify_build checked shop_ontology, not shop_ontology_2 made
    just before): the answer names the item it checked per kind (`checked_items`), and when Krusgraph built more items
    of that kind from this source and schema, it names them (`also_built`) instead of leaving the choice unsaid."""
    out["checked_items"] = dict(items)
    try:
        built = _after_create.built_from_plan(listing, str(source or ""), str(schema or ""), info.get("item_name"))
    except Exception:                                              # noqa: BLE001 - the check stands without the candidates
        return
    other = {k: [n for n in built.get(k, []) if n.lower() != str(v).lower()] for k, v in items.items()}
    other = {k: v for k, v in other.items() if v}
    if other:
        out["also_built"] = other
        out["which"] = " ".join(f"Checked {items[k]}; also built from {source} ({schema}): {', '.join(v)}. Name it in items "
                                f"to check that one instead." for k, v in other.items())


@safe
@_lifecycle("api")
def create_backend(workspace: _p.Workspace, source: _p.Source, name: _p.BackendName, schema: _p.Schema = "dbo", writable: _p.Writable = False,
                   keys: _p.Keys = None, confirmed: _p.Confirmed = None,
                   tables: _p.CreateBackendTables = None, allow_removals: _p.AllowRemovals = False,
                   dry_run: _p.DryRun = True, check: _p.CreateCheck = "", ctx: Context = None) -> str:
    """Creates a Fabric API for GraphQL item over the source's tables with the plan's keys and relationships, or updates
    the API of that name in place. Requires workspace, source and name. Returns JSON {summary, dry_run, result, card
    (endpoint, portal steps left), skipped_relationships}; the dry run returns instead whether the item exists and
    would be updated or created, the definition and what changes in it, and the checks that passed. Changes Fabric
    only with dry_run=false: an update replaces the API's definition;
    tables outside `tables` or gone from the source leave it, field names of unchanged relationships are kept, and
    no item is deleted. When an update would drop relationships the API has, nothing is written and the answer (kind
    would_remove) lists them as confirmed entries. It does not run validate_plan; plan_backend
    proposes, validate_plan checks, plan_drift previews an update. Errors: {error, kind, hint}."""
    if (check or "").strip():                                # n227: how a started create went; reads only
        return _create_status("create_backend", workspace, name, check, ctx)
    began = time.monotonic()
    workspace = _workspace_id(workspace, _headers(ctx))      # a display name becomes the id every call below needs
    p, item, headers = _plan(workspace, source, schema, keys, confirmed, ctx)
    _tool_result.create_step(_tool_result.PLAN_READ)         # MCPERR1: a no-op unless KRUSGRAPH_PROGRESS and a token
    schema = p.schema.schema                                   # n175: the name the metadata returns
    check_tables(p.schema, tables)
    with _answer_by(began + CREATE_ANSWER_SECONDS):          # n227: the answer reaches the chat before the host stops waiting
        return _create_backend_from_plan(p, item, headers, workspace, name, writable, tables, confirmed, allow_removals, dry_run,
                                         token_provider=lambda: auth.fabric(ctx))


# CONFIRM1 (confirm_writes.py): with KRUSGRAPH_CONFIRM_WRITES=1 dry_run=false asks the user first (elicitation) or needs the
# dry run's confirm_token. Off, opt_in gives the function back unchanged, registered in the same place as before.
create_backend = mcp.tool(title="Create or update the GraphQL API (dry run by default)",
                          annotations=ToolAnnotations(read_only_hint=False, destructive_hint=True, idempotent_hint=True,
                                                      open_world_hint=True))(_confirm_writes.opt_in("create_backend", create_backend))


def _create_backend_from_plan(p, item, headers, workspace, name, writable, tables, confirmed, allow_removals, dry_run,
                              token_provider) -> str:
    """create_backend after the plan is made: the would-remove guard, the dry run or the create/update. The Fabric
    workload's build route (workload_api.py) comes in here too, with the plan its review file left."""
    source_id, source_type = source_for(workspace, item, headers)
    out_ws = _out_ws(workspace)                              # n221: the API goes to the build's workspace; it reads the source's
    found = _existing_api(out_ws, name, headers)
    kept: list[dict] = []
    if found:                                    # the API's field names for the same relationships stay (finding 7, 27 October)
        p, kept = _drift.keep_api_names(p, found[1], confirmed)
    if not allow_removals:
        lost = _relationships_lost(found, name, p, source_id, source_type, writable, tables, confirmed)
        if lost:
            keep = _drift.keep_entries(lost)
            return json.dumps({
                "error": f"updating {name!r} would remove {len(lost)} relationship(s) the API has today; nothing was written.",
                "kind": "would_remove", "relationships_lost": lost, "keep_with_confirmed": keep,
                "hint": "They are kept when create_backend runs again with confirmed=keep_with_confirmed (added to any confirmed "
                        "you already pass). To drop them on purpose, call it with allow_removals=true."}, indent=2)
    env = definition(p, name, workspace, source_id, source_type, writable=writable, tables=tables)
    _tool_result.create_step(_tool_result.DEFINITION_BUILT)
    if dry_run:
        return _backend_dry_run(p, env, workspace, source_id, source_type, found, kept, writable, tables, confirmed, headers, out_ws)
    again = _still_running("create_backend", out_ws, name, env.get("definition"))       # n227: never a second create
    if again:
        return json.dumps({"dry_run": False, **again}, indent=2)
    result = deploy(env, out_ws, token_provider=token_provider)
    _remember("create_backend", out_ws, name, env.get("definition"), result)
    out = {"summary": p.summary(), "dry_run": False, "source": {"id": source_id, "type": source_type}, "result": result,
           "skipped_relationships": env.get("skipped_relationships", [])}
    if kept:
        out["names_kept_from_api"] = kept
    if env.get("renamed_fields"):                            # FINDFIX2: which column got which field
        out["renamed_fields"] = env["renamed_fields"]
    if result.get("status") == "Succeeded":
        out["card"] = connection_card(out_ws, result["id"], name)
    elif result.get("status") == "Failed" and result.get("http"):          # Fabric refused the create/update: say why
        out.update(classify_http(int(result["http"]), result.get("body", ""), f"creating {name!r} in workspace {workspace}"))
        result.pop("body", None)
    elif result.get("status") == "Failed":                                  # the long-running operation failed
        err = result.get("error") if isinstance(result.get("error"), dict) else {}
        out.update(classify_http(400, json.dumps(err) if err else "", f"creating {name!r} in workspace {workspace}"))
    elif result.get("status") == "Timeout":                              # n227: started, with a way to look again
        out.update(_started("create_backend", name, result.get("operation"), result.get("note")))
    return json.dumps(out, indent=2)


def _backend_dry_run(p, env, workspace, source_id, source_type, found, kept, writable, tables, confirmed, headers, out_ws=None) -> str:
    """create_backend's dry run: what a create with dry_run=false would send, read-only. The item is looked up the
    way deploy() looks it up (deploy.find_item), so "update" and "create" are the choice the real call would make."""
    out_ws = out_ws or workspace                             # n221: where the API is (or would be) created
    existing_id = _find_item(out_ws, env["displayName"], headers)
    existing = found[1] if found and existing_id else None
    preview = _drift.preview(p, env, existing_id, existing, workspace, source_id, source_type, writable=writable,
                             tables=tables, confirmed=confirmed)
    lost = (preview.get("changes") or {}).get("relationships_unsupported", [])
    checks = [f"name {env['displayName']!r}: letters, digits and underscores",
              f"source found: {source_type} {source_id}",
              "tables: every name given is a table of the source" if tables else "tables: all tables of the source",
              f"keys and relationships planned: {p.summary().splitlines()[0]}"]
    if existing_id and existing is not None:
        checks.append("the existing API's definition was read")
        checks.append(f"allow_removals=true: {len(lost)} relationship(s) of the API would be removed" if lost
                      else "no relationship the API has today would be removed")
    rest = ({"method": "POST", "url": f"{FABRIC}/v1/workspaces/{out_ws}/items/{existing_id}/updateDefinition"}
            if existing_id else {"method": "POST", "url": f"{FABRIC}/v1/workspaces/{out_ws}/graphQLApis"})
    rest |= {"delegated_scope": "GraphQLApi.ReadWrite.All", "parts": preview["parts"]}
    out = {"summary": p.summary(), "dry_run": True, "source": {"id": source_id, "type": source_type}, **preview,
           "rest": rest, "checks_passed": checks, "not_checked": "validate_plan (keys and relationships against the rows)",
           "skipped_relationships": env.get("skipped_relationships", [])}
    if kept:
        out["names_kept_from_api"] = kept
    from .deploy import request_body as _request_body
    _confirm_writes.unshown("definition", _request_body(env))   # HASHGAP1: what deploy() sends, also when left out below
    text = json.dumps(out, indent=2)
    if len(text) > MAX_RESULT_CHARS:
        out["definition"] = None
        out["omitted"] = "definition: too long for one answer; export_item_definitions gives it as files"
        text = json.dumps(out, indent=2)
    return text


def _existing_api(workspace: str, name: str, headers: dict) -> tuple[str, dict] | None:
    """(workspace id, graphql-definition.json) of the API for GraphQL item with this name, or None."""
    try:
        workspace_id = _workspace_id(workspace, headers)
        api_id = _api_id(workspace_id, name, headers)
        return (workspace_id, _graphql_definition(workspace_id, api_id, headers)) if api_id else None
    except Exception:                                                      # noqa: BLE001 — the guard must never block a create
        return None


def _relationships_lost(found, name, p, source_id, source_type, writable, tables, confirmed) -> list[dict]:
    """Relationships the existing API of this name (`found`, from _existing_api) has that the update would drop. A new
    name, or an API whose definition cannot be read, gives [] so that creating still works as before."""
    if not found:
        return []
    workspace_id, existing = found
    d = _drift.compare(p, existing, name, workspace_id, source_id, source_type, writable=writable, tables=tables, confirmed=confirmed)
    return d.get("relationships_unsupported", [])


@mcp.tool(title="Generate Rayfin connector entities", annotations=RO)
@safe
def rayfin_connector(workspace: _p.Workspace, source: _p.Source, connector: _p.Connector = "data", schema: _p.Schema = "dbo",
                     keys: _p.Keys = None, confirmed: _p.Confirmed = None,
                     tables: _p.TablesOnly = None, relationships: _p.RayfinRelationships = True, auth: _p.RayfinAuth = "",
                     ctx: Context = None) -> str:
    """Rayfin (Fabric Apps) connector entity files and schema.ts from the plan, with keys and @one/@many links.
    Returns JSON {path: file content}. Changes nothing in Fabric. Errors: {error, kind, hint}."""
    from . import rayfin_app                                   # n181: Fabric App items on? Checked before anything else
    from .rayfin import connector_auth
    auth = connector_auth(auth)                                # WS2: a mode other than application or delegated is refused
    _pre, off = rayfin_app.first_check(_headers(ctx), None, True)
    if off:
        return json.dumps(off, indent=2)
    p, item, _ = _plan(workspace, source, schema, keys, confirmed, ctx)
    schema = p.schema.schema                                   # n175: the name the metadata returns
    check_tables(p.schema, tables)
    st = {"Lakehouse": "SqlAnalyticsEndpoint", **{k: "SqlAnalyticsEndpoint" for k in ENDPOINT_ITEM_ROUTES}, "Warehouse": "Warehouse",
          "SQLDatabase": "SqlDbNative"}.get(item["type"], "SqlAnalyticsEndpoint")
    return json.dumps(rayfin_files(p, connector, st, tables=tables, relationships=relationships, auth=auth), indent=2)


def _source_inputs(workspace, source, schema, keys, confirmed, ctx):
    """Plan the source and collect what a definition needs from the item: ids, name, kind, SQL endpoint host, the
    database name the endpoint opens, and whether the lakehouse was created with schemas."""
    p, item, headers = _plan(workspace, source, schema, keys, confirmed, ctx)
    schema = p.schema.schema                                   # n175: the name the metadata returns
    p = _multi_schema.flatten(p)                               # MLA: "sap.Customer" is built as sap_Customer
    workspace_id = _workspace_id(workspace, headers)
    return p, dict(workspace_id=workspace_id, item_id=item.get("id", ""), item_name=item.get("displayName") or source,
                   item_kind=item.get("type", "Lakehouse"), schema=p.schema.schema, sql_endpoint=item.get("sql_host") or "",
                   sql_db=item.get("sql_db") or item.get("displayName") or source,
                   schemas_enabled=item.get("schemas_enabled", item.get("type", "Lakehouse") != "Lakehouse"),
                   onelake_tables_path=item.get("onelake_tables_path") or "")


def _layers(info: dict, silver_schema: str = "", gold_schema: str = "", pipeline: str = "", ctx=None, need: bool = True,
            which=("silver", "gold"), find: bool = False) -> dict:
    """WB2 (#54): where the silver tables and gold views this output reads are (layer_schemas.py): the call's arguments,
    else the pipeline named by `pipeline`, else this source's one Krusgraph pipeline in the build's workspace, else
    silver and gold. `need` false (nothing here reads silver or gold) skips reading Fabric. Never raises for a read.
    LFD9b: `find` looks for the pipeline even when the arguments name the schemas; the answer's `pipeline` names the
    pipeline found (absent when none was)."""
    from . import layer_schemas as _ls
    found, found_from, note = {}, "", ""
    given = all(bool((x or "").strip()) for k, x in (("silver", silver_schema), ("gold", gold_schema)) if k in which)
    if (pipeline or "").strip() or ((need or find) and not (given and not find) and info.get("item_kind", "Lakehouse") == "Lakehouse"):
        try:
            headers = _headers(ctx)
            ws = _out_ws(info["workspace_id"])
            label = f"{(info.get('read_from') or {}).get('item_name') or info['item_name']}.{info['schema']}"
            found, found_from, note = _ls.discover(_read_once(("items", ws), _workspace_items, ws, headers), label,
                                                   lambda route, i: _read_once((route, i), _item_definition_parts, ws, route, i, headers),
                                                   (pipeline or "").strip())
        except Exception as e:                                             # noqa: BLE001 - not known: the defaults, said
            note = (f"The workspace's pipelines could not be read ({type(e).__name__}), so the default schemas are used; "
                    "pass silver_schema and gold_schema to be sure.")
    out = _ls.resolve(silver_schema, gold_schema, found=found, found_from=found_from)
    if note:
        out["note"] = note
    if found:
        out["pipeline"] = found_from
    return out


def _model_on_silver(info: dict, silver_schema: str = "", pipeline: str = "", ctx=None, need: bool = False) -> tuple[bool, dict]:
    """LFD9b: whether the semantic model of this data product reads the pipeline's silver tables, and the layers
    (_layers). It does when the source is a lakehouse the pipeline writes into (no other target) and a Krusgraph pipeline
    of this source and schema is in the workspace, or the one `pipeline` names: then a filter_rows, which the pipeline
    applies, reaches the model after a run. Without a pipeline the model reads the source tables, as before."""
    if info.get("item_kind", "Lakehouse") != "Lakehouse" or info.get("read_from") or info.get("reads_at") or _cross(info):
        return False, _layers(info, silver_schema, "", pipeline, ctx, need=need, which=("silver",))
    lay = _layers(info, silver_schema, "", pipeline, ctx, need=True, which=("silver",), find=True)
    return bool(lay.get("pipeline")), lay


def _layers_shown(lay: dict, which=("silver", "gold")) -> dict:
    """The answer's `layers`: the schemas used, where each came from, and a note when a pipeline could not be used."""
    return {**{k: lay[k] for k in which}, "from": {k: lay["from"][k] for k in which},
            "said": lay["said"] if len(which) == 2 else f"Silver tables in {lay['silver']} (from {lay['from']['silver']}).",
            **({"note": lay["note"]} if lay.get("note") else {})}


def _combines(p, tables) -> bool:
    """Whether an output over these tables carries combined key columns, so reads the silver layer (n226)."""
    from . import combined_keys as _combined
    try:
        return bool(_combined.columns(p, tables))
    except Exception:                                                     # noqa: BLE001 - then nothing is read for it
        return False


def _ontology_inputs(workspace, source, schema, keys, confirmed, ctx):
    """The subset ontology.envelope takes as keyword arguments."""
    p, info = _source_inputs(workspace, source, schema, keys, confirmed, ctx)
    schema = p.schema.schema                                   # n175: the name the metadata returns
    return p, {**{k: info[k] for k in ("workspace_id", "item_id", "item_name", "item_kind", "schema", "sql_endpoint")},
               "schemas_enabled": info.get("schemas_enabled")}             # LS1: a partition names its schema only with schemas


def _ontology_summary(p, tables, lay: dict, schemas_enabled: bool | None = None, shared: dict | None = None) -> dict:
    """The ontology's summary; WB2 (#54): when it reads the silver layer, which schema and where that came from.
    MLC2FIX1: with `shared` (MLC2), the summary of the definition create_ontology sends."""
    out = _ontology.summary(p, tables, silver_schema=lay["silver"], schemas_enabled=schemas_enabled,
                            **({"shared": shared} if shared else {}))
    if out.get("reads"):
        out["reads_schema"] = {"silver": lay["silver"], "from": lay["from"]["silver"], **({"note": lay["note"]} if lay.get("note") else {})}
    return out


@mcp.tool(title="Draft a Fabric IQ ontology from the plan (nothing deployed)", annotations=RO)
@safe
def ontology_draft(workspace: _p.Workspace, source: _p.Source, name: _p.OntologyDraftName = "ontology", schema: _p.Schema = "dbo", keys: _p.Keys = None,
                   confirmed: _p.Confirmed = None, tables: _p.TablesOnly = None, silver_schema: _p.ReadSilverSchema = "",
                   ctx: Context = None) -> str:
    """Drafts a Fabric IQ ontology (preview) from the plan: entity types with keys, relationship types and bindings.
    Requires workspace and source. Returns JSON with a summary (the rule behind each key and link), the binding
    checklist, a Turtle file for Import ontology and the item definition parts. Changes nothing; create_ontology
    creates the item. Errors: {error, kind, hint}."""
    p, args = _ontology_inputs(workspace, source, schema, keys, confirmed, ctx)
    schema = p.schema.schema                                   # n175: the name the metadata returns
    check_tables(p.schema, tables)
    lay = _layers(args, silver_schema, "", "", ctx, need=_combines(p, tables), which=("silver",))   # WB2 (#54)
    silver = lay["silver"]
    parts = _ontology.ontology_parts(p, name, tables=tables, silver_schema=silver, **args)
    _pictures.keep("ontology", lambda: _pictures.ontology_from(_ontology.bindings(p, args["item_name"], schema, tables, silver, args["schemas_enabled"]),
                                                               _ontology.summary(p, tables, silver_schema=silver, schemas_enabled=args["schemas_enabled"])))   # n170: the proposal on the card
    renamed = _ontology.renamed_names(p, tables=tables, silver_schema=silver, **args)   # NAMEFIX3
    out = {
        "summary": _ontology_summary(p, tables, lay, args["schemas_enabled"]),
        **({"renamed_names": renamed} if renamed else {}),      # NAMEFIX3: only when two names would collide
        "bindings": _ontology.bindings(p, args["item_name"], schema, tables, silver, args["schemas_enabled"]),
        "ttl": _ontology.ontology_ttl(p, name, schema, tables, silver_schema=silver, schemas_enabled=args["schemas_enabled"]),
        "definition_parts": parts,
        "rest": {"method": "POST", "url": f"{FABRIC}/v1/workspaces/{args['workspace_id']}/ontologies",
                 "delegated_scope": "Item.ReadWrite.All", "body": _ontology.envelope(name, parts)},
        "note": "Ontology (preview): format follows the item's own definition as of 2026. Creating the item (create_ontology) needs "
                "the delegated permission Item.ReadWrite.All, which the hosted connector's app has had since 28 October 2026 "
                "(docs/SCOPES.md), and the tenant setting for Ontology (preview) items; the portal route (Import ontology with "
                "the TTL, then bind per `bindings`) needs neither.",
    }
    text = json.dumps(out, indent=2)
    if len(text) <= MAX_RESULT_CHARS:
        return text
    # A big schema: keep what a person reads first. Drop the two copies of the definition, then the TTL if it still does
    # not fit; bindings are cut per list by _bounded. Narrowing with tables= or the CLI gives the whole thing.
    out.pop("definition_parts"); out["rest"].pop("body")
    dropped = [f"the definition ({len(parts)} parts)"]
    if len(json.dumps(out, indent=2)) > MAX_RESULT_CHARS:
        out.pop("ttl"); dropped.append("the TTL")
    out["omitted"] = (", ".join(dropped) + " did not fit in one answer and were left out; the summary is complete. "
                      "Narrow with tables=, or run `fabric-backend ontology` (CLI) for the files.")
    return _bounded(out, MAX_RESULT_CHARS)                 # may still cut the binding lists, and says so under `truncated`


@mcp.tool(title="Create or update a Fabric IQ ontology from the plan (dry run by default)", annotations=WRITE, confirm=True)   # FOLLOW1
@safe
@_lifecycle("ontology")
def create_ontology(workspace: _p.Workspace, source: _p.Source, name: _p.OntologyName, schema: _p.Schema = "dbo", keys: _p.Keys = None,
                    confirmed: _p.Confirmed = None, tables: _p.TablesOnly = None, dry_run: _p.DryRun = True,
                    check: _p.CreateCheck = "", silver_schema: _p.ReadSilverSchema = "", pipeline: _p.LayerPipeline = "",
                    target_lakehouse: _p.TargetLakehouse = "", ctx: Context = None) -> str:
    """Creates a Fabric IQ ontology (preview) item from the plan (entity types with keys, relationship types and
    bindings to the tables), or updates the item of that name in place. Requires workspace, source and name; the
    delegated permission Item.ReadWrite.All, Contributor on the workspace and a Fabric capacity. Returns JSON with
    the definition parts and the REST call; with dry_run=false also the result, or kind consent when the permission
    is missing. Changes Fabric only with dry_run=false: an update replaces the
    item's definition, so entity types not in the plan leave it; no item is deleted. Errors: {error, kind, hint}."""
    if (check or "").strip():                                # n227: how a started create went; reads only
        return _create_status("create_ontology", workspace, name, check, ctx)
    shared = _combined_ontology(workspace, source, schema, name, dry_run, ctx)   # ON1: the matches the person accepted
    if shared is not None:
        return shared
    began = time.monotonic()
    p, args = _ontology_inputs(workspace, source, schema, keys, confirmed, ctx)
    _tool_result.create_step(_tool_result.PLAN_READ)         # FOLLOW1: a no-op unless KRUSGRAPH_PROGRESS and a token
    schema = p.schema.schema                                   # n175: the name the metadata returns
    check_tables(p.schema, tables)
    lay = _layers(args, silver_schema, "", pipeline, ctx, need=_combines(p, tables), which=("silver",))   # WB2 (#54)
    silver = lay["silver"]
    if (target_lakehouse or "").strip():                       # SM6 (G3): bound to the silver tables where the build wrote them
        at, refusal = _read_at(args, target_lakehouse, silver, ctx)
        if refusal:
            return refusal
        args = {**{k: at[k] for k in ("workspace_id", "item_id", "item_name", "item_kind", "schema", "sql_endpoint")},
                "schemas_enabled": at.get("schemas_enabled")}
    shared = shared_customer_spec(p, _shared_gold_schema())                        # MLC2: the accepted links' Customer
    concepts = shared_concepts_spec(p, _shared_gold_schema())                     # XL1: Product and Supplier
    parts = _ontology.ontology_parts(p, name, tables=tables, silver_schema=silver, shared=_ontology_shared(shared, concepts), **args)
    body = _ontology.envelope(name, parts, description=f"Created by Krusgraph from {source} ({schema})")
    _tool_result.create_step(_tool_result.DEFINITION_BUILT)  # FOLLOW1
    _pictures.keep("ontology", lambda: _pictures.ontology_from(_ontology.bindings(p, args["item_name"], schema, tables, silver, args["schemas_enabled"]),
                                                               _ontology.summary(p, tables, silver_schema=silver, schemas_enabled=args["schemas_enabled"])))   # n170: the dry run's picture
    renamed = _ontology.renamed_names(p, tables=tables, silver_schema=silver, shared=_ontology_shared(shared, concepts), **args)   # NAMEFIX3
    out = {"summary": _ontology_summary(p, tables, lay, args["schemas_enabled"], shared), "dry_run": dry_run,
           **({"renamed_names": renamed} if renamed else {}),      # NAMEFIX3: only when two names would collide; not sent
           **({"shared_customer": _shared_said(shared, "ontology")} if shared else {}),
           **({"shared_concepts": [f"{c['concept'].capitalize()} across {_X_and([c['names'].get(x, x) for x in c['systems']])}, "
                                   f"bound to {c['gold_schema']}.dim_{c['concept']}" for c in concepts]} if concepts else {}),
           "rest": {"method": "POST", "url": f"{FABRIC}/v1/workspaces/{_out_ws(args['workspace_id'])}/ontologies",
                    "update": f"{FABRIC}/v1/workspaces/{_out_ws(args['workspace_id'])}/ontologies/{{id}}/updateDefinition",
                    "delegated_scope": "Item.ReadWrite.All", "workspace_role": "Contributor", "parts": list(parts),
                    "spec": ("microsoft/fabric-rest-api-specs ontology/swagger.json: Items_CreateOntology and Items_UpdateOntologyDefinition, "
                             "long-running operations, item in preview; read 26 October 2026 (commit a96c37a)")},
           "after_creation": ["Open the ontology item in Fabric and review the entity types, keys and relationship types; keyless tables and composite keys are under summary.notes.",
                              "Check the data bindings per entity (the definition binds Direct Lake-style to the source item).",
                              "Fabric IQ's ontology agent and data agents can then use the ontology as context."],
           "note": ("Ontology (preview): the definition follows the generation-2 layout of the specification's example (model, database, namespaces, "
                    "entities, tables, relationships), checked against recorded definitions. " + _tool_status.answer_note("create_ontology"))}
    if dry_run:
        gate = _after_create.ontology_gate(out["summary"], {"workspace": workspace, "source": source, "schema": schema, "keys": keys,
                                                           "confirmed": confirmed}, args.get("item_kind") == "Lakehouse", name)
        if gate:                                                   # n229
            out = {"gate": gate, **out}
        out["parts"] = parts
        _confirm_writes.unshown("parts", parts)                    # FOLLOW1: every part, also those left out below
        text = json.dumps(out, indent=2)
        if len(text) > MAX_RESULT_CHARS:
            out["omitted"] = sorted(k for k in parts if k.startswith(("entities/", "tables/")))
            out["parts"] = {k: v for k, v in parts.items() if not k.startswith(("entities/", "tables/"))}
            text = json.dumps(out, indent=2)
        return text
    again = _still_running("create_ontology", _out_ws(args["workspace_id"]), name, body)   # n227: never a second create
    if again:
        return json.dumps({"dry_run": False, **again}, indent=2)
    with _answer_by(began + CREATE_ANSWER_SECONDS):
        result = _create_ontology(body, _out_ws(args["workspace_id"]), token_provider=lambda: auth.fabric(ctx))   # n221
    _remember("create_ontology", _out_ws(args["workspace_id"]), name, body, result)
    return _finish_create(out, result, "Item.ReadWrite.All", f"creating the ontology {name!r}", "create_ontology", name)


# ------------------------------------------------------------------ consultant tools -------
# Thin wrappers: the work is in semantic_model.py, paths.py, dictionary.py, dbt.py and drift.py. All read-only.


def _api_id(workspace: str, api: str, headers: dict) -> str | None:
    if len(api) == 36 and api.count("-") == 4:
        return api
    item = find_item_by_name(workspace, api, headers, ("GraphQLApi",))
    return item["id"] if item else None


@mcp.tool(title="Draft a Power BI semantic model (TMDL, nothing created)", annotations=RO)
@safe
def semantic_model_draft(workspace: _p.Workspace, source: _p.Source, name: _p.ModelDraftName = "semantic_model", schema: _p.Schema = "dbo",
                         keys: _p.Keys = None, confirmed: _p.Confirmed = None,
                         tables: _p.TablesShown = None, validate: _p.Validate = False, silver_schema: _p.ReadSilverSchema = "",
                         topics: _p.Topics = False, ctx: Context = None) -> str:
    """Drafts the plan as a Power BI semantic model in TMDL (Direct Lake on the source's SQL analytics endpoint):
    relationships with cardinality and filter direction, one active path per table pair, suggested measures that sum
    at the right level (validate=true also counts header amounts repeated in a flat table). Requires workspace and
    source. Returns JSON {path: content} for the definition folder plus README.generated.md listing the decisions to
    check. Changes nothing; create_semantic_model creates the item. Errors: {error, kind, hint}."""
    p, info = _source_inputs(workspace, source, schema, keys, confirmed, ctx)
    schema = p.schema.schema                                   # n175: the name the metadata returns
    checked = None
    if validate:
        _s, execute = _connected(workspace, source, schema, ctx)
        schema = _s.schema                                   # n175: the name the metadata returns
        try:
            checked = _with_path_agreement(p, execute, _evidence.validate(p, execute), max_items=60)   # GRAPH2b
        finally:
            getattr(execute, "close", lambda: None)()
    keep = _compact.match_tables(p.schema, tables)
    tables = sorted(keep, key=str.lower) if keep is not None else None
    lay = _layers(info, silver_schema, "", "", ctx, need=_combines(p, tables), which=("silver",))   # WB2 (#54): the silver it reads
    def drafted(chosen: list[str] | None) -> dict:
        out = _semantic_model.draft(p, {**info, "silver_schema": lay["silver"]}, name, chosen, validation=checked)
        _model_layers(out, lay)
        if _ai_reach.on():                                     # COPREAD1: who can ask AI about the model, off by default
            out["ai_reach"] = _ai_reach.part(p, out["parts"], name, _out_ws(info["workspace_id"]))
        out["note"] = ("Unit-tested against Microsoft's published TMDL samples. " + _tool_status.answer_note("semantic_model_draft")
                       + " create_semantic_model creates the item from it (" + _tool_status.short("create_semantic_model") + "). Open the "
                       "folder in Power BI Desktop (TMDL view) or create the item with the Fabric REST API; README.generated.md "
                       "lists what to check first.")
        return out
    if topics:
        from . import topic_drafts                             # TOPICS1: ignored with KRUSGRAPH_TOPICS off
        if topic_drafts.on():
            return _bounded(topic_drafts.draft(p, drafted(tables), checked), MAX_RESULT_CHARS, "Name fewer tables with `tables`.")
    asked = {"workspace": workspace, "source": source, "name": name, "schema": schema, "keys": keys, "confirmed": confirmed,
             "validate": validate, "silver_schema": silver_schema}
    # LEFT1: over the limit, the answer says it and names tables whose draft was made here and fits
    return _draft_subset.fit(drafted(tables), MAX_RESULT_CHARS, drafted, p,
                             set(tables or [t.name for t in p.schema]), {k: v for k, v in asked.items() if v}, _bounded)


@mcp.tool(title="Draft a Fabric semantic view (experimental)", annotations=RO)
@safe
def semantic_view_draft(workspace: _p.Workspace, source: _p.Source, name: _p.ViewDraftName = "semantic_view", schema: _p.Schema = "dbo",
                        tables: _p.TablesShown = None, validate: _p.ViewValidate = True,
                        show_personal_data: _p.ShowPersonalData = False, silver: _p.ViewSilver = False, ctx: Context = None) -> str:
    """Drafts lakehouse semantic view YAML; writes nothing. Returns JSON: the file, links that do not fit.
    Errors: {error, kind, hint}."""
    from . import semantic_view as _semantic_view
    problem = _semantic_view.view_name_problem(name)
    if problem:
        from .infer import PlanInputError
        raise PlanInputError(f"name: {problem}")
    p, info = _source_inputs(workspace, source, schema, None, None, ctx)
    checked = None
    if validate:
        _s, execute = _connected(workspace, source, p.schema.schema, ctx)
        try:
            checked = _evidence.validate(p, execute)
        finally:
            getattr(execute, "close", lambda: None)()
    keep = _compact.match_tables(p.schema, tables)
    tables = sorted(keep, key=str.lower) if keep is not None else None
    lay = None
    if silver:                                     # BL65: the silver layer's combined key columns, found as the model draft finds them
        lay = _layers(info, "", "", "", ctx, need=_combines(p, tables), which=("silver",))
        info = {**info, "silver_schema": lay["silver"]}
    out = _semantic_view.draft(p, info, name, tables, validation=checked, show_personal_data=show_personal_data, combined=silver)
    out["note"] = (_tool_status.answer_note("semantic_view_draft") + " Upload the file to the view folder in the lakehouse and "
                   "publish the view there; writing and publishing from Krusgraph are left for a later round.")
    if lay is not None and out.get("before_publish"):
        _model_layers(out, lay)
        if _silver_there(workspace, source, out["summary"], ctx) is False:
            out["silver_not_built"] = (f"The schema {out['summary']['reads']['schema']} is not in the source yet, so the silver tables are "
                                       "not built: run silver_notebook_draft to see the notebook and create_silver_notebook (or "
                                       "create_pipeline) to create it, run it in Fabric, then publish the view.")
        out["note"] += " " + out["before_publish"]
    text = json.dumps(out, indent=2)
    return text if len(text) <= MAX_RESULT_CHARS else _bounded(out, MAX_RESULT_CHARS, "Pass tables=[\"pattern*\"] to get a few tables at a time.")


# SW2 (Krusgraph Sweep): who reads a SQL endpoint, from Query Insights; read-only, by fixed rules (sweep_readers.py,
# docs/CAPACITY-COST.md). Registered only with KRUSGRAPH_SWEEP=1 (sweep_readers.on; off by default, like match_records, so every
# listing, count, cap and golden stays as it is until the maintainer switches it on); never in the default listing
# (tool_listing.DEFAULT). The function exists either way, for the tests.
# SW3: without a source, the workspace pass (sweep_readers.workspace_sweep: rules R2, R3, R7 and the tips C2, C3, C7, REST
# reads only); with a lakehouse as the source, also C1 from its krusgraph.health table (sweep_readers.c1).
# SW4: without a source, one ranked answer over the workspace: also R1 and C1 on its lakehouses and warehouses (at most
# sweep_readers.MAX_ENDPOINTS, the statements counted), R1's lineage condition, R4, R5, R6 and R7's same-definition
# branch, ranked by evidence class (docs/COST-SWEEP.md). Still off by default and outside the default listing.
class _SweepReader:
    """The workspace pass's reads (sweep_readers.workspace_sweep), as the signed-in user; GETs and getDefinition only."""

    def __init__(self, workspace_id: str, headers: dict, ctx):
        self.ws, self.headers, self.ctx = workspace_id, headers, ctx

    def _get(self, url: str, headers: dict) -> dict:
        from .deploy import send, Budget
        r = send("get", url, headers, write=False, budget=Budget(60), timeout=30)
        r.raise_for_status()
        return r.json() or {}

    def items(self) -> list[dict]:
        return _workspace_items(self.ws, self.headers)

    def schedules(self, item: dict) -> list[dict]:
        """List Item Schedules, at most three pages (pipeline_jobs.py cites the route and its Item.Read.All)."""
        from . import sweep_readers as _sweep
        out, url, pages = [], (f"{FABRIC}/v1/workspaces/{self.ws}/items/{item['id']}/jobs/"
                               f"{_sweep.RUNNABLE[item['type']]}/schedules"), 0
        while url and pages < 3:
            body = self._get(url, self.headers)
            out += body.get("value") or []
            url, pages = _next_page(body, url), pages + 1
        return out

    def runs(self, item: dict) -> list[dict]:
        return _job_instances(self.ws, item["id"], self.headers)

    def refresh_schedule(self, model: dict) -> dict:
        """Power BI REST, Datasets - Get Refresh Schedule In Group (Dataset.Read.All)."""
        return self._get(f"{POWERBI}/groups/{self.ws}/datasets/{model['id']}/refreshSchedule", _powerbi_headers(self.ctx))

    def refreshes(self, model: dict) -> list[dict]:
        from . import sweep_readers as _sweep
        body = self._get(f"{POWERBI}/groups/{self.ws}/datasets/{model['id']}/refreshes?$top={_sweep.REFRESH_TOP}",
                         _powerbi_headers(self.ctx))
        return list(body.get("value") or [])

    def definition(self, item: dict) -> dict:
        from . import sweep_readers as _sweep
        return _item_definition_parts(self.ws, _sweep.ROUTES[item["type"]], item["id"], self.headers,
                                      "TMDL" if item["type"] == "SemanticModel" else None)

    def unused(self, lakehouse: dict):
        return _lakehouse_unused(self.ws, lakehouse, self.ctx)

    def sql(self, item: dict):
        """SW4: an `execute` on the SQL endpoint of a lakehouse or warehouse, with the user's own SQL sign-in."""
        return _execute_factory(_resolve_source(self.ws, item["id"], self.headers), auth.sql(self.ctx))

    def kql_databases(self) -> list[dict]:
        """SW4: List KQL Databases (Workspace.Read.All), for properties.parentEventhouseItemId; at most three pages."""
        out, url, pages = [], f"{FABRIC}/v1/workspaces/{self.ws}/kqlDatabases", 0
        while url and pages < 3:
            body = self._get(url, self.headers)
            out += body.get("value") or []
            url, pages = _next_page(body, url), pages + 1
        return out


@safe
def cost_sweep(workspace: _p.Workspace, source: _p.SweepSource = "", days: _p.SweepDays = 30, ctx: Context = None) -> str:
    """Returns what runs in a workspace for no use Krusgraph can see, as one list ranked by evidence: schedules, runs,
    refreshes, who queries its SQL endpoints; with source, that one endpoint in detail. Read-only. Errors: {error, kind, hint}."""
    from . import sweep_readers as _sweep
    from .errors import explain as _explain_error
    headers = _headers(ctx)
    workspace_id = _workspace_id(workspace, headers)
    note = "Unit-tested on synthetic reads; not yet run against a live workspace. Rules, no AI; nothing was changed."
    if not (source or "").strip():
        out = _sweep.workspace_sweep(_SweepReader(workspace_id, headers, ctx), workspace, days)
        out["note"] = note
        text = json.dumps(out, indent=2, default=str)
        return text if len(text) <= MAX_RESULT_CHARS else _bounded(out, MAX_RESULT_CHARS, "Pass a smaller days= to read fewer days.")
    item = _resolve_source(workspace_id, source, headers)
    refused = _sweep.unsupported(item)
    if refused:
        return json.dumps(refused, indent=2)
    execute = _execute_factory(item, auth.sql(ctx))
    try:
        out = _sweep.sweep(execute, item, days)
        if item.get("type") == "Lakehouse":            # SW3: C1, from the check notebook's health table when it is there
            try:
                got = _sweep.c1(execute, item, days)
                out["findings"] += got["findings"]
                out["c1"] = {"plans": got["plans"], **({"note": got["note"]} if got["note"] else {})}
                out["read"]["statements_run"] += got["statements_run"]
            except Exception as exc:  # noqa: BLE001 - C1 is one more line; Query Insights was read
                out["cannot_see"].append("C1 (runs that found new source data): the health table could not be read ("
                                         + _explain_error(exc, "the health table").get("kind", "unexpected") + ").")
            out["read"]["note"] = (f"This sweep ran {out['read']['statements_run']} statements on the endpoint. They are "
                                   "billable, wake an idle endpoint and show in Query Insights within about 15 minutes.")
    except Exception as exc:  # noqa: BLE001 - a refused Query Insights read is said as such; the rest as usual
        answer = _sweep.no_access(exc)
        if answer is None:
            raise
        return json.dumps(answer, indent=2)
    finally:
        getattr(execute, "close", lambda: None)()
    # Its status is in tool_status.py while KRUSGRAPH_SWEEP is on (SWALL3); untested live, so its title ends in
    # "(experimental)" (tool_status.experimental).
    out["note"] = note
    text = json.dumps(out, indent=2, default=str)
    return text if len(text) <= MAX_RESULT_CHARS else _bounded(out, MAX_RESULT_CHARS, "Pass a smaller days= to read fewer days.")


from . import sweep_readers as _sweep_readers  # noqa: E402  (SW2)
if _sweep_readers.on():
    cost_sweep = mcp.tool(title="What runs with no use", annotations=RO)(cost_sweep)


# SW5: switching a schedule off that cost_sweep found (R3: a pipeline's or a notebook's schedule; R2: a model's scheduled
# refresh), after a dry run and a yes per item, with a receipt row, and switch_on to put the previous schedule back
# (sweep_apply.py, docs/COST-SWEEP.md). Registered only with KRUSGRAPH_SWEEP_APPLY=1, an operator setting of its own,
# off by default and separate from KRUSGRAPH_SWEEP; never in the default listing (tool_listing.DEFAULT), and left out
# with KRUSGRAPH_READ_ONLY=1 like every tool that writes. It never deletes anything.
def _signed_in_name(ctx) -> str:
    """The signed-in user's name for a receipt: the validated token's name claim (as the guided app shows it), else its
    preferred_username; empty outside Entra mode or without one."""
    if not getattr(auth, "entra", None):
        return ""
    tok = Auth._bearer(ctx)
    if not tok:
        return ""
    try:
        claims = auth.validator.validate(tok)
    except Exception:  # noqa: BLE001 - no name: the receipt says so
        return ""
    return str(claims.get("name") or claims.get("preferred_username") or "")[:120]


def _sweep_calls(ctx) -> tuple:
    """(fabric, powerbi, scopes): the two callers sweep_apply.run uses, as the signed-in user, and the delegated
    permissions each token is known to carry (None when it cannot be read; then the service is asked)."""
    from . import pipeline_jobs as _jobs
    from .deploy import send, Budget
    tokens: dict = {}

    def token(audience: str, read: bool) -> str:
        key = (audience, read)
        if key not in tokens:
            tokens[key] = auth.fabric(ctx) if audience == "Fabric" else auth.powerbi(ctx, read=read)
        return tokens[key]

    def caller(audience: str):
        def call(method: str, url: str, json=None):
            hdr = {"Authorization": f"Bearer {token(audience, method == 'get')}", "Content-Type": "application/json"}
            kw = {"json": json} if json is not None else {}
            return send(method, url, hdr, write=method != "get", budget=Budget(60), timeout=30, **kw)
        return call
    scopes: dict = {}
    for audience in ("Fabric", "Power BI"):
        try:
            scopes[audience] = _jobs.token_scopes(token(audience, False))
        except Exception:  # noqa: BLE001 - no token now: the call itself says so
            scopes[audience] = None
    return caller("Fabric"), caller("Power BI"), scopes


@safe
def sweep_apply(workspace: _p.Workspace, switch_off: _p.SweepSwitchOff = None, switch_on: _p.SweepSwitchOn = None,
                dry_run: _p.DryRun = True, confirmed: _p.SweepConfirmed = None, ctx: Context = None) -> str:
    """Switches off a schedule cost_sweep found (a pipeline's or notebook's schedule, a model's scheduled refresh), or
    back on from its receipt. Dry run by default; changes only items whose confirm code is in confirmed. Never deletes.
    Returns each item's change and a receipt to undo it. Errors: {error, kind, hint}."""
    from . import sweep_apply as _apply
    headers = _headers(ctx)
    workspace_id = _workspace_id(workspace, headers)
    fabric, powerbi, scopes = _sweep_calls(ctx)
    out = _apply.run(fabric, powerbi, workspace_id, _workspace_items(workspace_id, headers), switch_off, switch_on,
                     dry_run, confirmed, by=_signed_in_name(ctx), scopes=scopes, admin=_execute_admin())
    out["workspace"] = workspace
    text = json.dumps(out, indent=2, default=str)
    return text if len(text) <= MAX_RESULT_CHARS else _bounded(out, MAX_RESULT_CHARS, "Name fewer schedules in one call.")


from . import sweep_apply as _sweep_apply  # noqa: E402  (SW5)
if _sweep_apply.on():
    sweep_apply = mcp.tool(title="Switch a schedule off, or back on", annotations=WRITE)(sweep_apply)


MODEL_READ_SCOPE = "SemanticModel.ReadWrite.All (or Item.ReadWrite.All)"
MODEL_READ_SPEC = ("fabric-rest-api-specs a96c37a semanticModel/swagger.json, Items_GetSemanticModelDefinition (format TMDL): delegated "
                   "scope SemanticModel.ReadWrite.All or Item.ReadWrite.All, read and write permission on the model. The read-only "
                   "alternative, the Power BI REST executeQueries (Dataset.Read.All, Read and Build), is documented as \"Only DAX queries are "
                   "supported at this time. MDX, INFO functions and DMV queries are not supported\" (Power BI REST reference, "
                   "microsoft/PowerBI-CSharp swagger 5.1.0), so no read-only REST path returns a model's relationships today; "
                   "docs/SCOPES.md has the comparison.")


def _model_tmdl(workspace_id: str, workspace: str, model: str, tmdl, headers: dict) -> tuple[dict, dict, str | None]:
    """A semantic model's TMDL files and how they were read: `tmdl` as given (no call), or Fabric's getDefinition with
    the permission MODEL_READ_SCOPE names. Returns (parts, meta, None), or ({}, {}, the error's JSON) when the model is
    not found or Fabric refuses the read. Shared by compare_semantic_model and directlake_move_draft (MIGDL1)."""
    meta = {"name": model or "(from tmdl)", "read_with": "TMDL files given in `tmdl`; no call to the model"}
    from . import linear_text as _lt                                      # SEC4a: a size limit on the TMDL text
    if tmdl:
        big = _lt.tmdl_too_large(tmdl, True)
        return ({}, {}, json.dumps(big, indent=2)) if big else (dict(tmdl), meta, None)
    item = {"id": model} if _GUID.match(model.strip()) else find_item_by_name(workspace_id, model, headers, ("SemanticModel",))
    if not item:
        return {}, {}, json.dumps({"error": f"no semantic model named {model!r} in workspace {workspace}", "kind": "not_found",
                                   "hint": "Check the name in the Fabric portal (the model's own name, not its report's), or pass its id."}, indent=2)
    meta = {"name": model, "id": item["id"], "read_with": "Fabric getDefinition (TMDL)", "delegated_scope": MODEL_READ_SCOPE,
            "spec": MODEL_READ_SPEC}
    try:
        parts = _item_definition_parts(workspace_id, "semanticModels", item["id"], headers, fmt="TMDL")
        big = _lt.tmdl_too_large(parts, False)
        return ({}, {}, json.dumps(big, indent=2)) if big else (parts, meta, None)
    except requests.HTTPError as e:
        status = int(getattr(e.response, "status_code", 0) or 0)
        if status in (401, 403):
            return {}, {}, json.dumps({"error": f"Fabric refused reading the definition of {model!r} (HTTP {status}): reading a semantic "
                                                f"model's relationships needs the delegated permission {MODEL_READ_SCOPE} and write "
                                                "permission on the model.",
                                       "kind": "consent", "scope": MODEL_READ_SCOPE,
                                       "hint": "The operator adds the permission to the Entra app and an administrator consents (docs/SCOPES.md); "
                                               "it is the same one create_semantic_model needs. Meanwhile pass the model's TMDL files as `tmdl` "
                                               "(from a PBIP folder or the workspace's Git repository): that needs no permission."}, indent=2)
        raise


@mcp.tool(title="Compare a Power BI semantic model with the plan", annotations=RO)
@safe
def compare_semantic_model(workspace: _p.Workspace, source: _p.Source, model: _p.CompareModel = "", schema: _p.Schema = "dbo", keys: _p.Keys = None,
                           confirmed: _p.Confirmed = None, check_data: _p.CheckData = False, max_items: _p.MaxItems = 60,
                           tmdl: _p.Tmdl = None, ctx: Context = None) -> str:
    """Compares an existing Power BI semantic model with the plan: missing, contradicted and extra relationships,
    cardinality, direction, active, stale columns, suggested measures. Requires workspace, source and model
    (SemanticModel.ReadWrite.All or Item.ReadWrite.All) or tmdl (no permission). Returns JSON with the differences and
    confirmed entries for extra links. Changes nothing. Errors: {error, kind, hint}."""
    from . import model_compare as _mc
    if not model and not tmdl:
        return json.dumps({"error": "Name the semantic model (`model`, its name or id), or pass its definition files as `tmdl`.",
                           "kind": "bad_input", "hint": "list_sources does not list models; the Fabric portal (or Microsoft's own Fabric "
                                                        "MCP servers) shows the semantic models in a workspace."}, indent=2)
    execute = None
    if check_data:
        s, execute = _connected(workspace, source, schema, ctx)
        schema = s.schema                                   # n175: the name the metadata returns
        p = _hosted_plan(s, keys, confirmed, execute)
        headers = _headers(ctx)
    else:
        p, _, headers = _plan(workspace, source, schema, keys, confirmed, ctx)
        schema = p.schema.schema                                   # n175: the name the metadata returns
    try:
        workspace_id = _workspace_id(workspace, headers)
        parts, meta, refused = _model_tmdl(workspace_id, workspace, model, tmdl, headers)
        if refused:
            return refused
        m = _mc.from_tmdl(parts)
        validation = data = None
        if execute is not None:
            budget = max(1, min(int(max_items), 200))
            validation = _evidence.validate(p, execute, max_items=budget)
            used = len(validation["keys"]) + len(validation["relationships"])
            data = {}
            for mt, mc_, ot, oc in _mc.to_check(_mc.compare(p, m)):
                if used + 2 > budget:
                    break
                one = execute(_evidence.key_sql(p.schema.schema, ot, [oc]))[0]
                n, nulls, distinct = (int(one.get(k) or 0) for k in ("n", "nulls", "distinct_keys"))
                rel = execute(_evidence.relationship_sql(p.schema.schema, mt, [mc_], ot, [oc]))[0]
                wv, orph = int(rel.get("with_value") or 0), int(rel.get("orphans") or 0)
                data[f"{mt}.{mc_} -> {ot}.{oc}"] = {"one_side": {"verdict": _evidence.key_verdict(n, nulls, distinct)},
                                                   "orphans": {"orphans": orph, "verdict": _evidence.relationship_verdict(wv, orph)}}
                used += 2
    finally:
        if execute is not None:
            getattr(execute, "close", lambda: None)()
    out = _mc.compare(p, m, validation, data)
    out = {"summary": out.pop("summary"), "model": meta, **out}
    from . import dax_refs as _dax_refs                                  # n126: what uses each column whose source is gone
    out["column_usage"] = _dax_refs.for_compare(parts, out["tables"]["columns_gone"])
    if validation is not None:
        out["validate_plan"] = validation["summary"]
    out["note"] = ("Unit-tested against a model fixture over the shop schema and Microsoft's sample PBIP model. "
                   + _tool_status.answer_note("compare_semantic_model") + " The comparison reads names and metadata only, no rows from the model.")
    return _bounded(out, MAX_RESULT_CHARS)


# MIGDL1 (round 1 of 2): what blocks moving an Import model to Direct Lake (directlake_move.py, docs/DIRECT-LAKE-MOVE.md).
# Read-only; the model is read as compare_semantic_model reads it (_model_tmdl). Registered by default (Gustav, 22 December
# 2026); outside the default listing of 16, like compare_semantic_model.
@mcp.tool(title="Direct Lake move blockers", annotations=RO)
@safe
def directlake_move_draft(workspace: _p.Workspace, source: _p.Source, model: _p.MoveModel = "", schema: _p.Schema = "dbo",
                          tmdl: _p.MoveTmdl = None, ctx: Context = None) -> str:
    """What blocks moving an Import model to Direct Lake on source: per table straight over, to redo (reason, Learn
    rule) or missing; measures flagged. Needs model (as compare_semantic_model) or tmdl. Returns JSON; changes nothing.
    Errors: {error, kind, hint}."""
    from . import directlake_move as _dlm
    if not model and not tmdl:
        return json.dumps({"error": "Name the semantic model (`model`, its name or id), or pass its definition files as `tmdl`.",
                           "kind": "bad_input", "hint": "The same model compare_semantic_model reads: a name or id in the workspace, "
                                                        "or the TMDL files of a PBIP folder or the workspace's Git repository."}, indent=2)
    p, _, headers = _plan(workspace, source, schema, None, None, ctx)
    workspace_id = _workspace_id(workspace, headers)
    parts, meta, refused = _model_tmdl(workspace_id, workspace, model, tmdl, headers)
    if refused:
        return refused
    out = _dlm.report(p, parts)
    out = {"summary": out.pop("summary"), "model": meta, "source": {"workspace": workspace, "source": source,
                                                                    "schema": p.schema.schema}, **out}
    out["note"] = ("A draft report by fixed rules, unit-tested on synthetic TMDL fixtures; not run against Fabric. It reads names "
                   "and metadata only, no rows, and changes neither the model nor its reports.")
    return _bounded(out, MAX_RESULT_CHARS, "Pass fewer TMDL files in `tmdl` (one table's file and relationships.tmdl).")


@safe
def join_path(workspace: _p.Workspace, source: _p.Source, start: _p.Start, end: _p.End, schema: _p.Schema = "dbo",
              keys: _p.Keys = None, confirmed: _p.Confirmed = None, role: _p.JoinRole = None, ctx: Context = None) -> str:
    """Finds the shortest chain of relationships between two tables. Requires workspace, source, start and end. Returns
    each hop's rule, each equally short path (role picks one), T-SQL; with no path, the missing link as a confirmed
    entry. Metadata only. Errors: {error, kind, hint}."""
    p, _, _ = _plan(workspace, source, schema, keys, confirmed, ctx)
    schema = p.schema.schema                                   # n175: the name the metadata returns
    return json.dumps(_paths.join_path(p, start, end, role=role, compact=True), indent=2)   # JPATH1


# GRAPH2a: with KRUSGRAPH_JOIN_TREE=1 (join_tree.on, read at start; off by default) join_path takes tables=[...] and
# answers for three or more tables with the smallest join tree (fabric_backend/join_tree.py). Off, the function above is
# registered as it was, in the same place, so the listing and every answer stay byte for byte; a `tables` argument
# is then ignored by the SDK as any unknown argument is.
from . import join_tree as _join_tree  # noqa: E402
if _join_tree.on():
    @safe
    def join_path(workspace: _p.Workspace, source: _p.Source, start: _p.Start, end: _p.End, schema: _p.Schema = "dbo",
                  keys: _p.Keys = None, confirmed: _p.Confirmed = None, role: _p.JoinRole = None,
                  tables: _p.JoinTables = None, ctx: Context = None) -> str:
        """Finds the shortest chain of relationships between two tables. Requires workspace, source, start and end. Returns
        each hop's rule, each equally short path (role picks one), T-SQL; with no path, the missing link as a confirmed
        entry; with tables, the smallest join tree and its grain. Metadata only. Errors: {error, kind, hint}."""
        p, _, _ = _plan(workspace, source, schema, keys, confirmed, ctx)
        return json.dumps(_join_tree.answer(p, start, end, tables, role=role, compact=True), indent=2)


join_path = mcp.tool(title="Shortest join path between two tables", annotations=RO)(join_path)


@mcp.tool(title="Analyse the schema as a graph (roles, centrality, areas, ambiguity)", annotations=RO)
@safe
def analyze_schema(workspace: _p.Workspace, source: _p.Source, schema: _p.Schema = "dbo", keys: _p.Keys = None,
                   confirmed: _p.Confirmed = None, tables: _p.TablesShown = None, detail: _p.Detail = "auto",
                   ctx: Context = None) -> str:
    """Reads the plan as a graph: each table's role (fact, dimension, bridge, isolated), the most central tables, subject
    areas, cycles, table pairs with more than one path, and which relationships can be active together. Requires
    workspace and source. Returns JSON. Metadata only, no data queries; changes nothing. Errors: {error, kind,
    hint}."""
    p, _, _ = _plan(workspace, source, schema, keys, confirmed, ctx)
    schema = p.schema.schema                                   # n175: the name the metadata returns
    keep = _compact.match_tables(p.schema, tables)
    out = _graphs.analyze(p)
    out["summary"] = p.summary().splitlines()[0] + "; " + out["summary"]
    short = _compact.pick_detail(detail, len(keep) if keep is not None else len(p.schema)) == "summary"
    body = _compact.analysis_summary(out, keep) if short else _compact.analysis_filtered(out, keep)
    from . import critical as _critical
    if _critical.enabled():                                    # GRAPH2d: bearing tables and links (KRUSGRAPH_CRITICAL_TABLES)
        body["critical"] = _critical.analyze(p, out["roles"], keep=keep, summary=short)
    return _bounded(body, MAX_RESULT_CHARS, _compact.NARROW_HINT)


@mcp.tool(title="Suggest missing relationships, checked against the data", annotations=RO)
@safe
def suggest_relationships(workspace: _p.Workspace, source: _p.Source, schema: _p.Schema = "dbo", keys: _p.Keys = None,
                          confirmed: _p.Confirmed = None, check: _p.Check = 15, ctx: Context = None) -> str:
    """Finds columns that look like references to another table's key but are in no relationship, ranks them and counts the
    best against the data (share of values found, distinct values). Requires workspace and source. Returns JSON
    candidates, each with a confirmed entry for plan_backend or create_backend. Read-only counting queries; applies
    nothing. Errors: {error, kind, hint}."""
    s, execute = _connected(workspace, source, schema, ctx)
    schema = s.schema                                   # n175: the name the metadata returns
    try:
        p = _hosted_plan(s, keys, confirmed, execute)
        out = _graphs.suggest(p, execute, check=max(0, min(int(check), 100)))
        if _time_links.enabled() and (links := _time_links.suggest(p, execute, _time_links.split_confirmed(confirmed)[1])):
            out["time_links"] = links                          # IOT1: a link through a machine and a time, counted, for a yes
        if _link_evidence.on():                                # EVID1: what the views join, counted, and a trail per candidate
            out["link_evidence"] = _link_evidence.suggest(p, execute, out, check=max(0, min(int(check), 100)))
    finally:
        getattr(execute, "close", lambda: None)()
    out["summary"] = (p.summary().splitlines()[0] + f"; {len(out['candidates'])} candidate(s), {out['checked_against_data']} checked against the data"
                      + (f", {out['dropped_count']} dropped before counting (see dropped)" if out.get("dropped_count") else ""))
    if "link_evidence" in out:                                  # EVID1
        found = out["link_evidence"]["candidates"]
        out["summary"] += (f"; {len(found)} join(s) observed in views that the plan does not have, "
                           f"{sum(1 for c in found if c['state'] == 'use and rows agree')} of them agreeing with the rows (see link_evidence)")
    return json.dumps(out, indent=2, default=str)


@mcp.tool(title="Data dictionary in Markdown", annotations=RO)
@safe
def data_dictionary(workspace: _p.Workspace, source: _p.Source, schema: _p.Schema = "dbo", keys: _p.Keys = None,
                    confirmed: _p.Confirmed = None, validate: _p.Validate = False, max_items: _p.MaxItems = 60,
                    tables: _p.TablesShown = None, comments: _p.Comments = False, ctx: Context = None) -> str:
    """Writes hand-over documentation: tables, columns and types, keys and relationships with their rules, keyless tables,
    ambiguous columns, the ER diagram and an empty Description column. Requires workspace and source. Returns
    Markdown text, cut on a line above 60 000 characters. Changes nothing. Errors: {error, kind, hint}."""
    if validate:
        s, execute = _connected(workspace, source, schema, ctx)
        schema = s.schema                                   # n175: the name the metadata returns
        try:
            p = _hosted_plan(s, keys, confirmed, execute)
            checked = _evidence.validate(p, execute, max_items=max(1, min(int(max_items), 200)))
        finally:
            getattr(execute, "close", lambda: None)()
    else:
        p, _, _ = _plan(workspace, source, schema, keys, confirmed, ctx)
        schema = p.schema.schema                                   # n175: the name the metadata returns
        checked = None
    keep = _compact.match_tables(p.schema, tables)
    if comments:                                                    # DESC1: the same texts as a notebook draft the user runs
        from . import descriptions as _descriptions
        d = _descriptions.notebook(p, source, schema, keep, max_chars=MAX_RESULT_CHARS // 2 - 4_000)   # the entries repeat the texts
        return json.dumps({"path": f"notebooks/{source}-{schema}-descriptions/notebook-content.py", **d,
                           "summary": p.summary().splitlines()[0] + f"; {d['counts']['tables']} table and {d['counts']['columns']} "
                           "column description(s); the notebook never overwrites a comment and changes nothing while WRITE = False",
                           "next": "Read the notebook, run it once as it is, then with WRITE = True. Docs: docs/DESCRIPTIONS.md."
                                   + (f" Left out to stay small: {', '.join(d['left_out_tables'])}; pass tables to draft them."
                                      if d["left_out_tables"] else "")}, indent=2, default=str)
    md = _dictionary.data_dictionary(p, source, schema, checked, product=os.environ.get("PRODUCT_NAME", "Krusgraph"), tables=keep)
    return _compact.bounded_text({"path": f"docs/{source}-{schema}-data-dictionary.md", "markdown": md, "summary": p.summary()}, "markdown", DRAFT_CHARS.get() or MAX_RESULT_CHARS)


@mcp.tool(title="dbt schema.yml with source tests", annotations=RO)
@safe
def dbt_schema(workspace: _p.Workspace, source: _p.Source, schema: _p.Schema = "dbo", source_name: _p.SourceName = None,
               keys: _p.Keys = None, confirmed: _p.Confirmed = None,
               tables: _p.TablesShown = None, arguments_block: _p.ArgumentsBlock = True, project: _p.DbtProject = False,
               check_rows: _p.CheckRows = False, quality: _p.Quality = None, profile: _p.DbtProfile = False,
               fixes: _p.AcceptedFixes = None, ctx: Context = None) -> str:
    """Writes a dbt sources file: unique and not_null on key columns, relationships tests on single-column
    relationships, composite ones as comments. project=true: a dbt project draft for dbt-fabric 1.12 on dbt-core
    1.12 (Fabric Warehouse T-SQL): typed, de-duplicated staging models; marts per domain joined only over
    relationships check_rows counted many-to-one, child facts summed before the join; untemplated parts and TODOs
    listed. quality: the same checks as Great Expectations and/or Soda drafts; profile: a Fabric profiles.yml.
    Requires workspace and source. Returns YAML text, or JSON files for a project.
    Read-only (check_rows counts rows); creates nothing, runs no dbt. Errors: {error, kind, hint}."""
    validation, resolved = None, None
    if fixes:                                                           # n156: the accepted fixes need the counts
        from . import fix_plan as _fix_plan
        from .infer import PlanInputError
        if not project:
            raise PlanInputError("fixes: only with project=true; the sources file has no models to put them in")
        _fix_plan.parse_accepted(fixes)
        check_rows = True
    if check_rows:
        s, execute = _connected(workspace, source, schema, ctx)
        schema = s.schema                                   # n175: the name the metadata returns
        try:
            p = _hosted_plan(s, keys, confirmed, execute)
            # review L5: with fixes, count as far as validate_plan can (max_items up to 200), so an id it gave is found here
            validation = _evidence.validate(p, execute, max_items=200 if fixes else 60)
            item = getattr(execute, "source_item", None) or {}
            if fixes:
                resolved = _fix_plan.resolve(_fix_plan.propose(p, validation, execute)["fixes"], fixes, p)
        finally:
            getattr(execute, "close", lambda: None)()
    else:
        p, item, _ = _plan(workspace, source, schema, keys, confirmed, ctx)
        schema = p.schema.schema                                   # n175: the name the metadata returns
    keep = _compact.match_tables(p.schema, tables)
    tables = sorted(keep, key=str.lower) if keep is not None else None
    src = source_name or schema
    database = item.get("sql_db") or item.get("displayName") or source
    if project:
        out = {"summary": p.summary().splitlines()[0], **_dbt.project(p, src, schema, database, validation, tables, arguments_block, resolved)}
        if quality:
            out["files"] = dict(sorted({**out["files"], **_quality.suites(p, schema, quality, validation, tables)}.items()))
        if profile:
            out["files"] = dict(sorted({**out["files"], "profiles.yml": _quality.profiles_yml(out["project"], schema)}.items()))
        if validation is not None:
            out["counts"] = validation["summary"]
        text = json.dumps(out, indent=2)
        if len(text) > MAX_RESULT_CHARS:           # the biggest models go first; the README and the YAML stay
            out["omitted"] = []
            while len(json.dumps(out, indent=2)) > MAX_RESULT_CHARS and any(k.endswith(".sql") for k in out["files"]):
                biggest = max((k for k in out["files"] if k.endswith(".sql")), key=lambda k: (len(out["files"][k]), k))
                out["omitted"].append(biggest)
                out["files"] = {k: v for k, v in out["files"].items() if k != biggest}
            out["hint"] = "Models left out of this answer because of its size are under omitted; pass tables for them."
            text = json.dumps(out, indent=2)
        return text
    yml = _dbt.schema_yml(p, src, schema, database=database, tables=tables, arguments_block=arguments_block)
    out = {"path": _dbt.sources_path(src), "yaml": yml, "summary": p.summary()}
    if quality:
        out["quality"] = _quality.suites(p, schema, quality, validation, tables)
    return _compact.bounded_text(out, "yaml", DRAFT_CHARS.get() or MAX_RESULT_CHARS)


@mcp.tool(title="Draft domains and contracts", annotations=RO)
@safe
def domain_draft(workspace: _p.Workspace, source: _p.Source, schema: _p.Schema = "dbo",
                 confirmed: _p.Confirmed = None, check_rows: _p.CheckRows = False, domains: _p.DomainCut = None,
                 ctx: Context = None) -> str:
    """Proposes data domains from the plan, with interfaces and an ODCS data contract each. Requires workspace and
    source. Returns JSON. Changes nothing. Errors: {error, kind, hint}."""
    validation = None
    if domains is not None:
        from . import domain_cut as _cut
        _cut.given(domains)                                                     # FIX6: a cut that cannot be read, before anything is
    if check_rows:
        s, execute = _connected(workspace, source, schema, ctx)
        schema = s.schema                                   # n175: the name the metadata returns
        try:
            p = _hosted_plan(s, None, confirmed, execute)
            validation = _evidence.validate(p, execute)
        finally:
            getattr(execute, "close", lambda: None)()
    else:
        p, _, _ = _plan(workspace, source, schema, None, confirmed, ctx)
        schema = p.schema.schema                                   # n175: the name the metadata returns
    _pictures.keep("map", lambda: _pictures.map_from_plan(p))                   # n170: the products' picture places these
    out = _domains.draft(p, schema, source, validation, cut=domains)
    out["note"] = (("A proposal from keys and relationships, not a decision: review the names and the boundaries. " if domains is None else
                    "Your own domains, kept as you gave them; `cut` says what they leave open. ") +
                   "Krusgraph creates no Fabric domain; that is POST /v1/admin/domains, which needs a Fabric administrator "
                   "(Tenant.ReadWrite.All), so the customer's admin creates domains from this proposal.")
    from . import product_suggestions as _more
    if _more.on():                                                         # DPROD1: the suggested products and their contracts
        out.update(_more.draft_part(p, schema, source, validation, len(json.dumps(out, indent=2)), MAX_RESULT_CHARS - 2000, out["domains"]))
    return _bounded(out, MAX_RESULT_CHARS)


@mcp.tool(title="SAP tables and links the SAP pack recognises (nothing created)", annotations=RO)
@safe
def sap_pack_draft(workspace: _p.Workspace, source: _p.Source, schema: _p.SapSchema = "dbo", keys: _p.SapKeys = None,
                   confirmed: _p.SapConfirmed = None, variant: _p.SapVariant = None, export: _p.SapExport = "none",
                   ctx: Context = None) -> str:
    """Shows which tables of the source the SAP pack recognises (VBAK, VBAP, LIKP, VBRK, KNA1…, with or without a
    prefix such as sap_), their keys with MANDT, the order-to-cash relationships it applies with the public source of
    each, the ones it lists but does not apply (VBFA), missing pack tables and columns, and the traps (client, header
    vs item amounts, currency, leading zeros, partner functions). Requires workspace and source. Returns JSON, with
    the chosen export when export is not "none". Changes nothing. Errors: {error, kind, hint}."""
    p, _, _ = _plan(workspace, source, schema, keys, confirmed, ctx)
    schema = p.schema.schema                                   # n175: the name the metadata returns
    from . import sap_move as _sap_move                               # SAPMIG1: only with KRUSGRAPH_SAP_MOVE; the answer itself otherwise
    from . import sap_draft_fit                               # SAPPLANT1: sources by id; what does not fit is named, no link dropped
    return sap_draft_fit.fit(_sap_move.with_draft(_sap_pack.draft(p, source_name=schema, export=export, variant=variant), p),
                             MAX_RESULT_CHARS, _compact.NARROW_HINT)


@mcp.tool(title="Compare today's plan with an existing GraphQL API", annotations=RO)
@safe
def plan_drift(workspace: _p.Workspace, source: _p.Source, api: _p.DriftApi, schema: _p.Schema = "dbo", keys: _p.Keys = None,
               confirmed: _p.Confirmed = None, tables: _p.TablesOnly = None, writable: _p.DriftWritable = False,
               ctx: Context = None) -> str:
    """Compares today's plan with an existing API for GraphQL item: new tables and columns, mapped columns the source no
    longer has, relationships the plan no longer supports, and whether create_backend with that name would change
    anything. Requires workspace, source and api. Returns JSON; stops reading what builds on the tables after 40 s
    and lists what it did not read (time_limit). Changes nothing. Errors: {error, kind, hint}."""
    import time as _time
    deadline = _time.monotonic() + DRIFT_SECONDS                       # n218: stop in time, say what was not read
    p, item, headers = _plan(workspace, source, schema, keys, confirmed, ctx)
    schema = p.schema.schema                                   # n175: the name the metadata returns
    check_tables(p.schema, tables)
    workspace_id = _workspace_id(workspace, headers)
    api_id = _api_id(workspace_id, api, headers)
    if not api_id:
        return json.dumps({"error": f"no API for GraphQL named {api!r} in workspace {workspace}", "kind": "not_found",
                           "hint": "list_sources lists the GraphQL APIs in a workspace."}, indent=2)
    existing = _graphql_definition(workspace_id, api_id, headers)
    source_id, source_type = source_for(workspace_id, item, headers)
    out = _drift.compare(p, existing, api, workspace_id, source_id, source_type, writable=writable, tables=tables, confirmed=confirmed)
    touched = sorted({str(x["table"]).split(".")[-1] for x in out.get("tables_gone", []) + out.get("removed_columns", [])})
    if touched:
        edges, skipped = _lineage_edges(workspace_id, item, schema, set(touched) | {t.name for t in p.schema}, headers, execute=None,
                                        deadline=deadline)
        out["impact"] = _lineage.impact_of_changes(edges, touched)
        out["impact_note"] = ("objects in the workspace that use the tables a re-run would drop columns from or lose; read from the "
                              "objects' definitions (views not included here, see lineage)" + (f"; {len(skipped)} item(s) could not be read" if skipped else ""))
        from . import dax_refs as _dax_refs                              # n126: which measures the removed columns break
        usage = _dax_refs.for_drift(edges, out, _before(deadline, lambda mid: _item_definition_parts(workspace_id, "semanticModels", mid, headers, fmt="TMDL")))
        if usage:
            out["column_usage"] = usage
        late = [x["item"] for x in skipped if x.get("reason") == "time_limit"] + \
               [m["model"] for m in (usage or {}).get("models", []) if "time limit" in str(m.get("could_not_read_the_model", ""))]
        if late:
            out["time_limit"] = {"seconds": DRIFT_SECONDS, "not_read": late,
                                 "said": f"Stopped after {DRIFT_SECONDS} s: the comparison above is complete, but {len(late)} "
                                         "item(s) that may build on the changed tables were not read in time. lineage with "
                                         "table= reads them one table at a time."}
    if _model_binding.enabled():                                       # BIND1: off by default; the answer is as before then
        out["bindings"] = _drift_bindings(workspace, workspace_id, item, headers, deadline)
    return json.dumps(out, indent=2)


def _drift_bindings(workspace: str, workspace_id: str, item: dict, headers: dict, deadline: float | None) -> dict:
    """BIND1: the semantic models Krusgraph built in the API's workspace (model_binding.is_krusgraph_model), each
    against the workspace it sits in. Reads each model's TMDL definition, as compare_semantic_model does (the same
    permission); reports are not read here (verify_build checks a report's binding). Changes nothing."""
    names = _bind_names((workspace_id, workspace))
    hosts = {str(item.get("sql_host") or "").lower(): str(workspace_id).lower()} if item.get("sql_host") else {}
    read = _before(deadline, _item_definition_parts)
    found, not_read = [], []
    for it in _workspace_items(workspace_id, headers):
        if it.get("type") != "SemanticModel":
            continue
        name = str(it.get("displayName") or it.get("id"))
        try:
            parts = read(workspace_id, "semanticModels", it["id"], headers, fmt="TMDL")
        except Exception as e:                                         # noqa: BLE001 - said, by name
            not_read.append({"item": name, "why": str(e) if isinstance(e, TimeLimit) else _verify._why(e)})
            continue
        if _model_binding.is_krusgraph_model(name, parts):
            found += _model_binding.check_model(name, workspace_id, parts, names, hosts)
    out = _model_binding.block(found)
    if not_read:
        out["not_read"] = not_read
    return out


# LFD5: the change-by-chat tool, registered only with KRUSGRAPH_CHANGES=1 (off by default; tool_listing.changes_on). Read-only:
# it plans, validates the change by the contract's rules (changes.py) and drafts the items before and after
# (change_diff.py); it never writes to Fabric. The confirm it returns is what apply_change takes back (round LFD6).
def _change_counter(workspace: str, source: str, schema: str, ctx):
    """LFD6: round LFD4's counter as the diff's numbers layer (change_numbers.count over every change of the list, before
    and after), on the source's SQL endpoint, opened on first use as validate_plan opens it. (counter, close)."""
    from . import change_apply as _ca
    conn: dict = {}

    def counter(*, before, after):
        if "run" not in conn:
            conn["run"] = _connected(workspace, source, schema, ctx)[1]
        return _ca.numbers(conn["run"])(before=before, after=after)
    return counter, lambda: getattr(conn.get("run"), "close", lambda: None)()


def _change_proposal(workspace: str, source: str, change, schema: str, applied, confirmed, ctx) -> tuple[dict, object, dict, dict]:
    """(propose's answer, the plan, the source's info, the two sides {before, after} the diff was made of)."""
    from . import change_diff as _change_diff
    p, info = _source_inputs(workspace, source, schema, None, confirmed, ctx)
    on_silver, lay = _model_on_silver(info, "", "", ctx)                 # LFD9b: the layer the model is built on
    if on_silver:
        info = {**info, "silver_schema": lay["silver"], "model_reads": "silver"}
    counter, close = _change_counter(workspace, source, schema, ctx)
    sides: dict = {}

    def counted(*, before, after):                                     # the sides as the diff saw them, then the counts
        sides.update(before=before, after=after)
        return counter(before=before, after=after)
    try:
        out = _change_diff.propose(change, p, info, applied, confirmed=confirmed, numbers=counted,
                                   replan=lambda links: _source_inputs(workspace, source, schema, None, links, ctx)[0])
    finally:
        close()
    if sides and ((out.get("diff") or {}).get("numbers") or {}).get("reverts"):
        # LFD9: for a revert the numbers layer calls the counter with the two sides the other way round (LFD7), so the
        # sides seen there are put back: `after` is the list without the reverted change, as apply_change writes it.
        sides = {"before": sides["after"], "after": sides["before"]}
    return out, p, info, sides


def _propose_change(workspace: str, source: str, change, schema: str = "dbo", applied=None, confirmed=None, ctx=None) -> str:
    from . import change_apply as _ca
    out = _change_proposal(workspace, source, change, schema, applied, confirmed, ctx)[0]
    return _ca.answer(out, MAX_RESULT_CHARS)


if _tool_listing.changes_on():
    @mcp.tool(title="Propose a change and show its diff", annotations=RO)
    @safe
    def propose_change(workspace: _p.Workspace, source: _p.Source, change: _p.Change, schema: _p.Schema = "dbo",
                       applied: _p.AppliedChanges = None, confirmed: _p.Confirmed = None, ctx: Context = None) -> str:
        """Checks one change to a data product by rules. Returns a question, a denial, or the diff (plan, items with
        unified diffs, numbers) and a confirm value. Writes nothing. Errors: {error, kind, hint}."""
        return _propose_change(workspace, source, change, schema, applied, confirmed, ctx)


# LFD6: apply_change, with KRUSGRAPH_CHANGES=1 only. It proposes the change again and, on a yes (dry_run=false and the
# confirm of that proposal), updates in place the items the diff marks, in change_apply.ORDER, through Fabric's
# updateDefinition, as the creating tools update an item of the same name. Never a delete, never an item Krusgraph did
# not make, never an item whose definition in Fabric is not the diff's "now" (docs/CHANGES.md, "Applying a change").
def _change_items(p, info: dict, ginfo: dict | None, schema: str, applied: dict, names: dict, model_read: dict,
                  on_gold: bool) -> dict:
    """One side's definitions as create_pipeline and create_semantic_model build them (the pipeline's silver notebook has
    its drift cell, the model the calendar range read from the rows), with the change list passed to the drafts.
    {item: notebook text, pipeline build or model parts}; an item the source cannot have is None, with the reason."""
    from .infer import PlanInputError
    out: dict = {"not_drafted": {}}
    tok = MODEL_ON_GOLD.set({"silver_schema": "silver", "gold_schema": "gold"} if on_gold else None)
    try:
        build = _pipeline_build(p, info, schema, "silver", "gold", None, False, names["pipeline"], names["silver_notebook"],
                                names["gold_views"], gold_info=ginfo, changes=applied)
    except PlanInputError as e:
        build = None
        out["not_drafted"].update(dict.fromkeys(("silver_notebook", "check_notebook", "gold_views", "pipeline"), str(e)))
    finally:
        MODEL_ON_GOLD.reset(tok)
    if build is not None:
        out.update(silver_notebook=build["notebooks"][0]["content"], gold_views=build["notebooks"][1]["content"],
                   check_notebook=build["notebooks"][2]["content"], pipeline=build,
                   targets={t["table"]: list(t["target"]) for t in build["silver_spec"]["tables"]})
    try:
        out["semantic_model"] = _change_model(p, info, applied, names, model_read)
    except PlanInputError as e:
        out["not_drafted"]["semantic_model"] = str(e)
    return out


def _change_model(p, info: dict, applied: dict, names: dict, model_read: dict) -> dict:
    """The model's parts as create_semantic_model builds them, on the layer info["model_reads"] names (LFD9b: "silver"
    when the source has a Krusgraph pipeline, else the source tables)."""
    return _semantic_model.draft(p, info, names["semantic_model"], None, date_range=model_read["date_range"],
                                 whole_quantities=model_read["whole"], changes=applied,
                                 on_silver=info.get("model_reads") == "silver")["parts"]


def _change_definition(item: str, side: dict, ws: str, ids: dict | None = None):
    """The definition of `item` on one side, in the form verify_build compares (a notebook's text, a model's parts, a
    pipeline's content naming its notebooks by name, or by id with `ids`)."""
    from . import change_apply as _ca
    value = side.get(item)
    if value is None:
        return None
    if item == "pipeline":
        names = value["names"]
        return _pipeline_content(value, ids or {n: n for n in names}, ws)
    if item == "semantic_model":
        return _ca.definition_parts(value)
    return value


def _apply_change(workspace: str, source: str, change, schema: str = "dbo", applied=None, confirmed=None, confirm: str = "",
                  dry_run: bool = True, ctx=None) -> str:
    from . import change_apply as _ca, change_diff as _cd, notebook as _notebook, pipeline as _pipeline, pipeline_jobs as _jobs
    from . import workload_api as _w
    from .deploy import send, write_and_wait
    out, p, info, sides = _change_proposal(workspace, source, change, schema, applied, confirmed, ctx)
    if out.get("result") != "ok":                                   # a question, a denial or replan: nothing is written
        return _ca.fit({**out, "dry_run": dry_run, "writes": "Nothing was written: the change is not ready to apply."}, MAX_RESULT_CHARS)
    schema = p.schema.schema
    diff = out["diff"]
    items = {x["item"]: x for x in diff["items"]}
    names = {k: x["name"] for k, x in items.items()}
    run = _ca.run_needed(diff)
    todo = [k for k in _ca.ORDER if items[k]["status"] == _cd.UPDATE]
    answer = {**out, "dry_run": dry_run, "pipeline_run": run, "steps": _ca.steps(diff),
              "applied_next": [x["change"] for x in sides["after"]["applied"]["changes"]]}

    def refused(kind: str, reason: str, **more) -> str:
        return _ca.fit({**answer, "result": "not_applied", "kind": kind, "reason": reason, **more,
                        "writes": "Nothing was written: " + reason}, MAX_RESULT_CHARS)
    if not dry_run and str(confirm or "").strip() != out["confirm"]:
        return refused("confirm_mismatch" if str(confirm or "").strip() else "needs_confirmation",
                       ("confirm does not match this proposal (another list, plan or definition); the new diff and its confirm "
                        "are below." if str(confirm or "").strip() else "confirm is missing; show the diff, and on a yes send its confirm."),
                       hint="Show the diff below to the person; on their yes call apply_change again with this confirm.")
    if not todo and not run["needed"]:
        return _ca.fit({**answer, "result": "ok", "written": [], "writes": "Nothing to write: no item changes."}, MAX_RESULT_CHARS)
    headers = _headers(ctx)
    winfo, refusal = _write_info(info, "The pipeline's silver notebook", ctx)
    ginfo = None
    if not refusal:
        ginfo, refusal = _gold_info(winfo, "", ctx)
    if refusal:
        return refused("unsupported", str((json.loads(refusal) or {}).get("error") or "the build's lakehouse could not be told"))
    ws = _out_ws(info["workspace_id"])
    listing = _workspace_items(ws, headers)

    def find(item: str) -> dict | None:
        return next((i for i in listing if i.get("type") == _ca.TYPE[item]
                     and str(i.get("displayName") or "").lower() == names[item].lower()), None)

    def read(item: str, it: dict) -> dict:
        typ = _ca.TYPE[item]
        return _item_definition_parts(ws, _ca.ROUTE[typ], it["id"], headers, fmt="TMDL" if typ == "SemanticModel" else None)
    need = list(todo) + (["pipeline"] if run["needed"] and "pipeline" not in todo else [])
    found = {k: find(k) for k in dict.fromkeys(need + ["gold_views", "semantic_model"])}
    checks, problems, now = [], [], {}
    for k in need:
        it = found[k]
        row = {"item": k, "name": names[k]}
        if not it:
            problems.append(("not_built", f"no {_ca.TYPE[k]} named {names[k]} in the workspace; create it first (dry run first)"))
            checks.append({**row, "state": "not built"})
            continue
        if not _ca.ours(it.get("description")):
            problems.append(("not_ours", f"{names[k]} was not made by Krusgraph (its description has no Krusgraph plan marker); "
                                         "it is never written"))
            checks.append({**row, "id": it["id"], "state": "not made by Krusgraph"})
            continue
        checks.append({**row, "id": it["id"], "state": "made by Krusgraph",
                       "recorded": _ca.changes_of(_w.mark_of_description(it.get("description")))})
    if problems:
        return refused(problems[0][0], "; ".join(p_[1] for p_ in problems) + ".", checks=checks)
    model_read = (_model_reads(workspace, source, schema, p, None, ctx) if "semantic_model" in todo
                  else {"date_range": None, "whole": set(), "said": []})
    now = {k: read(k, found[k]) for k in todo}
    on_gold = False                                                    # the gold notebook as the build in Fabric has it
    if ({"gold_views", "check_notebook"} & set(todo)) and found.get("gold_views") and _ca.ours(found["gold_views"].get("description")):
        gold_now = now.get("gold_views") or read("gold_views", found["gold_views"])
        plain = _change_items(sides["before"]["plan"], winfo, ginfo, schema, sides["before"]["applied"], names, model_read, False)
        dims = _change_items(sides["before"]["plan"], winfo, ginfo, schema, sides["before"]["applied"], names, model_read, True)
        on_gold = (plain.get("gold_views") is not None and dims.get("gold_views") is not None
                   and bool(_ca.differences("gold_views", plain["gold_views"], gold_now))
                   and not _ca.differences("gold_views", dims["gold_views"], gold_now))
    before = _change_items(sides["before"]["plan"], winfo, ginfo, schema, sides["before"]["applied"], names, model_read, on_gold)
    after = _change_items(sides["after"]["plan"], winfo, ginfo, schema, sides["after"]["applied"], names, model_read, on_gold)
    nb_names = {str(i.get("id")): i.get("displayName") for i in listing if i.get("type") == "Notebook"}
    if "semantic_model" in todo and before.get("semantic_model") is not None and after.get("semantic_model") is not None \
            and _ca.differences("semantic_model", _change_definition("semantic_model", before, ws), now["semantic_model"], nb_names):
        # LFD9b: "now" on the layer the model in Fabric was built on. The diff drafts it on the pipeline's silver tables
        # when the source has a Krusgraph pipeline, and on the source tables otherwise; a model built before its pipeline
        # (or over one since renamed) reads the other layer, and is compared and written on that layer.
        from .infer import PlanInputError
        other = ({k: v for k, v in winfo.items() if k != "model_reads"} if winfo.get("model_reads") == "silver"
                 else {**winfo, "silver_schema": winfo.get("silver_schema") or "silver", "model_reads": "silver"})
        try:
            alt = {side: _change_model(sides[side]["plan"], other, sides[side]["applied"], names, model_read) for side in ("before", "after")}
        except PlanInputError:
            alt = None
        if alt and not _ca.differences("semantic_model", _ca.definition_parts(alt["before"]), now["semantic_model"], nb_names):
            before, after = {**before, "semantic_model": alt["before"]}, {**after, "semantic_model": alt["after"]}
    plan_steps = []
    for k in todo:
        b, a = _change_definition(k, before, ws), _change_definition(k, after, ws)
        row = next(c for c in checks if c["item"] == k)
        if b is None or a is None:
            problems.append(("not_drafted", f"{names[k]}: {after['not_drafted'].get(k) or before['not_drafted'].get(k, 'not drafted')}"))
            continue
        if b == a:                                                     # the diff's change is in the README only
            row["now"] = "unchanged here: the change is in the model's README, which is not a part of the item"
            continue
        if not _ca.differences(k, a, now[k], nb_names):
            row["now"] = "already as the change makes it: left as it is"
            continue
        off = _ca.differences(k, b, now[k], nb_names)
        if off:
            row["now"] = "differs from the diff's now"
            row["differences"] = off[:5]
            problems.append(("items_differ", f"{names[k]} in Fabric is not what the diff calls now ({len(off)} difference(s), "
                                             "the first in checks); it was changed since it was built, or built with other "
                                             "arguments"))
            continue
        row["now"] = "as the diff's now"
        plan_steps.append(k)
    if problems:
        return refused(problems[0][0], "; ".join(p_[1] for p_ in problems) + ".", checks=checks)
    answer["checks"] = checks
    writes = [s for s in answer["steps"] if s["action"] != "update definition" or s["item"] in plan_steps]
    if not run["needed"]:
        writes = [s for s in writes if not (s["action"] == "refresh once" and "semantic_model" not in plan_steps)]
    answer["steps"] = [{**s, "step": i} for i, s in enumerate(writes, 1)]
    if dry_run:
        said = "; ".join(f"{s['step']}. {s['action']} {s['name']}" for s in answer["steps"]) or "nothing"
        return _ca.fit({**answer, "result": "ok", "written": [],
                        "writes": f"Nothing was written: a dry run. With dry_run=false and this confirm, apply_change does: {said}. "
                                  "Nothing is deleted."}, MAX_RESULT_CHARS)
    # ---- the writes, in order; a step that fails stops the ones after it
    mark = _ca.new_mark(_pipeline.plan_mark_of(sides["after"]["plan"]), schema, len(sides["after"]["plan"].relationships),
                        [x["id"] for x in sides["after"]["applied"]["changes"]])
    ids = {str(i.get("displayName")): i.get("id") for i in listing if i.get("type") == "Notebook"}
    written, results, run_result = [], {}, None
    for s in answer["steps"]:
        k = s["item"]
        it = found.get(k)
        if s["action"] == "update definition":
            typ = _ca.TYPE[k]
            if k in _ca.NOTEBOOKS:
                env = _notebook.envelope(names[k], after[k])
            elif k == "pipeline":
                env = _notebook.pipeline_envelope(names[k], _change_definition(k, after, ws, ids))
            else:
                env = _semantic_model.envelope(after[k], names[k])
            r = write_and_wait(f"{FABRIC}/v1/workspaces/{ws}/{_ca.ROUTE[typ]}/{it['id']}/updateDefinition", {"definition": env["definition"]},
                               headers, mode="updated", item_id=it["id"], item_type=typ, max_wait_seconds=60)
            results[names[k]] = {x: v for x, v in r.items() if x != "body"}
            if r.get("status") != "Succeeded":
                s["status"] = "failed"
                break
            written.append(names[k])
            s["status"] = "written"
            s["marked"] = bool(_w.mark_items(ws, headers, [{"id": it["id"], "type": typ}], mark))
        elif s["action"] == "run once":
            def http(method, url, **kw):
                return send(method, url, headers, write=method != "get", timeout=30, **kw)
            token = auth.fabric(ctx)
            got = _jobs.apply(http, ws, it["id"], names["pipeline"], True, None, wait_seconds=_ca.RUN_WAIT_SECONDS,
                              sleep=lambda x: _ca.pause(x), scopes=_jobs.token_scopes(token), **_execute_admin())
            run_result = got.get("run") or {}
            s["status"] = run_result.get("status", "not started")
            s["said"] = run_result.get("note") or run_result.get("why") or ""
        else:                                                          # the refresh, after the model or after the run
            model = found.get("semantic_model")
            if run["needed"] and (run_result or {}).get("status") != "Succeeded":
                s["status"] = "not run"
                s["said"] = "the pipeline run has not succeeded yet: refresh the model after it ends"
            elif not model or not _ca.ours(model.get("description")):
                s["status"] = "not run"
                s["said"] = f"no semantic model {names['semantic_model']} made by Krusgraph to refresh"
            else:
                got = _refresh_once(ws, model["id"], ctx)
                s["status"] = got.get("status")
                s["said"] = got.get("reason", "")
    # ---- verify_build's rules on what was written, then the numbers after a run
    lines = []
    for k in [k for k in plan_steps if names[k] in written]:
        try:
            diffs = _ca.differences(k, _change_definition(k, after, ws), read(k, found[k]), nb_names)
            lines.append({"item": k, "name": names[k], "state": _ca.DIFFERS if diffs else _ca.VERIFIED, **({"differences": diffs[:5]} if diffs else {})})
        except Exception as e:                                          # noqa: BLE001 - not read: not checked, with the reason
            lines.append({"item": k, "name": names[k], "state": _ca.NOT_CHECKED, "said": f"read back failed ({type(e).__name__})"})
    unwritten = [names[k] for k in plan_steps if names[k] not in written]
    states = {x["state"] for x in lines} | ({_ca.NOT_CHECKED} if unwritten else set())
    definition = {"state": _ca.DIFFERS if _ca.DIFFERS in states else _ca.NOT_CHECKED if _ca.NOT_CHECKED in states or not lines else _ca.VERIFIED,
                  "items": lines, **({"not_written": unwritten} if unwritten else {}),
                  "said": "each written definition read back from Fabric and compared with what was written (verify_build's comparisons)"}
    if not run["needed"]:
        numbers = {"state": _ca.NOT_CHECKED, "said": "no run was needed: no rows change. The numbers layer above counts the change on "
                                                     "the source; verify_build counts the model's figures after the refresh."}
    elif (run_result or {}).get("status") != "Succeeded":
        numbers = {"state": _ca.NOT_CHECKED, "said": _plain_states.text("the numbers are verified after a run that succeeded", _plain_states.NUMBERS_AFTER_RUN) + "; the run is "
                                                     + str((run_result or {}).get("status") or "not started").lower()
                                                     + ". apply_change again with the same list, or verify_build, checks it later."}
    else:
        conn = _connected(workspace, source, schema, ctx)[1]
        try:
            numbers = _ca.numbers_after_run(diff["numbers"].get("counted"), after.get("targets") or {}, conn,
                                            reverts=diff["numbers"].get("reverts"))
        finally:
            getattr(conn, "close", lambda: None)()
    answer.update(result="ok", written=written, results=results,
                  verify={"label": _verify.LABEL, "definition": definition, "numbers_after_run": numbers})
    if run_result is not None:
        answer["run"] = run_result
    answer["writes"] = (("Written, in this order: " + ", ".join(written) + ". " if written else "No definition was written. ")
                        + "Nothing was deleted; only items Krusgraph made were written."
                        + (" A step failed, and the ones after it were not done." if any(s.get("status") == "failed" for s in answer["steps"]) else ""))
    return _ca.fit(answer, MAX_RESULT_CHARS)


if _tool_listing.changes_on():
    @mcp.tool(title="Apply a proposed change through Update (dry run by default)", annotations=WRITE)
    @safe
    def apply_change(workspace: _p.Workspace, source: _p.Source, change: _p.Change, schema: _p.Schema = "dbo",
                     applied: _p.AppliedChanges = None, confirmed: _p.Confirmed = None, confirm: _p.ChangeConfirm = "",
                     dry_run: _p.DryRun = True, ctx: Context = None) -> str:
        """Applies a change propose_change showed. Proposes it again; with dry_run=false and its confirm, updates in place
        only the items its diff marks: notebooks, a pipeline run when rows change, the semantic model, a refresh. Then
        verifies by rules. Never deletes; writes only items Krusgraph made. Returns each step's outcome. Errors: {error, kind, hint}."""
        return _apply_change(workspace, source, change, schema, applied, confirmed, confirm, dry_run, ctx)


DRIFT_SECONDS = 40         # n218: below the client's own tool timeout, so the answer arrives instead of a silent cancel


def _before(deadline: float | None, read):
    """`read` that refuses to start once `deadline` (time.monotonic) has passed; None: no limit."""
    if deadline is None:
        return read

    def run(*a, **k):
        import time as _time
        if _time.monotonic() > deadline:
            raise TimeLimit(f"time limit of {DRIFT_SECONDS} s reached before this item was read")
        return read(*a, **k)
    return run


# ------------------------------------------------------------------ creating tools ---------
# Same pattern as create_backend: create or update in place under a name, never delete, dry_run first.

# Write tools can replace an existing definition (a model, a view, an agent) in place, so Claude asks before each call.


# Fabric's own errorCode decides what a 401/403 from a create call means. Codes from Microsoft's Fabric REST
# documentation: InsufficientScopes (the token lacks a delegated scope; learn.microsoft.com/rest/api/fabric/articles/scopes),
# InsufficientPrivileges (the account's workspace role is too low; the error responses of the item APIs in
# learn.microsoft.com/rest/api/fabric/core/items), WorkspaceNotOnCapacity / CapacityNotActive (capacity, as errors.py
# already reads them). A feature turned off in the tenant's settings (an item type in preview, such as the ontology):
# FeatureNotAvailable, the code Fabric answered create_ontology with on 28 October 2026; other codes for it are
# recognised by their words. Anything else is reported as unknown, with the code.
_SCOPE_CODES = {"InsufficientScopes"}
_FEATURE_CODES = {"FeatureNotAvailable"}
_ROLE_CODES = {"InsufficientPrivileges"}
_FEATURE_WORDS = re.compile(r"(?i)tenant|feature|not enabled|disabled|turned off|preview|admin(?:istrator)? setting")
_CAPACITY_WORDS = re.compile(r"(?i)capacity")


def _consent(result: dict, scope: str, where: str) -> dict | None:
    """A 401/403 from a create call, told apart by Fabric's errorCode and message: a scope missing from the token
    (kind consent, the only case that says consent), a workspace role (no_access), a feature off in the tenant or no
    capacity (feature_disabled / capacity), an expired sign-in (sign_in), or a code this server does not know
    (fabric_refused, with the code). Fabric's own errorCode and message are always in the answer."""
    http = result.get("http")
    if http not in (401, 403):
        return None
    code, msg = _fabric_body(str(result.get("body", "")))
    said = {"fabric_error_code": code or None, "fabric_message": msg or None}
    quoted = f" Fabric said: {code or '(no errorCode)'}{(': ' + msg) if msg else ''}."
    if code in _SCOPE_CODES:
        return {**said, "error": f"Fabric refused {where} (HTTP {http}, {code}): the token does not carry the delegated permission this needs.",
                "kind": "consent", "scope": scope,
                "hint": f"The Entra app needs the delegated permission {scope} and an administrator's consent, then sign in again. "
                        "docs/SCOPES.md in the repository lists the exact az commands."}
    if code in _ROLE_CODES:
        return {**said, "error": f"Fabric refused {where} (HTTP {http}, {code}): the signed-in account's role in the workspace is not enough.",
                "kind": "no_access",
                "hint": "Ask a workspace admin for Contributor (or Member/Admin) on the workspace, then try again. The token's permissions are not the problem."}
    if code in ("WorkspaceNotOnCapacity", "CapacityNotActive") or _CAPACITY_WORDS.search(f"{code} {msg}"):
        cap = capacity_answer(code, msg, where)                  # AUTO2: which case, the fixes and who does each
        return {**said, **cap, "error": f"Fabric refused {where} (HTTP {http}). {cap['error']}"}
    if code in _FEATURE_CODES or _FEATURE_WORDS.search(f"{code} {msg}"):
        return {**said, "error": f"Fabric refused {where} (HTTP {http}): the feature looks turned off in the tenant's settings.{quoted}",
                "kind": "feature_disabled",
                "hint": "A Fabric administrator enables the item type in the admin portal's tenant settings (items in preview are "
                        "often off by default), for the whole organisation or a security group the user is in. The token's permissions are not the problem."}
    if http == 401 and code in ("", "Unauthorized", "TokenExpired"):
        return {**said, **classify_http(401, str(result.get("body", "")), where)}
    return {**said, "error": f"Fabric refused {where} (HTTP {http}) with an error code this server does not know: {code or '(none)'}.{quoted}",
            "kind": "fabric_refused",
            "hint": "The cause is unknown here: it may be a missing permission in the token, the workspace role, or a tenant setting. "
                    f"Check that the token has {scope}, that the account is Contributor on the workspace, and the tenant settings for this item type."}


# ------------------------------------------------------------------ n227: a Create that answers in time ----------------
# Founder, 12 November 2026, in claude.ai: a long create ended as "Request timed out" in the host, and a second click
# updated what the first had made. The four creating tools a card can run now answer before the host stops waiting:
# the write is sent, the wait for Fabric's long-running operation ends CREATE_ANSWER_SECONDS after the call began
# (deploy.answer_by), and the answer then says `started` with the operation's id. `check` on the same tool reads how
# it went (the operation's state, and whether an item of that name and kind is in the workspace) and creates nothing.
# A second create of the same definition while the first one's outcome is unknown is not sent (_RECENT).
CREATE_ANSWER_SECONDS = 40      # like DRIFT_SECONDS: below the client's own tool timeout
CARD_ITEM_TYPES = {"create_backend": "GraphQLApi", "create_semantic_model": "SemanticModel",
                   "create_ontology": "Ontology", "create_report": "Report"}
_RECENT: dict[tuple, dict] = {}                 # (tool, workspace id, name) -> {hash, at, operation}; this process only
RECENT_SECONDS = 600


def _body_hash(body) -> str:
    import hashlib
    return hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def _started(tool: str, name: str, operation: str | None, note: str | None = None) -> dict:
    """What a create answers while Fabric is still working: the stable kind `timeout` as before, plus `started` and
    how to look again without creating."""
    check = operation or "name"
    return {"error": f"Fabric is still working on {name!r}; the operation did not finish before this answer.", "kind": "timeout",
            "started": {"name": name, "operation": operation, "check": check, **({"note": note} if note else {})},
            "hint": f"Do not run the create again: it was sent once and Fabric is working on it. To see how it went, call "
                    f"{tool} with the same arguments and check={check!r}; that only reads."}


def _still_running(tool: str, workspace_id: str, name: str, body) -> dict | None:
    """The `started` answer of an earlier create of exactly this definition whose outcome is not known yet, or None."""
    seen = _RECENT.get((tool, workspace_id, name.lower()))
    if not seen or time.monotonic() - seen["at"] > RECENT_SECONDS or seen["hash"] != _body_hash(body):
        _tool_result.create_step(_tool_result.SENDING)       # MCPERR1: the definition goes to Fabric next
        return None
    out = _started(tool, name, seen.get("operation"))
    out["not_sent_again"] = "The same definition was sent a moment ago and Fabric has not answered yet, so nothing was sent again."
    return out


def _remember(tool: str, workspace_id: str, name: str, body, result: dict) -> None:
    _tool_result.create_step(_tool_result.ANSWERED)          # MCPERR1: Fabric answered the create
    key = (tool, workspace_id, name.lower())
    if result.get("status") == "Timeout":
        _RECENT[key] = {"hash": _body_hash(body), "at": time.monotonic(), "operation": result.get("operation")}
    else:
        _RECENT.pop(key, None)
    for k in [k for k, v in _RECENT.items() if time.monotonic() - v["at"] > RECENT_SECONDS]:
        _RECENT.pop(k, None)


def _create_status(tool: str, workspace: str, name: str, check: str, ctx) -> str:
    """`check` on a creating tool: how a create that answered `started` went. Reads only: the operation's state when
    `check` is its id, and whether an item of that name and kind is in the workspace."""
    headers = _headers(ctx)
    workspace_id = _out_ws(_workspace_id(workspace, headers))
    op = check.strip() if _GUID.match(check.strip()) else None
    state, problem = None, None
    if op:
        try:
            r = requests.get(f"{FABRIC}/v1/operations/{op}", headers=headers, timeout=30)
            body = r.json() if r.status_code < 400 else {}
            state = body.get("status") if isinstance(body, dict) else None
            problem = body.get("error") if isinstance(body, dict) and isinstance(body.get("error"), dict) else None
        except (requests.RequestException, ValueError):
            state = None
    item = find_item_by_name(workspace_id, name, headers, (CARD_ITEM_TYPES[tool],))
    out: dict = {"checked": True, "name": name, "operation": {"id": op, "status": state} if op else None}
    if item and state != "Failed":
        out["result"] = {"status": "Succeeded", "id": item["id"], "mode": "created"}
        _RECENT.pop((tool, workspace_id, name.lower()), None)
        return json.dumps(out, indent=2)
    if state == "Failed":
        code, msg = (problem or {}).get("errorCode"), (problem or {}).get("message")
        out.update({"error": f"Fabric could not create {name!r}" + (f": {msg}" if msg else "") + (f" ({code})" if code else "") + ".",
                    "kind": "fabric_error",
                    "hint": "Nothing of that name was created by this operation. Run the dry run again and read what it says before creating."})
        _RECENT.pop((tool, workspace_id, name.lower()), None)
        return json.dumps(out, indent=2)
    out.update(_started(tool, name, op))
    if state in ("Running", "NotStarted"):
        out["error"] = f"Fabric is still working on {name!r} (the operation is {state})."
    else:
        out["error"] = (f"No item named {name!r} is in the workspace yet. Fabric may still be working on it, or the create did "
                        "not reach Fabric.")
        out["hint"] = (f"Check again in a moment (check={out['started']['check']!r}; it only reads). If the item stays missing, "
                       "run the dry run again; nothing was created twice.")
    return json.dumps(out, indent=2)


def _finish_create(out: dict, result: dict, scope: str, where: str, tool: str | None = None, name: str | None = None) -> str:
    _tool_result.create_step(_tool_result.ANSWERED)          # FOLLOW1: a no-op unless KRUSGRAPH_PROGRESS and a token
    out["result"] = {k: v for k, v in result.items() if k != "body"}
    if result.get("status") != "Succeeded":
        consent = _consent(result, scope, where)
        if consent:
            out.update(consent)
        elif result.get("http"):
            out.update(classify_http(int(result["http"]), result.get("body", ""), where))
        elif result.get("status") == "Timeout" and tool in CARD_ITEM_TYPES and name:     # n227: started, with a way to look again
            out.update(_started(tool, name, result.get("operation"), result.get("note")))
        elif result.get("status") == "Timeout":
            out.update({"error": f"Fabric is still working on {where}; the operation did not finish in time.", "kind": "timeout",
                        "hint": "Check the item in the Fabric portal in a minute; running the tool again updates it in place."})
        else:
            err = result.get("error") if isinstance(result.get("error"), dict) else {}
            out.update(classify_http(400, json.dumps(err) if err else "", where))
    return json.dumps(out, indent=2, default=str)


def _live_model(workspace_id: str, name: str, headers: dict) -> dict:
    """SD1: the semantic model of this name in the workspace, read once for both `replaces` (n87) and `diff`:
    {item: the listed item or None, parts: its TMDL definition or None, listed: False when the items could not be
    listed, error: the exception getDefinition raised}. getDefinition needs the permission verify_build's read needs."""
    try:
        item = find_item_by_name(workspace_id, name, headers, ("SemanticModel",))
    except Exception as e:                                                 # noqa: BLE001 - the dry run still answers
        return {"item": None, "parts": None, "listed": False, "error": e}
    if not item:
        return {"item": None, "parts": None, "listed": True, "error": None}
    try:
        return {"item": item, "parts": _item_definition_parts(workspace_id, "semanticModels", item["id"], headers, fmt="TMDL"),
                "listed": True, "error": None}
    except Exception as e:                                                 # noqa: BLE001
        return {"item": item, "parts": None, "listed": True, "error": e}


def _model_replacement(workspace_id: str, name: str, parts: dict[str, str], headers: dict, live: dict | None = None) -> dict | None:
    """n87: a semantic model of this name exists: an update replaces its whole definition. What it has that the new
    definition lacks (tables, relationships, measures), read with getDefinition; if it cannot be read, that is said.
    `live`: _live_model's answer when the caller has read it already (SD1: one read for this and the diff)."""
    from . import model_compare as _mc
    live = live if live is not None else _live_model(workspace_id, name, headers)
    item = live["item"]
    if not item:
        return None
    said = (f"A semantic model named {name!r} exists in the workspace; with dry_run=false its whole definition is replaced "
            "(updateDefinition), so what it has and this definition lacks disappears from it")
    if live["parts"] is None:
        status = getattr(getattr(live["error"], "response", None), "status_code", None)
        return {"existing": True, "id": item["id"], "said": said + ". Its definition could not be read"
                + (f" (HTTP {status}" + ("; reading it needs " + MODEL_READ_SCOPE + ")" if status in (401, 403) else ")") if status else "")
                + ", so what would disappear is not listed; compare_semantic_model with tmdl shows the model's contents."}
    old = _mc.from_tmdl(live["parts"])
    new = _mc.from_tmdl(parts)

    def rel(r):
        return f"{r['from_table']}.{r['from_column']} -> {r['to_table']}.{r['to_column']}"
    new_rels = {rel(r) for r in new["relationships"]}
    new_measures = {f"{t}[{m}]" for t, tt in new["tables"].items() for m in (tt.get("measures") or {})}
    gone_tables = sorted(t for t in old["tables"] if t not in new["tables"])
    gone_rels = sorted(rel(r) for r in old["relationships"] if rel(r) not in new_rels)
    gone_measures = sorted(f"{t}[{m}]" for t, tt in old["tables"].items() for m in (tt.get("measures") or {})
                           if f"{t}[{m}]" not in new_measures)
    if gone_tables or gone_rels or gone_measures:
        said += (f": {len(gone_tables)} table(s), {len(gone_rels)} relationship(s) and {len(gone_measures)} measure(s) listed below. "
                 "Use another name to keep it, or pass the tables it has")
    else:
        said += "; nothing it has is missing from this definition"
    return {"existing": True, "id": item["id"], "said": said + ".", "tables_gone": gone_tables, "relationships_gone": gone_rels,
            "measures_gone": gone_measures}


def _model_diff(live: dict, name: str, parts: dict[str, str], combined: list[dict] | None = None) -> dict:
    """SD1: the fields the dry run adds: `diff` (verify_build.semantic_model_diff of the live model against this
    definition, or None), `diff_state` (new_item, compared, not_compared), `diff_summary` (one line) and, when compared,
    `changes_nothing`. A model that could not be read or listed is "not compared", with the reason; never a guess."""
    if live["parts"] is not None:
        d = _verify.semantic_model_diff(live["parts"], parts, combined, model_name=name)
        return {"diff_state": "compared", "diff_summary": d["summary"], "changes_nothing": d["changes_nothing"], "diff": d}
    if live["item"] is None and live["listed"]:
        return {"diff_state": "new_item", "diff": None,
                "diff_summary": f"New item: no semantic model named {name!r} is in the workspace, so there is nothing to compare."}
    e = live["error"]
    status = getattr(getattr(e, "response", None), "status_code", None)
    if not live["listed"]:
        why = f"the workspace's items could not be listed ({_verify._why(e)}), so whether {name!r} exists is not known"
    elif status in (401, 403):
        why = f"reading its definition (getDefinition) was refused (HTTP {status}): it needs {MODEL_READ_SCOPE}, the permission verify_build's read needs"
    else:
        why = f"its definition could not be read ({_verify._why(e)})"
    return {"diff_state": "not_compared", "diff": None, "diff_summary": f"Not compared: {why}.",
            **({"diff_scope": MODEL_READ_SCOPE} if status in (401, 403) else {})}


def _model_reads(workspace, source, schema, p, tables, ctx) -> dict:
    """n151: two read-only counts for create_semantic_model: the first and last value of the date columns the calendar
    relates to (its range), and whether a quantity column of a decimal type holds whole numbers only (its sum is then
    formatted "#,0"). When the endpoint cannot be read the calendar keeps its placeholder range and the format stays."""
    dates, qty = _semantic_model.related_date_columns(p, tables), _semantic_model.quantity_columns(p, tables)
    out = {"date_range": None, "whole": set(), "said": []}
    if not dates and not qty:
        return out
    try:
        _s, execute = _connected(workspace, source, schema, ctx)
        schema = _s.schema                                   # n175: the name the metadata returns
    except Exception as e:                                            # noqa: BLE001  the model is still drafted, with the placeholder
        out["said"].append(f"Not read ({type(e).__name__}): the calendar keeps its placeholder range and quantities keep two decimals.")
        return out
    try:
        firsts, lasts = [], []
        for t, c in dates:
            row = (execute(_semantic_model.range_sql(p.schema.schema, t, c)) or [{}])[0]
            if row.get("first_date") and row.get("last_date"):
                firsts.append(str(row["first_date"])[:10]); lasts.append(str(row["last_date"])[:10])
        if firsts:
            out["date_range"] = (min(firsts), max(lasts))
            cols = ", ".join(f"{t}.{c}" for t, c in dates)
            if _switches.no_row_values():                               # review L4: the first and last date are row values
                out["said"].append(f"Dates: the first and last value of {cols} were read (left out here: no-row-values mode); "
                                   "the calendar spans those whole years.")
            else:
                out["said"].append(f"Dates: {min(firsts)} to {max(lasts)} in {cols}; the calendar spans those whole years.")
        for t, c in qty:
            rows = execute(_semantic_model.whole_sql(p.schema.schema, t, c))
            if not rows:
                continue
            n = int(rows[0].get("fractions") or 0)
            if n == 0:
                out["whole"].add((t, c))
            out["said"].append(f"{t}.{c}: " + ("whole numbers only, so its sum is formatted as a whole number." if n == 0
                                                else f"{n} rows with a fraction, so its sum keeps two decimals."))
    except Exception as e:                                            # noqa: BLE001
        out["said"].append(f"Stopped reading ({type(e).__name__}); what was read before is used.")
    finally:
        getattr(execute, "close", lambda: None)()
    return out


def _dl_views(workspace, source, schema, source_info: dict, info: dict, ctx, execute=None):
    """DLK1: the views of the SQL analytics endpoint the model reads, as (schema, name) pairs, and None with the reason
    when they were not read. One read-only statement (INFORMATION_SCHEMA.TABLES); only on the source's own endpoint, so a
    model that reads another item (silver or gold in another lakehouse) is said as not read."""
    if str(info.get("item_id") or "").lower() != str(source_info.get("item_id") or "").lower() or info.get("reads_at"):
        return None, f"the model reads {info.get('reads_at') or info.get('item_name')}, not the source whose endpoint Krusgraph reads"
    own = execute is None
    try:
        if own:
            execute = _connected(workspace, source, schema, ctx)[1]
        return _direct_lake.views_from(execute(_direct_lake.VIEWS_SQL)), None
    except Exception as e:                                            # noqa: BLE001 - not read is said, never a gate
        return None, f"the endpoint's views could not be listed ({type(e).__name__})"
    finally:
        if own and execute is not None:
            getattr(execute, "close", lambda: None)()


def _dl_verify_line(ln: dict, actual: dict, p, info: dict, execute, workspace, source, schema, ctx) -> None:
    """DLK1: verify_build's semantic model line gets the `direct_lake` section, read from the definition in Fabric, and
    one sentence at the end of what it says. The line's state is not changed: the section says how the model runs, not
    whether it is as the dry run made it."""
    expr = str((actual or {}).get("definition/expressions.tmdl") or "")
    db = str(info.get("sql_db") or info.get("item_name") or "")
    if db and db.lower() in expr.lower():
        views, why = _dl_views(workspace, source, schema, info, info, ctx, execute=execute)
    else:
        views, why = None, "the model's expression does not name the source's SQL analytics endpoint, whose views Krusgraph reads"
    sc = ln.get("state_check") or {}
    framed = sc.get("said") if sc.get("check") == "refreshed" and sc.get("state") == _verify.DIFFERS else None
    dl = _direct_lake.check(actual, views=views, rows=_direct_lake.rows_of(p), views_not_read=why, not_framed=framed, stage="verify")
    ln["direct_lake"] = dl
    ln["said"] = ln["said"] + f" Direct Lake: {dl['verdict']}; {dl['behavior']['said']}"


# n229: one refresh of a semantic model from the MCP tools (the Model editor has had it since n180, workload_api.
# refresh_new_model, whose REST notes apply here: Datasets - Refresh Dataset In Group, 202 Accepted, Dataset.ReadWrite.All;
# Get Refresh History In Group). The founder's shop_model_3 of 12 November 2026 showed "Data refreshed: Invalid Date" and
# warning triangles: nobody had refreshed it. The tool waits a short while only, so the host's timeout is never met.
REFRESH_SCOPE = "Dataset.ReadWrite.All"
REFRESH_POLLS, REFRESH_PAUSE = 4, 5


def _refresh_once(workspace_id: str, model_id: str, ctx) -> dict:
    """{status: refreshed | refreshing | failed | not_run, ...}: one refresh asked for and waited for briefly."""
    from .deploy import send
    portal = "Refresh it once in Fabric instead: open the semantic model and choose Refresh now."
    try:
        headers = {"Authorization": f"Bearer {auth.powerbi(ctx)}", "Content-Type": "application/json"}
    except Exception as e:                                                # noqa: BLE001 - no token: said, never guessed
        return {"status": "not_run", "reason": f"no Power BI sign-in for the refresh ({type(e).__name__})", "scope": REFRESH_SCOPE, "hint": portal}
    base = f"{POWERBI}/groups/{workspace_id}/datasets/{model_id}/refreshes"
    try:
        r = send("post", base, headers, write=True, json={"notifyOption": "NoNotification"}, timeout=30)
        status = getattr(r, "status_code", 0)
        if status in (401, 403):
            return {"status": "not_run", "reason": f"Power BI refused the refresh (HTTP {status}); it needs {REFRESH_SCOPE}.",
                    "scope": REFRESH_SCOPE, "hint": portal}
        if status >= 400:
            return {"status": "failed", "reason": f"Power BI answered HTTP {status} to the refresh request", "hint": portal}
        request_id = (getattr(r, "headers", {}) or {}).get("x-ms-request-id")
        for _ in range(REFRESH_POLLS):
            if REFRESH_PAUSE:
                time.sleep(REFRESH_PAUSE)
            h = send("get", base + "?$top=1", headers, write=False, timeout=30)
            if getattr(h, "status_code", 0) >= 400:
                continue
            entry = next((e for e in (h.json() or {}).get("value") or [] if not request_id or e.get("requestId") == request_id), None)
            if not entry or entry.get("status") == "Unknown":
                continue
            if entry.get("status") == "Completed":
                return {"status": "refreshed"}
            return {"status": "failed", "reason": str(entry.get("serviceExceptionJson") or f"status {entry.get('status')}")[:400], "hint": portal}
        return {"status": "refreshing", "reason": "the refresh was accepted and is still running in Fabric; verify_build reads how it ended"}
    except Exception as e:                                                # noqa: BLE001 - the model stands
        return {"status": "failed", "reason": type(e).__name__, "hint": portal}


def _preview_answers(workspace, source, schema, p, info, name, tables, draft, ctx) -> dict:
    """VL3: what each measure the dry run proposes would return on the source rows now (preview_answers.py, strict
    mode). A model that reads the gold views is previewed with the measures of its draft on the source tables."""
    from . import preview_answers as _preview
    measures = draft["summary"].get("measures") or []
    if (draft["summary"].get("reads") or {}).get("layer") == "gold":
        measures = _semantic_model.draft(p, info, name, tables)["summary"].get("measures") or []
    try:
        _s, execute = _connected(workspace, source, schema, ctx)
    except Exception as e:                                                # noqa: BLE001 - the dry run stands without it
        return {"mode": _preview.MODE, "said": _preview.SAID, "answers": [],
                "not_previewed": [{"measure": "all", "why": f"the source could not be read ({type(e).__name__})"}]}
    try:
        return _preview.preview(p, measures, execute, validation=checked_validation(p))
    finally:
        getattr(execute, "close", lambda: None)()


def _marked(description: str, p, schema: str) -> str:
    """WB2 (#55): the description with Krusgraph's plan marker (workload_api.MARK), so the next steps after a pipeline
    of the same plan know this model is one of it. Unchanged when the mark cannot be computed."""
    try:
        from . import pipeline as _pipeline, workload_api as _w
        return _w.with_mark(description, {**_pipeline.plan_mark_of(p), "schema": schema, "links": len(p.relationships)})
    except Exception:                                                     # noqa: BLE001 - the description stands
        return description


def _model_layers(draft: dict, lay: dict) -> None:
    """WB2 (#54): a model that reads the silver layer says which schema and where that came from (summary.reads)."""
    reads = (draft.get("summary") or {}).get("reads")
    if isinstance(reads, dict) and reads.get("layer") == "silver":
        reads["schema_from"] = lay["from"]["silver"]
        if lay.get("note"):
            reads["note"] = lay["note"]


def _silver_there(workspace: str, source: str, summary: dict, ctx) -> bool | None:
    """n229: whether the silver tables a model would read exist (its dry run reads the silver layer when composite keys
    are carried, n226). None when the model reads the source tables, or when the source's schemas could not be listed."""
    reads = summary.get("reads") if isinstance(summary.get("reads"), dict) else None
    if not reads or reads.get("layer") != "silver" or not reads.get("schema") or "<table>" != str(reads.get("tables")):
        return None
    try:
        return any(str(x["schema"]).lower() == str(reads["schema"]).lower() for x in _source_schemas(workspace, source, ctx))
    except Exception:                                                     # noqa: BLE001 - not known is not a gate
        return None


@mcp.tool(title="Create or update a Power BI semantic model (dry run by default)", annotations=WRITE, confirm=True)   # FOLLOW1
@safe
@_lifecycle("semantic_model")
def create_semantic_model(workspace: _p.Workspace, source: _p.Source, name: _p.ModelName, schema: _p.Schema = "dbo", keys: _p.Keys = None,
                          confirmed: _p.Confirmed = None, tables: _p.TablesOnly = None, dry_run: _p.DryRun = True,
                          refresh: _p.RefreshOnce = False, check: _p.CreateCheck = "", silver_schema: _p.ReadSilverSchema = "",
                          pipeline: _p.LayerPipeline = "", target_lakehouse: _p.TargetLakehouse = "", roles: _p.ModelRoles = None,
                          preview: _p.PreviewAnswers = False, metrics: _p.ModelMetrics = None, ctx: Context = None) -> str:
    """Creates a Power BI semantic model item in Fabric with the plan's keys and relationships, from
    semantic_model_draft's TMDL (Direct Lake), or updates the item of that name in place. Requires workspace, source
    and name; SemanticModel.ReadWrite.All or Item.ReadWrite.All and Contributor on the workspace. Returns JSON with the parts and the REST call; with dry_run=false also the result,
    or kind consent. Changes Fabric only with dry_run=false: an update replaces the model's definition, so tables,
    relationships and measures added outside the plan leave it; no item is deleted. refresh=true refreshes the model
    once after a create, and only refreshes a model that exists. The dry run lists row-level security roles the names
    suggest (role_candidates); one is added only when passed in roles. Errors: {error, kind, hint}."""
    if (check or "").strip():                                # n227: how a started create went; reads only
        return _create_status("create_semantic_model", workspace, name, check, ctx)
    began = time.monotonic()
    asked = _metrics_asked(metrics)                            # OSSMIG2: None with KRUSGRAPH_MIGRATION_METRICS off
    combined = _combined_model(workspace, source, schema, name, dry_run, ctx)   # SM7: the match the person accepted
    if combined is not None:
        if asked:
            raise _p_error("metrics: this model combines two sources you matched, and a file's metrics are added to a model on one source; use another name.")
        return combined
    if asked:
        work, close = _metrics_work(asked, workspace, source, schema, keys, confirmed, ctx)
        try:
            return _create_model(workspace, source, name, schema, work.keys, work.confirmed, tables, dry_run, refresh, silver_schema, pipeline,
                                 target_lakehouse, roles, preview, ctx, began, work)
        finally:
            close()
    return _create_model(workspace, source, name, schema, keys, confirmed, tables, dry_run, refresh, silver_schema, pipeline, target_lakehouse, roles,
                         preview, ctx, began)


def _metrics_asked(given) -> dict | None:
    """OSSMIG2: create_semantic_model's `metrics`, read and checked before anything in Fabric is; None with the switch off."""
    from .migrate import create_metrics as _cm, metrics as _mx
    if not _mx.on():
        return None
    try:
        return _cm.check(given)
    except RecursionError:
        raise _p_error("metrics: a semantic file whose lists are nested too deeply") from None
    except ValueError as e:
        raise _p_error(str(e)) from None


def _metrics_work(asked: dict, workspace, source, schema, keys, confirmed, ctx):
    """OSSMIG2: the files' keys and links counted on the landed rows, over one connection of the signed-in user that
    stays open until the draft is made (read only): (create_metrics.Work, close)."""
    from .migrate import create_metrics as _cm
    if _multi_schema.is_multi(schema):
        raise _p_error("metrics: one schema at a time; a file's tables are looked for in the schema you name.")
    s, execute = _connected(workspace, source, schema, ctx)
    close = getattr(execute, "close", lambda: None)
    try:
        return _cm.Work(asked, s, execute, lambda k, c: _hosted_plan(s, k, c, execute), keys, confirmed), close
    except BaseException:
        close()
        raise


def _create_model(workspace, source, name, schema, keys, confirmed, tables, dry_run, refresh, silver_schema, pipeline, target_lakehouse, roles, preview,
                  ctx, began, work=None) -> str:
    """create_semantic_model after its first questions. work: OSSMIG2's measures from a semantic layer, or None."""
    p, info = _source_inputs(workspace, source, schema, keys, confirmed, ctx)
    _tool_result.create_step(_tool_result.PLAN_READ)         # MCPERR1: a no-op unless KRUSGRAPH_PROGRESS and a token
    schema = p.schema.schema                                   # n175: the name the metadata returns
    check_tables(p.schema, tables)
    source_info = info                                         # VL3: the preview counts on the source tables
    accepted = _security_roles.accepted_columns(p, roles)     # BL46: an unknown role is refused before anything is read
    og, no_gold = _gold_possible(MODEL_ON_GOLD.get(), info)     # LS1: no gold views on a lakehouse without schemas
    if accepted and og and not tables:
        raise _p_error("roles: this model reads the gold views, which a role is not drafted on yet; build the model "
                             "without roles, or on the source tables (no gold views in the build).")
    if work is not None and og and not tables:                 # OSSMIG2
        raise _p_error("metrics: this model reads the gold views, and a file's metrics are written on the source tables; pass the tables in `tables`.")
    read = _model_reads(workspace, source, schema, p, tables, ctx)          # n151: the calendar's range, whole-number quantities
    if (og and not tables) or (target_lakehouse or "").strip():
        on_silver = False
        lay = _layers(info, silver_schema, "", pipeline, ctx, need=_combines(p, tables), which=("silver",))   # WB2 (#54): the dry run's and Create's
    else:                                                        # LFD9b: over a Krusgraph pipeline, its silver tables
        on_silver, lay = _model_on_silver(info, silver_schema, pipeline, ctx, need=_combines(p, tables))
    info = {**info, "silver_schema": lay["silver"]}
    at, refusal = _read_at(info, target_lakehouse, lay["silver"], ctx)   # SM6 (G3): the silver tables where the build wrote them
    if refusal:
        return refusal
    info = at
    if og and not tables:                                        # DPM1: the build has gold views: the model reads them
        _, ginfo, gspec, refusal = _gold(workspace, source, schema, og.get("silver_schema") or "silver", og.get("gold_schema") or "gold",
                                         keys, confirmed, None, False, ctx, og.get("target_lakehouse", ""), og.get("gold_lakehouse", ""))
        if refusal:
            return refusal
        info = {**ginfo, "schema": gspec["gold_schema"]}
        predictions = _prediction_tables(ginfo, gspec["gold_schema"], ctx)         # AA1: only the ones that exist
        draft = _semantic_model.draft_on_gold(p, ginfo, gspec, name, checked_validation(p), date_range=read["date_range"],
                                              whole_quantities=read["whole"], predictions=predictions)
    else:
        def drafted(added=None):
            return _semantic_model.draft(p, info, name, tables, date_range=read["date_range"], whole_quantities=read["whole"],
                                         roles=accepted or None, on_silver=on_silver, **({} if added is None else {"added_measures": added}))
        draft = drafted() if work is None else work.draft(p, tables, drafted)      # OSSMIG2
    _model_layers(draft, lay)
    body = _semantic_model.envelope(draft["parts"], name, description=_marked(f"Created by Krusgraph from {source} ({schema})", p, schema))
    _tool_result.create_step(_tool_result.DEFINITION_BUILT)
    live = _live_model(_out_ws(info["workspace_id"]), name, _headers(ctx))      # SD1: read once, for replaces and diff
    replaces = _model_replacement(_out_ws(info["workspace_id"]), name, draft["parts"], _headers(ctx), live=live)   # n221: where it is built
    out = {"replaces": replaces} if replaces else {}
    if work is not None:                                           # OSSMIG2: every metric, and what the model has by the same name
        clashes, unknown = work.clashes(live)
        stop = None if dry_run or refresh and replaces else work.refusal(clashes, unknown, name)
        if stop:
            return json.dumps(stop, indent=2)
        out["metrics"] = work.answer(clashes, unknown)
    if no_gold:
        out["gold_left_out"] = no_gold
    if info.get("reads_at"):                                       # SM6: one line, where the model reads
        out["layers_to"] = f"model \u2192 {info['reads_at']} ({info['schema']})"
        try:
            there = any(str(x["schema"]).lower() == str(info["schema"]).lower() for x in _source_schemas(workspace, info["reads_at"], ctx))
        except Exception:                                          # noqa: BLE001 - not known is not a gate
            there = True
        if not there:
            out["first"] = (f"Run the pipeline once first: the model reads the silver tables in {info['reads_at']}, "
                            "which the pipeline writes.")
    if (draft["summary"].get("reads") or {}).get("layer") == "gold":   # DPM1
        out["layers_to"] = f"model \u2192 {info['item_name']} ({info['schema']})"
        out["first"] = (f"Run the gold views once first (the pipeline, or the gold notebook): the model reads the gold views in "
                        f"{info['item_name']} ({info['schema']}), which they create.")
    if og and not tables and gspec.get("shared_customer"):         # MLC2: the model relates the order tables to dim_customer
        out["shared_customer"] = _shared_said(gspec["shared_customer"], "model")
    if og and not tables and (draft["summary"].get("bridges") or gspec.get("document_links")):   # DL2: the bridges in the model
        b = draft["summary"].get("bridges") or {}
        out["document_links"] = {"bridges": list(b.get("tables", [])), "relationships": list(b.get("relationships", [])),
                                 "not_related": list(b.get("not_related", [])), "measures": [],
                                 "line": b.get("said") or gspec["document_links"]["model"]["line"]}
    out |= _left_out_proposed(p, draft["summary"])                 # MK2: "Left out (proposed)", the measures with them
    out |= {"summary": draft["summary"], "read_from_rows": read["said"], "dry_run": dry_run,
           "rest": {"method": "POST", "url": f"{FABRIC}/v1/workspaces/{_out_ws(info['workspace_id'])}/semanticModels",
                    "update": f"{FABRIC}/v1/workspaces/{_out_ws(info['workspace_id'])}/semanticModels/{{id}}/updateDefinition",
                    "delegated_scope": "SemanticModel.ReadWrite.All or Item.ReadWrite.All", "parts": [x["path"] for x in body["definition"]["parts"]]},
           "after_creation": ["Refresh the model once (framing) so its Direct Lake tables are processed; until then queries fall back or fail.",
                              "If the portal asks for credentials on the SQL analytics endpoint connection, set them under the model's settings (OAuth2 with your account).",
                              "Open the model in the portal or Power BI Desktop and check the relationships README.generated.md lists as inactive."],
           "note": "Unit-tested against Microsoft's sample definitions. " + _tool_status.answer_note("create_semantic_model")
                   + " Without the permission the create answers kind=consent naming it, see docs/SCOPES.md."}
    if _ai_reach.on():                                             # COPREAD1: in the dry run and the result, off by default
        out["ai_reach"] = _ai_reach.part(p, draft["parts"], name, _out_ws(info["workspace_id"]), str((replaces or {}).get("id") or ""))
        out["after_creation"].append(_ai_reach.line(out["ai_reach"]))
    if (draft["summary"].get("reads") or {}).get("layer") != "gold":   # BL46: the role candidates, off by default
        offered = _security_roles.offer(p, tables, (draft["summary"].get("security_roles") or {}).get("added"))
        if offered["proposed"]:                                    # a source with none (the shop) answers as before
            out["role_candidates"] = offered
    if refresh and replaces and replaces.get("id"):
        # AP3b (the orchestrator's live dry run, 25 November 2026: `replaces` said the whole definition is replaced and
        # three relationships would go, `refresh` said the definition is left as it is). The code does the second: with
        # an existing model, refresh=true is refresh only (below, "refreshed_only": no updateDefinition, no create). The
        # answer now says that one thing: what an update would replace is kept for reference, marked as not applying.
        out["mode"] = "refresh_only"
        out["replaces"] = {**replaces, "applies": False,
                           "said": (f"{name} exists, and refresh=true only refreshes it: its definition is not sent and nothing "
                                    "in it is replaced or removed. Only an update (refresh=false) would replace it; for "
                                    "reference, that is: " + str(replaces.get("said") or ""))}
    if refresh:                                                    # n229: one refresh, the fix for a model that shows no data
        out["refresh"] = {"planned": True, "said": (f"{name} exists: with dry_run=false it is refreshed once and its definition is left as it is."
                                                   if replaces else f"With dry_run=false {name} is refreshed once right after it is created."),
                          "rest": f"POST {POWERBI}/groups/{{workspace}}/datasets/{{id}}/refreshes", "delegated_scope": REFRESH_SCOPE}
    if dry_run:
        gate = _after_create.model_gate(draft["summary"], {"workspace": workspace, "source": source, "schema": schema, "keys": keys,
                                                           "confirmed": confirmed}, info.get("item_kind") == "Lakehouse",
                                        _silver_there(workspace, source, draft["summary"], ctx), name)
        if gate:                                                   # n229: said first, and Create is no longer the first button
            out = {"gate": gate, **out}
        if refresh and replaces and replaces.get("id"):            # SD1: refresh only sends no definition, so nothing to diff
            out |= {"diff_state": "refresh_only", "diff": None,
                    "diff_summary": f"Not compared: refresh=true only refreshes {name}; its definition is not sent, so nothing in it changes."}
        else:
            out |= _model_diff(live, name, draft["parts"], draft["summary"].get("combined_key_columns"))
        if preview:                                                # VL3: sample answers per measure, strict mode
            out["preview_answers"] = _preview_answers(workspace, source, schema, p, source_info, name, tables, draft, ctx)
        if _direct_lake.on():                                      # DLK1: off, the dry run is byte for byte as before
            views, why = _dl_views(workspace, source, schema, source_info, info, ctx)
            out["direct_lake"] = _direct_lake.check(draft["parts"], views=views, rows=_direct_lake.rows_of(p), views_not_read=why)
        out["parts"] = draft["parts"]
        _confirm_writes.unshown("parts", draft["parts"])           # FOLLOW1: every part, also those left out below
        _confirm_writes.unshown("body", body)                      # HASHGAP1: the request body, its description included
        out["rest"]["body_preview"] = {"displayName": body["displayName"], "definition": {"format": "TMDL", "parts": "<base64 parts, see parts>"}}
        text = json.dumps(out, indent=2)
        if len(text) > MAX_RESULT_CHARS:
            out["omitted"] = sorted(k for k in draft["parts"] if k.startswith("definition/tables/"))
            out["parts"] = {k: v for k, v in draft["parts"].items() if not k.startswith("definition/tables/")}
            if work is not None:                                   # OSSMIG2
                work.fit(out, lambda x: len(json.dumps(x, indent=2)) <= MAX_RESULT_CHARS)
            text = json.dumps(out, indent=2)
        return text
    if refresh and replaces and replaces.get("id"):                # n229: the model exists: one refresh, nothing else is written
        _tool_result.create_step(_tool_result.SENDING)             # FOLLOW1: the refresh goes to Fabric
        out["refresh"] = _refresh_once(_out_ws(info["workspace_id"]), replaces["id"], ctx)
        _tool_result.create_step(_tool_result.ANSWERED)
        out["result"] = {"status": "Succeeded", "id": replaces["id"], "mode": "refreshed_only",
                         "said": "The model's definition was not sent again; only the refresh was asked for."}
        return json.dumps(out, indent=2, default=str)
    again = _still_running("create_semantic_model", _out_ws(info["workspace_id"]), name, body)   # n227: never a second create
    if again:
        return json.dumps({"dry_run": False, **again}, indent=2)
    with _answer_by(began + CREATE_ANSWER_SECONDS):
        result = _create_semantic_model(body, _out_ws(info["workspace_id"]), token_provider=lambda: auth.fabric(ctx))   # n221
    _remember("create_semantic_model", _out_ws(info["workspace_id"]), name, body, result)
    if refresh and result.get("status") == "Succeeded" and result.get("id"):
        out["refresh"] = _refresh_once(_out_ws(info["workspace_id"]), result["id"], ctx)
    if _ai_reach.on() and not replaces and result.get("status") == "Succeeded" and result.get("id"):   # COPREAD1: with the new id
        out["ai_reach"] = _ai_reach.part(p, draft["parts"], name, _out_ws(info["workspace_id"]), str(result["id"]), created=True)
    return _finish_create(out, result, "SemanticModel.ReadWrite.All (or Item.ReadWrite.All)", f"creating the semantic model {name!r}",
                          "create_semantic_model", name)


REPORT_AFTER_CREATION = ("Open the report in the Fabric portal (the workspace's item list) and check the page; edit it there or "
                         "in Power BI Desktop connected live to the same semantic model.",
                         "If the model was just created, refresh it once so its Direct Lake tables are processed before the first visual.",
                         "export_item_definitions does not include reports.")




# n179: the founder's live Create of 9 November 2026 made the semantic model and then failed the report, which reads the
# new model's definition (getDefinition, TMDL) right after it was created. A read that fails for any reason but the
# sign-in or the permission is tried again after these pauses (seconds); then the report's card says why.
MODEL_DEFINITION_PAUSES = (5, 15, 30)
# ED2 (the founder's editor test of 21 November 2026: "did not give the definition ... after 3 tries (HTTP 404 EntityNotFound)").
# The Fabric editor's Create runs the report as a background operation (workload_api, n197), which has no 40-second
# answer limit, so it waits longer: these pauses, about four minutes in all. A model created a moment earlier is still
# being provisioned, and Fabric's long-running operations are polled with waits that grow (Long running operations,
# learn.microsoft.com/rest/api/fabric/articles/long-running-operation, ms.date 14 March 2025: "Retry-After ... the
# number of seconds a caller should wait"; its example polls again much later); getDefinition itself is such an
# operation (Items - Get Semantic Model Definition, learn.microsoft.com/rest/api/fabric/semanticmodel/items/
# get-semantic-model-definition). MODEL_WAIT holds the seconds the workload allows; None: the chat's 40-second answer.
MODEL_DEFINITION_PAUSES_LONG = (5, 10, 20, 40, 60, 90)
MODEL_WAIT = contextvars.ContextVar("krusgraph_model_wait", default=None)


class _ModelNotReadable(Exception):
    def __init__(self, attempts: int, reason: str):
        super().__init__(reason)
        self.attempts, self.reason = attempts, reason


def _fresh_model_definition(workspace_id: str, model_id: str, headers: dict, give_up_at: float | None = None) -> dict[str, str]:
    """`give_up_at` (time.monotonic, n227): a pause that would end after it is not taken, so the tool's answer still
    reaches the chat; the tries made so far are what the answer reports."""
    import time as _time
    reason = ""
    pauses = MODEL_DEFINITION_PAUSES_LONG if MODEL_WAIT.get() else MODEL_DEFINITION_PAUSES
    for attempt, pause in enumerate((0,) + tuple(pauses), start=1):
        if pause and give_up_at is not None and _time.monotonic() + pause > give_up_at:
            raise _ModelNotReadable(attempt - 1, reason)
        if pause:
            _time.sleep(pause)
        try:
            return _item_definition_parts(workspace_id, "semanticModels", model_id, headers, fmt="TMDL")
        except requests.HTTPError as e:
            status = int(getattr(e.response, "status_code", 0) or 0)
            if status in (401, 403):
                raise
            code, msg = _fabric_body(getattr(e.response, "text", "") or "")
            reason = f"HTTP {status}" + (f" {code}" if code else "") + (f": {msg}" if msg else "")
        except RuntimeError as e:                     # a long-running getDefinition that ended Failed
            reason = _propose_error_text(e)            # SEC3: without values, hosts or logins
    raise _ModelNotReadable(len(pauses) + 1, reason)
@mcp.tool(title="Create a Power BI report on a semantic model (dry run by default)", annotations=WRITE, confirm=True)   # FOLLOW1
@safe
@_lifecycle("report")
def create_report(workspace: _p.Workspace, model: _p.ReportModel, name: _p.ReportName, empty_page: _p.EmptyPage = False,
                  dry_run: _p.DryRun = True, check: _p.CreateCheck = "", ctx: Context = None) -> str:
    """Creates a Power BI report item bound to an existing semantic model: one page with cards, a column chart by
    month, a bar chart and a table built only on the model's measures and columns (PBIR definition), or one blank
    page with empty_page=true. Requires workspace, model and name; Report.ReadWrite.All or Item.ReadWrite.All,
    Contributor, and to read the model SemanticModel.ReadWrite.All. Returns JSON with the visuals, the REST call and
    next steps; with dry_run=false also the result, or kind consent. Changes Fabric only with dry_run=false, and only by
    adding one item: a report of that name is left as it is (kind already_exists), nothing is updated or deleted.
    Errors: {error, kind, hint}."""
    from . import model_compare as _mc
    if (check or "").strip():                                # n227: how a started create went; reads only
        return _create_status("create_report", workspace, name, check, ctx)
    began = time.monotonic()
    headers = _headers(ctx)
    workspace_id = _out_ws(_workspace_id(workspace, headers))   # n221: the report goes with the model, in the build's workspace
    if _GUID.match(model.strip()):
        model_item = {"id": model.strip(), "displayName": _model_display_name(workspace_id, model.strip(), headers)}
    else:
        model_item = find_item_by_name(workspace_id, model, headers, ("SemanticModel",))
        if not model_item:
            return json.dumps({"error": f"no semantic model named {model!r} in workspace {workspace}", "kind": "not_found",
                               "hint": "Check the name in the Fabric portal (the model's own name, not its report's), or pass its id. "
                                       "create_semantic_model creates a model from the plan."}, indent=2)
    report_args = {"workspace": workspace, "model": model, "name": name, **({"empty_page": True} if empty_page else {})}

    def _taken(stage: str) -> str | None:
        """n220: the name taken: the next free name (checked), the existing report, whether Krusgraph made it from this
        model, and whether it changed since the dry run. None when the name is free."""
        reports = _report.list_reports(workspace_id, headers)
        existing = _report.named(reports, name)
        if not existing:
            return None
        from .mcp_apps_build import open_url as _open_url
        return json.dumps(_report.conflict(workspace, workspace_id, model_item["displayName"], name, existing,
                                           [r.get("displayName") for r in reports],
                                           _open_url(workspace_id, "create_report", existing.get("id")), report_args,
                                           stage="dry run" if dry_run else "create"), indent=2)
    taken = _taken("dry run" if dry_run else "create")
    if taken:
        return taken
    description = _report.description_for(model_item["displayName"])
    drawn = None
    if not empty_page:
        try:
            wait = MODEL_WAIT.get()                         # ED2: the editor's background step waits longer
            tmdl = _mc.from_tmdl(_fresh_model_definition(workspace_id, model_item["id"], headers,
                                                         give_up_at=began + (wait or CREATE_ANSWER_SECONDS) - 10))
        except _ModelNotReadable as e:
            return json.dumps({"error": f"Fabric did not give the definition of the semantic model {model_item['displayName']!r} after "
                                        f"{e.attempts} tries ({e.reason}). The report's visuals are drawn from that definition, so no "
                                        "report was created.", "kind": "source_not_ready",
                               "hint": "A semantic model created moments ago can take a while before its definition can be read. The "
                                       "model itself exists. Choose Try again on the report in a minute: only the report is sent "
                                       "again."}, indent=2)
        except requests.HTTPError as e:
            status = int(getattr(e.response, "status_code", 0) or 0)
            if status in (401, 403):
                return json.dumps({"error": f"Fabric refused reading the definition of {model_item['displayName']!r} (HTTP {status}): the "
                                            f"visuals are built from the model's measures and columns, and reading them needs {MODEL_READ_SCOPE} "
                                            "and write permission on the model. Nothing was created.",
                                   "kind": "consent", "scope": MODEL_READ_SCOPE,
                                   "hint": "The operator adds the permission to the Entra app and an administrator consents (docs/SCOPES.md); "
                                           "it is the one create_semantic_model and compare_semantic_model need. Meanwhile empty_page=true "
                                           "creates the report with one blank page without reading the model."}, indent=2)
            raise
        drawn = _report.definition_parts(tmdl, model_item["id"], model_name=model_item["displayName"])
        _tool_result.create_step(_tool_result.PLAN_READ)     # FOLLOW1: the model's definition is read
        if not drawn["visuals"]:
            drawn = {**drawn, "why_empty": "The model has no count, quantity or amount measure that can be drawn (see left_out), so "
                                           "the page is left blank."}
    if drawn and drawn["visuals"]:
        body = _report.definition_payload(name, drawn["parts"], description)
        report_out = {"name": name, "pages": drawn.get("pages", 1), "visuals": drawn["visuals"],
                      "bound_to": {"semantic_model": model_item["displayName"], "id": model_item["id"]},
                      "drawn_from": "the model's own measures and columns, read with getDefinition (TMDL)"}
        rest_body = {"displayName": body["displayName"], "description": body["description"],
                     "definition": {"parts": "<base64 PBIR parts, see parts>"}}
        spec = _report.DEFINITION_SPEC
    else:
        body = _report.payload(name, model_item["id"], workspace_id, description)
        report_out = {"name": name, "pages": 1, "visuals": [], "bound_to": {"semantic_model": model_item["displayName"], "id": model_item["id"]},
                      "empty": "The report has one blank page and no visuals; it is bound to the model, so its tables and measures are "
                               "ready in the field list."}
        if drawn:
            report_out["why_empty"] = drawn["why_empty"]
        rest_body, spec = body, _report.SPEC
    _tool_result.create_step(_tool_result.DEFINITION_BUILT)  # FOLLOW1
    if drawn and drawn["left_out"]:
        report_out["left_out"] = [{"measure": f"{m['table']}[{m['measure']}]", "why": m["why"]} for m in drawn["left_out"]]
    if drawn and drawn.get("amounts"):                                 # REPAMT1: what the amounts page says about its figures
        report_out["amounts"] = drawn["amounts"]
    if drawn and drawn.get("not_drawn"):                               # n151: a visual or a card the page goes without, and why
        report_out["not_drawn"] = drawn["not_drawn"]
    out = {"dry_run": dry_run, "report": report_out,
           "rest": {"method": "POST", "url": f"{FABRIC}/v1/workspaces/{workspace_id}/{_report.ROUTE}", "body": rest_body,
                    "delegated_scope": _report.SCOPE, "spec": spec},
           "after_creation": list(REPORT_AFTER_CREATION),
           "note": "Unit-tested with the REST calls mocked (201, 202 with a long-running operation, 403, a name already taken); the "
                   "page with visuals (n144) was created in Fabric on 7 November 2026; its look of round n151 (titles, layout, theme, "
                   "slicers) is checked against Microsoft's published PBIR schemas in the tests and has not run live. "
                   + _tool_status.answer_note("create_report")
                   + " Without the permission the create answers kind=consent naming it, see docs/SCOPES.md."}
    if dry_run:
        if drawn and drawn["visuals"]:
            out["parts"] = drawn["parts"]
        _report.remember_free(workspace_id, name)                  # n220: a later Create can say what the dry run found
        out["name_check"] = {"name": name, "free": True, "checked_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                             "again": "Create checks the name again right before it creates the report."}
        return json.dumps(out, indent=2)
    taken = _taken("create")                                        # n220: again right before the create
    if taken:
        return taken
    _tool_result.create_step(_tool_result.SENDING)                  # FOLLOW1
    with _answer_by(began + CREATE_ANSWER_SECONDS):                 # n227: the answer comes before the host stops waiting
        result = _report.create(body, workspace_id, token_provider=lambda: auth.fabric(ctx))
    if _report.name_in_use(result):                                 # taken between the check and the create
        taken = _taken("create")
        if taken:
            return taken
    return _finish_create(out, result, "Report.ReadWrite.All (or Item.ReadWrite.All)", f"creating the report {name!r}",
                          "create_report", name)


@safe
def create_views(workspace: _p.Workspace, source: _p.Source, schema: _p.Schema = "dbo", views_schema: _p.ViewsSchema = "krusgraph",
                 keys: _p.Keys = None, confirmed: _p.Confirmed = None, dry_run: _p.DryRun = True,
                 ctx: Context = None) -> str:
    """Creates or alters wide T-SQL views over the plan on the source's SQL analytics endpoint or warehouse: one per fact
    table with its dimensions, one per header table. Requires workspace and source; rights to create objects
    (Contributor is enough). Returns JSON with the SQL; with dry_run=false also what ran. Changes Fabric only with
    dry_run=false and only in views_schema: CREATE OR ALTER replaces views of the same name; nothing is dropped.
    Errors: {error, kind, hint}."""
    s, execute = _connected(workspace, source, schema, ctx)
    schema = s.schema                                   # n175: the name the metadata returns
    try:
        p = _hosted_plan(s, keys, confirmed, execute)
        stmts = _views.statements(p, views_schema)
        out = {"summary": p.summary(), **_left_out_proposed(p),          # MK2: "Left out (proposed)"
               "schema": views_schema, "dry_run": dry_run, "schema_sql": stmts["schema_sql"], "views": stmts["views"],
               "note": "Views are allowed on a lakehouse SQL analytics endpoint, a warehouse and the endpoints of mirrored and SQL "
                       "database items (read-only data, writable T-SQL objects). Unit-tested on SQLite and against the shop schema. "
                       + _tool_status.answer_note("create_views")}
        if stmts["personal_left_out"]:
            out["personal_data"] = _views_personal(stmts)
        if stmts.get("true_totals"):                          # DRAFTSUM1: only with KRUSGRAPH_TRUE_TOTALS on
            out["true_totals"] = stmts["true_totals"]
        if times := _time_links.split_confirmed(confirmed)[1]:   # IOT1: only with KRUSGRAPH_TIME_LINKS on and a confirmed time entry
            out["time_links"] = _time_links.add_views(p, times, stmts, execute)
            out["views"] = stmts["views"]
        if dry_run or not stmts["views"]:
            if not stmts["views"]:
                out["note"] = "No fact table (two or more references out, none in) and no hard-to-read relationship in the plan: nothing to create. " + out["note"]
            return json.dumps(out, indent=2)
        run = getattr(execute, "statement", None) or execute
        out["applied"] = []
        try:
            _views.apply(stmts, run, out["applied"])
            out["result"] = {"status": "Succeeded", "views": len(stmts["views"]), "schema": views_schema}
        except Exception as e:  # noqa: BLE001 — explained, with the fallback the docs leave
            from .errors import explain
            out.update(explain(e, f"creating views in schema {views_schema!r} on {source!r}"))
            out["hint"] = (out.get("hint", "") + " If this endpoint refuses CREATE VIEW (a mirrored or SQL database endpoint, or missing rights), "
                           "create the views in a warehouse in the same workspace instead: the SQL is unchanged.").strip()
        return json.dumps(out, indent=2, default=str)
    finally:
        getattr(execute, "close", lambda: None)()


create_views = mcp.tool(title="Create or alter T-SQL views in a schema of their own (dry run by default)",
                        annotations=WRITE)(_confirm_writes.opt_in("create_views", create_views))   # CONFIRM1, as above


def _left_out_proposed(p, model_summary: dict | None = None) -> dict:
    """MK2 (I-47): {"left_out_proposed": ...} when the plan read a list of unused objects (unused_objects.apply), else {}.
    For the semantic model, each measure's line says whether this model has a measure of that name."""
    from . import unused_objects as _uo
    lo = _uo.answer(p)
    if not lo:
        return {}
    if model_summary is not None and any(x["kind"] == "measure" for x in lo.get("items", [])):
        names = {m["measure"].lower() for m in model_summary.get("left_out_measures") or []}
        names |= {m["name"].lower() for m in model_summary.get("measures") or []}
        lo = {**lo, "items": [x if x["kind"] != "measure" or x["measure"].lower() in names
                              else {**x, "in_this_model": False, "note": "this model has no measure of that name; nothing to leave out"}
                              for x in lo["items"]]}
    return {"left_out_proposed": lo}


def _views_personal(stmts: dict) -> dict:
    """What the views leave out by the privacy rules, said the way the other tools say it (n87)."""
    return {"left_out": [f"{x['table']}.{x['column']} ({x['rule']}: {x['what']})" for x in stmts["personal_left_out"]],
            "notice": "left out of every view by name (privacy rules, as in sample_rows, the drafted queries and the gold views); "
                      "the keys stay. create_views has no show_personal_data: add such a column to a view by hand where you need it."}


def _agent_layers(p, info: dict, layer: str, show_personal_data: bool, lay: dict | None = None) -> list[dict] | None:
    """n185: the layers the agent may read, preferred first; the source is always the last fallback (data_agent.draft).
    WB2 (#54): in the schemas `lay` names (_layers: the call's, the pipeline's, else silver and gold)."""
    if layer == "source" or not info.get("schemas_enabled", True):   # without schemas silver is a prefix: the source stays
        return None
    silver, gold = (lay or {}).get("silver") or "silver", (lay or {}).get("gold") or "gold"
    if layer == "silver":
        return [{"layer": "silver", "schema": silver}]
    from . import gold as _gold_mod
    views = _gold_mod.spec(p, info, silver, gold, None, show_personal_data)["views"]
    return [{"layer": "gold", "schema": gold, "tables": [v["name"].split(".", 1)[-1] for v in views], "views": views}]


def _layer_words(spec: dict, layer: str) -> str:
    """What the agent will read, as the dry run says it."""
    if layer == "source" or not spec.get("layers"):
        return (f"The agent reads the source tables in {spec['schema']} only."
                + ("" if layer == "source" else f" The {layer} layer needs a lakehouse with schemas; this one has none."))
    first = spec["layers"][0]
    head = (f"The agent reads the {first['layer']} {'views' if first['layer'] == 'gold' else 'tables'} in {first['schema']} only "
            f"({'gold views: one wide view per fact table' if first['layer'] == 'gold' else 'cleaned, keys and links held'}), ")
    if not any(x.get("layer") == "source" for x in spec["layers"]):   # W4: a layer in another lakehouse has no fallback
        return head + "once they are in the lakehouse; the source tables are not in that lakehouse, so it never reads them. Never two layers at once."
    return head + f"when they are in the lakehouse; otherwise the source tables in {_multi_schema.schema_words(spec['schema']).split(' ', 1)[1]}. Never two layers at once."


# DA2: what a person reads in the dry run and after Create (docs/DATA-AGENT-TOPICS-TEMPLATES.md)
_DATA_AGENT_REUSE = ("Krusgraph checks the joins once, with evidence and your approval; your data agent then reuses them in "
                     "topics and templates. Read the topics and templates in this dry run; calling again with dry_run=false is "
                     "your approval to write them.")


# HASHGAP1: the fields of the data agent's spec that data_agent.apply sends (or chooses by), for the confirm token's plan
# hash; the answer's `agent` shows the source layer's, not the silver or gold layer's texts or the published description.
_AGENT_SENT = ("name", "schema", "datasource", "instructions", "datasource_instructions", "datasource_description",
              "tables_to_select", "fewshots", "topics", "templates", "layers", "ontology_source", "semantic_model_source",
              "published_description")


@mcp.tool(title="Create or update a Fabric data agent from the plan (dry run by default)", annotations=WRITE, confirm=True)   # FOLLOW1
@safe
@_lifecycle("data_agent")
def create_data_agent(workspace: _p.Workspace, source: _p.Source, name: _p.AgentName, schema: _p.Schema = "dbo", keys: _p.Keys = None,
                      confirmed: _p.Confirmed = None, publish: _p.Publish = True, show_personal_data: _p.ShowPersonalData = False,
                      validate: _p.Validate = False, dry_run: _p.DryRun = True, test_questions: _p.AgentTests = False,
                      layer: _p.AgentLayer = "source", silver_schema: _p.ReadSilverSchema = "", gold_schema: _p.ReadGoldSchema = "",
                      pipeline: _p.LayerPipeline = "", requirements: _p.AgentRequirements = None,
                      target_lakehouse: _p.TargetLakehouse = "", gold_lakehouse: _p.GoldLakehouse = "",
                      ontology: _p.AgentOntology = "", semantic_model: _p.AgentSemanticModel = "", ctx: Context = None) -> str:
    """Creates a Fabric data agent over the source, with the plan as its instructions (business names, the joins that
    are safe and those that are not, header amounts not to sum over lines), the plan's tables selected and 3–5 example
    question/T-SQL pairs over safe joins, or updates the agent of that name in place. Krusgraph checks the joins once,
    with evidence and your approval; your data agent then reuses them in topics and templates: one topic file per
    business area (tables, what their fields point at, the checked joins with their counts, known traps; topics are a
    Fabric preview for SQL sources) and one example query per checked join, with comments where a customer, a period
    or another filter goes. Rules and templates only, no AI. Only joins validate=true counted
    are called safe. Requires workspace, source and name; Item.ReadWrite.All or DataAgent.ReadWrite.All. Returns JSON
    with the instructions, examples, sizes against the documented limits and the REST calls; with dry_run=false also
    the result, or kind consent. Changes Fabric only with dry_run=false: instructions, data source and examples are
    replaced; nothing is deleted. Errors: {error, kind, hint}."""
    from . import privacy as _privacy
    p, info = _source_inputs(workspace, source, schema, keys, confirmed, ctx)
    _tool_result.create_step(_tool_result.PLAN_READ)         # FOLLOW1: a no-op unless KRUSGRAPH_PROGRESS and a token
    schema = p.schema.schema                                   # n175: the name the metadata returns
    counted, counted_at = None, ""
    if validate:                                                       # n130: only joins counted here are called safe
        _s, execute = _connected(workspace, source, schema, ctx)
        schema = _s.schema                                   # n175: the name the metadata returns
        try:
            counted = _evidence.validate(p, execute, max_items=200)
            counted_at = _key_constraints.now() if _key_constraints.on() else ""   # FK1: the time of the count
        finally:
            getattr(execute, "close", lambda: None)()
    if layer not in ("source", "silver", "gold"):
        return json.dumps({"error": f"layer is \"source\", \"silver\" or \"gold\"; got {layer!r}.", "kind": "bad_request",
                           "hint": "Leave it out for the source tables."})
    lay = _layers(info, silver_schema, gold_schema, pipeline, ctx, need=layer != "source",
                  which=("silver",) if layer == "silver" else ("silver", "gold"))   # WB2 (#54): the schemas the layer is in
    layers = _agent_layers(p, info, layer, show_personal_data, lay)
    reads = info
    if layers and _cross(info):                       # n221: silver and gold are in the build's lakehouse, not the source's
        winfo, _refusal = _write_info(info, "The data agent's layer", ctx)
        if winfo is not None:
            reads = {**winfo, "item_kind": "Lakehouse"}
    elif layers:                                      # SM6 (G3): the layer's own lakehouse of this workspace, when given
        at_name = (gold_lakehouse or target_lakehouse) if layer == "gold" else target_lakehouse
        at, refusal = _read_at(info, at_name, info["schema"], ctx)   # the layers name their schema, as n221 does
        if refusal:
            return refusal
        if at is not info:
            reads = {**at, "item_kind": "Lakehouse"}
    spec = _data_agent.draft(p, reads, name, schema, show_personal_data, counted, layers=layers)
    spec = _product_about.with_agent(spec)            # DPO1: the owner's About section, when the workload's call carries one
    if reads is not info:                             # the source's tables are not in that lakehouse: no fallback to them
        spec["layers"] = [x for x in spec["layers"] if x["layer"] != "source"]
    traced = None
    if requirements:                                  # RQ1: each answerable requirement as an example query, with its id
        from . import requirements_draft as _rq
        traced = _rq.draft(p, requirements, counted, schema)
        extra = _rq.example_queries(traced) if layer == "source" else []
        spec["fewshots"] = list(spec["fewshots"]) + extra
        for v in spec.get("layers") or []:
            if v.get("layer") == "source":
                v["fewshots"] = list(v.get("fewshots") or []) + extra
    xp_text = _cross_products_agent(p)                               # XDP1: only with KRUSGRAPH_CROSS_PRODUCTS
    if xp_text:
        spec["instructions"] = spec["instructions"] + "\n\n" + xp_text
        for v in spec.get("layers") or []:
            v["instructions"] = v["instructions"] + "\n\n" + xp_text
    guard = _data_agent.guard(spec, p, counted)                       # AG2: every example read against the plan
    out = {"summary": p.summary(), "dry_run": dry_run, "agent": {k: spec[k] for k in ("name", "instructions", "datasource", "datasource_instructions",
                                                                                      "datasource_description", "tables_to_select", "fewshots",
                                                                                      "topics", "templates", "topics_note")},
           "reuse": _DATA_AGENT_REUSE,
           "agent_guard": guard,
           "context": spec["context"],
           "rest": spec["rest"], "delegated_scope": spec["delegated_scope"],
           "layer": _layer_words(spec, layer),
           **({"layers_to": f"agent \u2192 {reads['reads_at']} ({layers[0]['schema']})"} if reads.get("reads_at") else {}),   # SM6
           **({"layers": _layers_shown(lay, ("silver",) if layer == "silver" else ("silver", "gold"))} if layers else {}),
           "note": "Unit-tested with the REST calls mocked. " + _tool_status.answer_note("create_data_agent") + " Without the permission the create "
                   "answers kind=consent naming it, see docs/SCOPES.md. The portal shows the agent's data source, "
                   "selected tables and example queries under its staging configuration; publish makes them live."}
    from . import hardening as _hardening
    out.update(_hardening.agent_answer(p))                           # SEC4b: KRUSGRAPH_NAME_CHECK, off by default
    onto = _agent_ontology(ontology, _out_ws(info["workspace_id"]), ctx, source, schema, info) if (ontology or "").strip() else None
    if onto:                                                          # OC13: the ontology as another data source
        out["ontology"] = {k: v for k, v in onto.items() if k != "datasource"}
        if onto.get("found"):
            spec["ontology_source"] = onto["datasource"]
            out["rest"] = list(out["rest"]) + ["POST …/staging/datasources {type: FabricItem, itemReference: the ontology} "
                                               "(once; reused if it exists); no examples or topics on it"]
        elif not dry_run:
            return json.dumps({**out, "error": onto["words"], "kind": "not_found",
                               "hint": "Run create_ontology from the same plan first, or leave ontology out. Nothing was changed."}, indent=2)
    if _ignite.on() and (semantic_model or "").strip():             # IGF1: the built semantic model as another data source
        sm = _agent_semantic_model(semantic_model, _out_ws(info["workspace_id"]), ctx, source, schema, info)
        out["semantic_model"] = {k: v for k, v in sm.items() if k != "datasource"}
        if sm.get("found"):
            spec["semantic_model_source"] = sm["datasource"]
            out["rest"] = list(out["rest"]) + ["POST …/staging/datasources {type: FabricItem, itemReference: the semantic model} "
                                               "(once; reused if it exists); no examples, topics or instructions on it"]
        elif not dry_run:
            return json.dumps({**out, "error": sm["words"], "kind": "not_found",
                               "hint": "Run create_semantic_model from the same plan first, or leave semantic_model out. "
                                       "Nothing was changed."}, indent=2)
    if traced is not None:
        out["requirements"] = {"counts": traced["counts"], "added": [x["requirement"] for x in
                               traced["feeds"]["create_data_agent"]["example_queries"]] if layer == "source" else [],
                               "states": {x["id"]: x["state"] for x in traced["requirements"]},
                               "note": "Each added example query starts with its requirement id (-- R1: ...). "
                                       + ("" if layer == "source" else "Only on layer=\"source\": the queries name the source tables. ")
                                       + ("Counted with validate=true." if counted is not None else
                                          "Not counted: pass validate=true so the joins behind them are checked.")}
    flagged = spec["personal_left_out"] or ([] if not show_personal_data else _privacy.findings(_privacy.personal_columns(p.schema)))
    if spec["personal_left_out"]:
        out["personal_data"] = {"left_out": [f"{x['table']}.{x['column']} ({x['rule']}: {x['what']})" for x in flagged],
                                "notice": "left out of the instructions and the examples by name (privacy rules); the key stands in. "
                                          f"{_privacy.PARAMETER}=true includes them."}
    elif flagged:
        out["personal_data"] = {"included": [f"{x['table']}.{x['column']} ({x['rule']}: {x['what']})" for x in flagged],
                                "notice": _privacy.notice(flagged, shown=True)}
    if _key_constraints.on():                                          # FK1: keys for the data agent, a draft (KRUSGRAPH_FK1)
        out["keys_for_agent"] = _key_constraints.draft(p, counted, info.get("item_kind", ""), counted_at)
    if test_questions:                                                 # n131: counts only, then questions without values
        from . import agent_tests as _agent_tests
        s, execute = _connected(workspace, source, schema, ctx)
        schema = s.schema                                   # n175: the name the metadata returns
        try:
            checked = _hosted_plan(s, keys, confirmed, execute)
            out["test_questions"] = _agent_tests.questions(checked, _evidence.validate(checked, execute))
        finally:
            getattr(execute, "close", lambda: None)()
    _tool_result.create_step(_tool_result.DEFINITION_BUILT)  # FOLLOW1
    if dry_run:
        _confirm_writes.unshown("agent", {k: spec.get(k) for k in _AGENT_SENT})   # HASHGAP1: the layers' texts, the extra sources
        return json.dumps(out, indent=2)
    headers = _headers(ctx)
    _tool_result.create_step(_tool_result.SENDING)
    try:
        result = _data_agent.apply(spec, _out_ws(info["workspace_id"]), headers, publish=publish)   # n221: the build's workspace
    except _data_agent.RestError as e:
        result = {"status": "Failed", "http": e.status, "body": e.body, "step": e.what}
    if result.get("status") == "Succeeded" and result.get("id"):    # W2: the agent's own page (aiskills), not a 404
        from .mcp_apps_build import item_url as _item_url
        result["url"] = _item_url(_out_ws(info["workspace_id"]), "DataAgent", result["id"])
    return _finish_create(out, result, "Item.ReadWrite.All (or DataAgent.ReadWrite.All)", f"creating the data agent {name!r}")


def _agent_semantic_model(want: str, ws: str, ctx, source: str, schema: str, info: dict) -> dict:
    """IGF1 (ignite.py, item 2): the semantic model create_data_agent adds as another data source, found by name or id
    among the workspace's items, or "built" for the one Krusgraph built from this source and schema (a read; nothing is
    written). {found, name, id, from_this_plan, datasource, definition_part, words, status, source}."""
    docs = [_ignite.SOURCE_DOC, _ignite.DEFINITION_DOC, _ignite.SEMANTIC_DOC]
    try:
        items = _list_items(ws, _headers(ctx))
    except Exception as e:                                                 # noqa: BLE001 - the dry run still answers
        return {"found": False, "name": want, "words": f"The workspace's items could not be read ({type(e).__name__}), so "
                f"the semantic model {want!r} was not found.", "source": docs}
    built = _after_create.built_from_plan(items, source, schema, info.get("item_name")).get("semantic_model") or []
    hit, why = _ignite.find_model(items, want, built)
    if not hit:
        return {"found": False, "name": want, "words": why, "source": docs}
    name = hit.get("displayName") or hit["id"]
    mine = name in built
    return {"found": True, "name": name, "id": hit["id"], "from_this_plan": mine,
            "datasource": _ignite.semantic_source(hit["id"], ws),
            "definition_part": _ignite.definition_part(name, hit["id"], ws),
            "words": (f"Adds the semantic model {name} as another data source of the agent"
                      + ("" if mine else ", although Krusgraph did not build it from this source and schema")
                      + ". Fabric's data agent answers questions over a semantic model with DAX. Krusgraph writes no "
                        "examples, topics or instructions for it."),
            "status": _ignite.SEMANTIC_STATUS, "source": docs}


def _agent_ontology(want: str, ws: str, ctx, source: str, schema: str, info: dict) -> dict:
    """OC13: the ontology create_data_agent adds as another data source, found by name or id among the workspace's items
    (a read; nothing is written). {found, name, id, from_this_plan, datasource, words, status, source}; found false
    with the reason when there is no such ontology or the items could not be read."""
    w = want.strip().lower()
    doc = dict(_data_agent.ONTOLOGY_DOC)
    try:
        items = _list_items(ws, _headers(ctx))
    except Exception as e:                                                 # noqa: BLE001 - the dry run still answers
        return {"found": False, "name": want, "words": f"The workspace's items could not be read ({type(e).__name__}), so "
                f"the ontology {want!r} was not found.", "source": doc}
    hit = next((i for i in items if i.get("type") == "Ontology"
                and w in (str(i.get("displayName") or "").lower(), str(i.get("id") or "").lower())), None)
    if not hit:
        return {"found": False, "name": want, "words": f"No ontology named {want!r} in this workspace. Run create_ontology "
                "from the same plan first, or leave ontology out.", "source": doc}
    mine = hit.get("displayName") in (_after_create.built_from_plan(items, source, schema, info.get("item_name")).get("ontology") or [])
    name = hit.get("displayName") or hit["id"]
    return {"found": True, "name": name, "id": hit["id"], "from_this_plan": mine,
            "datasource": _data_agent.ontology_source({"id": hit["id"], "workspaceId": ws}),
            "words": (f"Adds the ontology {name} as another data source of the agent"
                      + ("" if mine else ", although Krusgraph did not build it from this source and schema")
                      + ". It gets no examples and no topics: Microsoft's API takes no examples for an ontology."),
            "status": _data_agent.ONTOLOGY_STATUS, "source": doc}


# ------------------------------------------------------------------ notebooks ----------------
# From understanding to building: notebooks generated from the plan (silver.py, monitor.py; format in notebook.py).

NOTEBOOK_SCOPE = "Notebook.ReadWrite.All (or Item.ReadWrite.All)"
NOTEBOOK_SPEC = ("microsoft/fabric-rest-api-specs notebook/swagger.json: Items_CreateNotebook and Items_UpdateNotebookDefinition, "
                 "long-running, delegated scope Notebook.ReadWrite.All or Item.ReadWrite.All, Contributor on the workspace; "
                 "definition format fabricGitSource (notebook/definitions.json); read 26 October 2026 (commit a96c37a)")


# n201: the lakehouse a build writes to when its source is read-only (a mirrored database, a warehouse, a SQL database).
# The Krusgraph item sets it for its build (workload_api.run_build_many): {"lakehouse": id or name, or None for the
# default, the first lakehouse of the workspace}. The MCP tools leave it unset and refuse a read-only source as before.
WRITE_TARGET = contextvars.ContextVar("krusgraph_write_target", default=None)
# n221: the workspace the Krusgraph item builds in (its own by default) when that is not the source's: every item is
# created there, silver and gold go to a lakehouse there and the source is read across workspaces (_write_info). The
# Model sets it for its build (workload_api.run_build_many) with WRITE_TARGET {"lakehouse", "create", "workspace_name"};
# the MCP tools leave it unset and build in the source's workspace as before.
BUILD_IN = contextvars.ContextVar("krusgraph_build_in", default=None)


def _out_ws(read_ws: str) -> str:
    """n221: the workspace an item is created in: the build's workspace when the Model set one, else the source's."""
    return BUILD_IN.get() or read_ws


def _cross(info: dict) -> bool:
    want = BUILD_IN.get()
    return bool(want) and want.lower() != str(info.get("workspace_id") or "").lower()


def _write_info(info: dict, tool: str, ctx=None, to: str = "") -> tuple[dict | None, str | None]:
    """(the info to write with, a refusal). A lakehouse source writes into itself; a read-only source writes to the
    target lakehouse (WRITE_TARGET) and is read through OneLake (mirroring.abfss), with `read_from` naming it. n221: a
    build in another workspace (BUILD_IN) writes to a lakehouse of that workspace, chosen, made by Create with consent
    (WRITE_TARGET["create"]; the dry run names it, nothing is made) or the first by name, and reads any source through
    OneLake; `workspace_id` is then the build's workspace. SM6 (G2): `to` (a tool's target_lakehouse) names a lakehouse
    of the source's workspace for the silver tables, for any source; the source is then read through OneLake as n201
    does. Empty, or the source itself, changes nothing."""
    cross = _cross(info)
    to = (to or "").strip()
    if to and cross:
        return None, json.dumps({"error": "target_lakehouse names a lakehouse of the source's workspace; this build is in "
                                          "another workspace, which chooses its own.", "kind": "bad_request",
                                 "hint": "Leave target_lakehouse out."}, indent=2)
    if to and to.lower() in {str(info.get("item_name") or "").lower(), str(info.get("item_id") or "").lower()}:
        to = ""                                                # SM6: the source itself: it writes into itself, as before
    if info.get("item_kind") == "Lakehouse" and not cross and not to:
        return info, None
    want = WRITE_TARGET.get()
    if to:
        want = {**(want or {}), "lakehouse": to}
    if want is None:
        return None, _lakehouse_only(info, tool)
    from . import mirroring as _mirroring
    headers = _headers(ctx)
    ws = BUILD_IN.get() if cross else info["workspace_id"]
    lakehouses = [it for it in _list_items(ws, headers) if it.get("type") == "Lakehouse"
                  and not (it.get("id") == info.get("item_id") and not cross)]
    asked = want.get("lakehouse") or (want.get("create") if cross else None)
    target, how = _mirroring.choose_target(lakehouses, asked)
    if cross and target is not None and not want.get("lakehouse") and want.get("create"):
        how = "made"
    if cross and target is None and want.get("create") and not want.get("lakehouse"):
        target, how = {"id": None, "displayName": want["create"]}, "create"
    if target is None:
        words = (_mirroring.no_cross_target_words(how, asked, want.get("workspace_name") or "") if cross else
                 _no_layer_target_words(to, info["item_name"]) if to and info.get("item_kind") == "Lakehouse" else
                 _mirroring.no_target_words(info["item_name"], info["item_kind"], how, want.get("lakehouse")))
        return None, json.dumps({"error": words, "kind": "not_found",
                                 "hint": "Silver, gold and the pipeline write Delta tables with Spark, which needs a lakehouse."}, indent=2)
    if target.get("id"):
        lh = _resolve_source(ws, target["id"], headers)
    else:                                                     # n221: the lakehouse Create makes first (with schemas)
        lh = {"id": _mirroring.PLANNED_LAKEHOUSE, "displayName": target["displayName"], "schemas_enabled": True}
    path = _mirroring.abfss(info.get("onelake_tables_path"), info["workspace_id"], info["item_id"])
    if not path:
        return None, json.dumps({"error": f"The OneLake path of {info['item_name']!r} could not be read; nothing was written.",
                                 "kind": "source_not_ready", "hint": "Open the item once in Fabric so its tables are in OneLake, then try again."}, indent=2)
    name = lh.get("displayName") or target.get("displayName")
    words = (_mirroring.cross_target_words({**target, "displayName": name}, how, info["item_name"], info["item_kind"],
                                          want.get("workspace_name") or "") if cross else
             _layer_target_words(name, info["item_name"]) if to and info.get("item_kind") == "Lakehouse" else
             _mirroring.target_words(target, how, info["item_name"], info["item_kind"]))
    out = {**info, "workspace_id": ws, "item_id": lh.get("id") or target["id"], "item_name": name,
           "item_kind": "Lakehouse", "schemas_enabled": lh.get("schemas_enabled", False),
           "read_from": {"item_id": info["item_id"], "item_name": info["item_name"], "item_kind": info["item_kind"],
                         "schema": info["schema"], "tables_path": path,
                         **({"workspace_id": info["workspace_id"]} if cross else {})},
           "target": {"lakehouse": name, "id": lh.get("id") or target["id"], "how": how, "words": words,
                      **({"workspace_id": ws, "workspace": want.get("workspace_name") or "", "docs": list(_mirroring.CROSS_DOCS)} if cross else {})}}
    return out, None


def _layer_target_words(target: str, source: str) -> str:
    """SM6: one lakehouse per layer, said once."""
    return (f"The silver tables are written to the lakehouse {target} (your choice). The silver notebook reads the {source} "
            "tables through OneLake in Fabric and never changes them; nothing is copied outside Fabric.")


def _no_layer_target_words(target: str, source: str) -> str:
    return (f"The target lakehouse {target!r} is not a lakehouse of this workspace; nothing was written. Choose one of its "
            f"lakehouses, or leave target_lakehouse out to write into {source}.")


def _gold_info(info: dict, gold_lakehouse: str, ctx=None) -> tuple[dict | None, str | None]:
    """SM6 (G2): where the gold views (and the pipeline's check) go. `info` is where the silver tables go (_write_info);
    gold_lakehouse empty, or that same lakehouse, keeps it. Another lakehouse of the same workspace gets the gold
    notebook attached to it, and the views read the silver tables by their three-part Spark name
    `<silver lakehouse>.<silver schema>.<table>` (Lakehouse schemas, Microsoft Learn); `silver_from` names it."""
    g = (gold_lakehouse or "").strip()
    if not g or g.lower() in {str(info.get("item_name") or "").lower(), str(info.get("item_id") or "").lower()}:
        return info, None
    if _cross(info):
        return None, json.dumps({"error": "gold_lakehouse names a lakehouse of the source's workspace; this build is in another "
                                          "workspace, which chooses its own.", "kind": "bad_request",
                                 "hint": "Leave gold_lakehouse out."}, indent=2)
    from . import mirroring as _mirroring
    headers = _headers(ctx)
    lakehouses = [it for it in _list_items(info["workspace_id"], headers) if it.get("type") == "Lakehouse"]
    target, _how = _mirroring.choose_target(lakehouses, g)
    if target is None:
        return None, json.dumps({"error": f"The gold lakehouse {g!r} is not a lakehouse of this workspace; nothing was written.",
                                 "kind": "not_found", "hint": "Choose one of its lakehouses, or leave gold_lakehouse out to put "
                                                              f"the gold views beside the silver tables in {info['item_name']}."},
                                indent=2)
    lh = _resolve_source(info["workspace_id"], target["id"], headers)
    name = lh.get("displayName") or target.get("displayName")
    silver = {"lakehouse": info["item_name"], "item_id": info["item_id"]}
    return {**info, "item_id": lh.get("id") or target["id"], "item_name": name, "item_kind": "Lakehouse",
            "schemas_enabled": lh.get("schemas_enabled", False), "sql_endpoint": lh.get("sql_host") or "", "sql_db": name,
            "silver_from": silver,
            "gold_target": {"lakehouse": name, "id": lh.get("id") or target["id"],
                            "words": f"The gold views and the pipeline's check go to the lakehouse {name} (your choice); they "
                                     f"read the silver tables in {info['item_name']} by their three-part name."}}, None


def _read_at(info: dict, lakehouse: str, schema: str, ctx=None) -> tuple[dict | None, str | None]:
    """SM6 (G3): the info an output (model, ontology, agent) reads with when the build wrote its layer to another
    lakehouse of the source's workspace: that lakehouse, its SQL endpoint, and `schema` (the layer's schema) in place of
    the source schema. Empty, or the source itself: `info` unchanged."""
    li, refusal = _gold_info(info, lakehouse, ctx)
    if refusal or li is info:
        return li, refusal
    out = {k: v for k, v in li.items() if k not in ("silver_from", "gold_target", "read_from", "target")}
    return {**out, "schema": schema, "reads_at": li["item_name"]}, None


def layers_line(silver_info: dict, gold_info: dict | None = None) -> str:
    """SM6: the dry run's one line: "silver → silver_lh, gold → gold_lh"."""
    g = gold_info or silver_info
    return f"silver \u2192 {silver_info['item_name']}, gold \u2192 {g['item_name']}"


def _list_items(workspace_id: str, headers: dict) -> list[dict]:
    import requests
    out, url = [], f"{FABRIC}/v1/workspaces/{workspace_id}/items"
    while url:
        r = requests.get(url, headers=headers, timeout=30)
        r.raise_for_status()
        body = r.json()
        out += body.get("value", [])
        url = _next_page(body, url)
    return out


def _lakehouse_only(info: dict, tool: str) -> str | None:
    if info.get("item_kind") == "Lakehouse":
        return None
    return json.dumps({"error": f"{tool} writes Delta tables with Spark, which needs a lakehouse; {info.get('item_name')!r} is a "
                                f"{info.get('item_kind')}.", "kind": "unsupported",
                       "hint": "Add the tables to a lakehouse as OneLake shortcuts (Get data -> New shortcut) and plan that lakehouse; "
                               "the notebook then reads them through the shortcuts and writes the silver tables beside them."}, indent=2)


@mcp.tool(title="Which SAP analyses this data supports, by rules", annotations=RO)
@safe
def analysis_plan(workspace: _p.Workspace, source: _p.Source, schema: _p.Schema = "dbo", keys: _p.Keys = None,
                  confirmed: _p.Confirmed = None, profile: _p.AnalysisProfile = True, weights: _p.AnalysisWeights = None,
                  document_types: _p.DocumentTypes = None, max_items: _p.AnalysisMaxItems = 20, ctx: Context = None) -> str:
    """Ranks ten SAP order-to-cash analyses by rules over the plan and row counts (no AI). Returns JSON: readiness,
    score, reasons, what is missing, tables used, next step. Read-only. Errors: {error, kind, hint}."""
    from . import analysis_plan as _ap
    s, execute = _connected(workspace, source, schema, ctx)
    try:
        p = _hosted_plan(s, keys, confirmed, execute)
        out = _ap.recommend(p, execute if profile else None, weights, document_types, max(1, min(int(max_items), 60)), "o2c", bool(profile))
        if profile and (times := _time_links.split_confirmed(confirmed)[1]):   # IOT1: only with KRUSGRAPH_TIME_LINKS on
            out["lead_time"] = _time_links.lead_time(p, times, execute)
        if _late_payers.enabled():                             # DSO1: which tables carry "who pays late" (KRUSGRAPH_LATE_PAYERS)
            out["late_payers"] = _late_payers.plan_part(p)
        out.update(_counting.plan_parts(p))                    # VALUE2: nothing unless one of its switches is on
    finally:
        getattr(execute, "close", lambda: None)()
    return _compact.bounded(out, MAX_RESULT_CHARS)


@mcp.tool(title="Draft a Fabric Data Science notebook for a recommended analysis (nothing created)", annotations=RO)
@safe
def analysis_notebook_draft(workspace: _p.Workspace, source: _p.Source, analysis: _p.Analysis, schema: _p.Schema = "dbo",
                            output_schema: _p.OutputSchema = "krusgraph_analysis", keys: _p.Keys = None, confirmed: _p.Confirmed = None,
                            weights: _p.AnalysisWeights = None, document_types: _p.DocumentTypes = None, ctx: Context = None) -> str:
    """Drafts the notebook for A7, A8 or A3 wired to the SAP tables (MLflow, data check). Returns JSON with the
    steps and the notebook. Creates and runs nothing. Errors: {error, kind, hint}."""
    from . import analysis_notebook as _an, analysis_plan as _ap
    _, info = _source_inputs(workspace, source, schema, keys, confirmed, ctx)
    s, execute = _connected(workspace, source, schema, ctx)
    try:
        p = _hosted_plan(s, keys, confirmed, execute)
        if _late_payers.asks_for(analysis):                    # DSO1: A2 has its own notebook, only with KRUSGRAPH_LATE_PAYERS on
            return json.dumps(_late_payers.draft(p, info, output_schema), indent=2)
        if (counted := _counting.draft(analysis, p, info, output_schema)) is not None:   # VALUE2: only with its switch on
            return json.dumps(counted, indent=2)
        result = _ap.recommend(p, execute, weights, document_types)
    finally:
        getattr(execute, "close", lambda: None)()
    return json.dumps(_an.draft(result, analysis, info, output_schema), indent=2)


@mcp.tool(title="Match requirements to the checked SAP data (by rules)", annotations=RO)
@safe
def requirements_draft(requirements: _p.Requirements, workspace: _p.RequirementsWorkspace = "", source: _p.RequirementsSource = "",
                       schema: _p.Schema = "dbo", validate: _p.RequirementsValidate = True, sample: _p.RequirementsSample = False,
                       source_plan: _p.RequirementsSourcePlan = False, ctx: Context = None) -> str:
    """Matches requirements to checked SAP data by rules, no AI. Returns JSON per requirement: state, evidence, T-SQL.
    Errors: {error, kind, hint}."""
    from . import requirements_draft as _rq, source_landing as _sl, source_plan as _sp
    if source_plan and not sample and not (workspace or source):     # IN2: what the list needs, before anything has landed
        sp = _sp.build(requirements)
        out = {"source_plan": sp, "landing_drafts": _sl.drafts(sp),    # IN5: how the customer lands it (drafts, not run)
               "where": "no source was read: every object is listed as missing",
               "note": "Rules and word lists, no AI. " + _tool_status.answer_note("requirements_draft")}
        return _compact.bounded(out, MAX_RESULT_CHARS, drop=("landing_drafts",))
    if sample:
        from . import sap_demo as _sap_demo
        s, execute = _sap_demo.sqlite()
        schema = "sap"
    else:
        if not workspace or not source:
            return json.dumps({"error": "workspace and source are needed, or sample=true for the synthetic SAP demo.",
                               "kind": "bad_input", "hint": "Name the lakehouse with the SAP tables, or pass sample=true."})
        s, execute = _connected(workspace, source, schema, ctx)
        schema = s.schema
    try:
        p = _hosted_plan(s, None, None, execute) if not sample else make_plan(s)
        counted = _evidence.validate(p, execute, max_items=200) if validate else None
        plan_out = None
        if source_plan:                                               # IN2: the objects the list needs, landed or not
            plan_out = _sp.build(requirements, s, p)
            if counted is not None:                                   # IN3: checked against the rows (counts only)
                plan_out = _sp.fulfil(plan_out, s, p, counted, execute)
    finally:
        getattr(execute, "close", lambda: None)()
    out = _rq.draft(p, requirements, counted, schema)
    if plan_out is not None:
        out["source_plan"] = plan_out
        out["landing_drafts"] = _sl.drafts(plan_out, only=_sl.NOT_LANDED)   # IN5: only what has not landed yet
        if len(json.dumps(out, indent=2, default=str)) > MAX_RESULT_CHARS - 6000:   # room for the card and the notes
            out["landing_drafts"] = _sl.short(out["landing_drafts"])
    out["kg_card"] = _rq.card(out)
    out["where"] = ("the synthetic SAP demo (fabric_backend/sap_demo.py, SQLite, offline)" if sample
                    else f"{source} ({schema}), read-only")
    out["note"] = ("Rules and word lists, no AI. " + _tool_status.answer_note("requirements_draft")
                   + " The list is pasted: Microsoft Learn documents no API to read a Copilot Workspace (19 November 2026).")
    return _compact.bounded(out, MAX_RESULT_CHARS, drop=("landing_drafts",))


def _silver(workspace, source, schema, silver_schema, order_by, keys, confirmed, tables, ctx, show_personal_data=False, fixes=None,
            target_lakehouse=""):
    from . import silver as _silver_mod
    p, info = _source_inputs(workspace, source, schema, keys, confirmed, ctx)
    schema = p.schema.schema                                   # n175: the name the metadata returns
    info, refusal = _write_info(info, "The silver notebook", ctx, target_lakehouse)   # n201, SM6: the target lakehouse
    if refusal:
        return None, None, None, refusal
    spec = _silver_mod.spec(p, info, silver_schema, order_by, tables, show_personal_data)
    if fixes:                                                           # n155: the fixes accepted from validate_plan(fixes=true)
        from . import fix_plan as _fix_plan
        _fix_plan.parse_accepted(fixes)                                 # a malformed list fails before any query
        s, execute = _connected(workspace, source, schema, ctx)
        schema = s.schema                                   # n175: the name the metadata returns
        try:
            counted = _hosted_plan(s, keys, confirmed, execute)
            # review L5: as far as validate_plan(max_items=200) counts, so every id it can give is found here
            proposal = _fix_plan.propose(counted, _evidence.validate(counted, execute, max_items=200), execute)
        finally:
            getattr(execute, "close", lambda: None)()
        spec = _fix_plan.accept(spec, proposal["fixes"], fixes, counted)
    return p, info, spec, None


def _silver_answer(p, info, spec, name: str, tool: str = "silver_notebook_draft") -> dict:
    from . import silver as _silver_mod
    text = _silver_mod.notebook_source(spec)
    target = f"schema {spec['silver_schema']}" if spec["source"]["schemas_enabled"] else f"tables prefixed {spec['silver_schema']}_"
    out = {"summary": p.summary().splitlines()[0] + f"; the notebook writes {len(spec['tables'])} silver table(s) to {target} "
                      f"in {info['item_name']}, and {_silver_mod.QUARANTINE}; the source tables are only read"
                      + (f"\n{_silver_mod.dedupe_note(spec)}" if _silver_mod.dedupe_note(spec) else ""),   # n208
           "steps": _silver_mod.steps(spec), "not_checked": spec["not_checked"],
           **({"not_deduplicated": _silver_mod.not_deduplicated(spec)} if _silver_mod.not_deduplicated(spec) else {}),
           **({"personal_data": {"columns": spec["personal"], "quarantine_masked": spec["mask_personal_data"],
                                 "note": "The silver tables keep every column; rows put in quarantine keep these columns as *** while the "
                                         "notebook's MASK_PERSONAL_DATA is True (show_personal_data=true sets it to False)."}} if spec["personal"] else {}),
           "notebook": {"name": name, "path": "notebook-content.py", "format": "fabricGitSource", "content": text},
           "run": ["Open the notebook in Fabric (it is attached to the lakehouse) and Run all, or add it to a pipeline or a schedule.",
                   f"Afterwards: {_silver_mod.QUARANTINE} lists every row left out with its table, rule and reason."
                   + (" The summary at the end says, per table whose key was guessed, that no duplicates were removed because the key "
                      "was not checked." if _silver_mod.not_deduplicated(spec) else ""),
                   "Run it again whenever the source changes: every silver table is rewritten from the source."],
           "note": ("Unit-tested: the steps run in Python on the shop seed with duplicates and broken references added, and the generated "
                    "notebook ran on a local PySpark 4.0.1 session against the same rows with the same result (26 October 2026). The notebook "
                    "it writes has not yet been run in Fabric. " + _tool_status.answer_note(tool))}
    if spec.get("fixes"):                                               # n155: exactly the accepted fixes, with their counts
        out["fixes"] = [{"id": f.get("id"), "type": f.get("type"), "table": f["table"], "finding": f["finding"],
                         "before": f["before"], "expected_after": c["expected_after"], "draft": f["draft"]}
                        for f, c in zip(spec["fixes"], _silver_mod.fix_counts(spec))]
        out["fixes_note"] = ("Counted again now with validate_plan's queries (read-only). The notebook applies exactly these fixes, "
                             "puts every row it removes in krusgraph_quarantine and prints a table of counts per fix at the end; a "
                             "decision still open stops it before anything is written. It has not run.")
    _keep_texts([out["notebook"]])                                      # LC1: only while the caretaker asks
    if len(json.dumps(out)) > MAX_RESULT_CHARS:
        out["notebook"].pop("content")
        out["notebook"]["omitted"] = (f"the notebook ({len(text)} characters) did not fit in one answer; pass tables=[...] for a few at a "
                                      "time, or create it with create_silver_notebook, which sends the whole notebook to Fabric")
    if info.get("target"):                                              # n201: where it writes, and how the source is read
        out["target"] = info["target"]
        out["summary"] = out["summary"].replace("; the source tables are only read", f"; the {info['read_from']['item_name']} tables are only read")
        out["layers_to"] = f"silver \u2192 {info['item_name']}"          # SM6: the dry run's one line
    return out


@mcp.tool(title="Draft a PySpark notebook that builds silver tables (nothing created)", annotations=RO)
@safe
def silver_notebook_draft(workspace: _p.Workspace, source: _p.Source, schema: _p.Schema = "dbo", silver_schema: _p.SilverSchema = "silver",
                          order_by: _p.OrderBy = None, keys: _p.Keys = None,
                          confirmed: _p.Confirmed = None, tables: _p.TablesOnly = None, show_personal_data: _p.ShowPersonalData = False,
                          fixes: _p.AcceptedFixes = None, ctx: Context = None) -> str:
    """Drafts a PySpark notebook writing silver Delta tables: one row per key unless the key is only guessed, references
    checked, broken rows to krusgraph_quarantine. Requires workspace and a lakehouse source. Returns JSON with the steps and the
    notebook source. Changes nothing. Errors: {error, kind, hint}."""
    p, info, spec, refusal = _silver(workspace, source, schema, silver_schema, order_by, keys, confirmed, tables, ctx, show_personal_data, fixes)
    if refusal:
        return refusal
    return json.dumps(_silver_answer(p, info, spec, f"silver_{_multi_schema.slug(schema)}"), indent=2)


@mcp.tool(title="Create or update the silver-tables notebook in Fabric (dry run by default)", annotations=WRITE, confirm=True)   # FOLLOW1
@safe
def create_silver_notebook(workspace: _p.Workspace, source: _p.Source, name: _p.SilverName, schema: _p.Schema = "dbo", silver_schema: _p.SilverSchema = "silver",
                           order_by: _p.OrderBy = None, keys: _p.Keys = None,
                           confirmed: _p.Confirmed = None, tables: _p.TablesOnly = None, show_personal_data: _p.ShowPersonalData = False,
                           fixes: _p.AcceptedFixes = None, dry_run: _p.DryRun = True, target_lakehouse: _p.TargetLakehouse = "",
                           ctx: Context = None) -> str:
    """Creates a Fabric notebook item with silver_notebook_draft's notebook, attached to the lakehouse, or updates the
    notebook of that name in place. Requires workspace, a lakehouse source and name; Notebook.ReadWrite.All or
    Item.ReadWrite.All and Contributor. Returns JSON with the notebook and the REST call; with dry_run=false also
    the result, or kind consent. Changes Fabric only with dry_run=false: the notebook's content is replaced, no item
    is deleted, and nothing runs; when run, it writes only in silver_schema. Errors: {error, kind, hint}."""
    from . import notebook as _notebook
    from .deploy import create_item_with_definition
    p, info, spec, refusal = _silver(workspace, source, schema, silver_schema, order_by, keys, confirmed, tables, ctx, show_personal_data, fixes,
                                     target_lakehouse)
    if refusal:
        return refusal
    _tool_result.create_step(_tool_result.PLAN_READ)         # FOLLOW1: a no-op unless KRUSGRAPH_PROGRESS and a token
    out = _silver_answer(p, info, spec, name, "create_silver_notebook")
    out["dry_run"] = dry_run
    out["rest"] = {"method": "POST", "url": f"{FABRIC}/v1/workspaces/{info['workspace_id']}/notebooks",
                   "update": f"{FABRIC}/v1/workspaces/{info['workspace_id']}/notebooks/{{id}}/updateDefinition",
                   "delegated_scope": NOTEBOOK_SCOPE, "workspace_role": "Contributor", "parts": ["notebook-content.py", ".platform"],
                   "spec": NOTEBOOK_SPEC}
    _tool_result.create_step(_tool_result.DEFINITION_BUILT)  # FOLLOW1
    from . import silver as _silver_mod
    body = _notebook.envelope(name, _silver_mod.notebook_source(spec), f"Silver tables for {(info.get('read_from') or {}).get('item_name') or info['item_name']}.{schema}, generated by Krusgraph from the plan")
    if dry_run:
        _confirm_writes.unshown("body", body)        # HASHGAP1: the whole notebook, also when the answer leaves it out
        return json.dumps(out, indent=2)
    out.get("notebook", {}).pop("content", None)                                  # sent to Fabric; the answer keeps the steps
    _tool_result.create_step(_tool_result.SENDING)
    result = create_item_with_definition("notebooks", "Notebook", body, info["workspace_id"], token_provider=lambda: auth.fabric(ctx))
    return _finish_create(out, result, NOTEBOOK_SCOPE, f"creating the notebook {name!r}")


MLV_REFRESH = {"run_now": "POST /v1/workspaces/{workspaceId}/lakehouses/{lakehouseId}/jobs/refreshMaterializedLakeViews/instances",
               "run_now_scope": "Lakehouse.Execute.All or Item.Execute.All",
               "schedule": "POST /v1/workspaces/{workspaceId}/lakehouses/{lakehouseId}/jobs/refreshMaterializedLakeViews/schedules",
               "schedule_scope": "(Lakehouse.Execute.All or Item.Execute.All) and (Lakehouse.ReadWrite.All or Item.ReadWrite.All)",
               "portal": "Lakehouse -> Materialized lake views -> Manage -> Manage schedules -> New schedule",
               "spec": "fabric-rest-api-specs a96c37a lakehouse/swagger.json (one active refresh schedule per lineage, at most 20 per lakehouse); "
                       "MicrosoftDocs/fabric-docs a2de7f9 data-engineering/materialized-lake-views/schedule-lineage-run.md"}


def _schemas_only(info: dict) -> str | None:
    if info.get("schemas_enabled"):
        return None
    return json.dumps({
        "error": f"materialized lake views need a lakehouse created with schemas; {info.get('item_name')!r} has none.",
        "kind": "unsupported",
        "hint": "Create a lakehouse with Lakehouse schemas, add the tables to it as shortcuts and plan that lakehouse; or T-SQL views with create_views "
                "for T-SQL views on the SQL analytics endpoint, which needs no schemas."}, indent=2)


def _gold_possible(og: dict | None, info: dict) -> tuple[dict | None, str]:
    """LS1 (C-14): a build's gold views (MODEL_ON_GOLD) go into the source lakehouse unless the build names a lakehouse
    for them. A lakehouse created without schemas cannot hold materialized lake views, so there the model reads the
    source tables instead of failing with the gold views' refusal. (og, "") when gold can be built; (None, why) when not."""
    if not og or og.get("target_lakehouse") or og.get("gold_lakehouse"):
        return og, ""
    if info.get("item_kind", "Lakehouse") != "Lakehouse" or info.get("schemas_enabled", True):
        return og, ""
    return None, (f"{info.get('item_name')!r} was created without schemas, so it cannot hold the build's gold views "
                  "(materialized lake views need Lakehouse schemas); the model reads the source tables instead.")


def _gold(workspace, source, schema, silver_schema, gold_schema, keys, confirmed, tables, show_personal_data, ctx,
          target_lakehouse="", gold_lakehouse=""):
    from . import gold as _gold_mod
    p, info = _source_inputs(workspace, source, schema, keys, confirmed, ctx)
    schema = p.schema.schema                                   # n175: the name the metadata returns
    info, refusal = _write_info(info, "The gold views", ctx, target_lakehouse)   # n201, SM6
    if not refusal:
        silver_at = info
        info, refusal = _gold_info(info, gold_lakehouse, ctx)                     # SM6: the gold lakehouse
        if info is not None and (info is not silver_at or silver_at.get("target")):
            info = {**info, "layers_to": layers_line(silver_at, info)}
    if refusal:
        return None, None, None, refusal
    refusal = _schemas_only(info)
    if refusal:
        return None, None, None, refusal
    spec = _gold_mod.spec(p, info, silver_schema, gold_schema, tables, show_personal_data,
                          dimensions=MODEL_ON_GOLD.get() is not None)          # DPM1: the star schema the model reads
    return p, info, _with_shared(spec, p), None


def shared_customer_spec(p, gold_schema: str = "gold") -> dict | None:
    """MLC2: the shared customer this build makes (cross_match.build_spec) from the accepted links the Krusgraph item's
    build handed over (SHARED_CUSTOMER), on a plan over several schemas; None without an accepted link whose two
    systems both have a customer master in this plan."""
    got = SHARED_CUSTOMER.get()
    if not got or not _multi_schema.is_multi(p.schema.schema):
        return None
    from . import cross_match as _X
    s = _X.dotted(p.schema)
    have = _X.sides(s)
    acc = [m for m in _X.accepted(got.get("matches")) if m["from"]["schema"] in have and m["to"]["schema"] in have]
    if not acc:
        return None
    from . import gold_keys as _gk                         # M3KEY1: the re-keyed order tables carry silver's combined columns
    combined = _gk.carried(p)
    if combined:
        got["combined"] = combined                         # the build's own dry run (shared_dry_run) shows the same SQL
    return _X.build_spec(acc, s, gold_schema, combined=combined)


def shared_concepts_spec(p, gold_schema: str = "gold") -> list[dict] | None:
    """XL1: the shared products and suppliers this build makes (concept_masters.build_specs) from the accepted matches
    the Krusgraph item's build handed over (SHARED_CUSTOMER's concept_matches), with KRUSGRAPH_CONCEPT_MASTERS on and on
    a plan over several schemas; None otherwise."""
    from . import concept_masters as _CM
    got = SHARED_CUSTOMER.get()
    if not got or not got.get("concept_matches") or not _CM.on() or not _multi_schema.is_multi(p.schema.schema):
        return None
    from . import cross_match as _X
    return _CM.build_specs(got["concept_matches"], _X.dotted(p.schema), gold_schema) or None


def _ontology_shared(shared: dict | None, concepts: list[dict] | None) -> dict | None:
    """XL1: what ontology_parts reads as `shared`: the shared customer's spec as it is, with the shared products' and
    suppliers' specs under "concepts" when there are any."""
    return {**(shared or {}), "concepts": concepts} if concepts else shared


def _shared_gold_schema() -> str:
    return (SHARED_CUSTOMER.get() or {}).get("gold_schema") or "gold"


def _X_and(words: list[str]) -> str:
    from . import cross_match as _X
    return _X.and_list(words)


def _shared_said(sc: dict, kind: str) -> dict:
    """MLC2: what an output's answer says about the shared customer it builds on (names, never a row value)."""
    from . import cross_match as _X
    who = _X.and_list([sc["names"].get(x, x) for x in sc["systems"]])
    words = {"ontology": (f"Customer across {who}, bound to {sc['gold_schema']}.dim_customer; each order table is bound to "
                          f"its re-keyed gold table and related to Customer."),
             "model": (f"dim_customer across {who}; each re-keyed order table related to it only, never to another order "
                       "table."),
             "gold": (f"Builds the customer across {who} after the views: {', '.join(sc['tables'])}; its checks fail the run.")}
    return {"line": words[kind], "links": list(sc["links"]), "survivorship": sc["survivorship"]["line"],
            "never_joined": list(sc["never_joined"])}


def _with_shared(spec: dict, p) -> dict:
    """MLC2: the gold spec with the shared customer in it (gold.cells builds it after the views), else as it was. DL1:
    with the accepted document links' bridges too (gold.link_cells, after the shared customer)."""
    sc = shared_customer_spec(p, spec["gold_schema"])
    out = {**spec, "shared_customer": sc} if sc else spec
    cs = shared_concepts_spec(p, spec["gold_schema"])                  # XL1: the shared product and supplier
    out = {**out, "shared_concepts": cs} if cs else out
    dl = document_links_spec(p, spec["gold_schema"])
    out = {**out, "document_links": dl} if dl else out
    xp = cross_products_spec(p, sc, dl, spec["gold_schema"])           # XDP1: only with KRUSGRAPH_CROSS_PRODUCTS
    return {**out, "cross_products": xp} if xp else out


def cross_products_spec(p, sc: dict | None, dl: dict | None, gold_schema: str = "gold") -> dict | None:
    """XDP1: the two data products across systems (cross_products.build_spec) over the shared customer and the bridges
    this build makes; None with KRUSGRAPH_CROSS_PRODUCTS off or without a shared customer."""
    from . import cross_products as _xp
    if not _xp.on() or not sc:
        return None
    from . import cross_match as _X
    return _xp.build_spec(sc, dl, _X.dotted(p.schema), gold_schema)


def _cross_products_agent(p) -> str:
    """XDP1: the data agent's section on the two products (which measures must not be added, row link or same
    customer and period); '' with the switch off or without a shared customer in this build."""
    from . import cross_products as _xp
    if not _xp.on():
        return ""
    gold_schema = _shared_gold_schema()
    sc = shared_customer_spec(p, gold_schema)
    dl = document_links_spec(p, gold_schema)
    xp = cross_products_spec(p, sc, dl, gold_schema)
    counts = {n: (m.get("counts") or {}) for n, m in zip((dl or {}).get("tables", []),
                                                         _accepted_links_for(dl, (DOCUMENT_LINKS.get() or {}).get("links")))}
    return _xp.agent_text(xp, counts)


def _accepted_links_for(dl: dict | None, links) -> list[dict]:
    """The accepted document links in the order of the bridges dl builds (their counts, as the person accepted them)."""
    by_id = {m.get("id"): m for m in links or [] if isinstance(m, dict)}
    return [by_id.get(i, {}) for i in (dl or {}).get("links", [])]


def _cross_products_said(xp: dict) -> dict:
    """XDP1: what the gold answer says about the two products (names and the rules, never a row value)."""
    from . import cross_products as _xp
    dl_links = (DOCUMENT_LINKS.get() or {}).get("links")
    by_id = {m.get("id"): m for m in dl_links or [] if isinstance(m, dict)}
    w = _xp.said(xp, {b["table"]: (by_id.get(b.get("id")) or {}).get("counts") or {} for b in xp.get("bridges", [])})
    return {"builds": [f"{xp['gold_schema']}.{t}" for t in xp["tables"]], **w}


def document_links_spec(p, gold_schema: str = "gold") -> dict | None:
    """DL1: the bridges this build makes (document_links.build_spec) from the accepted document links the Krusgraph
    item's build handed over (DOCUMENT_LINKS), on a plan over several schemas; None without an accepted link whose two
    tables are both in this plan."""
    got = DOCUMENT_LINKS.get()
    if not got or not _multi_schema.is_multi(p.schema.schema):
        return None
    from . import cross_match as _X, document_links as _DL
    s = _X.dotted(p.schema)
    acc = [m for m in _DL.accepted(got.get("links")) if m["from"]["table"] in s.tables and m["to"]["table"] in s.tables]
    return _DL.build_spec(acc, gold_schema) if acc else None


def _prediction_tables(ginfo: dict, gold_schema: str, ctx) -> list[dict]:
    """AA1: the tables in the gold schema that an Advanced analytics predictions notebook wrote (advanced_stages.
    prediction_kind, by their columns), read from the lakehouse's metadata as the signed-in user, the same read as any
    plan. Empty when there is none, or when the read fails: then the model is drafted without them, as before."""
    from . import advanced_stages as _aa
    try:
        s, execute = _connected(ginfo["workspace_id"], ginfo.get("item_id") or ginfo["item_name"], gold_schema, ctx)
    except Exception:                                              # noqa: BLE001 - no gold schema yet, or not readable: none
        return []
    try:
        return [{"table": t.name, "columns": [{"name": c.name, "type": c.data_type} for c in t.columns]}
                for t in s if _aa.prediction_kind([c.name for c in t.columns])]
    finally:
        getattr(execute, "close", lambda: None)()


def checked_validation(p) -> dict | None:
    """DPM1: the build's row check (Plan.checked_keys with how=rows) as validate_plan's `keys`, for the model on gold's
    rule that it relates only onto a key the rows showed unique. None when no key was checked against the rows."""
    rows = {t: k for t, k in (getattr(p, "checked_keys", None) or {}).items() if k.get("how") == "rows"}
    if not rows:
        return None
    return {"keys": [{"table": t, "columns": list(k["columns"]), "verdict": "unique (Check against the rows)",
                      "rows": k.get("rows"), "distinct": k.get("distinct"), "nulls": 0} for t, k in rows.items()]}


def _gold_answer(p, info, spec, name: str, tool: str = "gold_views_draft") -> dict:
    from . import gold as _gold_mod, privacy as _privacy
    text = _gold_mod.notebook_source(spec)
    statements = _gold_mod.statements(spec)
    out = {"summary": p.summary().splitlines()[0] + f"; {len(spec['views'])} materialized lake view(s) in {spec['gold_schema']} over the "
                      f"silver tables in {spec['silver_schema']} of {spec.get('silver_lakehouse') or info['item_name']}"
                      + (f", written to {info['item_name']}" if spec.get("silver_lakehouse") else "")
                      + (f", and the SAP process flow view {spec['sap_flow']['name']} (one row per order item)" if spec.get("sap_flow") else "")
                      + (f"; no fact table, so {len(spec['entity_views'])} entity view(s) instead, one per table with a key" if spec.get("entity_views") else "")
                      + "; source and silver tables are only read",
           **({"no_fact": spec["no_fact"]} if spec.get("no_fact") else {}),          # GOLD2: why no fact view, and what changes it
           **({"renamed_views": _gold_mod.renamed_views(spec)} if _gold_mod.renamed_views(spec) else {}),   # NAMEFIX3: only on a collision
           **({"image_columns": spec["image_columns"]} if spec.get("image_columns") else {}),   # BIN2: only with the switch on
           **({"true_totals": spec["true_totals"]} if spec.get("true_totals") else {}),         # GOLDSUM1: only with the switch on
           **_left_out_proposed(p),                                                          # MK2: "Left out (proposed)"
           **({"layers_to": info["layers_to"]} if info.get("layers_to") else {}),                 # SM6
           **({"target": info["gold_target"]} if info.get("gold_target") else {}),
           "views": statements, "notebook": {"name": name, "path": "notebook-content.py", "format": "fabricGitSource", "content": text},
           "run": ["Run create_silver_notebook's notebook first: the gold views read its silver tables.",
                   "Open this notebook in Fabric (it is attached to the lakehouse, Fabric Runtime 1.3) and Run all; each cell creates or replaces "
                   "one view, after a guard that stops before any table it did not create.",
                   "Schedule the refresh in the lakehouse (Manage materialized lake views -> Manage schedules); the lineage view shows the "
                   "rows the key rule dropped, and the pipeline's check the rows the join rules (the WHERE) left out."
                   + (" Run the SQL in true_totals (counts) to see how many rows, and what amount, were kept without a link or left out."
                      if spec.get("true_totals") else "")],
           "refresh": MLV_REFRESH,
           "status": ("Materialized lake views are generally available (September 2026, fabric-docs whats-new.md); the data quality "
                      "constraints, optimal refresh and time-based schedules used here carry no preview label. REFRESH_HINT, event-triggered "
                      "schedules and the PySpark authoring API are preview and not used."),
           "note": ("Unit-tested: the SQL of every view runs as a SELECT with its rules on SQLite and on a local PySpark 4.0.1 over the silver "
                    "tables of the shop seed (open-source Spark has no CREATE MATERIALIZED LAKE VIEW, so the CREATE itself is checked against "
                    "the documented syntax); the views have not been created in a Fabric workspace. " + _tool_status.answer_note(tool))}
    pd = spec["personal_data"]
    if pd["omitted"] or pd["kept_for_joins"] or pd["shown"] and pd["flagged"]:
        notice = _privacy.notice(pd["flagged"], pd["shown"]) if pd["shown"] else (
            ("Left out of the views because the column name looks like personal data: "
             + ", ".join(sorted({f"{o['table']}.{o['column']} ({o['rule']})" for o in pd["omitted"]}))
             + f". Ask again with {_privacy.PARAMETER}=true to include them." if pd["omitted"] else "")
            + (" Kept although the name looks like personal data, because a view joins on it or it is a key: "
               + ", ".join(sorted({f"{k['table']}.{k['column']} ({k['rule']})" for k in pd["kept_for_joins"]})) + "." if pd["kept_for_joins"] else ""))
        out["personal_data"] = {"omitted": pd["omitted"], "kept_for_joins": pd["kept_for_joins"], "notice": notice.strip()}
    from . import code_lists as _code_lists
    if _code_lists.on() and (said := _code_lists.gold_warnings(spec, p)):    # XL4: names only, the SQL is unchanged
        out["currency_split"] = said
    _keep_texts([out["notebook"]])                                      # LC1: only while the caretaker asks
    if len(json.dumps(out)) > MAX_RESULT_CHARS:
        out["notebook"].pop("content")
        out["notebook"]["omitted"] = (f"the notebook ({len(text)} characters) did not fit in one answer; the views' SQL is above, and "
                                      "create_gold_views sends the whole notebook to Fabric")
    if info.get("target"):                                              # n201
        out["target"] = info["target"]
    return out


@mcp.tool(title="Draft gold views as materialized lake views (nothing created)", annotations=RO)
@safe
def gold_views_draft(workspace: _p.Workspace, source: _p.Source, schema: _p.Schema = "dbo", silver_schema: _p.SilverSchema = "silver", gold_schema: _p.GoldSchema = "gold",
                     keys: _p.Keys = None, confirmed: _p.Confirmed = None, tables: _p.TablesOnly = None,
                     show_personal_data: _p.ShowPersonalData = False, ctx: Context = None) -> str:
    """Drafts materialized lake views (Spark SQL) over the silver tables: one wide view per fact table in gold_schema,
    dimensions joined over many-to-one paths, the plan's keys and relationships as CHECK rules. Requires workspace
    and a lakehouse with schemas. Returns JSON with the SQL per view and the notebook that creates them. Changes
    nothing; create_gold_views creates the notebook. Errors: {error, kind, hint}."""
    p, info, spec, refusal = _gold(workspace, source, schema, silver_schema, gold_schema, keys, confirmed, tables, show_personal_data, ctx)
    if refusal:
        return refusal
    return _bounded(_gold_answer(p, info, spec, f"gold_{_multi_schema.slug(schema)}"), DRAFT_CHARS.get() or MAX_RESULT_CHARS)


@mcp.tool(title="Create or update the gold-views notebook in Fabric (dry run by default)", annotations=WRITE, confirm=True)   # FOLLOW1
@safe
def create_gold_views(workspace: _p.Workspace, source: _p.Source, name: _p.GoldName, schema: _p.Schema = "dbo", silver_schema: _p.SilverSchema = "silver", gold_schema: _p.GoldSchema = "gold",
                      keys: _p.Keys = None, confirmed: _p.Confirmed = None, tables: _p.TablesOnly = None,
                      show_personal_data: _p.ShowPersonalData = False, dry_run: _p.DryRun = True,
                      target_lakehouse: _p.TargetLakehouse = "", gold_lakehouse: _p.GoldLakehouse = "", ctx: Context = None) -> str:
    """Creates a Fabric notebook item with gold_views_draft's notebook, or updates the notebook of that name in place.
    Requires workspace, a lakehouse source with schemas and name; Notebook.ReadWrite.All or Item.ReadWrite.All and
    Contributor. Returns JSON with the views, the notebook and the REST call; with dry_run=false also the result.
    Changes Fabric only with dry_run=false: the notebook's content is replaced, no item is deleted, and nothing
    runs; when run, it stops before writing over a table it did not create. Errors: {error, kind, hint}."""
    from . import notebook as _notebook, gold as _gold_mod
    from .deploy import create_item_with_definition
    p, info, spec, refusal = _gold(workspace, source, schema, silver_schema, gold_schema, keys, confirmed, tables, show_personal_data, ctx,
                                   target_lakehouse, gold_lakehouse)
    if refusal:
        return refusal
    _tool_result.create_step(_tool_result.PLAN_READ)         # FOLLOW1: a no-op unless KRUSGRAPH_PROGRESS and a token
    out = _gold_answer(p, info, spec, name, "create_gold_views")
    out["dry_run"] = dry_run
    if spec.get("shared_customer"):                                # MLC2
        out["shared_customer"] = _shared_said(spec["shared_customer"], "gold")
    if spec.get("document_links"):                                 # DL1: the bridges, names only
        out["document_links"] = {"builds": [f"{spec['gold_schema']}.{t}" for t in spec["document_links"]["tables"]],
                                 "model": spec["document_links"]["model"]["line"]}
    if spec.get("cross_products"):                                 # XDP1: the two data products, names and rules only
        out["data_products"] = _cross_products_said(spec["cross_products"])
    out["rest"] = {"method": "POST", "url": f"{FABRIC}/v1/workspaces/{info['workspace_id']}/notebooks",
                   "update": f"{FABRIC}/v1/workspaces/{info['workspace_id']}/notebooks/{{id}}/updateDefinition",
                   "delegated_scope": NOTEBOOK_SCOPE, "workspace_role": "Contributor", "parts": ["notebook-content.py", ".platform"],
                   "spec": NOTEBOOK_SPEC}
    _tool_result.create_step(_tool_result.DEFINITION_BUILT)  # FOLLOW1
    if dry_run:
        _confirm_writes.unshown("gold", {"notebook": out.get("notebook"), "views": out.get("views")})   # FOLLOW1: before _bounded
        # HASHGAP1: _gold_answer has already left a long notebook's content out; the body has all of it
        _confirm_writes.unshown("body", _notebook.envelope(name, _gold_mod.notebook_source(spec),
                                                           gold_description(info, schema, spec["gold_schema"])))
        return _bounded(out, MAX_RESULT_CHARS)
    body = _notebook.envelope(name, _gold_mod.notebook_source(spec), gold_description(info, schema, spec["gold_schema"]))
    out.get("notebook", {}).pop("content", None)
    _tool_result.create_step(_tool_result.SENDING)
    result = create_item_with_definition("notebooks", "Notebook", body, info["workspace_id"], token_provider=lambda: auth.fabric(ctx))
    return _finish_create(out, result, NOTEBOOK_SCOPE, f"creating the notebook {name!r}")


PIPELINE_SCOPE = "DataPipeline.ReadWrite.All (or Item.ReadWrite.All)"
SCHEDULE_SCOPE = "DataPipeline.Execute.All (or Item.Execute.All) together with DataPipeline.ReadWrite.All (or Item.ReadWrite.All)"


def _monitor_inputs(workspace, source, schema, ctx):
    p, info = _source_inputs(workspace, source, schema, None, None, ctx)
    schema = p.schema.schema                                   # n175: the name the metadata returns
    refusal = _lakehouse_only(info, "The drift monitor")
    if refusal:
        return None, None, refusal
    source_id, source_type = source_for(info["workspace_id"], {"type": info["item_kind"], "id": info["item_id"]}, _headers(ctx))
    src = {k: info[k] for k in ("workspace_id", "item_id", "item_name", "schema", "schemas_enabled", "sql_db")}
    src.update(source_id=source_id, source_type=source_type)
    return p, src, None


def _check_at(at: str) -> None:
    import re as _re
    if not _re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", at or ""):
        from .infer import PlanInputError
        raise PlanInputError("at: the time of day as hh:mm, for example 02:00")


def _step_failed(out: dict, step: str, result: dict, scope: str, where: str) -> str:
    """One step of a several-item create failed: the steps before it stay in `result`, the error says which scope or
    what Fabric answered (the same mapping as _finish_create)."""
    answer = json.loads(_finish_create({}, result, scope, where))
    answer.pop("result", None)
    out.update(answer)
    out["result"][step] = {k: v for k, v in result.items() if k != "body"}
    return json.dumps(out, indent=2, default=str)


def _signed_in_address(ctx) -> str:
    """ALERT1: the signed-in user's own e-mail address from the checked sign-in token (preferred_username, else upn), for
    the drift monitor's e-mail; "" outside Entra mode or without one. Never logged."""
    if not getattr(auth, "entra", None):
        return ""
    tok = Auth._bearer(ctx)
    if not tok:
        return ""
    try:
        claims = auth.validator.validate(tok)
    except Exception:  # noqa: BLE001 - no address: the dry run says so
        return ""
    from . import monitor as _monitor
    return _monitor.signed_in_address(claims)


def _monitor_alert(alert_email, alert_connection, ctx) -> tuple[str, str, str]:
    """(to, where, connection) for the drift monitor's e-mail; the token is read only when alert_email is not given."""
    from . import monitor as _monitor
    connection = _monitor.check_connection(alert_connection)
    given = (alert_email or "").strip()
    to, where = _monitor.alert_recipients(given, "" if given else _signed_in_address(ctx))
    return to, where, connection


def _alert_guard(alert: tuple[str, str, str], ctx) -> tuple[dict, dict | None]:
    """SEC4c (KRUSGRAPH_ALERT_GUARD, off by default): what the dry run's alert block gets, and the refusal of a Create
    whose alert_email names an address outside the organisation; ({}, None) with the switch off."""
    from . import hardening_c as _hardening
    if not _hardening.alert_guard() or alert[1] != "given":
        return {}, None
    signed_in = _signed_in_address(ctx)
    return (_hardening.alert_block(alert[0], alert[1], signed_in),
            _hardening.refusal(alert[0], alert[1], signed_in))


def _monitor_answer(p, src: dict, name: str, at: str, time_zone: str, library_ref: str | None, tool: str = "drift_monitor_draft",
                    alert: tuple[str, str, str] = ("", "off", "")) -> dict:
    from . import monitor as _monitor, notebook as _notebook
    label = f"{src['item_name']}.{src['schema']}"
    to, where, connection = alert
    text = _notebook.fabric_source(_monitor.notebook_cells(src, library_ref),
                                   _notebook.notebook_metadata(src["workspace_id"], src["item_id"], src["item_name"]))
    first = _monitor.summary_text(label, _monitor.diff(None, _monitor.snapshot(p)))
    setup = _monitor.alert_setup(to, where, connection)
    webhook_step = ("Optional: open the pipeline, Parameters: set webhook_url's default value to a Teams workflow webhook "
                    "(\"When a Teams webhook request is received\") or a Power Automate HTTP trigger, to get the summary there too.")
    if setup["kind"] != "email":
        webhook_step = ("Open the pipeline, Parameters: set webhook_url's default value to a Teams workflow webhook "
                        "(\"When a Teams webhook request is received\") or a Power Automate HTTP trigger that sends an e-mail.")
    sends = (f"e-mails the changes to {to} (sent by your Fabric's Office 365 Outlook activity)" if setup["kind"] == "email"
             else "sends the changes to the webhook set on the pipeline")
    return {"summary": p.summary().splitlines()[0] + f"; every night at {at} ({time_zone}) the monitor compares {label}'s plan with "
                       f"the last saved one and {sends}",
            "notebook": {"name": name, "path": "notebook-content.py", "format": "fabricGitSource", "content": text},
            "pipeline": {"name": f"{name}_nightly", "path": "pipeline-content.json",
                         "content": _monitor.pipeline_content("<the notebook's id, filled in when it is created>", src["workspace_id"], label,
                                                              to, connection)},
            "schedule": _monitor.schedule_body(at, time_zone),
            "plans_table": _monitor.plans_table(bool(src["schemas_enabled"])).replace("`", ""),
            "alert": setup,
            "message_example": _monitor.teams_message(*first),
            "set_up_in_fabric": setup.get("set_up_in_fabric", []) + [
                                 webhook_step,
                                 "Open the Notebook activity once and check its Connection: if Fabric asks for one, choose your account or the "
                                 "workspace identity; the run reads the workspace's items with that identity.",
                                 "Run the pipeline once by hand: the first run saves the baseline plan and reports 'first run'."],
            "note": ("Unit-tested: the comparison, the message and the generated notebook and pipeline on the shop schema. The notebook "
                     "it writes has not yet been run in Fabric. " + _tool_status.answer_note(tool) + " " + _monitor.library_note(library_ref))}


@mcp.tool(title="Draft a nightly drift monitor: notebook, pipeline and schedule (nothing created)", annotations=RO)
@safe
def drift_monitor_draft(workspace: _p.Workspace, source: _p.Source, schema: _p.Schema = "dbo", name: _p.MonitorDraftName = "", at: _p.At = "02:00",
                        time_zone: _p.TimeZone = "W. Europe Standard Time", library_ref: _p.LibraryRef = None,
                        alert_email: _p.AlertEmail = "", ctx: Context = None) -> str:
    """Drafts a nightly Fabric notebook and pipeline that read the lakehouse schema, compare the plan with the last one
    saved in krusgraph.plans and e-mail the changes. Requires workspace and a lakehouse source. Returns the notebook,
    pipeline, schedule and alert. Changes nothing. Errors: {error, kind, hint}."""
    _check_at(at)
    alert = _monitor_alert(alert_email, None, ctx)
    p, src, refusal = _monitor_inputs(workspace, source, schema, ctx)
    if refusal:
        return refusal
    out = _monitor_answer(p, src, name or f"drift_monitor_{_multi_schema.slug(schema)}", at, time_zone, library_ref, alert=alert)
    out["alert"].update(_alert_guard(alert, ctx)[0])                 # SEC4c: KRUSGRAPH_ALERT_GUARD, off by default
    return _bounded(out, MAX_RESULT_CHARS)


@mcp.tool(title="Create or update the nightly drift monitor in Fabric (dry run by default)", annotations=WRITE, confirm=True)   # FOLLOW1
@safe
@_lifecycle("drift_monitor")
def create_drift_monitor(workspace: _p.Workspace, source: _p.Source, name: _p.MonitorName, schema: _p.Schema = "dbo", at: _p.At = "02:00",
                         time_zone: _p.TimeZone = "W. Europe Standard Time", library_ref: _p.LibraryRef = None, schedule: _p.Schedule = False,
                         dry_run: _p.DryRun = True, health_model: _p.HealthModel = False, product: _p.HealthProduct = "",
                         plan_id: _p.HealthPlanId = "", alert_email: _p.AlertEmail = "", alert_connection: _p.AlertConnection = None,
                         ctx: Context = None) -> str:
    """Creates drift_monitor_draft's notebook and pipeline, or updates the items of those names in place; with
    schedule=true also adds a daily schedule unless one at that time exists. Requires workspace, a lakehouse source and
    name; Notebook.ReadWrite.All and DataPipeline.ReadWrite.All (or Item.ReadWrite.All), and Contributor. schedule is
    false by default: the schedule needs DataPipeline.Execute.All, opt-in on the hosted app. health_model=true builds
    instead a Direct Lake semantic model and a one-page report on the lakehouse's krusgraph.health table for one data
    product (SemanticModel.ReadWrite.All and Report.ReadWrite.All, or Item.ReadWrite.All). Returns JSON with the items and REST calls; with dry_run=false also each step's result. Changes
    Fabric only with dry_run=false: the items' definitions are replaced, existing schedules are kept, nothing is
    deleted, no secret is written and no e-mail is sent (the pipeline's Outlook activity e-mails alert_email, by
    default your own address, only when a run finds changes). New items carry Krusgraph's plan marker in their
    description. Errors: {error, kind, hint}."""
    import requests as _requests
    from . import monitor as _monitor, notebook as _notebook
    from .deploy import create_item_with_definition
    if health_model:                                           # HL1 (P-30 step 1): the health model and report
        return _health_model_create(workspace, source, name, schema, product, plan_id, dry_run, ctx)
    _check_at(at)
    alert = _monitor_alert(alert_email, alert_connection, ctx)
    p, src, refusal = _monitor_inputs(workspace, source, schema, ctx)
    if refusal:
        return refusal
    _tool_result.create_step(_tool_result.PLAN_READ)         # FOLLOW1: a no-op unless KRUSGRAPH_PROGRESS and a token
    out = _monitor_answer(p, src, name, at, time_zone, library_ref, "create_drift_monitor", alert=alert)
    guard, refused = _alert_guard(alert, ctx)                        # SEC4c: KRUSGRAPH_ALERT_GUARD, off by default
    out["alert"].update(guard)
    ws = src["workspace_id"]
    out["dry_run"] = dry_run
    out["rest"] = [{"step": "notebook", "method": "POST", "url": f"{FABRIC}/v1/workspaces/{ws}/notebooks", "or_update": ".../notebooks/{id}/updateDefinition",
                    "delegated_scope": NOTEBOOK_SCOPE},
                   {"step": "pipeline", "method": "POST", "url": f"{FABRIC}/v1/workspaces/{ws}/dataPipelines", "or_update": ".../dataPipelines/{id}/updateDefinition",
                    "delegated_scope": PIPELINE_SCOPE},
                   {"step": "schedule", "method": "POST", "url": f"{FABRIC}/v1/workspaces/{ws}/dataPipelines/{{id}}/jobs/execute/schedules",
                    "delegated_scope": SCHEDULE_SCOPE, "skipped_when": "schedule=false, or a daily schedule at the same time exists"}]
    out["spec"] = ("microsoft/fabric-rest-api-specs a96c37a: notebook/swagger.json Items_CreateNotebook; dataPipeline/swagger.json "
                   "Items_CreateDataPipeline, Items_UpdateDataPipelineDefinition, BackgroundJobs_ScheduleExecute (at most 20 schedules per "
                   "pipeline); common/job_scheduling.json DailyScheduleConfig; read 26 October 2026")
    _tool_result.create_step(_tool_result.DEFINITION_BUILT)  # FOLLOW1
    if dry_run:
        _confirm_writes.unshown("monitor", {"notebook": out.get("notebook"), "pipeline": out.get("pipeline")})   # FOLLOW1
        _confirm_writes.unshown("description", _marked(f"Krusgraph drift monitor for {src['item_name']}.{schema}", p, schema))   # HASHGAP1
        return _bounded(out, MAX_RESULT_CHARS)
    if refused:                                                      # SEC4c: an address outside the organisation
        return json.dumps(refused, indent=2)
    label = f"{src['item_name']}.{schema}"
    # LIVE-A: the plan marker in both items' descriptions, as every other built item carries it, so leftovers and retire
    # know Krusgraph built them. Only a new item gets it: an update in place replaces the definition, not the description.
    described = _marked(f"Krusgraph drift monitor for {label}", p, schema)
    token = lambda: auth.fabric(ctx)  # noqa: E731
    out["notebook"].pop("content", None)
    out["result"] = {}
    _tool_result.create_step(_tool_result.SENDING)           # FOLLOW1
    nb = create_item_with_definition("notebooks", "Notebook", _notebook.envelope(name, _notebook.fabric_source(
        _monitor.notebook_cells(src, library_ref), _notebook.notebook_metadata(ws, src["item_id"], src["item_name"])),
        described), ws, token_provider=token)
    out["result"]["notebook"] = {k: v for k, v in nb.items() if k != "body"}
    if nb.get("status") != "Succeeded":
        return _step_failed(out, "notebook", nb, NOTEBOOK_SCOPE, f"creating the notebook {name!r}")
    content = _monitor.pipeline_content(nb["id"], ws, label, alert[0], alert[2])
    out["pipeline"]["content"] = content
    pl = create_item_with_definition("dataPipelines", "DataPipeline", _notebook.pipeline_envelope(f"{name}_nightly", content,
                                     described), ws, token_provider=token)
    out["result"]["pipeline"] = {k: v for k, v in pl.items() if k != "body"}
    if pl.get("status") != "Succeeded":
        return _step_failed(out, "pipeline", pl, PIPELINE_SCOPE, f"creating the pipeline {name + '_nightly'!r}")
    if not schedule:
        out["result"]["schedule"] = {"status": "Skipped", "why": "schedule=false (the default: a schedule needs DataPipeline.Execute.All, "
                                                                 "opt-in on the hosted app); schedule the pipeline in Fabric, or pass schedule=true"}
    else:
        headers = _headers(ctx)
        url = f"{FABRIC}/v1/workspaces/{ws}/dataPipelines/{pl['id']}/jobs/execute/schedules"
        r = _requests.get(url, headers=headers, timeout=30)
        if getattr(r, "status_code", 0) != 200:
            # review L2: without the listing a schedule at that time may exist; adding one would make a duplicate
            return _step_failed(out, "schedule", {"status": "Failed", "http": getattr(r, "status_code", 0), "body": getattr(r, "text", "")},
                                SCHEDULE_SCOPE, f"listing the schedules of the pipeline {name + '_nightly'!r} (nothing was added)")
        body = r.json() or {}
        existing = list(body.get("value") or [])
        nxt, pages = _next_page(body, url), 1          # LIVE-A: List Execute Schedules is paged; read every page
        while nxt and pages < 5:
            r = _requests.get(nxt, headers=headers, timeout=30)
            if getattr(r, "status_code", 0) != 200:
                return _step_failed(out, "schedule", {"status": "Failed", "http": getattr(r, "status_code", 0), "body": getattr(r, "text", "")},
                                    SCHEDULE_SCOPE, f"listing the schedules of the pipeline {name + '_nightly'!r} (nothing was added)")
            body = r.json() or {}
            existing += list(body.get("value") or [])
            nxt, pages = _next_page(body, nxt), pages + 1
        same = [x for x in existing if (x.get("configuration") or {}).get("type") == "Daily" and at in ((x.get("configuration") or {}).get("times") or [])]
        if same:
            out["result"]["schedule"] = {"status": "Succeeded", "mode": "kept", "id": same[0].get("id"),
                                         "why": f"a daily schedule at {at} exists; {len(existing)} schedule(s) left as they are"}
        else:
            r = _requests.post(url, headers=headers, json=out["schedule"], timeout=30)
            status = getattr(r, "status_code", 0)
            if status not in (200, 201):
                return _step_failed(out, "schedule", {"status": "Failed", "http": status, "body": getattr(r, "text", "")}, SCHEDULE_SCOPE,
                                    f"scheduling the pipeline {name + '_nightly'!r}")
            body = r.json() if getattr(r, "text", "") else {}
            out["result"]["schedule"] = {"status": "Succeeded", "mode": "created", "id": (body or {}).get("id")}
    out["result"]["status"] = "Succeeded"
    _tool_result.create_step(_tool_result.ANSWERED)          # FOLLOW1
    return json.dumps(out, indent=2, default=str)


def _health_model_create(workspace, source, name: str, schema: str, product: str, plan_id: str, dry_run: bool, ctx) -> str:
    """HL1 (backlog P-30 step 1): create_drift_monitor(health_model=true). A Direct Lake semantic model on the
    lakehouse's health table and a one-page report on it, for one data product (health_model.py). The plan id is the
    one given, else the plan of source and schema (pipeline.plan_mark_of, as create_pipeline records it without keys or
    confirmed). Nothing is created without dry_run=false; nothing is deleted."""
    from . import health_model as _hm, pipeline as _pipeline
    from .deploy import create_item_with_definition
    from .infer import PlanInputError
    if (plan_id or "").strip():
        try:
            plan_id = _hm.check_plan_id(plan_id)
        except ValueError as e:
            raise PlanInputError(str(e)) from None
        headers = _headers(ctx)
        ws = _workspace_id(workspace, headers)
        item = _resolve_source(ws, source, headers)
        info = dict(workspace_id=ws, item_name=item.get("displayName") or source, item_kind=item.get("type", "Lakehouse"),
                    sql_endpoint=item.get("sql_host") or "", sql_db=item.get("sql_db") or item.get("displayName") or source,
                    schemas_enabled=item.get("schemas_enabled", True))
        plan_from = "given"
    else:
        p, info = _source_inputs(workspace, source, schema, None, None, ctx)
        schema = p.schema.schema
        plan_id = _pipeline.plan_mark_of(p)["plan_id"]
        plan_from = (f"the plan of {info['item_name']}.{schema} without keys or confirmed, as create_pipeline records it; pass "
                     "plan_id (create_pipeline's health.plan_id) when the pipeline was made with keys or confirmed")
    if info.get("item_kind") != "Lakehouse":
        return json.dumps({"error": f"The health table is written by Krusgraph's notebooks into a lakehouse; {info.get('item_name')!r} is a "
                                    f"{info.get('item_kind')}.", "kind": "unsupported",
                           "hint": "Name the lakehouse the pipeline writes to (for a mirrored source, its target lakehouse)."}, indent=2)
    product = (product or "").strip() or schema
    ws = info["workspace_id"]
    n = _hm.names(name)
    model = _hm.draft(info, n["model"], product, plan_id)
    description = _hm.MODEL_DESCRIPTION.format(product=product, plan_id=plan_id)[:256]
    placeholder = "<the model's id, filled in when it is created>"
    drawn = _hm.report_parts(placeholder, n["model"], plan_id, product)
    out = {"dry_run": dry_run, "health_model": True, "product": product, "plan_id": plan_id, "plan_id_from": plan_from,
           "summary": (f"A Direct Lake semantic model {n['model']} on {model['summary']['reads']} in {info['item_name']} and a one-page "
                       f"report {n['report']}: the proven rules of {product} by check run, orphan rows by relationship, doubled "
                       "totals and the last check"),
           "semantic_model": {"name": n["model"], "summary": model["summary"], "parts": model["parts"]},
           "report": {"name": n["report"], "pages": 1, "visuals": drawn["visuals"], "bound_to": n["model"]},
           "rest": [{"step": "semantic_model", "method": "POST", "url": f"{FABRIC}/v1/workspaces/{ws}/semanticModels",
                     "or_update": ".../semanticModels/{id}/updateDefinition", "delegated_scope": MODEL_READ_SCOPE},
                    {"step": "report", "method": "POST", "url": f"{FABRIC}/v1/workspaces/{ws}/{_report.ROUTE}",
                     "or_update": ".../reports/{id}/updateDefinition", "delegated_scope": _report.SCOPE}],
           "set_up_in_fabric": ["The model reads the health table, which exists after the pipeline's first run (create_pipeline) or "
                                "the daily rules notebook's first run; until then the model has nothing to show.",
                                "Open the report in the workspace; the page reads the table through Direct Lake, no refresh schedule "
                                "is needed for new rows."],
           "status": _hm.STATUS,
           "note": "Without the permission the create answers kind=consent naming it, see docs/SCOPES.md. "
                   + _tool_status.answer_note("create_drift_monitor")}
    if dry_run:
        out["report"]["parts"] = drawn["parts"]
        _confirm_writes.unshown("health", {"model": model["parts"], "description": description, "report": drawn["parts"]})   # HASHGAP1
        return _bounded(out, MAX_RESULT_CHARS)
    token = lambda: auth.fabric(ctx)  # noqa: E731
    out["result"] = {}
    out["semantic_model"].pop("parts", None)
    sm = _create_semantic_model(_semantic_model.envelope(model["parts"], n["model"], description), ws, token_provider=token)
    out["result"]["semantic_model"] = {k: v for k, v in sm.items() if k != "body"}
    if sm.get("status") != "Succeeded":
        return _step_failed(out, "semantic_model", sm, MODEL_READ_SCOPE, f"creating the semantic model {n['model']!r}")
    drawn = _hm.report_parts(sm["id"], n["model"], plan_id, product)
    body = _report.definition_payload(n["report"], drawn["parts"], _report.description_for(n["model"]))
    rp = create_item_with_definition(_report.ROUTE, _report.ITEM_TYPE, body, ws, token_provider=token)
    out["result"]["report"] = {k: v for k, v in rp.items() if k != "body"}
    if rp.get("status") != "Succeeded":
        return _step_failed(out, "report", rp, _report.SCOPE, f"creating the report {n['report']!r}")
    out["result"]["status"] = "Succeeded"
    return json.dumps(out, indent=2, default=str)


PIPELINE_SPEC = ("microsoft/fabric-rest-api-specs a96c37a: notebook/swagger.json Items_CreateNotebook, Items_UpdateNotebookDefinition; "
                 "dataPipeline/swagger.json Items_CreateDataPipeline, Items_UpdateDataPipelineDefinition; read 26 October 2026, the "
                 "calls create_silver_notebook, create_gold_views and create_drift_monitor make. Not called: jobs/instances (run) and "
                 "jobs/execute/schedules (schedule)")


def gold_description(info: dict, schema: str, gold_schema: str) -> str:
    """W2 (the founder, 23 November 2026: the gold notebook named the build lakehouse with the
    source's schema): where the views go and what they are built from, in one line."""
    src = info.get("read_from") or {}
    source = f"{src.get('item_name') or info['item_name']}.{src.get('schema') or schema}"
    return f"Gold views in {info['item_name']}.{gold_schema}, from {source}, generated by Krusgraph from the plan"


def _pipeline_build(p, info: dict, schema: str, silver_schema: str, gold_schema: str, tables, show_personal_data: bool,
                    name: str, silver_name: str, gold_name: str, schedule: dict | None = None, gold_info: dict | None = None,
                    changes: dict | None = None) -> dict:
    """create_pipeline's items, the same as export_item_definitions(items=["pipeline"]) builds them (n110): the silver and
    gold notebooks of the drafts, the check notebook, and the pipeline's label; nothing is sent. LFD6: `changes` (a
    change list, changes.apply's ok answer) goes to the silver and gold drafts, as apply_change builds them; None (every
    creating tool) builds them as before."""
    from . import silver as _silver_mod, gold as _gold_mod, pipeline as _pipeline
    from .infer import PlanInputError
    label = f"{(info.get('read_from') or {}).get('item_name') or info['item_name']}.{schema}"   # n201: the source, not the target
    silver_name, gold_name, check = silver_name or f"silver_{_multi_schema.slug(schema)}", gold_name or f"gold_{_multi_schema.slug(schema)}", f"{name}_check"
    if len({silver_name, gold_name, check}) < 3:
        raise PlanInputError("silver_name, gold_name and <name>_check must be three different notebook names")
    gi = gold_info or info                                     # SM6: the gold views and the check in the gold lakehouse
    kw = {"changes": changes} if changes is not None else {}                 # LFD6: apply_change's change list
    silver_spec = _silver_mod.spec(p, info, silver_schema, None, tables, show_personal_data, **kw)
    # W2 (the founder's Create of 23 November 2026: gold held only the three fact views, the model read six gold views and its
    # refresh failed): in a build whose semantic model reads gold (MODEL_ON_GOLD), the pipeline's gold notebook is the same
    # notebook create_gold_views writes, dimension views included. Before, this spec had no dimensions, so the pipeline step
    # (after the gold views step, same notebook name) replaced the notebook with the fact views only.
    gold_spec = _with_shared(_gold_mod.spec(p, gi, silver_schema, gold_schema, None, show_personal_data, within=tables,
                                            dimensions=MODEL_ON_GOLD.get() is not None, **kw), p)   # MLC2
    # n200: the plan the outputs are built from (the item's review, handed over by the Create; else the plan's own id),
    # for the health rows and the drift step, which becomes the silver notebook's first cell in the pipeline
    from . import health as _health
    mark = (PIPELINE_JOBS.get() or {}).get("plan") or _pipeline.plan_mark_of(p)
    check_spec = _pipeline.check_spec(p, silver_spec, gold_spec, mark, schedule)
    if gold_spec.get("silver_lakehouse"):                      # SM6: the check reads silver in its own lakehouse
        check_spec = {**check_spec, "silver_schema": f"{gold_spec['silver_lakehouse']}.{check_spec['silver_schema']}"}
    silver_spec = {**silver_spec, "drift": _health.drift_spec(p, silver_spec, gold_spec, mark)}
    notebooks = [
        {"step": _pipeline.STEPS[0], "name": silver_name, "content": _silver_mod.notebook_source(silver_spec),
         "description": f"Silver tables for {label}, generated by Krusgraph from the plan"},
        {"step": _pipeline.STEPS[1], "name": gold_name, "content": _gold_mod.notebook_source(gold_spec),
         "description": gold_description({**gi, "read_from": info.get("read_from") or {"item_name": info["item_name"], "schema": schema}},
                                         schema, gold_spec["gold_schema"])},
        {"step": _pipeline.STEPS[2], "name": check,
         "content": _pipeline.check_source(check_spec, label, gi["workspace_id"], gi["item_id"], gi["item_name"]),
         "description": f"Krusgraph check after the gold views for {label}"}]
    return {"label": label, "notebooks": notebooks, "names": (silver_name, gold_name, check), "silver_spec": silver_spec,
            "check_spec": check_spec, **({"shared_customer": gold_spec["shared_customer"]} if gold_spec.get("shared_customer") else {}),
            **({"no_fact": gold_spec["no_fact"]} if gold_spec.get("no_fact") else {})}           # GOLD2


# n200: what the pipeline now keeps and how its owner hears about a failure (docs/HEALTH.md). Shown on the item's
# pipeline card and in the finish: the editor lists the pipeline answer's steps.
PIPELINE_HEALTH_STEPS = (
    "Health: every run adds one row per check to krusgraph.health (names, rules, statuses and counts, never a row value); "
    "the Krusgraph item reads it and shows one health word per data product.",
    "Drift: the silver notebook first compares the source with the plan it was built from; a source table or a used column "
    "gone stops the run before anything is written, anything else is recorded and the run goes on.",
    "Alert in Teams (optional): put the address of a Teams workflow or Power Automate HTTP trigger in an Azure Key Vault "
    "secret, then set alert_key_vault and alert_secret_name under the pipeline's Parameters in Fabric; a failed check posts "
    "an Adaptive Card.",
    "E-mail on a failed run (free, scheduled runs only, preview): in Fabric open the Monitor hub, choose the pipeline's "
    "scheduled job, Notifications, turn on 'Notify on failure' and add the people or groups to tell.")


def pipeline_health(build: dict) -> dict:
    """n200: the health step of this pipeline in data: the table, the plan, the thresholds and the alert's parameters."""
    from . import health as _health
    h = build["check_spec"]["health"]
    return {"table": ".".join(x for x in h["table"] if x), "plan_id": h["plan_id"], "schema_fingerprint": h["schema_fingerprint"],
            "checks": list(_health.CHECKS), "interval_minutes": h["interval_minutes"], "thresholds": dict(_health.DEFAULTS),
            "alert": {"pipeline_parameters": list(_health.ALERT_PARAMETERS), "secret": "Azure Key Vault (notebookutils.credentials.getSecret)",
                      "in_code": False},
            "check_notebook": build["names"][2], "never": "a row value: no key value, no sample row, no amount"}


def _silver_mod_note(build: dict) -> str:
    """n208: the silver notebook's plain sentence on the tables it keeps every row of ("" when none)."""
    from . import silver as _silver_mod
    return _silver_mod.dedupe_note(build["silver_spec"])


def _pipeline_content(build: dict, ids: dict, workspace_id: str) -> dict:
    from . import pipeline as _pipeline
    return _pipeline.pipeline_content(*build["names"], build["label"], ids=ids, workspace_id=workspace_id)


@mcp.tool(title="Create or update the silver, gold and check pipeline in Fabric (dry run by default)", annotations=WRITE, confirm=True)   # FOLLOW1
@safe
@_lifecycle("pipeline")
def create_pipeline(workspace: _p.Workspace, source: _p.Source, name: _p.PipelineName, schema: _p.Schema = "dbo",
                    silver_schema: _p.SilverSchema = "silver", gold_schema: _p.GoldSchema = "gold",
                    silver_name: _p.PipelineSilverName = "", gold_name: _p.PipelineGoldName = "", keys: _p.Keys = None,
                    confirmed: _p.Confirmed = None, tables: _p.TablesOnly = None, show_personal_data: _p.ShowPersonalData = False,
                    dry_run: _p.DryRun = True, run_once: _p.RunOnce = False, schedule: _p.PipelineSchedule = None,
                    confirm_jobs: _p.ConfirmJobs = "", target_lakehouse: _p.TargetLakehouse = "",
                    gold_lakehouse: _p.GoldLakehouse = "", ctx: Context = None) -> str:
    """Creates the pipeline export_item_definitions drafts with items=["pipeline"]: the silver and gold notebooks of
    create_silver_notebook and create_gold_views, a check notebook, and a data pipeline that runs them in that order,
    each only after the one before succeeded, so a failed check fails the run. Items of these names are updated in
    place. Requires workspace, a lakehouse source with schemas and name; Notebook.ReadWrite.All and
    DataPipeline.ReadWrite.All (or Item.ReadWrite.All), and Contributor. Returns JSON with the definitions and REST
    calls; with dry_run=false also each step's result. Changes Fabric only with dry_run=false: four definitions are
    replaced, nothing is deleted; nothing runs and no schedule is added unless run_once or schedule asks (both
    off by default; they need DataPipeline.Execute.All, and confirm_jobs from the dry run after the person said
    yes). Errors: {error, kind, hint}."""
    from . import notebook as _notebook, pipeline as _pipeline, pipeline_jobs as _jobs
    try:
        spec = _jobs.schedule_spec(schedule)
    except _jobs.ScheduleError as exc:
        return json.dumps({"error": str(exc), "kind": "bad_request", "hint": "Fix the schedule, or leave it out to schedule nothing."})
    shared = _combined_pipeline(workspace, source, schema, name, dry_run, run_once, spec, confirm_jobs, ctx)   # ON2
    if shared is not None:
        return shared
    from .deploy import create_item_with_definition
    p, info = _source_inputs(workspace, source, schema, keys, confirmed, ctx)
    schema = p.schema.schema                                   # n175: the name the metadata returns
    info, refusal = _write_info(info, "The pipeline's silver notebook", ctx, target_lakehouse)   # n201, SM6
    ginfo = None
    if not refusal:
        ginfo, refusal = _gold_info(info, gold_lakehouse, ctx)                                   # SM6
    refusal = refusal or _schemas_only(ginfo or info)
    if refusal:
        return refusal
    _tool_result.create_step(_tool_result.PLAN_READ)         # FOLLOW1: a no-op unless KRUSGRAPH_PROGRESS and a token
    check_tables(p.schema, tables)
    build = _pipeline_build(p, info, schema, silver_schema, gold_schema, tables, show_personal_data, name, silver_name, gold_name,
                            spec, gold_info=ginfo)
    kept = _silver_mod_note(build)                             # n208: said in the dry run, a line of its own
    ws = info["workspace_id"]
    content = _pipeline_content(build, {n["name"]: _pipeline.placeholder(n["name"]) for n in build["notebooks"]}, ws)
    hosted = _tool_status.STATUS["create_pipeline"].available == _tool_status.HOSTED
    out = {"summary": p.summary().splitlines()[0] + f"; the pipeline {name} runs " + ", then ".join(build["names"])
                      + "; a step runs only after the one before it succeeded",
           "dry_run": dry_run,
           "steps": [f"{n['step']}: {n['name']}" for n in build["notebooks"]] + ([kept] if kept else []) + list(PIPELINE_HEALTH_STEPS),
           "health": pipeline_health(build),
           **({"no_fact": build["no_fact"]} if build.get("no_fact") else {}),        # GOLD2: why gold holds no fact view
           **({"shared_customer": _shared_said(build["shared_customer"], "gold")} if build.get("shared_customer") else {}),   # MLC2
           "stops": "When the check finds a key the silver notebook de-duplicates on that is not unique or has NULLs, a reference "
                    "without its row, or a gold view whose rows or sums differ from its silver fact table, the check notebook raises "
                    "an error and the pipeline run fails. A key guessed from names is counted and reported, never a failure: silver "
                    "kept every row of its table.",
           "runs": " ".join(w + "." for w in _jobs.describe(name, run_once, spec)) or _pipeline.NOT_RUN,
           "notebooks": [{"step": n["step"], "name": n["name"], "path": "notebook-content.py", "format": "fabricGitSource",
                          "description": n["description"], "content": n["content"]} for n in build["notebooks"]],
           "pipeline": {"name": name, "path": "pipeline-content.json", "description": f"Krusgraph pipeline for {build['label']}",
                        "content": content,
                        "ids": "Each <id of the notebook …> is the id Fabric gives that notebook when it is created or found by name; "
                               "with dry_run=false that id takes its place and nothing else in the definition changes."},
           "rest": [*({"step": n["name"], "method": "POST", "url": f"{FABRIC}/v1/workspaces/{ws}/notebooks",
                       "or_update": f"{FABRIC}/v1/workspaces/{ws}/notebooks/{{id}}/updateDefinition",
                       "lookup": f"GET {FABRIC}/v1/workspaces/{ws}/items?type=Notebook (an item of that name is updated in place)",
                       "delegated_scope": NOTEBOOK_SCOPE, "parts": ["notebook-content.py", ".platform"]} for n in build["notebooks"]),
                    {"step": name, "method": "POST", "url": f"{FABRIC}/v1/workspaces/{ws}/dataPipelines",
                     "or_update": f"{FABRIC}/v1/workspaces/{ws}/dataPipelines/{{id}}/updateDefinition",
                     "lookup": f"GET {FABRIC}/v1/workspaces/{ws}/items?type=DataPipeline (an item of that name is updated in place)",
                     "delegated_scope": PIPELINE_SCOPE, "parts": ["pipeline-content.json", ".platform"]}],
           "scopes": {"needs": [NOTEBOOK_SCOPE, PIPELINE_SCOPE] + ([f"{_jobs.EXECUTE_SCOPE} (or {_jobs.EXECUTE_ALT})"] if run_once or spec else []),
                      "workspace_role": "Contributor",
                      **({} if run_once or spec else {"not_needed": "DataPipeline.Execute.All or Item.Execute.All: nothing is run or scheduled"}),
                      "hosted_app": ("The hosted app has these today (since 28 October 2026, docs/SCOPES.md)." if hosted else
                                     "The hosted app does not ask for these today; without them Fabric answers kind consent.")},
           **({"target": info["target"]} if info.get("target") else {}),                 # n201
           **({"gold_target": ginfo["gold_target"]} if ginfo.get("gold_target") else {}),   # SM6
           **({"layers_to": layers_line(info, ginfo)} if info.get("target") or ginfo is not info else {}),
           "spec": PIPELINE_SPEC,
           "note": ("Unit-tested: the definitions and the order of the calls with Fabric's REST API replaced by a test double, and "
                    "the check on SQLite and a local PySpark (n110). " + _tool_status.answer_note("create_pipeline"))}
    if run_once or spec:                                           # n185: what will run and when, and the calls
        out["jobs"] = {"run_once": bool(run_once), "schedule": spec, "words": _jobs.describe(name, run_once, spec),
                       "rest": ([{"step": "run once", "method": "POST", "url": f"{FABRIC}/v1/workspaces/{ws}/dataPipelines/{{id}}/jobs/execute/instances",
                                  "then": "GET .../jobs/execute/instances/{run id} until it ends, at most "
                                          f"{_jobs.RUN_WAIT_SECONDS} s; POST /v1/workspaces/{ws}/datapipelines/pipelineruns/{{run id}}/queryactivityruns"}]
                                if run_once else [])
                               + ([{"step": "schedule", "method": "POST or PATCH",
                                    "url": f"{FABRIC}/v1/workspaces/{ws}/dataPipelines/{{id}}/jobs/execute/schedules",
                                    "body": _jobs.schedule_body(spec),
                                    "rule": "GET the schedules first; the one Krusgraph made is updated, others are left alone"}]
                                  if spec else []),
                       "delegated_scope": f"{_jobs.EXECUTE_SCOPE} (or {_jobs.EXECUTE_ALT})", "spec": _jobs.SPEC,
                       "scopes_read": _jobs.SCOPES_READ}
        code = _jobs.confirm_code(ws, name, run_once, spec)       # n220: nothing runs that the person did not confirm
        out["jobs"]["confirm"] = code
        out["jobs"]["ask"] = ("What runs and when is in jobs.words, for the person to confirm. After their yes, the same "
                              f"call with dry_run=false and confirm_jobs={code!r} starts it; without it nothing runs.")
        missing = _execute_missing(ctx, name, ws)
        if missing:
            out["jobs"]["permission"] = missing
    _tool_result.create_step(_tool_result.DEFINITION_BUILT)  # FOLLOW1
    # the Model editor (PIPELINE_JOBS set by workload_api) confirms in its own review: the ticked choices and Create
    if (run_once or spec) and not dry_run and PIPELINE_JOBS.get() is None and str(confirm_jobs or "").strip() != out["jobs"]["confirm"]:
        return json.dumps({"error": "Run once and Schedule start only after a dry run that shows them and the person's "
                                    "confirmation; confirm_jobs " + ("does not match these jobs" if confirm_jobs else "is missing")
                                    + ". Nothing was created, run or scheduled.",
                           "kind": "needs_confirmation", "jobs": {k: out["jobs"][k] for k in ("words", "confirm", "ask")},
                           "hint": "Run the dry run with the same run_once and schedule, show jobs.words, and on a yes pass "
                                   "jobs.confirm as confirm_jobs.",
                           "next_steps": [{"label": "Show what runs (dry run)", "tool": "create_pipeline",
                                           "ask": "Show me the dry run of the pipeline with Run once / Schedule."},
                                          {"label": "Create without running", "ask": "Create the pipeline without running or "
                                                                                      "scheduling it (dry run first)."}]},
                          indent=2)
    if dry_run:
        _confirm_writes.unshown("notebooks", {n["name"]: n.get("content") for n in out["notebooks"]})   # FOLLOW1: before omitted
        _keep_texts(out["notebooks"])                                  # LC1: only while the caretaker asks
        # n200: the largest notebook first (the check, with its health step), so the others still show when they fit
        for n in sorted(out["notebooks"], key=lambda n: -len(n.get("content", ""))):
            if len(json.dumps(out, indent=2)) <= MAX_RESULT_CHARS:
                break
            n["omitted"] = f"the notebook ({len(n.pop('content'))} characters) did not fit in one answer; export_item_definitions gives it as a file"
        return json.dumps(out, indent=2)
    token = lambda: auth.fabric(ctx)  # noqa: E731
    for n in out["notebooks"]:
        n.pop("content", None)                                     # sent to Fabric; the answer keeps the names and steps
    out["result"] = {}
    ids = {}
    _tool_result.create_step(_tool_result.SENDING)           # FOLLOW1
    for n in build["notebooks"]:
        r = create_item_with_definition("notebooks", "Notebook", _notebook.envelope(n["name"], n["content"], n["description"]), ws,
                                        token_provider=token)
        out["result"][n["name"]] = {k: v for k, v in r.items() if k != "body"}
        if r.get("status") != "Succeeded" or not r.get("id"):
            if r.get("status") == "Succeeded":
                out.update({"error": f"Fabric created the notebook {n['name']!r} but its id could not be read, so the pipeline was not created.",
                            "kind": "timeout", "hint": "create_pipeline again in a minute finds the notebook by name and updates it in place."})
                return json.dumps(out, indent=2, default=str)
            return _step_failed(out, n["name"], r, NOTEBOOK_SCOPE, f"creating the notebook {n['name']!r}")
        ids[n["name"]] = r["id"]
    out["pipeline"]["content"] = _pipeline_content(build, ids, ws)
    pl = create_item_with_definition("dataPipelines", "DataPipeline", _notebook.pipeline_envelope(name, out["pipeline"]["content"],
                                     out["pipeline"]["description"]), ws, token_provider=token)
    out["result"][name] = {k: v for k, v in pl.items() if k != "body"}
    if pl.get("status") != "Succeeded":
        return _step_failed(out, name, pl, PIPELINE_SCOPE, f"creating the pipeline {name!r}")
    out["result"]["status"] = "Succeeded"
    jobs_ctx = PIPELINE_JOBS.get() or {}
    before_run = jobs_ctx.get("before_run")
    if callable(before_run) and pl.get("id"):
        # W2 (the founder's Create of 23 November 2026: Fabric's monitoring hub said "Pipeline was modified after this run"): the
        # Model editor writes its plan marker into each item's description. It did so after this tool returned, that is
        # after Run once had started, so the run's pipeline was changed under it. Now the marker is written here, once the
        # pipeline and its notebooks exist and before the schedule and the run, so nothing changes the pipeline after.
        made = [{"type": "Notebook", "id": i, "name": n} for n, i in ids.items()] + [{"type": "DataPipeline", "id": pl["id"], "name": name}]
        try:
            out["result"]["marked_before_run"] = int(before_run(ws, made) or 0)
        except Exception:                                          # noqa: BLE001 — best effort, as the marker always was
            out["result"]["marked_before_run"] = 0
    if (run_once or spec) and pl.get("id"):                        # n185: only when asked, after the pipeline exists
        from .deploy import send
        headers = {"Authorization": f"Bearer {token()}", "Content-Type": "application/json"}

        def http(method, url, **kw):
            return send(method, url, headers, write=method != "get", timeout=30, **kw)
        out["result"].update(_jobs.apply(http, ws, pl["id"], name, run_once, spec, ours=jobs_ctx.get("schedule_ids") or (),
                                         wait_seconds=jobs_ctx.get("wait", _jobs.RUN_WAIT_SECONDS),
                                         scopes=_jobs.token_scopes(token()), **_execute_admin()))
        refused = [p for p in ("run", "schedule") if (out["result"].get(p) or {}).get("kind") == "consent"]
        if refused:                                                # n220: the items stand; say what the admin adds
            first = out["result"][refused[0]]
            out.update({"error": f"The pipeline {name} and its notebooks were created, but the {' and the '.join(refused)} "
                                 f"did not start: {first['why']}", "kind": "consent", "scope": first["scope"],
                        "hint": first["hint"], "admin": first["admin"], "next_steps": first["next_steps"]})
            if first.get("alternative"):
                out["alternative"] = first["alternative"]
    _tool_result.create_step(_tool_result.ANSWERED)          # FOLLOW1
    return json.dumps(out, indent=2, default=str)


def _execute_admin() -> dict:
    """The Krusgraph MCP app's id and the admin-consent link, for the steps an admin follows (n220)."""
    cfg = getattr(auth, "entra", None)
    if not cfg:
        return {"app_id": None, "consent_url": None}
    from .entra import admin_consent_url
    from .self_host import authority_tenant                # SELFHOST1: the customer's own tenant in single-tenant mode
    return {"app_id": cfg.client_id, "consent_url": admin_consent_url(cfg, authority_tenant())}


def _execute_missing(ctx, name: str, workspace_id: str) -> dict | None:
    """In a dry run with Run once or Schedule: when the sign-in token is known to lack the Execute permission, what the
    admin adds, said before anything is created (n220). None when the token has it or cannot be read."""
    from . import pipeline_jobs as _jobs
    try:
        scopes = _jobs.token_scopes(auth.fabric(ctx))
    except Exception:  # noqa: BLE001 — no token in a dry run: Fabric is asked at Create
        return None
    if _jobs.can_execute(scopes) is not False:
        return None
    ans = _jobs.consent(f"Your sign-in token has no {_jobs.EXECUTE_SCOPE}: Create would make the pipeline but not run or "
                        "schedule it.", portal_url=f"{_jobs.FABRIC_APP}/groups/{workspace_id}/list", **_execute_admin())
    return {k: ans[k] for k in ("why", "hint", "admin", "alternative", "next_steps") if k in ans}


EXPORTABLE = ("create_backend", "create_semantic_model", "create_views", "create_silver_notebook", "create_drift_monitor", "create_gold_views")
EXPORT_DRAFTS = ("pipeline", "catalog")     # n110, n116: drafts no tool creates, exported only when asked for in `items`


@mcp.tool(title="Export what the creating tools would create, in Fabric's Git format", annotations=RO)
@safe
def export_item_definitions(workspace: _p.Workspace, source: _p.Source, schema: _p.Schema = "dbo", items: _p.ExportItems = None,
                            names: _p.ExportNames = None, keys: _p.Keys = None,
                            confirmed: _p.Confirmed = None, tables: _p.TablesOnly = None, silver_schema: _p.SilverSchema = "silver",
                            gold_schema: _p.GoldSchema = "gold", views_schema: _p.ViewsSchema = "krusgraph", writable: _p.Writable = False,
                            show_personal_data: _p.ShowPersonalData = False, check_rows: _p.CheckRows = False,
                            ctx: Context = None) -> str:
    """Exports what the creating tools would create as files in Fabric's Git format: a <name>.<type> folder per item,
    views as .sql, a README; items=["pipeline"] adds a data pipeline draft (silver, gold, then a check that fails
    the run); items=["catalog"] the OneLake catalog descriptions and tags per item with the REST calls (not sent).
    Requires workspace and source. Returns JSON with the files, the items and what was skipped and why. Changes
    nothing. Errors: {error, kind, hint}."""
    from . import git_export as _gx, notebook as _notebook, silver as _silver_mod, gold as _gold_mod, monitor as _monitor
    from . import pipeline as _pipeline, catalog as _catalog
    from .infer import PlanInputError
    wanted = list(dict.fromkeys(items or EXPORTABLE))
    catalog_only = wanted == ["catalog"]      # n116: the catalog draft for the items the creating tools would create, no files
    with_catalog = "catalog" in wanted
    if with_catalog:
        wanted = [w for w in wanted if w != "catalog"] or list(EXPORTABLE)
    unknown = [i for i in wanted if i not in EXPORTABLE + EXPORT_DRAFTS]
    if unknown:
        raise PlanInputError("items: one or more of " + ", ".join(EXPORTABLE + EXPORT_DRAFTS) + "; not known: " + ", ".join(unknown))
    if "pipeline" in wanted:      # the pipeline runs the silver and gold notebooks: they come with it, before it
        wanted = [w for w in wanted if w != "pipeline"]
        wanted += [w for w in ("create_silver_notebook", "create_gold_views") if w not in wanted] + ["pipeline"]
    p, info = _source_inputs(workspace, source, schema, keys, confirmed, ctx)
    schema = p.schema.schema                                   # n175: the name the metadata returns
    check_tables(p.schema, tables)
    validation = None
    if check_rows and with_catalog:          # validate_plan's counts for the catalog descriptions; counts only, no values
        _s, execute = _connected(workspace, source, schema, ctx)
        schema = _s.schema                                   # n175: the name the metadata returns
        try:
            validation = _evidence.validate(p, execute)
        finally:
            getattr(execute, "close", lambda: None)()
    names = {**{"create_backend": f"{info['item_name']}_api", "create_semantic_model": f"{info['item_name']}_model",
                "create_silver_notebook": f"silver_{_multi_schema.slug(schema)}", "create_drift_monitor": f"drift_monitor_{_multi_schema.slug(schema)}",
                "create_gold_views": f"gold_{_multi_schema.slug(schema)}", "pipeline": f"pipeline_{_multi_schema.slug(schema)}"}, **(names or {})}
    lakehouse = info["item_kind"] == "Lakehouse"
    files: dict[str, str] = {}
    entries, notes, skipped, made = [], [], [], []
    existing_api = None

    def add(tool: str, item_type: str, body: dict, what: str) -> None:
        folder = _gx.folder(body["displayName"], item_type)
        if any(e["folder"] == folder for e in entries):
            raise PlanInputError(f"names: two items would share the folder {folder}; give {tool} another name")
        made.append({"tool": tool, "type": item_type, "name": body["displayName"]})
        files.update(_gx.files_of(body, item_type))
        entries.append({"tool": tool, "type": item_type, "folder": _gx.folder(body["displayName"], item_type), "what": what})
    for tool in wanted:
        if tool in ("create_silver_notebook", "create_drift_monitor", "create_gold_views", "pipeline") and not lakehouse:
            skipped.append({"tool": tool, "why": f"needs a lakehouse; {info['item_name']!r} is a {info['item_kind']}"})
            continue
        if tool in ("create_gold_views", "pipeline") and not info.get("schemas_enabled"):
            skipped.append({"tool": tool, "why": "materialized lake views need a lakehouse created with schemas"})
            continue
        if tool == "create_backend":
            source_id, source_type = source_for(info["workspace_id"], {"type": info["item_kind"], "id": info["item_id"]}, _headers(ctx))
            api_plan = p
            found = _existing_api(info["workspace_id"], names[tool], _headers(ctx))
            if found:                     # n87: an API of this name exists: keep its names, and say what the files would drop
                api_plan, kept = _drift.keep_api_names(p, found[1], confirmed)
                lost = _relationships_lost(found, names[tool], api_plan, source_id, source_type, writable, tables, confirmed)
                existing_api = {"name": names[tool], "names_kept_from_api": kept, "relationships_lost": lost,
                                "keep_with_confirmed": _drift.keep_entries(lost) if lost else []}
                if lost:
                    notes.append(f"{names[tool]} exists in the workspace, and syncing these files would remove {len(lost)} relationship(s) "
                                 f"it has today ({', '.join(r.get('table', '') + '.' + r.get('field', '') for r in lost)}); create_backend "
                                 "would stop with would_remove. To keep them, export again with confirmed=keep_with_confirmed (under "
                                 "existing_api).")
                elif kept:
                    notes.append(f"{names[tool]} exists in the workspace: the files keep its field names for the same relationships "
                                 "(names_kept_from_api under existing_api).")
            env = definition(api_plan, names[tool], info["workspace_id"], source_id, source_type, writable=writable, tables=tables)
            add(tool, "GraphQLApi", env, f"the API for GraphQL over {info['item_name']}.{schema} with the plan's relationships")
        elif tool == "create_semantic_model":
            draft = _semantic_model.draft(p, {**info, "silver_schema": silver_schema}, names[tool], tables)   # WB2: the export's silver
            add(tool, "SemanticModel", _semantic_model.envelope(draft["parts"], names[tool], f"Created by Krusgraph from {source} ({schema})"),
                "the Direct Lake semantic model with the plan's relationships, the suggested measures and the calendar")
            notes.append(f"The semantic model's README.generated.md is not part of its definition and is left out; semantic_model_draft returns it.")
        elif tool == "create_views":
            stmts = _views.statements(p, views_schema)
            sql = ["-- T-SQL views from the plan, as create_views runs them. Fabric's Git integration does not carry views on a SQL",
                   "-- analytics endpoint (fabric-docs data-warehouse/git-integration.md), so this file is outside every item folder: run it",
                   f"-- with create_views or in the SQL editor of {info['item_name']}. CREATE OR ALTER only; nothing is dropped. GO separates",
                   "-- the batches for SSMS and sqlcmd; in an editor that does not take GO, run one view at a time.", "",
                   stmts["schema_sql"] + ";", ""] + [f"-- {v['why']}\n{v['sql']};\nGO\n" for v in stmts["views"]]
            files[f"krusgraph-sql/{views_schema}-views.sql"] = "\n".join(sql)
            entries.append({"tool": tool, "type": "T-SQL", "folder": "krusgraph-sql", "what": f"{len(stmts['views'])} view(s) in schema {views_schema}, "
                            "as a script (not a Fabric item)"})
            if stmts["personal_left_out"]:
                notes.append("The views leave out " + ", ".join(_views_personal(stmts)["left_out"]) + " by the privacy rules, as create_views does.")
        elif tool == "create_silver_notebook":
            spec = _silver_mod.spec(p, info, silver_schema, None, tables, show_personal_data)
            add(tool, "Notebook", _notebook.envelope(names[tool], _silver_mod.notebook_source(spec),
                                                     f"Silver tables for {info['item_name']}.{schema}, generated by Krusgraph from the plan"),
                f"the notebook that writes the silver tables in {silver_schema}")
        elif tool == "create_drift_monitor":
            source_id, source_type = source_for(info["workspace_id"], {"type": info["item_kind"], "id": info["item_id"]}, _headers(ctx))
            src = {k: info[k] for k in ("workspace_id", "item_id", "item_name", "schema", "schemas_enabled", "sql_db")}
            src.update(source_id=source_id, source_type=source_type)
            label = f"{info['item_name']}.{schema}"
            nb = names[tool]
            add(tool, "Notebook", _notebook.envelope(nb, _notebook.fabric_source(_monitor.notebook_cells(src), _notebook.notebook_metadata(
                info["workspace_id"], info["item_id"], info["item_name"])), f"Krusgraph drift monitor for {label}"), "the drift monitor's notebook")
            add(tool, "DataPipeline", _notebook.pipeline_envelope(f"{nb}_nightly", _monitor.pipeline_content(
                "<the notebook's id after the Git update>", info["workspace_id"], label), f"Krusgraph drift monitor for {label}"),
                "the nightly pipeline that runs it")
            notes.append(f"{nb}_nightly: its Notebook activity names the notebook by id, which Fabric assigns when the Git update creates it; "
                         "open the activity once and pick the notebook. The daily schedule is not part of an item definition: add it in "
                         "the pipeline's Schedule pane, or let create_drift_monitor add it.")
        elif tool == "create_gold_views":
            spec = _gold_mod.spec(p, info, silver_schema, gold_schema, None, show_personal_data, within=tables)
            add(tool, "Notebook", _notebook.envelope(names[tool], _gold_mod.notebook_source(spec),
                                                     f"Gold views for {info['item_name']}.{schema}, generated by Krusgraph from the plan"),
                f"the notebook that creates {len(spec['views'])} materialized lake view(s) in {gold_schema}")
            notes.append("Materialized lake views are created when the gold notebook runs, not by the Git update; Fabric's Git integration "
                         "carries the notebook. Run the silver notebook first.")
        elif tool == "pipeline":
            label = f"{info['item_name']}.{schema}"
            check = f"{names[tool]}_check"
            spec = _pipeline.check_spec(p, _silver_mod.spec(p, info, silver_schema, None, tables, show_personal_data),
                                        _gold_mod.spec(p, info, silver_schema, gold_schema, None, show_personal_data, within=tables))
            add(tool, "Notebook", _notebook.envelope(check, _pipeline.check_source(spec, label, info["workspace_id"], info["item_id"], info["item_name"]),
                                                     f"Krusgraph check after the gold views for {label}"),
                f"the check: keys and orphans in {silver_schema}, rows and sums before and after each gold view's join; it fails when one does not hold")
            add(tool, "DataPipeline", _notebook.pipeline_envelope(names[tool], _pipeline.pipeline_content(
                names["create_silver_notebook"], names["create_gold_views"], check, label), f"Krusgraph pipeline for {label}"),
                f"the pipeline: {names['create_silver_notebook']}, then {names['create_gold_views']}, then {check}, each only after the one "
                "before succeeded; a failed check fails the run")
            notes.append(f"{names[tool]}: its Notebook activities name the notebooks by the logicalId in their .platform files, which Fabric's "
                         "Git integration binds to the notebooks in the workspace (fabric-docs cicd/cross-workspace-dependency-binding.md); "
                         "not yet tried in a workspace. " + _pipeline.NOTHING_CREATED)
    files["KRUSGRAPH-EXPORT.md"] = _gx.readme(entries, notes)
    out = {"summary": p.summary().splitlines()[0] + f"; {len(entries)} item(s) as files in Fabric's Git format, nothing created",
           "items": entries, "skipped": skipped, "how": _gx.HOW, "notes": notes, "files": files, "sources": _gx.SOURCES,
           "note": "Unit-tested: the files are the parts the creating tools send to the REST APIs, in the Git layout; not yet synced into a "
                   "workspace through Fabric's Git integration. " + _tool_status.answer_note("export_item_definitions")}
    if existing_api:
        out["existing_api"] = existing_api
    if "pipeline" in wanted and any(e["tool"] == "pipeline" for e in entries):
        out["pipeline"] = {"name": names["pipeline"], "steps": [f"{s}: {n}" for s, n in zip(_pipeline.STEPS, (
                               names["create_silver_notebook"], names["create_gold_views"], f"{names['pipeline']}_check"))],
                           "stops": "Each step runs only when the one before it succeeded; when the check finds a key that is not unique "
                                    "or has NULLs, a reference without its row, or a gold view whose rows or sums differ from its silver "
                                    "fact table, the check notebook raises an error and the pipeline run fails.",
                           "created": _pipeline.NOTHING_CREATED,
                           "not_verified": "Not run in Fabric: the Git update of these files, the binding of the notebook references and "
                                           "the check's Spark SQL in a Fabric runtime are untested; the check runs in the unit tests on "
                                           "SQLite and on a local PySpark."}
    if check_rows and not with_catalog:
        notes.append("check_rows counts rows for items=[\"catalog\"] only; nothing was counted.")
    if with_catalog:
        within = sorted(_compact.match_tables(p.schema, tables) or [], key=str.lower) or None
        cat = _catalog.draft(p, info, made, names, {"silver": silver_schema, "gold": gold_schema}, validation, within)
        if catalog_only:
            return _bounded({"summary": p.summary().splitlines()[0] + "; OneLake catalog draft: " + cat.pop("summary"),
                             "catalog": cat, "skipped": skipped,
                             "hint": "Pass the creating tools in items as well for their files in Fabric's Git format."},
                            MAX_RESULT_CHARS)
        out["catalog"] = cat
        out["summary"] += "; OneLake catalog draft: " + cat.pop("summary")
    text = json.dumps(out, indent=2)
    if len(text) > MAX_RESULT_CHARS:
        out["omitted"] = []
        while len(json.dumps(out, indent=2)) > MAX_RESULT_CHARS and len(out["files"]) > 1:
            biggest = max((k for k in out["files"] if k != "KRUSGRAPH-EXPORT.md"), key=lambda k: len(out["files"][k]))
            out["omitted"].append(biggest)
            out["files"] = {k: v for k, v in out["files"].items() if k != biggest}
        out["note"] += " Files left out of this answer because of its size are under `omitted`; pass `items` (one tool) or `tables` for them."
        text = json.dumps(out, indent=2)
    return text


# ------------------------------------------------------------------ n229: verify what was built ------------------------
# The founder, 12 November 2026: "an agent that double-checks Krusgraph's deployed proposals". Krusgraph for Fabric uses no
# AI model, so this is a verifier by rules (verify_build.py): what is in Fabric read back with getDefinition and compared
# with the dry run built again from the same plan; each report card counted again from the rows with one SQL statement;
# doubled totals; a model never refreshed, a pipeline never run, an ontology without a graph, an App still empty. Only
# reads. The two Power BI reads (a DAX query per figure, the refresh history) need a Power BI token; without one the line
# says "not checked" and why, never "verified".
VERIFY_ORDER = ("semantic_model", "report", "ontology", "api", "pipeline", "app")
# VF1 (the founder's live run of 29 November 2026: 8 items took 47.4 s against the 45 s budget, and the pipeline's check
# notebook was left "not checked (time)"): the items' definitions are read at once, side by side, before any is compared,
# and the pipeline's notebooks too; the items are then compared with the report last, as its figures are SQL statements
# and DAX queries against the rows, by far the slowest part. The answer still lists the items in VERIFY_ORDER. The budget
# is the same 45 s (budget.CALL_SECONDS); reads at once only use it better.
VERIFY_READ_ORDER = ("semantic_model", "ontology", "api", "pipeline", "app", "report")
VERIFY_READERS = 8                   # reads at once: the five definitions, the model's refreshes, the runs, the source


# VF1: one verify_build call's reads, {key: future}, so a definition read for one purpose (the layers' schemas, the
# model's basis) is not read again for another. Only verify_build sets it; every other caller reads as before.
_VERIFY_READS = contextvars.ContextVar("krusgraph_verify_reads", default=None)


def _read_once(key, fn, *a, **k):
    """fn(*a, **k), once per verify_build call for the same key (_VERIFY_READS), else every time. A read that failed
    is not kept: the next asks again, as before."""
    reads = _VERIFY_READS.get()
    if reads is None:
        return fn(*a, **k)
    pool, ahead = reads
    if key not in ahead:
        ahead[key] = pool.submit(contextvars.copy_context().run, fn, *a, **k)
    try:
        return ahead[key].result()
    except BaseException:
        ahead.pop(key, None)
        raise


def _read_ahead(key, fn, *a, **k) -> None:
    """VF1: start a read now, in the background, for _read_once to take later (nothing when no call set _VERIFY_READS)."""
    reads = _VERIFY_READS.get()
    if reads is not None and key not in reads[1]:
        reads[1][key] = reads[0].submit(contextvars.copy_context().run, fn, *a, **k)


def _verify_group(ln: dict) -> int:
    """VF1: where a line goes in the answer: by its kind in VERIFY_ORDER, a notebook with its pipeline."""
    kind = "pipeline" if ln.get("kind") == "notebook" else ln.get("kind")
    return VERIFY_ORDER.index(kind) if kind in VERIFY_ORDER else len(VERIFY_ORDER)


def _powerbi_headers(ctx) -> dict:
    """The two reads' headers (refresh history, DAX): a token asked for with Dataset.Read.All (W4)."""
    return {"Authorization": f"Bearer {auth.powerbi(ctx, read=True)}", "Content-Type": "application/json"}


def _powerbi_refreshes(workspace_id: str, model_id: str, ctx) -> list[dict]:
    """The model's refresh history, newest first (Power BI REST, Datasets - Get Refresh History In Group; Dataset.Read.All
    or Dataset.ReadWrite.All). A read."""
    from . import budget as _budget
    from .deploy import send
    r = send("get", f"{POWERBI}/groups/{workspace_id}/datasets/{model_id}/refreshes?$top=5", _powerbi_headers(ctx), write=False,
             timeout=_budget.http_timeout(30))
    r.raise_for_status()
    return list((r.json() or {}).get("value") or [])


def _powerbi_ai_reach(workspace_id: str, model_id: str, name: str, ctx) -> dict:
    """COPREAD1: whether people with only read permission may use AI on the model (Power BI REST, Datasets - Get Dataset In
    Group: Dataset.Read.All, and the setting only for a caller with write permission on the model). One read, never raises."""
    from . import budget as _budget
    from .deploy import send
    try:
        r = send("get", f"{POWERBI}/groups/{workspace_id}/datasets/{model_id}", _powerbi_headers(ctx), write=False,
                 timeout=_budget.http_timeout(30))
        r.raise_for_status()
        return _ai_reach.read_back(r.json() or {}, name)
    except Exception as e:                                                # noqa: BLE001 - said on the line, never its verdict
        return _ai_reach.read_back(None, name, f"the read did not succeed ({_verify._why_dataset(e)})")


def _powerbi_dax(workspace_id: str, model_id: str, query: str, ctx) -> list[dict]:
    """The rows of one DAX query on the model (Power BI REST, Datasets - Execute Queries In Group: Dataset.Read.All with
    Read and Build on the model, and the tenant setting "Dataset Execute Queries REST API"). A read; one query a call."""
    from . import budget as _budget
    from .deploy import send
    r = send("post", f"{POWERBI}/groups/{workspace_id}/datasets/{model_id}/executeQueries", _powerbi_headers(ctx), write=False,
             json={"queries": [{"query": query}], "serializerSettings": {"includeNulls": True}}, timeout=_budget.http_timeout(30))
    r.raise_for_status()
    body = r.json() or {}
    first = (body.get("results") or [{}])[0]
    err = body.get("error") or first.get("error")
    if err:
        raise RuntimeError(str((err.get("message") if isinstance(err, dict) else err) or "the DAX query failed")[:300])
    return list(((first.get("tables") or [{}])[0]).get("rows") or [])


def _direct_lake_notes(workspace_id: str, model_id: str, name: str, ctx) -> list[str]:
    """OPS1: whether the model's tables are read in Direct Lake or fall back to DirectQuery, and why, as one note on its
    verify line (keep_fresh.direct_lake_rows: EVALUATE TABLETRAITS(), documented on Learn's "How Direct Lake works").
    A read; when it cannot be read nothing is added here (the keep-fresh status says not checked, with the steps)."""
    from . import keep_fresh as _kf
    try:
        got = _kf.direct_lake_rows(_powerbi_dax(workspace_id, model_id, _kf.TABLETRAITS, ctx), name)
    except Exception:                                                     # noqa: BLE001 - a note, never the line's verdict
        return []
    return [got["words"]] if got["state"] in ("direct_lake", "falls_back") else []


def _verify_fix_steps(fixes: list[dict], args: dict, items: dict, build_workspace: str = "") -> list[dict]:
    """The one action per state finding, as a next step a person can click: a sentence for the chat, nothing written.
    W5: in a build in another workspace than the source (`build_workspace`), the step names the build's workspace,
    where the item is: the creating tools build in the source's workspace, so the step is done in Fabric there."""
    common = {k: v for k, v in args.items() if v not in (None, "", [], {})}
    shown = lambda a: ", ".join(f"{k}={json.dumps(v, ensure_ascii=False)}" for k, v in a.items())
    out = []
    for f in fixes:
        step = {"label": f["label"], "who": "builder", "why": f["how"], "item": f["item"]}
        if build_workspace and f.get("action") in ("refresh_model", "run_pipeline"):
            what, button = (("semantic model", "Refresh now") if f["action"] == "refresh_model" else ("pipeline", "Run"))
            step["workspace"] = build_workspace
            step["ask"] = (f"{'Refresh' if f['action'] == 'refresh_model' else 'Run'} the {what} {f['item']} in the workspace "
                           f"{build_workspace} once, after my confirmation: in Fabric, open {f['item']} in {build_workspace} and "
                           f"choose {button}. It was built there from the source in {args.get('workspace')}; the creating tools "
                           f"build in the source's workspace, so they are not the way to reach it.")
        elif f.get("action") == "refresh_model":
            a = {**common, "name": f["item"], "refresh": True, "dry_run": False}
            step["ask"] = (f"Refresh the semantic model {f['item']} once (create_semantic_model with {shown(a)}), after my "
                           "confirmation. It only refreshes a model that exists.")
        elif f.get("action") == "run_pipeline":
            a = {**common, "name": f["item"], "run_once": True, "dry_run": True}
            step["ask"] = (f"Run the pipeline {f['item']} once: first a dry run (create_pipeline with {shown(a)}) that shows "
                           "what would run; nothing starts before my yes.")
        else:
            step["ask"] = f"{f['label']} for {f['item']}: {f['how']} Tell me the steps in Fabric."
        out.append(step)
    return out


def _verify_checks(result: dict) -> dict:
    """n229: the result as the cards' rows (mcp_apps_next's renderChecks): one row per item, figure and doubled total."""
    state = {_verify.VERIFIED: "passed", _verify.DIFFERS: "failed", _verify.NOT_CHECKED: "not_checked"}
    rows = []
    for ln in result["lines"]:
        rows.append({"kind": "item", "what": _verify.WORD_OF.get(ln["kind"], ln["kind"]).capitalize(), "id": f"item:{ln['kind']}:{ln['item']}",
                     "label": ln["item"], "state": state[ln["state"]], "counts": ln["said"].split(". ", 1)[-1]})
        for f in ln.get("figures") or []:
            rows.append({"kind": "figure", "what": "Figure", "id": f"figure:{ln['item']}:{f['measure']}", "label": f"{f['kpi']} ({f['measure']})",
                         "state": state[f["state"]], "counts": f["said"], **({"sql": f["sql"]} if f.get("sql") else {})})
        for d in ln.get("doubled_totals") or []:
            rows.append({"kind": "doubled", "what": "Doubled total", "id": f"doubled:{ln['item']}:{d['measure']}", "label": d["kpi"],
                         "state": "failed", "counts": d["said"], **({"sql": "\n\n".join(d["sql"])} if d.get("sql") else {})})
    counts = {s: sum(1 for r in rows if r["state"] == s) for s in ("passed", "failed", "not_checked")}
    return {"rows": rows[:_mcp_apps_next.CHECK_MAX], "counts": counts, "sql_for_all": True, "title": "Every item and figure",
            "words": _plain_states.checks_words({"passed": _verify.VERIFIED, "failed": _verify.DIFFERS, "not_checked": _verify.NOT_CHECKED}),
            "label": _verify.LABEL}


def _pipeline_schemas_from(lay: dict) -> str:
    """Where verify_build took a pipeline's schemas from, in words."""
    if lay["from"]["silver"] == lay["from"]["gold"] == "the default":
        return "the defaults: the notebooks' parameters could not be read"
    if "the default" in lay["from"].values():
        return "as the notebooks' parameters set them, the default for the one they do not set"
    return "as the notebooks' parameters set them"


def _verify_model_basis(p, info: dict, workspace, source, schema, keys, confirmed, tables, name: str, actual: dict,
                        silver_schema: str, gold_schema: str, pipeline: str, ctx) -> tuple[dict | None, str, str]:
    """W4: (the dry run's draft, the sentence saying which dry run it is, a reason it could not be made). The model is
    compared with what create_semantic_model's dry run said: on the gold views when the model in Fabric reads the gold
    schema (verify_build.model_basis), built where Create builds them (another workspace's lakehouse included); else
    on the plan's tables, as before."""
    lay = _layers(info, silver_schema, gold_schema, pipeline, ctx, need=not (gold_schema or "").strip())
    if _verify.model_basis(_verify.model_schemas(actual), lay["gold"]) == "gold":
        tok = MODEL_ON_GOLD.set({"silver_schema": lay["silver"], "gold_schema": lay["gold"]})
        try:
            _, ginfo, gspec, refusal = _gold(workspace, source, schema, lay["silver"], lay["gold"], keys, confirmed, None, False, ctx)
            if refusal:
                return None, "", "its dry run on the gold views could not be made: " + str((json.loads(refusal) or {}).get("error"))
            draft = _semantic_model.draft_on_gold(p, ginfo, gspec, name, checked_validation(p),
                                                  predictions=_prediction_tables(ginfo, gspec["gold_schema"], ctx))
        finally:
            MODEL_ON_GOLD.reset(tok)
        return draft, (f"Compared with the dry run of a build with gold views: the model on the gold views in "
                       f"{ginfo['item_name']} ({gspec['gold_schema']}), as the model in Fabric reads them."), ""
    return (_semantic_model.draft(p, info, name, tables),
            f"Compared with the dry run on the plan's tables in {info.get('item_name')} ({schema}).", "")


# W5 (the founder's tenant test, 24 November 2026, after W4): the Krusgraph item's Create builds silver and the check on the
# keys its row check passed (workload_api.checked_keys: silver removes duplicates on them, the check enforces them), and
# verify_build rebuilt the dry run without that result, so those keys came out as guessed (not_enforced) and the silver
# and check notebooks read as "differs" with nothing changed in Fabric. The dry run is now rebuilt on the same key checks:
# those the Model that built the items recorded (its review.json), else the keys counted again against the rows (only
# when the notebooks in Fabric match that), else the two notebooks are "not checked" (key validation unknown).
KEYS_UNKNOWN = "key validation unknown"


def _guessed_keys(p) -> dict:
    """{table: key columns} of the plan's keys that silver removes rows on only after a key check (silver.CHECKED_KEY_RULES)."""
    from .silver import CHECKED_KEY_RULES
    return {t: list(cols) for t, (cols, rule) in p.keys.items() if cols and rule not in CHECKED_KEY_RULES}


def _recorded_key_checks(listings: list[tuple[str, list[dict]]], built_ids: set[str], headers: dict, reading) -> dict | None:
    """W5: the key checks of the Krusgraph item whose outputs.json lists one of the built items: {"model", "keys"} with
    keys as workload_api.checked_keys gives them from its review.json; None when no Model records these items. Reads
    only (getDefinition of each Krusgraph item in the build's and the source's workspace)."""
    from . import product_life as _life, review as _review, workload_api as _wl
    for ws, listed in listings:
        for it in listed:
            if not _life.MODEL_TYPES.match(str(it.get("type") or "")):
                continue
            reading(f"reading the Krusgraph item {it.get('displayName')}")
            try:
                parts = _item_definition_parts(ws, "items", it["id"], headers)
                outputs = json.loads(parts.get("outputs.json") or "{}")
            except TimeLimit:
                raise
            except Exception:                                      # noqa: BLE001 - a Model not read records nothing here
                continue
            created = {str(c.get("id") or "").lower() for c in (outputs.get("created") or []) if isinstance(c, dict)}
            if not created & built_ids or not parts.get("review.json"):
                continue
            try:
                return {"model": it.get("displayName") or it["id"], "keys": _wl.checked_keys(_review.read(parts["review.json"]))}
            except Exception:                                      # noqa: BLE001 - an unreadable review is no record
                continue
    return None


def _recounted_keys(p, schema: str, execute, reading) -> dict:
    """W5: the guessed keys counted again against the rows (unique, never NULL, rows > 0), as the Model's row check
    counts them (evidence.key_sql); {table: checked_keys entry}. Reads counts only."""
    from . import amounts as _amounts
    from .evidence import key_sql
    out = {}
    dialect = _amounts.dialect_of(execute)
    for t, cols in _guessed_keys(p).items():
        reading(f"counting the key of {t}")
        row = list(execute(key_sql(schema, t, cols, dialect)))[0]
        n, nulls, distinct = (int(row.get(k) or 0) for k in ("n", "nulls", "distinct_keys"))
        if n > 0 and nulls == 0 and distinct == n:
            out[t] = {"columns": cols, "how": "rows", "checked_at": "", "rows": n, "distinct": distinct}
    return out


_CHECKED_ON = re.compile(r"(checked against the rows) on \d{1,2} [A-Z][a-z]+ \d{4}")


def _without_check_date(source: str) -> str:
    """W5: a notebook's text without the date of its key check (silver's key comment), for a dry run on keys counted now."""
    return _CHECKED_ON.sub(r"\1", source)


def _verify_built(workspace, source, items, schema, keys, confirmed, tables, ctx, skip: dict | None = None,
                  silver_schema: str = "", source_workspace: str = "", build_lakehouse: str = "", gold_schema: str = "",
                  key_checks: dict | None = None) -> dict:
    """W4 (the founder's tenant test, 24 November 2026: source in one workspace, the build in another): `workspace` is where
    the items were built; `source_workspace`, when given and different, is where the source is read. The build's
    workspace is then set as Create sets it (BUILD_IN), so the dry runs are rebuilt for a build in another workspace,
    with silver and gold in `build_lakehouse` (else that workspace's first lakehouse by name, as Create's default).
    W5: `key_checks` (the Model editor's review: workload_api.checked_keys) are the key checks the Create stood on; None
    means they are looked up (_recorded_key_checks)."""
    src_ws = (source_workspace or "").strip() or workspace
    build_tok = target_tok = None
    if (source_workspace or "").strip() and BUILD_IN.get() is None:
        headers = _headers(ctx)
        built_in, read_in = _workspace_id(workspace, headers), _workspace_id(src_ws, headers)
        if str(built_in).lower() != str(read_in).lower():
            build_tok = BUILD_IN.set(str(built_in).lower())
    if BUILD_IN.get() is not None and WRITE_TARGET.get() is None:
        target_tok = WRITE_TARGET.set({"lakehouse": build_lakehouse.strip()} if (build_lakehouse or "").strip() else {})
    import concurrent.futures as _cf
    pool = _cf.ThreadPoolExecutor(max_workers=VERIFY_READERS, thread_name_prefix="verify-read")
    reads_tok = _VERIFY_READS.set((pool, {})) if _VERIFY_READS.get() is None else None
    try:
        return _verify_built_in(src_ws, source, items, schema, keys, confirmed, tables, ctx, skip, silver_schema, gold_schema,
                                key_checks=key_checks, build_workspace=workspace if src_ws != workspace else "")
    finally:
        if reads_tok is not None:
            _VERIFY_READS.reset(reads_tok)
        pool.shutdown(wait=False, cancel_futures=True)
        if target_tok is not None:
            WRITE_TARGET.reset(target_tok)
        if build_tok is not None:
            BUILD_IN.reset(build_tok)


def _verify_ref(v) -> dict | None:
    """AP3b: one item verify_build is given: a name, an id, or {id, name} as a Krusgraph item recorded it at Create.
    {id, name} (either may be empty), or None when it is none of these."""
    from .workload_api import _GUID
    if isinstance(v, str) and v.strip():
        v = v.strip()
        return {"id": v, "name": ""} if _GUID.match(v) else {"id": "", "name": v}
    if isinstance(v, dict):
        i, n = str(v.get("id") or "").strip(), str(v.get("name") or "").strip()
        if (i and _GUID.match(i)) or n:
            return {"id": i if _GUID.match(i) else "", "name": n}
    return None


def _verify_built_in(workspace, source, items, schema, keys, confirmed, tables, ctx, skip: dict | None, silver_schema: str,
                     gold_schema: str, key_checks: dict | None = None, build_workspace: str = "") -> dict:
    from . import budget as _budget, model_compare as _mc
    from .infer import PlanInputError
    if not isinstance(items, dict) or not items:
        raise PlanInputError("items: name what was built, by kind, for example {\"semantic_model\": \"shop_model\"}; kinds: "
                             + ", ".join(VERIFY_ORDER))
    unknown = [k for k in items if k not in VERIFY_ORDER]
    if unknown or not all(_verify_ref(v) for v in items.values()):
        raise PlanInputError("items: {kind: name} with kinds " + ", ".join(VERIFY_ORDER) + (f"; not known: {', '.join(map(str, unknown))}" if unknown else ""))
    # AP3b (the founder's live run of 25 November 2026): a Krusgraph item hands in what it recorded at Create, {id, name};
    # a name given to the tool may be an id too. An item is looked up by its id when there is one, and every line names
    # it by its display name in Fabric, else by the name recorded at Create, never by its id alone.
    refs = {k: _verify_ref(items[k]) for k in VERIFY_ORDER if k in items}
    items = {k: r["name"] or r["id"] for k, r in refs.items()}
    p, info = _source_inputs(workspace, source, schema, keys, confirmed, ctx)
    schema = p.schema.schema
    check_tables(p.schema, tables)
    headers = _headers(ctx)
    ws = _out_ws(info["workspace_id"])
    listing = _read_once(("items", ws), _workspace_items, ws, headers)
    lakehouse = info.get("item_kind") == "Lakehouse"
    conn: dict = {}

    def execute(sql):                                              # the source's SQL endpoint, opened once, on first use
        if "run" not in conn:
            conn["run"] = _connected(workspace, source, schema, ctx)[1]
        return conn["run"](sql)

    def find(kind: str, name: str) -> dict | None:
        typ = _verify.TYPE_OF[kind]
        ref = refs.get(kind) or {"id": "", "name": name}
        if ref["id"]:                                              # AP3b: the id first; a name only without one
            hit = next((i for i in listing if str(i.get("id") or "").lower() == ref["id"].lower()), None)
            if hit is not None or not ref["name"]:
                return hit
        return next((i for i in listing if i.get("type") == typ and name.lower() in (str(i.get("displayName") or "").lower(),
                                                                                   str(i.get("id") or "").lower())), None)
    found_items = {k: find(k, n) for k, n in items.items()}
    # VF1: every definition the comparison needs is asked for at once (each a long-running getDefinition on Fabric's
    # REST API), in the call's own context so the budget's deadline is the same clock; each item takes its own when
    # it comes to it, and a read that failed raises its error there, on the item's own line
    _AHEAD = {"semantic_model": ("semanticModels", "TMDL"), "report": ("reports", None), "ontology": ("ontologies", None),
              "pipeline": ("dataPipelines", None)}
    for _k, _item in found_items.items():
        if not _item or (skip or {}).get(_k) or _k == "app":
            continue
        if _k == "api":
            _read_ahead(("graphql", _item["id"]), _graphql_definition, ws, _item["id"], headers)
            _read_ahead(("source_for",), source_for, info["workspace_id"], {"type": info["item_kind"], "id": info["item_id"]}, headers)
            continue
        if _k == "semantic_model":
            _read_ahead(("refreshes", _item["id"]), _powerbi_refreshes, ws, _item["id"], ctx)
        if _k == "pipeline":
            _read_ahead(("runs", _item["id"]), _job_instances, ws, _item["id"], headers)
        if _k in _AHEAD:
            route, fmt = _AHEAD[_k]
            _read_ahead((route, _item["id"]) if not fmt else (route, _item["id"], fmt), _item_definition_parts, ws, route,
                        _item["id"], headers, fmt=fmt)
    if found_items.get("pipeline") and not (skip or {}).get("pipeline"):     # VF1: its notebooks, as soon as it is read
        try:
            from .layer_schemas import notebook_ids as _nb_ids
            pid = found_items["pipeline"]["id"]
            pc = json.loads(_read_once(("dataPipelines", pid), _item_definition_parts, ws, "dataPipelines", pid, headers)
                            .get("pipeline-content.json") or "{}")
            for nid in _nb_ids(pc):
                _read_ahead(("notebooks", nid), _item_definition_parts, ws, "notebooks", nid, headers)
        except Exception:                                                    # noqa: BLE001 - read again, and said, below
            pass
    # WB2 (#54): the silver schema the model and the ontology read: the call's, else the verified pipeline's, else this
    # source's one Krusgraph pipeline, else silver. Only read when one of them carries combined key columns.
    lay = _layers(info, silver_schema, "", items.get("pipeline", ""), ctx, which=("silver",),
                  need=bool({"semantic_model", "ontology"} & set(items)) and _combines(p, tables))
    info = {**info, "silver_schema": lay["silver"]}
    instead = _verify_built_instead(found_items, items, refs, listing, source, schema, info)
    items = {k: (str(found_items[k].get("displayName") or "") or n) if found_items[k] else n for k, n in items.items()}

    def reading(what: str):
        _budget.check(what)

    read, later = _read_once, _read_ahead

    def not_read(e: BaseException) -> str:
        if isinstance(e, TimeLimit):
            return f"{_budget.NOT_CHECKED}: the call's time budget ran out before it was read; verify_build for this item alone reads it"
        status = getattr(getattr(e, "response", None), "status_code", None)
        if status in (401, 403):
            return f"Fabric refused reading its definition (HTTP {status}); reading a definition needs Item.ReadWrite.All and write permission on the item"
        return f"its definition could not be read ({_verify._why(e)})"

    def missing(kind: str, name: str) -> dict:
        ref = refs.get(kind) or {}
        if ref.get("id") and ref.get("name"):                      # AP3b: recorded at Create, gone since
            return _verify.line(kind, name, not_checked=f"the {_verify.WORD_OF[kind]} recorded at Create is not in the workspace's "
                                                        "item list any more (deleted, or moved to another workspace)")
        if ref.get("id"):
            return _verify.line(kind, name, not_checked=f"no item with the id {name} in the workspace's item list")
        return _verify.line(kind, name, not_checked=f"no {_verify.WORD_OF[kind]} named {name} in the workspace's item list")

    def state_of(read):
        try:
            return read()
        except Exception as e:                                             # noqa: BLE001 - "not read", with the reason
            return e
    # W5: the key checks the Create stood on: the caller's (the Model editor's review), else the ones the Model that built
    # these items recorded; "unknown" leaves the recount to the pipeline's notebooks below
    keys_basis = {"how": "plan", "said": "the plan's own keys (no key check recorded)"}
    if key_checks is not None:
        keys_basis = {"how": "recorded", "said": "the key checks of this Krusgraph item's review"}
    elif {"pipeline", "semantic_model"} & set(items) and _guessed_keys(p):
        built_ids = {str(i["id"]).lower() for i in found_items.values() if i}
        listings = [(ws, listing)]
        if str(info["workspace_id"]).lower() != str(ws).lower():           # the Model may sit beside the source
            try:
                listings.append((info["workspace_id"], _workspace_items(info["workspace_id"], headers)))
            except Exception:                                              # noqa: BLE001 - not listed: not searched
                pass
        try:
            got = _recorded_key_checks(listings, built_ids, headers, reading) if built_ids else None
        except TimeLimit:
            got = None
        if got is not None:
            key_checks = got["keys"]
            keys_basis = {"how": "recorded", "said": f"the key checks the Krusgraph item {got['model']} recorded at Create"}
        else:
            keys_basis = {"how": "unknown", "said": "the plan's own keys: no Krusgraph item recorded the key checks Create used"}
    if key_checks:
        from dataclasses import replace as _replace
        p = _replace(p, checked_keys={**(getattr(p, "checked_keys", None) or {}), **key_checks})
    lines, models = [], {}
    bound: list = []                                               # BIND1: the definitions read, for the binding check

    def model_of(item: dict) -> dict:
        if item["id"] not in models:
            reading(f"reading the semantic model {item.get('displayName')}")
            models[item["id"]] = read(("semanticModels", item["id"], "TMDL"), _item_definition_parts, ws, "semanticModels", item["id"],
                                      headers, fmt="TMDL")
        return models[item["id"]]

    def figures_for(model: dict, shape: dict | None, model_id: str):
        figs = _verify.figures(model, shape, execute, lambda q: _powerbi_dax(ws, model_id, q, ctx), schema, reading)
        return figs, _verify.doubled(p, model, figs, execute, reading)
    try:
        for kind, name in sorted(items.items(), key=lambda kv: VERIFY_READ_ORDER.index(kv[0])):
            if kind == "app":                                      # AP3b: nothing to read back; said plainly, by name
                lines.append(_verify.line(kind, name, state_check=_verify.app_state()))
                continue
            try:
                reading(f"reading {name}")
                item = found_items[kind]
                if not item:
                    lines.append(missing(kind, name))
                    continue
                shown = item.get("displayName") or name
                if (skip or {}).get(kind):                                 # the caller knows why this one cannot be compared here
                    lines.append(_verify.line(kind, shown, not_checked=skip[kind]))
                    continue
                if kind == "semantic_model":
                    actual = model_of(item)
                    bound.append(("semantic_model", shown, actual))
                    draft, basis, refused = _verify_model_basis(p, info, workspace, source, schema, keys, confirmed, tables, shown,
                                                                actual, silver_schema, gold_schema, items.get("pipeline", ""), ctx)
                    if refused:
                        lines.append(_verify.line(kind, shown, not_checked=refused))
                        continue
                    cmp = _verify.compare_model(draft["parts"], actual, draft["summary"].get("combined_key_columns"))
                    figs = doubles = None
                    if "report" not in items:                              # without a report the model's own measures are the figures
                        figs, doubles = figures_for(cmp["model"], None, item["id"])
                    lines.append(_verify.line(kind, shown, cmp, figs=figs, doubles=doubles, notes=[basis] + _direct_lake_notes(ws, item["id"], shown, ctx),
                                              state_check=_verify.model_state(state_of(
                                                  lambda: read(("refreshes", item["id"]), _powerbi_refreshes, ws, item["id"], ctx)))))
                    if _ai_reach.on():                             # COPREAD1: a note and a field, never the state
                        lines[-1]["ai_reach"] = _powerbi_ai_reach(ws, item["id"], shown, ctx)
                        lines[-1].setdefault("notes", []).append(lines[-1]["ai_reach"]["said"])
                    if _direct_lake.on():                          # DLK1: off, the line is byte for byte as before
                        _dl_verify_line(lines[-1], actual, p, info, execute, workspace, source, schema, ctx)
                elif kind == "report":
                    actual = read(("reports", item["id"]), _item_definition_parts, ws, "reports", item["id"], headers)
                    bound.append(("report", shown, actual))
                    shape = _verify.report_shape(actual)
                    m_item = next((i for i in listing if i.get("type") == "SemanticModel" and str(i.get("id") or "").lower() == (shape["model_id"] or "")), None)
                    if not m_item:
                        lines.append(_verify.line(kind, shown, not_checked="the semantic model it is bound to is not in the workspace's item list, "
                                                                           "so its visuals and figures have nothing to be compared with"))
                        continue
                    model = _mc.from_tmdl(model_of(m_item))
                    notes = [f"Bound to the semantic model {m_item.get('displayName')}."]
                    if not shape["visuals"]:
                        cmp = {"differences": [], "checked": {}}
                        notes.append("The report has no visuals (one blank page, as empty_page=true makes it): nothing to compare.")
                    else:
                        cmp = _verify.compare_report(_report.definition_parts(model, m_item["id"], model_name=m_item.get("displayName") or "")["parts"], actual)
                    figs, doubles = figures_for(model, shape if shape["visuals"] else None, m_item["id"])
                    lines.append(_verify.line(kind, shown, cmp, figs=figs, doubles=doubles, notes=notes))
                elif kind == "ontology":
                    parts = _shared_parts(workspace, source, schema, shown, ctx)        # ON2: the shared ontology's path
                    if parts is None:
                        parts = _ontology.ontology_parts(p, shown, tables=tables, silver_schema=lay["silver"],
                                                         shared=_ontology_shared(shared_customer_spec(p, _shared_gold_schema()),   # MLC2
                                                                                 shared_concepts_spec(p, _shared_gold_schema())),   # XL1
                                                         **{k: info[k] for k in ("workspace_id", "item_id", "item_name",
                                                                                 "item_kind", "schema", "sql_endpoint")},
                                                         schemas_enabled=info.get("schemas_enabled"))
                    cmp = _verify.compare_ontology(parts, read(("ontologies", item["id"]), _item_definition_parts, ws, "ontologies",
                                                               item["id"], headers))
                    lines.append(_verify.line(kind, shown, cmp, state_check=_verify.ontology_state(shown, listing)))
                elif kind == "api":
                    import base64 as _b64
                    actual = read(("graphql", item["id"]), _graphql_definition, ws, item["id"], headers)
                    source_id, source_type = read(("source_for",), source_for, info["workspace_id"],
                                                  {"type": info["item_kind"], "id": info["item_id"]}, headers)
                    api_plan, _kept = _drift.keep_api_names(p, actual, confirmed)
                    writable = any(t["writable"] for t in _verify.api_shape(actual).values())
                    env = definition(api_plan, shown, info["workspace_id"], source_id, source_type, writable=writable, tables=tables)
                    part = next(x for x in env["definition"]["parts"] if x.get("path") == "graphql-definition.json")
                    lines.append(_verify.line(kind, shown, _verify.compare_api(json.loads(_b64.b64decode(part["payload"])), actual)))
                elif kind == "pipeline":
                    cross = _cross(info)
                    if not lakehouse and not cross:
                        lines.append(_verify.line(kind, shown, not_checked="the pipeline is built for a lakehouse source, and this source is not one"))
                        continue
                    content = json.loads(read(("dataPipelines", item["id"]), _item_definition_parts, ws, "dataPipelines", item["id"],
                                              headers).get("pipeline-content.json") or "{}")
                    by_id = {str(i.get("id")): i for i in listing if i.get("type") == "Notebook"}
                    names = {i: n.get("displayName") for i, n in by_id.items()}
                    ran = [s["notebook"] for s in _verify.pipeline_steps(content, names)]
                    known = len(ran) == 3 and all(n in names.values() for n in ran)
                    # WB2 (#55): the notebooks are read first, and the dry run is rebuilt with the schemas their parameter
                    # cells set (SILVER_SCHEMA, GOLD_SCHEMA), so a pipeline built with sap_silver/sap_gold is not "differs"
                    # for its schemas alone
                    sources: dict = {}
                    # VF1: the three notebooks and the pipeline's runs asked for at once, then taken one by one
                    later(("runs", item["id"]), _job_instances, ws, item["id"], headers)
                    nbs: dict = {}
                    for n in ([*ran[:2], f"{shown}_check"] if known else []):
                        nb = next((i for i in by_id.values() if str(i.get("displayName") or "").lower() == n.lower()), None)
                        if nb:
                            nbs[n] = nb
                            later(("notebooks", nb["id"]), _item_definition_parts, ws, "notebooks", nb["id"], headers)
                    for n, nb in nbs.items():
                        try:
                            reading(f"reading the notebook {n}")
                            sources[n.lower()] = read(("notebooks", nb["id"]), _item_definition_parts, ws, "notebooks", nb["id"],
                                                      headers).get("notebook-content.py") or ""
                        except Exception as e:                             # noqa: BLE001 - said on the notebook's own line
                            sources[n.lower()] = e
                    from . import layer_schemas as _ls
                    set_by = _ls.from_notebooks(v for v in sources.values() if isinstance(v, str))
                    p_lay = _ls.resolve("", "", found=set_by, found_from=f"the parameters of {shown}'s notebooks")
                    # W4: the dry run as create_pipeline makes it: in a build in another workspace, silver and gold are
                    # in a lakehouse there (_write_info, as Create chose it). When that lakehouse cannot be told, the
                    # pipeline's activities are still compared (they name only the notebooks and the source), and the
                    # notebooks' code is not checked, with the reason.
                    binfo, ginfo, why_not = info, None, ""
                    if cross:
                        binfo, refusal = _write_info(info, "The pipeline's silver notebook", ctx)
                        if not refusal:
                            ginfo, refusal = _gold_info(binfo, "", ctx)
                        if refusal:
                            binfo, why_not = None, str((json.loads(refusal) or {}).get("error") or "the build's lakehouse could not be told")
                    notes = []
                    key_note, keys_unknown, compare_src = "", "", sources

                    def pick(plan_):
                        # W4: a build whose semantic model reads gold wrote the gold notebook with its dimension views
                        # (W2); both dry runs are made, and the one the gold notebook in Fabric matches is the one compared
                        builds = []
                        for on_gold in (False, True):
                            tok = MODEL_ON_GOLD.set({"silver_schema": p_lay["silver"], "gold_schema": p_lay["gold"]} if on_gold else None)
                            try:
                                builds.append(_pipeline_build(plan_, binfo, schema, p_lay["silver"], p_lay["gold"], tables, False, shown,
                                                              ran[0] if known else "", ran[1] if known else "", gold_info=ginfo))
                            finally:
                                MODEL_ON_GOLD.reset(tok)
                        gold_src = sources.get(builds[0]["notebooks"][1]["name"].lower())
                        if isinstance(gold_src, str) and _verify.compare_notebook(builds[0]["notebooks"][1]["content"], gold_src)["differences"] \
                                and not _verify.compare_notebook(builds[1]["notebooks"][1]["content"], gold_src)["differences"]:
                            return builds[1], ["The gold notebook is the one of a build whose semantic model reads gold (dimension views included)."]
                        return builds[0], []

                    def keyed(b, srcs):
                        """W5: the silver and check notebooks with their source in Fabric, when it was read."""
                        return [(n, srcs[n["name"].lower()]) for n in (b["notebooks"][0], b["notebooks"][2])
                                if isinstance(srcs.get(n["name"].lower()), str)]
                    if binfo is not None:
                        build, said = pick(p)
                        notes += said
                        if keys_basis["how"] == "recorded" and _guessed_keys(p):
                            key_note = f"Keys as {keys_basis['said']}."
                        elif keys_basis["how"] == "unknown" and any(_verify.enforces_fewer_keys(n["content"], src) for n, src in keyed(build, sources)):
                            # W5: Fabric's notebooks enforce keys this dry run guessed: Create stood on a key check
                            # nobody recorded here; the keys are counted again (read-only) and the dry run on them is
                            # compared, without the dates of the checks
                            try:
                                counted = _recounted_keys(p, schema, execute, reading)
                            except Exception as e:                         # noqa: BLE001 - said on the two lines
                                counted, why = {}, ("the call's time budget ran out" if isinstance(e, TimeLimit) else _verify._why(e))
                            else:
                                why = "no key counted unique in the rows now" if not counted else ""
                            if counted:
                                from dataclasses import replace as _replace
                                b2, said2 = pick(_replace(p, checked_keys={**(getattr(p, "checked_keys", None) or {}), **counted}))
                                plain = {k: _without_check_date(v) if isinstance(v, str) else v for k, v in sources.items()}
                                if not any(_verify.compare_notebook(n["content"], src)["differences"] for n, src in keyed(b2, plain)):
                                    build, notes, compare_src = b2, list(said2), plain
                                    key_note = (f"Keys counted again against the rows now ({len(counted)} unique and never NULL), "
                                                "as no Krusgraph item recorded the key checks Create used; the dates of the checks "
                                                "are not compared.")
                                else:
                                    why = "the dry run on the keys counted again against the rows now does not match it either"
                            if not key_note:
                                keys_unknown = (f"{KEYS_UNKNOWN}: the notebook in Fabric enforces keys the plan only guessed, "
                                                f"and no Krusgraph item recorded the key checks Create used ({why}); run verify_build "
                                                "from the Krusgraph item that built it, or give the keys (keys=)")
                        expected = _pipeline_content(build, {n["name"]: n["name"] for n in build["notebooks"]}, ws)
                    else:
                        from . import pipeline as _pipeline_mod
                        label = f"{info['item_name']}.{schema}"
                        step_names = (ran[0] if known else f"silver_{_multi_schema.slug(schema)}", ran[1] if known else f"gold_{_multi_schema.slug(schema)}", f"{shown}_check")
                        expected = _pipeline_mod.pipeline_content(*step_names, label, ids={n: n for n in step_names}, workspace_id=ws)
                        build = None
                    cmp = _verify.compare_pipeline(expected, content, None, names, notebooks_known=known)
                    if cross and binfo is not None and binfo.get("target"):
                        notes.append(f"Built in another workspace than the source: silver and gold compared in the lakehouse "
                                     f"{binfo['target'].get('lakehouse')}.")
                    lines.append(_verify.line(kind, shown, cmp, state_check=_verify.pipeline_state(state_of(
                                                  lambda: read(("runs", item["id"]), _job_instances, ws, item["id"], headers))),
                                              notes=[f"Compared with silver tables in {p_lay['silver']} and gold views in {p_lay['gold']} "
                                                     f"({_pipeline_schemas_from(p_lay)}) and no schedule in the check."] + notes))
                    if build is None:                                      # W4: the activities only; each notebook said
                        for n in step_names:
                            lines.append(_verify.line("notebook", n, not_checked=f"its dry run needs the build's lakehouse: {why_not}"))
                        continue
                    for n in build["notebooks"]:                           # the three notebooks, each a line of its own
                        try:
                            src = sources.get(n["name"].lower())
                            if src is None:
                                reading(f"reading the notebook {n['name']}")
                                nb = next((i for i in by_id.values() if str(i.get("displayName") or "").lower() == n["name"].lower()), None)
                                if not nb:
                                    lines.append(missing("notebook", n["name"]))
                                    continue
                                src = _item_definition_parts(ws, "notebooks", nb["id"], headers).get("notebook-content.py") or ""
                            if isinstance(src, BaseException):
                                raise src
                            src = compare_src.get(n["name"].lower(), src) if isinstance(compare_src.get(n["name"].lower()), str) else src
                            is_keyed = n is build["notebooks"][0] or n is build["notebooks"][2]
                            cmp = _verify.compare_notebook(n["content"], src)
                            if is_keyed and keys_unknown and cmp["differences"]:         # W5: not "differs" on an unknown basis
                                lines.append(_verify.line("notebook", n["name"], not_checked=keys_unknown))
                                continue
                            lines.append(_verify.line("notebook", n["name"], cmp, notes=[key_note] if is_keyed and key_note else None))
                        except Exception as e:                             # noqa: BLE001
                            lines.append(_verify.line("notebook", n["name"], not_checked=not_read(e)))
            except Exception as e:                                         # noqa: BLE001 - one item not read is one line
                lines.append(_verify.line(kind, name, not_checked=not_read(e)))
        shared_line = _verify_shared(p, gold_schema or _shared_gold_schema(), execute, reading) if "pipeline" in items else None
        if shared_line:                                            # MLC2: the built shared customer, read back
            lines.append(shared_line)
        docs_line = _verify_document_links(p, gold_schema or _document_links_gold_schema(), execute, reading) if "pipeline" in items else None
        if docs_line:                                              # DL2: the built bridges, read back
            lines.append(docs_line)
    finally:
        getattr(conn.get("run"), "close", lambda: None)()
    lines.sort(key=_verify_group)                                  # VF1: read in VERIFY_READ_ORDER, said in VERIFY_ORDER
    out = _verify.result(lines, _budget.ran_out(), handover=_verify_handover(ws, found_items, listing, source, schema, info))
    _verify_which(out, items, listing, source, schema, info)
    if instead:
        out["instead"] = instead
    if _model_binding.enabled():                                   # BIND1: off by default; the answer is as before then
        _verify_bindings(out, bound, ws, listing, info, build_workspace or workspace, workspace if build_workspace else "")
    args = {"workspace": workspace, "source": source, "schema": schema, "keys": keys, "confirmed": confirmed}
    if out["fixes"]:
        out["next_steps"] = _verify_fix_steps(out["fixes"], args, items, build_workspace)
    out["note"] = ("Unit-tested with Fabric's REST API and the SQL endpoint replaced by test doubles (identical definitions, one "
                   "differing relationship, a model never refreshed, a doubled total). " + _tool_status.answer_note("verify_build"))
    if _mcp_apps.enabled():                                        # the cards' rows; with the flag off the answer has none
        out["checks"] = _verify_checks(out)
    return out


def _bind_names(*given: tuple[str, str]) -> dict:
    """BIND1: {workspace id: name} for the workspaces the call gave by name (an id given is no name)."""
    return {str(i).lower(): n for i, n in given if i and n and not _model_binding.is_id(n)}


def _verify_bindings(out: dict, bound: list, ws: str, listing, info: dict, build_ws_given: str, source_ws_given: str) -> None:
    """BIND1: where the semantic model verify_build read gets its tables, and which model the report is bound to,
    against the workspace each sits in (model_binding). Uses the definitions already read; reads nothing more. A
    mismatch is one more line in `bindings` and in result_lines."""
    src_ws = str(info.get("workspace_id") or "").lower()
    names = _bind_names((ws, build_ws_given), (src_ws, source_ws_given or (build_ws_given if src_ws == str(ws).lower() else "")))
    hosts = {str(info.get("sql_endpoint") or "").lower(): src_ws} if info.get("sql_endpoint") else {}
    allowed = {src_ws} if source_ws_given else set()                # a build in another workspace reads the source's, on purpose
    models = {str(i.get("id") or "").lower(): ws for i in listing if i.get("type") == "SemanticModel"}
    model_names = {str(i.get("id") or "").lower(): i.get("displayName") or "" for i in listing if i.get("type") == "SemanticModel"}
    found = []
    for kind, name, parts in bound:
        if kind == "semantic_model":
            found += _model_binding.check_model(name, ws, parts, names, hosts, allowed)
        else:
            found += _model_binding.check_report(name, ws, parts, models, names, model_names)
    out["bindings"] = _model_binding.block(found)
    out["result_lines"] = out["result_lines"] + [ln["said"] for ln in found if ln["state"] == _model_binding.DIFFERS]


def _verify_handover(ws: str, found_items: dict, listing, source: str, schema: str, info: dict) -> dict | None:
    """OC10: the Hand-over block (handover.block) for what verify_build found built: the semantic model and the ontology
    it was given and found in the workspace, and the data agents Krusgraph built from this source and schema
    (after_create.built_from_plan on the workspace's item list; verify_build does not read an agent back). None when
    none of them is there; a failure here never changes the verdicts."""
    from . import handover as _handover
    try:
        built: dict = {k: found_items[k] for k in ("semantic_model", "ontology") if found_items.get(k)}
        agents = _after_create.built_from_plan(listing, source, schema, info.get("item_name")).get("data_agent") or []
        if agents:
            low = {str(a).lower() for a in agents}
            built["data_agent"] = [i for i in listing or [] if i.get("type") == "DataAgent"
                                   and str(i.get("displayName") or "").lower() in low]
        return _handover.block(ws, built)
    except Exception:                                              # noqa: BLE001 - the hand-over is extra, never the verdict
        return None


def _verify_shared(p, gold_schema: str, execute, reading) -> dict | None:
    """MLC2: one verify line for the customer shared across the systems, when the build had one (SHARED_CUSTOMER): its
    gold tables read back on the SQL endpoint (counts only) and compared with the dry run (cross_match.readback): every
    table there, each customer row in the crosswalk once, every check of the notebook 0. None without a shared customer."""
    sc = shared_customer_spec(p, gold_schema)
    if not sc:
        return None
    from . import cross_match as _X
    name = "Customer across " + _X.and_list([sc["names"].get(x, x) for x in sc["systems"]])
    try:
        reading("reading the shared customer's gold tables")
        acc = _X.accepted((SHARED_CUSTOMER.get() or {}).get("matches"))
        got = _X.readback(acc, _X.dotted(p.schema), execute, gold_schema)
    except Exception as e:                                         # noqa: BLE001 - said on its own line
        return _verify.line("shared_customer", name, not_checked=_verify._why(e))
    if got["state"] == "not_checked":
        return _verify.line("shared_customer", name, not_checked=got["why"])
    ln = _verify.line("shared_customer", name, {"differences": [{"said": d} for d in got["differences"]],
                                                 "checked": {"gold_tables": len(sc["tables"]), "checks": len(sc["checks"])}},
                      notes=[sc["survivorship"]["line"]])
    ln["counts"] = got["counts"]
    return ln


def _document_links_gold_schema() -> str:
    return (DOCUMENT_LINKS.get() or {}).get("gold_schema") or "gold"


def _verify_document_links(p, gold_schema: str, execute, reading) -> dict | None:
    """DL2: one verify line for the bridges of the accepted document links, when the build had any (DOCUMENT_LINKS):
    each read back on the SQL endpoint (counts only) and the gold notebook's checks counted again
    (document_links.readback). None without an accepted link."""
    spec = document_links_spec(p, gold_schema)
    if not spec:
        return None
    from . import document_links as _DL
    name = "Document link bridges (" + ", ".join(spec["tables"]) + ")"
    try:
        reading("reading the document links' bridge tables")
        acc = _DL.accepted((DOCUMENT_LINKS.get() or {}).get("links"))
        acc = [m for m in acc if m["id"] in spec["links"]]
        got = _DL.readback(acc, execute, gold_schema)
    except Exception as e:                                         # noqa: BLE001 - said on its own line
        return _verify.line("document_links", name, not_checked=_verify._why(e))
    if got["state"] == "not_checked":
        return _verify.line("document_links", name, not_checked=got["why"])
    ln = _verify.line("document_links", name, {"differences": [{"said": d} for d in got["differences"]],
                                                "checked": {"bridges": len(spec["tables"]), "checks": len(spec["checks"])}},
                      notes=[spec["model"]["line"]])
    ln["counts"] = got["counts"]
    return ln


@mcp.tool(title="Verify what was built (by rules, no AI)", annotations=RO)
@safe
def verify_build(workspace: _p.Workspace, source: _p.Source, items: _p.VerifyItems, schema: _p.Schema = "dbo", keys: _p.Keys = None,
                 confirmed: _p.Confirmed = None, tables: _p.TablesOnly = None, silver_schema: _p.ReadSilverSchema = "",
                 source_workspace: _p.VerifySourceWorkspace = "", ctx: Context = None) -> str:
    """After a Create: verifies built items by rules, not by AI: reads each back against its dry run, recounts a
    report's cards from the rows, flags doubled totals and what never refreshed or ran. Requires workspace, source
    and items. Returns JSON per item: verified, differs or not checked, and why. Changes nothing.
    Errors: {error, kind, hint}."""
    return json.dumps(_verify_built(workspace, source, items, schema, keys, confirmed, tables, ctx, silver_schema=silver_schema,
                                    source_workspace=source_workspace),
                      indent=2, default=str)


@mcp.tool(title="Starter pack for an app on a GraphQL API", annotations=RO)
@safe
def app_starter(workspace: _p.Workspace, api: _p.StarterApi, ctx: Context = None) -> str:
    """Generates a starter pack for an app on an API for GraphQL item: a Lovable prompt, connection details, five GraphQL
    queries that follow the relationships, a Supabase edge function and the portal steps left. Requires workspace
    and an API that create_backend has created. Returns JSON {lovable_prompt, connection, queries, checklist,
    backend, note}. Changes nothing; app_readiness lists what the API lacks. Errors: {error, kind, hint}."""
    headers = _headers(ctx)
    workspace_id = _workspace_id(workspace, headers)
    api_id = _api_id(workspace_id, api, headers)
    if not api_id:
        return json.dumps({"error": f"no API for GraphQL named {api!r} in workspace {workspace}", "kind": "not_found",
                           "hint": "list_sources lists the GraphQL APIs in a workspace; create_backend creates one."}, indent=2)
    description = describe_definition(_graphql_definition(workspace_id, api_id, headers))
    from .deploy import endpoint_url
    return json.dumps(_app_starter.starter(description, endpoint_url(workspace_id, api_id), api, workspace_id), indent=2)


@mcp.tool(title="What an app still needs on an API or a model", annotations=RO)
@safe
def app_readiness(workspace: _p.Workspace, api: _p.ReadinessApi = "", semantic_model: _p.ReadinessModel = "", ctx: Context = None) -> str:
    """Checks what an app still needs. Only for an API the user names (keys, relationships, write access, introspection,
    permissions) or a semantic model an app will be built from in Power BI Desktop for Apps; a schema's check is
    validate_plan. Returns JSON {checks, missing, unknown, verdict}, each with its next step. Changes nothing.
    Errors: {error, kind, hint}."""
    if semantic_model:
        return json.dumps(_model_app_readiness(workspace, semantic_model, ctx), indent=2)
    if not api:
        return json.dumps({"error": "Name the API for GraphQL (`api`) or the semantic model (`semantic_model`) the app is built on.",
                           "kind": "bad_input", "hint": "list_sources lists the GraphQL APIs in a workspace; the Fabric portal shows its "
                                                        "semantic models."}, indent=2)
    headers = _headers(ctx)
    workspace_id = _workspace_id(workspace, headers)
    api_id = _api_id(workspace_id, api, headers)
    if not api_id:
        asked = _which_one(workspace_id, api, headers)                 # n218: a word that may mean a schema or a source
        if asked:
            return json.dumps(asked, indent=2)
        return json.dumps({"error": f"no API for GraphQL named {api!r} in workspace {workspace}", "kind": "not_found",
                           "hint": "list_sources lists the GraphQL APIs in a workspace; create_backend creates one."}, indent=2)
    description = describe_definition(_graphql_definition(workspace_id, api_id, headers))
    from .deploy import endpoint_url
    endpoint = endpoint_url(workspace_id, api_id)
    r = requests.post(endpoint, headers=headers, json={"query": _readiness.INTROSPECTION_QUERY, "variables": {}}, timeout=60)
    status = getattr(r, "status_code", 200)
    try:
        body = r.json() if status < 400 else {}
    except ValueError:
        body = {}
    return json.dumps(_readiness.assess(description, _readiness.classify_probe(status, body), endpoint, api), indent=2)


def _model_app_readiness(workspace: str, model: str, ctx) -> dict:
    """FA1: app_readiness for a semantic model (model_readiness.py), read with getDefinition (TMDL)."""
    from . import model_readiness as _mr
    headers = _headers(ctx)
    workspace_id = _workspace_id(workspace, headers)
    item = {"id": model} if _GUID.match(model.strip()) else find_item_by_name(workspace_id, model, headers, ("SemanticModel",))
    if not item:
        return {"error": f"no semantic model named {model!r} in workspace {workspace}", "kind": "not_found",
                "hint": "Check the name in the Fabric portal (the model's own name, not its report's), or pass its id."}
    try:
        parts = _item_definition_parts(workspace_id, "semanticModels", item["id"], headers, fmt="TMDL")
    except requests.HTTPError as e:
        status = int(getattr(e.response, "status_code", 0) or 0)
        if status in (401, 403):
            return {"error": f"Fabric refused reading the definition of {model!r} (HTTP {status}): it needs the delegated permission "
                             f"{MODEL_READ_SCOPE} and write permission on the model.", "kind": "consent", "scope": MODEL_READ_SCOPE,
                    "hint": "The operator adds the permission to the Entra app and an administrator consents (docs/SCOPES.md); it is "
                            "the same one create_semantic_model needs."}
        raise
    out = _mr.assess(parts, model)
    out["read_with"] = "Fabric getDefinition (TMDL)"
    return out


def _which_one(workspace_id: str, word: str, headers: dict) -> dict | None:
    """n218: app_readiness was called with a name no API has exactly ("shop", meant as the schema shop). When APIs or
    sources carry the word, the answer asks which one the user means instead of guessing; None when nothing does."""
    w = str(word or "").strip().lower()
    if not w:
        return None
    try:
        items = _workspace_items(workspace_id, headers)
    except Exception:  # noqa: BLE001 - the plain not_found answer stands
        return None
    apis = sorted(it["displayName"] for it in items if it.get("type") == "GraphQLApi" and w in str(it.get("displayName", "")).lower())
    sources = sorted(it["displayName"] for it in items if it.get("type") in SOURCE_ITEM_TYPES)
    if not apis:                                                         # the plain not_found answer stands
        return None
    choices = [{"meaning": "an API for GraphQL", "tool": "app_readiness", "api": a} for a in apis]
    choices += [{"meaning": f"the schema {word!r} in {s} (its keys and links)", "tool": "validate_plan", "source": s, "schema": word}
                for s in sources[:5]]
    return {"ask": f"Which {word!r} do you mean? No API for GraphQL is named {word!r}.", "choices": choices,
            "hint": "Ask the user which one they mean. To check a schema's keys and links against the rows, use "
                    "validate_plan with that source and schema; app_readiness is only for an API for GraphQL."}


def _workspace_items(workspace: str, headers: dict) -> list[dict]:
    """Every item in the workspace (id, displayName, type), all pages (lineage.rest_items)."""
    return _lineage.rest_items(workspace, headers)


def _model_display_name(workspace_id: str, model_id: str, headers: dict) -> str:
    """n180: the model's own name for the report's title and description, when the model is given by id (the Krusgraph
    Model editor sends the id of the model it just created). On 9 November 2026 the title read "Overview · 3cd7bfba-…".
    GET /workspaces/{ws}/items/{id}; the id itself when Fabric does not answer."""
    from .deploy import send
    try:
        r = send("get", f"{FABRIC}/v1/workspaces/{workspace_id}/items/{model_id}", headers, write=False, timeout=30)
        if getattr(r, "status_code", 0) < 400:
            return str((r.json() or {}).get("displayName") or model_id)
    except Exception:  # noqa: BLE001 — a title with the id is better than no report
        pass
    return model_id


def _item_definition_parts(workspace: str, route: str, item_id: str, headers: dict, fmt: str | None = None) -> dict[str, str]:
    """{path: text} of an item's definition (lineage.rest_definition_parts)."""
    return _lineage.rest_definition_parts(workspace, route, item_id, headers, fmt)


def _lineage_edges(workspace_id: str, item: dict, schema: str, tables: set[str], headers: dict, execute=None,
                   deadline: float | None = None) -> tuple[list[dict], list[dict]]:
    """Edges table -> object over every item in the workspace that can be read, plus the items that could not
    (lineage.workspace_edges, with this module's readers so the tests can stand in for Fabric)."""
    rows, view_skip = None, []
    if execute is not None:
        try:
            rows = list(execute(_lineage.VIEW_USAGE_SQL))
        except Exception:  # noqa: BLE001 — an endpoint without INFORMATION_SCHEMA.VIEW_TABLE_USAGE: try the sys view
            try:
                rows = list(execute(_lineage.VIEW_USAGE_SQL_SYS))
            except Exception as e:  # noqa: BLE001
                rows = []
                view_skip.append(_lineage.skipped_item("views on the SQL endpoint", "View", e, "reading view dependencies"))
    edges, skipped = _lineage.workspace_edges(workspace_id, item, schema, tables, headers, rows, items=_workspace_items,
                                              graphql_definition=_before(deadline, _graphql_definition),
                                              definition_parts=_before(deadline, _item_definition_parts))
    return edges, skipped + view_skip


@mcp.tool(title="Lineage: what builds on a source's tables", annotations=RO)
@safe
def lineage(workspace: _p.Workspace, source: _p.Source, schema: _p.Schema = "dbo", table: _p.LineageTable = None,
            format: _p.LineageFormat = "graph", runs: _p.LineageRuns = None, ctx: Context = None) -> str:
    """Shows which Fabric items in the workspace build on a source's tables: GraphQL APIs, semantic models, SQL
    endpoint views and data agents. Requires workspace and source. Returns JSON: a graph (nodes, edges), items per
    table, unused tables, items that could not be read, and with table, what a change to it reaches;
    format="openlineage" returns OpenLineage events; runs=<pipeline or notebook> returns its latest runs,
    per-activity status and Fabric's error text with a heuristic category and next step. Read-only. Errors: {error, kind, hint}."""
    if runs:                                                                # n143: run results, no SQL connection
        return _run_results(workspace, runs, ctx)
    s, execute = _connected(workspace, source, schema, ctx)
    schema = s.schema                                   # n175: the name the metadata returns
    try:
        headers = _headers(ctx)
        workspace_id = _workspace_id(workspace, headers)
        item = _resolve_source(workspace_id, source, headers)
        tables = [t.name for t in s]
        edges, skipped = _lineage_edges(workspace_id, item, schema, set(tables), headers, execute=execute)
        from . import critical as _critical
        bearing = None
        if _critical.enabled() and format != "openlineage":    # GRAPH2d: what the schema graph loses (KRUSGRAPH_CRITICAL_TABLES)
            cp = _hosted_plan(s, None, None, execute)
            bearing = (_critical.table_impact(cp, table) if table
                       else _critical.analyze(cp, keep=None, summary=True))
        if format == "openlineage":                                         # n125: the graph as OpenLineage events
            from datetime import datetime, timezone
            from . import openlineage as _ol
            checks = _evidence.validate(_hosted_plan(s, None, None, execute), execute)["relationships"]
            graph = _lineage.graph(item, schema, tables, edges, skipped)
            evs = _ol.events(graph, s, workspace_id, item, created_ids=_ol.created_ids(_workspace_items(workspace_id, headers)),
                             checks=checks, event_time=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
            return json.dumps(_ol.answer(graph, evs, checked=bool(checks)), indent=2, default=str)
    finally:
        getattr(execute, "close", lambda: None)()
    out = _lineage.graph(item, schema, tables, edges, skipped)
    from . import sap_move as _sap_move
    if (moved := _sap_move.reports(edges)) is not None:                # SAPMIG1: only with KRUSGRAPH_SAP_MOVE
        out["sap_move"] = moved
    if table:
        out["impact"] = _lineage.impact(out, table)
        if bearing is not None and "error" not in out["impact"]:
            out["impact"]["schema_graph"] = bearing
    elif bearing is not None:
        out["critical"] = bearing
    return json.dumps(out, indent=2, default=str)


def _job_instances(workspace: str, item_id: str, headers: dict) -> list[dict]:
    """GET /v1/workspaces/{ws}/items/{id}/jobs/instances, following continuationUri for at most three pages
    (fabric-rest-api-specs platform/swagger.json, JobScheduler_ListItemJobInstances). A read: 429/503 are asked again."""
    from .deploy import send, Budget
    out, url, pages = [], f"{FABRIC}/v1/workspaces/{workspace}/items/{item_id}/jobs/instances", 0
    while url and pages < 3:
        r = send("get", url, headers, write=False, budget=Budget(60), timeout=30)
        r.raise_for_status()
        body = r.json()
        out += body.get("value", [])
        url, pages = _next_page(body, url), pages + 1
    return out


def _run_results(workspace: str, name: str, ctx) -> str:
    """lineage with runs=: the run results of a pipeline or notebook (run_results.py). Only GETs and getDefinition."""
    from . import run_results as _rr
    headers = _headers(ctx)
    ws = _workspace_id(workspace, headers)
    hosted = _tool_status.STATUS["lineage"].available == _tool_status.HOSTED
    out = _rr.answer(ws, name, _workspace_items(ws, headers), lambda w, i: _job_instances(w, i, headers),
                     lambda w, route, i: _item_definition_parts(w, route, i, headers), hosted)
    if "error" not in out:
        out["note"] = ("Run results: unit-tested with Fabric's REST API replaced by a test double; not yet run against a "
                       "live workspace (lineage's graph has its own status in docs and tool_status).")
    return json.dumps(out, indent=2, default=str)


def _graphql_definition(workspace: str, api_id: str, headers: dict) -> dict:
    """graphql-definition.json of an API for GraphQL item (lineage.rest_graphql_definition)."""
    return _lineage.rest_graphql_definition(workspace, api_id, headers)


def describe_definition(body: dict) -> dict:
    """Types, their fields and relationships, in the names a query uses."""
    types = []
    for ds in body.get("datasources", []):
        for o in ds.get("objects", []):
            actions = o.get("actions", {})
            types.append({
                "type": o.get("graphqlType"),
                # Fabric names the list query after the type in the plural: audit_log -> audit_logs, orders -> orders
                "query_field": o.get("graphqlType") if str(o.get("graphqlType", "")).endswith("s") else f"{o.get('graphqlType')}s",
                "source": o.get("sourceObject"),
                "fields": list((o.get("fieldMappings") or {}).values()),
                "relationships": [{"field": r.get("field"), "to": r.get("targetObject"), "cardinality": r.get("cardinality")}
                                  for r in o.get("relationships", [])],
                "by_key": actions.get("Query_by_pk") == "Enabled",
                "writable": any(actions.get(a) == "Enabled" for a in ("Create", "Update", "Delete")),
            })
    return {"types": types,
            "how_to_query": "{ <query_field>(first: 10, filter: {...}, orderBy: {...}) { items { <fields> <relationship> { ... } } } }"}


@mcp.tool(title="Describe a GraphQL API", annotations=RO)
@safe
def describe_backend(workspace: _p.Workspace, api: _p.StarterApi, ctx: Context = None) -> str:
    """Describes an API for GraphQL item in the names a query uses: types, list query fields, fields and relationships.
    Requires workspace and api (list_sources lists them). Returns JSON {types: [{type,
    query_field, source, fields, relationships, by_key, writable}], how_to_query}. Read from the definition
    (introspection may be off); changes nothing. Errors: {error, kind, hint}."""
    headers = _headers(ctx)
    workspace = _workspace_id(workspace, headers)
    api_id = _api_id(workspace, api, headers)
    if not api_id:
        return json.dumps({"error": f"no API for GraphQL named {api!r} in workspace {workspace}", "kind": "not_found",
                           "hint": "list_sources lists the GraphQL APIs in a workspace."}, indent=2)
    return json.dumps(describe_definition(_graphql_definition(workspace, api_id, headers)), indent=2)


@mcp.tool(title="Suggest a GraphQL or T-SQL query for a question (runs nothing)", annotations=RO)
@safe
def answer_query_draft(workspace: _p.Workspace, source: _p.Source, question: _p.Question, tables: _p.QuestionTables, schema: _p.Schema = "dbo", api: _p.QuestionApi = None,
                       keys: _p.Keys = None, confirmed: _p.Confirmed = None, show_personal_data: _p.ShowPersonalData = False,
                       ctx: Context = None) -> str:
    """Turns a question in Swedish or English about given tables into T-SQL over the plan's safest join path, and with api
    into GraphQL in that API's field names, or says why GraphQL cannot answer it. Requires workspace, source,
    question and tables. Returns JSON with the query, each join step with its rule, and what it assumed. Runs
    nothing; query_graphql runs the GraphQL version. Errors: {error, kind, hint}."""
    from . import answers as _answers
    p, _, headers = _plan(workspace, source, schema, keys, confirmed, ctx)
    schema = p.schema.schema                                   # n175: the name the metadata returns
    description = None
    if api:
        workspace_id = _workspace_id(workspace, headers)
        api_id = _api_id(workspace_id, api, headers)
        if not api_id:
            return json.dumps({"error": f"no API for GraphQL named {api!r} in workspace {workspace}", "kind": "not_found",
                               "hint": "list_sources lists the GraphQL APIs in a workspace; leave api out for the T-SQL alone."}, indent=2)
        description = describe_definition(_graphql_definition(workspace_id, api_id, headers))
    return _bounded(_answers.draft(p, question, tables, description, api, show_personal_data), MAX_RESULT_CHARS)


def _check_query(query: str) -> str | None:
    """The read-only guard: one GraphQL query operation (fragments allowed), else the refusal as JSON."""
    from graphql import GraphQLError, OperationType, parse
    from graphql.language import FragmentDefinitionNode, OperationDefinitionNode
    try:
        document = parse(query, max_tokens=10000)
    except GraphQLError as e:
        return json.dumps({"error": f"The query is not valid GraphQL: {e.message}", "kind": "invalid_query",
                           "hint": "Fix the syntax; describe_backend lists the types, fields and relationships to use."})
    operations = [node for node in document.definitions if isinstance(node, OperationDefinitionNode)]
    if any(node.operation != OperationType.QUERY for node in operations):
        return json.dumps({"error": "Mutations and subscriptions are not allowed through this tool; it only reads.",
                           "kind": "read_only",
                           "hint": "Ask a question instead (a query). Changes to data belong in Fabric itself or in an app "
                                   "that uses the API with its own permissions."})
    if len(operations) != 1 or any(not isinstance(node, (OperationDefinitionNode, FragmentDefinitionNode))
                                   for node in document.definitions):
        return json.dumps({"error": "Send exactly one GraphQL query operation (fragments are allowed).", "kind": "invalid_query",
                           "hint": "Split several operations into separate calls."})
    return None


@mcp.tool(title="Run a GraphQL query", annotations=RO)
@safe
def query_graphql(workspace: _p.Workspace, api: _p.Api, query: _p.Query = "", variables: _p.Variables = None, question: _p.GraphqlQuestion = None,
                  tables: _p.GraphqlTables = None, source: _p.GraphqlSource = None, schema: _p.Schema = "dbo", ctx: Context = None) -> str:
    """Runs a read-only GraphQL query against an API for GraphQL item, or one built from question as
    answer_query_draft does. Requires workspace and api, plus query, or question with tables and source. Returns JSON
    with the data, size-bounded, and for a question the query used. Mutations and subscriptions: refused.
    Errors: {error, kind, hint}."""
    import requests
    if not query and not question:
        return json.dumps({"error": "Give a GraphQL query, or a question with the tables it is about.", "kind": "bad_input",
                           "hint": "answer_query_draft shows the query a question becomes before anything runs."})
    suggestion = None
    if not query:
        if not tables or not source:
            return json.dumps({"error": "A question needs `tables` (the tables it is about) and `source` (the lakehouse or warehouse the API reads).",
                               "kind": "bad_input", "hint": "list_sources shows the sources; answer_query_draft previews the query."})
        from . import answers as _answers
        p, _, headers = _plan(workspace, source, schema, None, None, ctx)
        schema = p.schema.schema                                   # n175: the name the metadata returns
        workspace_id = _workspace_id(workspace, headers)
        api_id = _api_id(workspace_id, api, headers)
        if not api_id:
            return json.dumps({"error": f"no API for GraphQL named {api!r} in workspace {workspace}", "kind": "not_found",
                               "hint": "list_sources lists the GraphQL APIs in a workspace."}, indent=2)
        draft = _answers.draft(p, question, tables, describe_definition(_graphql_definition(workspace_id, api_id, headers)), api)
        if draft.get("not_understood"):                   # never run an answer to a different question
            return json.dumps({"error": "Part of the question was not understood, so nothing was run: " + "; ".join(draft["not_understood"]),
                               "kind": "not_understood", "not_understood": draft["not_understood"], "understood": draft["understood"],
                               "hint": "Rephrase without it, or take the T-SQL from answer_query_draft and add the condition. "
                                       + _answers.TSQL_RUNS_WHERE, "tsql": draft["tsql"]}, indent=2)
        if not draft["graphql"].get("query"):
            return json.dumps({"error": f"This question has no GraphQL form on {api!r}: {draft['graphql'].get('not_possible')}",
                               "kind": "unsupported", "understood": draft["understood"],
                               "hint": "Nothing was run. " + _answers.TSQL_RUNS_WHERE, "tsql": draft["tsql"]}, indent=2)
        query = draft["graphql"]["query"]
        suggestion = {"question": question, "query": query, "understood": draft["understood"], "path": draft["path"],
                      "assumptions": draft["assumptions"], "notes": draft["graphql"].get("notes", [])}
    refused = _check_query(query)
    if refused:
        return refused
    headers = _headers(ctx)
    workspace = _workspace_id(workspace, headers)
    if len(api) == 36 and api.count("-") == 4:
        api_id = api
    else:
        item = find_item_by_name(workspace, api, headers, ("GraphQLApi",))
        api_id = item["id"] if item else None
    if not api_id:
        return json.dumps({"error": f"no API for GraphQL named {api!r} in workspace {workspace}", "kind": "not_found",
                           "hint": "list_sources lists the GraphQL APIs in a workspace (by name or id)."}, indent=2)
    r = requests.post(f"{FABRIC}/v1/workspaces/{workspace}/graphqlapis/{api_id}/graphql", headers=headers,
                      json={"query": query, "variables": variables or {}}, timeout=100)
    status = getattr(r, "status_code", 200)
    if status in (401, 403, 404, 429) or status >= 500:
        return json.dumps(classify_http(status, getattr(r, "text", ""), f"querying {api!r} in workspace {workspace}"), indent=2)
    try:
        body = r.json()
    except ValueError:
        body = {"http": r.status_code, "text": r.text[:2000]}
    if isinstance(body, dict) and body.get("errors") and not body.get("data"):     # n87: Fabric refused the query: say it in words
        said = "; ".join(str(e.get("message", e)) if isinstance(e, dict) else str(e) for e in body["errors"][:5])
        body = {"error": f"Fabric's API for GraphQL refused the query: {said}", "kind": "invalid_query",
                "hint": "describe_backend lists the API's types, fields and relationships by their exact names; fix the query "
                        "with those.", **body}
    if suggestion is not None:
        body = {"suggested": suggestion, "result": body}
    return _bounded(body, MAX_RESULT_CHARS)


@mcp.tool(title="Publish data products to the OneLake catalog (dry run by default)", annotations=WRITE, confirm=True)   # FOLLOW1
@safe
def publish_catalog(workspace: _p.Workspace, source: _p.Source, schema: _p.Schema = "dbo", items: _p.CatalogItems = None,
                    owner: _p.CatalogOwner = None, check_rows: _p.CatalogCheckRows = True, dry_run: _p.DryRun = True,
                    confirm: _p.CatalogConfirm = None, ctx: Context = None) -> str:
    """Prepares the OneLake catalog entry of each data product the plan proves: description, owner, proposed domain,
    tags, glossary terms, row-check evidence and quality rules. Requires workspace and source. Returns JSON with the
    product cards, the diff of what it would write as you (item descriptions, existing tags), a confirm value, the undo
    calls and handover files for what needs a Fabric admin, a Purview steward or a reviewer. Never endorses. Changes
    Fabric only with dry_run=false, the confirm, and a workspace the operator allows. Errors: {error, kind, hint}."""
    from datetime import date as _date
    from . import catalog_publish as _cp
    from .catalog_publish import fabric_io as _io, writes as _cw
    validation = None
    if check_rows:
        s, execute = _connected(workspace, source, schema, ctx)
        try:
            p = _hosted_plan(s, None, None, execute)
            validation = _evidence.validate(p, execute)
        finally:
            getattr(execute, "close", lambda: None)()
    else:
        p, _, _ = _plan(workspace, source, schema, None, None, ctx)
    _tool_result.create_step(_tool_result.PLAN_READ)         # FOLLOW1: a no-op unless KRUSGRAPH_PROGRESS and a token
    schema = p.schema.schema
    headers = _headers(ctx)
    ws = _workspace_id(workspace, headers)
    item = _resolve_source(ws, source, headers)
    get = _io.reader(headers)
    listed = _io.items(get, ws)
    chosen = _io.pick(listed, item.get("id"), set(), schema, items)
    tenant, readable = _io.tenant_tags(get)
    on_items = list({t.get("id"): t for it in listed for t in it.get("tags") or [] if t.get("id")}.values())
    owners = None
    if owner:
        owners = {d["slug"]: owner for d in _domains.propose_plan(p, validation)["domains"]}
    out = _cp.prepare(p, schema, ws, chosen, source=item.get("displayName") or source, validation=validation,
                      checked_on=_date.today().isoformat() if validation else None, owners=owners,
                      tenant_tags=tenant, tags_readable=readable, workspace_tags=on_items)
    _tool_result.create_step(_tool_result.DEFINITION_BUILT)  # FOLLOW1
    if dry_run:
        _confirm_writes.unshown("writes", out["writes"])            # HASHGAP1: every write, whatever _bounded leaves out
        out = _cp.for_chat(out)
        out["note"] = ("A dry run: nothing was written. Check the diff; to write as you, call again with dry_run=false and "
                       "this confirm. The handover files are for the people named in them; domain_draft gives the contracts.")
        return _bounded(out, MAX_RESULT_CHARS)
    try:
        if _tool_result.active():                            # FOLLOW1: "sending" only once the guard lets the writes go
            _cw.check_write(ws, out["writes"], confirm)
            _tool_result.create_step(_tool_result.SENDING)
        done = _cp.apply(out, ws, confirm, _io.sender(headers))
        _tool_result.create_step(_tool_result.ANSWERED)
    except _cw.NotAllowed as e:
        return json.dumps({"error": str(e), "kind": "not_allowed", "hint": "Nothing was written. The dry run's diff and "
                           "handover files stay yours to use."}, indent=2)
    return _bounded({"summary": out["summary"], "results": done["results"], "undo": done["undo"],
                     "handover": _cp.for_chat(out)["handover"], "note": "Written as you. undo lists the calls that put back what was there."},
                    MAX_RESULT_CHARS)


MAX_RESULT_CHARS = 60000


def _bounded(body, limit: int, hint: str = "Ask for fewer fields or page with first:/after.", drop: tuple[str, ...] = ()) -> str:
    """JSON of at most `limit` characters, always valid (fabric_backend.compact.bounded)."""
    return _compact.bounded(body, limit, hint, drop)


# Q2: Krusgraph Migrate, from Qlik to Power BI (qlik_tools.py): a load script to a plan, measure drafts and a
# reconciliation draft. Read-only, fixed rules, no connection to Qlik; only qlik_plan may read Fabric, and only when a
# workspace and a source are named. Registered here because the three answers use _bounded.
from . import qlik_tools as _q  # noqa: E402


@mcp.tool(title=_q.TITLES["qlik_plan"], annotations=RO)
@safe
@_q.bad_input
def qlik_plan(script: _q.Script, workspace: _q.OptionalWorkspace = None, source: _q.OptionalSource = None,
              schema: _q.LandedSchema = "dbo", tables: _q.TableNames = None, detail: _q.Detail = "summary",
              ctx: Context = None) -> str:
    """Reads a Qlik load script: its tables, keys and associations as a plan, each synthetic key in one of five
    cases, circular references and a proposed star schema. Requires script. With workspace and source it counts keys
    and links in the landed tables; otherwise it counts nothing and reads nothing in Fabric. Returns JSON: plan.keys
    and plan.confirmed for the planning tools, statements not read, kg_card. Fixed rules, no AI model, no connection
    to Qlik. Not tested on a customer's Qlik installation. Errors: {error, kind, hint}."""
    if bool(workspace) != bool(source):
        raise ValueError("Give workspace and source together to count in the landed tables, or neither.")
    if not workspace:
        return _bounded(_q.plan_answer(script, None, schema, tables, detail), MAX_RESULT_CHARS)
    landed, execute = _connected(workspace, source, schema, ctx)
    try:
        return _bounded(_q.plan_answer(script, execute, landed.schema, tables, detail, dialect=getattr(execute, "dialect", _q.TSQL)),
                        MAX_RESULT_CHARS)
    finally:
        getattr(execute, "close", lambda: None)()


@mcp.tool(title=_q.TITLES["qlik_measures_draft"], annotations=RO)
@safe
@_q.bad_input
def qlik_measures_draft(measures: _q.Measures, script: _q.OptionalScript = None, tables: _q.TableNames = None,
                        tmdl: _q.Tmdl = False) -> str:
    """Drafts DAX from Qlik master measures or chart expressions by fixed rules, each labelled translated,
    suggested (with when it may differ from Qlik) or not_translated (with the reason). Requires measures. Covers Sum,
    Min, Max, Avg, Count, arithmetic, If, literal set modifiers and TOTAL; not Aggr, P(), E(), searches, alternate
    states or run-time dollar-sign expansion. Returns JSON with counts and kg_card. Runs no Qlik and no DAX; creates
    nothing; no AI model. Errors: {error, kind, hint}."""
    return _bounded(_q.measures_answer(measures, script, tables, tmdl), MAX_RESULT_CHARS)


@mcp.tool(title=_q.TITLES["qlik_reconcile_draft"], annotations=RO)
@safe
@_q.bad_input
def qlik_reconcile_draft(script: _q.Script, kpis: _q.Kpis, schema: _q.LandedSchema = "dbo", tolerance: _q.Tolerance = 0.005,
                         results: _q.Results = None, tables: _q.TableNames = None, confirmed: _q.Relationships = None) -> str:
    """Writes one T-SQL statement per KPI: the values exported from Qlik, the same KPI computed on the migrated
    tables at the same grain, and the comparison (qlik_value, new_value, difference, status). Requires script and
    kpis. Runs nothing and reads nothing in Fabric; with results (the rows a statement returned) it fills the
    comparison in. A KPI no rule covers gets no SQL and the reason; a difference is listed as open, never explained by
    guess. Returns JSON with kg_card. No AI model. Errors: {error, kind, hint}."""
    return _bounded(_q.reconcile_answer(script, kpis, schema, tolerance, results, tables, confirmed), MAX_RESULT_CHARS)


MAX_BODY_BYTES = 4 * 1024 * 1024      # an MCP message is a few kilobytes; nothing here needs more than this


class _BodyTooLarge(Exception):
    pass


def _with_security_headers(app):
    """Every HTTP response, /mcp included: HSTS (the server is only ever reached over HTTPS; Container Apps
    redirects plain HTTP) and nosniff. A request that announces a body over MAX_BODY_BYTES is refused with 413
    before anything reads it, and a body that grows past the limit without announcing it (chunked transfer) is
    cut off with 413 at the first chunk over the limit, so no request can make the server buffer more than that.
    Pure ASGI so streamed MCP responses are untouched apart from the headers."""
    from starlette.datastructures import Headers, MutableHeaders
    from starlette.responses import JSONResponse

    too_large = JSONResponse({"error": f"request body over {MAX_BODY_BYTES} bytes"}, status_code=413)

    async def wrapped(scope, receive, send):
        if scope["type"] != "http":
            return await app(scope, receive, send)
        declared = Headers(scope=scope).get("content-length", "")
        app_ = too_large if declared.isdigit() and int(declared) > MAX_BODY_BYTES else app
        received, state = 0, {"started": False, "done": False}

        async def send_with_headers(message):
            if state["done"]:                                   # the 413 is out; whatever the app sends afterwards is dropped
                return
            if message["type"] == "http.response.start":
                state["started"] = True
                headers = MutableHeaders(scope=message)
                headers.setdefault("Strict-Transport-Security", "max-age=31536000")
                headers.setdefault("X-Content-Type-Options", "nosniff")
            await send(message)

        async def limited_receive():
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body") or b"")
                if received > MAX_BODY_BYTES:
                    if not state["started"]:
                        await too_large(scope, receive, send_with_headers)
                    state["done"] = True
                    raise _BodyTooLarge()
            return message

        try:
            await app_(scope, limited_receive, send_with_headers)
        except _BodyTooLarge:
            pass
        except Exception:
            if state["done"]:                                   # the app failed on the request we cut off: already answered
                return
            raise
    return wrapped


def _read_only_address(app, host: str) -> None:
    """MCPRO1: the read-only MCP address (read_address.PATH) on the same app: its own MCP server object over the same
    tools (read_address.make), its streamable HTTP route added next to /mcp, and its session manager run in the app's
    lifespan next to the one of /mcp. The sign-in in front of it is the one of /mcp (build_app's guard)."""
    import contextlib
    from . import read_address as _ra
    read_app = _ra.make(mcp).streamable_http_app(streamable_http_path=_ra.PATH, stateless_http=True, host=host)
    app.router.routes.extend(r for r in read_app.router.routes if getattr(r, "path", None) == _ra.PATH)
    main_lifespan, read_lifespan = app.router.lifespan_context, read_app.router.lifespan_context

    @contextlib.asynccontextmanager
    async def both(a):
        async with main_lifespan(a) as state, read_lifespan(read_app):
            yield state
    app.router.lifespan_context = both


def build_app(host: str = "0.0.0.0"):
    """The ASGI app: the MCP endpoint at /mcp, plus — in Entra mode — the protected resource metadata and a
    401 challenge in front of /mcp for any request without a valid token (Claude starts sign-in on the 401)."""
    import json as _json
    from starlette.exceptions import HTTPException
    from starlette.responses import JSONResponse, PlainTextResponse, Response
    from starlette.routing import Route

    from . import self_host as _self_host
    _self_host.check()                            # SELFHOST1: logs the modes; a contradictory configuration stops the start
    app = mcp.streamable_http_app(stateless_http=True, host=host)
    _read_only_address(app, host)                 # MCPRO1: /mcp/read, the read-only address for agents (read_address.py)
    cfg = auth.entra
    from . import guided_app as _ga
    _ga.SERVED = False                       # APP2: until the /app routes are added below with an Entra sign-in

    async def health(_request):
        body = {"ok": True, "auth": "entra" if cfg else "bearer-or-service-principal"}
        body["mode"] = _switches.mode()           # n123: default, read-only, no-row-values, or both
        if os.environ.get("KRUSGRAPH_BUILD"):      # the source tag the deploy script built; lets it tell revisions apart
            body["build"] = os.environ["KRUSGRAPH_BUILD"]
        from . import build_commit as _bc          # HEALTH1: "commit" only when the image carries a valid KRUSGRAPH_COMMIT
        return JSONResponse(_bc.add_to(body))
    app.router.routes.append(Route("/healthz", health))   # the container probes and the deploy script's build check

    async def health_public(_request):
        """For uptime monitors and the Azure Monitor availability test: no sign-in, nothing about the server."""
        return JSONResponse({"status": "ok"}, headers={"Cache-Control": "no-store"})
    app.router.routes.append(Route("/health", health_public, methods=["GET", "HEAD"]))

    def operator_refusal(request) -> Response | None:
        """The operator's views (/metrics, n240: /admin/campaigns): off unless KRUSGRAPH_METRICS_TOKEN is set (32
        characters or more), then only for a request carrying it as a bearer token. None when the request may pass."""
        import hmac
        expected = os.environ.get("KRUSGRAPH_METRICS_TOKEN", "").strip()
        if len(expected) < 32:
            return PlainTextResponse("not found", status_code=404)
        a = request.headers.get("authorization", "")
        given = a[7:].strip() if a.lower().startswith("bearer ") else ""
        if not given or not hmac.compare_digest(given.encode(), expected.encode()):
            return PlainTextResponse("unauthorized", status_code=401, headers={"Cache-Control": "no-store"})
        return None

    async def metrics(request):
        """UM1: the operator's usage page (usage_metrics.py): the last 7 and 30 days as HTML for a browser, or JSON with
        ?format=json; usage.py's totals in the Prometheus text format for anything else (or ?format=prometheus). The
        token as a bearer token, or (a browser, which cannot send one from the address bar) typed into the form, which
        POSTs it in the body, never in the address. 404 without the token setting, 401 for a wrong token."""
        from starlette.responses import HTMLResponse
        from urllib.parse import parse_qs
        import hmac
        fmt = request.query_params.get("format", "")
        browser = "text/html" in request.headers.get("accept", "")
        nostore = {"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow"}
        page_headers = {**nostore, "Content-Security-Policy": _usage_metrics.PAGE_CSP, "Referrer-Policy": "no-referrer",
                        "X-Frame-Options": "DENY"}
        if request.method == "POST":
            expected = os.environ.get("KRUSGRAPH_METRICS_TOKEN", "").strip()
            if len(expected) < 32:
                return PlainTextResponse("not found", status_code=404)
            body = await request.body()
            form = parse_qs(body[:4096].decode("utf-8", "replace")) if len(body) <= 4096 else {}
            given = (form.get("token") or [""])[0].strip()
            if not given or not hmac.compare_digest(given.encode(), expected.encode()):
                return HTMLResponse(_usage_metrics.login_html(wrong=True), status_code=401, headers=page_headers)
            fmt = (form.get("format") or [fmt])[0]
        else:
            refused = operator_refusal(request)
            if refused is not None:
                if refused.status_code == 401 and browser and not fmt:
                    return HTMLResponse(_usage_metrics.login_html(), status_code=401, headers=page_headers)
                return refused
        if fmt == "prometheus" or (not fmt and not browser and request.method == "GET"):
            return PlainTextResponse(_usage.usage.prometheus(), media_type="text/plain; version=0.0.4", headers=nostore)
        from starlette.concurrency import run_in_threadpool
        rep = await run_in_threadpool(_usage_metrics.report, _usage_metrics.counts)
        if fmt == "json":
            return JSONResponse(rep, headers=nostore)
        return HTMLResponse(_usage_metrics.report_html(rep), headers=page_headers)
    app.router.routes.append(Route("/metrics", metrics, methods=["GET", "POST"]))

    # n240: /check's visits and checks per UTC day and utm_source/medium/campaign (usage.Campaigns), read-only, JSON,
    # behind the same token as /metrics. Counts only: no cookie, IP address or identifier is behind any of them.
    async def admin_campaigns(request):
        refused = operator_refusal(request)
        if refused is not None:
            return refused
        return JSONResponse(_usage.campaigns.report(), headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow"})
    app.router.routes.append(Route("/admin/campaigns", admin_campaigns))

    async def operator_form(request, login_html):
        """The way in to /admin/customers and (ORGLOG1) /admin/organisations: (refusal, None), or (None, the request's
        `field`, `fmt`, `as_json`, headers and the page's `key`). The /metrics token as a bearer token, or typed into the
        form, which POSTs it in the body, never in the address. 404 without the token setting; 403 for anyone without the
        token, a customer's own sign-in included."""
        from types import SimpleNamespace
        from starlette.responses import HTMLResponse
        from urllib.parse import parse_qs
        import hmac
        expected = os.environ.get("KRUSGRAPH_METRICS_TOKEN", "").strip()
        if len(expected) < 32:
            return PlainTextResponse("not found", status_code=404), None
        fmt = request.query_params.get("format", "")
        browser = "text/html" in request.headers.get("accept", "")
        nostore = {"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow"}
        page_headers = {**nostore, "Content-Security-Policy": _usage_metrics.PAGE_CSP, "Referrer-Policy": "no-referrer",
                        "X-Frame-Options": "DENY"}
        a = request.headers.get("authorization", "")
        given = a[7:].strip() if a.lower().startswith("bearer ") else ""
        from_form, form = False, {}
        if request.method == "POST":
            body = await request.body()
            form = parse_qs(body[:4096].decode("utf-8", "replace")) if len(body) <= 4096 else {}
        field = lambda name: (form.get(name) or [""])[0].strip()  # noqa: E731
        if not given and request.method == "POST":
            given = field("token")
            fmt = (form.get("format") or [fmt])[0]
            from_form = True
        # AU1: the page's buttons post publish_key (activity.publish_key, derived from the token and the day) instead of
        # the token, so the page never holds the token and another site's page cannot post it.
        by_key = from_form and not given and _activity.publish_key_ok(expected, field("publish_key"))
        if not by_key and (not given or not hmac.compare_digest(given.encode(), expected.encode())):
            if browser or from_form:
                return HTMLResponse(login_html(wrong=bool(given or field("publish_key"))), status_code=403,
                                    headers=page_headers), None
            return PlainTextResponse("forbidden", status_code=403, headers={"Cache-Control": "no-store"}), None
        return None, SimpleNamespace(field=field, as_json=fmt == "json" or not (browser or from_form), nostore=nostore,
                                     page_headers=page_headers,
                                     key=lambda: _activity.publish_key(expected, _activity.day_of(time.time())))

    async def admin_customers(request):
        """RT1: the operator's list of quiet and stuck customers (activity.py), by tenant id: HTML for a browser, JSON
        with ?format=json or for anything else. Who may read it: operator_form. AU1: one write, the operator's "marked
        published in Fabric" day per tenant (activity.mark_published), from a POST with the token or the page's
        publish_key. Nothing is sent from it."""
        from starlette.responses import HTMLResponse
        from starlette.concurrency import run_in_threadpool
        refused, asked = await operator_form(request, _activity.login_html)
        if refused is not None:
            return refused
        field = asked.field
        marked = None
        if request.method == "POST" and field("tenant") and field("published") in ("0", "1"):
            def mark():
                from . import marketplace as _mp
                return _activity.mark_published(_mp.store().store, field("tenant"), on=field("published") == "1")
            try:
                marked = await run_in_threadpool(mark)
            except Exception as e:  # noqa: BLE001 — answered on the page by the error's type; nothing else was changed
                marked = type(e).__name__
        rep = await run_in_threadpool(_activity.report_from_store)
        if marked is not None:
            rep["marked"] = ("saved" if marked is True else "no Marketplace row for that tenant id" if marked is False
                             else f"not saved ({marked})")
        if asked.as_json:
            return JSONResponse(rep, headers=asked.nostore)
        return HTMLResponse(_activity.report_html(rep, key=asked.key()), headers=asked.page_headers)
    app.router.routes.append(Route("/admin/customers", admin_customers, methods=["GET", "POST"]))

    async def admin_organisations(request):
        """ORGLOG1: which organisations have used Krusgraph and how far each got (org_log.py), as HTML or JSON, behind
        operator_form like /admin/customers. A POST with `action` changes a row: save (name, ours), delete, delete_all."""
        from starlette.responses import HTMLResponse
        from starlette.concurrency import run_in_threadpool
        refused, asked = await operator_form(request, _org_log.login_html)
        if refused is not None:
            return refused
        field, said = asked.field, ""
        if request.method == "POST" and field("action"):
            said = await run_in_threadpool(lambda: _org_log.change(field("action"), field("tenant"), field("name"),
                                                                   ours=field("ours") == "1", confirmed=field("confirm") == "1"))
        rep = await run_in_threadpool(_org_log.report)
        if asked.as_json:
            return JSONResponse({**rep, **({"said": said} if said else {})}, headers=asked.nostore)
        return HTMLResponse(_org_log.report_html(rep, asked.key(), said), headers=asked.page_headers)
    if _org_log.enabled():                    # read when the app is built: off, the address is any unknown address
        app.router.routes.append(Route(_org_log.PATH, admin_organisations, methods=["GET", "POST"]))
        _org_log.org_log().start()

    from starlette.responses import FileResponse, HTMLResponse
    from .pages import (PAGES, STATIC_TYPES, THEME_HASH, docs_html, docs_md, lovable_html, lovable_md, local_html, local_md, not_found_html, privacy_html,
                        privacy_md, render, start_md, static_file, strip_chat, use_cases_md)
    from .offering import choose_md                                          # n177
    from . import discovery
    from .demo import demo_plan_json, demo_validation_json

    PAGE_CACHE = "public, max-age=300"
    # The pages load nothing from anywhere else, so the policy can say so. Inline style attributes are used in the
    # templates; scripts are only the two files under /static. Applies to HTML responses only, never to /mcp.
    PAGE_HEADERS = {
        "Content-Security-Policy": "default-src 'self'; script-src 'self' " + THEME_HASH + "; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
                                   "font-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'",
        "X-Content-Type-Options": "nosniff", "Referrer-Policy": "strict-origin-when-cross-origin",
    }

    HOME_FRAME_SRC = "frame-src https://www.youtube-nocookie.com"        # YT1: the home page only (home_headers)

    import gzip as _gzip

    def compressed(request, body: bytes, media_type: str, headers: dict, status: int = 200) -> Response:
        """gzip for the site's text responses when the client accepts it. Only these routes; never /mcp."""
        if len(body) > 1024 and "gzip" in request.headers.get("accept-encoding", ""):
            body = _gzip.compress(body, compresslevel=6)
            headers = {**headers, "Content-Encoding": "gzip"}
        return Response(body, status_code=status, media_type=media_type, headers={**headers, "Vary": "Accept-Encoding"})

    # /check runs the engine in a Web Worker on files that never leave the browser. Apart from its two events (an image
    # from /check/event, step name only) the page itself fetches nothing
    # (connect-src 'none'); the worker may load exactly Pyodide's files and the engine zip from this host, and compile
    # WebAssembly. A request carrying a file therefore has nowhere to go (tests/browser_check.js checks it on screen).
    def check_headers(request, worker: bool = False) -> dict:
        host = request.headers.get("host", "").strip()
        own = f"{host}/static/pyodide/ {host}/check/engine.zip" if host and all(c.isalnum() or c in ".-:[]" for c in host) else "'none'"
        csp = ("default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; connect-src " + own + "; base-uri 'none'" if worker else
               "default-src 'self'; script-src 'self' " + THEME_HASH + "; worker-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
               "font-src 'self'; connect-src 'none'; frame-ancestors 'none'; base-uri 'self'; form-action 'none'")
        return {**PAGE_HEADERS, "Content-Security-Policy": csp}

    # n49: the start page fetches /check's engine ahead of a visit (site.js); n92: and the demo plan, once the chat demo
    # is opened (chat-demo.js). Its connect-src names those three sources on this host and nothing else; the rest of the
    # policy is the other pages'. YT1: and frame-src names the one host of the demo film's player, which site.js puts on
    # the page only when the visitor presses play (pages.demo_film_html); no other page's policy names that host.
    def home_headers(request) -> dict:
        host = request.headers.get("host", "").strip()
        own = (f"{host}/static/pyodide/ {host}/check/engine.zip {host}/demo/plan.json"
               if host and all(c.isalnum() or c in ".-:[]" for c in host) else "'none'")
        csp = PAGE_HEADERS["Content-Security-Policy"].replace("connect-src 'self'", "connect-src " + own + "; " + HOME_FRAME_SRC)
        return {**PAGE_HEADERS, "Content-Security-Policy": csp}

    def page_route(path: str, fn):
        async def handler(request):
            headers = {"Cache-Control": PAGE_CACHE, **(check_headers(request) if path == "/check" else home_headers(request) if path == "/" else PAGE_HEADERS)}
            if path == "/mascots":
                headers["X-Robots-Tag"] = "noindex, nofollow"
            # one line for /, /check, /start, /partners; nothing else (n240: on /check, with the address's cleaned utm values)
            _usage.page_view(path, _usage.utm_of(request.query_params) if path == "/check" else None)
            body = fn()
            if "connect-src 'none'" in headers["Content-Security-Policy"]:
                body = strip_chat(body)               # n93: no chat button where the chat could not fetch its plan (n154: unless the page carries it)
            return compressed(request, body.encode("utf-8"), "text/html; charset=utf-8", headers)
        app.router.routes.append(Route(path, handler))

    for path in PAGES:
        page_route(path, (lambda p: lambda: render(p))(path))
    from starlette.responses import RedirectResponse
    from .pages import REDIRECTS
    for path, to in REDIRECTS.items():
        app.router.routes.append(Route(path, (lambda t: lambda request: RedirectResponse(t, status_code=301))(to)))
    page_route("/privacy", privacy_html)
    from .pages import trust_html, trust_md
    page_route("/trust", trust_html)                     # n205: security and data
    from .pages import security_policy_html, security_policy_md
    page_route("/security", security_policy_html)        # n211: the vulnerability disclosure policy
    from .pages import ATTESTATION_PATH, attestation_html, attestation_md
    page_route(ATTESTATION_PATH, attestation_html)       # n195: the workload's vendor attestation, unlinked
    page_route("/docs", docs_html)

    # SU1: the website's trial signup (signup.py). 404 unless KRUSGRAPH_SIGNUP=1, read on every request like the pages.
    # A form post from this site (form-action 'self'); no cookie, no script, no e-mail sent. The IP address is used only
    # for the in-memory limit (salted hashes) and never stored or logged.
    from . import signup as _signup

    async def signup_route(request):
        if not _signup.enabled():                   # the site's own 404, as for any address that does not exist
            from starlette.exceptions import HTTPException
            raise HTTPException(status_code=404)
        headers = {**PAGE_HEADERS, "Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow"}
        if request.method == "GET":
            return compressed(request, _signup.form_page().encode("utf-8"), "text/html; charset=utf-8", headers)
        from urllib.parse import parse_qs
        from starlette.concurrency import run_in_threadpool
        from .registration_flow import client_ip
        body = await request.body()
        if len(body) > _signup.MAX_BODY:
            result = {"ok": False, "code": "too_large", "words": "That was more than the form sends. Please try again.",
                      "status": 413}
        else:
            raw = parse_qs(body.decode("utf-8", "replace"), keep_blank_values=True)
            form = {k: (v[0] if v else "") for k, v in raw.items()}
            result = await run_in_threadpool(_signup.handle, form, client_ip(request))
        status = 200 if result.get("ok") else int(result.get("status") or 400)
        return compressed(request, _signup.response_body(result).encode("utf-8"), "text/html; charset=utf-8", headers,
                          status=status)
    app.router.routes.append(Route(_signup.PATH, signup_route, methods=["GET", "POST"]))

    # SU2: the personal onboarding page, the reminders' unsubscribe link and the founder's admin route (onboarding.py).
    # All three answer the site's 404 unless KRUSGRAPH_SIGNUP=1. The token in the address is never logged here and
    # never sent on as a referrer (Referrer-Policy no-referrer); the pages are no-store and noindex.
    from . import onboarding as _onboarding
    onboard_headers = {**PAGE_HEADERS, "Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow",
                       "Referrer-Policy": "no-referrer"}

    def _not_found():
        from starlette.exceptions import HTTPException
        raise HTTPException(status_code=404)

    async def onboard_route(request):
        if not _onboarding.enabled():
            _not_found()
        from starlette.concurrency import run_in_threadpool
        from . import marketplace as _mp
        token = request.path_params.get("token", "")
        try:
            body = await run_in_threadpool(lambda: _onboarding.page_html(_mp.store().store, token))
        except Exception as e:  # noqa: BLE001 — the store could not be read; logged by type, never the token
            _onboarding.log.warning("onboarding page not read (%s)", type(e).__name__)
            body = None
        if body is None:
            return compressed(request, _onboarding.not_found_page().encode("utf-8"), "text/html; charset=utf-8",
                              onboard_headers, status=404)
        return compressed(request, body.encode("utf-8"), "text/html; charset=utf-8", onboard_headers)
    app.router.routes.append(Route(_onboarding.PATH + "/{token}", onboard_route, methods=["GET"]))

    async def unsubscribe_route(request):
        """GET shows a button (a link checker that opens the address stops nothing); POST stops the reminders: the
        page's button, or a mail program's one-click POST (RFC 8058, List-Unsubscribe-Post)."""
        if not _onboarding.enabled():
            _not_found()
        from starlette.concurrency import run_in_threadpool
        from . import marketplace as _mp
        token = request.path_params.get("token", "")
        rows = _mp.store().store
        if request.method == "GET":
            ok = await run_in_threadpool(lambda: _onboarding.lookup(rows, token, "unsubscribe") is not None)
            page = _onboarding.unsubscribe_page(token) if ok else _onboarding.not_found_page()
            return compressed(request, page.encode("utf-8"), "text/html; charset=utf-8", onboard_headers,
                              status=200 if ok else 404)
        await request.body()
        try:
            ok = await run_in_threadpool(lambda: _onboarding.unsubscribe(rows, token))
        except Exception as e:  # noqa: BLE001 — logged by type only
            _onboarding.log.warning("unsubscribe not saved (%s)", type(e).__name__)
            return PlainTextResponse("Not saved just now. Please try again in a few minutes.", status_code=503,
                                     headers={"Cache-Control": "no-store"})
        page = _onboarding.unsubscribe_page(token, done=True) if ok else _onboarding.not_found_page()
        return compressed(request, page.encode("utf-8"), "text/html; charset=utf-8", onboard_headers,
                          status=200 if ok else 404)
    app.router.routes.append(Route(_onboarding.UNSUBSCRIBE_PATH + "/{token}", unsubscribe_route, methods=["GET", "POST"]))

    async def admin_onboarding(request):
        """SU2: the founder's route, behind the operator token of /metrics and /admin/campaigns (operator_refusal: 404
        without KRUSGRAPH_METRICS_TOKEN, 401 without the bearer token). GET: the organisations with a signup, their
        days and e-mail counts (no addresses). POST JSON: {"action": "published" | "unpublished", "tenant": "<id>"}
        marks the tenant as published in Fabric (and sends e-mail (b)); {"action": "delete", "email": "<address>"}
        deletes a person's signup, outbox rows and tokens on request."""
        if not _onboarding.enabled():
            _not_found()
        refused = operator_refusal(request)
        if refused is not None:
            return refused
        from starlette.concurrency import run_in_threadpool
        from . import marketplace as _mp
        nostore = {"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow"}
        rows = _mp.store().store
        if request.method == "GET":
            return JSONResponse({"tenants": await run_in_threadpool(_onboarding.status, rows)}, headers=nostore)
        raw = await request.body()
        try:
            req = json.loads(raw[:8192] or b"null") if len(raw) <= 8192 else None
        except ValueError:
            req = None
        if not isinstance(req, dict):
            return JSONResponse({"ok": False, "error": "send a JSON object"}, status_code=400, headers=nostore)
        action = req.get("action")
        if action in ("published", "unpublished"):
            out = await run_in_threadpool(lambda: _onboarding.mark_published(rows, str(req.get("tenant") or ""),
                                                                             on=action == "published"))
        elif action == "delete":
            out = await run_in_threadpool(lambda: _onboarding.delete_person(rows, str(req.get("email") or "")))
        else:
            out = {"ok": False, "error": "action must be published, unpublished or delete"}
        return JSONResponse(out, status_code=200 if out.get("ok") else 400, headers=nostore)
    app.router.routes.append(Route(_onboarding.ADMIN_PATH, admin_onboarding, methods=["GET", "POST"]))
    # n86a: the docs' sub-pages, cut out of DOCS.md when they are rendered (which pages exist follows the same settings
    # as the text, so they are looked up per request); the same headers and policy as /docs
    from .pages import docs_page_html, docs_page_md, docs_pages, docs_redirects
    from . import docs_slash as _docs_slash

    async def docs_sub(request):
        path = request.url.path
        if path.endswith(".md"):                                       # AI1: each docs page's Markdown twin
            md = docs_page_md(path[:-3])
            if md is None:
                return PlainTextResponse("Not found", status_code=404)
            return compressed(request, md.encode("utf-8"), "text/markdown; charset=utf-8", {"Cache-Control": PAGE_CACHE})
        moved = docs_redirects().get(path.rstrip("/"))               # DS1: a page that moved answers 301 to its new address
        if moved:
            return RedirectResponse(moved, status_code=301)
        slash = _docs_slash.slash_target(path, request.url.query,       # SLASH1: /docs/ and /docs/<page>/ answer 301 without the slash
                                         lambda bare: any(x["path"] == bare for x in docs_pages()))
        if slash:
            return RedirectResponse(slash, status_code=301)
        if not any(x["path"] == path for x in docs_pages()[1:]):
            return HTMLResponse(not_found_html(path), status_code=404, headers={"X-Robots-Tag": "noindex", **PAGE_HEADERS})
        return compressed(request, docs_page_html(path).encode("utf-8"), "text/html; charset=utf-8", {"Cache-Control": PAGE_CACHE, **PAGE_HEADERS})
    app.router.routes.append(Route("/docs/{part:path}", docs_sub))
    page_route("/lovable", lovable_html)
    page_route("/local", local_html)
    # n145: the blog, its posts and each post's Markdown file as it was written
    from .pages import BLOG_POSTS, blog_index_html, blog_md, blog_post_html
    page_route("/blog", blog_index_html)
    for _post in BLOG_POSTS:
        page_route("/blog/" + _post["slug"], (lambda slug: lambda: blog_post_html(slug))(_post["slug"]))

    # BLOG1: the blog's Atom feed, every post newest first
    from .pages import BLOG_FEED, blog_feed_xml

    async def blog_feed(request):
        return compressed(request, blog_feed_xml().encode("utf-8"), "application/atom+xml; charset=utf-8",
                          {"Cache-Control": PAGE_CACHE, "X-Content-Type-Options": "nosniff"})
    app.router.routes.append(Route(BLOG_FEED, blog_feed))

    # n68: the return page of the admin consent link on /start; it depends on the query string, so it is not cached
    from .pages import CONSENT_PATH, consent_done_html

    async def consent_done(request):
        headers = {"Cache-Control": "no-store", **PAGE_HEADERS, "X-Robots-Tag": "noindex, nofollow"}
        guide, marked = False, False
        from . import marketplace as _mp
        # OB1/OT1: the consent link of the getting-started guide marks its step 1. CF1: known from the link's signed
        # state, or, when Microsoft brings none back, from this browser's guide cookie (marketplace.consent_return)
        if _mp.enabled() and ("state" in request.query_params or _mp.GUIDE_COOKIE in request.cookies):
            from starlette.concurrency import run_in_threadpool
            got = await run_in_threadpool(_mp.consent_return, request.query_params, request.cookies)
            guide, marked = got["list"] or False, got["marked"]
        return compressed(request, consent_done_html(request.query_params, guide=guide, marked=marked).encode("utf-8"),
                          "text/html; charset=utf-8", headers)
    app.router.routes.append(Route(CONSENT_PATH, consent_done))

    # CG1: "Connect an app or agent" at /mcp/connect, for a browser only (connect_guide.py). The address is the MCP
    # endpoint of client registration: an MCP request never reaches this route (the guard below sends it to /mcp), and
    # while registration is off the address does not exist, so the page answers the site's 404 then.
    from .connect_guide import PAGE_PATH as CONNECT_GUIDE_PATH, page_html as connect_guide_html
    from .pages import _registration_on

    async def connect_guide(request):
        if request.method not in ("GET", "HEAD") or not _registration_on():
            from starlette.exceptions import HTTPException
            raise HTTPException(status_code=404)                      # the site's 404, as if the route did not exist
        headers = {"Cache-Control": PAGE_CACHE, **PAGE_HEADERS, "Vary": "Accept"}
        return compressed(request, connect_guide_html().encode("utf-8"), "text/html; charset=utf-8", headers)
    app.router.routes.append(Route(CONNECT_GUIDE_PATH, connect_guide, methods=["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]))

    # The same content as Markdown, for /llms.txt and agents.
    def md_route(path: str, fn):
        async def handler(request):
            return compressed(request, fn().encode("utf-8"), "text/markdown; charset=utf-8", {"Cache-Control": PAGE_CACHE})
        app.router.routes.append(Route(path, handler))
    for path, fn in (("/docs.md", docs_md), ("/privacy.md", privacy_md), ("/start.md", start_md), ("/lovable.md", lovable_md),
                     ("/local.md", local_md), ("/use-cases.md", use_cases_md), ("/choose.md", choose_md)):
        md_route(path, fn)
    md_route(ATTESTATION_PATH + ".md", attestation_md)
    md_route("/trust.md", trust_md)
    md_route("/security.md", security_policy_md)
    for _post in BLOG_POSTS:
        md_route("/blog/" + _post["slug"] + ".md", (lambda slug: lambda: blog_md(slug))(_post["slug"]))

    async def llms(request):
        return compressed(request, discovery.llms_txt().encode("utf-8"), "text/plain; charset=utf-8", {"Cache-Control": PAGE_CACHE})
    app.router.routes.append(Route("/llms.txt", llms))

    async def llms_full(request):
        parts = [("/docs.md", docs_md()), ("/choose.md", choose_md()), ("/start.md", start_md()), ("/lovable.md", lovable_md()), ("/local.md", local_md()),
                 ("/use-cases.md", use_cases_md()), ("/privacy.md", privacy_md()), ("/trust.md", trust_md()), ("/security.md", security_policy_md())]
        parts += [("/blog/" + x["slug"] + ".md", blog_md(x["slug"])) for x in BLOG_POSTS]      # AI1: the articles too
        return compressed(request, discovery.llms_full_txt(parts).encode("utf-8"), "text/plain; charset=utf-8", {"Cache-Control": PAGE_CACHE})
    app.router.routes.append(Route("/llms-full.txt", llms_full))

    async def sitemap(request):
        return compressed(request, discovery.sitemap_xml().encode("utf-8"), "application/xml", {"Cache-Control": "public, max-age=86400"})
    app.router.routes.append(Route("/sitemap.xml", sitemap))

    # MCP Server Card (SEP-2127) at <streamable-http-url>/server-card and the AI Catalog that points at it. Public by
    # design: the auth guard below covers exactly /mcp, nothing under it. CORS, caching and ETag as docs/discovery.md says.
    CARD_HEADERS = {"Access-Control-Allow-Origin": "*", "Access-Control-Allow-Methods": "GET",
                    "Access-Control-Allow-Headers": "Content-Type, If-None-Match", "Access-Control-Expose-Headers": "ETag",
                    "Cache-Control": "public, max-age=3600"}

    def card_route(path: str, doc, media_type: str):
        async def handler(request):
            if request.method == "OPTIONS":
                return Response(status_code=204, headers=CARD_HEADERS)
            body = discovery.card_json(doc())
            tag = discovery.etag(body)
            headers = dict(CARD_HEADERS, ETag=tag)
            if tag in [t.strip() for t in request.headers.get("if-none-match", "").split(",")]:
                return Response(status_code=304, headers=headers)
            return Response(body, media_type=media_type, headers=headers)
        app.router.routes.append(Route(path, handler, methods=["GET", "HEAD", "OPTIONS"]))
    card_route("/mcp/server-card", discovery.server_card, discovery.SERVER_CARD_TYPE)
    card_route("/.well-known/ai-catalog.json", discovery.ai_catalog, discovery.AI_CATALOG_TYPE)

    async def glama(_request):
        """Glama's ownership file: public, outside the sign-in in front of /mcp, and only on krusgraph.com (discovery.py)."""
        body = discovery.glama_json()
        if body is None:
            raise HTTPException(status_code=404)
        return Response(body, media_type="application/json")
    app.router.routes.append(Route("/.well-known/glama.json", glama, methods=["GET", "HEAD"]))

    async def plan_json(request):
        return compressed(request, demo_plan_json().encode("utf-8"), "application/json", {"Cache-Control": "public, max-age=3600"})
    app.router.routes.append(Route("/demo/plan.json", plan_json))

    # The first customer demonstration (two companies, one sales view): a preview, served only with KRUSGRAPH_PREVIEW=1,
    # noindex and out of the sitemap, so a deploy does not publish it.
    from . import sales_demo
    if sales_demo.enabled():
        async def sales_page(request):
            headers = {"Cache-Control": "no-store", **PAGE_HEADERS, "X-Robots-Tag": "noindex, nofollow"}
            return compressed(request, sales_demo.page_html(request.query_params).encode("utf-8"), "text/html; charset=utf-8", headers)
        app.router.routes.append(Route(sales_demo.PATH, sales_page))

        async def sales_json(request):
            from .planning import PlanningInputError
            headers = {"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow"}
            try:
                body = sales_demo.result_json(*sales_demo.parse(request.query_params))
            except PlanningInputError as e:
                return Response(json.dumps({"error": str(e), "kind": "bad_input",
                                            "hint": "Use d=B-7003:A-103 (or :none, :open), company=all|A|B and weeks=13|26|52|104."}),
                                status_code=400, media_type="application/json", headers=headers)
            return compressed(request, body.encode("utf-8"), "application/json", headers)
        app.router.routes.append(Route(sales_demo.PATH + "/result.json", sales_json))

    async def validation_json(request):
        return compressed(request, demo_validation_json().encode("utf-8"), "application/json", {"Cache-Control": "public, max-age=3600"})
    app.router.routes.append(Route("/demo/validation.json", validation_json))

    TEXT_STATIC = {".css", ".js", ".svg", ".txt", ".json", ".mjs"}       # woff2 and png are already compressed
    _gz: dict[str, bytes] = {}                                      # Pyodide's large files, compressed once per process

    def pyodide_file(request, p, cache: str) -> Response:
        if "gzip" not in request.headers.get("accept-encoding", "") or p.suffix in (".whl",):
            return FileResponse(str(p), media_type=STATIC_TYPES[p.suffix], headers={"Cache-Control": cache})
        body = _gz.get(p.name)
        if body is None:
            body = _gz[p.name] = _gzip.compress(p.read_bytes(), compresslevel=9)
        return Response(body, media_type=STATIC_TYPES[p.suffix], headers={"Cache-Control": cache, "Content-Encoding": "gzip", "Vary": "Accept-Encoding"})

    async def check_worker(request):
        p = static_file("check-worker.js")
        headers = {"Cache-Control": "public, max-age=31536000, immutable" if request.query_params.get("v") else PAGE_CACHE, **check_headers(request, worker=True)}
        from .check_postgres import worker_js                  # SUPA1: one more kind of question, only with its switch on
        from .check_sources.page import worker_js as sources_js    # CHKSRC1: likewise
        return compressed(request, sources_js(worker_js(p.read_text(encoding="utf-8"))).encode("utf-8"), STATIC_TYPES[".js"], headers)
    app.router.routes.append(Route("/check/worker.js", check_worker))

    # /check's two events, loaded as an image (the page itself may fetch nothing): the step, and (n240) the kind of check
    # (sample or real), whether it is the page load's first, and the page address's utm values; nothing else is read
    async def check_event(request):
        q = request.query_params
        _usage.check_event(q.get("e", ""), kind=q.get("k"), first=q.get("n") == "1", utm=_usage.utm_of(q))
        return Response(status_code=204, headers={"Cache-Control": "no-store"})
    app.router.routes.append(Route("/check/event", check_event))

    async def check_engine(request):
        from .browser_check import engine_zip
        cache = "public, max-age=31536000, immutable" if request.query_params.get("v") else PAGE_CACHE
        return Response(engine_zip(), media_type="application/zip", headers={"Cache-Control": cache, "X-Content-Type-Options": "nosniff"})
    app.router.routes.append(Route("/check/engine.zip", check_engine))

    from .column_trace import page as _trace                         # COLLIN1: /trace, 404 unless KRUSGRAPH_COLUMN_LINEAGE is on

    def trace_route(path: str, media_type: str, body, worker: bool = False):
        async def handler(request):
            if not _trace.on():
                from starlette.exceptions import HTTPException
                raise HTTPException(status_code=404)
            cache = "public, max-age=31536000, immutable" if request.query_params.get("v") else PAGE_CACHE
            headers = {**PAGE_HEADERS, "Cache-Control": cache,
                       "Content-Security-Policy": _trace.policy(request.headers.get("host", ""), THEME_HASH, worker)}
            data = body()
            if media_type == "application/zip":
                return Response(data, media_type=media_type, headers=headers)
            return compressed(request, data, media_type, headers)
        app.router.routes.append(Route(path, handler))
    trace_route("/trace", "text/html; charset=utf-8", _trace.page_html)
    trace_route("/trace/worker.js", STATIC_TYPES[".js"], _trace.worker_js, worker=True)
    trace_route("/trace/engine.zip", "application/zip", _trace.engine_zip)

    async def static(request):
        p = static_file(request.path_params.get("path", ""))
        if p is None:
            return PlainTextResponse("not found", status_code=404)
        cache = "public, max-age=31536000, immutable" if request.query_params.get("v") else "public, max-age=86400"
        if p.parent.name == "pyodide":                              # a pinned release (0.27.7): its files never change under a name
            return pyodide_file(request, p, "public, max-age=31536000, immutable")
        if p.suffix in TEXT_STATIC:
            return compressed(request, p.read_bytes(), STATIC_TYPES[p.suffix], {"Cache-Control": cache})
        return FileResponse(str(p), media_type=STATIC_TYPES[p.suffix], headers={"Cache-Control": cache})
    app.router.routes.append(Route("/static/{path:path}", static))

    def root_icon(name: str, media_type: str):
        """Directories and browsers look for the icon at the site root (Claude's directory shows the server's favicon)."""
        async def handler(_request):
            return FileResponse(str(static_file(name)), media_type=media_type, headers={"Cache-Control": "public, max-age=86400"})
        return handler
    app.router.routes.append(Route("/favicon.ico", root_icon("favicon.ico", "image/x-icon"), methods=["GET", "HEAD"]))
    app.router.routes.append(Route("/apple-touch-icon.png", root_icon("apple-touch-icon.png", "image/png"), methods=["GET", "HEAD"]))

    async def robots(_request):
        return PlainTextResponse(discovery.robots_txt(), headers={"Cache-Control": "public, max-age=86400"})
    app.router.routes.append(Route("/robots.txt", robots))

    async def indexnow_key(_request):                  # SE1: the IndexNow key file, the key and nothing else
        return PlainTextResponse(discovery.INDEXNOW_KEY, headers={"Cache-Control": "public, max-age=86400"})
    app.router.routes.append(Route(discovery.indexnow_key_path(), indexnow_key, methods=["GET", "HEAD"]))

    async def bing_site_auth(_request):                # SE1: Bing Webmaster Tools' verification file
        return Response(discovery.bing_site_auth_xml(), media_type="application/xml",
                        headers={"Cache-Control": "public, max-age=3600"})
    app.router.routes.append(Route(discovery.BING_SITE_AUTH_PATH, bing_site_auth, methods=["GET", "HEAD"]))

    async def security_txt(_request):
        return PlainTextResponse(discovery.security_txt(), headers={"Cache-Control": "public, max-age=86400"})
    app.router.routes.append(Route("/.well-known/security.txt", security_txt, methods=["GET", "HEAD"]))

    async def not_found(request, exc):
        """A styled 404 for browsers; plain text for everything else (the MCP endpoint itself is never a 404)."""
        if request.method in ("GET", "HEAD") and "text/html" in request.headers.get("accept", ""):
            return HTMLResponse(not_found_html(request.url.path), status_code=404, headers={"X-Robots-Tag": "noindex", **PAGE_HEADERS})
        return PlainTextResponse("not found", status_code=404)
    app.add_exception_handler(404, not_found)

    # n166: the Fabric workload's engine API (/workload/v1/review, /check (n173) and /build), behind its own Entra app. Off unless the
    # KRUSGRAPH_WORKLOAD_* variables are set; /mcp and /mcp/connect below are untouched by it.
    from .entra import WorkloadConfig
    workload = WorkloadConfig.from_env(cfg)
    if workload is not None:
        from . import workload_api
        app.router.routes.extend(workload_api.routes(workload))

    # n171: Microsoft Marketplace (marketplace.py): /marketplace/landing, /callback, /activate and /webhook. Off unless
    # KRUSGRAPH_MARKETPLACE=1, and then no route exists at all; on, a missing setting stops startup (marketplace.Config).
    from . import marketplace as _marketplace
    if _marketplace.enabled():
        app.router.routes.extend(_marketplace.routes(cfg))
    # n213: the 30-day trial per organisation (billing.py). Off unless KRUSGRAPH_TRIAL=1; on, the sweep that sends the
    # founder's "trial ends in 7 days" notice runs every 6 hours.
    from . import billing as _billing_mod
    _billing_mod.start_sweeper()
    from . import renewal_watch as _renewal_watch      # RENEW1: the draft mail of a subscription with renewal off
    app.router.routes.extend(_renewal_watch.routes())

    # n168: on KRUSGRAPH_WORKLOAD_HOST (workload.krusgraph.com) only the hosted editor, /close and /workload/v1;
    # every other host name reaches the app below unchanged (workload_host.py). Unset, nothing is wrapped.
    from . import workload_host

    if not cfg:
        return _with_security_headers(_usage_metrics.asgi(workload_host.wrap(_self_host.wrap(app))))

    from .entra import protected_resource_metadata, challenge, TokenError

    async def prm(_request):
        return JSONResponse(_self_host.metadata(protected_resource_metadata(cfg)))   # SELFHOST1: the tenant's own
    app.router.routes.append(Route("/.well-known/oauth-protected-resource", prm))
    app.router.routes.append(Route("/.well-known/oauth-protected-resource/mcp", prm))
    # MCPRO1: the read-only address has the same resource, audience and scopes as /mcp (RFC 9728's path-based address)
    app.router.routes.append(Route("/.well-known/oauth-protected-resource/mcp/read", prm))

    # KRUSGRAPH_CLIENT_REGISTRATION=1: VS Code, Cursor and other MCP clients sign in at /mcp/connect through this
    # server's /oauth (fabric_backend/registration.py). Off, nothing below changes; on, /mcp and its metadata stay as they are.
    from . import registration as _reg, registration_flow as _registration
    layer = _registration.install(cfg, auth.validator)
    if layer is not None:
        app.router.routes.extend(layer.routes())
    # SWEEP1: KRUSGRAPH_TOKEN_SWEEP_TIMER=1 also sweeps the expired sign-in records on a timer (token_sweep.py), in a
    # daemon thread like the trial sweep above. Off (the default), start() returns at once and nothing is started.
    from . import token_sweep as _token_sweep
    _token_sweep.start(layer.store if layer is not None else None)

    # AP1: the guided chat at /app (guided_app.py): Entra sign-in with this app, then the read-only half of the start
    # path. Every /app route answers the site's 404 while KRUSGRAPH_APP_TENANTS is empty, and for any other tenant;
    # APMKT1: with KRUSGRAPH_APP_OPEN on (the default) every signed-in work account reads; creating needs billing.
    from . import guided_app as _guided_app
    app.router.routes.extend(_guided_app.routes(cfg, auth.validator, auth.obo))

    inner = app
    from .read_address import PATH as READ_PATH

    def _browser_page(scope, headers: dict) -> bool:
        """CG1: a browser opening /mcp/connect: GET or HEAD, asking for HTML and not for an event stream, with no
        Authorization header at all. Everything else (an MCP client's POST, its GET for the stream, any request with a
        token, even a bad one) goes on to the MCP endpoint and its 401 exactly as before."""
        accept = headers.get("accept", "")
        return (scope.get("method") in ("GET", "HEAD") and "authorization" not in headers
                and "text/html" in accept and "text/event-stream" not in accept)

    async def guarded(scope, receive, send):
        if layer is not None and scope["type"] == "http" and scope["path"].rstrip("/") == _reg.CONNECT_PATH:
            headers = {k.decode().lower(): v.decode() for k, v in scope.get("headers", [])}
            if _browser_page(scope, headers):                            # CG1: a person's browser gets the connect guide
                return await inner({**scope, "path": _reg.CONNECT_PATH, "raw_path": _reg.CONNECT_PATH.encode()}, receive, send)
            a = headers.get("authorization", "")
            token = a[7:].strip() if a.lower().startswith("bearer ") else ""
            err = "invalid_request"
            if token:
                try:
                    from starlette.concurrency import run_in_threadpool
                    await run_in_threadpool(auth.validator.validate, token)   # the same check as /mcp, off the event loop
                    return await inner({**scope, "path": "/mcp", "raw_path": b"/mcp"}, receive, send)
                except TokenError:
                    err = "invalid_token"
            resp = Response(_json.dumps({"error": err}), status_code=401, media_type="application/json",
                            headers={"WWW-Authenticate": _reg.challenge(cfg, err if err == "invalid_token" else None)})
            return await resp(scope, receive, send)
        # MCPRO1: /mcp/read is checked exactly as /mcp: the same token check, the same 401 and challenge
        if scope["type"] == "http" and scope["path"].rstrip("/") in ("/mcp", READ_PATH):
            headers = {k.decode().lower(): v.decode() for k, v in scope.get("headers", [])}
            a = headers.get("authorization", "")
            token = a[7:].strip() if a.lower().startswith("bearer ") else ""
            err = "invalid_request"                                      # no or malformed credentials (RFC 6750 §3.1)
            if token:
                try:
                    from starlette.concurrency import run_in_threadpool
                    await run_in_threadpool(auth.validator.validate, token)   # SEC4b: off the event loop (JWKS, tenant)
                    return await inner(scope, receive, send)
                except TokenError:
                    err = "invalid_token"
            resp = Response(_json.dumps({"error": err}), status_code=401, media_type="application/json",
                            headers={"WWW-Authenticate": challenge(cfg, err if err == "invalid_token" else None)})
            return await resp(scope, receive, send)
        return await inner(scope, receive, send)

    guarded = _self_host.wrap(guarded, registration=layer is not None)   # SELFHOST1: self-hosted, only /mcp and its kin
    return _with_security_headers(_usage_metrics.asgi(workload_host.wrap(guarded)))   # UM1: sessions and workload routes counted


def main() -> None:
    import argparse
    ap = argparse.ArgumentParser(prog="fabric-backend-server")
    ap.add_argument("--host", default=os.environ.get("HOST", "0.0.0.0"))
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8000")))
    ap.add_argument("--stdio", action="store_true", help="local use instead of HTTP")
    a = ap.parse_args()
    if a.stdio:
        mcp.run(transport="stdio")
    else:
        import uvicorn
        # KRUSGRAPH_ACCESS_LOG=0 drops uvicorn's per-request access line (it carries the client's IP address); the deploy
        # script sets it when console logs go to Log Analytics, so no IP address is kept there (docs/OPERATIONS.md).
        access_log = os.environ.get("KRUSGRAPH_ACCESS_LOG", "1").strip().lower() not in {"0", "off", "false", "no"}
        # n179: one line per start, so a restart in the middle of a request (out of memory, a failed liveness probe) shows
        # in the console log next to the request it cut off
        print(json.dumps({"krusgraph": "server", "event": "start", "pid": os.getpid()}), flush=True)
        uvicorn.run(build_app(a.host), host=a.host, port=a.port, proxy_headers=True, forwarded_allow_ips="*", access_log=access_log)


if __name__ == "__main__":
    main()
