"""A Fabric Data Agent over the source, built from the plan: instructions (tables, keys, relationships with their
rules, join paths) and a handful of example question/T-SQL pairs, created or updated through the public REST API.

REST surface used (microsoft/fabric-rest-api-specs [a96c37a] dataAgent/swagger.json, examples/, read 25 Oct 2026):
- POST /workspaces/{ws}/dataAgents {displayName, description}  (Items_CreateDataAgent; CreateDataAgentWithoutDefinition.json)
- PATCH .../dataAgents/{id}/staging/settings {aiInstructions}  (Staging_UpdateSettings)
- GET/POST .../staging/datasources — {type: LakehouseTables, lakehouseReference: {referenceType: ById, itemId, workspaceId}}
  for a lakehouse, {type: FabricItem, itemReference: {...}} for a warehouse, SQL database, mirrored database …
  (CreateStagingDataAgentDatasource.json, CreateStagingDataAgentWarehouseDatasource.json)
- PATCH .../staging/datasources/{dsId} {instructions, description}  (Staging_UpdateDatasource)
- GET .../staging/datasources/{dsId}/elements?rootId=…, PATCH …/elements?id=… {isSelected}  (schema elements)
- GET/POST/PATCH .../staging/datasources/{dsId}/fewshots {question, query}  (Staging_*DatasourceFewshot)
- POST .../dataAgents/{id}/staging/publish {publishedDescription}  (Items_PublishDataAgent)
Scopes per swagger: Item.ReadWrite.All for create/update; the staging routes also accept DataAgent.ReadWrite.All.
The create-with-definition variant exists (CreateDataAgent.json shows parts under Files/Config/…) but its part
format is documented only in an article this environment could not fetch, so this module uses the staging API,
whose bodies the specification defines in full. Nothing here deletes anything.

Columns the privacy rules flag by name (privacy.py: a person's name, an e-mail address, ...) are left out of the
instructions' column lists and of the examples' SELECT and GROUP BY, the key standing in, as in answer_query_draft;
the instructions name them so the agent leaves them out too. show_personal_data=true keeps them.

n185, one layer (the founder, 9 November 2026: after the pipeline wrote silver tables and gold views, demo_lh_agent's
data source had shop.orders and silver.orders ticked alike, so the agent saw two copies of every table). The tables
were matched by name only; now by schema too. A draft can carry `layers`, each the instructions, tables and examples
written for one schema of the lakehouse (silver first when it was asked for, the source last); apply walks the data
source's schema tree once (Staging_ListDatasourceElements: Schema, Tables, Table, MaterializedViews, MaterializedView),
takes the first layer whose tables are all there, selects exactly those and deselects the plan's tables in the other
layers' schemas (UpdateDataSourceElementRequest isSelected false: "the element configuration is preserved and restored
when re-selected"). Tables Krusgraph does not know are never touched.

n185, examples: the documented definition (Learn, "Data Agent item definition", ms.date 2026-01-21) has per data
source datasource.json and fewshots.json, in draft/ and, once published, published/; its stage_config.json has only
aiInstructions. The few-shots are what the portal calls "Example queries" ("When a user asks a question against a
data source, the Data Agent automatically retrieves the most relevant examples—typically the top four", Learn
data-agent-example-queries, ms.date 2025-09-11); neither documents a place for the questions the chat suggests. After
writing them, apply reads each example's validationStatus (Valid, Invalid, Validating; DataAgentFewshot) back, since
"queries that don't pass validation aren't sent to the agent".

OC13, an ontology as another data source (create_data_agent's `ontology`; 11 December 2026, public sources only): the
staging API's FabricItem data source takes an ontology: DataAgentSupportedItemType lists "Ontology" ("An ontology.") and
the limitations say "Fewshots aren't supported for Semantic Model and Ontology datasources"
(microsoft/fabric-rest-api-specs f9be01f, dataAgent/definitions.json and swagger.json, commit of 8 December 2026; Learn,
"Staging - Create Datasource", updated 15 September 2026, lists the same values). Learn, "Use Ontology as context in
Fabric data agent" (updated 10 December 2026): "This feature is in preview"; the ontology "provides semantic meaning but
isn't the query execution endpoint"; the preview runtime is recommended; entity selection is not supported. So the
ontology is added as its own data source (POST .../staging/datasources {type: FabricItem, itemReference}), reused when
the agent already has it, and given nothing else: no examples, no topics, no selection. A refusal other than a missing
permission is reported and the rest of the agent stands. Not tried by us.
"""
from __future__ import annotations

import contextvars
import time

from .multi_schema import source_object as _so, schema_words as _sw
from . import privacy
from .evidence import qi
from .multi_schema import qt as _qt
from .infer import Plan, RULES
from .paths import shortest_paths, sql_for

MAX_FEWSHOTS = 10

