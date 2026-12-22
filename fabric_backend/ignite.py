"""Round IGF1 (14 December 2026): three small additions from Microsoft Fabric's Ignite 2026 releases, behind one operator
switch, KRUSGRAPH_IGNITE (off by default; "1", "true", "yes" or "on" switches it on). Off, every tool answer, the tool
listing and the website are byte for byte what they were before IGF1 (tests/test_igf1_ignite.py).

1. SQL analytics endpoint metadata sync. plan_backend and validate_plan read a lakehouse through its SQL analytics
   endpoint, whose metadata may not list a Delta table written minutes ago. With the switch on, both offer Fabric's
   "Refresh Sql Endpoint Metadata" call before they read, and send it when the call says refresh_metadata=true; the
   answer says how it went under `sql_endpoint_metadata`, and the read goes ahead whatever the refresh answered.
   Microsoft Learn, "Items - Refresh Sql Endpoint Metadata" (REST API, SQLEndpoint; updated 17 November 2026, read
   14 December 2026): POST https://api.fabric.microsoft.com/v1/workspaces/{workspaceId}/sqlEndpoints/{sqlEndpointId}/
   refreshMetadata; request body optional (recreateTables, tables [{schema, tableNames}] at most 25, timeout, default 15
   minutes); "When omitted or empty, all tables are refreshed"; 200 with TableSyncStatuses {value: [{tableName, status
   Success | Failure | NotRun, error, ...}]}, or 202 with Location, x-ms-operation-id and Retry-After (a long running
   operation); "The caller must have contributor or higher workspace role"; required delegated scope Item.ReadWrite.All.
   Learn, "Long running operations" (updated 1 December 2026, read 14 December 2026): poll GET /v1/operations/{id}, then
   GET /v1/operations/{id}/result. The endpoint's id is the lakehouse's properties.sqlEndpointProperties.id. Krusgraph
   sends an empty body (all tables; recreateTables is never sent) and waits a bounded time.
2. The semantic model as a data source of the data agent. create_data_agent takes semantic_model (a semantic model of
   the workspace, name or id, or "built" for the one Krusgraph built from this source and schema) and adds it as one more
   data source of the agent, dry run first, changing Fabric only with dry_run=false. Learn, "Staging - Create
   Datasource" (REST API, DataAgent; updated 15 September 2026, read 14 December 2026): POST .../dataAgents/{id}/staging/
   datasources {type: FabricItem, itemReference: {referenceType: ById, itemId, workspaceId}}; DataAgentSupportedItemType
   lists "SemanticModel" ("Power BI semantic model."); "Data Agent configuration management is currently in Preview";
   201, or 202 with x-ms-operation-id; scopes Item.ReadWrite.All or DataAgent.ReadWrite.All. Learn, "Data Agent item
   definition" (updated 11 February 2026, read 14 December 2026): a data source's datasource.json under
   Files/Config/draft/{dataSourceType}-{dataSourceName}/ with $schema, artifactId, workspaceId, displayName and type,
   whose values include semantic_model; the dry run shows that part for reference, the write uses the staging call
   above (as the rest of data_agent.py does). Learn, "Fabric data agent creation" (updated 11 December 2026): the agent
   uses "Natural language to DAX (NL2DAX) for Power BI datasets (Semantic Models)". Learn, "Configure semantic model
   sources in Fabric data agent" (updated 11 December 2026): configuring the source in the agent is in preview and
   initially needs Write permission on the model; topics are not yet available for semantic model sources. So the model
   gets no examples, topics, instructions or selection from Krusgraph.
3. Capacity answers name workspace-level surge protection. An answer of kind capacity or throttled gets
   `surge_protection`: where a capacity admin finds it, and the Learn page. Learn, "Manage surge protection" (updated
   20 November 2026, read 14 December 2026), section "Workspace-level surge protection": it "caps how much compute a
   single workspace can consume, so no one workspace monopolizes the capacity"; enabled under OneLake catalog > Govern >
   Capacities, the capacity, Surge protection, Workspace consumption; it needs admin access to the capacity and works
   only with provisioned capacity (not F0). Krusgraph never changes a capacity setting.

No AI; nothing here deletes anything. Not tried against a Fabric tenant by us: unit-tested with the REST calls mocked.
"""
from __future__ import annotations

