"""Turn a Plan into a Fabric *API for GraphQL* item definition.

The GraphQLApi item is GA and its definition is documented:
https://learn.microsoft.com/rest/api/fabric/articles/item-management/definitions/graphql-api-definition

- A lakehouse is exposed through its SQL analytics endpoint: sourceType "SqlAnalyticsEndpoint" and
  sourceItemId = the endpoint's item id, not the lakehouse id (`sql_endpoint_id_for_lakehouse`).
- A warehouse / Fabric SQL database is its own item id, sourceType "Warehouse" / "SqlDbNative".
- Lakehouse and mirrored sources are read-only through GraphQL; `writable` only has an effect on
  Warehouse / SqlDbNative / AzureSql.
- Each relationship becomes ManyToOne on the source and OneToMany on the target.

Verified against a live item (sandbox, 2026-10-21), which corrected four things the docs do not say:
- no "format" key in the definition (InvalidDefinitionFormat)
- relationships[].targetObject is the target's *sourceObject* ("dbo.orders"), not its graphqlType
- fieldMappings must list every column the SQL endpoint has, technical columns included; a leading
  "__" is stripped from the GraphQL name because GraphQL reserves that prefix
- a relationship field named "items" collides with the connection's own `items` list (500) — see infer
- actions left out of the definition are stored as Enabled, so all five are always spelled out;
  on a SQL analytics endpoint the schema has no Mutation type regardless
"""
from __future__ import annotations

import base64
import json
import re
import uuid

from .multi_schema import source_object as _so
from .infer import Plan
from .prefixed_names import in_schema, table_safe

SCHEMA_URL = "https://developer.microsoft.com/json-schemas/fabric/item/graphqlApi/definition/1.0.0/schema.json"
SOURCE_TYPES = ("SqlAnalyticsEndpoint", "Warehouse", "SqlDbNative", "AzureSql")
_GQL_NAME = re.compile(r"[^A-Za-z0-9_]")
_ITEM_NAME = re.compile(r"^[A-Za-z0-9_]+$")


def graphql_name(name: str) -> str:
    n = _GQL_NAME.sub("_", name)
    return n if not n[:1].isdigit() else f"_{n}"


def _base_field(safe: str) -> str:
    """A safe column name as a GraphQL name, without a leading `__` (GraphQL reserves that prefix)."""
    return graphql_name(safe.lstrip("_"))


def field_names(t) -> dict[str, str]:
    """FINDFIX2: the GraphQL field of each column of a schema Table, unique within the table.

    The field is the column's safe name (TB3: VBAK~VBELN -> VBELN) as a GraphQL name without a leading `__`. Two
    columns can give the same name (`kund-nr` and `kund_nr`, `__id` and `id`), and the GraphQL specification requires
    the fields of a type to have unique names. Then the column whose own name is that field keeps it (else the first
    in column order), and each other one gets `<name>_2`, `<name>_3`, ... skipping names another column has. A table
    without such a pair keeps every name as before."""
    safe = table_safe(t)
    base = {c.name: _base_field(safe.get(c.name, c.name)) for c in t.columns}
    groups: dict[str, list[str]] = {}
    for col, f in base.items():
        groups.setdefault(f, []).append(col)
    out = dict(base)
    taken = set(base.values())
    for f, cols in groups.items():
        if len(cols) < 2:
            continue
        keeper = next((c for c in cols if c == f), cols[0])
        n = 2
        for col in cols:
            if col == keeper:
                continue
            while f"{f}_{n}" in taken:
                n += 1
            out[col] = f"{f}_{n}"
            taken.add(out[col])
    return out


def renamed_fields(t) -> list[dict]:
    """FINDFIX2: the columns of a table whose GraphQL field is not their usual name because another column has it:
    [{table, column, field, shared_with}], in column order; empty for a table without such a pair."""
    names = field_names(t)
    safe = table_safe(t)
    out = []
    for c in t.columns:
        usual = _base_field(safe.get(c.name, c.name))
        if names[c.name] != usual:
            others = [o.name for o in t.columns if o.name != c.name and names[o.name] == usual]
            other = others[0] if others else None
            out.append({"table": t.name, "column": c.name, "field": names[c.name], "usual_field": usual,
                        "shared_with": other,
                        "words": f"{t.name}.{c.name} is the GraphQL field {names[c.name]}, because "
                                 f"{t.name}.{other} has the field {usual} and the fields of a type need unique names"})
    return out


def field(schema, table: str, column: str) -> str:
    """The GraphQL field of a source column: its safe name (TB3: VBAK~VBELN -> VBELN), without a leading `__`, and
    unique within its table (FINDFIX2, field_names)."""
    t = schema.tables.get(table) if hasattr(schema, "tables") else None
    if t is not None and any(c.name == column for c in t.columns):
        return field_names(t)[column]
    return _base_field(in_schema(schema, table, column))