# W2 (the founder's Create of 23 November 2026 in another workspace: the agent's data source was the build lakehouse, rightly,
# yet its card said "selected 0 of 7 tables in silver (silver)" after the pipeline's run had succeeded, Fabric showed "No
# tables selected yet", and the examples were "Invalid object name 'silver.order_items'"). The data source's schema tree
# (Staging_ListDatasourceElements) and the examples' validation both go through the lakehouse's SQL analytics endpoint,
# whose metadata sync finds new Delta tables some time after they are written ("SQL analytics endpoint metadata sync",
# Learn, data-engineering/sql-analytics-endpoint-metadata-sync.md, ms.date 2026-11-09: "The SQL analytics endpoint
# automatically detects the change and updates its SQL metadata via a background process"). At Create the tables do not
# exist yet; right after the run they may not be listed yet. So the Model editor's call after the run (and its "Select
# tables now") sets TABLE_WAITS: when the chosen layer's tables are not all in the tree, apply asks Fabric once to refresh
# the endpoint's metadata (the same article: "Refresh with the REST API ... Refresh SQL analytics endpoint metadata",
# POST /v1/workspaces/{ws}/sqlEndpoints/{id}/refreshMetadata; best effort, its failure is only reported) and reads the
# tree again after each wait, at most len(TABLE_WAITS) more times. Never a loop without an end.
TABLE_WAITS: contextvars.ContextVar[tuple] = contextvars.ContextVar("krusgraph_agent_table_waits", default=())
AFTER_RUN_WAITS = (10, 20, 30)                                    # seconds; one minute in all, then the card says why
METADATA_DOC = "https://learn.microsoft.com/fabric/data-engineering/sql-analytics-endpoint-metadata-sync#manual-refresh"
# Krusgraph's own tables in a layer's schema (the silver notebook's quarantine; health has a schema of its own): never
# selected for the agent, and deselected when Fabric shows them selected.
OWN_TABLE_PREFIX = "krusgraph_"


def personal(plan: Plan, show: bool = False) -> dict[tuple[str, str], dict]:
    """{(table, column): finding} for the columns the privacy rules flag, or none when the caller asked to see them."""
    return {} if show else privacy.personal_columns(plan.schema)


def instructions(plan: Plan, source_name: str, schema: str, personal_data: dict | None = None) -> str:
    personal_data = personal_data or {}
    lines = [f"You answer questions about the {source_name} data ({_sw(schema)}) with T-SQL on its SQL analytics endpoint. "
             "Use only the tables, keys and relationships below; they were inferred from the names and checked where noted, "
             "and every one carries the rule that produced it.", "", "Tables and keys:"]
    for t in plan.schema:
        key, rule = plan.keys.get(t.name, ([], "K3"))
        cols = [c for c in t.column_names if (t.name, c) not in personal_data or c in key]
        lines.append(f"- {_so(schema, t.name)}: columns {', '.join(cols)}; key {'+'.join(key) if key else 'none'} (rule {rule})")
    lines += ["", "Relationships (join conditions):"]
    for r in plan.relationships:
        on = " AND ".join(f"{r.source}.{a} = {r.target}.{b}" for a, b in zip(r.source_cols, r.target_cols))
        lines.append(f"- {r.source} -> {r.target}: {on} (rule {r.rule}, many-to-one)")
    if plan.keyless:
        lines.append(f"\nTables without a key (do not join to them as a dimension): {', '.join(plan.keyless)}")
    if plan.ambiguous:
        lines.append("\nColumns that could point at two tables and must not be joined without asking: "
                     + "; ".join(f"{a['table']}.{a['column']} ({' or '.join(a['candidates'])})" for a in plan.ambiguous))
    if personal_data:
        lines.append("\nColumns that look like personal data by name, left out of the lists above: "
                     + "; ".join(f"{f['table']}.{f['column']} ({f['rule']}: {f['what']})" for f in privacy.findings(personal_data))
                     + ". Do not select, group by or show them; group by the table's key instead.")
    from .draft_totals import rule_lines
    if (more := rule_lines(plan)):                                       # DRAFTSUM1: only with KRUSGRAPH_TRUE_TOTALS on
        lines += ["", "Rows and signs for a total:", *more]
    lines += ["", "Rules: " + "; ".join(f"{k} = {v.split(' (')[0]}" for k, v in RULES.items() if k != "confirmed"),
              "", "Always quote identifiers with square brackets, qualify tables with the schema, and prefer the relationships above over guessing joins."]
    return "\n".join(lines)


def fewshots(plan: Plan, schema: str, limit: int = MAX_FEWSHOTS, personal_data: dict | None = None) -> list[dict]:
    """5–10 question/T-SQL pairs: a count per fact-like table, a 'per dimension' count per relationship, and one
    multi-hop join from paths.join_path. Deterministic order. A label column in `personal_data` gives way to the
    target's key, and the join's columns leave those columns out."""
    personal_data = personal_data or {}
    out: list[dict] = []
    in_deg = {r.target for r in plan.relationships}
    facts = [t.name for t in plan.schema if t.name not in in_deg and any(r.source == t.name for r in plan.relationships)]
    for f in facts:
        out.append({"question": f"How many rows are there in {f}?", "query": f"SELECT COUNT_BIG(*) AS row_count FROM {_qt(schema, f, qi)}"})
    for r in plan.relationships:
        if len(r.source_cols) != 1:
            continue
        label = next((c for c in plan.schema[r.target].column_names if c.lower() in ("name", "title", "label", "description")), r.target_cols[0])
        if (r.target, label) in personal_data:
            label = r.target_cols[0]                                   # the key stands in, as in answer_query_draft
        out.append({"question": f"Which {r.target} have the most rows in {r.source}?",
                    "query": (f"SELECT TOP (10) t.{qi(label)}, COUNT_BIG(*) AS {qi(r.source + '_count')} FROM {_qt(schema, r.source, qi)} AS s "
                              f"JOIN {_qt(schema, r.target, qi)} AS t ON s.{qi(r.source_cols[0])} = t.{qi(r.target_cols[0])} "
                              f"GROUP BY t.{qi(label)} ORDER BY {qi(r.source + '_count')} DESC")})
    # the longest of the shortest paths between two keyed tables, as one worked example
    best: tuple[int, str, str, list] | None = None
    names = [t.name for t in plan.schema if t.name in plan.keys]
    for a in names:
        for b in names:
            if a < b:
                paths = shortest_paths(plan, a, b, limit=1)
                if paths and (best is None or len(paths[0]) > best[0]):
                    best = (len(paths[0]), a, b, paths[0])
    if best and best[0] >= 2:
        via = [(r.target if fwd else r.source) for r, fwd in best[3]][:-1]       # the tables between start and end
        through = f" through {', '.join(via[:-1])} and {via[-1]}" if len(via) > 1 else (f" through {via[0]}" if via else "")
        out.append({"question": f"Show {best[1]} joined to {best[2]}{through}.",
                    "query": sql_for(plan, best[1], best[3], top=100, leave_out=set(personal_data), quiet=privacy.quiet_keys(personal_data))})
    return out[:limit]