import copy
import json
import os

ENV = "KRUSGRAPH_IGNITE"
_ON = {"1", "true", "yes", "on"}
READ_ON = "14 December 2026"
FABRIC = "https://api.fabric.microsoft.com"

REFRESH_DOC = {"title": "Items - Refresh Sql Endpoint Metadata (Fabric REST API)",
               "url": "https://learn.microsoft.com/en-us/rest/api/fabric/sqlendpoint/items/refresh-sql-endpoint-metadata",
               "read": READ_ON}
LRO_DOC = {"title": "Long running operations (Fabric REST API)",
           "url": "https://learn.microsoft.com/en-us/rest/api/fabric/articles/long-running-operation", "read": READ_ON}
SOURCE_DOC = {"title": "Staging - Create Datasource (Fabric REST API, DataAgent)",
              "url": "https://learn.microsoft.com/en-us/rest/api/fabric/dataagent/staging/create-datasource", "read": READ_ON}
DEFINITION_DOC = {"title": "Data Agent item definition",
                  "url": "https://learn.microsoft.com/en-us/rest/api/fabric/articles/item-management/definitions/data-agent-definition",
                  "read": READ_ON}
SEMANTIC_DOC = {"title": "Configure semantic model sources in Fabric data agent",
                "url": "https://learn.microsoft.com/en-us/fabric/data-science/data-agent-semantic-model-sources", "read": READ_ON}
SURGE_DOC = {"title": "Manage surge protection, Workspace-level surge protection",
             "url": "https://learn.microsoft.com/en-us/fabric/enterprise/surge-protection#workspace-level-surge-protection",
             "read": READ_ON}

REFRESH_SCOPE = "Item.ReadWrite.All"
REFRESH_ROLE = "Contributor or higher on the workspace"
MAX_FAILED_NAMED = 10                      # tables named in an answer whose sync did not succeed
POLL_SECONDS, MAX_POLLS = 3, 10            # about half a minute of waiting at most; the read goes ahead after that

# The parameters IGF1 adds. Off, they are left out of tools/list (listing) and ignored by the tools.
PARAMS = {"plan_backend": ("refresh_metadata",), "validate_plan": ("refresh_metadata",),
          "create_data_agent": ("semantic_model",)}
SURGE_KINDS = ("capacity", "throttled")


def on(environ=None) -> bool:
    """KRUSGRAPH_IGNITE, read at every call (and at every listing)."""
    return (environ if environ is not None else os.environ).get(ENV, "").strip().lower() in _ON


def listing(tools: list, environ=None) -> list:
    """tools/list as before IGF1 when the switch is off: the parameters in PARAMS are taken out of a copy of each
    tool's inputSchema (the registered tool is not changed). On, the listing is returned as it is."""
    if on(environ):
        return tools
    out = []
    for t in tools:
        hide = PARAMS.get(getattr(t, "name", ""))
        schema = getattr(t, "inputSchema", None) or getattr(t, "input_schema", None)
        if not hide or not isinstance(schema, dict) or not any(h in (schema.get("properties") or {}) for h in hide):
            out.append(t)
            continue
        schema = copy.deepcopy(schema)
        for h in hide:
            schema.get("properties", {}).pop(h, None)
            if h in (schema.get("required") or []):
                schema["required"] = [r for r in schema["required"] if r != h]
        field = "inputSchema" if hasattr(t, "inputSchema") else "input_schema"
        out.append(t.model_copy(update={field: schema}))
    return out