def valid_item_name(name: str) -> bool:
    """Fabric item names for GraphQL/Ontology: letters, digits, underscores. No spaces."""
    return bool(_ITEM_NAME.match(name))


def definition(plan: Plan, display_name: str, workspace_id: str, source_item_id: str,
               source_type: str = "SqlAnalyticsEndpoint", writable: bool = False,
               tables: list[str] | None = None) -> dict:
    """The envelope for POST /v1/workspaces/{ws}/graphQLApis (and updateDefinition).

    tables: restrict to these (default: every table in the plan). Keyless tables are exposed with
    Query only — no Query_by_pk, and relationships that touch them are dropped and listed under
    "skipped_relationships". Columns whose usual field another column of the table has are listed under
    "renamed_fields" (FINDFIX2, field_names).
    """
    if not valid_item_name(display_name):
        raise ValueError(f"item name {display_name!r}: letters, digits and underscores only")
    if source_type not in SOURCE_TYPES:
        raise ValueError(f"source_type must be one of {SOURCE_TYPES}")
    wanted = {t.lower() for t in tables} if tables else None

    objects: dict[str, dict] = {}
    renamed: list[dict] = []
    for t in plan.schema:
        if wanted and t.name.lower() not in wanted:
            continue
        keyed = t.name in plan.keys
        # Fabric stores any action you leave out as Enabled (issue #1, note C) — so every action is spelled out
        can_write = writable and keyed and source_type in ("Warehouse", "SqlDbNative", "AzureSql")
        actions = {"Query": "Enabled", "Query_by_pk": "Enabled" if keyed else "Disabled",
                   "Create": "Enabled" if can_write else "Disabled",
                   "Update": "Enabled" if can_write else "Disabled",
                   "Delete": "Disabled"}
        names = field_names(t)
        renamed += renamed_fields(t)
        objects[t.name] = {
            "graphqlType": graphql_name(t.name),
            "sourceObject": _so(t.schema, t.name),   # MLA: sap.KNA1 for a combined plan
            "sourceObjectType": "Table",
            "actions": actions,
            # TB3: a source column VBAK~VBELN keeps its name on the left and is the field VBELN (prefixed_names)
            # FINDFIX2: unique within the type; a column that shares its usual name with another is listed in renamed_fields
            "fieldMappings": {c.name: names[c.name] for c in t.columns},
            "relationships": [],
        }

    skipped: list[str] = []
    for r in plan.relationships:
        if r.source not in objects or r.target not in objects or r.target not in plan.keys:
            skipped.append(f"{r.source}.{'+'.join(r.source_cols)} -> {r.target} ({r.rule})")
            continue
        objects[r.source]["relationships"].append({
            "field": r.field_name, "cardinality": "ManyToOne",
            "targetObject": objects[r.target]["sourceObject"],
            "sourceFields": r.source_cols, "targetFields": r.target_cols,
        })
        objects[r.target]["relationships"].append({
            "field": r.reverse_name, "cardinality": "OneToMany",
            "targetObject": objects[r.source]["sourceObject"],
            "sourceFields": r.target_cols, "targetFields": r.source_cols,
        })

    body = {"$schema": SCHEMA_URL, "datasources": [{
        "sourceItemId": source_item_id, "sourceWorkspaceId": workspace_id,
        "sourceType": source_type, "objects": list(objects.values()),
    }]}
    platform = {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
        "metadata": {"type": "GraphQLApi", "displayName": display_name},
        "config": {"version": "2.0", "logicalId": str(uuid.uuid5(uuid.NAMESPACE_URL, "graphql|" + display_name))},
    }

    def b64(o: dict) -> str:
        return base64.b64encode(json.dumps(o, separators=(",", ":")).encode()).decode()

    env = {
        "displayName": display_name,
        "type": "GraphQLApi",
        "definition": {"parts": [
            {"path": "graphql-definition.json", "payload": b64(body), "payloadType": "InlineBase64"},
            {"path": ".platform", "payload": b64(platform), "payloadType": "InlineBase64"},
        ]},
    }
    if skipped:
        env["skipped_relationships"] = skipped
    if renamed:                                     # FINDFIX2: Krusgraph's note, never sent (deploy.request_body)
        env["renamed_fields"] = renamed
    return env


def decode(env: dict) -> dict:
    """The graphql-definition.json back out of an envelope (for tests and for reading what you deployed)."""
    for p in env["definition"]["parts"]:
        if p["path"] == "graphql-definition.json":
            return json.loads(base64.b64decode(p["payload"]))
    raise KeyError("graphql-definition.json")