def on_schema(plan: Plan, schema: str) -> Plan:
    """The same plan over the copies of its tables in another schema (the silver tables keep the source's names)."""
    from dataclasses import replace
    tables = {n: replace(t, schema=schema) for n, t in plan.schema.tables.items()}
    return replace(plan, schema=replace(plan.schema, tables=tables, schema=schema))


def draft(plan: Plan, info: dict, name: str, schema: str, show_personal_data: bool = False, validation: dict | None = None,
          layers: list[dict] | None = None) -> dict:
    """What create_data_agent would create: settings, data source, selected tables, few-shots and the REST calls. Since
    n130 the instructions, data source instructions and description, and the 3–5 examples come from agent_context
    (business names, checked joins, repeated amounts, answer_query_draft over safe joins); `validation` is
    validate_plan's full answer when the call counted the plan."""
    from . import agent_context
    flagged = personal(plan, show_personal_data)
    ctx = agent_context.build(plan, info.get("item_name") or "source", schema, flagged, validation, show_personal_data,
                              info.get("item_kind") or "Lakehouse")
    kind = info.get("item_kind") or "Lakehouse"
    from . import agent_topics

    def extras(p: Plan, sch: str, shots: list[dict]) -> dict:              # DA2: topics and templates for one layer
        j = agent_context.joins(p, validation)
        a = agent_context.repeated_amounts(p, validation)
        out = agent_topics.build(p, sch, j, validation, a, flagged, taken={f["question"] for f in shots})
        return out if kind in agent_topics.SQL_KINDS else {**out, "topics": [], "topic_chars": 0, "topics_left_out": []}
    base = extras(plan, schema, ctx["fewshots"])
    if kind == "Lakehouse":
        datasource = {"type": "LakehouseTables", "lakehouseReference": {"referenceType": "ById", "itemId": info.get("item_id"), "workspaceId": info.get("workspace_id")}}
    else:
        datasource = {"type": "FabricItem", "itemReference": {"referenceType": "ById", "itemId": info.get("item_id"), "workspaceId": info.get("workspace_id")}}
    ws = info.get("workspace_id")
    variants = []
    for lay in layers or []:                                       # n185: the same agent written for another layer
        if lay["layer"] == "gold":
            variants.append({"layer": "gold", "schema": lay["schema"], "tables": list(lay["tables"]), "kinds": ("MaterializedView", "Table"),
                             "instructions": ctx["instructions"] + "\n\n## Layer\nAnswer from the gold views in schema "
                             f"{lay['schema']} ({', '.join(lay['tables'])}): one wide view per fact table, joined by the plan's keys. "
                             # n209: the views carry each join key once, so the agent must not ask for orders_order_id
                             "Each join key appears once, under the referencing column's name (order_id, not orders_order_id); "
                             "the joined tables' other columns are named table_column.",
                             "datasource_instructions": ctx["datasource_instructions"], "datasource_description": ctx["datasource_description"],
                             # DA2: no topics on the gold views (already joined; the layer text says how), but one
                             # example per view from its checked joins
                             "fewshots": [], "topics": [],
                             "templates": agent_topics.gold_templates(lay.get("views") or [], lay["schema"], plan)})
        elif lay["layer"] == "silver":
            sp = on_schema(plan, lay["schema"])
            c = agent_context.build(sp, info.get("item_name") or "source", lay["schema"], flagged, validation, show_personal_data, kind)
            x = extras(sp, lay["schema"], c["fewshots"])
            variants.append({"layer": "silver", "schema": lay["schema"], "tables": [t.name for t in plan.schema], "kinds": ("Table",),
                             "instructions": c["instructions"], "datasource_instructions": c["datasource_instructions"],
                             "datasource_description": c["datasource_description"], "fewshots": c["fewshots"],
                             "topics": x["topics"], "templates": x["templates"]})
    if variants:
        variants.append({"layer": "source", "schema": schema, "tables": [t.name for t in plan.schema], "kinds": ("Table",),
                         "instructions": ctx["instructions"], "datasource_instructions": ctx["datasource_instructions"],
                         "datasource_description": ctx["datasource_description"], "fewshots": ctx["fewshots"],
                         "topics": base["topics"], "templates": base["templates"]})
    sql_source = kind in agent_topics.SQL_KINDS
    return {
        "layers": variants, "schema": schema,
        "name": name, "instructions": ctx["instructions"],
        "datasource": datasource, "datasource_instructions": ctx["datasource_instructions"],
        "datasource_description": ctx["datasource_description"],
        "tables_to_select": [t.name for t in plan.schema], "fewshots": ctx["fewshots"], "context": ctx["context"],
        "personal_left_out": privacy.findings(flagged),
        # DA2: topics (preview, SQL data sources on the preview runtime) and example-query templates from checked joins
        "topics": base["topics"], "templates": base["templates"],
        "topics_note": (f"{len(base['topics'])} topic file(s), {base['topic_chars']} characters of the documented 1,000,000 per data "
                        "source; topics are a preview feature for SQL data sources on the preview runtime"
                        + (f"; left out: {', '.join(x['topic'] for x in base['topics_left_out'])}" if base["topics_left_out"] else "")
                        if sql_source else f"no topics: Learn documents topics for SQL data sources only, not for {kind}"),
        "rest": [f"POST /v1/workspaces/{ws}/dataAgents (or reuse the item named {name!r})",
                 f"PATCH /v1/workspaces/{ws}/dataAgents/{{id}}/staging/settings",
                 f"POST /v1/workspaces/{ws}/dataAgents/{{id}}/staging/datasources (once; reused if it exists)",
                 "PATCH …/staging/datasources/{dsId} (instructions, description); PATCH …/elements?id=… isSelected for the tables above",
                 "POST or PATCH …/staging/datasources/{dsId}/fewshots, one per example and template",
                 "PUT …/staging/datasources/{dsId}/topics?fileName=krusgraph-<area>.md (text/markdown), one per topic; "
                 "only files named krusgraph-*.md are written, nothing is deleted",
                 f"POST /v1/workspaces/{ws}/dataAgents/{{id}}/staging/publish"],
        "delegated_scope": "Item.ReadWrite.All (staging routes also accept DataAgent.ReadWrite.All)",
    }


