"""fabric-backend: tables in Fabric -> a GraphQL backend for Lovable, Cursor and Claude Code. One call."""
from __future__ import annotations

from .schema import Schema, Table, Column
from .infer import plan, Plan, Relationship, check_tables
from .graphql import definition, decode, valid_item_name
from .deploy import deploy, connection_card, endpoint_url, source_for, find_item_by_name, _headers
from .rayfin import rayfin_files, write_rayfin
from .ontology import ontology_files, ontology_parts, ontology_rdfxml, ontology_ttl
from .sqlserver import plan_sql_server, LocalPlan

__all__ = ["Schema", "Table", "Column", "plan", "Plan", "Relationship", "definition", "decode",
           "valid_item_name", "deploy", "connection_card", "endpoint_url", "create", "plan_from",
           "rayfin_files", "write_rayfin", "ontology_files", "ontology_parts", "ontology_ttl", "ontology_rdfxml",
           "plan_sql_server", "LocalPlan"]
__version__ = "0.8.1"


def plan_from(spark=None, execute=None, schema: str = "dbo", database: str | None = None,
              keys: dict[str, list[str]] | None = None, confirmed: list[dict] | None = None, rules_file=None) -> Plan:
    """Read the tables (Spark catalog, or any execute(sql) callable) and infer keys + relationships. With
    `spark`, `schema` is the lakehouse schema that is read; `database` names it otherwise (`other_lakehouse.shop`). `rules_file` (round
    SR5): a declared rules file (declared_rules.py; a path, JSON text or a dict), counted over `execute`."""
    if spark is None and execute is None:
        raise ValueError("give spark= (lakehouse notebook) or execute= (SQL endpoint / warehouse / SQL database)")
    if rules_file is not None and execute is None:
        raise ValueError("a rules file is counted over execute=; give execute= with rules_file=")
    s = Schema.from_spark(spark, schema, database) if spark is not None else Schema.from_sql(execute, schema)
    p = plan(s, keys, confirmed, declared=execute)              # SR2: the SAP Data Dictionary tables, when they have landed
    if not len(s):
        p.nothing_read = _nothing_read(spark, schema, database)        # NBDOC1: an empty plan says what to try (Plan.summary)
    if rules_file is not None:
        from . import declared_rules
        declared_rules.apply(p, execute, rules_file)
    return p


def _nothing_read(spark, schema: str, database: str | None) -> str:
    """NBDOC1: what an empty plan says, instead of only "0 tables". Spark also names the schemas it can see."""
    read = database or schema
    if spark is not None and not database and schema.lower() == "dbo":         # Schema.from_spark reads the current one then
        read = spark.catalog.currentDatabase()
    out = f"no tables were found in {read!r}: check the schema's name (schema=\"...\")"
    if spark is None:
        return out + ", and that this sign-in may read its tables"
    try:
        seen = sorted({str(r[0]).split(".")[-1].strip("`") for r in spark.sql("SHOW SCHEMAS").collect()})
    except Exception:  # noqa: BLE001 - the hint is an extra; the plan stands without it
        seen = []
    return (out + ", and that the lakehouse is attached to the notebook as its default lakehouse"
            + (f". Spark sees these schemas: {', '.join(seen[:20])}" + (" and more" if len(seen) > 20 else "") if seen else ""))


def create(workspace: str, source: str, name: str, *, spark=None, execute=None, schema: str = "dbo",
           database: str | None = None, keys: dict[str, list[str]] | None = None,
           confirmed: list[dict] | None = None, tables: list[str] | None = None, writable: bool = False,
           token_provider=None, dry_run: bool = False) -> dict:
    """The one call.

    workspace: workspace id.  source: display name or id of the lakehouse / warehouse / SQL database /
    mirrored database.  name: GraphQL item name (letters, digits, underscores).
    Reads the schema, infers keys and relationships, builds the GraphQLApi definition, creates the
    item (or updates it in place if the name exists), and returns {"plan", "definition", "result",
    "card"}. dry_run=True stops before deploying.
    """
    p = plan_from(spark, execute, schema, database, keys, confirmed)
    if not len(p.schema):                # NBDOC1: an API of no tables is of no use, and would empty one that has this name
        raise ValueError("nothing to create: " + p.nothing_read)
    check_tables(p.schema, tables)
    headers = _headers(token_provider)
    item = find_item_by_name(workspace, source, headers)
    if item is None:
        from .deploy import ENDPOINT_ITEM_ROUTES
        for t, route in (("Lakehouse", "lakehouses"), ("Warehouse", "warehouses"), ("SQLDatabase", "sqlDatabases"), *ENDPOINT_ITEM_ROUTES.items()):
            import requests
            r = requests.get(f"https://api.fabric.microsoft.com/v1/workspaces/{workspace}/{route}/{source}",
                             headers=headers, timeout=30)
            if r.status_code == 200:
                item = {"id": source, "type": t, **r.json()}
                break
    if item is None:
        raise LookupError(f"no lakehouse/warehouse/SQL database named or with id {source!r} in workspace {workspace}")
    source_id, source_type = source_for(workspace, item, headers)
    env = definition(p, name, workspace, source_id, source_type, writable=writable, tables=tables)
    out = {"plan": p, "definition": env, "source": {"id": source_id, "type": source_type}}
    if source_type in ("SqlAnalyticsEndpoint", "Warehouse", "SqlDbNative"):
        out["rayfin"] = rayfin_files(p, name.lower(), source_type, tables=tables)   # same plan, third consumer
    if dry_run:
        return out
    out["result"] = deploy(env, workspace, token_provider)
    if out["result"].get("status") == "Succeeded":
        out["card"] = connection_card(workspace, out["result"]["id"], name)
    return out