def with_key(text, key: str, value):
    """`text` (a JSON object as a tool answers it) with `key` added; unchanged when value is None or text is not an
    object."""
    if value is None or not isinstance(text, str):
        return text
    try:
        data = json.loads(text)
    except ValueError:
        return text
    if not isinstance(data, dict):
        return text
    data[key] = value
    return json.dumps(data, indent=2, default=str)


# ------------------------------------------------------------------ 1. metadata sync ------------------------------------

def _call(workspace_id: str, endpoint_id: str) -> str:
    return f"POST {FABRIC}/v1/workspaces/{workspace_id}/sqlEndpoints/{endpoint_id}/refreshMetadata"


def offer(workspace_id: str, endpoint_id: str) -> dict:
    """What the answer says when the call did not ask for a refresh."""
    return {"state": "offered",
            "words": ("This lakehouse is read through its SQL analytics endpoint, whose metadata may not list tables written "
                      "a few minutes ago yet. Pass refresh_metadata=true to ask Fabric to refresh the endpoint's metadata "
                      "first (all tables; no data is changed), then read."),
            "call": _call(workspace_id, endpoint_id), "body": {}, "delegated_scope": REFRESH_SCOPE, "role": REFRESH_ROLE,
            "source": REFRESH_DOC}


def _tables(body) -> dict:
    """TableSyncStatuses → counts per status and the tables that did not succeed (names only, at most a few)."""
    rows = (body or {}).get("value") if isinstance(body, dict) else None
    if not isinstance(rows, list):
        return {}
    counts: dict[str, int] = {}
    failed = []
    for r in rows:
        st = str((r or {}).get("status") or "Unknown")
        counts[st] = counts.get(st, 0) + 1
        if st != "Success" and len(failed) < MAX_FAILED_NAMED:
            failed.append({"table": r.get("tableName"), "status": st,
                           **({"error": (r.get("error") or {}).get("errorCode")} if (r.get("error") or {}).get("errorCode") else {})})
    return {"tables": counts, **({"not_synced": failed} if failed else {})}


def refresh(requests, headers: dict, workspace_id: str, lakehouse_id: str, wait=None, keep_body: bool = False) -> dict:
    """Ask Fabric once to refresh the metadata of the lakehouse's SQL analytics endpoint, and wait a bounded time. Best
    effort: the answer says how it went, nothing is raised, and the caller reads either way. TBL1 (table_gap.py):
    `keep_body` adds Fabric's refusal text (`body`, at most 2000 characters) to a refused answer, so the explicit
    "Sync SQL endpoint" can tell a missing scope from a workspace role; IGF1's answers are as before without it."""
    from .deploy import wait_operation
    wait = wait or wait_operation
    base = {"source": REFRESH_DOC}
    try:
        r = requests.get(f"{FABRIC}/v1/workspaces/{workspace_id}/lakehouses/{lakehouse_id}", headers=headers, timeout=30)
        if r.status_code >= 400:
            return {"state": "not_sent", "why": f"the lakehouse could not be read (HTTP {r.status_code})", **base}
        ep = (((r.json() or {}).get("properties") or {}).get("sqlEndpointProperties") or {}).get("id")
        if not ep:
            return {"state": "not_sent", "why": "the lakehouse has no SQL analytics endpoint id yet", **base}
        call = _call(workspace_id, ep)
        r = requests.post(f"{FABRIC}/v1/workspaces/{workspace_id}/sqlEndpoints/{ep}/refreshMetadata", headers=headers,
                          json={}, timeout=60)
        said = {"body": str(getattr(r, "text", "") or "")[:2000]} if keep_body and r.status_code >= 400 else {}
        if r.status_code in (401, 403):
            return {"state": "refused", "http": r.status_code, "call": call,
                    "words": (f"Fabric refused the refresh (HTTP {r.status_code}). It needs the {REFRESH_SCOPE} permission "
                              f"and the {REFRESH_ROLE} role; the read below went ahead without it."), **said, **base}
        if r.status_code >= 400:
            return {"state": "refused", "http": r.status_code, "call": call,
                    "words": f"Fabric did not refresh the metadata (HTTP {r.status_code}); the read below went ahead.", **said, **base}
        if r.status_code == 202:
            op = (getattr(r, "headers", None) or {}).get("x-ms-operation-id")
            if not op:
                return {"state": "accepted", "call": call, "words": "Fabric accepted the refresh; the read below did not wait for it.", **base}
            retry = (getattr(r, "headers", None) or {}).get("Retry-After")
            done = wait(op, headers, POLL_SECONDS, MAX_POLLS, retry_after=float(retry) if str(retry or "").isdigit() else None)
            status = str(done.get("status") or "Unknown")
            if status != "Succeeded":
                return {"state": status.lower(), "call": call, "operation": op, "lro": LRO_DOC,
                        "words": (f"The refresh had not succeeded when the read began ({status}); it may still run in Fabric. "
                                  "The read below went ahead."), **base}
            res = requests.get(f"{FABRIC}/v1/operations/{op}/result", headers=headers, timeout=30)
            body = res.json() if res.status_code < 400 and getattr(res, "text", "") else {}
            return {"state": "refreshed", "call": call, "operation": op, **_tables(body), "lro": LRO_DOC,
                    "words": "Fabric refreshed the endpoint's metadata before the read.", **base}
        body = r.json() if getattr(r, "text", "") else {}
        return {"state": "refreshed", "call": call, **_tables(body),
                "words": "Fabric refreshed the endpoint's metadata before the read.", **base}
    except Exception as exc:  # noqa: BLE001 — the read goes ahead; the answer says why there was no refresh
        return {"state": "failed", "why": type(exc).__name__, "words": "The refresh could not be sent; the read below went ahead.", **base}