ONTOLOGY_DOC = {"title": "Use Ontology as context in Fabric data agent",
                "url": "https://learn.microsoft.com/en-us/fabric/data-science/data-agent-ontology-sources",
                "date": "10 December 2026"}
ONTOLOGY_STATUS = (f"Microsoft's status: preview (Learn, {ONTOLOGY_DOC['title']}, {ONTOLOGY_DOC['date']}), best on the "
                   "agent's preview runtime. Not tried by us.")
ONTOLOGY_IN_FABRIC = "In Fabric, open the agent → Add sources → Add an ontology, and choose it."


def ontology_source(item: dict) -> dict:
    """OC13: the staging data source for an ontology item ({id, workspaceId}) of the workspace: a FabricItem reference."""
    return {"type": "FabricItem", "itemReference": {"referenceType": "ById", "itemId": item.get("id"),
                                                    "workspaceId": item.get("workspaceId")}}


def add_ontology(requests, headers: dict, stage: str, source: dict, poll_seconds: int = 3, max_polls: int = 60) -> dict:
    """OC13: the ontology as one more data source of the agent, reused when the agent already has it. A missing
    permission raises (kind consent, as every other step); any other refusal is said, and the agent stands."""
    from .deploy import wait_operation
    ref = source["itemReference"]
    url = f"{stage}/datasources"

    def mine(rows):
        return next((d for d in rows if (d.get("itemReference") or {}).get("itemId") == ref.get("itemId")), None)
    have = mine(_check(requests.get(url, headers=headers, timeout=60), "listing data sources").get("value", []))
    if have:
        return {"state": "reused", "datasource_id": have.get("id"), "words": f"ontology data source reused ({have.get('id')})"}
    r = requests.post(url, headers=headers, json=source, timeout=60)
    if r.status_code in (401, 403):
        raise RestError("adding the ontology as a data source", r.status_code, getattr(r, "text", ""))
    if r.status_code >= 400:
        return {"state": "refused", "http": r.status_code,
                "words": f"the ontology was not added as a data source (HTTP {r.status_code}); the agent's other data "
                         f"source stands. {ONTOLOGY_IN_FABRIC}"}
    try:
        body = r.json() if r.text else {}
    except ValueError:
        body = {}
    op = (getattr(r, "headers", None) or {}).get("x-ms-operation-id")
    if op and not body.get("id"):
        wait_operation(op, headers, poll_seconds, max_polls)
        body = mine(_check(requests.get(url, headers=headers, timeout=60), "listing data sources").get("value", [])) or body
    return {"state": "added", "datasource_id": body.get("id"), "words": f"ontology data source added ({body.get('id')})"}


# ------------------------------------------------------------------ Agent Guard (AG2) ---------

GUARD_RULE = ("Agent Guard: every example query and template Krusgraph writes for the agent is read by query_check "
              "against the plan before it is written. One that sums or averages a header amount over a one-to-many join "
              "(fan-out), or joins on columns the plan has no relationship for, or on part of a relationship's columns, "
              "is dropped and named here with the reason; none is rewritten. One the reader cannot read is kept and "
              "named as not read.")


def _guard_reason(r: dict) -> str | None:
    """Why query_check's answer `r` refuses an example, or None."""
    if r.get("status") != "read":
        return None
    if r.get("fan_out"):
        w = r["fan_out"][0]
        return f"fan-out: {w['aggregate']}: {w['warning']}"
    for j in r.get("joins") or []:
        if j["status"] in ("not_covered", "partial"):
            what = "a join the plan does not cover" if j["status"] == "not_covered" else "a join on part of a relationship"
            return f"{what}: {j['on'] or ', '.join(j['between'])}: {j['why']}"
    return None


