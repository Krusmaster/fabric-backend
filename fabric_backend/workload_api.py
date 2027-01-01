"""The engine API of the Fabric workload, phase 1 (n166; docs/WORKLOAD-FEASIBILITY.md sections 2-3 and "Phase 1").

The Krusgraph item (workload/) is an editor that Fabric shows in an iframe. It cannot read a lakehouse's
columns itself (the SQL analytics endpoint speaks TDS), so it calls two routes here with a Bearer token that the Fabric
host issued for the workload's own Entra app (entra.WorkloadConfig, a separate audience from the MCP app):

  POST /workload/v1/review   source -> the review file (review.py): keys and relationships with their rules, review
                             and check status; with `previous` (the item's saved review.json) the decisions carry over
  POST /workload/v1/check    n173: the review checked against the rows (validate_plan's counting queries): each key and
                             relationship passed, failed (with its orphans, duplicates or empty keys) or not checked,
                             written into the review file; with the map and Thinker's questions
  POST /workload/v1/build    the reviewed plan -> an API for GraphQL item (create_backend's path); dry_run defaults to
                             true and then nothing is written. n174: with outputs [{kind, name}], every output the MCP
                             tools build (KINDS), one card each, a data product over them and the data flow drawn

Every call runs as the signed-in user: the token is exchanged on-behalf-of the user (entra.OnBehalfOf, the same code
the MCP server uses) for Fabric and SQL tokens, so Fabric's own permissions decide what the user may read or create.
Nothing is stored here. Answers carry names, types, rules, decisions and counts, never a row value, a token or a secret.

Browsers may call these routes only from Fabric's own domains (CORS) and the answers may only be framed by them (CSP
frame-ancestors). The routes exist only when the KRUSGRAPH_WORKLOAD_* variables are set (server.build_app).

n171: with KRUSGRAPH_ENTITLEMENTS=1, /build with dry_run=false runs the same licence check as the MCP tools
(entitlements.check for create_backend on the token's tid); with KRUSGRAPH_MARKETPLACE=1 as well, a tenant without an
active Marketplace subscription gets `kind: upgrade` (HTTP 402) with the offer's link, which the editor shows as it shows
every error (error and hint). /review and every dry run stay free. With the flags off nothing here changes.

n213: with KRUSGRAPH_TRIAL=1 (billing.py) every route records the organisation's call (the first one starts its 30-day
trial) and billing.decide replaces the licence check: after the trial, without an active subscription, /build and
/product retire with dry_run=false answer `kind: upgrade` (HTTP 402) with the days and the offer's link; every read,
check and dry run still runs. POST /workload/v1/access gives the editor its one quiet line. Off, nothing changes.

RT1: with KRUSGRAPH_ACTIVITY_DATES=1 (activity.py) a /check without an error and a Create that made an item write the
day into the tenant's existing row (first and latest check and Create), the token's tid and the day, nothing else.

n173: /review takes the person's own `keys` and `confirmed` (the editor's inline answers to Thinker's questions: a key
for a table the rules found none for, the table an ambiguous column points at); every answer carries `map`, the MCP
Apps cards' map data (mcp_apps_pictures.map_from_review) with each key's check state added, which the editor draws
with the cards' own drawing code (workload/scripts/build_card_map.py). /check is free like /review: it counts, it
never writes to Fabric, and its answer holds counts and verdicts, never a row value.

n174 (run_build_many): each output goes through its own MCP tool function (create_silver_notebook, create_gold_views,
create_pipeline, create_semantic_model, create_report, create_backend, create_ontology, create_data_agent with
publish=false), called as the tool is called, inside server.plan_scope so every plan has the review's rejections left out
and the lakehouse is read once. An item of the same name that this Krusgraph item did not build (outputs.json's created ids) is
never written, and a report is never updated. The token's delegated permissions (its scp claim) are compared with what
each output needs: the dry run says what is missing, Create refuses that output with kind consent and the Entra steps.
Nothing runs or is scheduled; no Execute permission is used. The data product is domain_draft's proposal with the
build's own items; the flow is data_flow.py's, from the same drafts.

n180: "already built" means built from this plan. Every item a Create writes records the plan it was built from (plan id,
schema fingerprint, exact schema name, links after the review) in outputs.json's created[].plan and as a marker at the
end of its Fabric description. On a re-run an item recorded with another plan, or with none (built before n180), is not
skipped as built: its card says which plan it was built from and offers Update (where the tool updates in place; the
dry run first, whose confirm_update the Create must send back) or a new name. Cards of existing items carry what the
item holds where one read of its definition says it (existing_counts), never a zero for what was not read.

n181: one more output, App (Rayfin, preview) (rayfin_app.py, docs/RAYFIN-APP.md). The tenant setting "Enable Fabric App
Items (preview)" is checked before the source is read (off: the admin card, nothing more); the ticked key figures, list
pages and charts come as outputs[].app; the dry run gives the pages, the read-only connector and its API with every
link, the package and the commands; Create makes the empty App item by Create App Backend (the only documented call)
and records it like every other output. Fabric's 403 "The feature is not available" is the same admin card.

n185: two choices on the pipeline, both off unless ticked (outputs[].jobs = {run_once, schedule}): Run once starts one
run after the pipeline and its notebooks exist, and Schedule adds a daily or every-N-hours schedule, or updates the one
this Krusgraph item made (outputs.json's schedule ids, sent as schedule_ids); a schedule it did not make is never touched
(pipeline_jobs.py, which cites the Job Scheduler APIs). Both need DataPipeline.Execute.All (or Item.Execute.All) on the
workload app: without it the card's `jobs.permission` says so with the Entra steps and the manual Fabric steps, and
Create builds the pipeline and runs or schedules nothing. Create does not wait for the run: the editor reads it with
POST /workload/v1/pipeline-run, so no other card waits for it.

n185, the data agent (the founder's additions 1 to 4 of 9 November 2026): outputs[].agent = {layer, publish, copilot}.
The agent reads one layer: the silver tables when they are in the lakehouse (the default), the gold views as an option,
else the source tables, and never two (data_agent.select_layer). "Publish the agent in Fabric" and "Also make it
available in Microsoft 365 Copilot" are separate ticks, both off; Copilot needs Publish ticked first. Publishing in
Fabric (Items_PublishDataAgent) happens only when ticked, when the agent reads one layer, and, with Run once ticked, after
that run succeeded: Create starts the run without waiting, so the editor sends the agent once more with
after_run {status} when it has read the run's end (agent_publish.decide). Microsoft 365 Copilot has no documented API:
its card is the preflight (agent_publish.copilot_preflight: capacity SKU, tenant settings, licences, each with Learn's
link, Unverified where it cannot be read) and the portal step. Nothing is ever retried in a loop.
n209: with Run once ticked, the examples are "not checked yet" until the after_run call of a run that succeeded checks
them (a run that did not succeed leaves them not checked and publishes nothing); an example Fabric could not connect
for is sent once more, exactly once, and then reads "not checked yet" with the reason, never invalid (recheck_examples).
n222 (the founder's live test of 11 November 2026, "it must go faster, and I want suggestions on which data products to
create"): a dry run prepares its outputs side by side (the report after its model) and says how many are prepared; every
build lists the workspace's items once (deploy.one_listing); /review and /check answer suggested_products, domain_draft's
proposal in the editor's words (suggest_products), and the ticked ones come back on the dry run as data products.
"""
from __future__ import annotations

from .hardening_c import next_page as _next_page  # SEC4c: KRUSGRAPH_PAGE_HOST, off by default

import contextvars
import hashlib
import json
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import sys
import time

from .errors import WORKSPACE_TYPE_PATH as _WORKSPACE_TYPE_PATH, SchemaEmpty
from .multi_schema import slug as _slug
from .deploy import SOURCE_ITEM_TYPES, list_items as _list_items, one_listing as _one_listing, outside_listing as _outside_listing
from .folders import use as _folders_use

PREFIX = "/workload/v1"
FABRIC_ORIGIN = re.compile(r"^https://([a-z0-9-]+\.)*(fabric\.microsoft\.com|powerbi\.com)$")
FRAME_ANCESTORS = "https://*.fabric.microsoft.com https://*.powerbi.com"
SECURITY_HEADERS = {
    "Content-Security-Policy": f"default-src 'none'; frame-ancestors {FRAME_ANCESTORS}",
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
}
OUTPUTS = {"graphql": "API for GraphQL"}
# n174: every output the MCP tools can build, in the order a build runs them and the preview shows them: the data flow
# (silver, gold, pipeline), then the model before its report, the API, the ontology and the data agent. `needs` is the
# delegated permissions, each a tuple of alternatives (Item.ReadWrite.All covers every item type); none is an Execute
# permission, since nothing here runs or schedules a notebook or a pipeline. `updates`: the tool updates an item of that
# name in place (a report is never updated: create_report refuses a name that exists).
NOTEBOOK = ("Notebook.ReadWrite.All", "Item.ReadWrite.All")
KINDS = {
    "silver_notebook": {"label": "Silver notebook", "type": "Notebook", "tool": "create_silver_notebook", "updates": True,
                        "needs": (NOTEBOOK,), "suffix": "silver"},
    "gold_views": {"label": "Gold views", "type": "Notebook", "tool": "create_gold_views", "updates": True,
                   "needs": (NOTEBOOK,), "suffix": "gold"},
    "pipeline": {"label": "Pipeline", "type": "DataPipeline", "tool": "create_pipeline", "updates": True,
                 "needs": (NOTEBOOK, ("DataPipeline.ReadWrite.All", "Item.ReadWrite.All")), "suffix": "pipeline"},
    "semantic_model": {"label": "Semantic model", "type": "SemanticModel", "tool": "create_semantic_model", "updates": True,
                       "needs": (("SemanticModel.ReadWrite.All", "Item.ReadWrite.All"),), "suffix": "model"},
    "report": {"label": "Report", "type": "Report", "tool": "create_report", "updates": False,
               "needs": (("Report.ReadWrite.All", "Item.ReadWrite.All"), ("SemanticModel.ReadWrite.All", "Item.ReadWrite.All")),
               "suffix": "report"},
    "graphql": {"label": "API for GraphQL", "type": "GraphQLApi", "tool": "create_backend", "updates": True,
                "needs": (("GraphQLApi.ReadWrite.All", "Item.ReadWrite.All"),), "suffix": "api"},
    "ontology": {"label": "Ontology", "type": "Ontology", "tool": "create_ontology", "updates": True,
                 "needs": (("Item.ReadWrite.All",),), "suffix": "ontology"},
    "data_agent": {"label": "Data agent", "type": "DataAgent", "tool": "create_data_agent", "updates": True,
                   "needs": (("DataAgent.ReadWrite.All", "Item.ReadWrite.All"),), "suffix": "agent"},
    # n181: the App item (AppBackend, preview) by Create App Backend (Item.ReadWrite.All); its pages, read-only connector
    # and GraphQL API go in with the package and `rayfin up` (rayfin_app.py). Never updated: an App of that name is not
    # rebuilt, a new name is offered.
    "rayfin_app": {"label": "App (Rayfin, preview)", "type": "AppBackend", "tool": "rayfin_connector", "updates": False,
                   "needs": (("Item.ReadWrite.All",),), "suffix": "app"},
}
ORDER = tuple(KINDS)
WORKLOAD_APP_NAME = "Krusgraph workload (dev)"
_PRODUCT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _.-]{0,79}$")
STATUS = {"bad_request": 400, "bad_input": 400, "sign_in": 401, "sql_sign_in": 401, "mfa": 401, "consent": 403,
          "no_access": 403, "feature_disabled": 403, "not_found": 404, "schema_not_found": 404, "table_not_found": 404,
          "would_remove": 409, "already_exists": 409, "capacity": 409, "source_not_ready": 409, "rate_limited": 429,
          "throttled": 429, "server_config": 500, "timeout": 504, "upgrade": 402,
          # REV: refusals the editor's person fixes (a confirm that does not match, a permission, an owner), not a 502
          "not_allowed": 403, "needs_permission": 403, "bad_owner": 400,
          "folders_unavailable": 409,                              # ARCH1: Fabric's folders API (preview) does not answer
          # OPS1: a schedule Krusgraph did not make (never changed), and a keep-fresh action without its dry run's code
          "not_ours": 403, "confirm": 409}
NOTHING_CHANGED = "Nothing was created or changed in Fabric."
# AT1 (requirement 2.3): errors.HINTS speaks to an MCP client ("sign in again in your MCP client"). In the Krusgraph
# editor the person signed in to Fabric, and the editor gets its token from the Fabric host (acquireFrontendAccessToken),
# so these kinds get the editor's own words. The engine does not hand an Entra claims challenge back to the editor, and
# the editor cannot ask Fabric for a step-up sign-in: the mfa hint says so instead of promising that a retry fixes it.
EDITOR_HINTS = {
    "mfa": ("Your organisation's sign-in policy (Conditional Access, for example multifactor authentication) asked for a "
            "sign-in step that the Krusgraph editor cannot ask Fabric for. Sign out of Fabric, sign in again and complete "
            "every step Microsoft asks for, then open this item again. If the same message comes back, ask your Microsoft "
            "Entra administrator which Conditional Access policy applies to Krusgraph; give them the reference below."),
    "sign_in": ("The sign-in Fabric gave the Krusgraph editor has expired or was not accepted. Reload the page in Fabric, "
                "or sign out of Fabric and sign in again, then open this item again."),
    "sql_sign_in": ("The source's SQL analytics endpoint did not accept your sign-in. Reload the page in Fabric and try "
                    "again; if it repeats, your account may lack access to the source: open it in Fabric to check."),
}


def for_editor(answer, depth: int = 0):
    """The answer with the editor's own hint on every error of a kind in EDITOR_HINTS, also on an output's card inside
    a build's answer (the tools' safe() answers carry the MCP hint). Everything else is returned as it was."""
    if depth > 6:
        return answer
    if isinstance(answer, list):
        return [for_editor(x, depth + 1) for x in answer]
    if not isinstance(answer, dict):
        return answer
    out = {k: (for_editor(v, depth + 1) if isinstance(v, (dict, list)) else v) for k, v in answer.items()}
    hint = EDITOR_HINTS.get(out.get("kind")) if "error" in out and isinstance(out.get("kind"), str) else None
    if hint:
        out["hint"] = hint
    return out
_NAME = re.compile(r"^[A-Za-z0-9_]{1,123}$")


class BadRequest(ValueError):
    pass


# WB8 (requirement 2.4): one correlation id per request, on every log line of that request and on every error answer.
# In the Extensibility Toolkit the editor calls this engine itself, so Fabric adds no activity id of its own (Microsoft
# Learn, extensibility-toolkit/authentication-javascript-api: the token only; read 23 November 2026). The editor sends
# a fresh id per call (CORRELATION_HEADER, engineClient.ts); a missing or malformed one is replaced by a new UUID. Fabric's
# own ActivityId and RequestId (workload-development-kit/supportability; extensibility-toolkit/
# how-to-enable-remote-item-lifecycle: "Extra required headers include ActivityId, RequestId, and x-ms-client-tenant-id")
# arrive only on calls Fabric makes; when present they are logged beside it. docs/TRUST.md, "Tracing an incident".
CORRELATION_HEADER = "x-krusgraph-correlation-id"
FABRIC_ID_HEADERS = {"activityid": "fabric_activity_id", "requestid": "fabric_request_id",
                     "x-ms-root-activity-id": "fabric_root_activity_id"}
_CORRELATION_OK = re.compile(r"^[A-Za-z0-9-]{8,64}$")
_CID: contextvars.ContextVar[str | None] = contextvars.ContextVar("krusgraph_correlation_id", default=None)


def correlation_id(headers) -> tuple[str, dict]:
    """The request's correlation id (the editor's, when well formed, else a new UUID) and Fabric's own ids when sent."""
    import uuid
    got = (headers.get(CORRELATION_HEADER) or "").strip()
    cid = got if _CORRELATION_OK.match(got) else str(uuid.uuid4())
    fabric = {}
    for h, key in FABRIC_ID_HEADERS.items():
        v = (headers.get(h) or "").strip()
        if _CORRELATION_OK.match(v):
            fabric[key] = v
    return cid, fabric


def log(event: str, **fields) -> None:
    """n179: one JSON line on the console (Log Analytics when the deploy sends console logs there): what the workload
    routes did and why a call failed, so 'Failed to fetch' in the browser can be matched to a cause. Names of routes,
    outputs, kinds and durations only: no token, no body, no table contents, no item names."""
    try:                                                          # the process's peak memory so far, to tell an OOM restart
        import resource
        fields.setdefault("peak_rss_mb", round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024))
    except (ImportError, OSError):
        pass
    cid = _CID.get()
    if cid:
        fields.setdefault("cid", cid)
    line = json.dumps({"krusgraph": "workload", "event": event, **fields}, default=str)
    sys.stdout.write(line + "\n")
    sys.stdout.flush()


# ------------------------------------------------------------------ request checks -----------------------------------

def _text(body: dict, key: str, default: str | None = None, limit: int = 200) -> str:
    v = body.get(key, default)
    if not isinstance(v, str) or not v.strip() or len(v) > limit:
        raise BadRequest(f"{key!r} is required: a non-empty text of at most {limit} characters")
    return v.strip()


def _schema_text(body: dict) -> str:
    """The schema, as before (at most 128 characters), or MLA's several schemas of one lakehouse, `sap+crm`: at most
    MAX_PARTS, each a lakehouse schema name (letters, digits and _; Learn, "What are lakehouse schemas?"), repeats
    dropped, joined by "+" in the order sent."""
    from . import multi_schema as M
    raw = body.get("schema", "dbo")
    if not (isinstance(raw, str) and M.is_multi(raw)):
        return _text(body, "schema", "dbo", 128)
    if len(raw) > 1024:
        raise BadRequest("'schema' is at most 1024 characters: the schemas joined by '+'")
    names = M.parts(raw)
    if len(names) > M.MAX_PARTS:
        raise BadRequest(f"'schema': at most {M.MAX_PARTS} schemas in one plan; got {len(names)}")
    bad = [n for n in names if not M.NAME.match(n)]
    if bad:
        raise BadRequest("'schema': a lakehouse schema name holds letters, digits and underscores only; not "
                         + ", ".join(repr(b) for b in bad))
    return M.SEP.join(names)


def _source(body: dict) -> dict:
    """workspace and source as ids (what the editor's lakehouse picker gives), source_name for the review file. CSN2:
    csn_path, a CSN file or folder under the lakehouse's Files (default Files/krusgraph/csn/ when it is there)."""
    out = {"workspace": _text(body, "workspace"), "source": _text(body, "source"),
           "source_name": _text(body, "source_name", body.get("source")), "schema": _schema_text(body)}
    if body.get("csn_path") not in (None, ""):
        from .csn_onelake import clean_path
        try:
            out["csn_path"] = clean_path(_text(body, "csn_path", None, 400))
        except ValueError as e:
            raise BadRequest(str(e)) from None
    up = body.get("csn_upload")
    if up not in (None, ""):                                        # WB5: a CSN chosen in the editor, sent with the request
        from .csn_onelake import MAX_FILE_BYTES
        if not isinstance(up, dict) or not isinstance(up.get("csn"), dict):
            raise BadRequest("'csn_upload' is {name, csn}: the file's name and its parsed JSON object")
        name = up.get("name") or "uploaded.csn.json"
        if not isinstance(name, str) or len(name) > 120:
            raise BadRequest("'csn_upload.name' is the file's name, at most 120 characters")
        if len(json.dumps(up["csn"], ensure_ascii=False)) > MAX_FILE_BYTES:
            raise BadRequest(f"the uploaded CSN is larger than {MAX_FILE_BYTES // (1024 * 1024)} MB")
        out["csn_upload"] = {"name": name, "csn": up["csn"]}
    return out


def _connect(req: dict):
    """The source's connection; WB5: an uploaded CSN replaces what the lakehouse's Files would give for this call."""
    from . import server as S, csn_onelake
    s, execute = S._connected(req["workspace"], req["source"], req["schema"], None, **_csn_kw(req))
    up = req.get("csn_upload")
    if up:
        S._attach_csn(execute, csn_onelake.from_upload(up["name"], up["csn"]))
    return s, execute


def _csn_kw(req: dict) -> dict:
    return {"csn_path": req["csn_path"]} if req.get("csn_path") else {}


def _with_csn(out: dict, p) -> dict:
    """CSN2: the CSN's keys and links with the file each came from, and what was looked at in the lakehouse's Files."""
    from .csn_onelake import digest
    d = digest(p)
    if d:
        out["csn"] = d
    return out


def schemas_request(body) -> dict:
    """n179: workspace and source (ids, from the lakehouse picker); the schema is what this call lists."""
    if not isinstance(body, dict):
        raise BadRequest("the body must be a JSON object")
    out = {"workspace": _text(body, "workspace"), "source": _text(body, "source"),
           "source_name": _text(body, "source_name", body.get("source"))}
    if isinstance(body.get("workspace_name"), str) and body["workspace_name"].strip():   # FIX1: the picker's workspace name
        out["workspace_name"] = _text(body, "workspace_name")
    if body.get("with_kind") is True:          # MLB1: a lakehouse added to several says whether it has schemas
        out["with_kind"] = True
    return out


def review_request(body) -> dict:
    if not isinstance(body, dict):
        raise BadRequest("the body must be a JSON object")
    req = _source(body)
    prev, decisions = body.get("previous"), body.get("decisions") or []
    if prev is not None and not isinstance(prev, dict):
        raise BadRequest("'previous' must be the saved review.json object or null")
    if not isinstance(decisions, list) or not all(isinstance(d, dict) and isinstance(d.get("item"), str) for d in decisions):
        raise BadRequest("'decisions' must be a list of {item, review, reason}")
    return {**req, "previous": prev, "decisions": decisions, **_keys_and_confirmed(body), **_since_flag(body), **_sync_flag(body)}


def _sync_flag(body: dict) -> dict:
    """TBL1 (table_gap.py): the editor's Sync SQL endpoint button sends sync_sql_endpoint: true with the review; any
    other value, or none, is no sync. Never set by the editor on its own."""
    if body.get("sync_sql_endpoint") not in (None, False, True):
        raise BadRequest("'sync_sql_endpoint' is true or false")
    return {"sync_sql_endpoint": True} if body.get("sync_sql_endpoint") is True else {}


def _review_gap(out: dict, req: dict, visible, synced: dict | None) -> dict:
    """TBL1: the review's answer with table_gap (Fabric's own list of the lakehouse against what its SQL analytics
    endpoint showed; the editor also shows the quiet states, so its button is always next to the reason) and, after
    the button, sql_endpoint_sync."""
    from . import server as S
    gap = S._table_gap_of(req["workspace"], req["source"], visible, None, bool(synced), quiet=("no_gap",), schema=req.get("schema"))
    if gap:
        out["table_gap"] = gap
    if synced:
        out["sql_endpoint_sync"] = synced
    return out


def _since_flag(body: dict) -> dict:
    """CS1: the editor asks for since_last (what changed since the saved review.json) with since_last: true; an answer
    without the flag is as before."""
    v = body.get("since_last", False)
    if not isinstance(v, bool):
        raise BadRequest("'since_last' must be true or false")
    return {"since_last": True} if v else {}


def _keys_and_confirmed(body: dict) -> dict:
    keys, confirmed = body.get("keys"), body.get("confirmed")
    if keys is not None and not (isinstance(keys, dict) and all(
            isinstance(t, str) and isinstance(c, list) and c and all(isinstance(x, str) for x in c) for t, c in keys.items())):
        raise BadRequest("'keys' must be {table: [column, ...]} or null")
    fields = ("source", "source_cols", "target", "target_cols")
    if confirmed is not None and not (isinstance(confirmed, list) and all(
            isinstance(c, dict) and isinstance(c.get("source"), str) and isinstance(c.get("target"), str)
            and all(isinstance(c.get(f), list) and c[f] for f in fields[1::2]) for c in confirmed)):
        raise BadRequest("'confirmed' must be a list of {source, source_cols, target, target_cols} or null")
    return {"keys": keys or None, "confirmed": [{f: c[f] for f in fields} for c in confirmed] if confirmed else None}


def check_request(body) -> dict:
    """n173: the source, the item's review.json (the decisions and corrections to check) and max_items (default 60)."""
    if not isinstance(body, dict):
        raise BadRequest("the body must be a JSON object")
    req = _source(body)
    if not isinstance(body.get("review"), dict):
        raise BadRequest("'review' (the item's review.json) is required: the check counts what the review holds")
    n = body.get("max_items", 60)
    if not isinstance(n, int) or isinstance(n, bool) or not 1 <= n <= 200:
        raise BadRequest("'max_items' must be a whole number from 1 to 200 (default 60)")
    return {**req, "review": body["review"], "max_items": n, **_since_flag(body)}


def _item_name(v, what: str) -> str:
    if not isinstance(v, str) or not _NAME.match(v.strip()):
        raise BadRequest(f"{what} {v!r}: letters, digits and underscores only, at most 123")
    return v.strip()


def _studio_on() -> bool:
    from .guided_studio import on
    return on()


def build_request(body) -> dict:
    """Two forms. Phase 1 (n166): name plus outputs ["graphql"], answered as before. n174: outputs as a list of
    {kind, name} (report: model, the name or id of an existing semantic model, or omitted for the one this build makes),
    with product {name} to bundle them and created (outputs.json's created ids: the items this Krusgraph item may update)."""
    if not isinstance(body, dict):
        raise BadRequest("the body must be a JSON object")
    req = _source(body)
    dry_run = body.get("dry_run", True)
    if not isinstance(dry_run, bool):
        raise BadRequest("'dry_run' must be true or false (default true)")
    outputs = body.get("outputs", ["graphql"])
    if not isinstance(outputs, list) or not outputs:
        raise BadRequest("'outputs' must be a non-empty list of {kind, name}")
    if all(isinstance(o, str) for o in outputs):                 # phase 1's form
        name = _item_name(_text(body, "name", limit=123), "item name")
        unknown = [o for o in outputs if o not in OUTPUTS]
        if unknown:
            raise BadRequest(f"unknown output: {', '.join(map(str, unknown))}. With a name and a list of kinds the build makes an "
                             f"API for GraphQL; send outputs as [{{kind, name}}] for {', '.join(k for k in ORDER if k != 'graphql')}.")
        if not isinstance(body.get("review"), dict):
            raise BadRequest("'review' (the item's review.json) is required: the build uses its decisions")
        return {**req, "name": name, "outputs": outputs, "dry_run": dry_run, "review": body["review"], "form": 1}
    chosen = []
    for o in outputs:
        if not isinstance(o, dict) or o.get("kind") not in KINDS:
            raise BadRequest(f"each output is {{kind, name}} with kind one of {', '.join(ORDER)}; got {o!r}")
        if any(c["kind"] == o["kind"] for c in chosen):
            raise BadRequest(f"{o['kind']} is chosen twice; one of each per build")
        c = {"kind": o["kind"], "name": _item_name(o.get("name"), KINDS[o["kind"]]["label"] + " name")}
        if o["kind"] == "rayfin_app" and o.get("app") is not None:     # n181: the ticked key figures, pages and charts
            c["app"] = _app_request(o["app"])
        if o["kind"] == "data_agent" and o.get("agent") is not None:  # n185: one layer; Publish and Copilot, both off by default
            c["agent"] = _agent_request(o["agent"])
        if o["kind"] == "pipeline" and o.get("jobs") is not None:    # n185: Run once and Schedule, both off by default
            c["jobs"] = _jobs_request(o["jobs"])
        if o["kind"] == "semantic_model" and o.get("roles") is not None:   # BL46: the role candidates the person accepted
            c["roles"] = _roles_request(o["roles"])
        if o["kind"] == "semantic_model" and o.get("preview") is True and _studio_on():   # VL4f: VL3's preview answers,
            c["preview"] = True                                                          # dry run only, view switch on
        if o["kind"] == "report" and o.get("model") not in (None, ""):
            if not isinstance(o["model"], str) or len(o["model"]) > 123:
                raise BadRequest("report.model: the name or id of an existing semantic model, or empty for the one this build makes")
            c["model"] = o["model"].strip()
        chosen.append(c)
    kinds = {c["kind"] for c in chosen}
    report = next((c for c in chosen if c["kind"] == "report"), None)
    if report and not report.get("model") and "semantic_model" not in kinds:
        raise BadRequest("a report needs a semantic model: choose Semantic model too, or name an existing model for the report")
    names = [c["name"].lower() for c in chosen if c["kind"] in ("silver_notebook", "gold_views")]
    if len(names) != len(set(names)):
        raise BadRequest("the silver and the gold notebook need two different names")
    product = body.get("product")
    if product is not None:
        if not isinstance(product, dict) or not isinstance(product.get("name"), str) or not _PRODUCT.match(product["name"].strip()):
            raise BadRequest("product: {name}, letters, digits, spaces, '.', '_' or '-', at most 80, or null")
        owner = product.get("owner")                               # ED2: the data product's owner, the signed-in person by default
        if owner is not None and (not isinstance(owner, str) or len(owner.strip()) > 120):
            raise BadRequest("product.owner: the owner's name or e-mail, at most 120 characters, or null for the signed-in person")
        product = {"name": product["name"].strip(), **({"owner": owner.strip()} if owner and owner.strip() else {})}
    created = body.get("created") or []
    if not isinstance(created, list) or not all(isinstance(c, dict) and isinstance(c.get("id"), str) for c in created):
        raise BadRequest("'created' must be outputs.json's created list ({type, id, name, workspace}) or empty")
    if not isinstance(body.get("review"), dict):
        raise BadRequest("'review' (the item's review.json) is required: the build uses its decisions")
    flags = {}
    for f in ("skip_built", "finish", "refresh_only", "select_tables"):           # n179: Create one output per request, then the summary
        v = body.get(f, False)
        if not isinstance(v, bool):
            raise BadRequest(f"'{f}' must be true or false (default false)")
        flags[f] = v
    if flags["finish"] and dry_run:
        raise BadRequest("'finish' gives the product and the data flow of a Create from 'created'; it needs dry_run false")
    only = body.get("only")                                       # n179: the outputs this request builds; the rest is context
    if only is not None:
        if not isinstance(only, list) or not only or any(k not in {c["kind"] for c in chosen} for k in only):
            raise BadRequest("'only' must be a non-empty list of kinds among the outputs (the ones this request builds)")
        flags["only"] = list(only)
    if flags["refresh_only"] and (dry_run or flags.get("only") != ["semantic_model"]):
        raise BadRequest("'refresh_only' refreshes the semantic model this Krusgraph item built: only [semantic_model], dry_run false")
    if flags["select_tables"] and (dry_run or flags.get("only") != ["data_agent"]):   # W2: the agent card's Select tables now
        raise BadRequest("'select_tables' selects the data agent's tables again: only [data_agent], dry_run false")
    update = body.get("update")                                   # n180: Update of an output built from another plan
    if update is not None:
        if not isinstance(update, list) or any(k not in {c["kind"] for c in chosen} for k in update):
            raise BadRequest("'update' must be a list of kinds among the outputs (the ones to update in place)")
        if any(not KINDS[k]["updates"] for k in update):
            raise BadRequest("a report is never updated in place; choose a new name for it")
        flags["update"] = list(update)
    confirm = body.get("confirm") or {}
    if not isinstance(confirm, dict) or not all(isinstance(v, str) for v in confirm.values()):
        raise BadRequest("'confirm' must be {kind: the confirm_update its Update's dry run gave}")
    flags["confirm"] = confirm
    sids = body.get("schedule_ids") or []                         # n185: outputs.json's schedules, the ones this Krusgraph item made
    if not isinstance(sids, list) or not all(isinstance(x, str) and len(x) <= 64 for x in sids):
        raise BadRequest("'schedule_ids' must be outputs.json's schedule ids (a list of ids) or empty")
    flags["schedule_ids"] = sids
    after = body.get("after_run")                                 # n185: the pipeline run's end, as the editor read it
    if after is not None:
        if not isinstance(after, dict) or after.get("status") not in ("Succeeded", "Failed", "Running", "Unknown", "NotStarted"):
            raise BadRequest("'after_run' is {status: Succeeded, Failed, Running, Unknown or NotStarted}")
        flags["after_run"] = {"status": after["status"]}
    pending = body.get("pending") or []                           # n197: items a Create sent and Fabric may finish later
    if (not isinstance(pending, list) or len(pending) > 60
            or not all(isinstance(x, dict) and isinstance(x.get("name"), str) and isinstance(x.get("type"), str) for x in pending)):
        raise BadRequest("'pending' must be outputs.json's pending list ({output, type, name}) or empty")
    flags["pending"] = [{"type": x["type"][:40], "name": x["name"][:123], "output": str(x.get("output") or "")[:40],
                         "at": str(x.get("at") or "")[:40]} for x in pending]   # n207: when the step was sent
    flags["target"] = target_request(body.get("target"))         # n201, n221
    flags.update(layers_request(body))                             # WB2 (#54): the silver and gold schema, dry run and Create alike
    flags["products"] = _ticked_products(body.get("products"))     # n222: the suggested data products the person ticked
    flags["folder"] = folder_request(body.get("folder"))            # FOLDER1: the Krusgraph item's folder
    about = _about_request((body.get("product") or {}).get("about"))   # DPO1: product.about, for the data agent (KRUSGRAPH_DPO1)
    if about:
        flags["about"] = about
    flags.update(_ids(body))
    from . import create_guard
    flags.update(create_guard.continue_flag(body))                 # DUP1: POL2's Continue for any caller (KRUSGRAPH_DUP1)
    chosen.sort(key=lambda c: ORDER.index(c["kind"]))
    return {**req, "outputs": chosen, "dry_run": dry_run, "review": body["review"], "product": product,
            "created": [{k: c.get(k) for k in ("type", "id", "name", "workspace", "output", "plan") if k != "plan" or isinstance(c.get(k), dict)}
                        for c in created], "form": 2, **flags}


def folder_request(v) -> dict | None:
    """FOLDER1: {name: the Krusgraph item's display name, id: the folder id outputs.json kept (optional)}, or null for no
    folder (the items go to the workspace root, as before; the MCP tools and the guided chat send none)."""
    if v is None:
        return None
    if not isinstance(v, dict) or not isinstance(v.get("name"), str) or not v["name"].strip() or len(v["name"]) > 256:
        raise BadRequest("'folder' is {name: the Krusgraph item's name, id: the stored folder id or null}, or null")
    fid = v.get("id")
    if fid not in (None, "") and not (isinstance(fid, str) and _GUID.match(fid)):
        raise BadRequest("'folder.id' is the id (a GUID) of the folder an earlier Create used, or null")
    return {"name": v["name"].strip(), "id": (fid or "").lower() or None}


def build_folder(req: dict, workspace: str, headers: dict, dry_run: bool, scopes: set[str] | None):
    """FOLDER1: (what the answer says about the folder, what create bodies use). The dry run reads only (folders.plan);
    Create finds or makes the folder on its first item create (folders.BuildFolder). None, None: no folder asked for."""
    from . import folders
    f = req.get("folder")
    if not f or req.get("finish") or req.get("refresh_only") or req.get("select_tables"):
        return None, None
    if dry_run:
        return folders.plan(workspace, f["name"], f.get("id"), headers, scopes), None
    return None, folders.BuildFolder(workspace, f["name"], f.get("id"), headers, scopes, log)


def _folder_answer(out: dict, said: dict | None, resolver) -> None:
    """FOLDER1: the folder line of a build's answer, and the ontology's card note (Create Ontology takes no folder)."""
    from . import folders
    said = said or (resolver.result if resolver is not None else None)
    if not said:
        # FOLD2: a Create step that made only the ontology never resolves the folder (Create Ontology takes none), so its
        # card said nothing and the ontology sat at the top of the workspace silently. Read only (folders.plan): the note
        # when the build's folder is there or would be made, never a folder made for it.
        if resolver is None or not any(c.get("output") == "ontology" for c in out.get("outputs") or []):
            return
        try:
            seen = folders.plan(resolver.ws, resolver.item_name, resolver.stored_id, resolver.headers, resolver.scopes)
        except Exception:                                          # noqa: BLE001 — a note never breaks the answer
            return
        if seen.get("id") or seen.get("action") == "create":
            _ontology_note(out)
        return
    out["folder"] = said
    if said.get("id") or said.get("action") == "create":
        _ontology_note(out)


def _ontology_note(out: dict) -> None:
    from . import folders
    for c in out.get("outputs") or []:
        if c.get("output") == "ontology":
            c["folder_note"] = folders.NOT_IN_FOLDER


def _roles_request(roles) -> list[str]:
    """BL46: semantic_model.roles, the row-level security roles accepted from the dry run's role_candidates, by the column
    each filters on (["BUKRS"]). Checked for shape here; whether a rule proposes it is checked against the plan by
    create_semantic_model, which refuses an unknown one in plain words before anything is read."""
    if (not isinstance(roles, list) or len(roles) > 20
            or not all(isinstance(r, str) and re.match(r"^\$?[A-Za-z][A-Za-z0-9_]{0,63}$", r.strip()) for r in roles)):
        raise BadRequest("semantic_model.roles: a list of column names from the dry run's role_candidates, such as [\"BUKRS\"], "
                         "or omitted for none")
    return [r.strip() for r in roles]


def layers_request(body: dict) -> dict:
    """WB2 (#54): silver_schema and gold_schema of the build request, "" when not given. The editor sends the same request
    to the dry run and to Create, so both build and read the same schemas (layer_args)."""
    from . import layer_schemas as _ls
    out = {}
    for key in ("silver_schema", "gold_schema"):
        v = body.get(key)
        if v in (None, ""):
            out[key] = ""
            continue
        if not isinstance(v, str):
            raise BadRequest(f"'{key}' must be a lakehouse schema name or empty")
        try:
            out[key] = _ls.check(v, key)
        except _ls.LayerSchemaError as e:
            raise BadRequest(str(e)) from None
    if out["silver_schema"] and out["silver_schema"].lower() == out["gold_schema"].lower():
        raise BadRequest("silver_schema and gold_schema must be two different schemas")
    return out


WRITES_LAYERS = ("silver_notebook", "gold_views", "pipeline")


def layer_args(kind: str, chosen: dict, req: dict) -> dict:
    """WB2 (#54): the silver and gold schema each output's tool gets. A build that writes silver or gold (or names the
    schemas) passes them to every output, the defaults included, so the model reads where this same build writes; a
    build that only reads passes the request's own (or "", and the tool reads them from this source's pipeline)."""
    from . import layer_schemas as _ls
    silver, gold = req.get("silver_schema") or "", req.get("gold_schema") or ""
    if any(k in chosen for k in WRITES_LAYERS) or kind in WRITES_LAYERS:
        silver, gold = silver or _ls.DEFAULT_SILVER, gold or _ls.DEFAULT_GOLD
    if kind == "silver_notebook":
        return {"silver_schema": silver or _ls.DEFAULT_SILVER}
    if kind in ("gold_views", "pipeline"):
        return {"silver_schema": silver or _ls.DEFAULT_SILVER, "gold_schema": gold or _ls.DEFAULT_GOLD}
    if kind in ("semantic_model", "ontology", "verify"):
        return {"silver_schema": silver}
    if kind == "data_agent":
        return {"silver_schema": silver, "gold_schema": gold}
    return {}


_GUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
_LAKEHOUSE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,122}$")
BUILD_IN = ("item", "source")


def target_request(target) -> dict | None:
    """Where the build writes. n201: lakehouse, the id or name of the lakehouse a read-only source's silver and gold go to
    (null: the first of the workspace). n221: workspace, the workspace the Krusgraph item builds in (a GUID: the item's
    own by default, or the source's, as `where` says); create_lakehouse, the name of a lakehouse Create may make there,
    with schemas, when the person ticked it (the dry run names it and makes nothing)."""
    if target is None:
        return None
    if not isinstance(target, dict) or not (target.get("lakehouse") is None or isinstance(target.get("lakehouse"), str)
                                            and 0 < len(target["lakehouse"].strip()) <= 128):
        raise BadRequest("'target' is {lakehouse: the id or name of a lakehouse of this workspace} or null for the default")
    out = {"lakehouse": (target.get("lakehouse") or "").strip() or None}
    ws = target.get("workspace")
    if ws is not None:
        if not isinstance(ws, str) or not _GUID.match(ws):
            raise BadRequest("'target.workspace' is the id (a GUID) of the workspace the build writes to")
        out["workspace"] = ws.lower()
    where = target.get("where")
    if where is not None:
        if where not in BUILD_IN:
            raise BadRequest("'target.where' is item (this item's workspace, the default) or source (the source's workspace)")
        out["where"] = where
    make = target.get("create_lakehouse")
    if make not in (None, ""):
        if not isinstance(make, str) or not _LAKEHOUSE.match(make.strip()):
            raise BadRequest("'target.create_lakehouse': a lakehouse name, letters, digits and underscores, starting with a letter")
        out["create_lakehouse"] = make.strip()
    return out


_CREATE_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


_SLUG = re.compile(r"^[a-z0-9_]{1,80}$")


def _ticked_products(v) -> list[dict]:
    """n222: [{id, name}] of the suggestions the person ticked (outputs.json's products); the tables come from the engine."""
    if v is None:
        return []
    if (not isinstance(v, list) or len(v) > 30
            or not all(isinstance(x, dict) and isinstance(x.get("id"), str) and _SLUG.match(x["id"]) for x in v)):
        raise BadRequest("'products' must be the ticked suggestions [{id, name}] (outputs.json's products) or empty")
    return [{"id": x["id"], "name": str(x.get("name") or x["id"])[:80]} for x in v]


def _ids(body: dict) -> dict:
    """n197: item_id (the Krusgraph item, a GUID) and create_id (one Create of it), both optional: with them a
    background operation is listed under the item, so a reopened editor finds the Create it left."""
    out = {}
    item, create = body.get("item_id"), body.get("create_id")
    if item is not None:
        if not isinstance(item, str) or not _GUID.match(item):
            raise BadRequest("'item_id' is the Krusgraph item's id (a GUID)")
        out["item_id"] = item.lower()
    if create is not None:
        if not isinstance(create, str) or not _CREATE_ID.match(create):
            raise BadRequest("'create_id' is letters, digits, '-' or '_', at most 64")
        out["create_id"] = create
    name = body.get("item_name")                                   # ED2: the Krusgraph item's name, for the lakehouse's default name
    if isinstance(name, str) and name.strip():
        out["item_name"] = name.strip()[:123]
    return out


def operation_request(body) -> dict:
    """n197: POST /workload/v1/operation {operation_id} (one operation) or {item_id} (the item's latest Create)."""
    if not isinstance(body, dict):
        raise BadRequest("the body must be a JSON object")
    op = body.get("operation_id")
    if op is not None:
        if not isinstance(op, str) or not re.fullmatch(r"[0-9a-f]{32}", op):
            raise BadRequest("'operation_id' is the id a 202 answer gave")
        return {"operation_id": op, "workspace": "", "source_name": ""}
    ids = _ids(body)
    if "item_id" not in ids:
        raise BadRequest("send operation_id, or item_id for the item's latest Create")
    return {**ids, "workspace": "", "source_name": ""}


def _app_request(app) -> dict:
    """n181/n189: the App's choices as outputs.json keeps them: kpis, tables, charts and filters (lists of option ids;
    filters absent: the defaults), chart_types {chart id: bar|line|table}, page_order [page ids], accent (a preset).
    Whether an id or a type fits the plan is rayfin_app.resolve's to say (a bad_input answer with the options)."""
    if not isinstance(app, dict) or any(not isinstance(app.get(k, []), list) or not all(isinstance(i, str) for i in app.get(k, []))
                                        for k in ("kpis", "tables", "charts", "filters", "page_order")):
        raise BadRequest("rayfin_app.app: {kpis, tables, charts, filters, page_order}, each a list of ids from the dry run; "
                         "chart_types {chart id: bar|line|table}; accent")
    out = {k: list(app.get(k, [])) for k in ("kpis", "tables", "charts")}
    if app.get("filters") is not None:
        out["filters"] = list(app["filters"])
    types = app.get("chart_types")
    if types is not None:
        if not isinstance(types, dict) or not all(isinstance(k, str) and v in ("bar", "line", "table") for k, v in types.items()):
            raise BadRequest("rayfin_app.app.chart_types: {chart id: bar, line or table}")
        out["chart_types"] = dict(types)
    if app.get("page_order"):
        out["page_order"] = list(app["page_order"])
    if app.get("accent") is not None:
        if not isinstance(app["accent"], str) or len(app["accent"]) > 20:
            raise BadRequest("rayfin_app.app.accent: one of the presets the dry run lists")
        out["accent"] = app["accent"]
    return out


def _agent_request(agent) -> dict:
    """outputs[].agent of the data agent: {layer: silver (default), gold or source, publish: false, copilot: false}."""
    if not isinstance(agent, dict):
        raise BadRequest("data_agent.agent: {layer, publish, copilot}")
    layer = agent.get("layer", "silver")
    if layer not in ("silver", "gold", "source"):
        raise BadRequest("data_agent.agent.layer is silver, gold or source")
    for k in ("publish", "copilot"):
        if not isinstance(agent.get(k, False), bool):
            raise BadRequest(f"data_agent.agent.{k} must be true or false (default false)")
    if agent.get("copilot") and not agent.get("publish"):
        raise BadRequest("data_agent.agent.copilot needs publish: an agent is made available in Microsoft 365 Copilot only once published")
    return {"layer": layer, "publish": agent.get("publish", False), "copilot": agent.get("copilot", False)}


def _jobs_request(jobs) -> dict:
    """outputs[].jobs of the pipeline: {run_once: bool, schedule: null or pipeline_jobs.schedule_spec's input}."""
    from . import pipeline_jobs
    if not isinstance(jobs, dict) or not isinstance(jobs.get("run_once", False), bool):
        raise BadRequest("pipeline.jobs: {run_once: true or false, schedule: null or {every, at, hours, time_zone, start}}")
    try:
        spec = pipeline_jobs.schedule_spec(jobs.get("schedule"))
    except pipeline_jobs.ScheduleError as exc:
        raise BadRequest(f"pipeline.jobs.{exc}") from None
    return {"run_once": jobs.get("run_once", False), "schedule": spec}


def pipeline_run_request(body) -> dict:
    """n185: POST /workload/v1/pipeline-run {workspace, pipeline_id, pipeline_name, run_id, started}: the run now."""
    if not isinstance(body, dict):
        raise BadRequest("the body must be a JSON object")
    out = {}
    for k in ("workspace", "pipeline_id", "pipeline_name", "run_id"):
        v = body.get(k)
        if not isinstance(v, str) or not v.strip() or len(v) > 200:
            raise BadRequest(f"'{k}' is required")
        out[k] = v.strip()
    if not _GUID.match(out["pipeline_id"]) or not _GUID.match(out["run_id"]) or not _GUID.match(out["workspace"]):
        raise BadRequest("workspace, pipeline_id and run_id are Fabric ids (GUIDs)")
    started = body.get("started")
    out["started"] = started if isinstance(started, str) and len(started) <= 40 else None
    out["source_name"] = out["pipeline_name"]                     # for the error layer's words
    return out


_PRODUCT_DOING = {"status": "check this data product", "retire": "retire this data product",
                  "leftovers": "look for leftovers", "adopt": "adopt items into this data product"}


def _not_guid_words(action: str, bad: int, total: int) -> str:
    """WB3 (finding F5 of docs/WORKLOAD-TEST-2026-11-17.md): a sentence for a person, not the field's name, when items
    this Krusgraph item recorded have no Fabric id. Real Fabric ids are GUIDs, so a person should not normally see it."""
    which = "the item" if total == 1 else (f"all {total} items" if bad == total else f"{bad} of the {total} items")
    return (f"Krusgraph cannot {_PRODUCT_DOING.get(action, 'do this')}: {which} this Krusgraph item recorded "
            f"{'has' if which == 'the item' else 'have'} no Fabric id it can look up, so nothing was checked or changed.")


def product_request(body) -> dict:
    """n198: POST /workload/v1/product {action, workspace, item_id, outputs, product, plan_id, ...} (product_life.py):
    status, retire (scope soft or delete; dry_run true by default; confirm and typed_name for the real call), leftovers
    and adopt. outputs is the item's outputs.json; only its created, removed, pending and pipeline_jobs are read."""
    if not isinstance(body, dict):
        raise BadRequest("the body must be a JSON object")
    action = body.get("action")
    if action not in ("status", "retire", "leftovers", "adopt", "archive", "restore"):
        raise BadRequest("'action' is status, retire, leftovers, adopt, archive or restore")
    ws = body.get("workspace")
    if not isinstance(ws, str) or not _GUID.match(ws):
        raise BadRequest("'workspace' is the Krusgraph item's workspace id (a GUID)")
    out = {"action": action, "workspace": ws.lower(), "source": "", "schema": ""}
    out.update(_ids(body))
    o = body.get("outputs")
    if not isinstance(o, dict):
        raise BadRequest("'outputs' is the item's outputs.json")
    lists = {}
    for k in ("created", "removed", "pending"):
        v = o.get(k) or []
        if not isinstance(v, list) or len(v) > 500 or not all(isinstance(x, dict) for x in v):
            raise BadRequest(f"outputs.{k} must be a list of items")
        lists[k] = v
    bad = [c for c in lists["created"]
           if not isinstance(c.get("id"), str) or not _GUID.match(c["id"]) or not isinstance(c.get("workspace"), str) or not _GUID.match(c["workspace"])]
    if bad:
        raise BadRequest(_not_guid_words(action, len(bad), len(lists["created"])))
    jobs = o.get("pipeline_jobs") if isinstance(o.get("pipeline_jobs"), dict) else {}
    # n210: a schedule's id goes into a DELETE path, so one that is not a GUID is never used (it is left out, not followed)
    schedules = [s for s in jobs.get("schedules") or [] if isinstance(s, dict)
                 and all(isinstance(s.get(k), str) and _GUID.match(s[k]) for k in ("id", "pipeline_id"))][:100]
    out["outputs"] = {**lists, "pipeline_jobs": {"schedules": schedules}}
    name = body.get("product")
    if not isinstance(name, str) or not _PRODUCT.match(name.strip()):
        raise BadRequest("'product' is the data product's name: letters, digits, spaces, '.', '_' or '-', at most 80")
    out["product"] = out["source_name"] = name.strip()
    plan = body.get("plan_id")
    out["plan_id"] = plan if isinstance(plan, str) and len(plan) <= 80 else None
    if action in ("archive", "restore"):                         # ARCH1 (archive.py), behind KRUSGRAPH_ARCHIVE
        out.update(_archive_request(body, action))
    if action in ("retire", "adopt", "archive"):
        items = body.get("items")
        if action == "adopt" or items is not None:
            if not isinstance(items, list) or not items or len(items) > 200 or not all(isinstance(i, str) and _GUID.match(i) for i in items):
                raise BadRequest("'items' is a list of Fabric item ids (GUIDs)" + ("" if action == "adopt" else ", or absent for the whole data product"))
            items = [i.lower() for i in items]
        out["items"] = items
    if action == "retire":
        if body.get("scope") not in ("soft", "delete"):
            raise BadRequest("'scope' is soft (turn off what Krusgraph scheduled or published) or delete (Delete from Fabric)")
        out["scope"] = body["scope"]
        for k in ("dry_run", "leftovers"):
            v = body.get(k, k == "dry_run")
            if not isinstance(v, bool):
                raise BadRequest(f"'{k}' must be true or false")
            out[k] = v
        for k, limit in (("confirm", 40), ("typed_name", 120)):
            v = body.get(k)
            if v is not None and (not isinstance(v, str) or len(v) > limit):
                raise BadRequest(f"'{k}' is text of at most {limit} characters")
            out[k] = v
        if out["leftovers"] and items is None:
            raise BadRequest("deleting leftovers needs the leftovers' ids in 'items'")
    return out


def _archive_request(body: dict, action: str) -> dict:
    """ARCH1: the fields Archive and Restore read besides the ones Retire reads: dry_run, confirm, typed_name and, for
    restore, the receipts Archive gave (at most archive.MAX_ITEMS)."""
    from . import archive as A
    out = {}
    v = body.get("dry_run", True)
    if not isinstance(v, bool):
        raise BadRequest("'dry_run' must be true or false")
    out["dry_run"] = v
    for k, limit in (("confirm", 40), ("typed_name", 120)):
        x = body.get(k)
        if x is not None and (not isinstance(x, str) or len(x) > limit):
            raise BadRequest(f"'{k}' is text of at most {limit} characters")
        out[k] = x
    if action == "restore":
        recs = body.get("receipts")
        if not isinstance(recs, list) or not recs or len(recs) > A.MAX_ITEMS or not all(isinstance(r, dict) for r in recs):
            raise BadRequest(f"'receipts' is a list of 1 to {A.MAX_ITEMS} receipts that Archive gave")
        out["receipts"] = recs
    return out


def run_product(req: dict) -> dict:
    """n198: the data product page's actions as the signed-in user (product_life.py). Lists and deletes only."""
    from . import archive as A, product_life as life, server as S
    from .deploy import send
    from .lineage import _definition_response
    headers = S._headers(None)

    def http(method, url, **kw):
        return send(method, url, headers, write=method != "get", timeout=30, **kw)

    def read_definition(ws, item_id):
        r = _definition_response(f"{life.FABRIC}/v1/workspaces/{ws}/items/{item_id}/getDefinition", headers)
        return (r.json().get("definition") or {}).get("parts", [])

    o = req["outputs"]
    lefts = None
    if req["action"] in ("leftovers", "adopt") or req.get("leftovers"):
        lefts = life.leftovers(http, req["workspace"], o, req.get("item_id"), req.get("plan_id"), read_definition)
    try:
        if req["action"] == "leftovers":
            log("product", action="leftovers", found=len(lefts["leftovers"]), unread=len(lefts["unread_models"]))
            return {**lefts, "note": NOTHING_CHANGED}
        if req["action"] == "adopt":
            got = life.adopt(lefts, req["items"], req.get("by", ""))
            log("product", action="adopt", adopted=len(got["adopted"]), refused=len(got["refused"]))
            return {**got, "note": "Nothing was changed in Fabric; the editor adds the adopted items to outputs.json."}
        wss = {req["workspace"]} | {c.get("workspace") for c in life.active(o) if c.get("workspace")}
        listings = {ws: life.list_items(http, ws) for ws in sorted(wss)}
        if req["action"] == "status":
            rows = life.status(o, listings)
            log("product", action="status", **{s: sum(1 for r in rows if r["state"] == s) for s in life.STATES})
            from . import product_about as PA                      # DPO1: the editor offers About this data product
            return {"items": rows, "you": req.get("by", ""), "people": life.people(http, req["workspace"]), "note": NOTHING_CHANGED,
                    "archive": A.on(), **({"about": True} if PA.on() else {})}
        if req["action"] in ("archive", "restore"):                # ARCH1: between Turn off and Delete from Fabric
            if not A.on():
                return {"error": "Archive is not switched on for this server.", "kind": "feature_disabled",
                        "hint": f"The operator sets {A.FLAG}=1. Turn off and Delete from Fabric work without it."}
            areq = {**req, "scopes": token_scopes()}
            got = (A.archive(http, areq, listings, read_definition) if req["action"] == "archive"
                   else A.restore(http, areq, listings))
            log("product", action=req["action"], dry_run=got["dry_run"], items=len(got.get("results") or got.get("steps") or []),
                refused=len(got["refused"]))
            return got
        got = life.retire(http, {**req, "items": req.get("items")}, listings, lefts)
        log("product", action="retire", scope=req["scope"], dry_run=req["dry_run"], leftovers=bool(lefts),
            items=len(got.get("items") or got.get("results") or got.get("steps") or []), refused=len(got["refused"]))
        return got
    except life.Refused as e:
        return {"error": str(e), "kind": getattr(e, "kind", "bad_input"),
                "hint": getattr(e, "hint", "") or "Nothing was deleted or changed in Fabric."}


def run_pipeline_status(req: dict) -> dict:
    """The run as the card shows it (pipeline_jobs.read_run), as the signed-in user. Only reads."""
    from . import pipeline_jobs, server as S
    from .deploy import send
    headers = S._headers(None)

    def http(method, url, **kw):
        return send(method, url, headers, write=False, timeout=30, **kw)
    run = pipeline_jobs.read_run(http, req["workspace"], req["pipeline_id"], req["pipeline_name"], req["run_id"], req["started"])
    run["note"] = pipeline_jobs.run_note(run)
    log("pipeline_run", outcome=run["status"])
    return run


# ------------------------------------------------------------------ the review's decisions applied to a plan --------

def apply_review(plan, review: dict):
    """The plan with what the person rejected left out: a rejected relationship, and a rejected key (its table then has
    no key, so nothing can point at it). Returns (plan, left_out) where left_out lists what was taken out and why."""
    from dataclasses import replace
    from . import multi_schema
    from .review import key_id, rel_id
    rejected = {it["id"]: it for it in review.get("items", []) if it.get("review") == "rejected"}
    checks = {it["id"]: (it.get("check") or {}).get("status") for it in review.get("items", [])}
    from .review import HELD_OPEN
    why = lambda i: HELD_OPEN if rejected[i].get("reason") == HELD_OPEN else "rejected in the review"   # noqa: E731  SKIP1
    no_key = {t for t in plan.keys if key_id(t) in rejected}
    left = [{"id": key_id(t), "what": f"key of {t}", "because": why(key_id(t))} for t in sorted(no_key)]
    keep = []
    for r in plan.relationships:
        rid = rel_id(r.source, r.source_cols, r.target)
        if rid in rejected:
            left.append({"id": rid, "what": f"{r.source}.{'+'.join(r.source_cols)} → {r.target}", "because": why(rid)})
        elif not multi_schema.same_part(plan.schema.schema, r.source, r.target) and checks.get(rid) != "passed":
            # MLA: a link across two schemas is only one a person added; it is built once the rows have proved it
            left.append({"id": rid, "what": f"{r.source}.{'+'.join(r.source_cols)} → {r.target}",
                         "because": "a link across two schemas is built only after Check against the rows passed"
                                    + (" (it failed)" if checks.get(rid) == "failed" else "")})
        elif r.target in no_key:
            left.append({"id": rid, "what": f"{r.source}.{'+'.join(r.source_cols)} → {r.target}",
                         "because": f"the key of {r.target} was rejected"})
        else:
            keep.append(r)
    out = replace(plan, keys={t: v for t, v in plan.keys.items() if t not in no_key}, relationships=keep)
    if review.get("cross_links"):                                    # MLD: the links between schemas a person accepted
        from . import cross_links as XL
        live = [m for m in review["cross_links"] if isinstance(m, dict) and m.get("to", {}).get("table") not in no_key]
        out = XL.relationships(out, live)[0]
    return out, left


def _counts(rv: dict) -> dict:
    items = rv["items"]
    by = lambda f: {v: sum(1 for it in items if f(it) == v) for v in sorted({f(it) for it in items})}   # noqa: E731
    return {"keys": sum(1 for it in items if it["type"] == "key"),
            "relationships": sum(1 for it in items if it["type"] == "relationship"),
            "review": by(lambda it: it["review"]), "open_questions": len(rv.get("open_questions", []))}


def check_totals(rv: dict) -> dict:
    """What the check found, per kind: passed, failed, stale and not checked, and each failed item with its counts in
    words the editor shows (orphans for a relationship; duplicates and empty keys for a key). Counts only."""
    out = {"checked_at": None, "checked": 0}
    for kind in ("key", "relationship"):
        t = {"passed": 0, "failed": 0, "stale": 0, "not_checked": 0}
        for it in rv["items"]:
            if it["type"] != kind:
                continue
            c = it.get("check") or {}
            st = c.get("status") if c.get("status") in t else "not_checked"
            t[st] += 1
            if st in ("passed", "failed"):
                out["checked"] += 1
                if c.get("checked_at") and (out["checked_at"] or "") < c["checked_at"]:
                    out["checked_at"] = c["checked_at"]
        out[kind + "s"] = t
    failed = []
    for it in rv["items"]:
        c = it.get("check") or {}
        if c.get("status") != "failed":
            continue
        res = c.get("result") or {}
        f = {"id": it["id"], "type": it["type"], "verdict": c.get("verdict", "")}
        if it["type"] == "key":
            rows, nulls, distinct = (int(res.get(k) or 0) for k in ("rows", "nulls", "distinct"))
            f.update(rows=rows, nulls=nulls, duplicates=max(rows - nulls - distinct, 0))
        else:
            f.update(orphans=int(res.get("orphans") or 0), rows_with_value=int(res.get("rows_with_value") or 0))
        failed.append(f)
    out["failed"] = failed
    return out


def map_of(rv: dict) -> dict | None:
    """The MCP Apps cards' map of the review (n170, mcp_apps_pictures.map_from_review), with each table's key check
    added (key_check: passed, failed, stale, not_checked) so the editor can mark it on the table."""
    from .mcp_apps_pictures import map_from_review
    m = map_from_review({"review": rv})
    if not m:
        return None
    checks = {it["table"]: (it.get("check") or {}).get("status") or "not_checked" for it in rv["items"] if it["type"] == "key"}
    from . import multi_schema
    schema = str((rv.get("source") or {}).get("schema") or "")
    for t in m["tables"]:
        if t["name"] in checks:
            t["key_check"] = checks[t["name"]]
        if multi_schema.is_multi(schema):                          # MLA: the map groups a combined plan's tables by schema
            t["schema"] = multi_schema.part_of(schema, t["name"]) or ""
    if multi_schema.is_multi(schema):
        order = {p.lower(): i for i, p in enumerate(multi_schema.parts(schema))}
        m["tables"].sort(key=lambda t: (order.get(t["schema"].lower(), len(order)), t["name"].lower()))
    return m


def _exact(req: dict, used: str) -> dict:
    """n175: the request with the schema as the metadata spells it ("Shop" typed, "shop" read), and schema_asked kept so
    the answer can say which name was used."""
    if used == req["schema"]:
        return req
    return {**req, "schema": used, "schema_asked": req.get("schema_asked") or req["schema"]}


def _schema_used(req: dict) -> dict | None:
    if not req.get("schema_asked"):
        return None
    return {"asked": req["schema_asked"], "used": req["schema"],
            "note": f"Schema {req['schema_asked']!r} was read as {req['schema']!r}, the name the lakehouse's metadata returns; "
                    f"every query used {req['schema']!r}."}


def _with_schema(out: dict, req: dict) -> dict:
    used = _schema_used(req)
    return {"schema_used": used, **out} if used else out


def _answer(rv: dict, note: str = NOTHING_CHANGED) -> dict:
    from . import review as R
    return {"review": rv, "summary": R.summary(rv), "attention": R.attention(rv), "counts": _counts(rv),
            "map": map_of(rv), "note": note}


# ------------------------------------------------------------------ n222: suggested data products ----------------------
# The founder's live test of 11 November 2026: "I want suggestions on which data products to create". The suggestions are
# domain_draft's own proposal (domains.propose_plan: the same function the MCP tool and /check's domain step call), on the
# plan the review left, weighted by the check's counts when the rows were checked. Deterministic, no AI. Each suggestion
# names its tables, the rule that grouped them, its interface (the links that cross to another suggestion: it provides
# the key, or it consumes another's key) and its evidence (the keys and the links inside it, each with its rule and the
# check's verdict). The weekend's suggestion engine (W2) can extend this function; the editor only draws what it returns.
# W1 (23 November 2026): the editor shows these words; the method's name (Leiden-style communities, domain_draft,
# domains.propose_plan) is in the docs, not on the panel.
SUGGEST_RULE = ("Tables joined by their keys and links, cut where the links are weakest; a table whose key holds its "
                "parent's key stays with that parent.")


def suggest_products(p, validation: dict | None = None) -> dict:
    """The suggested data products of a plan (domains.propose_plan), in the words the editor shows."""
    from . import domains as D
    label = getattr(p, "label", None) or (lambda r: r)
    prop = D.data_products(p)                                       # ED2: one grouping everywhere (domains.data_products)
    names = {d["slug"]: d["name"] for d in prop["domains"]}
    verdicts = {(r["source"], tuple(c.lower() for c in r["columns"]), r["target"]): r.get("verdict", "")
                for r in (validation or {}).get("relationships", [])}
    key_checks = {k["table"]: k.get("verdict", "") for k in (validation or {}).get("keys", [])}
    link = lambda src, cols, tgt: f"{src}.{'+'.join(cols)} → {tgt}"   # noqa: E731
    out = []
    for d in prop["domains"]:
        inside = set(d["tables"])
        evidence = []
        for t in d["tables"]:
            cols, rule = p.keys.get(t, ([], ""))
            if cols:
                v = key_checks.get(t)
                evidence.append(f"key {t}.{'+'.join(cols)} ({label(rule)}; " + (f"the rows: {v}" if v else "not checked against the rows") + ")")
        for r in list(p.relationships) + list(getattr(p, "extended", [])):
            if r.source in inside and r.target in inside and r.source != r.target:
                v = verdicts.get((r.source, tuple(c.lower() for c in r.source_cols), r.target))
                evidence.append(f"link {link(r.source, r.source_cols, r.target)} ({label(r.rule)}; "
                                + (f"the rows: {v}" if v else "not checked against the rows") + ")")
        face = {"provides": [], "consumes": []}
        for i in prop["interfaces"]:
            if d["slug"] not in (i["provider"], i["consumer"]):
                continue
            mine = i["provider"] == d["slug"]
            other = i["consumer"] if mine else i["provider"]
            face["provides" if mine else "consumes"].append(
                {"product": names.get(other, other), "id": other, "link": link(i["source"], i["source_cols"], i["target"]),
                 "rule": label(i["rule"]) if i.get("rule") else ""})
        out.append({"id": d["slug"], "name": d["name"], "tables": list(d["tables"]), "rule": SUGGEST_RULE,
                    "name_reason": d.get("name_reason", ""), "why": dict(d.get("reasons", {})), "interface": face,
                    "evidence": evidence})
    return {"products": out, **({} if out else {"why_none": no_products_reason(p)}),          # GOLD2: why none, said
            "unassigned": [{"table": u["table"], "reason": u["reason"]} for u in prop["unassigned"]],
            "checked": validation is not None, "from": "domain_draft's proposal (domains.propose_plan)",   # W1: for the docs; the editor no longer shows it
            "note": ("Suggestions, not decisions: tick the ones to build. Each becomes a data product over this Krusgraph item's outputs; "
                     "a Fabric domain itself needs a Fabric administrator.")}


def no_products_reason(p) -> str:
    """GOLD2 (a tester's run of 18 December 2026: 10 of 10 keys, no link, no suggestion and nothing said): why the plan
    gives no data product suggestion, from the plan's own counts. A suggestion is a group of at least domains.MIN_TABLES
    tables with a key, linked to each other (domains.propose)."""
    from . import domains as D
    names = [t.name for t in p.schema]
    keyed = {t for t in names if p.keys.get(t, ([], ""))[0]}
    links = [r for r in list(p.relationships) + list(getattr(p, "extended", []))
             if r.source in keyed and r.target in keyed and r.source != r.target]
    counts = f"{len(keyed)} of {len(names)} table(s) have a key, with {len(links)} link(s) between them"
    if not links:
        return (f"No links between these tables were found, so there is no data product suggestion: {counts}. A suggestion is "
                f"at least {D.MIN_TABLES} tables with a key that link to each other; accept or add a link on Decide, or check "
                "against the rows so the rows can propose links.")
    return (f"No data product suggestion: {counts}, but no group of at least {D.MIN_TABLES} linked tables with a key came out "
            "of them (the tables not in a suggestion are listed below).")


def _chosen_products(req: dict, p, cards: list[dict], dry_run: bool) -> list[dict]:
    """The ticked suggestions as data products of this build: the engine's suggestion of the same id on this plan (its
    tables and interface), with the build's items; a ticked one this plan no longer suggests says so."""
    now = {x["id"]: x for x in suggest_products(p)["products"]}
    items = []
    for c in cards:
        if c.get("refusal") or (c.get("answer") or {}).get("error"):
            continue
        items += ([{"output": c["output"], "type": c["type"], "name": c["name"], "would": c.get("would")}] if dry_run
                  else [{**x, "label": c["label"]} for x in c.get("created", [])])
    out = []
    for t in req.get("products") or []:
        s = now.get(t["id"])
        if s is None:
            out.append({"id": t["id"], "name": t["name"], "gone": True,
                        "words": "This plan no longer suggests it (the review or the data changed); untick it or choose another."})
            continue
        out.append({"id": s["id"], "name": s["name"], "tables": s["tables"], "interface": s["interface"], "items": items,
                    "words": f"{len(s['tables'])} table(s); the outputs of this build cover them."})
    return out


# ------------------------------------------------------------------ the three calls ----------------------------------

def run_review(req: dict) -> dict:
    """review_plan's work for the editor. The review file's source names the lakehouse and schema, not ids, so the
    saved review.json stays the same across workspaces (Git, deployment pipelines)."""
    from . import server as S, review as R
    prev = R.read(req["previous"]) if req["previous"] else None
    match_taps = [d for d in req["decisions"] if str(d.get("item", "")).startswith("match:")]   # MLC: cross_match.py
    link_taps = [d for d in req["decisions"] if str(d.get("item", "")).startswith("xlink:")]    # MLD: cross_links.py
    doc_taps = [d for d in req["decisions"] if str(d.get("item", "")).startswith("dlink:")]     # DL1: document_links.py
    req = {**req, "decisions": [d for d in req["decisions"] if d not in match_taps and d not in link_taps and d not in doc_taps]}
    keys, confirmed = req.get("keys"), req.get("confirmed")
    k, c = R.merge_arguments(R.carried_arguments(prev), keys, confirmed) if prev else (keys, confirmed)
    synced = S._sql_sync(req["workspace"], req["source"], None) if req.get("sync_sql_endpoint") else None   # TBL1
    try:
        s, execute = _connect(req)
    except SchemaEmpty:                                             # TBL1: none visible yet; Fabric may list Delta tables
        gap = S._table_gap_of(req["workspace"], req["source"], [], None, bool(synced), quiet=("no_gap",), schema=req.get("schema"))
        if not gap or gap["state"] != "gap":
            raise
        return _review_gap({"error": "No table of this lakehouse is visible through its SQL analytics endpoint yet. "
                                     + " ".join(gap["words"]), "kind": "source_not_ready",
                            "hint": "Choose Sync SQL endpoint, or refresh the endpoint in Fabric, then read again."},
                           req, [], synced)
    req = _exact(req, s.schema)
    try:
        counted = S._within_call(execute)
        p, base = S._hosted_plan(s, k, c, counted), S._hosted_plan(s, None, None, counted)
    finally:
        getattr(execute, "close", lambda: None)()
    rv = R.build(p, base, {"platform": "fabric", "source": req["source_name"], "schema": req["schema"]},
                 decisions=req["decisions"], previous=prev)
    with_matches(rv, (prev or {}).get("matches"), match_taps)
    with_links(rv, (prev or {}).get("cross_links"), link_taps)
    with_document_links(rv, (prev or {}).get("document_links"), doc_taps)
    out = _with_source(_answer(rv), p, execute)
    if rv.get("cross_links"):
        out["cross_links"] = link_view(rv)
    if rv.get("document_links"):
        out["document_links"] = document_link_view(rv)
    out["suggested_products"] = _suggested(p, rv)                  # n222
    if req.get("since_last"):                                       # CS1: what changed since the saved review.json
        out["since_last"] = _since_last(prev, rv, counted=False)
    _review_gap(out, req, [t.name for t in s], synced)              # TBL1
    return _with_schema(_with_csn(out, p), req)


def _suggested(p, rv: dict, validation: dict | None = None) -> dict | None:
    """n222: the suggestions on the plan the review left; None (and a logged cause) if they could not be made."""
    try:
        return suggest_products(apply_review(p, rv)[0], validation)
    except Exception as exc:  # noqa: BLE001 — the review and the check stand without them
        log("suggest_failed", error=type(exc).__name__)
        return None


def _with_source(out: dict, p, execute) -> dict:
    """n201: what kind of item was read (a mirrored database is read-only: what Krusgraph builds with Spark goes to a
    lakehouse), and the SAP pack's keys and links marked "from the SAP pack" with its sources when the tables are SAP's."""
    from . import mirroring as M
    kind = (getattr(execute, "source_item", None) or {}).get("type") or "Lakehouse"
    if M.is_read_only(kind):                                       # a lakehouse's answer is as it was before n201
        out["source_kind"] = kind
        out["read_only"] = {"kind": kind, "words": f"A {M.kind_words(kind)} is read-only: the review and the check read its SQL "
                                                  "analytics endpoint, and the silver tables, gold views and the pipeline's check "
                                                  "are written to a lakehouse you choose (Target lakehouse)."}
        if kind == "MirroredDatabase":
            out["read_only"]["mirroring"] = M.MIRRORING_NOTE
    sap = M.sap_offer(p)
    if sap:
        out["sap"] = sap
    from . import landing
    landed = landing.for_plan(p, kind)                             # AM1 (I-41): what landed the tables; DV1: applied only for Link to Fabric
    if landed:
        out["landing"] = landed
    return out


def check_progress(clock=time.monotonic, every: float = 1.0):
    """n223: the check's progress for the editor ("3 of 7 keys and links counted"), written to the running operation at
    most once a second and always at the end; outside an operation (the MCP tools, a synchronous request) it does
    nothing (operations.progress)."""
    from . import operations
    last = [None]

    def step(done: int, total: int) -> None:
        now = clock()
        if done < total and last[0] is not None and now - last[0] < every:
            return
        last[0] = now
        operations.progress("running", done=done, total=total, unit="keys and links counted")
    return step


# ------------------------------------------------------------------ MLC: the same customer across several systems --
# On a plan of several schemas, Check also counts the cross_match.py candidates between the schemas' customer masters
# on the same connection (counts only), and the review file keeps them as `matches`, beside `items`, so the key and link
# counts stay as they were. A tap on a match (`match:...`) is applied by cross_match.decide, which refuses Accept below
# 95 % and for review items: the API enforces it, not only the editor. The shared Customer (`shared`) exists only once a
# match is accepted; the build's dry run draws the conformed gold from the accepted matches only (cross_match.dry_run).

def _checked(checks: dict | None) -> int:
    return len((checks or {}).get("keys", [])) + len((checks or {}).get("relationships", []))


def count_matches(p, execute, budget: int) -> dict | None:
    """cross_match.count on a plan of several schemas with two or more customer masters, within what is left of
    max_items (at most cross_match.MAX_COUNTED statements); None otherwise."""
    from . import cross_match as X, multi_schema
    from .dialects import of
    if not multi_schema.is_multi(p.schema.schema):
        return None
    if len(X.sides(p.schema)) < 2:
        return _concept_matches(None, p, execute, budget)                 # XL1: products and suppliers, switch on
    r = X.count(p.schema, execute, of(execute), limit=max(0, min(X.MAX_COUNTED, budget)))
    return _concept_matches({"cards": [X.card(c) for c in r["candidates"]], "summary": X.summary(r), "queries": r["queries"]},
                            p, execute, budget - r["queries"])


def _concept_matches(out: dict | None, p, execute, budget: int) -> dict | None:
    """XL1: with KRUSGRAPH_CONCEPT_MASTERS on, the product and supplier candidates counted after the customer's, within
    what is left of the budget, as cards beside the customer's (each with its `concept`); off, `out` as it is."""
    from . import concept_masters as CM
    from .dialects import of
    if not CM.on():
        return out
    res = CM.count(p.schema, execute, of(execute), budget)
    if not res:
        return out
    base = dict(out) if out else {"cards": [], "summary": None, "queries": 0}
    return {**base, "cards": base["cards"] + CM.cards(res), "queries": base["queries"] + sum(r["queries"] for r in res.values()),
            "concepts": CM.summaries(res)}


def with_matches(rv: dict, previous: list | None, taps: list[dict], fresh: dict | None = None) -> dict:
    """The review file's `matches` (and `shared`): fresh counts merged with the earlier decisions, or the previous
    file's matches carried; then the person's taps. A tap with no counted match says Check comes first."""
    from . import cross_match as X
    old = [m for m in previous or [] if isinstance(m, dict) and m.get("id")]
    items = X.merge(fresh["cards"] if fresh else old, old)          # a carried Accept stands only where the offer holds
    if taps and not items:
        raise BadRequest("there are no counted matches to decide on yet: run Check against the rows first")
    try:
        items = X.decide(items, taps) if taps else items
    except X.MatchDecisionError as e:
        raise BadRequest(str(e)) from None
    if items:
        from .multi_schema import parts
        rv["matches"] = items
        shared = X.shared_entity(items, parts((rv.get("source") or {}).get("schema") or ""))   # MLC2: in the schema order
        if shared:
            rv["shared"] = shared
        from . import concept_masters as CM
        if CM.on():                                                     # XL1: the shared Product and Supplier
            concepts = CM.shared(items, parts((rv.get("source") or {}).get("schema") or ""))
            if concepts:
                rv["shared_concepts"] = concepts
    return rv


def match_view(rv: dict, summary: dict | None = None) -> dict:
    """What the editor shows on Check and Decide: the one line, each match's card and decision, and the shared entity."""
    from . import cross_match as X
    items = rv.get("matches") or []
    return {"summary": summary, "wording": X.WORDING, "items": items, "shared": rv.get("shared"),
            "accept": [m["id"] for m in items if m.get("offer") == "accept"],
            **({"shared_concepts": rv["shared_concepts"]} if rv.get("shared_concepts") else {})}


ROW_KEYS_NOTE = ("The check counted rows; it returns counts, never a value, except the key of a row that a register you loaded "
                 "marks. Those keys are in this answer only, not in the review file.")


def _with_row_keys(view: dict, cards: list[dict]) -> bool:
    """REPAMT1: Check's answer names the rows a register marks (reference.py), after the evidence of their match; the review
    file (rv) keeps the counts alone. True when a row was named."""
    named = {c["id"]: c["row_keys"] for c in cards if c.get("row_keys")}
    if named:
        view["items"] = [{**m, "evidence": [*m.get("evidence", []), *named[m["id"]]]} if m["id"] in named else m for m in view["items"]]
    return bool(named)


def _snapshot_schema(rv: dict):
    """The review file's snapshot as a Schema (names and types; no connection): enough for cross_match's gold SQL."""
    from .refused_names import leave_out
    from .schema import Column, Schema, Table
    snap = rv.get("snapshot") or {}
    s = Schema(schema=str((rv.get("source") or {}).get("schema") or ""))
    for name, t in (snap.get("tables") or {}).items():
        cols = t.get("columns") or {}
        s.tables[name] = Table(name, [Column(c, ty) for c, ty in cols.items()], schema=s.schema)
    return leave_out(s)                                           # HARDEN1


GOLD_STEPS = ("gold_views", "pipeline")


def shared_dry_run(rv: dict, chosen: dict | None = None, gold: str = "gold", combined: dict | None = None) -> dict | None:
    """MLC: the build's word on the shared customer, from the review file's accepted matches only; None for a review
    without matches. MLC2: what Create builds of it with the outputs chosen: the gold notebook (gold views or the
    pipeline) builds the shared gold; the model and the ontology read it. Without a gold step it is not built. M3KEY1:
    `combined` (what server.shared_customer_spec put in SHARED_CUSTOMER) gives the re-keyed order tables' SQL the
    combined key columns the gold notebook adds; None: as before."""
    from . import cross_match as X
    if not rv.get("matches"):
        return None
    out = X.dry_run(rv["matches"], _snapshot_schema(rv), gold, combined=combined)
    if out.get("shared"):
        kinds = set(chosen or {})
        if kinds & set(GOLD_STEPS):
            made = ["the gold notebook builds the tables above after the gold views, then checks them (a count above 0 fails the run)"]
            if "semantic_model" in kinds:
                made.append("the semantic model relates each re-keyed order table to dim_customer")
            if "ontology" in kinds:
                made.append("the ontology binds Customer to dim_customer and each order table to its re-keyed table")
            out["create"] = "Create builds the shared customer: " + "; ".join(made) + "."
            out["builds_shared"] = True
        else:
            out["create"] = ("Create builds each system apart: the shared customer is built by the gold notebook, so tick "
                             "Gold views or the Pipeline to build it.")
            out["builds_shared"] = False
    from . import concept_masters as CM
    if CM.on():                                                         # XL1: the shared product and supplier
        cd = CM.dry_runs(rv["matches"], _snapshot_schema(rv), gold)
        if cd:
            out["concepts"] = cd
    return out


def products_dry_run(rv: dict, chosen: dict | None = None, gold: str = "gold") -> dict | None:
    """XDP1: the build's word on the two data products across systems (cross_products.dry_run), from the review's
    accepted links only; None with KRUSGRAPH_CROSS_PRODUCTS off or a review without matches."""
    from . import cross_products as P
    if not P.on() or not rv.get("matches"):
        return None
    out = P.dry_run(rv["matches"], rv.get("document_links"), _snapshot_schema(rv), gold)
    if out and out.get("built"):
        out["create"] = ("Create builds them with the gold notebook, after the shared customer and the bridges; its checks fail "
                         "the run." if set(chosen or {}) & set(GOLD_STEPS) else
                         "Create builds each system apart: the data products are built by the gold notebook, so tick Gold views "
                         "or the Pipeline to build them.")
    return out


def shared_customer_of(rv: dict, chosen: dict | None, req: dict) -> dict | None:
    """MLC2: what server.SHARED_CUSTOMER carries for this build: the review's accepted matches and the gold schema, when
    the build has a gold step; None otherwise (each system is built apart, exactly as before)."""
    from . import concept_masters as CM, cross_match as X
    acc = X.accepted(rv.get("matches"))
    more = [m for c in CM.CONCEPTS for m in X.accepted(rv.get("matches"), c)] if CM.on() else []   # XL1
    if not (acc or more) or not (set(chosen or {}) & set(GOLD_STEPS)):
        return None
    return {"matches": acc, "gold_schema": req.get("gold_schema") or "gold", **({"concept_matches": more} if more else {})}


# ------------------------------------------------------------------ MLD: links between the schemas of one plan ------
# On a plan of several schemas, Check also counts the cross_links.py candidates (X2 by name and key, X3 once counted, and
# since round MLE X4 by a weaker name, counted the same way with at most cross_links.MAX_WEAK statements of its own:
# the inclusion of the values in the target key and whether that key is unique), one statement each on the same
# connection, within what is left of max_items (at most cross_links.MAX_COUNTED). The review file keeps them as
# `cross_links`, beside `items` and `matches`. A tap (`xlink:...`) is applied by cross_links.decide, which refuses Accept
# for a link that does not hold; apply_review adds the accepted ones to the plan every build reads, as rule X3 (or X4).

def count_links(p, execute, budget: int) -> dict | None:
    """cross_links.count on a plan of several schemas with at least one candidate; None otherwise."""
    from . import cross_links as XL, multi_schema
    from .dialects import of
    if not multi_schema.is_multi(p.schema.schema):
        return None
    r = XL.count(p, execute, of(execute), limit=max(0, min(XL.MAX_COUNTED, budget)), budget=max(0, budget))
    if not r["candidates"] and not r["not_same_type"]:
        return None
    return {"cards": [XL.card(c) for c in r["candidates"]], "not_same_type": [XL.card(c) for c in r["not_same_type"]],
            "summary": XL.summary(r), "queries": r["queries"]}


def with_links(rv: dict, previous: list | None, taps: list[dict], fresh: dict | None = None) -> dict:
    """The review file's `cross_links`: fresh counts merged with the earlier decisions, or the previous file's carried;
    then the person's taps. A tap with no counted link says Check comes first."""
    from . import cross_links as XL
    old = [m for m in previous or [] if isinstance(m, dict) and m.get("id")]
    items = XL.merge(fresh["cards"] if fresh else old, old)
    if taps and not items:
        raise BadRequest("there are no counted links between schemas to decide on yet: run Check against the rows first")
    try:
        items = XL.decide(items, taps) if taps else items
    except XL.LinkDecisionError as e:
        raise BadRequest(str(e)) from None
    if items:
        rv["cross_links"] = items
    return rv


def link_view(rv: dict, summary: dict | None = None) -> dict:
    """What the editor shows on Check and Decide: the one line, each link's card and decision, and what is accepted."""
    from . import cross_links as XL
    items = rv.get("cross_links") or []
    return {"summary": summary, "wording": XL.WORDING, "items": items,
            "accept": [m["id"] for m in items if m.get("offer") == "accept"],
            "accepted": [m["id"] for m in XL.accepted(items)]}


def links_dry_run(rv: dict) -> dict | None:
    """MLD: the build's word on the links between schemas, from the review file's accepted links only; None without."""
    from . import cross_links as XL, multi_schema
    if not rv.get("cross_links"):
        return None
    acc = XL.accepted(rv["cross_links"])
    names = [f"{multi_schema.flat(m['from']['table'])}.{m['from']['column']} -> {multi_schema.flat(m['to']['table'])}" for m in acc]
    if not acc:
        return {"built": [], "line": "No link between schemas is accepted: none is built."}
    rules = " or ".join(sorted({m["rule"] for m in acc}))             # MLE: X4 for a weaker name, X3 otherwise
    return {"built": [m["id"] for m in acc], "links": names,
            "line": (f"{len(acc)} accepted {'link' if len(acc) == 1 else 'links'} between schemas built as rule {rules}: the "
                     "semantic model's and the ontology's relationships, the views' and gold's joins, GraphQL.")}


# ------------------------------------------------------------------ DL1: links between the systems' documents ------
# On a plan of several schemas, Check also counts the document_links.py candidates (D0 declared, D1 a reference field),
# one statement each on the same connection, within what is left of max_items (at most document_links.MAX_COUNTED). The
# review file keeps them as `document_links`, beside `matches` and `cross_links`. A tap (`dlink:...`) is applied by
# document_links.decide, which refuses Accept for a link that does not hold. An accepted link is never a relationship
# of the plan: Create builds it as a bridge table in gold (server.DOCUMENT_LINKS, gold.link_cells), nothing else.

def count_document_links(p, execute, budget: int) -> dict | None:
    """document_links.count on a plan of several schemas with at least one candidate; None otherwise."""
    from . import cross_match as X, document_links as DL, multi_schema
    from .dialects import of
    if not multi_schema.is_multi(p.schema.schema):
        return None
    r = DL.count(X.dotted(p.schema), execute, of(execute), limit=max(0, min(DL.MAX_COUNTED, budget)))
    if not r["candidates"]:
        return None
    return {"cards": [DL.card(c) for c in r["candidates"]], "summary": DL.summary(r), "queries": r["queries"]}


def with_document_links(rv: dict, previous: list | None, taps: list[dict], fresh: dict | None = None) -> dict:
    """The review file's `document_links`: fresh counts merged with the earlier decisions, or the previous file's
    carried; then the person's taps. A tap with no counted link says Check comes first."""
    from . import document_links as DL
    old = [m for m in previous or [] if isinstance(m, dict) and m.get("id")]
    items = DL.merge(fresh["cards"] if fresh else old, old)
    if taps and not items:
        raise BadRequest("there are no counted document links to decide on yet: run Check against the rows first")
    try:
        items = DL.decide(items, taps) if taps else items
    except DL.DocumentLinkDecisionError as e:
        raise BadRequest(str(e)) from None
    if items:
        rv["document_links"] = items
    return rv


def document_link_view(rv: dict, summary: dict | None = None) -> dict:
    """What the editor shows on Check and Decide: the one line, each link's card and decision, and what is accepted."""
    from . import document_links as DL
    items = rv.get("document_links") or []
    return {"summary": summary, "wording": DL.WORDING, "items": items,
            "accept": [m["id"] for m in items if m.get("offer") == "accept"],
            "accepted": [m["id"] for m in DL.accepted(items)]}


def document_links_dry_run(rv: dict, gold: str = "gold") -> dict | None:
    """DL1: the build's word on the document links, from the review file's accepted links only; None without any."""
    from . import document_links as DL
    return DL.dry_run(rv.get("document_links"), gold)


def document_links_of(rv: dict, req: dict) -> dict | None:
    """DL1: what server.DOCUMENT_LINKS carries for this build: the review's accepted document links and the gold schema,
    when one is accepted; None otherwise (Create builds no bridge)."""
    from . import document_links as DL
    acc = DL.accepted(rv.get("document_links"))
    if not acc:
        return None
    return {"links": acc, "gold_schema": req.get("gold_schema") or "gold"}


def run_check(req: dict) -> dict:
    """validate_plan's counting queries on the reviewed plan (review_plan with validate=true): the review file comes back
    with each item's check status, the decisions unchanged. Read-only; nothing in Fabric changes."""
    from datetime import datetime, timezone
    from . import server as S, review as R, evidence as E
    prev = R.read(req["review"])
    carried = R.carried_arguments(prev)
    k, c = carried["keys"] or None, carried["confirmed"] or None
    s, execute = _connect(req)
    req = _exact(req, s.schema)
    try:
        # PERF1: the check's counting goes through the call's memory too, so a key the plan counted (F2) is not counted
        # again by validate in the same call; with KRUSGRAPH_PERF1 on, its statements are sent ahead (perf1.prefetched_validate)
        execute = counted = S._within_call(execute)
        p, base = S._hosted_plan(s, k, c, counted), S._hosted_plan(s, None, None, counted)
        E = _Prefetching(E, execute)
        checks = E.validate(p, execute, max_items=req["max_items"], on_step=check_progress())
        counted_matches = count_matches(p, execute, req["max_items"] - _checked(checks))
        counted_links = count_links(p, execute, req["max_items"] - _checked(checks) - ((counted_matches or {}).get("queries") or 0))
        counted_docs = count_document_links(p, execute, req["max_items"] - _checked(checks) - ((counted_matches or {}).get("queries") or 0)
                                            - ((counted_links or {}).get("queries") or 0))   # DL1
        flow = count_flow(p, execute)                               # SR6a: F3, F4 and F7, within their own budget
    finally:
        getattr(execute, "close", lambda: None)()
    if flow is not None and checks is not None and not isinstance(flow.get("not_counted"), str):
        checks["sap_flow"] = flow                                   # SR6a: review.build turns F3, F4 and F7 into findings
    rv = R.build(p, base, {"platform": "fabric", "source": req["source_name"], "schema": req["schema"]}, previous=prev,
                 checks=checks, checked_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"))
    if counted_matches is not None:
        with_matches(rv, prev.get("matches"), [], fresh=counted_matches)
    if counted_links is not None:
        with_links(rv, prev.get("cross_links"), [], fresh=counted_links)
    if counted_docs is not None:
        with_document_links(rv, prev.get("document_links"), [], fresh=counted_docs)
    out = _with_source(_answer(rv, NOTHING_CHANGED + " The check counted rows; it returns counts, never a value."), p, execute)
    if counted_matches is not None:
        out["matches"] = match_view(rv, counted_matches["summary"])
        if _with_row_keys(out["matches"], counted_matches["cards"]):
            out["note"] = NOTHING_CHANGED + " " + ROW_KEYS_NOTE
    if counted_links is not None:
        out["cross_links"] = link_view(rv, counted_links["summary"])
    if counted_docs is not None:
        out["document_links"] = document_link_view(rv, counted_docs["summary"])
    out["check"] = check_totals(rv)
    if flow is not None:                                            # SR6a: whether the process flow was counted
        cut = isinstance(flow.get("not_counted"), str)
        out["sap_flow"] = {"counted": not cut, "queries": flow.get("queries", 0),
                           **({"not_counted": flow["not_counted"]} if cut else {})}
    out["questions"] = rv.get("open_questions", [])
    out["suggested_products"] = _suggested(p, rv, checks)        # n222: weighted by what the rows hold
    if req.get("since_last"):                                       # CS1: the checks counted just now, next to the file's
        out["since_last"] = _since_last(prev, rv, counted=True)
    return _with_schema(_with_csn(out, p), req)


# ------------------------------------------------------------------ SR6a: the SAP process flow on Check -------------
# review_plan's hosted check counts the SAP process flow (sap_flow.check) beside validate_plan, so its findings F3, F4 and
# F7 reach the review file; the workload's Check does the same. The flow has its own budget of statements, as the
# dictionary's (ddic.MAX_COUNTS) and the texts' (sap_terms.MAX_COUNTS) counts have theirs: max_items is the keys and
# links validate_plan counts, and an SAP plan fills it. When the budget runs out within the flow, the flow is said to be
# not counted and review.build keeps the last count of its findings with a "carried" note, so a cut count never drops a
# finding or its decision. A plan without VBAP and VBFA is checked exactly as before.
FLOW_MAX_QUERIES = 20
FLOW_NOT_COUNTED = (f"not counted: the SAP process flow needs more than {FLOW_MAX_QUERIES} statements here; its findings "
                    "are the last ones counted")


class _Prefetching:
    """PERF1: evidence with its validate sent through perf1.prefetched_validate (the same validate without the switch)."""

    def __init__(self, evidence, execute):
        self._evidence, self._execute = evidence, execute

    def __getattr__(self, name):
        return getattr(self._evidence, name)

    def validate(self, plan, execute, **kw):
        from . import perf1, server as S
        item = getattr(self._execute, "source_item", None)
        opener = (lambda: S._execute_factory(item, S.auth.sql(None))) if isinstance(item, dict) and item.get("sql_host") else None
        return perf1.prefetched_validate(self._evidence.validate, plan, execute, opener=opener, **kw)


class FlowBudgetSpent(RuntimeError):
    """The SAP process flow's budget of statements ran out."""


def count_flow(p, execute, budget: int = FLOW_MAX_QUERIES) -> dict | None:
    """sap_flow.check on a plan with VBAP and VBFA, within `budget` statements; None for any other plan. The report
    carries `queries`, the statements it ran, and `not_counted` = FLOW_NOT_COUNTED (a string) when the budget ran out."""
    from . import sap_flow
    if not sap_flow.applies(p):
        return None
    used = [0]

    def run(sql, *a, **k):
        if used[0] >= budget:
            raise FlowBudgetSpent("budget")
        used[0] += 1
        return execute(sql, *a, **k)
    if hasattr(execute, "dialect"):
        run.dialect = execute.dialect
    report = sap_flow.check(p, run) if budget > 0 else {"not_counted": [{"why": "FlowBudgetSpent"}]}
    spent = any("FlowBudgetSpent" in str(x.get("why", "")) for x in report.get("not_counted") or [])
    if spent:
        return {"not_counted": FLOW_NOT_COUNTED, "queries": used[0]}
    report["queries"] = used[0]
    return report


def _since_last(prev: dict | None, rv: dict, counted: bool) -> dict:
    """CS1: since_last.compare of the item's saved review.json with today's review (names and counts, no row value)."""
    from . import since_last as L
    if not prev:
        return L.no_saved_plan("This Krusgraph item has no saved review yet, so there is nothing to compare with.")
    return L.compare(prev, rv, origin="item", saved_at=L.saved_at(prev), counted=counted)



# ------------------------------------------------------------------ CA1: Publish to OneLake catalog ------------------
# POST /workload/v1/catalog: the reviewed plan's data products as catalog entries (catalog_publish), as the signed-in
# user. A dry run by default: the answer is the cards, the diff, the confirm and the handover files. With dry_run=false
# and the dry run's confirm it writes descriptions and existing tags, and only in a workspace the operator lists in
# KRUSGRAPH_CATALOG_WRITE_WORKSPACES. No new permission: Update Item and Apply Tags are covered by Item.ReadWrite.All.

def catalog_request(body) -> dict:
    if not isinstance(body, dict):
        raise BadRequest("the body must be a JSON object")
    req = _source(body)
    if not isinstance(body.get("review"), dict):
        raise BadRequest("'review' (the item's review.json) is required: the catalog publishes what the review holds")
    o = body.get("outputs") or {}
    created = o.get("created") if isinstance(o, dict) else None
    created = created or []
    if not isinstance(created, list) or len(created) > 500 or not all(isinstance(c, dict) for c in created):
        raise BadRequest("'outputs' is the item's outputs.json; outputs.created a list of items")
    ids = sorted({c["id"].lower() for c in created if isinstance(c.get("id"), str) and _GUID.match(c["id"])})
    owner = body.get("owner")
    if owner is not None and (not isinstance(owner, str) or len(owner) > 120):
        raise BadRequest("'owner' is a name or e-mail of at most 120 characters")
    include = body.get("include") or []                # WB10: items Krusgraph did not build that the person ticked
    if not isinstance(include, list) or len(include) > 100 or not all(isinstance(i, str) and _GUID.match(i) for i in include):
        raise BadRequest("'include' is a list of item ids (GUIDs) to write to although Krusgraph did not build them")
    dry = body.get("dry_run", True)
    if not isinstance(dry, bool):
        raise BadRequest("'dry_run' must be true or false")
    confirm = body.get("confirm")
    if confirm is not None and (not isinstance(confirm, str) or len(confirm) > 40):
        raise BadRequest("'confirm' is the dry run's confirm value")
    item = body.get("item_id")                         # W3: the Krusgraph item, whose own description is written too
    if item is not None and (not isinstance(item, str) or not _GUID.match(item)):
        raise BadRequest("'item_id' is the Krusgraph item's id (a GUID)")
    about = _about_request(body.get("about"))         # DPO1: only when the person typed a purpose, contact or refresh
    return {**req, "review": body["review"], "created_ids": ids, "owner": (owner or "").strip() or None, "item_id": (item or "").lower() or None,
            "dry_run": dry, "confirm": confirm, "include": sorted({i.lower() for i in include}),
            "target": target_request(body.get("target")), **({"about": about} if about else {})}   # ED3: the workspace the data product was built in


def _about_request(v) -> dict | None:
    """DPO1: outputs.json's `about` (product_about.clean), or None when absent or empty: then the request is as before."""
    from . import product_about as PA
    try:
        return PA.clean(v)
    except PA.AboutError as e:
        raise BadRequest(str(e)) from None


def run_catalog(req: dict) -> dict:
    """CA1: product cards, the diff and the handover files; with dry_run=false the writes, after the guard."""
    from datetime import datetime, timezone
    from . import server as S, review as R, evidence as E, catalog_publish as cp, domains as D, product_life as life
    from .catalog_publish import fabric_io as io, owner as co, recorded as rc, writes as cw
    prev = R.read(req["review"])
    carried = R.carried_arguments(prev)
    s, execute = S._connected(req["workspace"], req["source"], req["schema"], None)
    req = _exact(req, s.schema)
    try:
        p, left_out = apply_review(S._hosted_plan(s, carried["keys"] or None, carried["confirmed"] or None,
                                                  S._within_call(execute)), prev)
        validation = E.validate(p, execute)
    finally:
        getattr(execute, "close", lambda: None)()
    # WB10: the counts and the time of the check recorded in this item (the Thinker line's), not a second count
    now = datetime.now(timezone.utc).replace(second=0, microsecond=0).isoformat().replace("+00:00", "Z")
    validation, checked_at = rc.with_recorded(validation, prev, now)
    headers = S._headers(None)
    get = io.reader(headers)
    # ED3 (the founder: the preview proposed a description for the source shop_lh, in its own workspace, and missed what
    # this data product built): the workspace the outputs were built in (the item's, n221), the source in its own
    source_ws = str(S._workspace_id(req["workspace"], headers)).lower()
    ws = str((req.get("target") or {}).get("workspace") or source_ws).lower()
    listed = io.items(get, ws)
    if req["owner"]:                                   # WB10: a person or group in the workspace, never an item's name
        refused = co.check(req["owner"], life.people(get, ws), listed, req.get("by"))
        if refused:
            return {"error": refused, "kind": "bad_owner",
                    "hint": "Nothing was prepared or written. Pick a person or group from the list, or choose Me."}
    src = S._resolve_source(source_ws, req["source"], headers)
    if ws != source_ws:                                # the source, offered unticked, with its own workspace
        try:
            listed = listed + [{**it, "workspace": source_ws} for it in io.items(get, source_ws) if it.get("id") == src.get("id")]
        except PermissionError:
            pass
    # W3: the Krusgraph item itself (Org.Krusgraph.Model or Krusgraph.Modeler.Model), found in the listing by its id
    model = next((it for it in listed if req.get("item_id") and str(it.get("id", "")).lower() == req["item_id"]
                  and life.MODEL_TYPES.match(str(it.get("type") or ""))), None)
    chosen = [it for it in io.pick(listed, src.get("id"), set(req["created_ids"]), req["schema"]) if it is not model]
    tenant, readable = io.tenant_tags(get)
    on_items = list({t.get("id"): t for it in listed for t in it.get("tags") or [] if t.get("id")}.values())
    owners = {d["slug"]: req["owner"] for d in D.data_products(p)["domains"]} if req["owner"] else None   # ED3: one grouping
    out = cp.prepare(p, req["schema"], ws, chosen, source=req["source_name"], validation=validation,
                     checked_on=checked_at, owners=owners, created_ids=set(req["created_ids"]),
                     tenant_tags=tenant, tags_readable=readable, workspace_tags=on_items, include=set(req["include"]),
                     source_id=src.get("id"), model_item=model, **({"about": req["about"]} if req.get("about") else {}))
    out["writable"] = ws in cw.allowed_workspaces()
    out["workspace"] = ws                              # W3: where "Open in OneLake catalog" goes (the workspace's list)
    out["left_out"] = left_out
    if req["dry_run"]:
        log("catalog", dry_run=True, products=len(out["products"]), writes=len(out["writes"]))
        return _with_schema({**out, "note": NOTHING_CHANGED}, req)
    try:
        done = cp.apply(out, ws, req["confirm"], io.sender(headers))
    except cw.NotAllowed as e:
        return {"error": str(e), "kind": "not_allowed", "hint": "Nothing was written. The diff and the handover files are yours."}
    log("catalog", dry_run=False, written=sum(1 for r in done["results"] if r["ok"]), failed=sum(1 for r in done["results"] if not r["ok"]))
    return _with_schema({**out, **done, "note": "Written as you; undo lists the calls that put back what was there."}, req)

# ------------------------------------------------------------------ WB10: the Data Science starter, created ---------
# POST /workload/v1/starter: the next step's feature-table notebook (nextSteps.ts featureCells), created as a Notebook
# item in the item's workspace as the signed-in user, attached to the source lakehouse. The founder, live test of 18 Nov 2026
# (#64): one click, like the other cards. A dry run first (what would be created, nothing written); Create needs the dry
# run's confirm. Krusgraph never runs the notebook and trains no model. An item of the same name is never overwritten.

STARTER_MAX_CELLS = 12
STARTER_MAX_CHARS = 60_000
# AA1: the three stages of Advanced analytics (advanced_stages.py): the output recorded on the created item, and the
# item's description in Fabric. The cells come from the editor, filled from advanced_stages' templates.
STARTER_STAGES = {"features": ("ds_features", "Krusgraph starter: a feature table from the keys and links proven on {lh}"),
                  "model": ("ds_model", "Krusgraph Advanced analytics, stage 2: a model on the feature table from {lh}"),
                  "predictions": ("ds_predictions", "Krusgraph Advanced analytics, stage 3: predictions in gold from {lh}")}


def starter_request(body) -> dict:
    if not isinstance(body, dict):
        raise BadRequest("the body must be a JSON object")
    req = _source(body)
    name = _item_name(body.get("name"), "The notebook's name")
    cells = body.get("cells")
    if (not isinstance(cells, list) or not 1 <= len(cells) <= STARTER_MAX_CELLS or not all(isinstance(c, str) for c in cells)
            or sum(len(c) for c in cells) > STARTER_MAX_CHARS):
        raise BadRequest(f"'cells' is the starter's code cells: 1 to {STARTER_MAX_CELLS} texts, {STARTER_MAX_CHARS} characters in all")
    dry = body.get("dry_run", True)
    if not isinstance(dry, bool):
        raise BadRequest("'dry_run' must be true or false")
    confirm = body.get("confirm")
    if confirm is not None and (not isinstance(confirm, str) or len(confirm) > 40):
        raise BadRequest("'confirm' is the dry run's confirm value")
    # AA1: the stage of Advanced analytics this notebook is; the editor sends it as the output (ds_model, ds_predictions)
    stage = body.get("stage") or {"ds_model": "model", "ds_predictions": "predictions"}.get(body.get("output"), "features")
    if stage not in STARTER_STAGES:
        raise BadRequest(f"'stage' is one of {', '.join(STARTER_STAGES)}")
    output = body.get("output") or STARTER_STAGES[stage][0]
    if not isinstance(output, str) or not re.match(r"^(ds_features|ds_model|ds_predictions|analysis_[A-Za-z0-9]{1,8})$", output):
        raise BadRequest("'output' is ds_features (the feature table), ds_model or ds_predictions (AA1's stages) or "
                         "analysis_<id> (an analysis of Advanced analytics)")
    return {**req, "name": name, "cells": cells, "dry_run": dry, "confirm": confirm, "output": output, "stage": stage,
            "target": target_request(body.get("target"))}   # ED3: the item's workspace and its lakehouse, as Create


def starter_confirm(workspace: str, name: str, cells: list[str]) -> str:
    text = json.dumps([workspace.lower(), name, cells], ensure_ascii=False)
    return "starter-" + hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


STARTER_NOT_RUN = "Krusgraph runs it only when you choose Run now."


def starter_lakehouse(req: dict, place: dict, items: list[dict], src: dict) -> dict | None:
    """ED3 (the founder, 21 November 2026: "vart är advanced analytics-spåret?"): a starter goes where the other outputs go,
    the item's workspace by default (build_place), attached to the lakehouse of this data product's silver and gold: the
    one chosen (target.lakehouse, an id or a name), else the one Create made or reuses (target.create_lakehouse, or the
    name ED2 moved it to), else the workspace's first lakehouse. In the source's own workspace with none of these, the
    source lakehouse, as before. None: nothing to attach to yet (Create silver and gold first)."""
    tgt = req.get("target") or {}
    lakes = [it for it in items if it.get("type") == "Lakehouse"]
    want = (tgt.get("lakehouse") or "").lower()
    if want:
        hit = next((it for it in lakes if str(it.get("id", "")).lower() == want or str(it.get("displayName", "")).lower() == want), None)
        if hit:
            return {"id": hit["id"], "name": hit["displayName"]}
    if tgt.get("create_lakehouse"):
        plan = free_lakehouse_name(tgt["create_lakehouse"], items)
        if plan["action"] == "use":
            hit = next(it for it in lakes if str(it.get("displayName", "")).lower() == plan["name"].lower())
            return {"id": hit["id"], "name": hit["displayName"]}
    if not place.get("cross") and src.get("id"):
        return {"id": src["id"], "name": src.get("displayName") or req["source_name"]}
    if lakes:
        return {"id": lakes[0]["id"], "name": lakes[0]["displayName"]}
    return None


def run_starter(req: dict) -> dict:
    from . import server as S, notebook as _notebook
    from .deploy import create_item_with_definition, find_item
    headers = S._headers(None)
    place = build_place(req, headers)                              # ED3: the item's workspace, like every other output
    ws = place["workspace_id"]
    src = S._resolve_source(S._workspace_id(req["workspace"], headers), req["source"], headers)
    lake = starter_lakehouse(req, place, S._list_items(ws, headers) if place["cross"] else [], src)
    if lake is None:
        return {"error": "There is no lakehouse in this item's workspace for the notebook to write to yet.", "kind": "bad_input",
                "hint": "Create the silver notebook and gold views first: the starter is attached to their lakehouse. Nothing was created."}
    lh_id, lh_name = lake["id"], lake["name"]
    where = place.get("name") or "this item's workspace"
    exists = find_item(ws, req["name"], headers, "Notebook")
    confirm = starter_confirm(ws, req["name"], req["cells"])
    reads = f"; it reads {req['source_name']} through OneLake" if place["cross"] else ""
    out = {"name": req["name"], "type": "Notebook", "workspace": ws, "workspace_name": place.get("name"), "lakehouse": lh_name,
           "lakehouse_id": lh_id,
           "cells": len(req["cells"]), "would": "exists" if exists else "create", "runs": False, "confirm": None if exists else confirm,
           "words": (f"A notebook named {req['name']} is already in {where}: Krusgraph does not overwrite it. "
                     "Choose another name, or open that one." if exists else
                     f"Would create the notebook {req['name']} in {where}, attached to {lh_name}{reads}, with "
                     f"{len(req['cells'])} cells. {STARTER_NOT_RUN}")}
    if req["dry_run"] or exists:
        log("starter", dry_run=req["dry_run"], exists=bool(exists))
        return {**out, "note": NOTHING_CHANGED}
    if req["confirm"] != confirm:
        return {"error": "Send back the confirm value of the dry run, so what is created is what you saw.", "kind": "not_allowed",
                "hint": "Nothing was created. Run the dry run again."}
    source = _notebook.fabric_source([("code", c) for c in req["cells"]], _notebook.notebook_metadata(ws, lh_id, lh_name))
    got = create_item_with_definition("notebooks", "Notebook",
                                      _notebook.envelope(req["name"], source, (STARTER_STAGES[req.get("stage", "features")][1].format(lh=req["source_name"])
                                                                if req.get("output", "ds_features") in ("ds_features", "ds_model", "ds_predictions") else
                                                                f"Krusgraph analysis notebook {req['name']}, by rules on the keys and links proven on {req['source_name']}")),
                                      ws, token_provider=lambda: S.auth.fabric(None), update_existing=False)
    log("starter", dry_run=False, status=got.get("status"))
    if got.get("status") == "Timeout":
        return {"error": f"Fabric had not finished creating {req['name']} when Krusgraph stopped waiting.", "kind": "timeout",
                "hint": "Look in the workspace before trying again: it may have arrived. Nothing else was changed."}
    if got.get("status") != "Succeeded" or not got.get("id"):
        return {"error": f"Fabric did not create the notebook {req['name']} (HTTP {got.get('http', '?')}).", "kind": "fabric",
                "hint": "Creating a notebook needs the Contributor role on the workspace. Nothing else was changed."}
    created = {"type": "Notebook", "id": got["id"], "name": req["name"], "workspace": ws, "output": req.get("output") or "ds_features",
               "attached": lh_id}
    # ED3 (the founder: the card said it twice): one sentence of what was made and where; the card adds Run now's one line
    return {**out, "would": "created", "created": created,
            "words": f"Created the notebook {req['name']} in {where}, attached to {lh_name}{reads}.",
            "note": "Created as you; nothing was run."}


# ------------------------------------------------------------------ W3: Make the data agent available in Copilot ------
# POST /workload/v1/agent-publish {workspace, agent_id, name, dry_run, confirm}: the agent card's "Make it available in
# Copilot" step (the founder's run of 23 November 2026). agent_publish.py already knows Microsoft's requirements; this route
# reuses it. A dry run by default, which only reads: the agent item (Items - Get Item), and the Microsoft 365 Copilot
# preflight (capacity and region, the tenant settings, licences; agent_publish.copilot_preflight). It answers what is
# needed and what would be done, and a confirm. With dry_run=false and that confirm, one call: Publish data agent
# (agent_publish's Items_PublishDataAgent, Item.ReadWrite.All, the scope Create already uses). "Publish to Agent Store"
# has no documented API, so it stays the person's step in Fabric, said plainly. Never retried, never sent without a click.

def agent_publish_request(body) -> dict:
    if not isinstance(body, dict):
        raise BadRequest("the body must be a JSON object")
    ws, agent = body.get("workspace"), body.get("agent_id")
    if not isinstance(ws, str) or not _GUID.match(ws):
        raise BadRequest("'workspace' is the data agent's workspace id (a GUID)")
    if not isinstance(agent, str) or not _GUID.match(agent):
        raise BadRequest("'agent_id' is the data agent's id (a GUID)")
    name = _text(body, "name", None, 256)
    source = body.get("source_name") or name
    if not isinstance(source, str) or len(source) > 256:
        raise BadRequest("'source_name' is a text of at most 256 characters")
    dry = body.get("dry_run", True)
    if not isinstance(dry, bool):
        raise BadRequest("'dry_run' must be true or false")
    confirm = body.get("confirm")
    if confirm is not None and (not isinstance(confirm, str) or len(confirm) > 40):
        raise BadRequest("'confirm' is the dry run's confirm value")
    return {"workspace": ws.lower(), "agent_id": agent.lower(), "name": name.strip(), "source_name": source.strip(),
            "dry_run": dry, "confirm": confirm}


def agent_publish_confirm(workspace: str, agent_id: str, description: str) -> str:
    text = json.dumps([workspace.lower(), agent_id.lower(), description], ensure_ascii=False)
    return "agent-" + hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def agent_publish_plan(name: str) -> list[dict]:
    """What Make it available in Copilot does, in order: who does each step and how."""
    from . import agent_publish
    return [{"step": f"Publish {name} in Fabric, so people with access to the workspace can use it", "by": "Krusgraph, as you",
             "how": "Publish data agent (POST .../dataAgents/{id}/staging/publish)", "scope": agent_publish.PUBLISH_SCOPE},
            {"step": f"Make {name} available in Microsoft 365 Copilot", "by": "you, in Fabric", "how": agent_publish.COPILOT_STEP,
             "scope": None}]


def run_agent_publish(req: dict) -> dict:
    from . import server as S, agent_publish
    from .deploy import send
    headers = S._headers(None)

    def http(method, url, **kw):
        return send(method, url, headers, write=method != "get", timeout=30, **kw)
    ws, agent = req["workspace"], req["agent_id"]
    r = http("get", f"{FABRIC_API}/v1/workspaces/{ws}/items/{agent}")
    item = r.json() if getattr(r, "status_code", 0) < 400 else None
    if not item or str(item.get("type") or "") != "DataAgent":
        return {"error": f"Krusgraph could not read the data agent {req['name']} in this workspace.", "kind": "not_found",
                "hint": "Open the agent in Fabric to check that it is still there. Nothing was published or changed."}
    description = agent_publish.DESCRIPTION.format(source=req["source_name"])
    confirm = agent_publish_confirm(ws, agent, description)
    pre = agent_publish.copilot_preflight(http, ws, token_scopes())     # reads only, one each, never retried
    name = item.get("displayName") or req["name"]
    out = {"name": name, "workspace": ws, "agent_id": agent, "requirements": pre["requirements"], "missing": pre["missing"],
           "unverified": pre["unverified"], "preflight_words": pre["words"], "plan": agent_publish_plan(name),
           "copilot_step": agent_publish.COPILOT_STEP, "published": False}
    if req["dry_run"]:
        log("agent_publish_dry_run", missing=pre["missing"], unverified=pre["unverified"])
        return {**out, "confirm": confirm, "note": NOTHING_CHANGED}
    if req["confirm"] != confirm:
        return {"error": "Send back the confirm value of the dry run, so what is published is what you saw.", "kind": "not_allowed",
                "hint": "Nothing was published. Choose Make it available in Copilot again."}
    got = http("post", f"{FABRIC_API}/v1/workspaces/{ws}/dataAgents/{agent}/staging/publish", json={"publishedDescription": description})
    status = getattr(got, "status_code", 0)
    log("agent_publish", state="published" if status < 400 else "refused", http=status, route="agent-publish")
    if status >= 400:
        return {"error": f"Fabric did not publish {name} (HTTP {status}); it stays a draft.", "kind": "fabric",
                "hint": "Publishing needs read and write permission on the agent. Publish it in Fabric (Publish), or try again later."}
    return {**out, "published": True, "words": f"Published {name} in Fabric: people with access to the workspace can use it.",
            "note": "Published as you. Microsoft 365 Copilot is the last step, yours, in Fabric."}


# ------------------------------------------------------------------ WB9: the pilot's self-check ------------------------
# POST /workload/v1/selfcheck {workspace}: what a pilot user still lacks, one sentence each, read-only. Only documented
# APIs: the delegated permissions on the signed-in user's token (token_scopes), Workspaces - List Workspaces (its
# capacityId; learn.microsoft.com/rest/api/fabric/core/workspaces/list-workspaces) and Items - List Items. The tenant
# setting "Users can see and work with additional workloads not validated by Microsoft" is in the admin portal and has no
# documented read for a non-admin: the answer says so instead of guessing (docs/PILOT-DAY.md).

SELFCHECK_SCOPES = (("Workspace.Read.All", "Workspace.ReadWrite.All"), ("Item.Read.All", "Item.ReadWrite.All"))
SELFCHECK_TENANT = ("Not readable from here: the tenant setting \"Users can see and work with additional workloads not "
                    "validated by Microsoft\" is in Fabric's admin portal, and no documented API reads it without a Fabric "
                    "administrator. You can open this item, so it is on for you.")


def selfcheck_request(body) -> dict:
    if not isinstance(body, dict):
        raise BadRequest("the body must be a JSON object")
    ws = body.get("workspace")
    if not isinstance(ws, str) or not _GUID.match(ws):
        raise BadRequest("'workspace' is the workspace id (a GUID)")
    return {"workspace": ws.lower()}


def run_selfcheck(req: dict) -> dict:
    import requests
    from . import server as S
    checks: list[dict] = []
    scopes = token_scopes()
    if scopes is None:
        checks.append({"id": "consent", "state": "unknown", "words": "The permissions on your sign-in could not be read here; "
                       "the first dry run says if one is missing."})
    else:
        missing = [alt[0] for alt in SELFCHECK_SCOPES if not set(alt) & scopes]
        checks.append({"id": "consent", "state": "missing" if missing else "ok",
                       "words": (f"Admin consent is missing for {', '.join(missing)}: an Entra administrator grants it once "
                                 "(docs/PILOT-ONBOARDING.md, Path B step 4)." if missing else
                                 "Your organisation has consented to the permissions Krusgraph needs to read.")})
    headers = S._headers(None)
    ws = None
    try:
        url = f"{FABRIC_API}/v1/workspaces"
        while url and ws is None:
            r = requests.get(url, headers=headers, timeout=30)
            if r.status_code in (401, 403):
                break
            r.raise_for_status()
            body = r.json()
            ws = next((w for w in body.get("value", []) if str(w.get("id", "")).lower() == req["workspace"]), None)
            url = _next_page(body, url)
    except requests.RequestException:
        ws = None
    if ws is None:
        checks.append({"id": "workspace", "state": "missing", "words": "This workspace is not among the ones you can see: "
                       "ask its admin for the Contributor role."})
    else:
        cap = ws.get("capacityId")
        checks.append({"id": "capacity", "state": "ok" if cap else "missing",
                       "words": ("The workspace is on a Fabric capacity." if cap else
                                 "The workspace has no Fabric capacity: assign it to an F capacity or a trial "
                                 f"({_WORKSPACE_TYPE_PATH}). Power BI Pro alone is not enough.")})
        try:
            items = S._list_items(req["workspace"], headers)
        except Exception:                                          # noqa: BLE001 — no access: said, not raised
            items = None
        if items is None:
            checks.append({"id": "workspace", "state": "missing", "words": "The workspace's items could not be read: ask its "
                           "admin for the Contributor role."})
        else:
            lakes = sum(1 for it in items if it.get("type") == "Lakehouse")
            checks.append({"id": "workspace", "state": "ok", "words": "You can read this workspace's items. Whether you may "
                           "create items shows at the first dry run (Contributor or higher)."})
            checks.append({"id": "lakehouse", "state": "ok" if lakes else "missing",
                           "words": (f"{lakes} lakehouse(s) here to pick as the source." if lakes else
                                     "No lakehouse in this workspace yet: create one, or use Load SAP demo data after picking one.")})
    checks.append({"id": "tenant_setting", "state": "unknown", "words": SELFCHECK_TENANT})
    log("selfcheck", missing=sum(c["state"] == "missing" for c in checks))
    return {"checks": checks, "ready": not any(c["state"] == "missing" for c in checks), "note": NOTHING_CHANGED}


# ------------------------------------------------------------------ WB5: Load SAP demo data ---------------------------
# POST /workload/v1/sap-demo: the next step "Load SAP demo data" for someone without SAP tables to try the SAP path on.
# The sap_demo36 generator notebook (round AP2, fabric_backend/sap_demo36.py) is created, never run: a dry run first, then
# Create with the dry run's confirm value. The notebook itself defaults to DRY_RUN = True and refuses dbo, sap_silver,
# sap_gold and the other schemas in sap_demo36.REFUSED_SCHEMAS; it replaces only tables it wrote. Synthetic rows only.

SAP_DEMO_NAME = "krusgraph_sap_demo36"
SAP_DEMO_NOT_RUN = ("Krusgraph does not run it. In Fabric, open it, set DRY_RUN = False and run it to write the synthetic "
                    "SAP tables; then pick the lakehouse and the schema in this item.")


def sap_demo_request(body) -> dict:
    from . import sap_demo36
    if not isinstance(body, dict):
        raise BadRequest("the body must be a JSON object")
    req = _source(body)
    name = _item_name(body.get("name") or SAP_DEMO_NAME, "The notebook's name")
    schema = body.get("target_schema") or sap_demo36.DEFAULT_SCHEMA
    if not isinstance(schema, str) or not re.match(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$", schema):
        raise BadRequest("'target_schema' is a new schema name: letters, digits and _, at most 64 characters")
    if schema.lower() in sap_demo36.REFUSED_SCHEMAS:
        raise BadRequest(f"'target_schema' {schema} is refused: the demo never writes to "
                         f"{', '.join(sap_demo36.REFUSED_SCHEMAS)}. Choose a new schema such as {sap_demo36.DEFAULT_SCHEMA}.")
    dry = body.get("dry_run", True)
    if not isinstance(dry, bool):
        raise BadRequest("'dry_run' must be true or false")
    confirm = body.get("confirm")
    if confirm is not None and (not isinstance(confirm, str) or len(confirm) > 40):
        raise BadRequest("'confirm' is the dry run's confirm value")
    return {**req, "name": name, "target_schema": schema, "dry_run": dry, "confirm": confirm,
            "target": target_request(body.get("target"))}


def sap_demo_confirm(workspace: str, name: str, schema: str) -> str:
    text = json.dumps([workspace.lower(), name, schema.lower(), "sap_demo36"], ensure_ascii=False)
    return "sapdemo-" + hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def run_sap_demo(req: dict) -> dict:
    from . import server as S, notebook as _notebook, sap_demo36
    from .deploy import create_item_with_definition, find_item
    headers = S._headers(None)
    place = build_place(req, headers)
    ws = place["workspace_id"]
    src = S._resolve_source(S._workspace_id(req["workspace"], headers), req["source"], headers)
    lake = starter_lakehouse(req, place, S._list_items(ws, headers) if place["cross"] else [], src)
    if lake is None or (not place["cross"] and src.get("type") not in ("Lakehouse", None)):
        return {"error": "There is no lakehouse here for the demo notebook to write its tables to.", "kind": "bad_input",
                "hint": "Pick a lakehouse as the source, or create one in the workspace first. Nothing was created."}
    where = place.get("name") or "this item's workspace"
    exists = find_item(ws, req["name"], headers, "Notebook")
    confirm = sap_demo_confirm(ws, req["name"], req["target_schema"])
    out = {"name": req["name"], "type": "Notebook", "workspace": ws, "workspace_name": place.get("name"),
           "lakehouse": lake["name"], "lakehouse_id": lake["id"], "target_schema": req["target_schema"],
           "tables": len(sap_demo36.tables()), "would": "exists" if exists else "create", "runs": False,
           "confirm": None if exists else confirm,
           "words": (f"A notebook named {req['name']} is already in {where}: Krusgraph does not overwrite it. "
                     "Choose another name, or open that one." if exists else
                     f"Would create the notebook {req['name']} in {where}, attached to {lake['name']}. When you run it "
                     f"with DRY_RUN = False it writes {len(sap_demo36.tables())} synthetic SAP-shaped tables to the schema "
                     f"{req['target_schema']} (36 months, made-up names). {SAP_DEMO_NOT_RUN}")}
    if req["dry_run"] or exists:
        log("sap_demo", dry_run=req["dry_run"], exists=bool(exists))
        return {**out, "note": NOTHING_CHANGED}
    if req["confirm"] != confirm:
        return {"error": "Send back the confirm value of the dry run, so what is created is what you saw.", "kind": "not_allowed",
                "hint": "Nothing was created. Run the dry run again."}
    source = sap_demo36.notebook_source(req["target_schema"], workspace_id=ws, lakehouse_id=lake["id"], lakehouse_name=lake["name"])
    got = create_item_with_definition("notebooks", "Notebook",
                                      _notebook.envelope(req["name"], source, "Krusgraph synthetic SAP demo, 36 months "
                                                         "(sap_demo36): SAP-shaped made-up rows, not SAP data"),
                                      ws, token_provider=lambda: S.auth.fabric(None), update_existing=False)
    log("sap_demo", dry_run=False, status=got.get("status"))
    if got.get("status") == "Timeout":
        return {"error": f"Fabric had not finished creating {req['name']} when Krusgraph stopped waiting.", "kind": "timeout",
                "hint": "Look in the workspace before trying again: it may have arrived. Nothing else was changed."}
    if got.get("status") != "Succeeded" or not got.get("id"):
        return {"error": f"Fabric did not create the notebook {req['name']} (HTTP {got.get('http', '?')}).", "kind": "fabric",
                "hint": "Creating a notebook needs the Contributor role on the workspace. Nothing else was changed."}
    created = {"type": "Notebook", "id": got["id"], "name": req["name"], "workspace": ws, "output": "sap_demo36",
               "attached": lake["id"]}
    return {**out, "would": "created", "created": created,
            "words": f"Created the notebook {req['name']} in {where}, attached to {lake['name']}. {SAP_DEMO_NOT_RUN}",
            "note": "Created as you; nothing was run."}


# ------------------------------------------------------------------ MLC: Load the multi-system demo -----------------
# POST /workload/v1/multi-demo: the same as Load SAP demo data, for the cross-source match (cross_match.py): the
# multi_system_demo generator notebook is created, never run; a dry run first, then Create with the dry run's confirm.
# The notebook defaults to DRY_RUN = True, writes only the schemas d365, sfdc, m3 and ebs, refuses dbo, silver and gold,
# and replaces only tables it wrote. Synthetic rows only; the ground truth stays in the tests.

MULTI_DEMO_NAME = "krusgraph_multi_system_demo"
MULTI_DEMO_NOT_RUN = ("Krusgraph does not run it. In Fabric, open it, set DRY_RUN = False and run it to write the "
                      "synthetic tables; then pick the lakehouse and tick the schemas d365, sfdc, m3 and ebs in this item.")


def multi_demo_request(body) -> dict:
    if not isinstance(body, dict):
        raise BadRequest("the body must be a JSON object")
    req = _source(body)
    name = _item_name(body.get("name") or MULTI_DEMO_NAME, "The notebook's name")
    dry = body.get("dry_run", True)
    if not isinstance(dry, bool):
        raise BadRequest("'dry_run' must be true or false")
    confirm = body.get("confirm")
    if confirm is not None and (not isinstance(confirm, str) or len(confirm) > 40):
        raise BadRequest("'confirm' is the dry run's confirm value")
    return {**req, "name": name, "dry_run": dry, "confirm": confirm, "target": target_request(body.get("target"))}


def multi_demo_confirm(workspace: str, name: str) -> str:
    text = json.dumps([workspace.lower(), name, "multi_system_demo"], ensure_ascii=False)
    return "msysdemo-" + hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def run_multi_demo(req: dict) -> dict:
    from . import server as S, notebook as _notebook, multi_system_demo as demo
    from .deploy import create_item_with_definition, find_item
    headers = S._headers(None)
    place = build_place(req, headers)
    ws = place["workspace_id"]
    src = S._resolve_source(S._workspace_id(req["workspace"], headers), req["source"], headers)
    lake = starter_lakehouse(req, place, S._list_items(ws, headers) if place["cross"] else [], src)
    if lake is None or (not place["cross"] and src.get("type") not in ("Lakehouse", None)):
        return {"error": "There is no lakehouse here for the demo notebook to write its tables to.", "kind": "bad_input",
                "hint": "Pick a lakehouse with schemas as the source, or create one first. Nothing was created."}
    where = place.get("name") or "this item's workspace"
    exists = find_item(ws, req["name"], headers, "Notebook")
    confirm = multi_demo_confirm(ws, req["name"])
    n = sum(len(t) for t in demo.tables().values())
    out = {"name": req["name"], "type": "Notebook", "workspace": ws, "workspace_name": place.get("name"),
           "lakehouse": lake["name"], "lakehouse_id": lake["id"], "schemas": list(demo.SCHEMAS), "tables": n,
           "would": "exists" if exists else "create", "runs": False, "confirm": None if exists else confirm,
           "trademarks": demo.TRADEMARKS,
           "words": (f"A notebook named {req['name']} is already in {where}: Krusgraph does not overwrite it. "
                     "Choose another name, or open that one." if exists else
                     f"Would create the notebook {req['name']} in {where}, attached to {lake['name']}. When you run it "
                     f"with DRY_RUN = False it writes {n} synthetic tables of four systems to the schemas "
                     f"{', '.join(demo.SCHEMAS)} (made-up companies). {MULTI_DEMO_NOT_RUN}")}
    if req["dry_run"] or exists:
        log("multi_demo", dry_run=req["dry_run"], exists=bool(exists))
        return {**out, "note": NOTHING_CHANGED}
    if req["confirm"] != confirm:
        return {"error": "Send back the confirm value of the dry run, so what is created is what you saw.", "kind": "not_allowed",
                "hint": "Nothing was created. Run the dry run again."}
    source = demo.notebook_source(workspace_id=ws, lakehouse_id=lake["id"], lakehouse_name=lake["name"])
    got = create_item_with_definition("notebooks", "Notebook",
                                      _notebook.envelope(req["name"], source, "Krusgraph synthetic multi-system demo "
                                                         "(four systems, made-up companies); not data from any system"),
                                      ws, token_provider=lambda: S.auth.fabric(None), update_existing=False)
    log("multi_demo", dry_run=False, status=got.get("status"))
    if got.get("status") == "Timeout":
        return {"error": f"Fabric had not finished creating {req['name']} when Krusgraph stopped waiting.", "kind": "timeout",
                "hint": "Look in the workspace before trying again: it may have arrived. Nothing else was changed."}
    if got.get("status") != "Succeeded" or not got.get("id"):
        return {"error": f"Fabric did not create the notebook {req['name']} (HTTP {got.get('http', '?')}).", "kind": "fabric",
                "hint": "Creating a notebook needs the Contributor role on the workspace. Nothing else was changed."}
    created = {"type": "Notebook", "id": got["id"], "name": req["name"], "workspace": ws, "output": "multi_system_demo",
               "attached": lake["id"]}
    return {**out, "would": "created", "created": created,
            "words": f"Created the notebook {req['name']} in {where}, attached to {lake['name']}. {MULTI_DEMO_NOT_RUN}",
            "note": "Created as you; nothing was run."}


# ------------------------------------------------------------------ ED3: Run now --------------------------------------
# POST /workload/v1/run: the founder, 21 November 2026, after Create: "sen kanske se resultatet?". One click by the person on
# a notebook or pipeline Krusgraph created starts one run of it, as the signed-in user, with Fabric's Job Scheduler:
#   Run On Demand Item Job  POST /v1/workspaces/{ws}/items/{id}/jobs/{RunNotebook|Pipeline}/instances, 202 with
#                           Location (learn.microsoft.com/rest/api/fabric/core/job-scheduler/run-on-demand-item-job;
#                           LIVE-A, 22 December 2026: the page and fabric-rest-api-specs platform/swagger.json
#                           JobScheduler_RunOnDemandItemJob now put the job type in the path, "replacing the previous use
#                           of a query parameter", which is still accepted for backward compatibility; the path is sent;
#                           the job types: learn.microsoft.com/fabric/data-engineering/notebook-public-api, "Run a notebook
#                           on demand", and data-factory/pipeline-rest-api-capabilities, "Run on demand pipeline job")
#   Get Item Job Instance   GET /v1/workspaces/{ws}/items/{id}/jobs/instances/{jobInstanceId}: status NotStarted,
#                           InProgress, Completed, Failed, Cancelled or Deduped, failureReason.message
#                           (learn.microsoft.com/rest/api/fabric/core/job-scheduler/get-item-job-instance)
# Never automatic: no Create starts a run of a starter. The delegated scopes are the item type's Execute.All or
# Item.Execute.All; Krusgraph asks for no new permission: without one the answer says so and Run in Fabric is the way.
# After a run that succeeded, the output table's row count and first 10 rows are read once, the way sample_rows reads
# (masked by the same privacy rules), and returned in the answer only: Krusgraph stores none of it.

RUN_JOB_TYPE = {"Notebook": "RunNotebook", "DataPipeline": "Pipeline"}
RUN_SCOPES = {"Notebook": ("Notebook.Execute.All", "Item.Execute.All"), "DataPipeline": ("DataPipeline.Execute.All", "Item.Execute.All")}
RUN_STATE = {"NotStarted": "queued", "InProgress": "running", "Completed": "succeeded", "Failed": "failed",
             "Cancelled": "failed", "Deduped": "failed"}
RUN_DOC = "https://learn.microsoft.com/rest/api/fabric/core/job-scheduler/run-on-demand-item-job"
RUN_ONLY_WHEN = "Krusgraph runs it only when you choose Run now."
_TABLE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,127}$")


def run_item_request(body) -> dict:
    if not isinstance(body, dict):
        raise BadRequest("the body must be a JSON object")
    out = {}
    for k in ("workspace", "item_id"):
        v = body.get(k)
        if not isinstance(v, str) or not _GUID.match(v.strip()):
            raise BadRequest(f"'{k}' is a Fabric id (a GUID)")
        out[k] = v.strip().lower()
    if body.get("item_type") not in RUN_JOB_TYPE:
        raise BadRequest("'item_type' is Notebook or DataPipeline: Run now runs only a notebook or pipeline Krusgraph created")
    out["item_type"] = body["item_type"]
    out["name"] = _item_name(body.get("name"), "The item's name")
    run_id = body.get("run_id")
    if run_id is not None and (not isinstance(run_id, str) or not _GUID.match(run_id)):
        raise BadRequest("'run_id' is the job instance id Run now answered")
    out["run_id"] = run_id.lower() if run_id else None
    pv = body.get("preview")
    if pv is not None:
        if (not isinstance(pv, dict) or not isinstance(pv.get("lakehouse"), str) or not _GUID.match(pv["lakehouse"])
                or not isinstance(pv.get("table"), str) or not _TABLE.match(pv["table"])
                or not isinstance(pv.get("schema", "dbo"), str) or not _TABLE.match(pv.get("schema") or "dbo")):
            raise BadRequest("'preview' is {lakehouse: its id, table, schema}: the table the run writes")
        pv = {"lakehouse": pv["lakehouse"].lower(), "table": pv["table"], "schema": pv.get("schema") or "dbo"}
    out["preview"] = pv
    out["source_name"] = out["name"]                              # for the error layer's words
    return out


def run_permission(scopes: set[str] | None, item_type: str) -> dict | None:
    """None when the sign-in may run it (or its permissions are not known: then Fabric is asked); else why not."""
    need = RUN_SCOPES[item_type]
    if scopes is None or set(need) & scopes:
        return None
    what = "notebook" if item_type == "Notebook" else "pipeline"
    return {"error": f"Your sign-in cannot start a {what} from Krusgraph: it does not carry {need[0]} or {need[1]}, and "
                     "Krusgraph asks for no new permission for this.", "kind": "needs_permission",
            "hint": f"Open in Fabric and choose Run there; the result is the same. {RUN_ONLY_WHEN}", "doc": RUN_DOC}


def start_item_run(http, workspace: str, item_id: str, item_type: str) -> dict:
    """Run On Demand Item Job: one run, its job instance id from the Location header."""
    r = http("post", f"{_fabric()}/v1/workspaces/{workspace}/items/{item_id}/jobs/{RUN_JOB_TYPE[item_type]}/instances")
    status = getattr(r, "status_code", 0)
    if status != 202:
        msg = ""
        try:
            msg = str((r.json() or {}).get("message") or "")[:300]
        except Exception:  # noqa: BLE001 — the status is the answer
            pass
        return {"state": "failed", "http": status, "message": msg or f"Fabric did not start the run (HTTP {status})."}
    loc = (getattr(r, "headers", {}) or {}).get("Location") or ""
    run_id = loc.rstrip("/").rsplit("/", 1)[-1] if "/instances/" in loc else None
    return {"state": "queued", "run_id": run_id}


def read_item_run(http, workspace: str, item_id: str, run_id: str) -> dict:
    """Get Item Job Instance, as one of queued, running, succeeded, failed (with Fabric's message, said once)."""
    r = http("get", f"{_fabric()}/v1/workspaces/{workspace}/items/{item_id}/jobs/instances/{run_id}")
    if getattr(r, "status_code", 0) >= 400:
        return {"state": "unknown", "run_id": run_id, "http": getattr(r, "status_code", 0),
                "message": "Fabric did not answer about the run; open the item in Fabric to see it."}
    j = r.json() or {}
    state = RUN_STATE.get(str(j.get("status")), "running")
    out = {"state": state, "run_id": run_id, "fabric_status": j.get("status"), "start": j.get("startTimeUtc"), "end": j.get("endTimeUtc")}
    if state == "failed":
        out["message"] = str(((j.get("failureReason") or {}).get("message")) or j.get("status") or "")[:300]
    return out


def _fabric() -> str:
    from . import server as S
    return S.FABRIC


def run_state_words(run: dict, name: str) -> str:
    """One line per state; Fabric's own message once, on failed."""
    s = run.get("state")
    if s == "queued":
        return f"{name}: queued in Fabric."
    if s == "running":
        return f"{name}: running in Fabric."
    if s == "succeeded":
        return f"{name}: succeeded."
    if s == "failed":
        return f"{name}: failed. Fabric says: {run.get('message') or 'no message'}"
    return f"{name}: {run.get('message') or 'no answer from Fabric yet'}"


def preview_table(workspace: str, lakehouse: str, schema: str, table: str) -> dict:
    """The output table after a run that succeeded: its row count and first 10 rows, read the way sample_rows reads
    (masked by the privacy rules), as the signed-in user. Returned once; nothing is kept."""
    from . import server as S
    s, execute = S._connected(workspace, lakehouse, schema, None)
    try:
        t = next((x for x in s if x.name.lower() == table.lower()), None)
        if t is None:
            return {"table": table, "missing": True,
                    "words": f"The run succeeded, but {table} is not in the lakehouse yet: Fabric may still be writing it."}
        q = S._evidence
        types = {c.name: c.data_type for c in t.columns}
        rows = execute(q.sample_sql(s.schema, t.name, t.column_names, 10, types))
        counted = execute(f"SELECT COUNT_BIG(*) AS n FROM [{s.schema.replace(']', ']]')}].[{t.name.replace(']', ']]')}]")
    finally:
        getattr(execute, "close", lambda: None)()
    shown = S._privacy_rows(t.name, t.column_names, [{k: (v if isinstance(v, (int, float, bool)) or v is None else str(v)[:200])
                                                      for k, v in r.items()} for r in rows], s, False)
    n = int((counted[0] if counted else {}).get("n") or 0)
    return {**shown, "row_count": n, "words": f"{t.name}: {n:,} rows; the first {min(10, len(rows))} below. Read now, not stored."}


def run_item(req: dict) -> dict:
    """ED3: Run now (no run_id: start one run) or the run's state (run_id), and on succeeded the output's preview."""
    from . import server as S
    from .deploy import send
    headers = S._headers(None)

    def http(method, url, **kw):
        return send(method, url, headers, write=method != "get", timeout=30, **kw)
    if not req["run_id"]:
        refused = run_permission(token_scopes(), req["item_type"])
        if refused:
            log("run_now", outcome="needs_permission")
            return refused
        run = start_item_run(http, req["workspace"], req["item_id"], req["item_type"])
        log("run_now", outcome=run["state"])
    else:
        run = read_item_run(http, req["workspace"], req["item_id"], req["run_id"])
    run["words"] = run_state_words(run, req["name"])
    run["only_when"] = RUN_ONLY_WHEN
    if run["state"] == "succeeded" and req.get("preview"):
        pv = req["preview"]
        try:
            run["preview"] = preview_table(req["workspace"], pv["lakehouse"], pv["schema"], pv["table"])
        except Exception as exc:  # noqa: BLE001 — the run's state stands; the preview says why it is missing
            from .errors import explain
            got = explain(exc, f"reading {pv['table']}")
            run["preview"] = {"table": pv["table"], "missing": True,
                              "words": f"The run succeeded; the preview of {pv['table']} could not be read: {got.get('error', 'no answer')}"}
    return run


# ------------------------------------------------------------------ WB4: Recommended analyses -----------------------
# POST /workload/v1/analysis: analysis_plan (round AP2) on the item's reviewed plan, for the "Recommended analyses" part
# of Next, with other Fabric workloads. Read-only: the same rules and counts as the MCP tool (counts only, no row value
# leaves the database), nothing created, nothing run, no AI. It answers only after the check has passed for at least one
# key or link of the review (the next steps build on what was proven on the rows). For a ready A7, A8 or A3 it adds the
# notebook analysis_notebook_draft writes, as .ipynb and as code, for the person to download or copy and run themselves.

ANALYSIS_WAITING = "Check against the rows first: the analyses are recommended on keys and links proven on the rows."
ANALYSIS_NOT_SAP = ("No SAP order-to-cash tables were found in this schema (billing, sales orders, customer or material "
                    "master), so no analysis is recommended. The analysis pack reads SAP's tables by the SAP pack's names.")
ANALYSIS_NOTEBOOKS = ("A7", "A8", "A3")


def analysis_request(body) -> dict:
    """The source and the item's review.json (its check must have passed for a key or link)."""
    if not isinstance(body, dict):
        raise BadRequest("the body must be a JSON object")
    req = _source(body)
    if not isinstance(body.get("review"), dict):
        raise BadRequest("'review' (the item's review.json) is required: the analyses are ranked on the reviewed plan")
    return {**req, "review": body["review"]}


def analysis_proven(review: dict) -> bool:
    """True when the check passed for at least one key or link the person did not reject (nextSteps.ts's rule)."""
    return any(isinstance(it, dict) and it.get("review") != "rejected" and it.get("type") in ("key", "relationship")
               and (it.get("check") or {}).get("status") == "passed" for it in review.get("items") or [])


def _analysis_card(e: dict) -> dict:
    keep = ("analysis", "name", "readiness", "score", "value", "because", "reasons", "missing", "caveats", "next_step")
    return {**{k: e[k] for k in keep}, **({"not_applicable": True} if e.get("not_applicable") else {})}


def _analysis_notebook(result: dict, analysis: str, info: dict) -> dict | None:
    """The phase-1 notebook of a ready analysis as the editor offers it; None (and a logged cause) if it cannot be made."""
    from . import analysis_notebook as _an
    try:
        s = _an.spec(result, analysis, info)
        cells = _an.cells(s)
    except Exception as exc:  # noqa: BLE001 — the recommendation stands without its notebook
        log("analysis_notebook_failed", analysis=analysis, error=type(exc).__name__)
        return None
    stem = f"{analysis.lower()}_{s['output_table']}"
    return {"filename": f"{stem}.ipynb", "name": f"krusgraph_{stem}", "ipynb": json.dumps(_an.ipynb(s), indent=1, ensure_ascii=False),
            "code": "\n\n# ----\n\n".join(text for _kind, text in cells), "cells": len(cells),
            "output": f"{s['output_schema']}.{s['output_table']}", "experiment": s["experiment"]}


def run_analysis(req: dict) -> dict:
    """analysis_plan's ranking on the plan the review left (rejected keys and links taken out), with the notebooks of the
    ready phase-1 analyses. Read-only; nothing in Fabric changes."""
    from . import server as S, review as R, analysis_plan as _ap
    if not analysis_proven(req["review"]):
        return {"waiting": ANALYSIS_WAITING, "recommendations": [], "note": NOTHING_CHANGED}
    prev = R.read(req["review"])
    carried = R.carried_arguments(prev)
    k, c = carried["keys"] or None, carried["confirmed"] or None
    s, execute = _connect(req)
    req = _exact(req, s.schema)
    item = getattr(execute, "source_item", None) or {}
    try:
        counted = S._within_call(execute)
        p = apply_review(S._hosted_plan(s, k, c, counted), prev)[0]
        result = _ap.recommend(p, execute, max_items=20)
    finally:
        getattr(execute, "close", lambda: None)()
    if not result["signals"]["pack_tables"]:
        log("analysis", sap=False)
        return _with_schema({"applies": False, "words": ANALYSIS_NOT_SAP, "recommendations": [], "note": NOTHING_CHANGED}, req)
    info = {"workspace_id": req["workspace"], "item_id": item.get("id") or req["source"],
            "item_name": item.get("displayName") or req["source_name"], "schema": s.schema,
            "schemas_enabled": item.get("schemas_enabled", True)}
    cards = []
    for e in result["recommendations"]:
        card = _analysis_card(e)
        if e["analysis"] in ANALYSIS_NOTEBOOKS and e["readiness"] == "ready":
            nb = _analysis_notebook(result, e["analysis"], info)
            if nb:
                card["notebook"] = nb
        cards.append(card)
    counts = result["signals"]["counts"]
    log("analysis", sap=True, ready=sum(e["readiness"] == "ready" for e in cards))
    return _with_schema({
        "applies": True, "summary": result["summary"], "rule_version": result["rule_version"], "recommendations": cards,
        "land_next": result["land_next"], "dataset": result["signals"]["dataset"],
        "not_counted": sorted({n for v in counts.values() for n in (v.get("not_counted") or [])}) if isinstance(counts, dict) else [],
        "note": NOTHING_CHANGED + " Rules over the reviewed plan and row counts, no AI: no row value left the database, and "
                "Krusgraph runs no analysis and trains no model; the notebooks are for you to import and run."}, req)


# n179: every schema of the source with its number of tables, empty ones included (shown greyed in the editor). The
# role schemas SQL Server lists in SCHEMATA (db_owner, db_datareader, ...) and the system schemas are left out.
SCHEMATA_SQL = """
SELECT s.SCHEMA_NAME AS TABLE_SCHEMA, COUNT(t.TABLE_NAME) AS TABLE_COUNT
FROM INFORMATION_SCHEMA.SCHEMATA s
LEFT JOIN INFORMATION_SCHEMA.TABLES t ON t.TABLE_SCHEMA = s.SCHEMA_NAME AND t.TABLE_TYPE = 'BASE TABLE'
WHERE s.SCHEMA_NAME NOT IN ('sys', 'INFORMATION_SCHEMA', 'queryinsights', 'guest') AND s.SCHEMA_NAME NOT LIKE 'db[_]%'
GROUP BY s.SCHEMA_NAME
ORDER BY s.SCHEMA_NAME
"""


# W1 (the founder's test in a real tenant, 23 November 2026): a lakehouse listed "_rsc", a Fabric system schema, as a choice.
# Every name starting with "_" is Fabric's own; the SQL above leaves the others out, and this leaves them out of the
# fallback query too. Only the list changes: a schema named in a request is planned as before.
SYSTEM_SCHEMAS = ("sys", "information_schema", "queryinsights", "guest")


def system_schema(name: str) -> bool:
    """True for a schema Fabric or SQL keeps for itself: "_rsc" and any other name starting with "_", sys,
    INFORMATION_SCHEMA, queryinsights, guest, and SQL Server's role schemas db_owner, db_datareader, ..."""
    n = str(name or "").strip().lower()
    return n.startswith("_") or n in SYSTEM_SCHEMAS or n.startswith("db_")


# AP2b: the editor's rule for Krusgraph's own schemas (krusgraphSchema and OWN_WORDS in
# workload/Workload/app/items/ModelItem/sourceWords.ts, W1), for the server's lists (the guided chat at /app). The same
# two patterns and the same words; tests/test_ap2b_schemas.py reads them out of sourceWords.ts and fails when they part.
OWN_SCHEMA_WRITTEN = re.compile(r"^krusgraph_[a-z0-9_]+$")
OWN_SCHEMA_LOOKS = re.compile(r"^[a-z][a-z0-9_]*_(silver|gold)$")
OWN_SCHEMA_WORDS = {"written": "written by Krusgraph", "looks": "looks like Krusgraph output"}


def krusgraph_schema(name: str) -> str | None:
    """"written" for krusgraph and krusgraph_* (only Krusgraph uses the name); "looks" for silver, gold and
    <name>_silver / <name>_gold (what a build names its layers, but another tool's medallion layers may be named so too);
    None for any other schema."""
    n = str(name or "").strip().lower()
    if n == "krusgraph" or OWN_SCHEMA_WRITTEN.match(n):
        return "written"
    if n in ("silver", "gold") or OWN_SCHEMA_LOOKS.match(n):
        return "looks"
    return None


def preselect(schemas: list[dict]) -> str | None:
    """The schema to preselect: the only one with tables; dbo when it is the only schema; else none (the person picks)."""
    with_tables = [x["schema"] for x in schemas if x["tables"] > 0]
    if len(with_tables) == 1:
        return with_tables[0]
    if [x["schema"] for x in schemas] == ["dbo"]:
        return "dbo"
    return None


# ------------------------------------------------------------------ FIX1: a source the picker gave, found ------------
# The founder's test, 14 December 2026: a lakehouse added from another workspace answered "no lakehouse/warehouse/SQL database
# named or with id '<id>' in workspace '<id>'". The lookup looked only in the workspace the request named, through the
# typed routes (lakehouses, warehouses, ...), and read every answer other than 200 (404, 403, 429) as "not there"
# without saying which. _locate keeps that first lookup and, when it misses for an id, asks Fabric what the id is in that
# workspace (GET items/{id}, any type: a SQL analytics endpoint's id gives its lakehouse, another type is named) and
# then in the other workspaces the sign-in can read, the one the picker named first. GETs only. What it found is said
# in the answer (`located`) and logged (event source_located), so a live run shows which case it was.
LOCATE_MAX_WORKSPACES = 50          # a bound on the GETs when the id is in none of the first workspaces
_GUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
LOCATED_WORDS = {
    "other_workspace": "found in another workspace than the one the picker named",
    "sql_endpoint": "the picker gave the id of its SQL analytics endpoint; the lakehouse of that endpoint is used",
}


class SourceNotFound(LookupError):
    """FIX1: the item is in no workspace the sign-in can read (or is not a source); the message is in plain words."""

    def __init__(self, message: str, kind: str = "not_found", hint: str = ""):
        super().__init__(message)
        self.kind, self.hint = kind, hint

    def answer(self) -> dict:
        return {"error": str(self), "kind": self.kind, "hint": self.hint}


def _item_by_id(workspace_id: str, item_id: str, headers: dict) -> tuple[int, dict]:
    """GET /v1/workspaces/{w}/items/{id}: (status, body). Any status is an answer here; nothing is raised."""
    import requests
    from . import server as S
    try:
        r = requests.get(f"{S.FABRIC}/v1/workspaces/{workspace_id}/items/{item_id}", headers=headers, timeout=30)
    except Exception:  # noqa: BLE001 — no answer is "not found here"
        return 0, {}
    status = int(getattr(r, "status_code", 0) or 0)
    try:
        body = r.json() if status == 200 else {}
    except ValueError:
        body = {}
    return status, body if isinstance(body, dict) else {}


def _from_item(workspace_id: str, body: dict, name: str, headers: dict, how: list[str]) -> dict:
    from . import server as S
    kind = str(body.get("type") or "")
    if kind == "SQLEndpoint":                  # a lakehouse's SQL analytics endpoint carries the lakehouse's name
        how.append("sql_endpoint")
        return S._resolve_source(workspace_id, str(body.get("displayName") or ""), headers)
    if kind not in SOURCE_ITEM_TYPES:
        raise SourceNotFound(f"{name} is a {kind or 'Fabric item'} in Fabric, not a lakehouse, warehouse, SQL database or "
                             "mirrored database.", "bad_input", "Choose a lakehouse.")
    return S._resolve_source(workspace_id, str(body.get("id") or ""), headers)


def _locate(workspace: str, source: str, headers: dict, name: str, workspace_name: str | None = None) -> tuple[dict, str, list[str]]:
    """(item, its workspace id, how) for a source the editor's picker gave. `how` is [] when it is where the request
    said, as before; else LOCATED_WORDS' keys. Raises SourceNotFound in plain words (no id in the text)."""
    from . import server as S
    ws = S._workspace_id(workspace, headers)
    try:
        return S._resolve_source(ws, source, headers), ws, []
    except LookupError:
        if not _GUID_RE.match(str(source or "")):
            raise
    how: list[str] = []
    status, body = _item_by_id(ws, source, headers)
    if status == 200:
        item = _from_item(ws, body, name, headers, how)
        log("source_located", how="+".join(how) or "same_workspace", type=str(body.get("type") or ""))
        return item, ws, how
    seen = [status]
    try:
        listed = [w for w in S._workspaces(headers) if w.get("id") and str(w["id"]).lower() != ws.lower()]
    except Exception:  # noqa: BLE001 — no list: only the workspace named was looked in
        listed = []
    wanted = str(workspace_name or "").strip().lower()
    listed.sort(key=lambda w: str(w.get("name") or "").strip().lower() != wanted if wanted else False)
    for w in listed[:LOCATE_MAX_WORKSPACES]:
        status, body = _item_by_id(str(w["id"]), source, headers)
        if status == 200:
            how.append("other_workspace")
            item = _from_item(str(w["id"]), body, name, headers, how)
            log("source_located", how="+".join(how), type=str(body.get("type") or ""))
            return item, str(w["id"]), how
        seen.append(status)
    log("source_not_located", statuses=",".join(sorted({str(x) for x in seen})), workspaces=len(listed) + 1)
    if any(x in (401, 403) for x in seen):
        raise SourceNotFound(f"Your sign-in cannot open {name}.", "no_access",
                             "Ask the workspace's admin for access (Viewer is enough to find keys and links), or remove it.")
    raise SourceNotFound(f"{name} could not be found in any workspace your sign-in can read: it may have been deleted or "
                         "moved, or shared with you without access to its workspace.", "not_found",
                         "Remove it and choose it again, or ask for Viewer on its workspace.")


def located(how: list[str], workspace_id: str, item: dict) -> dict:
    """The answer's `located`: where the source was found when it was not where the request said."""
    return {"workspace_id": workspace_id, "item_id": item.get("id"), "name": item.get("displayName"),
            "how": list(how), "words": "; ".join(LOCATED_WORDS[h] for h in how if h in LOCATED_WORDS) + "."}


def run_schemas(req: dict) -> dict:
    """The source's schemas as the SQL analytics endpoint names them, each with its table count. The editor offers them
    as a list and sends the chosen name back unchanged, so the schema is never typed. Read-only."""
    from . import server as S
    headers = S._headers(None)
    try:
        item, workspace, how = _locate(req["workspace"], req["source"], headers, req.get("source_name") or "This source",
                                       req.get("workspace_name"))
    except SourceNotFound as e:
        return e.answer()
    execute = S._execute_factory(item, S.auth.sql(None))
    try:
        try:
            rows = list(execute(SCHEMATA_SQL))
        except Exception as exc:  # noqa: BLE001 — an endpoint without SCHEMATA: the schemas that hold tables (n169's query)
            log("schemata_fallback", error=type(exc).__name__)
            rows = list(execute(S.SCHEMAS_SQL))
    finally:
        getattr(execute, "close", lambda: None)()
    out = []
    for r in rows:
        r = {str(k).upper(): v for k, v in (r.items() if hasattr(r, "items") else zip(("TABLE_SCHEMA", "TABLE_COUNT"), r))}
        if r.get("TABLE_SCHEMA") and not system_schema(r["TABLE_SCHEMA"]):   # W1: _rsc and the other system schemas
            out.append({"schema": str(r["TABLE_SCHEMA"]), "tables": int(r.get("TABLE_COUNT") or 0)})
    chosen = preselect(out)
    with_tables = sum(1 for x in out if x["tables"])
    answer = {"schemas": out, "preselect": chosen,
              "note": (f"{with_tables} of {len(out)} schema(s) hold tables." if out else "The source lists no schema.")
                      + ("" if chosen else " Choose the schema to plan.") + " " + NOTHING_CHANGED}
    if req.get("with_kind"):                   # MLB1: only asked for a lakehouse added to several; one source as before
        answer["item_type"] = item.get("type")
        answer["schemas_enabled"] = item.get("schemas_enabled") is True
        answer["workspace_id"] = workspace     # FIX1: where it is, so the editor can say "another workspace" and keep the ids
    if how:                                    # FIX1: found elsewhere than the request said
        answer["located"] = located(how, workspace, item)
    return answer


# ------------------------------------------------------------------ MLB1: several lakehouses, the shortcuts' dry run --
# docs/SMOOTH/MULTI-SOURCE-WORKLOAD.md, round MLB. POST /shortcuts/plan reads each lakehouse (GET only) and answers the
# schema shortcuts that would gather them into one schema-enabled product lakehouse (shortcut_plan.plan). Nothing is
# created: round MLB2 creates them. Every Fabric call here is a GET.

def _lakehouse_ref(v, what: str) -> dict:
    if not isinstance(v, dict):
        raise BadRequest(f"{what} is {{workspace, source, source_name}}: the lakehouse as the picker gave it")
    out = {"workspace": _text(v, "workspace"), "source": _text(v, "source"),
           "source_name": _text(v, "source_name", v.get("source"))}
    if isinstance(v.get("workspace_name"), str) and v["workspace_name"].strip():   # FIX1: the picker's workspace name
        out["workspace_name"] = _text(v, "workspace_name")
    return out


def shortcuts_plan_request(body) -> dict:
    """The lakehouses (each {workspace, source, source_name, schemas: [ticked schema, ...]}, 2 to MAX_PARTS, any
    workspace the person can read), the product lakehouse ({workspace, source, source_name}; null: the suggestion, or a
    new one when there is none; "new": a new one) and item_name (the Krusgraph item's name, for a new product's name). workspace, source and source_name are the
    item's workspace and the first lakehouse, as every route has them."""
    from . import multi_schema as M
    if not isinstance(body, dict):
        raise BadRequest("the body must be a JSON object")
    raw = body.get("sources")
    if not isinstance(raw, list) or not 2 <= len(raw) <= M.MAX_PARTS:
        raise BadRequest(f"'sources': from 2 to {M.MAX_PARTS} lakehouses, each {{workspace, source, source_name, schemas}}")
    sources, seen = [], set()
    for i, x in enumerate(raw):
        ref = _lakehouse_ref(x, f"'sources[{i}]'")
        names = x.get("schemas", [])
        if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
            raise BadRequest(f"'sources[{i}].schemas' is the list of ticked schema names")
        bad = [n for n in names if n.strip() and not M.NAME.match(n.strip())]
        if bad:
            raise BadRequest("a lakehouse schema name holds letters, digits and underscores only; not "
                             + ", ".join(repr(b) for b in bad))
        names = M.parts(M.SEP.join(n.strip() for n in names if n.strip()))          # repeats (case aside) dropped
        key = (ref["workspace"].lower(), ref["source"].lower())
        if key not in seen:
            seen.add(key)
            sources.append({**ref, "schemas": names})
    if sum(len(s["schemas"]) for s in sources) > M.MAX_PARTS:
        raise BadRequest(f"at most {M.MAX_PARTS} schemas in all: one shortcut each, and one lakehouse's Tables holds "
                         f"at most {M.MAX_PARTS}")
    product = body.get("product")
    first = sources[0]
    item_name = body.get("item_name")
    if item_name is not None and (not isinstance(item_name, str) or len(item_name) > 200):
        raise BadRequest("'item_name' is the Krusgraph item's name, at most 200 characters")
    return {"workspace": _text(body, "workspace", first["workspace"]), "source": first["source"],
            "source_name": first["source_name"], "sources": sources,
            "product": product if product in (None, "new") else _lakehouse_ref(product, "'product'"), "item_name": item_name}


def _fabric_list(url: str, headers: dict) -> list[dict]:
    """A paged Fabric list, GET only."""
    import requests
    from . import server as S
    out: list[dict] = []
    while url:
        r = requests.get(url if url.startswith("http") else f"{S.FABRIC}{url}", headers=headers, timeout=30)
        r.raise_for_status()
        body = r.json() or {}
        out += [x for x in body.get("value") or [] if isinstance(x, dict)]
        url = _next_page(body, url)
    return out


def _read_lakehouse(ref: dict, headers: dict, names: dict, schemas: bool = True) -> dict:
    """One lakehouse as shortcut_plan.plan reads it: ids, name, type, schemas_enabled and its schemas with tables, or
    `error` in plain words. GETs and one metadata query only."""
    from . import server as S
    from .errors import explain
    try:
        item, ws, how = _locate(ref["workspace"], ref["source"], headers, ref["source_name"], ref.get("workspace_name"))
        out = {"workspace_id": ws, "workspace_name": names.get(ws), "item_id": item.get("id") or ref["source"],
               "name": item.get("displayName") or ref["source_name"], "type": item.get("type"),
               "schemas_enabled": item.get("schemas_enabled") is True}
        if schemas and out["type"] == "Lakehouse" and out["schemas_enabled"]:
            out["schemas"] = [x for x in S._source_schemas(ws, out["item_id"], None) if not system_schema(x.get("schema"))]
        if how:                                # FIX1
            out["located"] = located(how, ws, item)
        return out
    except SourceNotFound as e:
        return {"workspace_id": ref["workspace"], "item_id": ref["source"], "name": ref["source_name"],
                "error": f"could not be read: {e}"}
    except Exception as exc:  # noqa: BLE001 — explained in plain words, never leaked
        a = explain(exc, f"lakehouse {ref['source_name']!r}")
        return {"workspace_id": ref["workspace"], "item_id": ref["source"], "name": ref["source_name"],
                "error": f"could not be read: {a.get('error')}"}


def _suggest_product(workspace_id: str, headers: dict, source_ids: set[str]) -> dict | None:
    """Rule L2 (start_flow.suggest_source): the one lakehouse of the item's workspace whose name says data product, not
    one of the sources."""
    from .start_flow import PRODUCT_WORDS, _words, layer_of
    try:
        items = [x for x in _fabric_list(f"/v1/workspaces/{workspace_id}/items", headers)
                 if x.get("type") == "Lakehouse" and str(x.get("id", "")).lower() not in source_ids]
    except Exception:  # noqa: BLE001 — no list: no suggestion, a new lakehouse is proposed
        return None
    hits = [x for x in items if _words(str(x.get("displayName") or "")) & set(PRODUCT_WORDS)
            and layer_of(str(x.get("displayName") or "")) is None]
    if len(hits) != 1:
        return None
    return {"workspace": workspace_id, "source": hits[0]["id"], "source_name": hits[0]["displayName"]}


def run_shortcuts_plan(req: dict) -> dict:
    """MLB1: the dry run of the schema shortcuts (shortcut_plan.plan). Read-only: GETs and metadata queries."""
    from . import server as S, shortcut_plan
    from .errors import explain
    headers = S._headers(None)
    try:
        names = {w["id"]: w.get("name") for w in S._workspaces(headers)}
    except Exception:  # noqa: BLE001 — the workspace's id stands in for its name
        names = {}
    sources = []
    for ref in req["sources"]:
        got = _read_lakehouse(ref, headers, names)
        sources.append({**got, "chosen": ref["schemas"]})
    ref = req.get("product")
    suggested = False
    taken = None
    if ref in (None, "new"):
        ws = S._workspace_id(req["workspace"], headers)
        if ref is None:
            ref = _suggest_product(ws, headers, {str(s.get("item_id", "")).lower() for s in sources})
            suggested = ref is not None
        else:                                  # the person chose a new lakehouse: no suggestion
            ref = None
        if ref is None:                        # MLB2: a new product's name, checked against the workspace's items
            ref, taken = _new_product_name_taken(ws, shortcut_plan.new_product_name(req.get("item_name")), headers)
    product = None
    if taken is not None:
        product = taken
    elif ref is not None:
        product = _read_lakehouse(ref, headers, names)
        if suggested and product.get("schemas_enabled") is not True:
            product = None                     # a suggestion without schemas is not offered: a new one instead
        elif product is not None and not product.get("error"):
            try:
                product["shortcuts"] = _fabric_list(
                    f"/v1/workspaces/{product['workspace_id']}/items/{product['item_id']}/shortcuts", headers)
            except Exception as exc:  # noqa: BLE001 — the dry run says it could not read them; Create stays off anyway
                product["error"] = "its shortcuts could not be read: " + str(explain(exc, "shortcuts").get("error"))
            product["schemas"] = [x["schema"] for x in product.get("schemas") or []]
            product["suggested"] = suggested
    out = shortcut_plan.plan(sources, product, req.get("item_name"), token_scopes())
    out["note"] = NOTHING_CHANGED
    return out


def _new_product_name_taken(workspace_id: str, name: str, headers: dict) -> tuple[dict | None, dict | None]:
    """MLB2: `<item>_product` is checked against the workspace's items before Create would make it. A lakehouse of that
    name is used as the product (an earlier Create may have made it; the plan then refuses it if it has no schemas);
    another item of that name refuses the new product. (ref, None), (None, refused product) or (None, None): free."""
    from . import shortcut_plan
    try:
        items = _fabric_list(f"/v1/workspaces/{workspace_id}/items", headers)
    except Exception:  # noqa: BLE001 — not listed: Create's own POST answers a name already taken
        return None, None
    hit = next((x for x in items if str(x.get("displayName") or "").lower() == name.lower()), None)
    if hit is None:
        return None, None
    if hit.get("type") == "Lakehouse" and hit.get("id"):
        return {"workspace": workspace_id, "source": hit["id"], "source_name": hit.get("displayName") or name}, None
    return None, {"name": name, "workspace_id": workspace_id, "error": shortcut_plan.LINES["new_name_taken"],
                  "schemas_enabled": False, "shortcuts": [], "schemas": []}


# ------------------------------------------------------------------ MLB2: the schema shortcuts, created ----------------
# docs/SMOOTH/MULTI-SOURCE-WORKLOAD.md, round MLB2 (the founder's yes of 10 December 2026). POST /shortcuts/create takes the
# dry run's request with dry_run (true by default) and the dry run's confirm code. It reads everything again (as the dry
# run), and only with dry_run=false, the same confirm code and OneLake.ReadWrite.All on the sign-in: makes the new
# product lakehouse when one was chosen (enableSchemas true), sends one POST per shortcut with conflict policy Abort,
# waits until the SQL analytics endpoint lists the schemas, and plans them as one (round MLA, multi_schema). Never a
# DELETE; never CreateOrOverwrite, OverwriteOnly or GenerateUniqueName. A failed shortcut leaves those made before it.

SHORTCUT_WAIT_SECONDS = 90          # Learn: "It might take up to a minute for the Table API to recognize new shortcuts"
SHORTCUT_POLL_SECONDS = 5


def _pause(seconds: float) -> None:
    time.sleep(seconds)


def shortcuts_create_request(body) -> dict:
    """The dry run's request (shortcuts_plan_request) with dry_run (default true) and confirm (the dry run's code)."""
    req = shortcuts_plan_request(body)
    dry = body.get("dry_run", True)
    if not isinstance(dry, bool):
        raise BadRequest("'dry_run' must be true or false")
    confirm = body.get("confirm")
    if confirm is not None and (not isinstance(confirm, str) or len(confirm) > 40):
        raise BadRequest("'confirm' is the dry run's confirm value")
    return {**req, "dry_run": dry, "confirm": confirm}


def shortcuts_consent(app_id: str | None) -> dict:
    from .shortcut_plan import SCOPE
    return {"error": f"Your sign-in does not carry {SCOPE}, which creating schema shortcuts needs; nothing was created.",
            "kind": "consent", "scope": SCOPE, "missing": [SCOPE], "entra_steps": entra_steps(SCOPE, app_id),
            "hint": f"An administrator adds {SCOPE} to the workload's Entra app and consents; the steps are below. "
                    "The dry run still works without it."}


def _schemas_listed(ws: str, item_id: str, names: list[str]) -> bool:
    from . import server as S
    try:
        got = {str(x.get("schema") or "").lower() for x in S._source_schemas(ws, item_id, None)}
    except Exception:  # noqa: BLE001 — not listed yet
        return False
    return all(n.lower() in got for n in names)


def run_shortcuts_create(req: dict, before_write=None) -> dict:
    """MLB2: the dry run (run_shortcuts_plan) and, with dry_run=false and its confirm code, the shortcuts it showed.
    SEC3: `before_write` (/app's billing gate) is called once every check has passed, before the first write."""
    from . import server as S, shortcut_plan as SP
    from .deploy import send, write_and_wait
    from .errors import classify_http, explain
    dry = run_shortcuts_plan(req)
    if req["dry_run"]:
        return dry
    app_id = getattr(S._WORKLOAD_TOKENS.get(), "app_id", None)
    scopes = token_scopes()
    if scopes is not None and SP.SCOPE not in scopes:
        log("shortcuts_create", outcome="consent")
        return {**shortcuts_consent(app_id), "dry": dry}
    if not req.get("confirm") or req["confirm"] != dry.get("confirm"):
        return {"error": "Send back the confirm value of the dry run, so the shortcuts made are the ones you saw.",
                "kind": "not_allowed", "dry": dry,
                "hint": "Nothing was created. Dry run the shortcuts again and confirm what it shows."}
    if not dry["create"]["ready"]:
        return {"error": "Create is off: " + " ".join(dry["create"]["why"]), "kind": "not_allowed", "dry": dry,
                "hint": "Nothing was created. Change what the dry run names, then dry run again."}
    if before_write is not None:
        before_write()
    headers = S._headers(None)
    product = dry["product"]
    made = False
    if product.get("create"):                  # a new product lakehouse, with schemas (Items - Create Lakehouse)
        ws = S._workspace_id(req["workspace"], headers)
        body = {"displayName": product["name"], "creationPayload": {"enableSchemas": True},
                "description": "Made by Krusgraph: the lakehouse where several lakehouses meet as schemas, through shortcuts."}
        r = write_and_wait(f"{S.FABRIC}/v1/workspaces/{ws}/lakehouses", body, headers, mode="created", item_type="Lakehouse")
        if r.get("status") != "Succeeded" or not r.get("id"):
            got = (classify_http(int(r["http"]), r.get("body", ""), f"creating the lakehouse {product['name']!r}") if r.get("http")
                   else {"error": f"Fabric did not confirm the lakehouse {product['name']!r} in time.", "kind": "timeout",
                         "hint": "Dry run the shortcuts again in a minute: a lakehouse of that name is then used, not made twice."})
            log("shortcuts_create", outcome="product_" + str(got.get("kind")))
            return {**got, "created": [], "not_sent": [e["name"] for e in dry["shortcuts"] if e["state"] == "create"],
                    "deletes": 0, "dry": dry}
        product = {**product, "workspace_id": ws, "item_id": r["id"]}
        made = True
    pws, pid = product["workspace_id"], product["item_id"]
    todo = [e for e in dry["shortcuts"] if e["state"] == "create"]
    created: list[dict] = []
    failed: dict | None = None
    for i, e in enumerate(todo):
        try:
            r = send("post", SP.create_url(S.FABRIC, pws, pid), headers, write=True, json=SP.create_body(e), timeout=60)
        except Exception as exc:  # noqa: BLE001 — sent, maybe carried out: never sent again; said in plain words
            failed = {"name": e["name"], **explain(exc, f"the shortcut {e['name']!r}")}
            todo = todo[i + 1:]
            break
        status = getattr(r, "status_code", 0)
        if status in (200, 201):
            created.append({"type": "Shortcut", "id": f"{pid}/{SP.PATH}/{e['name']}", "name": e["name"], "workspace": pws,
                            "output": "shortcut", "path": SP.PATH, "target": e["target"],
                            # MLF: the source's names, so the Data product page says where each shortcut points
                            "source": {k: str(e["source"].get(k) or "") for k in ("workspace", "lakehouse", "schema")}})
            continue
        text = getattr(r, "text", "") or ""
        if status == 409:
            failed = {"name": e["name"], "http": 409, "kind": "already_exists",
                      "error": f"Fabric refused {e['name']}: the name is taken in {product['name']} (conflict policy Abort). "
                               "Nothing was overwritten."}
        elif status == 403 and "scope" in text.lower():
            failed = {"name": e["name"], "http": 403, **shortcuts_consent(app_id)}
        else:
            failed = {"name": e["name"], "http": status, **classify_http(status, text, f"the shortcut {e['name']!r}")}
        todo = todo[i + 1:]
        break
    else:
        todo = []
    exists = [x["name"] for x in created] + [e["name"] for e in dry["shortcuts"] if e["state"] != "create"]
    out = {"product": {"workspace_id": pws, "item_id": pid, "name": product["name"], "made": made},
           "created": created, "exists": exists, "conflict_policy": SP.CONFLICT_POLICY, "deletes": 0}
    log("shortcuts_create", outcome="failed" if failed else "ok", created=len(created), product_made=made)
    if failed:
        kept = (f" {len(created)} made before it stay: {', '.join(x['name'] for x in created)}." if created
                else " None was made.")
        return {**out, "error": failed["error"] + kept + (f" Not sent: {', '.join(e['name'] for e in todo)}." if todo else ""),
                "kind": failed.get("kind") or "fabric", "failed": failed, "not_sent": [e["name"] for e in todo],
                "hint": failed.get("hint") or "Nothing was deleted. Dry run the shortcuts again: those made are then reused.",
                "lines": shortcut_lines(out, failed=failed)}
    names = [e["name"] for e in dry["shortcuts"] if not e.get("clash")]
    schema = "+".join(names)
    waited = 0.0
    while not _schemas_listed(pws, pid, names):
        if waited >= SHORTCUT_WAIT_SECONDS:
            out.update(schema=schema, plan={"possible": False, "why": SP.LINES["wait"] + " Not listed yet: choose Find keys in a minute."})
            out["lines"] = shortcut_lines(out)
            return out
        _pause(SHORTCUT_POLL_SECONDS)
        waited += SHORTCUT_POLL_SECONDS
    try:                                       # round MLA: one plan over the product's schemas, on one connection
        from . import multi_schema
        p, _item, _ = S._plan(pws, pid, schema, None, None, None)
        out["plan"] = {"possible": True, "schema": schema, "tables": len(p.schema.tables),
                       "by_schema": multi_schema.by_schema(p.schema) if multi_schema.is_multi(p.schema.schema)
                       else {x: (len(p.schema.tables) if x.lower() == p.schema.schema.lower() else 0)   # MS1: one left
                             for x in multi_schema.parts(schema)} if multi_schema.is_multi(schema)
                       else {schema: len(p.schema.tables)}}
    except Exception as exc:  # noqa: BLE001 — the shortcuts stay; the plan is said in plain words
        out["plan"] = {"possible": False, **explain(exc, f"the plan over {schema}")}
    out["schema"] = schema
    out["source"] = {"workspace": pws, "source": pid, "source_name": product["name"], "schema": schema}
    out["lines"] = shortcut_lines(out)
    return out


def shortcut_lines(out: dict, failed: dict | None = None) -> list[dict]:
    """The Create's answer in the editor's words, each at most 25 words."""
    p = out["product"]
    lines = []
    if p.get("made"):
        lines.append({"kind": "product", "text": f"Made the lakehouse {p['name']}, with schemas."})
    n = len(out["created"])
    lines.append({"kind": "created", "text": f"Made {n} schema shortcut{'s' if n != 1 else ''} in {p['name']}"
                  + (f": {', '.join(x['name'] for x in out['created'])}." if n else ".") + " Nothing copied, nothing deleted."})
    if failed:
        lines.append({"kind": "failed", "text": f"{failed['name']} was not made: {failed.get('kind') or 'fabric'} (HTTP {failed.get('http', '?')})."})
        return lines
    plan = out.get("plan") or {}
    if plan.get("possible"):
        lines.append({"kind": "plan", "text": f"One plan over {plan['schema'].replace('+', ', ')}: {plan['tables']} tables. Find keys next."})
    else:
        lines.append({"kind": "plan", "text": plan.get("why") or plan.get("error") or "No plan yet."})
    return lines


def run_build_background(req: dict) -> dict:
    """n197: a background build: one Create step with its waits (run_build_step), anything else as run_build."""
    if req.get("refresh_only"):
        return run_refresh_only(req)
    if req.get("form") == 2 and req.get("only") and not req["dry_run"] and not req.get("finish"):
        from . import server as S
        wait = S.MODEL_WAIT.set(REPORT_MODEL_WAIT_SECONDS)       # ED2: no 40-second answer limit here: the report waits longer
        try:
            return run_build_step(req)
        finally:
            S.MODEL_WAIT.reset(wait)
    return run_build(req)


REPORT_MODEL_WAIT_SECONDS = 260   # ED2: server.MODEL_DEFINITION_PAUSES_LONG (225 s) and the reads themselves


def run_operation(req: dict) -> dict:
    """Placeholder: /operation is answered in the route itself (it needs the caller's identity)."""
    raise BadRequest("operation")


# BL54 in the editor (W1, 23 November 2026): start_flow's dry run says which workspace roles it proposes and that a data
# contract comes with the data product; the editor's Dry run step did not. The same function words the roles; the
# contract line names no function (the editor's words).
_ACCESS_OUTPUTS = {"silver_notebook": ["notebook"], "gold_views": ["notebook"]}


def access_line(kinds) -> str:
    """workspace_access.dry_run_line for the outputs of this build (an editor kind maps to its tool's outputs); never
    blocks the dry run."""
    from . import tenant_settings as ts, workspace_access as wa
    outs: list[str] = []
    for k in kinds:
        for o in _ACCESS_OUTPUTS.get(k) or ts.TOOL_OUTPUTS.get((KINDS.get(k) or {}).get("tool", ""), []):
            if o not in outs:
                outs.append(o)
    try:
        return wa.dry_run_line(outs)
    except Exception:  # noqa: BLE001 — a line about roles never blocks the dry run
        return "Workspace roles and labels: could not propose them. Nothing is written."


def _contract_words() -> str:
    from .data_contract import API_VERSION
    return (f"Data contract: an ODCS {API_VERSION} draft from the counted checks comes with the data product. "
            "Nothing is written to Fabric.")


CONTRACT_LINE = _contract_words()


def run_build(req: dict) -> dict:
    """Phase 1's form (a name and ["graphql"]) answers as before; n174's form ({kind, name} per output) builds several."""
    if req.get("refresh_only"):
        return run_refresh_only(req)
    return _run_graphql(req) if req.get("form", 1) == 1 else run_build_many(req)


def _run_graphql(req: dict) -> dict:
    """create_backend for the editor: the plan with the review's keys and confirmed relationships, minus what was
    rejected; a dry run unless dry_run is false. Never removes relationships an existing API has (no allow_removals)."""
    from . import server as S, review as R
    rv = R.read(req["review"])
    carried = R.carried_arguments(rv)
    keys, confirmed = carried["keys"] or None, carried["confirmed"] or None
    workspace = S._workspace_id(req["workspace"], S._headers(None))
    p, item, headers = S._plan(workspace, req["source"], req["schema"], keys, confirmed, None)
    req = _exact(req, p.schema.schema)
    p, left_out = apply_review(p, rv)
    out = json.loads(S._create_backend_from_plan(p, item, headers, workspace, req["name"], False, None, confirmed,
                                                 False, req["dry_run"], token_provider=lambda: S.auth.fabric(None)))
    out["output"] = "graphql"
    out["left_out_by_review"] = left_out
    if (xl := links_dry_run(rv)) is not None:                      # MLD
        out["cross_links"] = xl
    if _schema_used(req):
        out["schema_used"] = _schema_used(req)
    totals = check_totals(rv)                        # n173: the review's own check, so the dry run says what passed
    out["row_check"] = totals
    if totals["checked"]:
        out.pop("not_checked", None)
    if "error" in out:
        return out
    if req["dry_run"]:
        out["note"] = NOTHING_CHANGED + " This is what Create would send."
        return out
    res = out.get("result") or {}
    if res.get("status") == "Succeeded" and res.get("id"):
        from .deploy import endpoint_url
        made_in = S._out_ws(workspace)                              # n221: the build's workspace
        out["created"] = [{"type": "GraphQLApi", "id": res["id"], "name": req["name"], "workspace": made_in}]
        out["endpoint"] = endpoint_url(made_in, res["id"])
        out["portal_steps"] = [f"{req['name']} → Settings → Introspection → On (workspace admin), if an app reads the schema",
                               f"{req['name']} → Manage permissions → add who may run queries"]
    return out


# ------------------------------------------------------------------ n174: every output, the data product, the flow --

def token_scopes() -> set[str] | None:
    """The delegated permissions on the signed-in user's Fabric token (the on-behalf-of token's scp claim), or None when
    it cannot be read (then Fabric's own answer decides, and a 403 still comes back as kind consent). Read only, never
    verified here: Fabric verifies the token; this only says early which permission is missing."""
    import base64
    from . import server as S
    w = S._WORKLOAD_TOKENS.get()
    if w is None:
        return None
    try:
        part = w.fabric().split(".")[1]
        scp = json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))).get("scp")
    except Exception:                                              # noqa: BLE001 — not a JWT, or no exchange: unknown
        return None
    return set(scp.split()) if isinstance(scp, str) else None


def permissions(kind: str, scopes: set[str] | None) -> dict:
    """What the output needs, each as "A or B", and what the token lacks (None: the token's permissions are unknown)."""
    needs = KINDS[kind]["needs"]
    out = {"needs": [" or ".join(alt) for alt in needs], "execute": "none: nothing is run or scheduled"}
    if kind == "semantic_model":                                   # n180: one refresh of the model Create makes
        out["execute"] = f"{REFRESH_PLANNED} The refresh needs {REFRESH_SCOPE}."
    if kind == "pipeline":                                         # n185: Run once and Schedule, only when ticked
        out["execute"] = (f"none unless Run once or Schedule is ticked; they need {EXECUTE_SCOPE} (or {EXECUTE_ALT}).")
    out["missing"] = None if scopes is None else [alt[0] for alt in needs if not set(alt) & scopes]
    return out


# n185: the permission Run once and Schedule need. Not part of the pipeline's own needs: without it the pipeline is built
# and the two choices are shown disabled with this explanation.
EXECUTE_SCOPE, EXECUTE_ALT = "DataPipeline.Execute.All", "Item.Execute.All"
FABRIC_API_APP = "00000009-0000-0000-c000-000000000000"           # Power BI Service, whose delegated permissions Fabric's are


def az_permission_line(scope: str, app_id: str | None) -> str:
    """The Cloud Shell line that adds one delegated permission of Power BI Service to the workload app."""
    return (f"az ad app permission add --id {app_id or '<workload app id>'} --api {FABRIC_API_APP} --api-permissions "
            f"\"$(az ad sp show --id {FABRIC_API_APP} --query \"oauth2PermissionScopes[?value=='{scope}'].id\" -o tsv)=Scope\"")


def jobs_permission(scopes: set[str] | None, app_id: str | None) -> dict:
    """Whether the sign-in can run and schedule pipelines: granted true, false (with the steps) or None (unknown)."""
    from . import pipeline_jobs
    granted = None if scopes is None else bool({EXECUTE_SCOPE, EXECUTE_ALT} & scopes)
    out = {"granted": granted, "scope": EXECUTE_SCOPE, "or": EXECUTE_ALT}
    if granted is False:
        out.update(why=f"Your sign-in does not carry {EXECUTE_SCOPE}, which running and scheduling a pipeline need; Krusgraph "
                       "builds the pipeline and runs or schedules nothing.",
                   entra_steps=entra_steps(EXECUTE_SCOPE, app_id), az=az_permission_line(EXECUTE_SCOPE, app_id),
                   consent_note=CONSENT_NOTE, manual=list(pipeline_jobs.MANUAL))
    return out


CONSENT_NOTE = ("Grant admin consent in the Entra portal (App registrations -> the workload app -> API permissions -> Grant "
                "admin consent): `az ad app permission admin-consent` fails in Cloud Shell.")


def entra_steps(scope: str, app_id: str | None) -> list[str]:
    """The Entra admin centre steps that add one delegated permission to the workload's own app (docs/WORKLOAD-DEV.md)."""
    app = f"{WORKLOAD_APP_NAME}" + (f" (Application (client) ID {app_id})" if app_id else "")
    return [f"Entra admin centre (entra.microsoft.com) → App registrations → All applications → {app}.",
            "API permissions → Add a permission → Microsoft APIs → Power BI Service → Delegated permissions.",
            f"Tick {scope} → Add permissions.",
            "Grant admin consent for your organisation (a Global Administrator or Privileged Role Administrator) → Yes.",
            "Reload the Fabric tab and open the item again, so the next sign-in carries the permission."]


def _consent(kind: str, missing: list[str], app_id: str | None) -> dict:
    label = KINDS[kind]["label"]
    return {"error": f"Your sign-in does not carry {missing[0]}, which the {label.lower()} needs; nothing was created.",
            "kind": "consent", "scope": missing[0], "missing": missing, "entra_steps": entra_steps(missing[0], app_id),
            "hint": f"An administrator adds {', '.join(missing)} to the workload's Entra app and consents; the steps are below."}


def _names(o: dict, chosen: dict, schema: str) -> list[tuple[str, str]]:
    """(item type, name) of every item an output writes; the pipeline writes its three notebooks too."""
    if o["kind"] != "pipeline":
        return [(KINDS[o["kind"]]["type"], o["name"])]
    silver, gold = chosen.get("silver_notebook") or f"silver_{_slug(schema)}", chosen.get("gold_views") or f"gold_{_slug(schema)}"
    return [("DataPipeline", o["name"]), ("Notebook", silver), ("Notebook", gold), ("Notebook", f"{o['name']}_check")]


def _pending(req: dict, typ: str, name: str) -> bool:
    """n197: outputs.json records every item as pending the moment its create is sent (the editor's withPending)."""
    return any(p.get("type") == typ and p.get("name", "").lower() == name.lower() for p in req.get("pending") or [])


def _when(text) -> datetime | None:
    """An ISO 8601 time (the editor's toISOString, Fabric's createdDate) as an aware UTC datetime; None when unreadable."""
    if not isinstance(text, str) or not text.strip():
        return None
    t = text.strip().replace("Z", "+00:00").replace("z", "+00:00")
    m = re.match(r"^(.*T\d{2}:\d{2}:\d{2})(\.\d+)?(.*)$", t)    # at most microseconds: Fabric may send seven digits
    if m and m.group(2):
        t = m.group(1) + m.group(2)[:7] + m.group(3)
    try:
        d = datetime.fromisoformat(t)
    except ValueError:
        return None
    return (d if d.tzinfo else d.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)


def _pending_at(req: dict, typ: str, name: str) -> list[datetime]:
    """n207: the times this item's pending entries were recorded (entries without a readable `at` give none)."""
    return [w for p in req.get("pending") or []
            if p.get("type") == typ and p.get("name", "").lower() == name.lower() and (w := _when(p.get("at")))]


CREATED_KEYS = ("createdDate", "createdDateTime", "createdAt")


def _created_at(item: dict | None) -> datetime | None:
    """n207: the item's creation time when Fabric's listing gives one; None otherwise."""
    for k in CREATED_KEYS:
        w = _when((item or {}).get(k))
        if w:
            return w
    return None


def _adoptable(req: dict, workspace: str, name: str, headers: dict, typ: str) -> bool:
    """n207: whether an existing item that outputs.json does not list may be adopted as built by this Krusgraph item. A pending
    entry alone is not enough: the editor records each step's own names as pending before it sends the step, so a
    colleague's item of the same name would be taken (and its definition updated). It is adopted only when it is pending
    and Krusgraph made it (its description: a create this Krusgraph item sent, finished by Fabric after the wait, n197's
    demo_lh_model4), or Fabric gives its creation time and that is later than the pending entry's `at`. With no creation
    time and no Krusgraph description it is not adopted: Create says what the dry run says, not built by this Krusgraph item."""
    if not _pending(req, typ, name):
        return False
    from .deploy import find_item_by_name
    it = find_item_by_name(workspace, name, headers, (typ,))
    if not it:
        return False
    if "krusgraph" in str(it.get("description") or "").lower():
        return True
    made, sent = _created_at(it), _pending_at(req, typ, name)
    return bool(made and sent and made > min(sent))


def _krusgraph_made(workspace: str, name: str, headers: dict, typ: str) -> dict | None:
    """n179: the existing item of that name and type when its description says Krusgraph made it (every creating tool
    writes "Created by Krusgraph ...", "... generated by Krusgraph ..." or "Krusgraph pipeline ..."), else None."""
    from .deploy import find_item_by_name
    it = find_item_by_name(workspace, name, headers, (typ,))
    return it if it and "krusgraph" in str(it.get("description") or "").lower() else None


def _already_built(o: dict, chosen: dict, req: dict, workspace: str, headers: dict, ours: set[str]) -> list[dict] | None:
    """n179, Create with skip_built: the output's items when every one of them is already in the workspace and was built by
    this Krusgraph item (outputs.json) or carries Krusgraph's description (a Create whose answer the browser lost, 9 November
    2026); None when anything is missing, so the tool is called. Nothing is written for an output found built. n180:
    whether those items were built from this plan is the caller's question (recorded_mark, same_plan)."""
    from . import server as S
    found = []
    for typ, name in _names(o, chosen, req["schema"]):
        existing = S._find_item(workspace, name, headers, typ)
        if not existing:
            return None
        adopted = existing not in ours and _adoptable(req, workspace, name, headers, typ)   # n207: never a colleague's
        if existing not in ours and not adopted and not _krusgraph_made(workspace, name, headers, typ):
            return None                                            # someone else's: _ownership refuses it as before
        found.append({"type": typ, "id": existing, "name": name, "workspace": workspace, "output": o["kind"],
                      **({"adopted": True} if adopted else {})})
    return found


def existing_decision(o: dict, chosen: dict, req: dict, workspace: str, headers: dict, ours: set[str], mark: dict, listed,
                      dry_run: bool) -> dict | None:
    """n209: the one decision the dry run and Create (skip_built) both take for an output whose items are all in the
    workspace and were built by Krusgraph (this Krusgraph item's outputs.json, a pending item Fabric finished, or Krusgraph's
    description, which another Krusgraph item's Create also writes). None when Create would call the tool (nothing
    there, or an item someone else made: _ownership refuses it, n207). Otherwise {outcome, card, adopted}: built from this
    plan -> already built, skipped; built from another plan or plan unknown -> the person chooses (nothing written)."""
    kind = o["kind"]
    done = _already_built(o, chosen, req, workspace, headers, ours)
    if done is None:
        return None
    marks = [recorded_mark(c["id"], req, listed()) or (mark if c.get("adopted") else None) for c in done]
    counts = existing_counts(kind, done, workspace, headers)
    if all(same_plan(m, mark) for m in marks):                    # built from this plan: as n179 showed it
        adopted = [c for c in done if c.pop("adopted", False)]
        done = [{**c, "plan": mark} for c in done]
        note = ("Already built from this plan; Create will skip it." if dry_run else
                "Fabric finished it after the wait; it is kept as built by this Krusgraph item, and nothing was written "
                "again." if adopted else
                "Already built from this plan by an earlier Create; nothing was written again.")
        ours.update(c["id"] for c in done)
        return {"outcome": "already_built", "adopted": adopted,
                "card": {"would": "create", "created": done, "already_built": True, "existing": counts,
                         "answer": {"dry_run": dry_run, "already_built": True, "note": note,
                                    **({"adopted": len(adopted)} if adopted else {})}}}
    was = next((m for m in marks if m and not same_plan(m, mark)), None)   # n180: another plan, or none recorded
    bf = built_from(was, mark)
    mine = {c["id"] for c in req.get("created") or []}
    if KINDS[kind]["updates"] and done and all(c["id"] in mine for c in done):
        # ED2 (the founder's editor test of 21 November 2026: "already built ... Choose a new name to make another one"): this
        # item built it (outputs.json) and the plan changed, so Create updates it in place and says "updated"; no
        # question and no new name. An item another Model or a person made is still never written (_ownership).
        for c in done:
            c.pop("adopted", None)
        return {"outcome": "update_in_place", "adopted": [], "proceed": True,
                "card": {"built_from": {**bf, "update_in_place": True}, "existing": counts}}
    choices = ["update", "new_name"] if KINDS[kind]["updates"] else ["new_name"]
    for c in done:
        c.pop("adopted", None)
    return {"outcome": "built_from_" + bf["status"], "adopted": [],
            "card": {"would": "update" if KINDS[kind]["updates"] else "create", "built_from": bf, "existing_items": done,
                     "existing": counts, "choices": choices,
                     "answer": {"dry_run": dry_run, "plan_differs": True,
                                "note": f"{KINDS[kind]['label']} {o['name']} was {bf['words']}; nothing was written. "
                                        + ("Update it (a dry run first) or choose a new name." if "update" in choices
                                           else "A report is never updated in place: choose a new name.")}}}


DECISION_WORDS = {
    "skip": ("Already built from this plan; Create will skip it.", "Already built from this plan; nothing was written again."),
    "create": ("Create will create it.", "Created."),
    "update": ("Create will update it in place.", "Updated in place."),
}


def decision_of(card: dict) -> dict:
    """n209: what Create does (or did) for one card, in one word and one sentence, the same for the dry run and Create:
    skip (already built from this plan), choose (built from another plan or plan unknown: nothing is written until the
    person picks Update or a new name), refuse (an item someone else made, n207; a report never updated; a missing
    permission), error (the tool's own error), update (Create writes into the existing item), create."""
    dry = bool(card.get("dry_run"))
    if card.get("refusal"):
        r = card["refusal"]
        return {"action": "refuse", "words": " ".join(x for x in (r.get("error"), r.get("hint")) if x)}
    if card.get("already_built"):
        return {"action": "skip", "words": DECISION_WORDS["skip"][0 if dry else 1]}
    if card.get("built_from") and card.get("choices"):
        what = ("Update (a dry run first) or a new name" if "update" in card["choices"] else "a new name")
        lead = "Create writes nothing and asks" if dry else "Nothing was written; choose"
        return {"action": "choose", "words": f"{card['built_from']['words'][:1].upper()}{card['built_from']['words'][1:]}. {lead}: {what}."}
    a = card.get("answer") or {}
    if a.get("error"):
        return {"action": "error", "words": " ".join(x for x in (a.get("error"), a.get("hint")) if x)}
    action = "update" if card.get("would") == "update" else "create"
    words = DECISION_WORDS[action][0 if dry else 1]
    if action == "update" and (card.get("built_from") or {}).get("update_in_place"):   # ED2: said once, why it is updated
        words = (words[:-1] + " (this item built it from an older plan).")
    return {"action": action, "words": words}


def _ownership(o: dict, chosen: dict, req: dict, workspace: str, headers: dict, ours: set[str]) -> tuple[str, dict | None, dict]:
    """("create" or "update", a refusal or None, {name: existing id}). The Model updates only items it built itself
    (outputs.json's created ids, and those this build created); an item of that name made by anyone else is refused, and
    a report is never updated (create_report adds one item and never updates it)."""
    from . import server as S
    found, would = {}, "create"
    names = _names(o, chosen, req["schema"])
    for typ, name in names:
        existing = S._find_item(workspace, name, headers, typ)
        if not existing:
            continue
        found[name] = existing
        if existing not in ours and _adoptable(req, workspace, name, headers, typ):   # n197/n207: sent by this Krusgraph item, finished later
            ours.add(existing)
        if existing not in ours:
            return would, {"error": f"{typ} {name!r} already exists in this workspace and was not built by this Krusgraph item; "
                                    "nothing was written.", "kind": "already_exists", "existing": {"type": typ, "id": existing, "name": name},
                           "hint": "Choose another name. The Krusgraph item updates only the items it built itself (outputs.json)."}, found
        if not KINDS[o["kind"]]["updates"]:
            return would, {"error": f"{name!r} was built by this Krusgraph item, and a {KINDS[o['kind']]['label'].lower()} is never updated in place; "
                                    "nothing was written.", "kind": "already_exists", "existing": {"type": typ, "id": existing, "name": name},
                           "hint": "Choose a new name to create another one."}, found
        if (typ, name) == names[0]:
            # n184 (the founder's live Create, 9 November 2026): only the output's own item decides "updated". The pipeline
            # also rewrites its notebooks, and the silver and gold notebooks this same Create made a moment earlier exist,
            # which made a pipeline that did not exist say "updated".
            would = "update"
    return would, None, found


# ------------------------------------------------------------------ n180: the plan each output was built from --------
# The founder's re-run of 9 November 2026, 12:14: items built that morning from schema "Shop" with 6 links were shown as
# "already built" for a plan on "shop" with 7 links. Now every item a Create writes carries the plan it was built from,
# in outputs.json (created[].plan) and in its Fabric description (the marker below), and "already built" means built
# from this plan. An item built from another plan, or by Krusgraph before plans were recorded, gets a card with two
# choices: Update (dry run first; only where the tool updates in place) or a new name. Nothing is written for it.
# LFD6: apply_change adds the change list the item now holds, as a count and a digest of its ids in order:
# "[Krusgraph plan plan-…, schema shop (sha256:…), 7 links, 2 changes (sha256:…)]". A mark without that part (every mark
# written before LFD6) reads as zero changes (change_apply.changes_of).
MARK = re.compile(r"\[Krusgraph plan (plan-[0-9a-f]+), schema (.+?) \((sha256:[0-9a-f]+)\), (\d+) links?"
                  r"(?:, (\d+) changes? \((sha256:[0-9a-f]+)\))?\]")
DESCRIPTION_LIMIT = 256


def plan_mark(rv: dict, p, schema: str) -> dict:
    """What an output is built from: the review's plan id and schema fingerprint, the exact schema name and the number
    of links left after the review (its rejections taken out)."""
    return {"plan_id": rv.get("plan_id"), "schema_fingerprint": rv.get("schema_fingerprint"), "schema": schema,
            "links": len(p.relationships)}


def mark_text(mark: dict) -> str:
    n = mark["links"]
    k = int(mark.get("changes") or 0)                       # LFD6: only a mark apply_change writes carries changes
    tail = f", {k} change{'' if k == 1 else 's'} ({mark['changes_digest']})" if k and mark.get("changes_digest") else ""
    return (f"[Krusgraph plan {mark['plan_id']}, schema {mark['schema']} ({mark['schema_fingerprint']}), "
            f"{n} link{'' if n == 1 else 's'}{tail}]")


def mark_of_description(text) -> dict | None:
    m = MARK.search(str(text or ""))
    if not m:
        return None
    out = {"plan_id": m.group(1), "schema": m.group(2), "schema_fingerprint": m.group(3), "links": int(m.group(4))}
    if m.group(5):                                          # LFD6: the change list, when apply_change wrote one
        out.update(changes=int(m.group(5)), changes_digest=m.group(6))
    return out


def with_mark(description, mark: dict) -> str:
    """The item's description with the plan marker at its end (an older marker replaced), at most 256 characters."""
    tag = mark_text(mark)
    base = MARK.sub("", str(description or "")).strip()
    room = DESCRIPTION_LIMIT - len(tag) - 1
    if room <= 0:
        return tag[:DESCRIPTION_LIMIT]
    base = base if len(base) <= room else base[:max(room - 1, 0)].rstrip() + "…"
    return f"{base} {tag}" if base else tag


def same_plan(was: dict | None, now: dict) -> bool:
    if not was:
        return False
    return all(was.get(k) == now.get(k) for k in ("plan_id", "schema_fingerprint", "schema", "links"))


def _plan_words(m: dict) -> str:
    n = m.get("links")
    return f"schema {m.get('schema')}, {n} link{'' if n == 1 else 's'}"


def built_from(was: dict | None, now: dict) -> dict:
    """The card's line: built from a different plan (schema Shop, 6 links; now shop, 7 links), or plan unknown."""
    if was:
        words = f"built from a different plan ({_plan_words(was)}; now {now.get('schema')}, {now.get('links')} links)"
        return {"status": "different", "was": was, "now": now, "words": words}
    return {"status": "unknown", "was": None, "now": now,
            "words": f"built by Krusgraph, plan unknown (now {now.get('schema')}, {now.get('links')} links)"}


def _items_of(workspace: str, headers: dict) -> dict[str, dict]:
    """{id: item} of the workspace's items (one listing, the request's own when it has one: n222), for the descriptions."""
    return {it.get("id"): it for it in _list_items(workspace, headers)}


def recorded_mark(item_id: str, req: dict, listed: dict[str, dict]) -> dict | None:
    """The plan an existing item was built from: outputs.json's created[].plan, else its description's marker."""
    for c in req["created"]:
        if c.get("id") == item_id and isinstance(c.get("plan"), dict) and c["plan"].get("plan_id"):
            return c["plan"]
    return mark_of_description((listed.get(item_id) or {}).get("description"))


def mark_items(workspace: str, headers: dict, items: list[dict], mark: dict) -> int:
    """Write the plan marker into each created item's description (PATCH /workspaces/{ws}/items/{id}). Best effort: the
    item stands either way and outputs.json holds the plan too; a failure is logged, never raised."""
    from .deploy import FABRIC, send
    done = 0
    try:
        listed = _items_of(workspace, headers)
    except Exception as exc:  # noqa: BLE001
        log("plan_mark", outcome="list_failed", error=type(exc).__name__)
        return 0
    for c in items:
        try:
            desc = with_mark((listed.get(c["id"]) or {}).get("description"), mark)
            r = send("patch", f"{FABRIC}/v1/workspaces/{workspace}/items/{c['id']}", headers, write=True,
                     json={"description": desc}, timeout=30)
            if getattr(r, "status_code", 200) < 400:
                done += 1
            else:
                log("plan_mark", outcome="patch_failed", status=r.status_code, type=c.get("type"))
        except Exception as exc:  # noqa: BLE001
            log("plan_mark", outcome="patch_failed", error=type(exc).__name__, type=c.get("type"))
    return done


_VIEW = re.compile(r"CREATE\s+OR\s+(?:REPLACE|ALTER)\s+(?:MATERIALIZED\s+LAKE\s+)?VIEW", re.I)


def _notebook_counts(parts: dict[str, str]) -> dict:
    from .notebook import parse
    cells, code = 0, ""
    for path, text in parts.items():
        if path.endswith(".ipynb"):
            nb = json.loads(text)
            for c in nb.get("cells", []):
                cells += 1
                src = c.get("source", "")
                code += "".join(src) if isinstance(src, list) else str(src)
        elif path.endswith(".py"):
            got = parse(text)
            cells += len(got)
            code += "\n".join(t for _, t in got)
    out = {"cells": cells} if cells else {}
    views = len(_VIEW.findall(code))
    if views:
        out["views"] = views
    return out


def _report_counts(parts: dict[str, str]) -> dict:
    pages = sum(1 for p in parts if re.fullmatch(r"definition/pages/[^/]+/page\.json", p))
    visuals = sum(1 for p in parts if re.fullmatch(r"definition/pages/[^/]+/visuals/[^/]+/visual\.json", p))
    if not pages and "report.json" in parts:                      # the older PBIR-Legacy layout
        sections = json.loads(parts["report.json"]).get("sections", [])
        pages, visuals = len(sections), sum(len(s.get("visualContainers", [])) for s in sections)
    return {k: v for k, v in (("pages", pages), ("visuals", visuals)) if v}


def _model_counts(parts: dict[str, str]) -> dict:
    tables = sum(1 for p in parts if re.fullmatch(r"definition/tables/[^/]+\.tmdl", p))
    rels = len(re.findall(r"^relationship\s", parts.get("definition/relationships.tmdl", ""), re.M))
    return {k: v for k, v in (("tables", tables), ("relationships", rels)) if v}


def _agent_counts(workspace: str, agent_id: str, headers: dict) -> dict:
    """The data agent's data sources and example questions, from its staging configuration (two or three reads)."""
    from .deploy import FABRIC, send
    stage = f"{FABRIC}/v1/workspaces/{workspace}/dataAgents/{agent_id}/staging"
    r = send("get", f"{stage}/datasources", headers, write=False, timeout=30)
    r.raise_for_status()
    sources = r.json().get("value", [])
    questions = 0
    for d in sources[:5]:
        q = send("get", f"{stage}/datasources/{d.get('id')}/fewshots", headers, write=False, timeout=30)
        q.raise_for_status()
        questions += len(q.json().get("value", []))
    return {k: v for k, v in (("data_sources", len(sources)), ("questions", questions)) if v}


def existing_counts(kind: str, items: list[dict], workspace: str, headers: dict) -> dict:
    """n180: what an existing item holds, read from its definition where that is one cheap read (a notebook's cells and
    views, a report's pages and visuals, a model's tables and relationships, a data agent's example questions). Only
    what was read and found is returned: an empty answer means show no counts, never zero."""
    from .lineage import rest_definition_parts
    first = next((c for c in items if c.get("output", kind) == kind and c["type"] == KINDS[kind]["type"]), None)
    if first is None or kind in ("pipeline", "graphql", "ontology", "rayfin_app"):
        return {}
    try:
        if kind == "data_agent":
            return _agent_counts(workspace, first["id"], headers)
        fmt = "TMDL" if kind == "semantic_model" else None
        parts = rest_definition_parts(workspace, "items", first["id"], headers, fmt)
        if kind in ("silver_notebook", "gold_views"):
            return _notebook_counts(parts)
        if kind == "report":
            return _report_counts(parts)
        return _model_counts(parts)
    except Exception as exc:  # noqa: BLE001 — no counts rather than wrong ones
        log("existing_counts", output=kind, outcome="unread", error=type(exc).__name__)
        return {}


def confirm_token(kind: str, mark: dict, ids: list[str]) -> str:
    """What the Update's dry run hands the editor and its Create must send back: the update is written only for the plan
    and the items that dry run showed."""
    import hashlib
    raw = json.dumps([kind, mark.get("plan_id"), mark.get("schema"), mark.get("links"), sorted(ids)])
    return "upd-" + hashlib.sha256(raw.encode()).hexdigest()[:16]


# ------------------------------------------------------------------ n180 addition 4: one refresh of a new model -------
# The founder's report of 9 November 2026, 12:40 CET showed "Error fetching data" on every visual until the new semantic
# model was refreshed by hand. Now Create refreshes a semantic model it has just created, once, and waits for it before
# the report is built on it. Power BI REST, read 9 November 2026:
#   Datasets - Refresh Dataset In Group, learn.microsoft.com/rest/api/power-bi/datasets/refresh-dataset-in-group
#     POST https://api.powerbi.com/v1.0/myorg/groups/{groupId}/datasets/{datasetId}/refreshes, body {notifyOption},
#     202 Accepted with x-ms-request-id and Location; Required Scope Dataset.ReadWrite.All; shared capacities allow
#     eight refreshes a day.
#   Datasets - Get Refresh History In Group, learn.microsoft.com/rest/api/power-bi/datasets/get-refresh-history-in-group
#     GET .../refreshes?$top=1; status Unknown (in progress), Completed, Failed (serviceExceptionJson holds the error
#     code) or Disabled; Required Scope Dataset.ReadWrite.All or Dataset.Read.All.
# The workspace id is the group id and the semantic model's id the dataset id. The token is the signed-in user's, for
# the Power BI audience (on-behalf-of, Tokens.powerbi). Only a model this request created is refreshed: never one that
# was updated, found built, or named by the person.
POWERBI = "https://api.powerbi.com/v1.0/myorg"
POWERBI_SCOPE = "https://analysis.windows.net/powerbi/api/.default"
REFRESH_SCOPE = "Dataset.ReadWrite.All"
REFRESH_POLL_SECONDS = 5
REFRESH_MAX_POLLS = 24                                             # two minutes; five times that in a background operation (n197)
REFRESH_STEP = "Refresh the model once (framing)"
REFRESH_PLANNED = "Create refreshes the model once; nothing else is run or scheduled."


def _refresh_reason(entry: dict) -> str:
    raw = entry.get("serviceExceptionJson") or ""
    try:
        code = json.loads(raw).get("errorCode") if raw else None
    except (ValueError, AttributeError):
        code = None
    return code or raw or f"status {entry.get('status')}"


def refresh_new_model(workspace: str, model_id: str, scopes: set[str] | None, app_id: str | None) -> dict:
    """One refresh of a semantic model this Create has just made, waited for within REFRESH_MAX_POLLS. The answer is the
    card's `refresh`: status refreshed, refreshing (still running when the wait ended), failed (with Fabric's reason) or
    not_run (the permission is missing: which one, and the Entra steps)."""
    from . import server as S
    from .deploy import send
    started = time.monotonic()

    def done(out: dict) -> dict:
        log("model_refresh", outcome=out["status"], seconds=round(time.monotonic() - started, 1))
        return out

    def no_consent(why: str) -> dict:
        return done({"status": "not_run", "reason": why, "scope": REFRESH_SCOPE, "entra_steps": entra_steps(REFRESH_SCOPE, app_id),
                     "hint": f"An administrator adds {REFRESH_SCOPE} to the workload's Entra app and consents; until then refresh "
                             "the model once in the Fabric portal before opening the report."})
    if scopes is not None and REFRESH_SCOPE not in scopes:
        return no_consent(f"Your sign-in does not carry {REFRESH_SCOPE}, which refreshing a semantic model needs.")
    w = S._WORKLOAD_TOKENS.get()
    if w is None or not hasattr(w, "powerbi"):
        return done({"status": "not_run", "reason": "no Power BI sign-in in this request"})
    try:
        headers = {"Authorization": f"Bearer {w.powerbi()}", "Content-Type": "application/json"}
        base = f"{POWERBI}/groups/{workspace}/datasets/{model_id}/refreshes"
        r = send("post", base, headers, write=True, json={"notifyOption": "NoNotification"}, timeout=30)
        status = getattr(r, "status_code", 0)
        if status in (401, 403):
            return no_consent(f"Power BI refused the refresh (HTTP {status}); it needs {REFRESH_SCOPE}.")
        if status >= 400:
            return done({"status": "failed", "reason": f"Power BI answered HTTP {status} to the refresh request"})
        request_id = (getattr(r, "headers", {}) or {}).get("x-ms-request-id")
        from . import operations                                   # n197: in the background nobody waits: ten minutes
        for _ in range(REFRESH_MAX_POLLS * (5 if operations.current() is not None else 1)):
            if REFRESH_POLL_SECONDS:
                time.sleep(REFRESH_POLL_SECONDS)
            h = send("get", base + "?$top=1", headers, write=False, timeout=30)
            if getattr(h, "status_code", 0) >= 400:
                continue
            entries = (h.json() or {}).get("value") or []
            entry = next((e for e in entries if not request_id or e.get("requestId") == request_id), None)
            if not entry or entry.get("status") == "Unknown":
                continue
            if entry.get("status") == "Completed":
                return done({"status": "refreshed"})
            return done({"status": "failed", "reason": _refresh_reason(entry)})
        return done({"status": "refreshing", "reason": "still running in Fabric when Krusgraph stopped waiting"})
    except Exception as exc:  # noqa: BLE001 — the model stands; the card says the refresh did not happen
        return done({"status": "failed", "reason": type(exc).__name__})


RUN_STEP = "Run the pipeline once in Fabric (Run) to fill the silver tables and the gold views."


# n184: the steps on a card are plain words. A tool's name means nothing to the person in Fabric ("Run
# create_silver_notebook's notebook first"); a sentence about another tool is left out.
TOOL_NAME = re.compile(r"\b(?:create|export|compare|describe|validate|plan|query)_[a-z_]+\b|\b[a-z]+(?:_[a-z]+)+_draft\b")
REPORT_REFRESH_STEP = "If the model was just created, refresh it once"


def plain_steps(steps: list[str], chosen: dict) -> list[str]:
    """The steps of a card without tool names: the silver notebook's step names the notebook this Create builds."""
    silver = chosen.get("silver_notebook")
    out = []
    for step in steps:
        step = step.replace("Run create_silver_notebook's notebook first", f"Run {silver} first" if silver else "Run the silver notebook first")
        if TOOL_NAME.search(step):
            continue
        out.append(step)
    return out


def _portal_steps(kind: str, a: dict, chosen: dict | None = None, built: dict | None = None, jobs: dict | None = None) -> list[str]:
    """What is still to do, as the tool's own answer says it, in plain words (plain_steps). The report's "refresh it once"
    stays only when this Create's model was not refreshed (failed, or skipped for want of a permission): a model Create
    refreshed, or one that existed before, needs no such step on the report's card."""
    chosen = chosen or {}
    if kind == "report":
        model = (built or {}).get("semantic_model") or {}
        status = (model.get("refresh") or {}).get("status")
        steps = [x for x in (a.get("after_creation") or []) if not (x.startswith(REPORT_REFRESH_STEP) and status not in ("failed", "not_run"))]
        return plain_steps(steps, chosen)
    if kind in ("semantic_model", "ontology"):
        return plain_steps(list(a.get("after_creation") or []), chosen)
    if kind in ("silver_notebook", "gold_views"):
        if chosen.get("pipeline") and (jobs or {}).get("run_once"):   # n197: run by this Create's pipeline, not "Run all"
            return [f"It runs in {chosen['pipeline']}: Create started one run of it (Run once); follow it on the pipeline's card."]
        return plain_steps(list(a.get("run") or []), chosen)
    if kind == "pipeline":                                         # n185: what Run once and Schedule did not do already
        res = a.get("result") or {}
        run = res.get("run") or {}
        # W1 (the founder's Create of 23 November 2026): a run Fabric accepted (it has a run id) but whose first read did not
        # answer (Unknown) was started all the same: no "Run the pipeline once" beside "follow the run"
        ran = run.get("status") in ("Running", "Succeeded") or (run.get("status") == "Unknown" and bool(run.get("run_id")))
        scheduled = (res.get("schedule") or {}).get("status") == "Succeeded"
        if not ran and not scheduled:
            return [RUN_STEP, NO_SCHEDULE_LINE]
        return ([] if ran else [RUN_STEP]) + ([] if scheduled else [NO_SCHEDULE_LINE])
    if kind == "data_agent":                                       # n185: Publish and Copilot left to do, if any
        from . import agent_publish
        steps = ["Open the agent in Fabric: its data source, selected tables and example queries are under its staging configuration."]
        if not (a.get("result") or {}).get("published"):
            steps.append(agent_publish.FABRIC_STEP)
        return steps
    return list(a.get("portal_steps") or [])


# ED2: Run once is the editor's default (the first Create gives filled tables); no schedule stays the default, said in
# one line with how to add one.
NO_SCHEDULE_LINE = "No schedule: tick Schedule on the Choose step (daily or every few hours), or add one on the pipeline in Fabric."


def chosen_jobs(req: dict) -> dict:
    """The pipeline's Run once and Schedule as chosen in this build ({} without a pipeline)."""
    return next(((o.get("jobs") or {}) for o in req["outputs"] if o["kind"] == "pipeline"), {})


def agent_card(o: dict, answer: dict, jobs: dict, after_run: dict | None, dry_run: bool, workspace: str, headers: dict,
               scopes: set[str] | None) -> dict:
    """The data agent card's `agent`: the layer it reads, its examples' validation, and Publish / Copilot: what Create
    will do (dry run) or did, and why not when it did not."""
    from . import agent_publish
    from .deploy import send
    opts = o.get("agent") or {"layer": "silver", "publish": False, "copilot": False}
    res = answer.get("result") or {}
    sel = res.get("selection") or {}
    out = {"layer": opts["layer"], "layer_words": answer.get("layer"), "publish": opts["publish"], "copilot": opts["copilot"],
           "where_examples": ("Krusgraph's example questions are the agent's example queries (Example queries pane, per data source): "
                              "Fabric uses them to answer. The chat's suggested questions are Fabric's own; no documented API sets them.")}
    if sel:
        out["selection"] = {k: sel.get(k) for k in ("layer", "schema", "selected", "deselected", "one_layer", "words")}
    if res.get("examples"):
        out["examples"] = res["examples"]
    # n209: with Run once ticked (or the editor's after_run call), the examples are reported only after the run succeeded
    run_once = bool(jobs.get("run_once")) or after_run is not None
    run_status = (after_run or {}).get("status")
    if not dry_run and res.get("examples") and run_once and run_status != "Succeeded":
        # n197: Fabric checks each example query against the tables the agent reads, and the pipeline's run is writing the
        # silver tables now ("Failed to connect to server ...datawarehouse...", 10 November 2026): not checked yet.
        # n209: a run that ended without success leaves them not checked too (and nothing is published: decide)
        ended = run_status not in (None, "Running", "NotStarted", "Unknown")
        out["examples"] = {"status": "not_checked", "count": res["examples"].get("count"),
                           "words": RUN_NOT_OK_WORDS.format(status=str(run_status).lower()) if ended else NOT_CHECKED_WORDS}
    elif not dry_run and res.get("examples") and res.get("id") and res.get("datasource_id"):
        # n209: after the run succeeded, or without Run once: a failure to connect is sent once more, never "invalid"
        out["examples"] = recheck_examples(workspace, res["id"], res["datasource_id"], res.get("examples") or {}, headers)
    if not dry_run and out.get("examples") is not res.get("examples") and isinstance(answer.get("result"), dict):
        answer["result"]["examples"] = out["examples"]             # n209: the tool's answer says the same as the card

    def http(method, url, **kw):
        return send(method, url, headers, write=method != "get", timeout=30, **kw)
    if dry_run:
        out["words"] = ([agent_publish.publish_words(o["name"])] if opts["publish"] else
                        ["Create leaves the agent a draft only you see: tick Publish the agent in Fabric to publish it."])
        if opts["publish"] and jobs.get("run_once"):
            out["words"].append("It is published after the pipeline's run has succeeded.")
        if opts["copilot"]:
            out["words"].append(agent_publish.copilot_words(o["name"]))
            out["copilot_preflight"] = agent_publish.copilot_preflight(http, workspace, scopes)
        return out
    d = agent_publish.decide(opts["publish"], sel.get("one_layer") if sel else None, run_once, run_status)
    out["decision"] = d
    out["published"] = False
    agent_id = res.get("id")
    if d["publish"] and agent_id:
        r = http("post", f"{FABRIC_API}/v1/workspaces/{workspace}/dataAgents/{agent_id}/staging/publish",
                 json={"publishedDescription": agent_publish.DESCRIPTION.format(source=o["name"])})
        status = getattr(r, "status_code", 0)
        if status < 400:
            out["published"] = True
            out["words"] = [f"Published {o['name']} in Fabric: people with access to the workspace can use it."]
        else:
            out["decision"] = {"publish": False, "state": "draft",
                               "why": f"Fabric refused to publish (HTTP {status}); it stays a draft. Publish it in Fabric (Publish)."}
    if not out["published"]:
        out["words"] = [out["decision"]["why"]]
    if opts["copilot"]:
        out["copilot_preflight"] = agent_publish.copilot_preflight(http, workspace, scopes)
        out["copilot_step"] = agent_publish.COPILOT_STEP
    log("agent_publish", state="published" if out["published"] else out["decision"]["state"], copilot=opts["copilot"])
    return out


FABRIC_API = "https://api.fabric.microsoft.com"
NOT_CHECKED_WORDS = ("Example queries: not checked yet. Fabric checks them against the tables the agent reads, which the "
                     "pipeline's run is writing now; Krusgraph checks them when the run has succeeded.")
RUN_NOT_OK_WORDS = ("Example queries: not checked yet. The pipeline's run {status}, so the tables the agent reads may not be "
                    "written; Krusgraph checks the examples only after a run that succeeded, and published nothing.")
CONNECT_WORDS = ("Example queries: {n} not checked yet. Fabric could not connect to the tables the agent reads ({reason}); "
                 "Krusgraph sent them once more and Fabric still could not connect. This says nothing about the queries "
                 "themselves: Fabric checks them again when they are opened in the agent's Example queries pane.")
_CONNECT = re.compile(r"connect|network|timeout|unavailable|transport", re.I)
RECHECK_WAITS = (5, 5, 10, 10)                                     # seconds, at most thirty in all


def _connect_failures(examples: dict) -> list[dict]:
    """The examples Fabric marked Invalid only because it could not connect (the _CONNECT reasons)."""
    return [x for x in examples.get("invalid_examples") or [] if _CONNECT.search(str(x.get("reason") or ""))]


def _not_checked(examples: dict, failed: list[dict]) -> dict:
    """n209: the examples with those Fabric could not connect for moved out of Invalid into "not checked yet", with
    Fabric's reason in words. Only a real query error stays invalid."""
    qs = {x.get("question") for x in failed}
    real = [x for x in examples.get("invalid_examples") or [] if x.get("question") not in qs]
    reason = next((str(x["reason"]) for x in failed if x.get("reason")), "could not connect")
    return {**examples, "invalid": len(real), "invalid_examples": real, "not_checked": len(failed),
            "not_checked_examples": [{"question": x.get("question"), "reason": str(x.get("reason") or reason)} for x in failed],
            "not_checked_words": CONNECT_WORDS.format(n=len(failed), reason=reason)}


def recheck_examples(workspace: str, agent_id: str, ds_id: str, examples: dict, headers: dict, sleep=time.sleep) -> dict:
    """n197: an example Fabric marked Invalid because it could not connect (the run was still writing the tables) is
    sent once more (its query written again, which makes Fabric validate it again), then the status is read until none
    is Validating, for at most RECHECK_WAITS. Any other reason stands: a query that is wrong is not retried.
    n209: sent once more exactly once; an example that still could not connect, or whose second sending (or the reading
    after it) failed, reads "not checked yet" with Fabric's reason, never invalid."""
    from . import data_agent
    from .deploy import send
    stage = f"{FABRIC_API}/v1/workspaces/{workspace}/dataAgents/{agent_id}/staging"
    url = f"{stage}/datasources/{ds_id}/fewshots"
    bad = _connect_failures(examples)
    if not bad:
        return examples

    class _Http:                                                   # data_agent's helpers call requests.get(url, headers=..)
        @staticmethod
        def get(u, headers=None, timeout=60):
            return send("get", u, headers, write=False, timeout=timeout)
    try:
        rows = send("get", url, headers, write=False, timeout=60).json().get("value", [])
        for row in rows:
            if any(row.get("question") == b.get("question") for b in bad):
                send("patch", f"{url}/{row['id']}", headers, write=True, json={"query": row.get("query")}, timeout=60)
    except Exception as exc:  # noqa: BLE001 — n209: the first reading stands, those that could not connect not checked yet
        log("agent_examples", outcome="recheck_failed", error=type(exc).__name__)
        return _not_checked(examples, bad)
    questions = [r.get("question") for r in rows]
    now = examples
    for wait in RECHECK_WAITS:
        sleep(wait)
        now = data_agent.example_status(_Http, headers, url, questions)
        if now.get("status") != "read" or not now.get("validating"):
            break
    if now.get("status") != "read":                                # n209: not read after the second try: as first read
        now = _not_checked(examples, bad)
    elif _connect_failures(now):                                   # n209: still could not connect: not checked yet
        now = _not_checked(now, _connect_failures(now))
    now = {**now, "rechecked": len(bad)}
    log("agent_examples", outcome="rechecked", invalid=now.get("invalid"), not_checked=now.get("not_checked", 0), rechecked=len(bad))
    return now


def _jobs_card(o: dict, answer: dict, permission: dict, dry_run: bool) -> dict:
    """The pipeline card's `jobs`: what was asked, the permission, the dry run's sentences, and after Create the run
    (started; the editor reads on) and the schedule (created or updated, its id and next run)."""
    from . import pipeline_jobs
    jobs = o.get("jobs") or {}
    run_once, spec = bool(jobs.get("run_once")), jobs.get("schedule")
    out = {"run_once": run_once, "schedule": spec, "permission": permission}
    if not (run_once or spec):
        out["words"] = ["Create does not run it: Run once is off. " + NO_SCHEDULE_LINE]
        return out
    if permission["granted"] is False:
        out["words"] = ["Neither runs: " + permission["why"]]
        return out
    out["words"] = pipeline_jobs.describe(o["name"], run_once, spec) + ([] if spec else [NO_SCHEDULE_LINE])
    res = answer.get("result") or {}
    if not dry_run:
        if "run" in res:
            out["run"] = res["run"]
        if "schedule" in res:
            out["schedule_result"] = res["schedule"]
    return out


def _jobs_on_built(o: dict, done: list[dict], permission: dict, dry_run: bool, workspace: str, headers: dict,
                   schedule_ids: list[str]) -> dict:
    """n197: a pipeline already built from this plan is not written again, but Run once and Schedule, when ticked, still
    run it once and set its schedule (the founder's Create of 10 November 2026 skipped the built pipeline, and Next said
    it had not run). The dry run says the same words it says for a new pipeline."""
    from . import pipeline_jobs
    from .deploy import send
    jobs = o.get("jobs") or {}
    pipe = next((c for c in done if c["type"] == "DataPipeline"), None)
    if dry_run or not pipe or not (jobs.get("run_once") or jobs.get("schedule")) or permission["granted"] is False:
        return _jobs_card(o, {}, permission, dry_run)

    def http(method, url, **kw):
        return send(method, url, {**headers, "Content-Type": "application/json"}, write=method != "get", timeout=30, **kw)
    try:
        res = pipeline_jobs.apply(http, workspace, pipe["id"], o["name"], bool(jobs.get("run_once")), jobs.get("schedule"),
                                  ours=schedule_ids, wait_seconds=0)
    except Exception as exc:  # noqa: BLE001 — said on the card, the pipeline stands
        res = {"run": {"status": "NotStarted", "why": f"Krusgraph could not start the run ({type(exc).__name__})"}}
    return _jobs_card(o, {"result": res}, permission, False)


def _created_ids(kind: str, a: dict, chosen: dict, workspace: str, o: dict, req: dict) -> list[dict]:
    """The items the tool's answer says were created, with their ids; nothing the answer does not hold."""
    res = a.get("result") or {}
    typ = KINDS[kind]["type"]
    if kind == "pipeline":
        out = []
        for t, n in _names(o, chosen, req["schema"]):
            r = res.get(n) or {}
            if r.get("status") == "Succeeded" and r.get("id"):
                out.append({"type": t, "id": r["id"], "name": n, "workspace": workspace, "output": kind})
        return out
    if kind == "data_agent":
        rid = res.get("id") or res.get("agent_id")
        if not (res.get("status") == "Succeeded" and rid):
            return []
        item = {"type": typ, "id": rid, "name": o["name"], "workspace": workspace, "output": kind}
        lay = agent_layer({"answer": a})                           # W4: outputs.json keeps what the agent reads
        item["reads"] = ({"layer": lay["layer"], "schema": lay["schema"], "fallback": lay["fallback"]} if lay else
                         {"layer": "source", "schema": req["schema"]})
        return [item]
    if res.get("status") == "Succeeded" and res.get("id"):
        return [{"type": typ, "id": res["id"], "name": o["name"], "workspace": workspace, "output": kind}]
    return []


def _report_on_draft(model_answer: dict, model_name: str, name: str) -> dict:
    """create_report's dry run for a report on the semantic model this same build makes: the visuals are drawn from that
    model's TMDL in the dry run (report.definition_parts, as create_report draws them from the model it reads)."""
    from . import model_compare as _mc, report as _report, server as S
    parts = model_answer.get("parts") or {}
    drawn = _report.definition_parts(_mc.from_tmdl(parts), "<the semantic model's id, filled in when it is created>",
                                     model_name=model_name)
    rep = {"name": name, "pages": drawn.get("pages", 1), "visuals": drawn["visuals"],
           "bound_to": {"semantic_model": model_name, "id": None, "built_in_this_build": True},
           "drawn_from": "the measures and columns of the semantic model in this dry run (its TMDL)"}
    if drawn.get("left_out"):
        rep["left_out"] = [{"measure": f"{m['table']}[{m['measure']}]", "why": m["why"]} for m in drawn["left_out"]]
    if drawn.get("amounts"):                                           # REPAMT1
        rep["amounts"] = drawn["amounts"]
    if model_answer.get("omitted"):
        rep["partial"] = "Some table definitions of the model did not fit in the dry run; Create draws from the whole model."
    return {"dry_run": True, "report": rep, "rest": {"method": "POST", "delegated_scope": _report.SCOPE, "spec": _report.DEFINITION_SPEC},
            "after_creation": list(S.REPORT_AFTER_CREATION)}


def _call(kind: str, o: dict, chosen: dict, req: dict, keys, confirmed, dry_run: bool, built: dict) -> dict:
    """The MCP tool behind the output, called as the tool is called (same arguments, same answer)."""
    from . import server as S
    common = {"workspace": req["workspace"], "source": req["source"], "schema": req["schema"], "keys": keys,
              "confirmed": confirmed, "dry_run": dry_run}
    layers = layer_args(kind, chosen, req)                         # WB2 (#54)
    on_gold = S.MODEL_ON_GOLD.set(model_on_gold(chosen, req))      # DPM1: the model reads the gold views this build writes
    try:
        return _call_tool(S, kind, o, chosen, req, keys, confirmed, dry_run, built, common, layers)
    finally:
        S.MODEL_ON_GOLD.reset(on_gold)


def model_on_gold(chosen: dict, req: dict) -> dict | None:
    """DPM1: the gold layer a semantic model of this build reads: when the build has the semantic model and gold views
    (the gold views output, or the pipeline, which runs them), its silver and gold schemas; else None (the model reads
    the source tables, bronze)."""
    from . import layer_schemas as _ls
    if "semantic_model" not in chosen or not ({"gold_views", "pipeline"} & set(chosen)):
        return None
    return {"silver_schema": req.get("silver_schema") or _ls.DEFAULT_SILVER, "gold_schema": req.get("gold_schema") or _ls.DEFAULT_GOLD}


def _call_tool(S, kind: str, o: dict, chosen: dict, req: dict, keys, confirmed, dry_run: bool, built: dict, common: dict, layers: dict) -> dict:
    if kind == "silver_notebook":
        text = S.create_silver_notebook(name=o["name"], **layers, **common)
    elif kind == "gold_views":
        text = S.create_gold_views(name=o["name"], **layers, **common)
    elif kind == "pipeline":
        jobs = o.get("jobs") or {}
        allowed = jobs_permission(token_scopes(), None)["granted"] is not False     # n185: without the scope, neither runs
        mark = req.get("plan_mark")
        token = S.PIPELINE_JOBS.set({"wait": 0, "schedule_ids": list(req.get("schedule_ids") or []),
                                     "plan": mark,                        # n200: the health rows name this review's plan
                                     # W2: the plan marker goes on before Run once starts ("modified after this run")
                                     **({"before_run": lambda ws, items: mark_items(ws, S._headers(None), items, mark)}
                                        if mark and not dry_run else {})})
        try:
            text = S.create_pipeline(name=o["name"], silver_name=chosen.get("silver_notebook", ""), gold_name=chosen.get("gold_views", ""),
                                     run_once=bool(jobs.get("run_once")) and allowed,
                                     schedule=(jobs.get("schedule") if allowed else None), **layers, **common)
        finally:
            S.PIPELINE_JOBS.reset(token)
    elif kind == "semantic_model":
        accepted = {"roles": o["roles"]} if o.get("roles") else {}   # BL46: only when the person accepted a role
        if o.get("preview") and dry_run:                           # VL4f: preview answers (strict mode); never on a Create
            accepted["preview"] = True
        text = S.create_semantic_model(name=o["name"], **accepted, **layers, **common)
    elif kind == "ontology":
        text = S.create_ontology(name=o["name"], **layers, **common)
    elif kind == "data_agent":                                     # n185: one layer; publishing is decided after (agent_card)
        from . import data_agent as _da
        waits = _da.AFTER_RUN_WAITS if agent_waits(req, dry_run) else ()
        token = _da.TABLE_WAITS.set(waits)                         # W2: tables selected once the endpoint lists them
        from . import product_about as PA                          # DPO1: the About section, only with the switch
        about_token = PA.AGENT_ABOUT.set(req.get("about") if PA.on() else None)
        try:
            text = S.create_data_agent(name=o["name"], publish=False, layer=(o.get("agent") or {}).get("layer", "silver"), **layers, **common)
        finally:
            PA.AGENT_ABOUT.reset(about_token)
            _da.TABLE_WAITS.reset(token)
    elif kind == "rayfin_app":                                     # n181: preflight first, then the package (rayfin_app.py)
        from . import rayfin_app
        from .deploy import write_and_wait, find_item
        headers = S._headers(None)
        pre, off = rayfin_app.first_check(headers, token_scopes(), dry_run)
        if off:
            return off
        p, info = S._source_inputs(req["workspace"], req["source"], req["schema"], keys, confirmed, None)
        ws = S._out_ws(info["workspace_id"])                       # n221: the App goes to the build's workspace
        create = (lambda url, body: write_and_wait(f"{S.FABRIC}/v1/workspaces/{ws}/appBackends", body, headers, mode="created",
                                                   item_type="AppBackend", find=lambda: find_item(ws, o["name"], headers, "AppBackend")))
        return rayfin_app.answer(p, info, headers, o["name"], o.get("app"), dry_run, token_scopes(), S._out_ws(req["workspace"]),
                                 create=None if dry_run else create, pre=pre, title=(req.get("product") or {}).get("name"),
                                 review=req.get("review"), created=req.get("created"))   # RAYF2: the studio pages' snapshot
    elif kind == "report":
        model = o.get("model")
        if not model:
            m = built.get("semantic_model")
            if m is None or m.get("refusal") or (m.get("answer") or {}).get("error"):
                return {"error": "the semantic model of this build was not made, so the report has nothing to be built on; nothing was "
                                 "created.", "kind": "not_found", "hint": "Fix the semantic model first, or name an existing model."}
            if dry_run:
                return _report_on_draft(m["answer"], chosen["semantic_model"], o["name"])
            model = next((c["id"] for c in m.get("created", [])), None) or chosen["semantic_model"]
        text = S.create_report(workspace=req["workspace"], model=model, name=o["name"], dry_run=dry_run)
    else:
        raise BadRequest(kind)
    return json.loads(text)


def agent_waits(req: dict, dry_run: bool) -> bool:
    """W2: the agent's tables are waited for (data_agent.TABLE_WAITS) when this request comes after the pipeline's run
    succeeded (the editor's after_run) or is the card's Select tables now; never in a dry run, never at Create itself
    (the run has not written the tables yet)."""
    return not dry_run and ((req.get("after_run") or {}).get("status") == "Succeeded" or bool(req.get("select_tables")))


ROLES_HOW = ("Proposed, not added: tick a role to add it to the model (the build's semantic_model output takes it as roles, "
             "by the column it filters on). Nothing is written until Create.")


def role_card(offered: dict) -> dict:
    """BL46: the model card's row-level security roles, from create_semantic_model's role_candidates: each role, the column
    and the tables it filters, why, and whether it is added. Names only, never a row value."""
    return {"proposed": [{k: r[k] for k in ("role", "column", "rule", "filters", "why", "fits", "added", "why_not") if k in r}
                         for r in offered.get("proposed", [])],
            "how": ROLES_HOW, "map_table": offered.get("map_table"), "written": False}


def model_reads(answer: dict, req: dict) -> str:
    """ED2: what the semantic model reads, in one line, the same in the dry run and the result (from the model's own
    summary.reads: the silver tables when composite keys are combined, else the source's tables)."""
    summary = answer.get("summary") if isinstance(answer.get("summary"), dict) else (answer.get("draft") or {}).get("summary") or {}
    reads = summary.get("reads") if isinstance(summary, dict) else None
    if isinstance(reads, dict) and reads.get("layer") == "gold":       # DPM1: said in one line, the dry run and the result
        return f"Reads: {reads.get('said')}"
    if isinstance(reads, dict) and reads.get("layer") == "silver":
        if str(reads.get("tables") or "<table>") != "<table>":      # LS1: a lakehouse without schemas: prefixed tables
            return f"Reads: the silver tables {reads['tables']} beside the source tables (Direct Lake)."
        return f"Reads: the silver tables in schema {reads.get('schema')} (Direct Lake)."
    return (f"Reads: the source tables of {req.get('source_name') or 'the source'}, schema {req.get('schema')} (bronze, Direct Lake): "
            "no gold views in this build.")


def product_owner(req: dict) -> str | None:
    """ED2: the data product's owner: the one the person chose on Choose (product.owner), else the signed-in person
    (who(claims), set by the route), the same default the Choose step shows. None only without a signed-in name."""
    return (req.get("product") or {}).get("owner") or req.get("by") or None


def owner_words(owner: str | None) -> str:
    """ED2: the one sentence about the owner, the same on Choose, the dry run and the result."""
    return f"Owner: {owner}. Change it on the Choose step." if owner else "Owner: not set. Choose one on the Choose step."


def _product(req: dict, rv: dict, p, cards: list[dict], dry_run: bool) -> dict:
    """The data product: one name over the outputs of this build, with the data products domains.data_products groups
    the plan into, its owner (product_owner) and the plan's version. Items only as the build's answers name them."""
    from . import domains as _domains
    proposal = _domains.data_products(p)                           # ED2: the same grouping as the suggestions and the site
    items = []
    for c in cards:
        if c.get("refusal") or (c.get("answer") or {}).get("error"):
            continue
        if dry_run:
            items.append({"output": c["output"], "type": c["type"], "name": c["name"], "would": c["would"],
                          "decision": (c.get("decision") or decision_of(c))["action"]})   # n209: skip and choose are not "would be updated"
        else:
            items += [{**x, "label": c["label"]} for x in c.get("created", [])]
    owner = product_owner(req)
    return {"name": req["product"]["name"], "owner": owner, "owner_note": owner_words(owner),
            "plan": {"plan_id": rv.get("plan_id"), "schema_fingerprint": rv.get("schema_fingerprint"),
                     "review_version": rv.get("version")},
            "source": {"lakehouse": req["source_name"], "schema": req["schema"]},
            "items": items,
            "domains": [{"name": d["name"], "tables": list(d["tables"]), "why": d.get("name_reason", "")} for d in proposal["domains"]],
            "unassigned": [u["table"] for u in proposal.get("unassigned", [])],
            "from": "domain_draft's proposal for this plan: domains are proposed, not created (that needs a Fabric administrator)"}


# W1 (the founder's dry run of 23 November 2026): the data agent's card said "reads the silver tables in silver only ...,
# otherwise the source tables", while the flow's box and its note said it reads the source tables directly. The card is
# what the agent does (create_data_agent's layer answer: the layer's tables are selected when they are in the
# lakehouse, the source's otherwise); the box and the note now say the same. Words only.
_AGENT_LAYER = re.compile(r"^The agent reads the (silver tables|gold views) in ([A-Za-z0-9_]+) only\b")
_AGENT_SOURCE = re.compile(r"^The agent reads the source tables in ")


# W4 (the founder's tenant test, 24 November 2026): the Data product page and its flow still said the data agent reads the
# source tables (bronze), although it selects the silver tables. The finish (no tool runs) and a card "already built,
# skipped" carry no layer words, so the box fell back to the source. What the agent reads now comes from the recorded
# build, in this order: the card's own words, the created item's `reads` (outputs.json), the request's layer choice.
def agent_layer(card: dict, req: dict | None = None) -> dict | None:
    """What the data agent reads first: {layer: silver|gold, schema, fallback: reads the source until then}, or None when
    it reads the source tables."""
    words = str(((card.get("agent") or {}).get("layer_words")) or ((card.get("answer") or {}).get("layer")) or "")
    m = _AGENT_LAYER.match(words)
    if m:
        return {"layer": m.group(1).split(" ")[0], "schema": m.group(2), "fallback": "otherwise the source tables" in words}
    if _AGENT_SOURCE.match(words):
        return None
    for c in card.get("created") or []:                            # recorded by _created_ids at Create
        r = c.get("reads") if isinstance(c, dict) else None
        if isinstance(r, dict) and r.get("layer") in ("silver", "gold", "source"):
            return None if r["layer"] == "source" else {"layer": r["layer"], "schema": r.get("schema") or r["layer"],
                                                        "fallback": bool(r.get("fallback"))}
    if req is None:
        return None
    o = next((x for x in req.get("outputs") or [] if x.get("kind") == "data_agent"), None)
    if o is None:
        return None
    layer = (o.get("agent") or {}).get("layer", "silver")          # the editor's default (_call_tool)
    if layer not in ("silver", "gold"):
        return None
    from . import layer_schemas as _ls
    schema = req.get(f"{layer}_schema") or (_ls.DEFAULT_SILVER if layer == "silver" else _ls.DEFAULT_GOLD)
    target = str((req.get("target") or {}).get("workspace") or "").lower()   # n221: built in another workspace: no fallback
    return {"layer": layer, "schema": schema, "fallback": not target or target == str(req.get("workspace") or "").lower()}


def agent_layer_line(lay: dict, schema: str) -> str:
    what = "silver tables" if lay["layer"] == "silver" else "gold views"
    if lay.get("fallback"):
        return f"reads the {what} in {lay['schema']} when they are filled; until then the source tables in {schema}"
    return f"reads the {what} in {lay['schema']}, once they are filled; never the source tables"


def agent_reads(card: dict, schema: str, req: dict | None = None) -> str | None:
    """The data agent's box line when it reads a layer first ("reads the silver tables in silver when they are filled;
    until then the source tables in shop"); None when it reads the source tables (the line stays as it was)."""
    lay = agent_layer(card, req)
    return agent_layer_line(lay, schema) if lay else None


def _flow(req: dict, p, chosen: dict, cards: list[dict], keys, confirmed) -> dict | None:
    """The data flow when the build has the silver notebook, the gold views or the pipeline (data_flow.py)."""
    from . import data_flow, server as S
    if not set(chosen) & set(data_flow.FLOW_KINDS):
        return None
    from . import multi_schema
    p = multi_schema.flatten(p)                                    # MLA: drawn with the names the build gives the tables
    words = multi_schema.schema_words(req["schema"]).split(" ", 1)[1]
    _, info = S._source_inputs(req["workspace"], req["source"], req["schema"], keys, confirmed, None)   # the build's own read
    info, refusal = S._write_info(info, "The data flow")           # n201: a read-only source flows into the target lakehouse
    if refusal:
        return None
    items, og, gold_at = [], None, model_on_gold(chosen, req)
    if gold_at and info.get("schemas_enabled"):                    # DPM1: what the model on gold reads, from the engine itself
        from . import gold as _gold, semantic_model as _sm
        try:
            og = _sm.gold_model(p, _gold.spec(p, info, gold_at["silver_schema"], gold_at["gold_schema"], dimensions=True),
                                S.checked_validation(p))
        except Exception:                                          # noqa: BLE001 — a schema the gold views refuse: drawn as before
            og = None
    for c in cards:
        if c["output"] not in data_flow.ON_SOURCE + ("report",) or c.get("refusal"):
            continue
        reads = f"reads the source tables in {words} (bronze) directly"
        if "gold_views" in chosen:                                 # n179: said plainly when gold views are built in the same run
            reads += ", not the gold views built in this run"
        lay = agent_layer(c, req) if c["output"] == "data_agent" else None
        if lay:                                                    # W1/W4: what the agent reads, from the recorded build
            reads = agent_layer_line(lay, words)
        it = {"output": c["output"], "label": c["label"], "name": c["name"], "reads": reads}
        if lay:
            it.update(layer_first=lay["layer"], fallback=bool(lay.get("fallback")))
        if c["output"] == "semantic_model" and og:                 # DPM1: built on gold, a line from each gold view it reads
            it.update(reads=og["said"], on_gold=[f"{og['schema']}.{t}".lower() for t in og["kinds"]])
        if c["output"] == "semantic_model" and isinstance((c.get("answer") or {}).get("parts"), dict):
            it.update(code=data_flow.tmdl_excerpt(c["answer"]["parts"]), language="tmdl", code_title=f"{c['name']}: relationships and measures")
        if c["output"] == "report":
            model = next((x for x in req["outputs"] if x["kind"] == "report"), {}).get("model")
            if model:
                it["reads"] = f"on the existing model {model}"
            else:
                it.update(on_model="item:semantic_model", reads=f"on {chosen.get('semantic_model')}")
        items.append(it)
    names = None
    if "pipeline" in chosen:
        names = (chosen.get("silver_notebook") or f"silver_{_slug(req['schema'])}", chosen.get("gold_views") or f"gold_{_slug(req['schema'])}",
                 f"{chosen['pipeline']}_check")
    out = data_flow.flow(p, info, chosen, pipeline_names=names, items=items, gold_schema=(gold_at or {}).get("gold_schema", "gold"),
                         silver_schema=(gold_at or {}).get("silver_schema", "silver"), dimensions=gold_at is not None)
    if info.get("target") and isinstance(out, dict):              # n201: said on the flow, where the dry run shows it
        out["target"] = info["target"]
        if isinstance(out.get("notes"), list):
            out["notes"].insert(0, info["target"]["words"])
    return out


AFTER_RUN_REFRESH = "Create refreshes the model once, after the pipeline's run has succeeded."


def _runs_first(req: dict, chosen: dict) -> bool:
    """n197: Run once is ticked on a pipeline of this build: the model's refresh, the report and the agent's examples
    wait for the run's success (the editor sends them then)."""
    return "pipeline" in chosen and bool(chosen_jobs(req).get("run_once"))


def run_refresh_only(req: dict) -> dict:
    """n197: after the pipeline's run has succeeded, the semantic model this Krusgraph item made is refreshed once (only:
    [semantic_model], refresh_only: true). Its card as Create gives it, with the refresh; nothing else is written."""
    from . import server as S
    o = next(x for x in req["outputs"] if x["kind"] == "semantic_model")
    scopes = token_scopes()
    app_id = getattr(S._WORKLOAD_TOKENS.get(), "app_id", None)
    made = [c for c in req["created"] if c.get("output") == "semantic_model" and c.get("name", "").lower() == o["name"].lower()]
    card = {"output": "semantic_model", "label": KINDS["semantic_model"]["label"], "type": "SemanticModel", "name": o["name"],
            "dry_run": False, "would": "create", "updates_in_place": True, "permissions": permissions("semantic_model", scopes),
            "created": made, "answer": {"dry_run": False, "refresh_only": True}}
    if not made:
        card["refresh"] = {"status": "not_run", "reason": f"{o['name']} is not among the items this Krusgraph item built."}
    else:
        headers = S._headers(None)
        ws = made[0].get("workspace") or build_place(req, headers)["workspace_id"]   # n221: where the model was built
        card["refresh"] = refresh_new_model(ws, made[0]["id"], scopes, app_id)
    log("build_output", output="semantic_model", dry_run=False, outcome="refresh:" + card["refresh"]["status"], seconds=0)
    return _with_schema({"dry_run": False, "outputs": [card], "order": ["semantic_model"], "left_out_by_review": [],
                         "refused": 0, "to_decide": 0, "note": "The model was refreshed once." if card["refresh"]["status"] == "refreshed"
                         else "The model's refresh: " + card["refresh"]["status"] + ".", "created": made}, req)


def run_build_many(req: dict) -> dict:
    """Every output chosen, in ORDER, each through its MCP tool on the plan the review left (rejections taken out),
    as the signed-in user. A dry run first; Create with dry_run=false. Each output gets one card: the tool's answer,
    create or update, the permissions it needs, and with Create the items and the portal steps left. An item of the same
    name that this Krusgraph item did not build is never written; a missing permission is said before any call."""
    from . import server as S, review as R
    rv = R.read(req["review"])
    carried = R.carried_arguments(rv)
    keys, confirmed = carried["keys"] or None, carried["confirmed"] or None
    dry_run, scopes = req["dry_run"], token_scopes()
    app_id = getattr(S._WORKLOAD_TOKENS.get(), "app_id", None)
    chosen = {o["kind"]: o["name"] for o in req["outputs"]}
    ours = {c["id"] for c in req["created"]}
    cards, built, left = [], {}, []

    def adjust(plan):                                              # the review's rejections, on every plan of the build
        kept, left_out = apply_review(plan, rv)
        if not left:
            left.append(left_out)
        return kept
    checked = checked_keys(rv)                                     # n221: the row check and the review, into silver

    def adjust_checked(plan):
        from dataclasses import replace
        kept = adjust(plan)
        return replace(kept, checked_keys=checked) if checked and hasattr(kept, "checked_keys") else kept
    tgt = req.get("target") or {}
    headers = S._headers(None)
    place = build_place(req, headers)                              # n221: the item's workspace by default
    lh_plan = None
    if place["cross"] and not tgt.get("lakehouse") and needs_lakehouse(req):   # ED2: one name, checked, dry run and Create
        try:
            lh_plan = plan_lakehouse(req, place, S._list_items(place["workspace_id"], headers))
        except BadRequest:
            raise
        except Exception as exc:                                   # noqa: BLE001 — not listed: the name asked for, as before
            log("lakehouse_plan_failed", error=type(exc).__name__)
            lh_plan = ({"name": tgt["create_lakehouse"], "action": "make", "words": lakehouse_words({"name": tgt["create_lakehouse"],
                        "action": "make"}), "rule": LAKEHOUSE_NAME_RULE} if tgt.get("create_lakehouse") else None)
    said, resolver = build_folder(req, place["workspace_id"], headers, dry_run, scopes)   # FOLDER1
    with _folders_use(resolver):
        return _run_build_many(req, S, rv, keys, confirmed, dry_run, scopes, app_id, chosen, ours, cards, built, left,
                               adjust_checked, tgt, headers, place, lh_plan, said, resolver)


def _run_build_many(req, S, rv, keys, confirmed, dry_run, scopes, app_id, chosen, ours, cards, built, left, adjust_checked,
                    tgt, headers, place, lh_plan, said, resolver) -> dict:
    made = None
    if lh_plan and not dry_run and lh_plan["action"] == "make":
        made = make_lakehouse(place["workspace_id"], lh_plan, headers, req)
        if made.get("error"):
            stopped = {"dry_run": False, "outputs": [], "order": [], "left_out_by_review": [], "refused": 1,
                       "to_decide": 0, "build_in": place, "lakehouse": lh_plan, "error": made["error"],
                       "kind": made.get("kind", "bad_input"), "hint": made.get("hint", ""), "note": made["error"]}
            _folder_answer(stopped, said, resolver)
            return _with_schema(stopped, req)
        lh_plan = {**lh_plan, "name": made.get("name") or lh_plan["name"],
                   **({"words": made["words"]} if made.get("words") else {})}
    create_name = lh_plan["name"] if lh_plan else tgt.get("create_lakehouse")
    write_target = S.WRITE_TARGET.set({"lakehouse": tgt.get("lakehouse"), "create": create_name,
                                       "workspace_name": place["name"]})   # n201: a read-only source; n221: another workspace
    build_in = S.BUILD_IN.set(place["workspace_id"] if place["cross"] else None)
    shared_on = S.SHARED_CUSTOMER.set(shared_customer_of(rv, chosen, req))   # MLC2: Create builds what the dry run shows
    docs_on = S.DOCUMENT_LINKS.set(document_links_of(rv, req))      # DL1: the bridges of the accepted document links
    try:
        with _one_listing():                                # n222: the workspace's items listed once, not per name
            out = _build_many(req, S, rv, keys, confirmed, dry_run, scopes, app_id, chosen, ours, cards, built, left, adjust_checked,
                              place)
        out["build_in"] = place
        shared = shared_dry_run(rv, chosen, req.get("gold_schema") or "gold",   # MLC: the shared customer, from accepted matches only
                                combined=(S.SHARED_CUSTOMER.get() or {}).get("combined"))   # M3KEY1
        if shared is not None:
            out["shared_customer"] = shared
        xl = links_dry_run(rv)                                     # MLD: the accepted links between schemas
        if xl is not None:
            out["cross_links"] = xl
        dl = document_links_dry_run(rv, req.get("gold_schema") or "gold")   # DL1: the bridges, from accepted links only
        if dl is not None:
            out["document_links"] = dl
        dp = products_dry_run(rv, chosen, req.get("gold_schema") or "gold")   # XDP1: only with KRUSGRAPH_CROSS_PRODUCTS
        if dp is not None:
            out["data_products"] = dp
        if lh_plan:
            out["lakehouse"] = lh_plan                             # ED2: "Create will make the lakehouse ... for silver and gold"
        if made and made.get("made"):
            out["lakehouse_made"] = made
        _folder_answer(out, said, resolver)                        # FOLDER1
        return out
    finally:
        S.DOCUMENT_LINKS.reset(docs_on)
        S.SHARED_CUSTOMER.reset(shared_on)
        S.BUILD_IN.reset(build_in)
        S.WRITE_TARGET.reset(write_target)


def checked_keys(rv: dict) -> dict:
    """n221: the keys this build may de-duplicate silver on beyond the plan's own (K0, K1, R5): every key of the review
    that is not rejected and whose row check passed (not stale: what it rests on has not changed since), and every key
    accepted in the review. {table: {columns, how: rows|accepted, checked_at}}; the row check wins over the acceptance."""
    out = {}
    for it in rv.get("items", []):
        if it.get("type") != "key" or it.get("review") == "rejected" or not it.get("columns"):
            continue
        c = it.get("check") or {}
        if c.get("status") == "passed":
            res = c.get("result") or {}
            out[it["table"]] = {"columns": list(it["columns"]), "how": "rows", "checked_at": c.get("checked_at") or "",
                                **({"rows": int(res["rows"]), "distinct": int(res["distinct"])}       # DPM1: "key checked: N of N unique"
                                   if res.get("rows") is not None and res.get("distinct") is not None else {})}
        elif it.get("review") == "accepted":
            out[it["table"]] = {"columns": list(it["columns"]), "how": "accepted", "checked_at": ""}
    return out


def _workspace_name(ws_id: str, headers: dict) -> str:
    from . import server as S
    try:
        return next((w.get("displayName") or w.get("name") or "" for w in S._workspaces(headers)
                     if str(w.get("id") or "").lower() == ws_id.lower()), "")
    except Exception:                                              # noqa: BLE001 — the name is words only; the id decides
        return ""


def build_place(req: dict, headers: dict) -> dict:
    """n221: where this build's outputs go. target.workspace (the editor sends the Krusgraph item's own workspace by default,
    or the source's when the person chose that); without it, the source's workspace as before. `cross`: it is not the
    source's, so the source is read across workspaces."""
    from . import server as S
    source_ws = S._workspace_id(req["workspace"], headers)
    tgt = req.get("target") or {}
    ws = (tgt.get("workspace") or source_ws).lower()
    cross = ws != str(source_ws).lower()
    where = tgt.get("where") or ("item" if cross else "source")
    name = _workspace_name(ws, headers)
    whose = "this item's workspace" if where == "item" else "the source's workspace"
    words = (f"Builds in {('the workspace ' + name) if name else 'workspace ' + ws} ({whose}"
             + (", the same as the source's" if where == "item" and not cross else "")
             + (f"; the source {req.get('source_name') or ''} is read from its own workspace" if cross else "") + ").")
    return {"workspace_id": ws, "name": name, "where": where, "cross": cross, "source_workspace_id": str(source_ws).lower(),
            "words": words}


def needs_lakehouse(req: dict) -> bool:
    """n221: whether the outputs this request builds write Delta tables (silver, gold, the pipeline's check) or read them."""
    kinds = set(req.get("only") or [o["kind"] for o in req["outputs"]])
    agent = next((o for o in req["outputs"] if o["kind"] == "data_agent"), None)
    return bool(kinds & {"silver_notebook", "gold_views", "pipeline"}) or (
        "data_agent" in kinds and (agent.get("agent") or {}).get("layer", "silver") != "source")


LAKEHOUSE_DOC = "https://learn.microsoft.com/rest/api/fabric/lakehouse/items/create-lakehouse"

# ED2 (the founder's editor test of 21 November 2026): a workspace with no lakehouse made the first Create fail per output,
# and the second, with "Make a lakehouse" ticked, got HTTP 409 "is already in use" for its name. Now one rule, the same
# in the dry run and in Create: the name is checked against the workspace's items first. A lakehouse of that name there
# is used; a name taken by another item (or still held by one deleted a moment ago, which Fabric answers with 409) moves
# to the next free name, <name>_2, <name>_3, ..., said once. Without a name asked for, and with no lakehouse in the
# workspace, Create makes one named after the data product (else the source) with _lh, never "..._test".
LAKEHOUSE_NAME_RULE = "the first free name of <name>, <name>_2, <name>_3, ... in this workspace (every item type counts)"
_LAKEHOUSE_LOCKS: dict[str, threading.Lock] = {}
_LAKEHOUSE_LOCKS_GUARD = threading.Lock()


def _name_base(name: str) -> str:
    return re.sub(r"_\d{1,3}$", "", name)


def _lakehouse_slug(raw: str) -> str:
    return (re.sub(r"_+", "_", re.sub(r"[^A-Za-z0-9_]", "_", raw)).strip("_").lstrip("0123456789_"))[:100]


def default_lakehouse_name(req: dict) -> str:
    """The lakehouse Create makes when none is asked for: the data product's name, else the Krusgraph item's, with _lh
    (shop -> shop_lh); without either, the source's with _krusgraph (never the source's own name). Letters, digits and
    underscores, starting with a letter."""
    named = _lakehouse_slug((req.get("product") or {}).get("name") or req.get("item_name") or "")
    if named:
        return named if named.lower().endswith("_lh") else named + "_lh"
    return (_lakehouse_slug(req.get("source_name") or "") or "krusgraph") + "_krusgraph"


def free_lakehouse_name(wanted: str, items: list[dict], tried: tuple[str, ...] = ()) -> dict:
    """ED2: {name, action: use | make, taken_by?}. A lakehouse named `wanted` in the workspace is used (unless it is
    in `tried`: Fabric refused it); otherwise the first of wanted, wanted_2, wanted_3, ... that no item of the workspace
    has and that was not tried, with what took `wanted`."""
    by = {str(it.get("displayName") or "").lower(): str(it.get("type") or "") for it in items}
    low = {t.lower() for t in tried}
    if by.get(wanted.lower()) == "Lakehouse" and wanted.lower() not in low:
        return {"name": wanted, "action": "use"}
    base = _name_base(wanted)
    chain = [wanted] + [f"{base[:118]}_{i}" for i in range(2, 1000) if f"{base[:118]}_{i}".lower() != wanted.lower()]
    for cand in chain[1:]:                                         # an earlier step or Create moved to this name: used again
        if by.get(cand.lower()) == "Lakehouse" and cand.lower() not in low:
            return {"name": cand, "action": "use", "asked": wanted}
    for cand in chain:
        if cand.lower() not in by and cand.lower() not in low:
            out = {"name": cand, "action": "make"}
            if cand != wanted:
                out["taken_by"] = by.get(wanted.lower()) or "an item Fabric still holds"
                out["asked"] = wanted
            return out
    raise BadRequest(f"no free lakehouse name after {wanted!r}_999; choose another name")


def lakehouse_words(plan: dict) -> str:
    if plan["action"] == "use":
        return f"Create will use the lakehouse {plan['name']}, already in this workspace, for silver and gold."
    line = f"Create will make the lakehouse {plan['name']} for silver and gold"
    if plan.get("asked"):
        what = "a deleted item Fabric still holds" if plan.get("taken_by") == "an item Fabric still holds" else f"a {plan['taken_by']}"
        line += f" ({plan['asked']} is taken by {what}, so the next free name is used)"
    return line + "."


def plan_lakehouse(req: dict, place: dict, items: list[dict]) -> dict | None:
    """ED2: the lakehouse this build writes silver and gold to when it is in another workspace than the source's and no
    lakehouse was chosen: the one asked for (create_lakehouse), or, when the workspace has no lakehouse, one named by
    default_lakehouse_name. None when nothing needs making (a lakehouse chosen, the first of the workspace, or no
    output that writes tables). The dry run and Create call it with the same listing rule, so they say the same name."""
    tgt = req.get("target") or {}
    if not place.get("cross") or tgt.get("lakehouse") or not needs_lakehouse(req):
        return None
    wanted = tgt.get("create_lakehouse")
    if not wanted:
        if any(it.get("type") == "Lakehouse" for it in items):
            return None                                            # the first lakehouse of the workspace, as before
        wanted = default_lakehouse_name(req)
    plan = free_lakehouse_name(wanted, items)
    return {**plan, "words": lakehouse_words(plan), "rule": LAKEHOUSE_NAME_RULE}


def make_lakehouse(ws: str, plan: dict, headers: dict, req: dict, list_items=None) -> dict:
    """ED2: the planned lakehouse, made once per workspace and name (a lock, since a Create's steps run side by side),
    and on Fabric's 409 (the name is in use, by an item made meanwhile or one deleted a moment ago) the workspace is
    listed again: a lakehouse of that name made meanwhile is used, else the next free name is tried, at most three
    names. The answer says the name used and, once, why it moved."""
    from . import server as S
    list_items = list_items or (lambda: S._list_items(ws, headers))
    tried: list[str] = []
    name, first = plan["name"], plan
    for _ in range(3):
        key = f"{ws.lower()}/{name.lower()}"
        with _LAKEHOUSE_LOCKS_GUARD:
            lock = _LAKEHOUSE_LOCKS.setdefault(key, threading.Lock())
        with lock:
            got = ensure_lakehouse(ws, name, headers, req)
        if not got.get("error"):
            if name != first["name"] or first.get("asked"):
                asked = first.get("asked") or first["name"]
                got["words"] = (f"Made the lakehouse {name} for silver and gold: {asked} was in use in this workspace "
                                f"(Fabric keeps a deleted item's name for a while), so the next free name was used.")
            return got
        if int(got.get("http") or 0) != 409 and "already in use" not in str(got.get("error", "")).lower():
            return got
        listed = list_items()
        # ED3 (the founder, 21 November: shop_lh_krusgraph_test was in this very workspace, made by an earlier Create, and
        # Create still got 409 "already in use"): when the listing now shows a lakehouse of exactly this name, it is
        # this data product's own, made before (or a moment ago); it is used, never replaced by name_2
        same = next((it for it in listed if it.get("type") == "Lakehouse"
                     and str(it.get("displayName") or "").lower() == name.lower()), None)
        if same:
            return {"id": same.get("id"), "name": same.get("displayName") or name, "workspace": ws, "made": False,
                    "words": f"Uses the lakehouse {same.get('displayName') or name}, already in this workspace (an earlier Create made it)."}
        tried.append(name)
        nxt = free_lakehouse_name(first.get("asked") or first["name"], listed, tuple(tried))
        if nxt["action"] == "use":
            return {"id": None, "name": nxt["name"], "workspace": ws, "made": False}
        name = nxt["name"]
    return got


def ensure_lakehouse(ws: str, name: str, headers: dict, req: dict) -> dict:
    """n221: the lakehouse the person asked Create to make in the build's workspace (Items - Create Lakehouse, POST
    /v1/workspaces/{ws}/lakehouses with creationPayload.enableSchemas true; Lakehouse.ReadWrite.All or Item.ReadWrite.All,
    Contributor). One of that name already there is used, not made again, so the per-output requests of one Create make
    it once. Only after a dry run named it, and only when ticked."""
    from . import server as S
    from .deploy import find_item, write_and_wait
    try:
        hit = find_item(ws, name, headers, "Lakehouse")
    except Exception as exc:                                       # noqa: BLE001
        from .errors import explain
        return explain(exc, f"Lakehouse {name!r}")
    if hit:
        return {"id": hit, "name": name, "workspace": ws, "made": False}
    body = {"displayName": name, "creationPayload": {"enableSchemas": True},
            "description": f"Made by Krusgraph for the silver tables and gold views of {req.get('source_name') or 'the source'}."}
    r = write_and_wait(f"{S.FABRIC}/v1/workspaces/{ws}/lakehouses", body, headers, mode="created", item_type="Lakehouse",
                       find=lambda: find_item(ws, name, headers, "Lakehouse"))
    if r.get("status") == "Succeeded" and r.get("id"):
        log("lakehouse_made", outcome="ok")
        return {"id": r["id"], "name": name, "workspace": ws, "made": True, "doc": LAKEHOUSE_DOC}
    from .errors import classify_http
    if r.get("http"):
        got = classify_http(int(r["http"]), r.get("body", ""), f"creating the lakehouse {name!r}")
    else:
        got = {"error": f"Fabric did not confirm the lakehouse {name!r} in time.", "kind": "timeout",
               "hint": "Choose Create again in a minute: a lakehouse of that name is used, not made twice."}
    log("lakehouse_made", outcome=str(got.get("kind")))
    return {**got, "error": got.get("error") or f"The lakehouse {name!r} was not made; nothing else was written.",
            **({"http": int(r["http"])} if r.get("http") else {})}


def _build_many(req, S, rv, keys, confirmed, dry_run, scopes, app_id, chosen, ours, cards, built, left, adjust, place=None) -> dict:
    with S.plan_scope(adjust):
        headers = S._headers(None)
        workspace = place["workspace_id"] if place else S._workspace_id(req["workspace"], headers)   # n221: where outputs go
        source_ws = place["source_workspace_id"] if place else workspace   # n221: the source is read in its own workspace
        p, _item, _ = S._plan(source_ws, req["source"], req["schema"], keys, confirmed, None)
        req = _exact(req, p.schema.schema)                         # n175: every output reads and writes the exact name
        mark = plan_mark(rv, p, req["schema"])                     # n180: what every item of this build is built from
        req = {**req, "plan_mark": mark}                           # n200: handed to the pipeline's health step
        listing: list[dict] = []

        def listed() -> dict:
            if not listing:
                listing.append(_items_of(workspace, headers))
            return listing[0]
        def one(o: dict) -> dict | None:
            """The card of one output (None: not part of this request)."""
            kind = o["kind"]
            if req.get("only") and kind not in req["only"]:
                return None                                        # n179: chosen with this Create, built by its own request
            card = {"output": kind, "label": KINDS[kind]["label"], "type": KINDS[kind]["type"], "name": o["name"], "dry_run": dry_run,
                    "updates_in_place": KINDS[kind]["updates"], "permissions": permissions(kind, scopes)}
            if o.get("model"):
                card["model"] = o["model"]
            if req.get("finish"):                                  # n179: no tool runs; the cards from what was created
                made = [c for c in req["created"] if c.get("output") == kind and c.get("id")]
                card.update(would="create", created=made, dry_run=False)
                if not made:
                    card["refusal"] = {"error": f"{KINDS[kind]['label']} {o['name']!r} was not created in this Create.", "kind": "not_built",
                                       "hint": "Its own card said why; choose Create again to retry it."}
                card["decision"] = decision_of(card)
                return card
            started = time.monotonic()
            updating = kind in req.get("update", [])
            auto_update = False                                    # ED2: this item's own item, from an older plan
            # n197/n209: the dry run asks the same question Create asks (skip_built), through one function, so it predicts what
            # Create does: an item built from this plan is "already built, will be skipped" in both, never "would be updated"
            if (req.get("skip_built") or dry_run) and not updating:
                said = existing_decision(o, chosen, req, workspace, headers, ours, mark, listed, dry_run)
                if said is not None and said.get("proceed"):           # ED2: this item's own, from an older plan: updated
                    card.update(said["card"])
                    updating = auto_update = True
                    said = None
                if said is not None:
                    card.update(said["card"])
                    if said["adopted"] and not dry_run:
                        mark_items(workspace, headers, said["adopted"], mark)
                    if said["outcome"] == "already_built" and kind == "pipeline":   # n197: Run once and Schedule still do what they say
                        card["jobs"] = _jobs_on_built(o, card["created"], jobs_permission(scopes, app_id), dry_run, workspace, headers,
                                                      req.get("schedule_ids") or [])
                    card["decision"] = decision_of(card)
                    log("build_output", output=kind, dry_run=dry_run, outcome=said["outcome"], seconds=round(time.monotonic() - started, 1))
                    return card
            update_ids: list[str] = []
            if updating:                                           # n180: the person chose Update for this output
                for typ, name in _names(o, chosen, req["schema"]):
                    existing = S._find_item(workspace, name, headers, typ)
                    if existing and (existing in ours or _krusgraph_made(workspace, name, headers, typ)):
                        ours.add(existing)
                        update_ids.append(existing)
                if update_ids:
                    was = next((m for m in (recorded_mark(i, req, listed()) for i in update_ids) if m and not same_plan(m, mark)), None)
                    card["built_from"] = {**built_from(was, mark), **({"update_in_place": True} if auto_update else {})}
                    if not auto_update:
                        card["confirm_update"] = confirm_token(kind, mark, update_ids)
            would, refusal, _found = _ownership(o, chosen, req, workspace, headers, ours)
            card["would"] = would
            missing = card["permissions"]["missing"]
            if refusal is None and missing and not dry_run:
                refusal = _consent(kind, missing, app_id)
            if (refusal is None and updating and not auto_update and not dry_run and update_ids
                    and req["confirm"].get(kind) != card.get("confirm_update")):
                refusal = {"error": f"{KINDS[kind]['label']} {o['name']!r} is updated only after its dry run; nothing was written.",
                           "kind": "dry_run_first",
                           "hint": "Choose Update to see what would change, then confirm the update."}
            if refusal is not None:
                card["refusal"] = refusal
                log("build_output", output=kind, dry_run=dry_run, outcome="refused:" + str(refusal.get("kind")), seconds=0)
            else:
                if missing:                                        # the dry run says it now, Create would refuse
                    card["consent"] = _consent(kind, missing, app_id)
                try:                                               # n222: a dry run writes nothing, so its tools read the
                    tool = (lambda: _run_graphql({**req, "name": o["name"], "dry_run": dry_run}) if kind == "graphql"   # request's
                            else _call(kind, o, chosen, req, keys, confirmed, dry_run, built))          # listing; Create's do not
                    answer = tool() if dry_run else _outside_listing(tool)
                except BadRequest:
                    raise
                except Exception as exc:                           # noqa: BLE001 — explained per card, never leaked
                    from .errors import explain
                    answer = explain(exc, f"{KINDS[kind]['label']} {o['name']!r}")
                if answer.get("kind") == "consent" and answer.get("scope"):
                    answer["entra_steps"] = entra_steps(str(answer["scope"]).split(" ")[0], app_id)
                card["answer"] = answer
                if kind == "data_agent" and not answer.get("error"):   # n185: the layer, the examples, Publish and Copilot
                    card["agent"] = agent_card(o, answer, chosen_jobs(req), req.get("after_run"), dry_run, workspace, headers, scopes)
                    if not dry_run and card["agent"].get("published"):
                        answer.setdefault("result", {})["published"] = True
                if kind == "semantic_model" and not answer.get("error"):   # ED2: one line, what the model reads
                    card["reads"] = model_reads(answer, req)
                    if dry_run and answer.get("ai_reach"):     # COPREAD1: read before the yes; after Create it is a portal step
                        from . import ai_reach
                        card["reads"] += " " + ai_reach.line(answer["ai_reach"])
                    if answer.get("role_candidates"):          # BL46: proposed, accepted like a key or a link
                        card["roles"] = role_card(answer["role_candidates"])
                if kind == "pipeline":                             # n185: the two choices, what they will do or did
                    card["jobs"] = _jobs_card(o, answer, jobs_permission(scopes, app_id), dry_run)
                if kind == "semantic_model" and not answer.get("error") and dry_run and would == "create":
                    card["refresh"] = {"status": "planned", "note": AFTER_RUN_REFRESH if _runs_first(req, chosen) else REFRESH_PLANNED}
                    if scopes is not None and REFRESH_SCOPE not in scopes:
                        card["refresh"].update(scope=REFRESH_SCOPE, entra_steps=entra_steps(REFRESH_SCOPE, app_id),
                                               hint=f"Without {REFRESH_SCOPE} Create cannot refresh it: refresh it once in the portal.")
                log("build_output", output=kind, dry_run=dry_run, outcome=answer.get("kind") if answer.get("error") else "ok",
                    seconds=round(time.monotonic() - started, 1))
                if not dry_run and not answer.get("error"):
                    card["created"] = (answer.get("created") or []) if kind == "graphql" else _created_ids(kind, answer, chosen, workspace, o, req)
                    for c in card["created"]:
                        c.setdefault("output", kind)
                        c["plan"] = mark                           # n180: outputs.json keeps what it was built from
                        ours.add(c["id"])
                    card.pop("confirm_update", None)
                    marked = kind == "pipeline" and "marked_before_run" in (answer.get("result") or {})
                    if card["created"] and not marked:            # W2: the pipeline's items were marked before its run
                        mark_items(workspace, headers, card["created"], mark)
                    card["portal_steps"] = _portal_steps(kind, answer, chosen, built, chosen_jobs(req))
                    if kind == "data_agent" and card.get("agent"):    # n185: the state outputs.json keeps; Copilot's portal step
                        for c in card["created"]:
                            c["published"] = bool(card["agent"].get("published"))
                        if card["agent"].get("decision", {}).get("state") == "waiting":
                            card["portal_steps"] = [x for x in card["portal_steps"] if not x.startswith("In Fabric, open the agent → Publish,")]
                        if card["agent"].get("copilot"):
                            from . import agent_publish
                            card["portal_steps"].append(agent_publish.COPILOT_STEP)
                    new_model = next((c["id"] for c in card["created"] if c["type"] == "SemanticModel"), None)
                    if kind == "semantic_model" and would == "create" and new_model and _runs_first(req, chosen):
                        card["refresh"] = {"status": "planned", "note": AFTER_RUN_REFRESH}   # n197: after the run succeeded
                    elif kind == "semantic_model" and would == "create" and new_model:   # only a model this request created
                        card["refresh"] = refresh_new_model(workspace, new_model, scopes, app_id)
                        if card["refresh"]["status"] == "refreshed":
                            card["portal_steps"] = [x for x in card["portal_steps"] if not x.startswith(REFRESH_STEP)]
            card["decision"] = decision_of(card)                  # n209: one action per card, the same in the dry run and Create
            return card
        _all_cards(req, dry_run, one, cards, built)
        out = {"dry_run": dry_run, "outputs": cards, "order": [c["output"] for c in cards],
               "left_out_by_review": left[0] if left else [],
               "row_check": check_totals(rv)}
        where = next(((c.get("answer") or {}).get("target") for c in cards if (c.get("answer") or {}).get("target")), None)
        if where:                                                  # n201: the lakehouse silver, gold and the check write to
            out["target"] = where
        if req.get("product"):
            out["product"] = _product(req, rv, p, cards, dry_run)
        if req.get("products"):                                    # n222: the ticked suggestions
            out["products"] = _chosen_products(req, p, cards, dry_run)
        if dry_run and not req.get("only"):                        # BL54 in the editor (W1): the start flow's two lines
            out["access"] = access_line([c["output"] for c in cards])
            if req.get("product") or req.get("products"):
                out["contract"] = CONTRACT_LINE
        out["flow"] = None if req.get("only") else _flow(req, p, chosen, cards, keys, confirmed)   # n179: finish draws it
    refused = [c for c in cards if c.get("refusal") or (c.get("answer") or {}).get("error")]
    out["refused"] = len(refused)
    out["to_decide"] = sum(1 for c in cards if c.get("built_from") and c.get("choices"))
    ok = len(cards) - len(refused) - out["to_decide"]
    out["note"] = (NOTHING_CHANGED + " This is what Create would send, output by output." if dry_run else
                   f"{ok} of {len(cards)} output(s) built." + (f" {out['to_decide']} wait for your choice: Update or a new name."
                                                              if out["to_decide"] else "")
                   + (_runs_note(cards) if cards else ""))
    if not dry_run:
        out["created"] = [x for c in cards for x in c.get("created", [])]
    block = keep_fresh_block(list(req.get("created") or []) + list(out.get("created") or []) + [
        {"type": KINDS[c["output"]]["type"], "name": c.get("name")} for c in cards
        if c.get("output") in ("pipeline", "semantic_model") and not c.get("refusal") and c.get("output") in KINDS])
    if block.get("applies"):                                       # OPS1: keep it running and fresh, as a dry run
        out["keep_fresh"] = block
    if req.get("finish"):
        out["note"] = f"{len(cards) - len(refused)} of {len(cards)} output(s) are in Fabric." + (_runs_note(cards) if cards else "")
    return _with_schema(out, req)


# ------------------------------------------------------------------ n222: the dry run's outputs side by side --------
# The founder's live test of 11 November 2026: "Preparing the dry run of each output..." took long, one output after
# another. A dry run writes nothing, so its outputs are prepared at once, DRY_RUN_THREADS at a time, each in a copy of
# the request's context (the review's plan, read once; the token; the request's item listing); the report waits for its
# semantic model's card, whose definition it is drawn on. The cards keep the request's order. A Create keeps one output
# after the other (the editor sends one output per request and runs those that do not depend on each other at once).
DRY_RUN_THREADS = 4
PREPARED_WORDS = "Dry run: {done} of {total} outputs prepared ({names})."


def _all_cards(req: dict, dry_run: bool, one, cards: list[dict], built: dict) -> None:
    """Every output's card into `cards` (request order) and `built` (by kind); see above."""
    from . import operations
    outputs = list(req["outputs"])
    got: dict[int, dict | None] = {}
    if not dry_run:
        for i, o in enumerate(outputs):
            got[i] = one(o)
            if got[i] is not None:
                built[o["kind"]] = got[i]
    else:
        later = [i for i, o in enumerate(outputs) if o["kind"] == "report" and not o.get("model")]
        first = [i for i in range(len(outputs)) if i not in later]
        total = sum(1 for o in outputs if not (req.get("only") and o["kind"] not in req["only"]))
        lock, ready = threading.Lock(), []

        def run(i: int) -> None:
            card = one(outputs[i])
            with lock:
                got[i] = card
                if card is not None:
                    built[outputs[i]["kind"]] = card
                    ready.append(card["label"])
                    operations.progress(None, words=PREPARED_WORDS.format(done=len(ready), total=total, names=", ".join(ready)))
        with ThreadPoolExecutor(max_workers=max(1, min(DRY_RUN_THREADS, len(first)))) as pool:
            for f in [pool.submit(contextvars.copy_context().run, run, i) for i in first]:
                f.result()                                         # an exception is raised here, as the loop raised it
        for i in later:
            run(i)
    cards.extend(got[i] for i in sorted(got) if got[i] is not None)


# ------------------------------------------------------------------ n197: one Create step in the background ---------
# In a background operation (operations.py) no browser waits, so a step can wait for Fabric as long as Fabric needs:
#   - throttling (HTTP 429, PFE_FABRIC_THROTTLED: kind throttled or rate_limited) means Fabric did not take the request;
#     the step is sent again after CAPACITY_WAITS, with what it already made adopted (pending), and the card says
#     "waiting for capacity" with the Capacity Metrics app's link meanwhile. Never failed for it within the waits.
#   - a long-running operation still going when the tool's own wait ended (kind timeout) is followed: the operation's
#     state and the items' names are read every PENDING_POLL seconds for at most PENDING_MAX; once every item is in the
#     workspace the step is asked again with skip_built, which adopts them (nothing is written twice). "Still running in
#     Fabric" is pending, never failed.
CAPACITY_KINDS = ("throttled", "rate_limited")
CAPACITY_WAITS = (20, 40, 80, 160, 300, 300, 300)                 # about twenty minutes in all
CAPACITY_APP = "https://learn.microsoft.com/fabric/enterprise/metrics-app"
CAPACITY_WORDS = ("Waiting for capacity: Fabric is throttling this workspace's capacity, so the step is tried again by itself "
                  "(attempt {n}, next in {s} s). Nothing failed. The Capacity Metrics app shows what uses the capacity.")
PENDING_POLL = 20
PENDING_MAX = 20 * 60
PENDING_WORDS = ("Still running in Fabric: {label} {name} was sent and Fabric is finishing it. Krusgraph follows it and adopts "
                 "it when it is there; nothing failed.")


def _step_problem(out: dict) -> tuple[str | None, dict]:
    """(kind, card) of a one-output build answer: the error kind of its card (or of the whole answer), else None."""
    if out.get("error"):
        return out.get("kind"), {}
    card = (out.get("outputs") or [{}])[0]
    ans = card.get("answer") or {}
    if ans.get("error"):
        return ans.get("kind"), card
    if (card.get("refusal") or {}).get("kind"):
        return card["refusal"]["kind"], card
    return None, card


def _operations_of(answer: dict) -> list[str]:
    """The Fabric operation ids a tool's answer names (result.operation, or per item for the pipeline)."""
    ops, res = [], answer.get("result") or {}
    for v in [res] + [x for x in res.values() if isinstance(x, dict)]:
        if isinstance(v, dict) and isinstance(v.get("operation"), str):
            ops.append(v["operation"])
    return ops


def _items_there(req: dict, kind: str) -> tuple[bool, list[str]]:
    """(every item of the output is in the workspace, the names still missing), one read per name."""
    from . import server as S
    o = next(x for x in req["outputs"] if x["kind"] == kind)
    chosen = {x["kind"]: x["name"] for x in req["outputs"]}
    headers = S._headers(None)
    workspace = build_place(req, headers)["workspace_id"]          # n221: the build's workspace
    missing = [name for typ, name in _names(o, chosen, req["schema"]) if not S._find_item(workspace, name, headers, typ)]
    return not missing, missing


def _operation_failed(op: str) -> dict | None:
    """Fabric's own answer when the operation it runs has Failed; None while it runs or when it cannot be read."""
    from . import server as S
    from .deploy import FABRIC, send
    try:
        r = send("get", f"{FABRIC}/v1/operations/{op}", S._headers(None), write=False, timeout=30)
        body = r.json() if getattr(r, "status_code", 0) == 200 else {}
    except Exception:  # noqa: BLE001 — reading again later is always safe
        return None
    return body if isinstance(body, dict) and body.get("status") == "Failed" else None


def run_build_step(req: dict, sleep=time.sleep, clock=time.monotonic) -> dict:
    """One Create step (only: [kind], dry_run false) in a background operation: run_build_many, throttling waited out and
    Fabric's long-running operations followed (above). The answer is run_build_many's, as the synchronous route gives it."""
    from . import operations
    kind = req["only"][0]
    o = next(x for x in req["outputs"] if x["kind"] == kind)
    label = KINDS[kind]["label"]
    chosen = {x["kind"]: x["name"] for x in req["outputs"]}
    sent = datetime.now(timezone.utc).isoformat()                 # n207: before the first attempt, so only what it made is newer
    mine = [{"type": t, "name": n, "output": kind, "at": sent} for t, n in _names(o, chosen, req["schema"])]
    attempt, followed = 0, 0
    while True:
        out = run_build_many(req)
        problem, card = _step_problem(out)
        if problem in CAPACITY_KINDS and attempt < len(CAPACITY_WAITS):
            wait = CAPACITY_WAITS[attempt]
            attempt += 1
            operations.progress("waiting_capacity", words=CAPACITY_WORDS.format(n=attempt + 1, s=wait), capacity_app=CAPACITY_APP,
                                attempt=attempt + 1, wait=wait)
            log("build_step", output=kind, outcome="waiting_capacity", attempt=attempt)
            sleep(wait)
            req = {**req, "pending": (req.get("pending") or []) + mine}   # what the throttled attempt made is ours
            operations.progress("running", words=None, capacity_app=None, attempt=None, wait=None)
            continue
        if problem in CAPACITY_KINDS:                              # still throttled after the waits: said, never "failed"
            out["capacity"] = {"words": "Fabric is still throttling the capacity after about twenty minutes; try again later.",
                               "capacity_app": CAPACITY_APP}
            if card:
                card["waiting_capacity"] = True
            return out
        if problem == "timeout" and card and followed < 2:         # Fabric is still working on it: follow, never fail
            followed += 1
            ops = _operations_of(card.get("answer") or {})
            operations.progress("pending_fabric", words=PENDING_WORDS.format(label=label, name=o["name"]))
            until = clock() + PENDING_MAX
            there, missing = False, []
            while clock() < until:
                sleep(PENDING_POLL)
                failed = next((f for f in (_operation_failed(x) for x in ops) if f), None)
                if failed:
                    from .errors import classify_http
                    err = failed.get("error") if isinstance(failed.get("error"), dict) else {}
                    card["answer"] = {**(card.get("answer") or {}),
                                      **classify_http(400, json.dumps(err) if err else "", f"creating {label} {o['name']!r}")}
                    return out
                try:
                    there, missing = _items_there(req, kind)
                except Exception as exc:  # noqa: BLE001 — a failed read is read again at the next poll
                    log("build_step", output=kind, outcome="pending_read_failed", error=type(exc).__name__)
                    continue
                if there:
                    break
            if not there:
                card["pending_fabric"] = True
                card["answer"] = {**(card.get("answer") or {}), "kind": "pending_fabric",
                                  "error": f"{label} {o['name']} is still being created in Fabric after {PENDING_MAX // 60} minutes.",
                                  "hint": "It is recorded as pending: when Fabric finishes it, Try again adopts it as built by "
                                          "this Krusgraph item. " + (f"Not there yet: {', '.join(missing)}." if missing else "")}
                return out
            operations.progress("running", words=None)
            req = {**req, "skip_built": True, "pending": (req.get("pending") or []) + mine}
            continue                                               # asked again: the items there are adopted, the rest made
        return out


def _runs_note(cards: list[dict]) -> str:
    """' Nothing runs or is scheduled.' unless the pipeline's Run once or Schedule did something (n185)."""
    j = next((c.get("jobs") for c in cards if c.get("output") == "pipeline" and c.get("jobs")), None) or {}
    did = []
    if (j.get("run") or {}).get("run_id"):
        did.append("one pipeline run was started")
    if (j.get("schedule_result") or {}).get("status") == "Succeeded":
        did.append("the pipeline's schedule was " + j["schedule_result"]["mode"])
    return " " + (" and ".join(did).capitalize() + "; nothing else runs." if did else "Nothing runs or is scheduled.")


# ------------------------------------------------------------------ HTTP -------------------------------------------

class Tokens:
    """Fabric and SQL tokens for the signed-in user, from the workload app's on-behalf-of exchange."""

    def __init__(self, obo, user_token: str, tenant: str, app_id: str | None = None) -> None:
        self.obo, self.user_token, self.tenant, self.app_id = obo, user_token, tenant, app_id

    def refresh(self, other: "Tokens") -> None:
        """n197: a later poll's sign-in replaces this one, so a long background step never outlives its token."""
        if getattr(other, "user_token", None) and other.tenant == self.tenant:
            self.user_token = other.user_token

    def fabric(self) -> str:
        from .entra import FABRIC_SCOPE
        return self.obo.token(self.user_token, self.tenant, FABRIC_SCOPE)

    def sql(self) -> str:
        from .entra import SQL_SCOPE
        return self.obo.token(self.user_token, self.tenant, SQL_SCOPE)

    def powerbi(self) -> str:
        """n180: for the Power BI REST API (a new semantic model's one refresh)."""
        return self.obo.token(self.user_token, self.tenant, POWERBI_SCOPE)

    def onelake(self) -> str:
        """CSN2: for OneLake's DFS API (Azure Storage audience): read CSN files in the lakehouse's Files, nothing else."""
        from .csn_onelake import STORAGE_SCOPE
        return self.obo.token(self.user_token, self.tenant, STORAGE_SCOPE)


def cors_headers(origin: str | None) -> dict:
    if origin and FABRIC_ORIGIN.match(origin.lower()):
        return {"Access-Control-Allow-Origin": origin, "Vary": "Origin", "Access-Control-Allow-Methods": "POST, OPTIONS",
                "Access-Control-Allow-Headers": f"Authorization, Content-Type, Prefer, {CORRELATION_HEADER}",
                "Access-Control-Expose-Headers": CORRELATION_HEADER, "Access-Control-Max-Age": "600"}
    return {"Vary": "Origin"}


def who(claims: dict) -> str:
    """n210: the signed-in person's name for outputs.json ('by whom') and the page's Me button. A B2B guest's token can
    lack name and preferred_username and carry only email; its upn, when present, is the guest form
    eva_contoso.com#EXT#@publisher.onmicrosoft.com, and unique_name may start with the identity provider (live.com#).
    Never the tenant or object id."""
    for key in ("name", "preferred_username", "email", "upn", "unique_name"):
        v = claims.get(key)
        if not isinstance(v, str) or not v.strip():
            continue
        v = v.strip()
        if "#EXT#" in v.upper():                                  # eva_contoso.com#EXT#@pub... -> eva@contoso.com
            local = v[:v.upper().index("#EXT#")]
            v = local[:local.rfind("_")] + "@" + local[local.rfind("_") + 1:] if "_" in local else local
        elif "#" in v:                                            # live.com#eva@contoso.com -> eva@contoso.com
            v = v.rsplit("#", 1)[1]
        if v:
            return v[:120]
    return ""


PILOT_PAGE = "https://krusgraph.com/pilot/fabric"


def tenant_refusal(tenant: str, reason: str = "", trial_ends: str = "") -> dict:
    """What a signed-in user from a tenant outside KRUSGRAPH_WORKLOAD_ALLOWED_TENANTS sees in the editor (n176): who to ask
    and what to send, in plain words. The tenant id is the user's own; nothing about other tenants is said.
    TENANT1: with KRUSGRAPH_TENANT_ACCESS=table, or for a tenant on KRUSGRAPH_BLOCKED_TENANTS, the three steps (admin
    consent, trial or access, Marketplace) and what to do next for the reason (tenant_access.refusal)."""
    from . import tenant_access
    if tenant_access.table_on() or reason == "blocked":
        return tenant_access.refusal(tenant, reason, trial_ends, PILOT_PAGE)
    return {"error": "Krusgraph is not turned on for your organisation yet.",
            "hint": (f"Krusgraph for Fabric is in public preview; it runs only in organisations it has been published to, "
                     f"and until the name Krusgraph.Modeler is registered, that means only in Kruse Consulting AB's own tenant. "
                     f"Your Fabric administrator can ask at krusgraph.com, or your Microsoft sales representative, with your tenant "
                     f"id, {tenant}; what the administrator does is at {PILOT_PAGE}. Nothing was read or changed."),
            "kind": "tenant_not_allowed", "tenant": tenant, "pilot_page": PILOT_PAGE}


def routes(cfg, validator=None, obo=None) -> list:
    """The three routes, bound to the workload app's validator and on-behalf-of exchange (doubles in tests)."""
    from starlette.concurrency import run_in_threadpool
    from starlette.responses import JSONResponse, Response
    from starlette.routing import Route
    from .entra import Validator, OnBehalfOf, TokenError, TenantNotAllowed
    from .errors import explain
    from .workload_host import same_host_origin       # n168: the hosted editor's own calls are same-origin, no CORS
    from .tenant_access import workload_answered       # AU1 + SU2: subscribed, or a signup with the auto-allow on
    from .self_host import validator as _single_tenant    # SELFHOST1: single-tenant mode refuses every other tenant
    validator = validator or _single_tenant(Validator(cfg, subscribed=workload_answered))
    obo = obo or OnBehalfOf(cfg)
    from . import workload_limits
    workload_limits.current()                         # SEC4a: a limit that cannot be read stops the server at startup

    def reply(body: dict, status: int, origin: str | None, extra: dict | None = None) -> Response:
        cid = _CID.get()
        if cid and isinstance(body, dict) and "error" in body:
            body = {**body, "correlation_id": cid}        # WB8: the reference a user gives support
        trace = {CORRELATION_HEADER: cid} if cid else {}
        return JSONResponse(body, status_code=status, headers={**SECURITY_HEADERS, **cors_headers(origin), **trace, **(extra or {})})

    def licence(req: dict, tid: str) -> dict | None:
        """KRUSGRAPH_ENTITLEMENTS without the trial: a Create (dry_run=false) on /build and, since WB7, on the routes in
        billing.CREATE_ROUTES is the create_backend feature; every dry run and read stays free."""
        from . import entitlements
        if not entitlements.enabled():
            return None
        return entitlements.check("create_backend", req["dry_run"], tid)

    def endpoint(parse, run, where: str, gate=None):
        async def handler(request):
            """n179: whatever fails, the answer is JSON with the CORS headers, and the cause is logged. Without them the
            browser reports only 'Failed to fetch' and the editor cannot say which output or why."""
            started = time.monotonic()
            origin = request.headers.get("origin")
            cid, fabric_ids = correlation_id(request.headers)
            token = _CID.set(cid)
            try:
                return await traced(request, origin, started, fabric_ids)
            finally:
                _CID.reset(token)

        async def traced(request, origin, started, fabric_ids):
            if fabric_ids:
                log("fabric_ids", route=where, **fabric_ids)
            cid = _CID.get()
            try:
                response = await inner(request, origin)
            except Exception as exc:  # noqa: BLE001 — logged by type and route, answered without details
                log("route_failed", route=where, error=type(exc).__name__, seconds=round(time.monotonic() - started, 1))
                return reply({"error": f"The Krusgraph engine stopped on this {where} request ({type(exc).__name__}); nothing more "
                                       "was done after that point.", "kind": "unexpected",
                              "hint": "Try again. If it repeats, the server's log has the cause (event route_failed)."}, 500, origin)
            if response.status_code >= 400:
                log("route_answer", route=where, status=response.status_code, seconds=round(time.monotonic() - started, 1))
            response.headers.setdefault(CORRELATION_HEADER, cid)
            from . import perf1
            perf1.gzip_response(response, request.headers.get("accept-encoding", ""))   # PERF1: only with the switch on
            return response

        async def inner(request, origin):
            if origin and not FABRIC_ORIGIN.match(origin.lower()) and not same_host_origin(origin):
                return reply({"error": "this API answers only the Krusgraph editor inside Fabric", "kind": "origin"}, 403, None)
            if request.method == "OPTIONS":
                return Response(status_code=204, headers={**SECURITY_HEADERS, **cors_headers(origin)})
            a = request.headers.get("authorization", "")
            token = a[7:].strip() if a.lower().startswith("bearer ") else ""
            if not token:
                return reply({"error": "sign-in required", "kind": "sign_in"}, 401, origin,
                             {"WWW-Authenticate": 'Bearer error="invalid_request"'})
            try:
                claims = await run_in_threadpool(validator.validate, token)
            except TenantNotAllowed as e:              # n176: a clear answer the editor shows, not a sign-in loop
                return reply(tenant_refusal(e.tenant, e.reason, e.trial_ends), 403, origin)
            except TokenError as e:
                return reply({"error": str(e), "kind": "sign_in"}, 401, origin, {"WWW-Authenticate": 'Bearer error="invalid_token"'})
            from .usage_metrics import counts as _usage_counts          # UM1: the organisation and user, as salted hashes only
            _usage_counts.identity(claims.get("tid"), claims.get("oid") or claims.get("sub"))
            from . import onboarding as _su2_onboarding                     # SU2: the onboarding page's steps (signups only)
            _su2_onboarding.note(claims.get("tid"), "consented")
            if where == "access":
                _su2_onboarding.note(claims.get("tid"), "opened")
            from . import onboarding_funnel as _onboarding
            if _onboarding.enabled():                  # ONB1: the tenant's first sign-in (a day, never who)
                _onboarding.note(claims.get("tid"), "sign_in")
            from . import org_log as _org_log          # ORGLOG1: the organisation's row (nothing with the switch off)
            _org_log.signed_in(claims.get("tid"), claims.get("oid") or claims.get("sub"))
            from . import workload_limits              # SEC4a: request rate, calls at once and operations per user and tenant
            ticket = workload_limits.admit(claims)
            if ticket.answer is not None:
                log("workload_limit", route=where, scope="requests")
                return reply(ticket.answer, STATUS["rate_limited"], origin, {"Retry-After": str(ticket.answer["retry_after"])})
            try:
                return await signed_in(request, origin, claims, token, ticket)
            finally:
                ticket.leave()

        async def signed_in(request, origin, claims, token, ticket):
            try:
                req = parse(json.loads(await request.body() or b"null"))
            except (ValueError, BadRequest) as e:
                return reply({"error": str(e) if isinstance(e, BadRequest) else "the body is not valid JSON",
                              "kind": "bad_request"}, 400, origin)

            from . import billing, invoice_entitlements
            if billing.enabled():                      # n213: one decision for every route (billing.decide; INV1: invoices)
                got = await run_in_threadpool(lambda: invoice_entitlements.decide(
                    str(claims.get("tid") or ""), claims.get("oid") or claims.get("sub"),
                    write=billing.route_writes(where, req), product="workload"))
                if where == "access":
                    return reply(access_answer(got), 200, origin)
                refusal = got.get("refusal")
            elif where == "access":
                return reply(access_answer({"state": "off"}), 200, origin)
            else:
                refusal = await run_in_threadpool(gate, req, str(claims.get("tid") or "")) if gate is not None else None
            from . import org_log as _org_log
            if refusal is not None:
                _org_log.called(claims.get("tid"), claims.get("oid") or claims.get("sub"), refusal.get("kind") or "error")
                return reply(refusal, STATUS["upgrade"], origin)

            tokens = Tokens(obo, token, claims["tid"], getattr(cfg, "client_id", None))
            if where in ("product", "catalog", "build"):   # n198: who removed or adopted an item; WB10: the catalog owner's Me; ED2: the data product's owner
                req["by"] = who(claims)
            if where in ("lifecycle", "cleanup"):      # LC3: who decides, and this person's state in this item (SWV1 too)
                req.update(lifecycle_identity(claims, req["item_id"]))
            if where == "operation":                   # n197: the state of a background operation, for its owner only
                from . import operations
                owner = operations.owner_of(claims)
                if req.get("operation_id"):
                    got = await run_in_threadpool(operations.state, req["operation_id"], owner, tokens)
                    if got is None:
                        return reply({"error": "No such operation for this sign-in (it may have expired after two days).",
                                      "kind": "not_found"}, 404, origin)
                    return reply(got, 200, origin)
                return reply(await run_in_threadpool(operations.of_item, req["item_id"], owner), 200, origin)

            def work(fn=run):
                from .server import workload_tokens
                from . import perf1
                with workload_tokens(tokens), perf1.request_scope(where, req):   # PERF1: one lookup and connection per request
                    try:
                        return fn(req)
                    except Exception as exc:  # noqa: BLE001 — explained, never leaked (errors.explain)
                        answer = explain(exc, f"{where}: workspace {req['workspace']!r}, source {req['source_name']!r}")
                        log("run_failed", route=where, error=type(exc).__name__, kind=answer.get("kind"))
                        return answer

            def answered(out: dict) -> tuple[dict, int]:
                out = for_editor(out)                  # AT1 (2.3): the editor's words, not the MCP client's
                try:                                   # RT1: the day of a check or a Create, per tenant (activity.py)
                    from . import activity
                    if activity.enabled():
                        kind = activity.route_kind(where, req, out)
                        if kind:
                            activity.note(str(claims.get("tid") or ""), kind)
                    if activity.route_kind(where, req, out) == "create":     # SU2: the onboarding page's first build
                        from . import onboarding
                        onboarding.note(str(claims.get("tid") or ""), "built")
                    if _org_log.enabled():                                   # ORGLOG1: status polling never comes here
                        _org_log.called(claims.get("tid"), claims.get("oid") or claims.get("sub"),
                                        (out.get("kind") or "error") if "error" in out else "ok",
                                        activity.route_kind(where, req, out))
                except Exception:  # noqa: BLE001 — recording never changes the answer
                    pass
                return out, (STATUS.get(out.get("kind"), 502) if "error" in out else 200)

            async def respond(admitted=None):
                if "respond-async" in request.headers.get("prefer", "").lower():
                    # n197: answer at once; the work goes on in a thread and the editor reads POST /operation until it ends
                    from . import operations
                    fn = run_build_background if where == "build" else run
                    op_work, busy = ticket.start_operation(lambda: answered(work(fn)))   # SEC4a: operations per user and tenant
                    if busy is not None:
                        log("workload_limit", route=where, scope="operations")
                        return reply(busy, STATUS["rate_limited"], origin, {"Retry-After": str(busy["retry_after"])})
                    try:
                        op = await run_in_threadpool(
                            lambda: operations.start(where, operations.owner_of(claims), op_work, tokens=tokens,
                                                     item=req.get("item_id"), output=(req.get("only") or [None])[0],
                                                     create=req.get("create_id")))
                        if admitted is not None:
                            admitted.started(op)
                        return reply(op, 202, origin, {"Preference-Applied": "respond-async"})
                    except Exception as exc:  # noqa: BLE001 — no store to keep it in: answered the way it was before n197
                        getattr(op_work, "release", lambda: None)()
                        log("op_start_failed", route=where, error=type(exc).__name__)
                out, status = answered(await run_in_threadpool(work))
                return reply(out, status, origin)

            from . import create_guard
            if not create_guard.applies(where, req):
                return await respond()
            from . import operations                   # DUP1: a second Create while an earlier one still runs (KRUSGRAPH_DUP1)
            admitted = await run_in_threadpool(create_guard.admit, operations.owner_of(claims), req)
            if admitted.answer is not None:
                log("create_guard", route=where, outcome=admitted.answer.get("kind") or "continued")
                return reply(admitted.answer, admitted.status, origin)
            try:
                return await respond(admitted)
            finally:
                admitted.release()
        return handler

    return [Route(f"{PREFIX}/schemas", endpoint(schemas_request, run_schemas, "schemas"), methods=["POST", "OPTIONS"]),
            Route(f"{PREFIX}/shortcuts/plan", endpoint(shortcuts_plan_request, run_shortcuts_plan, "shortcuts-plan"),
                  methods=["POST", "OPTIONS"]),   # MLB1: read-only
            Route(f"{PREFIX}/shortcuts/create", endpoint(shortcuts_create_request, run_shortcuts_create, "shortcuts-create",
                                                         gate=licence), methods=["POST", "OPTIONS"]),   # MLB2
            Route(f"{PREFIX}/review", endpoint(review_request, run_review, "review"), methods=["POST", "OPTIONS"]),
            Route(f"{PREFIX}/check", endpoint(check_request, run_check, "check"), methods=["POST", "OPTIONS"]),
            Route(f"{PREFIX}/build", endpoint(build_request, run_build, "build", gate=licence), methods=["POST", "OPTIONS"]),
            Route(f"{PREFIX}/pipeline-run", endpoint(pipeline_run_request, run_pipeline_status, "pipeline-run"), methods=["POST", "OPTIONS"]),
            Route(f"{PREFIX}/operation", endpoint(operation_request, run_operation, "operation"), methods=["POST", "OPTIONS"]),
            Route(f"{PREFIX}/product", endpoint(product_request, run_product, "product"), methods=["POST", "OPTIONS"]),
            Route(f"{PREFIX}/health", endpoint(health_request, run_health, "health"), methods=["POST", "OPTIONS"]),
            Route(f"{PREFIX}/drawio", endpoint(drawio_request, run_drawio, "drawio"), methods=["POST", "OPTIONS"]),   # n228
            Route(f"{PREFIX}/file", endpoint(file_request, run_file, "file"), methods=["POST", "OPTIONS"]),   # WB10
            Route(f"{PREFIX}/file/{{token}}", serve_file, methods=["GET"]),   # WB10: the link opened in a new tab
            Route(f"{PREFIX}/verify", endpoint(verify_request, run_verify, "verify"), methods=["POST", "OPTIONS"]),   # n229
            Route(f"{PREFIX}/catalog", endpoint(catalog_request, run_catalog, "catalog", gate=licence), methods=["POST", "OPTIONS"]),   # CA1
            Route(f"{PREFIX}/starter", endpoint(starter_request, run_starter, "starter", gate=licence), methods=["POST", "OPTIONS"]),   # WB10
            Route(f"{PREFIX}/agent-publish", endpoint(agent_publish_request, run_agent_publish, "agent-publish", gate=licence),
                  methods=["POST", "OPTIONS"]),   # W3
            Route(f"{PREFIX}/sap-demo", endpoint(sap_demo_request, run_sap_demo, "sap-demo", gate=licence), methods=["POST", "OPTIONS"]),   # WB5
            Route(f"{PREFIX}/multi-demo", endpoint(multi_demo_request, run_multi_demo, "multi-demo", gate=licence),
                  methods=["POST", "OPTIONS"]),   # MLC
            Route(f"{PREFIX}/selfcheck", endpoint(selfcheck_request, run_selfcheck, "selfcheck"), methods=["POST", "OPTIONS"]),   # WB9
            Route(f"{PREFIX}/run", endpoint(run_item_request, run_item, "run"), methods=["POST", "OPTIONS"]),   # ED3: Run now
            Route(f"{PREFIX}/keep-fresh", endpoint(keep_fresh_request, run_keep_fresh, "keep-fresh"),
                  methods=["POST", "OPTIONS"]),   # OPS1: schedule, pause, remove, refresh after a run, Direct Lake
            Route(f"{PREFIX}/analysis", endpoint(analysis_request, run_analysis, "analysis"), methods=["POST", "OPTIONS"]),   # WB4
            Route(f"{PREFIX}/lifecycle", endpoint(lifecycle_request, run_lifecycle, "lifecycle", gate=licence),
                  methods=["POST", "OPTIONS"]),   # LC3: the Lifecycle tab
            Route(f"{PREFIX}/access", endpoint(access_request, None, "access"), methods=["POST", "OPTIONS"])] + \
        _cleanup_routes(endpoint, licence) + \
        _prescan_routes(endpoint)                     # PRESCAN1: the names pass, only with KRUSGRAPH_PRESCAN on


def _cleanup_routes(endpoint, licence) -> list:
    from .guided_cleanup import workload_routes
    return workload_routes(endpoint, licence)


def _prescan_routes(endpoint) -> list:
    from .prescan import workload_routes
    return workload_routes(endpoint)


def _rows(v, what: str, need: tuple[str, ...], lists: tuple[str, ...] = (), limit: int = 20000) -> list[dict]:
    if not isinstance(v, list) or len(v) > limit or not all(
            isinstance(x, dict) and all(isinstance(x.get(k), str) and x[k] for k in need)
            and all(isinstance(x.get(k, []), list) and all(isinstance(c, str) for c in x.get(k, [])) for k in lists) for x in v):
        raise BadRequest(f"{what}: a list of at most {limit} objects, each with {', '.join(need)}")
    return v


# ------------------------------------------------------------------ OPS1: keep it running and fresh ----------------
# After a Create the person should not need to open Fabric to make the data product run and stay current
# (keep_fresh.py has the rules and the Learn pages). keep_fresh_block is the dry run every surface shows (the MCP
# tools' next_steps through after_create, /build, /verify, and /app's dry run and after-create card); run_keep_fresh is
# the one function behind POST /workload/v1/keep-fresh and /app's keep_fresh action. Only items this Krusgraph item (or
# this /app session) recorded as created are acted on; a schedule Krusgraph did not make is never changed.
KEEP_FRESH_OPS = ("status", "schedule", "pause", "remove", "refresh")


def keep_fresh_block(created) -> dict:
    """keep_fresh.propose on these items with the sign-in's permissions (when the token can be read)."""
    from . import keep_fresh as KF
    try:
        return KF.propose(created, scopes=token_scopes())
    except Exception as exc:  # noqa: BLE001 — a proposal never stops a build
        log("keep_fresh", outcome="unproposed", error=type(exc).__name__)
        return {"applies": False, "said": []}


def keep_fresh_request(body) -> dict:
    """POST /workload/v1/keep-fresh {op, workspace, created, schedule_ids?, schedule_id?, schedule?, dry_run?, confirm?}:
    op status (reads only), schedule, pause, remove or refresh; created is outputs.json's created list."""
    if not isinstance(body, dict):
        raise BadRequest("the body must be a JSON object")
    op = body.get("op")
    if op not in KEEP_FRESH_OPS:
        raise BadRequest("'op' is " + ", ".join(KEEP_FRESH_OPS))
    ws = body.get("workspace")
    if not isinstance(ws, str) or not _GUID.match(ws):
        raise BadRequest("'workspace' is the Krusgraph item's workspace id (a GUID)")
    created = body.get("created") or []
    if (not isinstance(created, list) or len(created) > 200 or not all(
            isinstance(c, dict) and isinstance(c.get("id"), str) and _GUID.match(c["id"]) and isinstance(c.get("type"), str)
            and (not c.get("workspace") or (isinstance(c["workspace"], str) and _GUID.match(c["workspace"]))) for c in created)):
        raise BadRequest("'created' must be outputs.json's created list ({type, id, name, workspace})")
    ids = body.get("schedule_ids") or []
    if not isinstance(ids, list) or not all(isinstance(i, str) and _GUID.match(i) for i in ids[:100]):
        raise BadRequest("'schedule_ids' is a list of the schedule ids Krusgraph recorded (GUIDs)")
    out = {"op": op, "workspace": ws.lower(), "source": "", "source_name": "keep it running and fresh", "schema": "",
           "created": [{k: str(c.get(k) or "")[:200] for k in ("type", "id", "name", "workspace")} for c in created],
           "schedule_ids": [i.lower() for i in ids[:100]], "dry_run": body.get("dry_run") is not False,
           "confirm": str(body.get("confirm") or "")[:40]}
    if op in ("pause", "remove"):
        sid = body.get("schedule_id")
        if not isinstance(sid, str) or not _GUID.match(sid):
            raise BadRequest("'schedule_id' is the id of the schedule (a GUID)")
        out["schedule_id"] = sid.lower()
    if op == "schedule":
        from . import pipeline_jobs
        try:
            out["schedule"] = pipeline_jobs.schedule_spec(body.get("schedule") or {"every": "day"})
        except pipeline_jobs.ScheduleError as e:
            raise BadRequest(str(e)) from None
    return out


def _keep_fresh_http():
    """The two senders keep_fresh takes, with the signed-in person's own on-behalf-of tokens."""
    from . import server as S
    from .deploy import send
    fabric_headers = {**S._headers(None), "Content-Type": "application/json"}
    w = S._WORKLOAD_TOKENS.get()

    def fabric(method, url, **kw):
        return send(method, url, fabric_headers, write=method != "get", timeout=30, **kw)

    def powerbi(method, url, **kw):
        if w is None or not hasattr(w, "powerbi"):
            raise RuntimeError("no Power BI sign-in in this request")
        headers = {"Authorization": f"Bearer {w.powerbi()}", "Content-Type": "application/json"}
        return send(method, url, headers, write=method != "get" and not url.endswith("/executeQueries"), timeout=30, **kw)
    return fabric, powerbi


def run_keep_fresh(req: dict, http=None) -> dict:
    """One keep-it-fresh action on the items this Krusgraph item created (keep_fresh.py). `http`: (fabric, powerbi)
    senders, for tests; else the signed-in person's own."""
    from . import keep_fresh as KF
    fabric, powerbi = http or _keep_fresh_http()
    scopes = token_scopes()
    made = req["created"]
    pipe = next((c for c in made if c["type"] == "DataPipeline" and "drift" not in c.get("name", "").lower()), None)
    model = next((c for c in made if c["type"] == "SemanticModel"), None)
    ws = req["workspace"]
    op = req["op"]

    def missing(what: str) -> dict:
        return {"error": f"This Krusgraph item has built no {what} yet, so there is nothing to {op}.", "kind": "not_found",
                "hint": "Build it first (Create), then come back to Keep it running and fresh."}
    if op == "status":
        out = KF.status(fabric, powerbi, ws, pipe, model, ours=req["schedule_ids"])
        out["proposal"] = KF.propose(made, scopes=scopes)
    elif op == "schedule":
        if not pipe:
            return missing("pipeline")
        out = KF.create_schedule(fabric, pipe.get("workspace") or ws, pipe["id"], pipe.get("name") or "the pipeline",
                                 req["schedule"], ours=req["schedule_ids"], scopes=scopes, dry_run=req["dry_run"], confirm=req["confirm"])
    elif op in ("pause", "remove"):
        if not pipe:
            return missing("pipeline")
        fn = KF.pause if op == "pause" else KF.remove
        out = fn(fabric, pipe.get("workspace") or ws, pipe["id"], req["schedule_id"], ours=req["schedule_ids"], scopes=scopes,
                 dry_run=req["dry_run"], confirm=req["confirm"])
    else:
        if not pipe or not model:
            return missing("pipeline and semantic model" if not pipe and not model else ("pipeline" if not pipe else "semantic model"))
        out = KF.refresh_after_run(fabric, powerbi, pipe.get("workspace") or ws, pipe["id"], model["id"], model.get("workspace") or ws,
                                   scopes=scopes, dry_run=req["dry_run"], confirm=req["confirm"],
                                   pipeline_name=pipe.get("name") or "the pipeline", model_name=model.get("name") or "the model")
    log("keep_fresh", op=op, dry_run=req["dry_run"], outcome=str(out.get("status") or out.get("kind") or "read"))
    if out.get("kind") in ("consent", "not_ours", "confirm", "not_found", "not_read") and out.get("error"):
        return {**out, "op": op}                                   # said as the route's answer (kind, error, hint)
    return {"op": op, **out}


# ------------------------------------------------------------------ n229: Verify what was built ----------------------
# The founder, 12 November 2026: "an agent that double-checks Krusgraph's deployed proposals". The Model editor's button
# after a Create: the items outputs.json records are read back and compared with their dry run, the report's cards are
# counted again from the rows, and what was never refreshed or run is said, each with its one action (verify_build.py, by
# rules; no AI model). Read-only. The answer also carries the next steps of the data product (after_create.py), from what
# this Krusgraph item has built: what it still lacks, never what is already there.
VERIFY_KIND = {"semantic_model": "semantic_model", "report": "report", "ontology": "ontology", "graphql": "api", "pipeline": "pipeline",
               "rayfin_app": "app"}
# the editor's own words for a step, in place of a tool call: which box to tick, which button to press
EDITOR_HOW = {
    "refresh": "Choose Create again with the semantic model ticked: a model this Krusgraph item built is refreshed once.",
    "pipeline": "Tick Pipeline under What to build; Run once and Schedule are its two choices, both off until you tick them.",
    "keep_fresh": "Choose Keep it running and fresh: a dry run shows the schedule, the refresh after a run that succeeded and "
                  "the Direct Lake check; nothing is set before you confirm.",
    "report": "Tick Report under What to build and choose Create.",
    "data_agent": "Tick Data agent under What to build and choose Create.",
    "app": "Tick App under What to build; Create makes the empty App item and gives the package with its one command.",
    "drift_monitor": "The pipeline's first step compares the source with the plan on every run; a nightly monitor of its own is "
                     "not built from this editor yet.",
    "data_product": "Open the Data product page of this Krusgraph item and set the owner.",
    "dbt": "Not built from this editor: the dbt project is a draft the hosted tools give (dbt_schema).",
}


def verify_request(body) -> dict:
    """POST /workload/v1/verify {workspace, source, source_name, schema, review, created}: created is outputs.json's
    created list ({type, id, name, workspace, output}); the review gives the keys and links the items were built from."""
    if not isinstance(body, dict):
        raise BadRequest("the body must be a JSON object")
    req = _source(body)
    if not isinstance(body.get("review"), dict):
        raise BadRequest("'review' (the item's review.json) is required: the items were built from its decisions")
    created = body.get("created") or []
    if (not isinstance(created, list) or len(created) > 200
            or not all(isinstance(c, dict) and isinstance(c.get("id"), str) and _GUID.match(c["id"]) and isinstance(c.get("name"), str)
                       for c in created)):
        raise BadRequest("'created' must be outputs.json's created list ({type, id, name, workspace, output})")
    out = {**req, "review": body["review"],
           "created": [{k: str(c.get(k) or "")[:200] for k in ("type", "id", "name", "workspace", "output")} for c in created],
           "shortcuts": verify_shortcuts_request(body.get("shortcuts"))}   # MLF
    out.update(_ids(body))
    out.update(layers_request(body))                               # WB2 (#54): as the build was sent
    return out


VERIFY_SHORTCUTS_MAX = 50
_SAFE_ID = re.compile(r"^[A-Za-z0-9-]{1,64}$")                     # a Fabric id (a GUID), never a "/" or "?" in a URL


def verify_shortcuts_request(v) -> list[dict]:
    """MLF: outputs.json's `shortcuts` (round MLB2's records: {type: Shortcut, id: <product>/<path>/<name>, name,
    workspace, path, target: {oneLake: {workspaceId, itemId, path}}, source?: {workspace, lakehouse, schema}}), checked
    and trimmed to those fields. Absent or null: none."""
    from .shortcut_plan import NAME
    if v is None:
        return []
    if not isinstance(v, list) or len(v) > VERIFY_SHORTCUTS_MAX:
        raise BadRequest(f"'shortcuts' must be outputs.json's shortcuts list, at most {VERIFY_SHORTCUTS_MAX}")
    out = []
    for x in v:
        t = ((x or {}).get("target") or {}).get("oneLake") if isinstance(x, dict) and isinstance(x.get("target"), dict) else None
        product = str(x.get("id") or "").split("/")[0] if isinstance(x, dict) else ""
        if (not isinstance(t, dict) or not isinstance(x.get("name"), str) or not NAME.match(x["name"])
                or not _SAFE_ID.match(product) or not _SAFE_ID.match(str(x.get("workspace") or ""))
                or not isinstance(x.get("path", "Tables"), str) or not re.match(r"^[A-Za-z0-9_/]{1,200}$", x.get("path", "Tables"))
                or not _SAFE_ID.match(str(t.get("workspaceId") or "")) or not _SAFE_ID.match(str(t.get("itemId") or ""))
                or not isinstance(t.get("path"), str) or len(t["path"]) > 300):
            raise BadRequest("each of 'shortcuts' is {type: Shortcut, id: <product>/<path>/<name>, name, workspace, path, "
                             "target: {oneLake: {workspaceId, itemId, path}}}")
        rec = {"type": "Shortcut", "id": str(x["id"])[:300], "product": product, "name": x["name"], "workspace": x["workspace"],
               "path": x.get("path", "Tables"), "target": {"oneLake": {"workspaceId": t["workspaceId"], "itemId": t["itemId"], "path": t["path"]}}}
        src = x.get("source")
        if isinstance(src, dict) and all(isinstance(src.get(k), str) and src[k] for k in ("workspace", "lakehouse", "schema")):
            rec["source"] = {k: src[k][:200] for k in ("workspace", "lakehouse", "schema")}
        out.append(rec)
    return out


def read_shortcuts_back(records: list[dict]) -> list[dict]:
    """MLF: each schema shortcut round MLB2 made, read back with one GET (OneLake Shortcuts - Get Shortcut) and compared
    with what its dry run promised (verify_build.shortcut_line). GETs only: never a POST, PUT, PATCH or DELETE."""
    import requests
    from urllib.parse import quote
    from . import server as S, verify_build as V
    from .errors import classify_http
    if not records:
        return []
    headers = S._headers(None)
    lines = []
    for rec in records:
        url = (f"{S.FABRIC}/v1/workspaces/{rec['workspace']}/items/{rec['product']}/shortcuts/"
               f"{quote(rec['path'].strip('/'))}/{quote(rec['name'])}")
        try:
            r = requests.get(url, headers=headers, timeout=30)
        except Exception as exc:  # noqa: BLE001 — one shortcut not read is one line
            lines.append(V.shortcut_line(rec, not_checked=V._why(exc)))
            continue
        status = int(getattr(r, "status_code", 0) or 0)
        if status == 404:
            lines.append(V.shortcut_line(rec, None))
        elif 200 <= status < 300:
            try:
                got = r.json() or {}
            except ValueError:
                got = None
            lines.append(V.shortcut_line(rec, got) if isinstance(got, dict) else
                         V.shortcut_line(rec, not_checked="Fabric's answer could not be read"))
        else:
            why = classify_http(status, getattr(r, "text", "") or "", f"the shortcut {rec['name']!r}").get("error") or f"HTTP {status}"
            if status == 403:
                why += " Reading a shortcut needs OneLake.Read.All or OneLake.ReadWrite.All on the sign-in."
            lines.append(V.shortcut_line(rec, not_checked=why.rstrip(".")))
    log("verify_shortcuts", shortcuts=len(records), verified=sum(1 for ln in lines if ln["state"] == V.VERIFIED),
        differs=sum(1 for ln in lines if ln["state"] == V.DIFFERS))
    return lines


def verify_mark(rv: dict) -> dict | None:
    """FIX2: the plan id and schema fingerprint Create wrote into the notebooks (plan_mark: the review's own), for the
    verifier's dry run; None for a review without a plan id, where the dry run uses the plan's own id as before."""
    mark = {k: rv.get(k) for k in ("plan_id", "schema_fingerprint") if rv.get(k)}
    return mark if mark.get("plan_id") else None


def run_verify(req: dict) -> dict:
    """The verifier on what this Krusgraph item built, as the signed-in user, on the plan the review left. Only reads."""
    from . import after_create as AC, review as R, server as S
    rv = R.read(req["review"])
    carried = R.carried_arguments(rv)
    keys, confirmed = carried["keys"] or None, carried["confirmed"] or None
    from . import verify_build as V
    items, built = {}, {}
    for c in req["created"]:                                       # the latest item of each kind this Krusgraph item built
        kind = VERIFY_KIND.get(c.get("output") or "")
        if kind and c.get("type") == V.TYPE_OF[kind]:              # a pipeline's Create also records its three notebooks
            items[kind] = {"id": c["id"], "name": c["name"]}       # AP3b: looked up by id, said by name
            built.setdefault(kind, []).append(c["name"])
        elif c.get("output") == "data_agent" and c.get("type") == "DataAgent":
            built.setdefault("data_agent", []).append(c["name"])
    ws = next((c["workspace"] for c in req["created"] if _GUID.match(c.get("workspace") or "")), None)
    cross = bool(ws) and ws.lower() != str(req["workspace"]).lower()
    skip = {}
    # W4: a build in another workspace is verified there too: the pipeline's dry run is rebuilt for the lakehouse its
    # notebooks are attached to (recorded at Create), else that workspace's first lakehouse by name, as Create's default
    attached = next((c.get("attached") for c in reversed(req["created"]) if c.get("type") == "Notebook" and c.get("attached")), "")
    shortcut_lines_read = read_shortcuts_back(req.get("shortcuts") or [])   # MLF: the schema shortcuts, read back
    if not items and shortcut_lines_read:
        out = V.result(shortcut_lines_read)
        out.pop("review_by_ai", None)
        out.update(next_steps=[], already_built=[], more=[],
                   note=NOTHING_CHANGED + " The verifier only reads: each shortcut with one GET; never a row value.")
        return _with_schema(out, req)
    if not items:
        return _with_schema({"label": "A check by rules, not a review by AI.", "summary": "Nothing to verify yet: this Krusgraph item has built "
                             "no semantic model, report, ontology, API, pipeline or App.", "lines": [], "counts": {"items": 0},
                             "next_steps": [], "note": NOTHING_CHANGED}, req)

    def adjust(plan):
        return apply_review(plan, rv)[0]
    build_in = S.BUILD_IN.set(ws if cross else None)               # n221: where the build went
    made = {c.get("output"): c.get("name") for c in req["created"] if c.get("output")}
    shared_on = S.SHARED_CUSTOMER.set(shared_customer_of(rv, made, req))   # MLC2: compared with the dry run that had it
    docs_on = S.DOCUMENT_LINKS.set(document_links_of(rv, req))      # DL2: the bridges, in the model and read back
    # FIX2: the plan id Create wrote into the silver and check notebooks is the review's (plan_mark), not the id of the
    # plan the review left; with a link rejected the two differ, and the notebooks read "differs" for that line alone.
    # The dry run here is rebuilt with the same mark, so the comparison is against the id actually used.
    mark = verify_mark(rv)
    jobs_on = S.PIPELINE_JOBS.set({"plan": mark} if mark else None)
    try:
        with S.plan_scope(adjust):
            from . import budget
            with budget.call():
                out = S._verify_built(req["workspace"], req["source"], items, req["schema"], keys, confirmed, None, None, skip=skip,
                                      silver_schema=req.get("silver_schema") or "", build_lakehouse=attached if cross else "",
                                      gold_schema=req.get("gold_schema") or "",
                                      key_checks=checked_keys(rv))   # W5: the key checks Create stood on (run_build_many)
    finally:
        S.PIPELINE_JOBS.reset(jobs_on)
        S.DOCUMENT_LINKS.reset(docs_on)
        S.SHARED_CUSTOMER.reset(shared_on)
        S.BUILD_IN.reset(build_in)
    out.pop("review_by_ai", None)                                  # the editor has no AI client beside it
    out.pop("checks", None)
    if shortcut_lines_read and isinstance(out.get("lines"), list):  # MLF: the shortcuts' lines first, the items' after
        merged = V.result(shortcut_lines_read + out["lines"], out.get("time_budget"), out.get("compared_with"))
        for k in ("summary", "counts", "lines", "result_lines", "fixes", "sql"):
            out[k] = merged[k]
    args = {"workspace": req["workspace"], "source": req.get("source_name") or req["source"], "schema": req["schema"]}
    steps = AC.next_steps("semantic_model" if built.get("semantic_model") else next(iter(built), "semantic_model"), args, built)
    todo = [s for s in steps["next_steps"] if s["step"] != "verify"]
    out["next_steps"] = [{"step": s["step"], "label": s["label"], "who": s["who"], "why": s["why"],
                          "how": EDITOR_HOW.get(s["step"], ""), **({"state": s["state"]} if s.get("state") else {})} for s in todo]
    for f in out.get("fixes") or []:                               # a state finding's one action comes first
        out["next_steps"].insert(0, {"step": f.get("action"), "label": f["label"], "who": "builder", "why": f["how"],
                                     "how": EDITOR_HOW["refresh"] if f.get("action") == "refresh_model" else f["how"], "item": f["item"]})
    out["already_built"] = steps["already_built"]
    out["keep_fresh"] = keep_fresh_block(req["created"])          # OPS1: the same proposal as /build and the MCP tools
    out["more"] = [{"step": m["step"], "label": m["label"] + " (a draft)", "who": m["who"], "why": m["why"], "how": EDITOR_HOW["dbt"]}
                   for m in steps["more"]]
    c = out["counts"]
    log("verify", items=c.get("items"), verified=c.get("verified"), differs=c.get("differs"), not_checked=c.get("not_checked"))
    out["note"] = NOTHING_CHANGED + " The verifier only reads: definitions, counts and run history; never a row value."
    return _with_schema(out, req)


# ------------------------------------------------------------------ WB10: downloads inside Fabric's frame -----------
# POST /workload/v1/file {filename, mime, content | content_base64}: keeps the file ten minutes and answers a signed,
# single-use path; the editor opens it with workloadClient.navigation.openBrowserTab (file_links.py says why). GET
# /workload/v1/file/<token> serves it once with Content-Disposition: attachment. The token is the only key: the new tab
# carries no bearer token. Logged: sizes and outcomes, never the name or the content.

def file_request(body) -> dict:
    from . import file_links as fl
    if not isinstance(body, dict):
        raise BadRequest("the body must be a JSON object")
    name, mime = body.get("filename"), body.get("mime")
    if not isinstance(name, str) or not name.strip() or len(name) > 200:
        raise BadRequest("'filename' is the file's name, at most 200 characters")
    if mime not in fl.MIMES:
        raise BadRequest(f"'mime' is one of {', '.join(sorted(fl.MIMES))}")
    text, b64 = body.get("content"), body.get("content_base64")
    if (text is None) == (b64 is None):
        raise BadRequest("send the file as 'content' (text) or as 'content_base64', one of them")
    if text is not None:
        if not isinstance(text, str):
            raise BadRequest("'content' is the file's text")
        data = text.encode("utf-8")
    else:
        import base64 as _b64
        import binascii
        try:
            data = _b64.b64decode(str(b64), validate=True)
        except (binascii.Error, ValueError):
            raise BadRequest("'content_base64' is not base64") from None
    if not data or len(data) > fl.MAX_BYTES:
        raise BadRequest(f"the file is empty or larger than {fl.MAX_BYTES // (1024 * 1024)} MB")
    return {"filename": name, "mime": mime, "data": data}


def run_file(req: dict) -> dict:
    from . import file_links as fl
    got = fl.offer(req["data"], req["filename"], req["mime"])
    log("file", offered=True, bytes=got["bytes"])
    return {**got, "note": "The link works once, for ten minutes. Nothing was written in Fabric."}


async def serve_file(request):
    from starlette.concurrency import run_in_threadpool
    from starlette.responses import PlainTextResponse, Response
    from . import file_links as fl
    got = await run_in_threadpool(fl.take, request.path_params.get("token", ""))
    headers = {**SECURITY_HEADERS, "Referrer-Policy": "no-referrer"}
    if isinstance(got, str):
        log("file", served=False, why=got)
        words = {"bad": "This download link is not valid.",
                 "expired": "This download link has expired (links work for ten minutes). Choose Download again in the item.",
                 "gone": "This download link was already used or has expired (each link works once). Choose Download again in the item."}[got]
        return PlainTextResponse(words, status_code=404 if got == "bad" else 410, headers=headers)
    data, name, mime = got
    log("file", served=True, bytes=len(data))
    return Response(data, media_type=mime, headers={**headers, "Content-Disposition": fl.disposition(name)})


def drawio_request(body) -> dict:
    """n228: POST /workload/v1/drawio {diagram: "map" | "data_flow", map | flow, name?} - the map or the data flow the
    editor is showing, as a draw.io file (drawio.py). The editor sends what an earlier answer gave it (/review's map,
    /build's flow), so this route reads nothing in Fabric and writes nothing: it turns that data into a file."""
    if not isinstance(body, dict) or body.get("diagram") not in ("map", "data_flow"):
        raise BadRequest('diagram: "map" or "data_flow"')
    diagram = body["diagram"]
    data = body.get("map" if diagram == "map" else "flow")
    if not isinstance(data, dict):
        raise BadRequest("map: the map of a review" if diagram == "map" else "flow: the data flow of a build")
    if diagram == "map":
        data = {"tables": _rows(data.get("tables"), "map.tables", ("name",), ("key",)),
                "relationships": _rows(data.get("relationships") or [], "map.relationships", ("source", "target"), ("source_cols", "target_cols")),
                **({"left_out": data["left_out"]} if isinstance(data.get("left_out"), str) else {})}
    else:
        data = {"columns": _rows(data.get("columns") or [], "flow.columns", ("id", "title"), limit=20),
                "nodes": _rows(data.get("nodes"), "flow.nodes", ("id", "column"), ("lines",)),
                "edges": _rows(data.get("edges") or [], "flow.edges", ("from", "to")),
                "notes": [n for n in data.get("notes") or [] if isinstance(n, str)][:50],
                "said": data.get("said") if isinstance(data.get("said"), str) else ""}
    return {"diagram": diagram, "data": data, "name": _text(body, "name", "krusgraph", 120), "workspace": "", "source_name": ""}


def run_drawio(req: dict) -> dict:
    from . import drawio
    title = f"{req['name']}: the map" if req["diagram"] == "map" else f"{req['name']}: the data flow"
    text = drawio.map_file(req["data"], title) if req["diagram"] == "map" else drawio.flow_file(req["data"], title)
    return drawio.answer(req["diagram"], req["name"], text)


def access_request(body) -> dict:
    """n213: POST /workload/v1/access {} - the organisation's trial or subscription in one line, for the editor. The
    editor calls it when the item opens, which is also what starts the trial (billing.decide). Takes no fields."""
    if body is not None and not isinstance(body, dict):
        raise BadRequest("the body must be a JSON object (or empty)")
    return {"workspace": "", "source_name": ""}


def access_answer(got: dict) -> dict:
    """n213: what the editor shows: one quiet line (`words`, empty when there is nothing to say), the state, the days
    left and the offer link. Never a user id or another tenant's anything."""
    from .guided_cleanup import access_flags
    from .prescan import access_flags as prescan_flags
    return {k: got[k] for k in ("state", "words", "days_left", "trial_ends", "offer_url", "notice") if k in got} | {
        "words": got.get("words") or ""} | access_flags() | prescan_flags()   # SWV1, PRESCAN1: {} while their switch is off


# ------------------------------------------------------------------ n200: health per data product -------------------

def health_request(body) -> dict:
    """n200: POST /workload/v1/health (docs/HEALTH.md). Read-only. Two forms: {workspace, source, products: [{name,
    plan_id}]}; or the Data product page's {workspace, item_id, product}, where the lakehouse and the plan id are read
    from the Krusgraph item's own definition (source.json and outputs.json)."""
    from . import health as H
    if not isinstance(body, dict):
        raise BadRequest("the body must be a JSON object")
    if "products" not in body and "source" not in body and body.get("item_id") is not None:
        ws, item = body.get("workspace"), body.get("item_id")
        if not isinstance(ws, str) or not _GUID.match(ws) or not isinstance(item, str) or not _GUID.match(item):
            raise BadRequest("'workspace' and 'item_id' are the Krusgraph item's workspace and item ids (GUIDs)")
        name = body.get("product")
        name = name.strip()[:200] if isinstance(name, str) and name.strip() else "this data product"
        out = {"workspace": ws.lower(), "item_id": item.lower(), "source": "", "source_name": "", "product_name": name}
        plan = body.get("plan_id")                                # n225: the plan of the data product's latest Create
        if plan is not None:
            if not isinstance(plan, str) or not H.PLAN_ID.match(plan):
                raise BadRequest("'plan_id' is the data product's plan as outputs.json records it (plan-<hex>)")
            out["plan_id"] = plan
        return out
    req = {"workspace": _text(body, "workspace"), "source": _text(body, "source"),
           "source_name": _text(body, "source_name", body.get("source"))}
    products = body.get("products")
    if not isinstance(products, list) or not 1 <= len(products) <= 50:
        raise BadRequest("'products' must be a list of 1 to 50 {name, plan_id}")
    out = []
    for x in products:
        if not isinstance(x, dict) or not isinstance(x.get("plan_id"), str) or not H.PLAN_ID.match(x["plan_id"]):
            raise BadRequest("each product needs plan_id as outputs.json records it (plan-<hex>)")
        name = x.get("name", x["plan_id"])
        if not isinstance(name, str) or not name.strip() or len(name) > 200:
            raise BadRequest("a product's name is a non-empty text of at most 200 characters")
        out.append({"name": name.strip(), "plan_id": x["plan_id"]})
    return {**req, "products": out}


def run_health(req: dict) -> dict:
    """n200: one health word per data product (green, amber, red, not checked yet) and the open findings of its latest
    run, read from the lakehouse's health table through its SQL analytics endpoint as the signed-in user. Nothing in
    Fabric changes; the answer holds names, rules, statuses and counts, never a row value."""
    from . import health as H, server as S
    headers = S._headers(None)
    if req.get("item_id"):                                        # the Data product page's form
        found = _health_target(req, headers)
        if found is None:
            return _with_word({"products": H.summarize([], [{"name": req["product_name"], "plan_id": "plan-000000"}]),
                               "table": "krusgraph.health", "read_as": "the signed-in user",
                               "note": "This Krusgraph item has no plan or lakehouse recorded yet: nothing to read. " + NOTHING_CHANGED})
        return _with_word(run_health({**req, **found, "item_id": None}))
    workspace = S._workspace_id(req["workspace"], headers)
    item = S._resolve_source(workspace, req["source"], headers)
    enabled = bool(item.get("schemas_enabled", True))
    execute = S._execute_factory(item, S.auth.sql(None))
    try:
        found = execute(H.exists_sql(enabled))                    # rows as dicts (platforms.fabric.connect)
        there = bool(found) and int(next(iter(found[0].values()), 0) or 0) > 0
        rows = list(execute(H.read_sql(enabled, sorted({p["plan_id"] for p in req["products"]})))) if there else []
    finally:
        getattr(execute, "close", lambda: None)()
    table = "krusgraph.health" if enabled else "dbo.krusgraph_health"
    return {"products": H.summarize(rows, req["products"]), "table": table, "read_as": "the signed-in user",
            "note": (("" if there else f"The table {table} does not exist yet: the pipeline has not run since it got its health "
                                       "step. ") + NOTHING_CHANGED + " The health table holds names, rules, statuses and counts, "
                     "never a row value.")}


def _health_target(req: dict, headers: dict) -> dict | None:
    """n200: the lakehouse whose health table the pipeline writes (source.json's target for a read-only source, else the
    source lakehouse) and the data product's plan id (outputs.json), read from the Krusgraph item's definition as the user."""
    import base64
    from . import health as H, product_life as life
    from .lineage import _definition_response
    r = _definition_response(f"{life.FABRIC}/v1/workspaces/{req['workspace']}/items/{req['item_id']}/getDefinition", headers)
    parts = (r.json().get("definition") or {}).get("parts", [])
    outputs = life.outputs_of_definition(parts) or {}
    source = {}
    for p in parts:
        if p.get("path") == "source.json":
            try:
                source = json.loads(base64.b64decode(p.get("payload") or "").decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                source = {}
    # n225: the plan the page sent (its latest Create's), else outputs.json's latest Create, else the product's
    plan = req.get("plan_id") or (outputs.get("plan") or {}).get("plan_id") or ((outputs.get("product") or {}).get("plan") or {}).get("plan_id")
    if not plan:
        marks = [(c.get("plan") or {}).get("plan_id") for c in outputs.get("created") or [] if isinstance(c, dict)]
        plan = next((m for m in reversed(marks) if m), None)
    target = source.get("target") or {}
    lakehouse = target.get("itemId") or (source.get("itemId") if str(source.get("itemType", "")).lower() == "lakehouse" else None)
    # n221: a build in another workspace than the source's keeps its lakehouse's workspace with it (target.workspaceId)
    ws = (target.get("workspaceId") if target.get("itemId") else None) or source.get("workspaceId") or req["workspace"]
    if not plan or not H.PLAN_ID.match(str(plan)) or not lakehouse:
        return None
    return {"workspace": ws, "source": lakehouse, "source_name": target.get("displayName") or source.get("displayName") or lakehouse,
            "products": [{"name": req["product_name"], "plan_id": plan}]}


# W2 (the founder, 23 November 2026: "red, 7 failed in the latest run" after a run that succeeded). A check that fails the
# run (keys, orphans, the gold views' rows and sums, a missing table) raises in the check notebook, so after a run that
# succeeded the failures can only be checks that do not stop it: freshness, a source table not written for more than
# FRESHNESS_FAIL_INTERVALS schedule intervals (one day each without a schedule). The founder's demo source was written days
# before, so each of its seven tables failed freshness. The pipeline now writes that as a warning when it has no schedule
# (health.health_spec "scheduled"), and the words say which checks failed and on what.
CHECK_WORDS = {"freshness": "the source table was last written longer ago than the schedule allows",
               "key": "a key is not unique or has NULLs", "orphans": "references without their row",
               "join_rows": "a gold view does not keep its fact table's rows", "join_sums": "a gold view changes a sum",
               "row_count": "a table or view is missing", "drift": "the source no longer matches the plan",
               "proven": "a proven rule broke", "quarantine": "rows were set aside"}


def failed_checks(findings: list[dict], most: int = 3) -> str:
    """The failed findings by check, in one line: "freshness 7 (shop.addresses, shop.audit_log, shop.categories and 4
    more: the source table was last written longer ago than the schedule allows)". "" when no finding names its check."""
    by: dict[str, list[str]] = {}
    for f in findings:
        if f.get("status") == "fail" and f.get("check"):
            by.setdefault(str(f["check"]), []).append(str(f.get("object") or ""))
    parts = []
    for check, objs in by.items():
        named = [o for o in objs if o]
        shown = ", ".join(named[:most]) + (f" and {len(named) - most} more" if len(named) > most else "")
        why = CHECK_WORDS.get(check, "")
        inside = "; ".join(x for x in (shown, why) if x)
        parts.append(f"{check} {len(objs)}" + (f" ({inside})" if inside else ""))
    return "; ".join(parts)


def _with_word(out: dict) -> dict:
    """n200: the one product's word at the top, as the Data product page reads it (word, words, checked_at)."""
    p = (out.get("products") or [{}])[0]
    fails = sum(f["status"] == "fail" for f in p.get("findings", []))
    warns = sum(f["status"] == "warn" for f in p.get("findings", []))
    words = ("every check passed in the latest run" if p.get("health") == "green" else
             ", ".join(x for x in (f"{fails} failed" if fails else "", f"{warns} warning(s)" if warns else "") if x) + " in the latest run"
             if p.get("findings") else "the pipeline has not written a health row for this plan yet")
    detail = failed_checks(p.get("findings") or [])
    if detail:
        words += f": {detail}"                                      # W2: which checks failed, never just a number
    # n225: the run and the plan the word comes from, so the page never shows an older run's result as current
    return {**out, "word": p.get("health"), "status": p.get("health"), "words": words, "checked_at": p.get("checked_at"),
            "run_id": p.get("run_id"), "plan_id": p.get("plan_id")}


# ------------------------------------------------------------------ LC3: the Lifecycle tab in the item ---------------
# docs/LIFECYCLE-DESIGN.md section 6 and 5.5, docs/PIPELINE-CARE.md "The Lifecycle view". The item's Lifecycle tab shows
# the same record /app's Lifecycle view writes (lifecycle.py, in the Files of the lakehouse with the health table) and
# lets the person approve, reject or undo from the item, with /app's rules: every action below is guided_care's and
# guided_build's own (the report, lifecycle_view, reject, undo_preview, undo_confirm, versions_diff; Approve is AP2's
# dry run and confirm on the product's basis, with the reason required here). Nothing of the record's logic is here.
#
# The data product is this Krusgraph item, read on each "view" from its own definition as the signed-in person
# (guided_care.model_product: outputs.json, source.json, review.json), so Fabric decides whether they may read it. Its
# state (the report just read, a dry run's token, an Undo's token) is kept per person and item (`sid`: a keyed hash of
# tenant, user and item, never the ids): another person, or the same person in another item, cannot use it. Writes
# happen only on approve_confirm (then approve_item, one item at a time, in the dry run's order), reject and
# undo_confirm, each after its own dry run or dialog; Fabric checks the person's rights on each write.
LIFECYCLE_ACTIONS = ("view", "approve_preview", "approve_confirm", "approve_item", "approve_state", "reject",
                     "undo_preview", "undo_confirm", "versions",
                     "fix_preview", "fix_confirm", "fix_recount", "fix_undo_preview", "fix_undo_confirm")   # FIX1 (care_fix.py)
LIFECYCLE_WRITES = ("approve_confirm", "approve_item",      # Create's licence (billing.CREATE_ROUTES), as /build
                    "fix_confirm", "fix_undo_confirm")      # FIX1: a guided fix and its Undo write one definition
LIFECYCLE_NAMES_MAX = 20
LIFECYCLE_NOTE = "Nothing is written to Fabric until you confirm."
ITEM_SESSION = ("Krusgraph keeps this record in its server's memory for you and this item only; it is gone after two "
                "hours, or sooner if Krusgraph's server restarts.")
APPROVE_NEEDS_REASON = "Say why you approve it: the reason is kept with the decision."
_LC_ID = re.compile(r"^[A-Za-z0-9_-]{1,80}$")


def lifecycle_request(body) -> dict:
    """POST /workload/v1/lifecycle {workspace, item_id, action, ...}: workspace and item_id are the Krusgraph item's
    (GUIDs). Per action: reject {proposal, reason}, approve_confirm {token, names, reason}, approve_item {run, kind},
    approve_state {operation_id}, undo_preview {change}, undo_confirm {token, names, reason?}, versions {a, b}."""
    if not isinstance(body, dict):
        raise BadRequest("the body must be a JSON object")
    ws, item, act = body.get("workspace"), body.get("item_id"), body.get("action")
    if not isinstance(ws, str) or not _GUID.match(ws) or not isinstance(item, str) or not _GUID.match(item):
        raise BadRequest("'workspace' and 'item_id' are the Krusgraph item's workspace and item ids (GUIDs)")
    if act not in LIFECYCLE_ACTIONS:
        raise BadRequest(f"'action' is one of {', '.join(LIFECYCLE_ACTIONS)}")
    out = {"workspace": ws.lower(), "item_id": item.lower(), "action": act, "source": "", "source_name": "",
           "dry_run": act not in LIFECYCLE_WRITES}
    for k in ("proposal", "token", "change", "a", "b", "run", "kind", "operation_id", "fix"):
        v = body.get(k)
        if v is not None:
            if not isinstance(v, str) or not _LC_ID.match(v):
                raise BadRequest(f"'{k}' is the id an earlier answer gave")
            out[k] = v
    if body.get("reason") is not None:
        if not isinstance(body["reason"], str) or len(body["reason"]) > 600:
            raise BadRequest("'reason' is one line of text, at most 600 characters")
        out["reason"] = body["reason"]
    _fix_arguments(body, out)                                   # FIX1: option, winner, columns
    names = body.get("names")
    if names is not None:
        if (not isinstance(names, list) or len(names) > LIFECYCLE_NAMES_MAX
                or not all(isinstance(n, str) and 0 < len(n) <= 256 for n in names)):
            raise BadRequest(f"'names' is the list of item names the dry run showed, at most {LIFECYCLE_NAMES_MAX}")
        out["names"] = list(names)
    return out


def _fix_arguments(body: dict, out: dict) -> None:
    """FIX1: a guided fix's option (care_fix.WRITING or other_key), the winner column of a de-duplication step and the
    columns of another key, checked for shape only; care_fix checks them against the table."""
    from .care_fix import MAX_KEY_COLUMNS, OPTIONS
    if body.get("option") is not None:
        if body["option"] not in {o for opts in OPTIONS.values() for o in opts}:
            raise BadRequest("'option' is one the fix's card offers")
        out["option"] = body["option"]
    if body.get("winner") is not None:
        if not isinstance(body["winner"], str) or not 0 < len(body["winner"]) <= 128:
            raise BadRequest("'winner' is the name of one column of the table")
        out["winner"] = body["winner"]
    cols = body.get("columns")
    if cols is not None:
        if (not isinstance(cols, list) or not 0 < len(cols) <= MAX_KEY_COLUMNS
                or not all(isinstance(c, str) and 0 < len(c) <= 128 for c in cols)):
            raise BadRequest(f"'columns' is 1 to {MAX_KEY_COLUMNS} column names of the table")
        out["columns"] = list(cols)


def lifecycle_identity(claims: dict, item_id: str) -> dict:
    """Who acts (the record's who: display name and Entra object id, never the tenant id or a token), the operations'
    owner, and the state's key for this person in this item."""
    from . import operations
    owner = operations.owner_of(claims)
    return {"actor": {"name": who(claims), "oid": str(claims.get("oid") or claims.get("sub") or "")[:64]}, "owner": owner,
            "sid": "wl-" + hashlib.sha256(f"{owner}|{item_id}".encode()).hexdigest()[:40]}


class _PersonTokens:
    """The route's tokens with the `who` /app's session tokens carry (guided_build.flow reads the person's decisions by
    it): here the person in this item. Every token still comes from the on-behalf-of exchange."""

    def __init__(self, base, who_: str) -> None:
        self._base, self.who = base, who_

    def __getattr__(self, name):
        return getattr(self._base, name)


def _product_id(item_id: str) -> str:
    return "item-" + hashlib.sha256(item_id.encode()).hexdigest()[:24]


def _item_product(tokens, sid: str, req: dict) -> dict | None:
    """This Krusgraph item as a data product (guided_care.model_product), read as the person, kept for them in this
    item under its fixed id. None when it has built nothing or lacks its plan."""
    from . import guided_care as C, product_life as life, server as S
    with S.workload_tokens(tokens):
        headers = S._headers(None)
        listed = S._workspace_items(req["workspace"], headers)
        it = next((i for i in listed if str(i.get("id") or "").lower() == req["item_id"]
                   and life.MODEL_TYPES.match(str(i.get("type") or ""))), None)
        if it is None:
            return None
        parts = S._item_definition_parts(req["workspace"], "items", it["id"], headers)
        name = next((str(w.get("name") or "") for w in S._workspaces(headers)
                     if str(w.get("id") or "").lower() == req["workspace"]), "")
    p = C.model_product({"id": req["workspace"], "name": name}, it, parts)
    if p is None:
        return None
    pid = _product_id(req["item_id"])
    p["id"], p["where"] = pid, name
    C._state(sid)["products"][pid] = p
    return p


def _storage_steps(app_id: str | None) -> list[str]:
    """The Entra admin centre steps that add Azure Storage's delegated user_impersonation to the workload's app."""
    app = WORKLOAD_APP_NAME + (f" (Application (client) ID {app_id})" if app_id else "")
    return [f"Entra admin centre (entra.microsoft.com) → App registrations → All applications → {app}.",
            "API permissions → Add a permission → APIs my organization uses → Azure Storage → Delegated permissions.",
            "Tick user_impersonation → Add permissions.",
            "Grant admin consent for your organisation (a Global Administrator or Privileged Role Administrator) → Yes.",
            "Reload the Fabric tab and open the item again, so the next sign-in carries the permission."]


def _for_item(out: dict, app_id: str | None) -> dict:
    """/app's words where the item says otherwise: where a session-only record lives, how to open it again, and for a
    missing consent the Entra steps the item shows for every permission."""
    if not isinstance(out, dict):
        return out
    text = json.dumps(out, ensure_ascii=False)
    text = text.replace("Open /app again.", "Open the Lifecycle tab again.")
    out = json.loads(text)
    for where in (out.get("where"),):
        if not isinstance(where, dict):
            continue
        if where.get("stored") == "session":
            where["words"] = [w if "server's memory" not in w else ITEM_SESSION for w in where.get("words") or []]
        if isinstance(where.get("consent"), dict):
            where["consent"] = {**where["consent"], "kind": "consent", "entra_steps": _storage_steps(app_id)}
    return out


def run_lifecycle(req: dict) -> dict:
    """LC3: one action of the item's Lifecycle tab, as the signed-in person (see above)."""
    from . import guided_build as B, guided_care as C, server as S
    base = S._WORKLOAD_TOKENS.get()
    tokens = _PersonTokens(base, req["sid"])
    sid, act, pid = req["sid"], req["action"], _product_id(req["item_id"])
    app_id = getattr(base, "app_id", None)
    stale = {"error": "Read the Lifecycle tab again: what it showed is no longer kept for you.", "kind": "stale",
             "hint": "Choose Read again; nothing was written."}

    if act == "view":
        p = _item_product(tokens, sid, req)
        if p is None:
            return {"error": "This Krusgraph item has built nothing yet, or its plan is not saved: there is no data product "
                             "to keep a record of.", "kind": "not_found",
                    "hint": "Create the pipeline first; the Lifecycle tab shows what its runs propose."}
        rep = C.report(tokens, sid, pid)
        if rep.get("error"):
            return _for_item(rep, app_id)
        out = C.lifecycle_view(tokens, sid, pid)
        if not out.get("error"):
            out["report"] = {"say": rep.get("say"), "code": rep.get("code"), "budget": rep.get("budget"),
                             "fixes": rep.get("fixes") or []}             # FIX1: the guided fixes (care_fix.py)
            out["header"] = LIFECYCLE_NOTE
            out.pop("approve", None)                            # the item asks for Approve's dry run by action, not by args
            out["can_approve"] = "approve_words" in out
        return _for_item(out, app_id)

    if act == "approve_state":                                  # reads the operation of one item being written
        return _for_item(B.item_state(tokens, sid, req.get("operation_id", ""), req["owner"]), app_id)
    if act == "approve_item":
        return _for_item(B.create_item(tokens, sid, req.get("run", ""), req.get("kind", ""), req["owner"]), app_id)
    if act == "approve_confirm":
        why = " ".join(str(req.get("reason") or "").split())
        if not why:
            return {"error": APPROVE_NEEDS_REASON, "kind": "bad_request"}
        got = B.confirm(tokens, sid, req.get("token", ""), req.get("names") or [], why, req["actor"])
        return _for_item(got, app_id)

    p = C.product(sid, pid)
    if p is None or "code" not in p:
        return stale
    if act.startswith("fix_"):                                  # FIX1: care_fix's own dry runs and confirms
        from .care_fix import handle
        return _for_item(handle(act, tokens, sid, {**req, "product": pid}, req["actor"]), app_id)
    if act == "approve_preview":
        view = C.lifecycle_view(tokens, sid, pid)
        if view.get("error"):
            return _for_item(view, app_id)
        if "approve" not in view:
            return {"error": "No open proposal here is mended by updating the build in place.", "kind": "bad_request",
                    "hint": "Read the Lifecycle tab again."}
        args = view["approve"]
        basis = C.basis(sid, pid)
        c = {k: str(p["c"][k]) for k in ("workspace", "source", "schema")}
        try:
            target = B.target_of(tokens, c, args.get("target"))
        except ValueError as e:
            return {"error": str(e), "kind": "bad_request"}
        update = list(basis["update"]) if basis.get("update") is not None else list(args.get("update") or [])
        got = B.dry_run(tokens, sid, c, target, update, basis)
        if not got.get("error"):
            got["header"] = LIFECYCLE_NOTE
            got["reason_needed"] = APPROVE_NEEDS_REASON
        return _for_item(got, app_id)
    if act == "reject":
        return _for_item(C.reject(tokens, sid, pid, req.get("proposal", ""), req.get("reason", ""), req["actor"]), app_id)
    if act == "undo_preview":
        return _for_item(C.undo_preview(tokens, sid, pid, req.get("change", "")), app_id)
    if act == "undo_confirm":
        return _for_item(C.undo_confirm(tokens, sid, req.get("token", ""), req.get("names") or [], req.get("reason", ""),
                                        req["actor"]), app_id)
    return _for_item(C.versions_diff(tokens, sid, pid, req.get("a", ""), req.get("b", "")), app_id)