def sync(requests, headers: dict, workspace_id: str, item: dict, asked: bool, wait=None) -> dict | None:
    """Item 1 for one call of plan_backend or validate_plan: None for a source that is not a lakehouse (nothing to say),
    else the offer, or with `asked` the refresh's outcome."""
    if (item or {}).get("type") != "Lakehouse" or not item.get("id"):
        return None
    if asked:
        return refresh(requests, headers, workspace_id, item["id"], wait)
    try:
        r = requests.get(f"{FABRIC}/v1/workspaces/{workspace_id}/lakehouses/{item['id']}", headers=headers, timeout=30)
        ep = (((r.json() or {}).get("properties") or {}).get("sqlEndpointProperties") or {}).get("id") if r.status_code < 400 else None
    except Exception:  # noqa: BLE001
        ep = None
    return offer(workspace_id, ep or "{sqlEndpointId}")


# ------------------------------------------------------------------ 2. semantic model source -------------------------------

SEMANTIC_STATUS = ("Microsoft's status: data agent configuration management through this API is a preview (Learn, "
                   f"{SOURCE_DOC['title']}); configuring a semantic model source inside the agent is a preview too (Learn, "
                   f"{SEMANTIC_DOC['title']}). Not tried by us.")
SEMANTIC_IN_FABRIC = "In Fabric, open the agent and add the semantic model as a data source there."


def semantic_source(item_id: str, workspace_id: str) -> dict:
    """The staging data source for a semantic model: a FabricItem reference (DataAgentSupportedItemType SemanticModel)."""
    return {"type": "FabricItem", "itemReference": {"referenceType": "ById", "itemId": item_id, "workspaceId": workspace_id}}


def definition_part(name: str, item_id: str, workspace_id: str) -> dict:
    """The same source as Microsoft documents it in the agent's item definition, shown for reference (not sent)."""
    return {"path": f"Files/Config/draft/semantic_model-{name}/datasource.json",
            "content": {"$schema": "1.0.0", "artifactId": item_id, "workspaceId": workspace_id, "displayName": name,
                        "type": "semantic_model"},
            "source": DEFINITION_DOC}