def guard(spec: dict, plan: Plan, validation: dict | None = None) -> dict:
    """AG2: check every example query and template of a draft (and of its source and silver layers) with query_check;
    drop the refused ones from the spec in place. Returns the report create_data_agent shows. Gold layers name views,
    which are not tables of the plan: their templates are left as they are and said so."""
    from . import query_check
    seen: dict[tuple[str, str], dict] = {}
    dropped: list[dict] = []
    not_read: list[dict] = []
    not_checked: list[str] = []

    def run(p: Plan, items: list[dict], where: str) -> list[dict]:
        keep = []
        for x in items or []:
            k = (p.schema.schema, x["query"])
            if k not in seen:
                seen[k] = query_check.check(p, x["query"], validation)
                r = seen[k]
                why = _guard_reason(r)
                if why:
                    dropped.append({"question": x["question"], "where": where, "why": why})
                elif r.get("status") == "could_not_read":
                    not_read.append({"question": x["question"], "where": where, "reason": r["reason"]})
            if _guard_reason(seen[k]) is None:
                keep.append(x)
        return keep

    spec["fewshots"] = run(plan, spec.get("fewshots"), "example queries")
    spec["templates"] = run(plan, spec.get("templates"), "templates")
    for lay in spec.get("layers") or []:
        if lay.get("layer") == "gold":
            if lay.get("templates"):
                not_checked.append(f"{len(lay['templates'])} template(s) on the gold views of {lay['schema']}: the views are "
                                   "not tables of the plan, so query_check cannot read them against it")
            continue
        p = plan if lay.get("layer") == "source" else on_schema(plan, lay["schema"])
        where = "" if lay.get("layer") == "source" else f" ({lay['layer']} layer, schema {lay['schema']})"
        lay["fewshots"] = run(p, lay.get("fewshots"), "example queries" + where)
        lay["templates"] = run(p, lay.get("templates"), "templates" + where)
    out = {"summary": (f"{len(seen)} example query(ies) and template(s) checked against the plan: {len(dropped)} dropped, "
                       f"{len(not_read)} not read (kept), {len(seen) - len(dropped) - len(not_read)} kept"),
           "rule": GUARD_RULE, "dropped": dropped, "not_read": not_read}
    if not_checked:
        out["not_checked"] = not_checked
    out["instructions"] = ("The agent instructions list the plan's relationships under Handling common topics and tell the "
                           "agent to join only on them (Relationships (Agent Guard)).")
    return out


def _check(r, what: str) -> dict:
    if r.status_code >= 400:
        raise RestError(what, r.status_code, getattr(r, "text", ""))
    try:
        return r.json() if r.text else {}
    except ValueError:
        return {}


class RestError(Exception):
    def __init__(self, what: str, status: int, body: str) -> None:
        super().__init__(f"{what}: HTTP {status}")
        self.what, self.status, self.body = what, status, body


def apply(spec: dict, workspace: str, headers: dict, publish: bool = True, poll_seconds: int = 3, max_polls: int = 60,
          sleep=time.sleep) -> dict:
    """Create or update the agent from a draft. Idempotent: the agent, its data source and its few-shots are matched by
    name / item / question and updated in place; nothing is deleted. Returns a step log and the agent id."""
    import requests
    from .deploy import FABRIC, find_item, wait_operation
    base = f"{FABRIC}/v1/workspaces/{workspace}/dataAgents"
    log: list[str] = []
    agent_id = find_item(workspace, spec["name"], headers, "DataAgent")
    if agent_id:
        log.append(f"reused data agent {spec['name']!r} ({agent_id})")
    else:
        from .folders import with_folder                    # FOLDER1: the Krusgraph item's folder, during its build only
        r = requests.post(base, headers=headers, json=with_folder({"displayName": spec["name"], "description": "Created by Krusgraph from the inferred plan"},
                                                                  "DataAgent"), timeout=60)
        body = _check(r, "creating the data agent")
        op = r.headers.get("x-ms-operation-id")
        if op:
            s = wait_operation(op, headers, poll_seconds, max_polls)
            if s.get("status") != "Succeeded":
                return {"status": s.get("status", "Failed"), "log": log + [f"create operation {op} ended {s.get('status')}"], **({"http": s["http"]} if s.get("http") else {})}
        agent_id = body.get("id") or find_item(workspace, spec["name"], headers, "DataAgent")
        log.append(f"created data agent {spec['name']!r} ({agent_id})")
    stage = f"{base}/{agent_id}/staging"
    ds_ref = spec["datasource"].get("lakehouseReference") or spec["datasource"].get("itemReference")
    existing = _check(requests.get(f"{stage}/datasources", headers=headers, timeout=60), "listing data sources").get("value", [])
    ds = next((d for d in existing if (d.get("lakehouseReference") or d.get("itemReference") or {}).get("itemId") == ds_ref.get("itemId")), None)
    if ds:
        log.append(f"reused data source {ds.get('id')}")
    else:
        r = requests.post(f"{stage}/datasources", headers=headers, json=spec["datasource"], timeout=60)
        ds = _check(r, "adding the data source")
        op = r.headers.get("x-ms-operation-id")
        if op and not ds.get("id"):
            wait_operation(op, headers, poll_seconds, max_polls)
            existing = _check(requests.get(f"{stage}/datasources", headers=headers, timeout=60), "listing data sources").get("value", [])
            ds = next((d for d in existing if (d.get("lakehouseReference") or d.get("itemReference") or {}).get("itemId") == ds_ref.get("itemId")), ds)
        log.append(f"added data source {ds.get('id')}")
    ds_id = ds.get("id")
    elements_url = f"{stage}/datasources/{ds_id}/elements"
    tree = _tree(requests, headers, elements_url)                    # n185: one walk, every table with its schema
    waited = None
    waits = tuple(TABLE_WAITS.get() or ())
    if waits and tree is not None and missing_tables(preferred_layer(spec), tree):   # W2: the endpoint has not listed them yet
        tree, waited = wait_for_tables(requests, headers, elements_url, spec, tree, waits, sleep)
    layer = choose_layer(spec, tree)
    use = layer or {"instructions": spec["instructions"], "datasource_instructions": spec["datasource_instructions"],
                    "datasource_description": spec.get("datasource_description"), "fewshots": spec["fewshots"]}
    _check(requests.patch(f"{stage}/settings", headers=headers, json={"aiInstructions": use["instructions"]}, timeout=60), "setting the instructions")
    log.append("instructions set")
    _check(requests.patch(f"{stage}/datasources/{ds_id}", headers=headers, json={"instructions": use["datasource_instructions"], **({"description": use["datasource_description"]} if use.get("datasource_description") else {})}, timeout=60), "setting data source instructions")
    log.append("data source instructions set")
    selection = select_layer(requests, headers, elements_url, tree, spec, layer)
    if waited:
        selection["waited"] = waited
        if selection.get("missing"):
            selection["words"] += (f". The lakehouse's SQL analytics endpoint did not list them after {waited['attempts']} reading(s) "
                                   f"over about {waited['seconds']} s (its metadata sync is behind the run's writes); "
                                   "choose Select tables now on this card in a minute")
    log.append(selection["words"])
    topics = use.get("topics") if layer else spec.get("topics")
    log.append(write_topics(requests, headers, f"{stage}/datasources/{ds_id}/topics", topics or []))
    shots = list(use["fewshots"]) + [{"question": t["question"], "query": t["query"]}
                                     for t in ((use.get("templates") if layer else spec.get("templates")) or [])]
    have = {f.get("question"): f for f in _check(requests.get(f"{stage}/datasources/{ds_id}/fewshots", headers=headers, timeout=60), "listing examples").get("value", [])}
    added = updated = 0
    for shot in shots:
        old = have.get(shot["question"])
        if old and old.get("query") == shot["query"]:
            continue
        if old:
            _check(requests.patch(f"{stage}/datasources/{ds_id}/fewshots/{old['id']}", headers=headers, json={"query": shot["query"]}, timeout=60), "updating an example")
            updated += 1
        else:
            _check(requests.post(f"{stage}/datasources/{ds_id}/fewshots", headers=headers, json=shot, timeout=60), "adding an example")
            added += 1
    log.append(f"examples: {added} added, {updated} updated, {len(shots) - added - updated} unchanged")
    examples = example_status(requests, headers, f"{stage}/datasources/{ds_id}/fewshots", [f["question"] for f in shots])
    onto = None
    if spec.get("ontology_source"):                                   # OC13: before publishing, so it goes live with the rest
        onto = add_ontology(requests, headers, stage, spec["ontology_source"], poll_seconds, max_polls)
        log.append(onto["words"])
    sm = None
    if spec.get("semantic_model_source"):                             # IGF1 (ignite.py): only with KRUSGRAPH_IGNITE on
        from .ignite import add_semantic_model
        sm = add_semantic_model(requests, headers, stage, spec["semantic_model_source"], _check, RestError, poll_seconds, max_polls)
        log.append(sm["words"])
    published = False
    if publish:
        _check(requests.post(f"{stage}/publish", headers=headers, json={"publishedDescription": spec.get("published_description") or "Published by Krusgraph from the inferred plan"}, timeout=60), "publishing")
        log.append("published")
        published = True
    return {"status": "Succeeded", "id": agent_id, "datasource_id": ds_id, "log": log, "selection": selection,
            "examples": examples, "published": published, **({"ontology": onto} if onto else {}),
            **({"semantic_model": sm} if sm else {})}


def write_topics(requests, headers: dict, url: str, topics: list[dict]) -> str:
    """DA2: each topic file by Staging - Upload Datasource Topic (PUT …/topics?fileName=…, text/markdown; "If a file with the
    same name already exists, it is replaced"). Only Krusgraph's own file names (krusgraph-*.md); nothing is deleted.
    Topics are a preview of the preview runtime: a refusal is reported in the log, and the rest of the agent stands."""
    from .agent_topics import TOPIC_PREFIX
    if not topics:
        return "topics: none to write"
    done, failed = 0, []
    for t in topics:
        if not t["file_name"].startswith(TOPIC_PREFIX) or not t["file_name"].endswith(".md"):
            failed.append(f"{t['file_name']} (not a Krusgraph topic file name)")
            continue
        r = requests.put(url, headers={**headers, "Content-Type": "text/markdown"}, params={"fileName": t["file_name"]},
                         data=t["markdown"].encode("utf-8"), timeout=60)
        if r.status_code >= 400:
            failed.append(f"{t['file_name']} (HTTP {r.status_code})")
        else:
            done += 1
    words = f"topics: {done} of {len(topics)} written"
    if failed:
        words += ("; not written: " + ", ".join(failed) + ". Topics are a preview for SQL data sources on the preview runtime: "
                  "switch the agent to the preview runtime in Fabric, then run Create again")
    return words