def find_model(items: list[dict], want: str, built: list[str] | None) -> tuple[dict | None, str]:
    """The semantic model `want` names among the workspace's items (name or id, case does not matter), or with "built"
    the one Krusgraph built from this source and schema. (item, why-not)."""
    models = [i for i in items or [] if i.get("type") == "SemanticModel"]
    w = (want or "").strip().lower()
    if w == "built":
        names = {str(n).lower() for n in built or []}
        hits = [i for i in models if str(i.get("displayName") or "").lower() in names]
        if len(hits) == 1:
            return hits[0], ""
        if not hits:
            return None, ("Krusgraph has not built a semantic model from this source and schema in this workspace. Run "
                          "create_semantic_model first, or name the model.")
        return None, f"Krusgraph built {len(hits)} semantic models from this source and schema; name the one to add."
    hit = next((i for i in models if w in (str(i.get("displayName") or "").lower(), str(i.get("id") or "").lower())), None)
    return (hit, "") if hit else (None, f"No semantic model named {want!r} in this workspace.")


def add_semantic_model(requests, headers: dict, stage: str, source: dict, check, error_cls, poll_seconds: int = 3,
                       max_polls: int = 60) -> dict:
    """The semantic model as one more data source of the agent, reused when the agent already has it. A missing
    permission raises (kind consent, as every other step of apply); any other refusal is said and the agent stands."""
    from .deploy import wait_operation
    ref = source["itemReference"]
    url = f"{stage}/datasources"

    def mine(rows):
        return next((d for d in rows if (d.get("itemReference") or {}).get("itemId") == ref.get("itemId")), None)
    have = mine(check(requests.get(url, headers=headers, timeout=60), "listing data sources").get("value", []))
    if have:
        return {"state": "reused", "datasource_id": have.get("id"), "words": f"semantic model data source reused ({have.get('id')})"}
    r = requests.post(url, headers=headers, json=source, timeout=60)
    if r.status_code in (401, 403):
        raise error_cls("adding the semantic model as a data source", r.status_code, getattr(r, "text", ""))
    if r.status_code >= 400:
        return {"state": "refused", "http": r.status_code,
                "words": (f"the semantic model was not added as a data source (HTTP {r.status_code}); the agent's other data "
                          f"source stands. {SEMANTIC_IN_FABRIC}")}
    try:
        body = r.json() if r.text else {}
    except ValueError:
        body = {}
    op = (getattr(r, "headers", None) or {}).get("x-ms-operation-id")
    if op and not body.get("id"):
        wait_operation(op, headers, poll_seconds, max_polls)
        body = mine(check(requests.get(url, headers=headers, timeout=60), "listing data sources").get("value", [])) or body
    return {"state": "added", "datasource_id": body.get("id"), "words": f"semantic model data source added ({body.get('id')})"}


# ------------------------------------------------------------------ 3. surge protection ----------------------------------

SURGE = {"words": ("If other workspaces on the same capacity use most of its compute, a capacity admin can set "
                   "workspace-level surge protection, which Microsoft describes as capping how much compute a single "
                   "workspace can consume over a rolling 24 hours. It does not resume a paused capacity or assign one. "
                   "Krusgraph never changes capacity settings."),
         "where": "OneLake catalog → Govern → Capacities → the capacity → Surge protection → Workspace consumption",
         "who": "A capacity admin",
         "note": "Microsoft's page: surge protection works only with provisioned capacity, not F0.",
         "source": SURGE_DOC}


def with_surge(text):
    """An answer of kind capacity or throttled with `surge_protection` added when the switch is on; any other answer,
    and every answer when it is off, unchanged."""
    if not isinstance(text, str) or not on() or '"kind"' not in text:
        return text
    try:
        data = json.loads(text)
    except ValueError:
        return text
    if not isinstance(data, dict) or data.get("kind") not in SURGE_KINDS or "surge_protection" in data:
        return text
    data["surge_protection"] = dict(SURGE)
    return json.dumps(data, indent=2, default=str)