def _tree(requests, headers: dict, url: str) -> list[dict] | None:
    """Every Table and MaterializedView element of the data source with the schema it sits in ("" without schemas), or
    None when the tree is not shaped as the specification's ElementType describes it."""
    try:
        out, stack, seen, known = [], [(None, "")], 0, 0
        while stack and seen < 4000:
            node, schema = stack.pop()
            params = {"rootId": node} if node else {}
            for el in _check(requests.get(url, headers=headers, params=params, timeout=60), "listing schema elements").get("value", []):
                seen += 1
                t = el.get("type")
                known += t in ("Root", "Schemas", "Schema", "Tables", "Table", "Views", "View", "Column", "Files", "Directory",
                               "MaterializedViews", "MaterializedView")
                if t in ("Table", "MaterializedView"):
                    out.append({**el, "schema": schema})
                elif el.get("hasSubElements") and t in ("Root", "Schemas", "Schema", "Tables", "MaterializedViews"):
                    stack.append((el["id"], el.get("displayName", "") if t == "Schema" else schema))
        return out if known else None
    except RestError:
        raise
    except Exception:  # noqa: BLE001 — an unexpected tree shape is reported, not fatal
        return None


def preferred_layer(spec: dict) -> dict | None:
    """The layer the agent is meant to read: the draft's first (silver or gold before the source); None without layers."""
    layers = spec.get("layers") or []
    return layers[0] if layers else None


def missing_tables(layer: dict | None, tree: list[dict] | None) -> list[str]:
    """W2: the layer's tables the schema tree does not list (in its schema, of its kinds), in the layer's order."""
    if not layer or tree is None or layer.get("layer") == "source":
        return []
    have = {e.get("displayName", "").lower() for e in tree
            if e["schema"].lower() == layer["schema"].lower() and e.get("type") in layer["kinds"]}
    return [t for t in layer["tables"] if t.lower() not in have]


def refresh_sql_metadata(requests, headers: dict, spec: dict, poll_seconds: int = 3, max_polls: int = 10) -> dict:
    """W2: ask Fabric once to sync the SQL analytics endpoint of the agent's lakehouse with its Delta tables (Learn,
    sql-analytics-endpoint-metadata-sync.md, "Manual refresh"; the endpoint's id is the lakehouse's
    properties.sqlEndpointProperties.id, deploy.sql_endpoint_id_for_lakehouse). Best effort: {status, ...} says how it
    went and nothing is raised. Only a LakehouseTables data source has such an endpoint."""
    from .deploy import FABRIC, wait_operation
    ref = (spec.get("datasource") or {}).get("lakehouseReference") or {}
    if (spec.get("datasource") or {}).get("type") != "LakehouseTables" or not ref.get("itemId") or not ref.get("workspaceId"):
        return {"status": "not_asked", "why": "the data source is not a lakehouse"}
    ws = ref["workspaceId"]
    try:
        r = requests.get(f"{FABRIC}/v1/workspaces/{ws}/lakehouses/{ref['itemId']}", headers=headers, timeout=30)
        ep = ((_check(r, "reading the lakehouse").get("properties") or {}).get("sqlEndpointProperties") or {}).get("id")
        if not ep:
            return {"status": "not_asked", "why": "the lakehouse has no SQL analytics endpoint id yet"}
        r = requests.post(f"{FABRIC}/v1/workspaces/{ws}/sqlEndpoints/{ep}/refreshMetadata", headers=headers, json={}, timeout=60)
        if r.status_code >= 400:
            return {"status": "refused", "http": r.status_code, "doc": METADATA_DOC}
        op = (getattr(r, "headers", None) or {}).get("x-ms-operation-id")
        if op and r.status_code == 202:
            done = wait_operation(op, headers, poll_seconds, max_polls)
            return {"status": str(done.get("status") or "Unknown").lower(), "doc": METADATA_DOC}
        return {"status": "succeeded", "doc": METADATA_DOC}
    except Exception as exc:  # noqa: BLE001 — the waits below still read the tree again
        return {"status": "failed", "why": type(exc).__name__, "doc": METADATA_DOC}


def wait_for_tables(requests, headers: dict, url: str, spec: dict, tree: list[dict], waits: tuple, sleep=time.sleep
                    ) -> tuple[list[dict] | None, dict]:
    """W2: the schema tree read again after each of `waits` (seconds) until the preferred layer's tables are all listed;
    the endpoint's metadata refresh asked for once first. (tree, {attempts, seconds, refresh, missing}). Bounded by
    `waits`: never more readings than it has entries, plus the first."""
    want = preferred_layer(spec)
    refresh = refresh_sql_metadata(requests, headers, spec)
    attempts, seconds = 1, 0
    for w in waits:
        sleep(w)
        seconds += w
        attempts += 1
        again = _tree(requests, headers, url)
        if again is not None:
            tree = again
        if not missing_tables(want, tree):
            break
    return tree, {"attempts": attempts, "seconds": seconds, "refresh": refresh, "missing": missing_tables(want, tree)}


def _by_schema(schema: str, tables) -> dict[str, set[str]]:
    """{schema: {table}} (lower case) of a layer's tables: one schema, or MLA's several (a combined plan's source layer
    names its tables sap_KNA1, which is KNA1 in the schema sap)."""
    from . import multi_schema
    out: dict[str, set[str]] = {}
    for t in tables:
        s, n = multi_schema.unflat(schema, t)
        out.setdefault(s.lower(), set()).add(n.lower())
    return out if multi_schema.is_multi(schema) else {schema.lower(): {t.lower() for t in tables}}


def choose_layer(spec: dict, tree: list[dict] | None) -> dict | None:
    """The first of the draft's layers whose tables are all in the tree (silver before the source); None without layers."""
    layers = spec.get("layers") or []
    if not layers or tree is None:
        return layers[-1] if layers else None
    for lay in layers:
        wanted = _by_schema(lay["schema"], lay["tables"])          # MLA: a combined plan's source tables, per schema
        if lay["layer"] == "source" and not any(e["schema"] for e in tree):
            return lay                                             # no Schema nodes: only the source can be told apart
        if all(names <= {e.get("displayName", "").lower() for e in tree if e["schema"].lower() == sch and e.get("type") in lay["kinds"]}
               for sch, names in wanted.items()):
            return lay
    return layers[-1]


def select_layer(requests, headers: dict, url: str, tree: list[dict] | None, spec: dict, layer: dict | None) -> dict:
    """Select the chosen layer's tables in its schema; deselect the plan's tables in the other layers' schemas. Without
    layers (a call that asked for none) only the plan's tables in the source schema are selected, as before n185, but by
    schema too."""
    if tree is None:
        return {"layer": (layer or {}).get("layer", "source"), "schema": (layer or {}).get("schema", spec.get("schema")), "selected": None,
                "deselected": 0, "one_layer": False,
                "words": "table selection skipped: the schema tree did not have the expected shape; select the tables in the portal"}
    want_schema = (layer or {}).get("schema") or spec.get("schema") or ""
    wanted = _by_schema(want_schema, (layer or {}).get("tables") or spec["tables_to_select"])   # MLA: per schema
    want = {t.lower() for t in ((layer or {}).get("tables") or spec["tables_to_select"])}
    kinds = (layer or {}).get("kinds") or ("Table",)
    others: dict[str, set[str]] = {}
    for lay in spec.get("layers") or []:
        if lay["schema"].lower() != want_schema.lower():
            for sch, names in _by_schema(lay["schema"], lay["tables"]).items():
                if sch not in wanted:
                    others.setdefault(sch, set()).update(names)
    selected = deselected = own_off = 0
    found: set[str] = set()
    from .multi_schema import unflat
    flat = {tuple(x.lower() for x in unflat(want_schema, t)): t.lower() for t in ((layer or {}).get("tables") or spec["tables_to_select"])}
    for el in tree:
        sch, nm = el["schema"].lower(), el.get("displayName", "").lower()
        mine = sch in wanted or not el["schema"]                    # a tree without Schema nodes: one schema, matched by name
        if mine and nm in wanted.get(sch, want) and el.get("type") in kinds:
            if not el.get("isSelected"):
                _check(requests.patch(url, headers=headers, params={"id": el["id"]}, json={"isSelected": True}, timeout=60), "selecting a table")
            selected += 1
            found.add(flat.get((sch, nm), nm))
        elif mine and nm.startswith(OWN_TABLE_PREFIX) and el.get("isSelected"):
            # W2: Krusgraph's own table beside the layer's (silver.krusgraph_quarantine) is never one the agent reads
            _check(requests.patch(url, headers=headers, params={"id": el["id"]}, json={"isSelected": False}, timeout=60), "deselecting a table")
            own_off += 1
        elif sch in others and nm in others[sch] and el.get("isSelected"):
            _check(requests.patch(url, headers=headers, params={"id": el["id"]}, json={"isSelected": False}, timeout=60), "deselecting a table")
            deselected += 1
    still = [e for e in tree if e.get("isSelected") and e["schema"].lower() in others and e.get("displayName", "").lower() in others[e["schema"].lower()]]
    name = (layer or {}).get("layer", "source")
    tables = (layer or {}).get("tables") or spec["tables_to_select"]
    missing = [t for t in tables if t.lower() not in found]          # W2: not listed by the data source's tree (yet)
    return {"layer": name, "schema": want_schema, "selected": selected, "deselected": deselected, "total": len(want),
            "missing": missing, **({"own_deselected": own_off} if own_off else {}),
            "one_layer": selected == len(want) and not (still and deselected < len(still)),
            "words": f"selected {selected} of {len(want)} tables in {want_schema or 'the lakehouse'} ({name})"
                     + (f"; deselected {deselected} of the same tables in other layers" if deselected else "")
                     + (f"; not listed yet: {', '.join(missing)}" if missing and selected < len(want) else "")}


def example_status(requests, headers: dict, url: str, questions: list[str]) -> dict:
    """The examples' validationStatus as Fabric holds them: how many are Valid, Invalid (with the reason) or still
    Validating. Best effort: unknown when the list cannot be read."""
    try:
        rows = _check(requests.get(url, headers=headers, timeout=60), "listing examples").get("value", [])
    except Exception:  # noqa: BLE001
        return {"status": "unknown"}
    mine = [r for r in rows if r.get("question") in set(questions)]
    by = {"Valid": 0, "Invalid": 0, "Validating": 0}
    invalid = []
    for r in mine:
        v = (r.get("validationStatus") or {}).get("value") or "Validating"
        by[v] = by.get(v, 0) + 1
        if v == "Invalid":
            invalid.append({"question": r.get("question"), "reason": (r.get("validationStatus") or {}).get("reason")})
    return {"status": "read", "count": len(mine), **{k.lower(): n for k, n in by.items()}, "invalid_examples": invalid,
            "where": "Fabric shows them in the agent's Example queries pane (per data source); they guide the answers and are "
                     "not the chat's suggested questions."}
