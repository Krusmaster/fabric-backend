"""The same plan, as a Fabric IQ ontology (preview).

An ontology item in Fabric IQ is entity types with properties and a key, relationship types between them, and
data bindings that tie each entity type to a table. That is exactly what `infer.plan` produces for a source, with
the rule behind every key and link, so this module writes the plan out in the three forms the ontology item takes:

  ontology_parts()   the item definition (generation 2, TMDL parts) that `POST /workspaces/{id}/ontologies` and
                     Git integration take: tables bound DirectLake-style to the source, entities with a key and
                     properties, table relationships and entity relationships
  ontology_ttl()     a Turtle file the portal's "Import ontology" accepts into an empty item (schema only: entity
                     types, properties, relationships, with the rule in each description; bindings are then done in
                     the portal, following bindings())
  bindings()         the binding checklist: entity → table, key column, property → column, relationship → columns
  ontology_rdfxml()  the same schema as RDF/XML for Microsoft's Ontology Playground, whose Import reads RDF/XML and not
                     Turtle (n80; a file import there, schema only)

Grounding: the generation-2 skeleton (model, database, namespaces, .platform) is the official REST example; the
entity, table, relationship and expression syntax follows what the item's own getDefinition returns for a
lakehouse-backed ontology (as mirrored by tools that round-trip it). Supported property types and the key rule
(string or integer) are from the ontology docs. Verified against those recorded definitions, not yet live from here.
"""
from __future__ import annotations

import base64
import json
import re
import uuid

from . import multi_schema as _multi
from . import rule_ids as _rule_ids
from . import sap_terms as _sap_terms
from .infer import Plan, Relationship, check_tables
from .prefixed_names import in_schema, safe_plan
from .refused_names import one_line, usable
from .unique_names import unique_names  # noqa: F401 - TTLFIX1 defined it here; ontology.unique_names stays

_BARE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*\Z")
_LINEAGE_NS = uuid.UUID("6f1c6a5e-7b1e-5d3a-9c2b-0a0b0c0d0e0f")      # fixed namespace: same plan, same lineage tags
PLATFORM_SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json"

# SQL / Spark type words → (TMDL dataType, ontology property value type). Anything else binds as string, which the
# ontology docs list as the catch-all (decimal(p,s), binary, struct, ...).
_TYPES = {
    "int": ("int64", "integer"), "integer": ("int64", "integer"), "bigint": ("int64", "integer"), "long": ("int64", "integer"),
    "smallint": ("int64", "integer"), "tinyint": ("int64", "integer"), "short": ("int64", "integer"),
    "bit": ("boolean", "boolean"), "boolean": ("boolean", "boolean"), "bool": ("boolean", "boolean"),
    "date": ("dateTime", "datetime"), "datetime": ("dateTime", "datetime"), "datetime2": ("dateTime", "datetime"),
    "timestamp": ("dateTime", "datetime"), "smalldatetime": ("dateTime", "datetime"),
    "double": ("double", "double"), "float": ("double", "double"), "real": ("double", "double"),
    "decimal": ("double", "double"), "numeric": ("double", "double"), "money": ("double", "double"),
}


def prop_type(sql_type: str) -> tuple[str, str]:
    """(TMDL dataType, ontology value type) for a column's declared type."""
    t = (sql_type or "").strip().lower()
    if t.startswith("decimal(") or t.startswith("numeric("):                 # decimal(p, s) binds as string per the ontology docs
        return ("string", "string")
    word = re.sub(r"[ (].*$", "", t)
    return _TYPES.get(word, ("string", "string"))


def entity_name(table: str) -> str:
    """`order_items` → `OrderItems`: an identifier Fabric accepts (letters, digits, underscores; starts with a letter)."""
    parts = [p for p in re.split(r"[^A-Za-z0-9]+", table) if p]
    name = "".join(p[0].upper() + p[1:] for p in parts) or "Entity"
    return name if name[0].isalpha() else "E" + name


def _tmdl(name: str) -> str:
    """A TMDL object name: bare when it can be, quoted (with doubled quotes) otherwise."""
    name = usable(name)
    return name if _BARE.match(name) else "'" + name.replace("'", "''") + "'"


def _tag(*parts: str) -> str:
    """Deterministic lineage tag, so the same plan always yields the same definition."""
    return str(uuid.uuid5(_LINEAGE_NS, "\x1f".join(parts)))


def _entity_relationship_name(r, plan: Plan | None = None) -> str:
    """`OrdersHasCustomers`; when a source points at the same target through two columns, the column disambiguates."""
    twice = plan is not None and sum(1 for x in plan.relationships if x.source == r.source and x.target == r.target) > 1
    if twice:
        cols = [in_schema(plan.schema, r.source, c) for c in r.source_cols]       # TB3: MANDT_KUNNR, not LIKP~MANDT
        return f"{entity_name(r.source)}_{_ident('_'.join(cols))}_{entity_name(r.target)}"
    return f"{entity_name(r.source)}Has{entity_name(r.target)}"


def _ident(s: str) -> str:
    s = re.sub(r"[^A-Za-z0-9_]+", "_", s).strip("_") or "x"
    return s if s[0].isalpha() else "x_" + s


def _carry(plan: Plan, tables: list[str] | None, schema: str = "dbo", item_kind: str = "Lakehouse", silver_schema: str | None = None,
           schemas_enabled: bool | None = None):
    """n226: (plan, layer, schema, prefix) as the ontology reads it. When a relationship needs a composite key
    (combined_keys.py), the plan with one combined key column per composite key and link, read from the silver layer
    the silver step writes them into (silver_schema, WB2: the pipeline's, else "silver"); otherwise the plan itself, the
    source schema and no prefix, exactly as before. LS1: `schemas_enabled` (the source's REST flag) decides whether
    the silver layer is a schema or a prefix; None guesses it as the semantic model draft does."""
    from . import combined_keys as _combined
    carried, combined = _combined.carry(plan, tables)
    lay = _combined.layer({"schema": schema, "item_kind": item_kind, "silver_schema": silver_schema,
                           "schemas_enabled": schemas_enabled}, combined)
    if not lay:
        return plan, None, schema, ""
    lay["columns"] = _combined.describe(combined)
    return carried, lay, lay["schema"] or schema, lay["prefix"]


def with_schema_name(schema: str, item_kind: str = "Lakehouse", schemas_enabled: bool | None = None, lay: dict | None = None) -> bool:
    """LS1 (B-12): whether a Direct Lake partition names its schema. A lakehouse created without schemas keeps its tables
    directly under Tables/, so the partition has entityName only; one created with schemas (REST: defaultSchema present)
    names it, dbo included. Without the flag, a lakehouse's dbo is taken as "no schemas" (semantic_model.draft's rule)."""
    if lay:
        return bool(lay["schemas_enabled"])
    if schemas_enabled is not None:
        return bool(schemas_enabled)
    return not (item_kind == "Lakehouse" and (schema or "dbo").lower() == "dbo")


def _model(plan: Plan, tables: set[str] | None):
    """The entity types this ontology gets, in plan order, with their key column (None when composite or missing)."""
    out = []
    for t in plan.schema:
        if tables and t.name.lower() not in tables:
            continue
        cols, rule = plan.keys.get(t.name, ([], ""))
        key = cols[0] if len(cols) == 1 and prop_type(_type_of(t, cols[0]))[1] in ("string", "integer") else None
        out.append((t, key, cols, rule))
    return out


def _type_of(t, col: str) -> str:
    for c in t.columns:
        if c.name == col:
            return c.data_type
    return "string"


def summary(plan: Plan, tables: list[str] | None = None, schema: str | None = None, silver_schema: str | None = None,
            schemas_enabled: bool | None = None, shared: dict | None = None) -> dict:
    """What the ontology will contain and what needs a hand in the portal. MLC2FIX1: with `shared` (MLC2), the plan
    as ontology_parts reads it with the same `shared`, so the counts and notes are those of the definition; None:
    exactly as before."""
    said: list = []
    if shared:
        plan, _, bound, lay, _, _, model, said = _parts_model(plan, tables, schema or plan.schema.schema or "dbo",
                                                              "Lakehouse", silver_schema, schemas_enabled, shared)
    else:
        plan, _ = safe_plan(plan)                              # TB3: property names without `~`
        plan, lay, _, _ = _carry(plan, tables, schema or plan.schema.schema or "dbo", silver_schema=silver_schema,
                                 schemas_enabled=schemas_enabled)
        wanted = {x.lower() for x in tables} if tables else None
        model = _model(plan, wanted)
    names = {t.name for t, *_ in model}
    rels = [r for r in plan.relationships if r.source in names and r.target in names]
    single = [r for r in rels if len(r.source_cols) == 1 and len(r.target_cols) == 1]
    e = _minted_names(plan, model)[0]                          # NAMEFIX3: the entity names the definition gives
    notes = []
    for t, key, cols, rule in model:
        if not cols:
            notes.append(f"{e[t.name]}: no key was found (rule K3); the entity type is keyless, so nothing can point at it. "
                         f"Set a key in the portal if the table has one.")
        elif key is None and len(cols) > 1:
            notes.append(f"{e[t.name]}: composite key {cols} is emitted as a keyless entity type with the key columns as properties; "
                         f"the ontology key is one string or integer property, so pick or add one in the portal.")
        elif key is None:
            notes.append(f"{e[t.name]}: key column {cols[0]!r} is not a string or integer; the entity type is emitted keyless.")
    for r in rels:
        if r not in single:
            notes.append(f"{e[r.source]} → {e[r.target]} ({r.rule}, {'+'.join(r.source_cols)}): a composite-column relationship; "
                         f"bind it in the portal with a mapping table, it is not in relationships.tmdl.")
    for x in said:                                             # MLC2FIX1: what binding to gold changes (_bound_to_gold)
        if isinstance(x, tuple) and x[0] in e:
            t, before, now = x
            notes.append(f"{e[t]}: bound to {bound[t][0]}.{bound[t][1]}, which has no column {'+'.join(before)} (only the "
                         f"silver step writes it); its key is {'+'.join(now) or 'none'} there, as the notes above say.")
        elif not isinstance(x, tuple) and x.source in e and x.target in e:
            notes.append(f"Not related: {x.source}.{'+'.join(x.source_cols)} -> {x.target}.{'+'.join(x.target_cols)} ({x.rule}); "
                         f"the gold table it is bound to has no such column.")
    out = {
        "entity_types": len(model), "with_key": sum(1 for _, key, *_ in model if key), "relationship_types": len(single),
        "skipped_relationships": len(rels) - len(single), "notes": notes,
    }
    if lay:                                                    # n226: only when composite keys are carried
        out["reads"] = lay["said"]
        out["combined_key_columns"] = lay["columns"]
    return out


def bindings(plan: Plan, source_name: str, schema: str = "dbo", tables: list[str] | None = None,
             silver_schema: str | None = None, schemas_enabled: bool | None = None) -> list[dict]:
    """The checklist for binding in the portal (or for reading the definition): one entry per entity type. LS1: on a
    lakehouse without schemas the table is named without a schema, as the lakehouse lists it."""
    plan, source_of = safe_plan(plan)                          # TB3: property VBELN, column VBAK~VBELN
    plan, lay, schema, prefix = _carry(plan, tables, schema, silver_schema=silver_schema, schemas_enabled=schemas_enabled)
    at = f"{schema}." if with_schema_name(schema, "Lakehouse", schemas_enabled, lay) else ""
    wanted = {x.lower() for x in tables} if tables else None
    model = _model(plan, wanted)
    names = {t.name for t, *_ in model}
    classes, props, rels, _ = _definition_names(plan, model)   # NAMEFIX3: the names the definition and the drafts give
    rel_of = {id(r): en for r, en in zip(plan.relationships, rels)}
    out = []
    for t, key, cols, rule in model:
        out.append({
            "entity_type": classes[t.name], "table": f"{at}{prefix}{t.name}", "source": source_name,
            "key": key, "key_rule": rule or "K3", "key_columns": cols,
            "properties": [{"name": props[(t.name, c.name)], "column": source_of.get((t.name, c.name), c.name), "type": prop_type(c.data_type)[1], "source_type": c.data_type} for c in t.columns],
            "relationships": [{"name": rel_of[id(r)], "to": classes[r.target], "from_columns": r.source_cols,
                               "to_columns": r.target_cols, "rule": r.rule}
                              for r in plan.relationships if r.source == t.name and r.target in names],
        })
    return out


def with_shared(plan: Plan, shared: dict) -> tuple[Plan, dict[str, tuple[str, str, list]]]:
    """MLC2: the plan with the customer shared across the systems (cross_match.build_spec's `shared`): an entity type
    Customer bound to gold's dim_customer (key customer_key), and each order header and line table bound to its re-keyed
    gold table, with customer_key, related to Customer. The systems' own customer tables stay entity types of their
    own. Returns (plan, {table: (gold schema, gold table, columns)})."""
    from dataclasses import replace
    from . import cross_match as _X
    from .multi_schema import flat
    from .schema import Column, Schema as _Schema, Table
    gold = shared.get("gold_schema") or "gold"
    acc = [{"from": {"schema": x}, "to": {"schema": x}} for x in shared.get("systems", [])]
    made = _X.conformed_tables(acc, _X.dotted(plan.schema), shared.get("combined"))   # M3KEY1: silver's combined columns too
    s = _Schema(schema=plan.schema.schema, asked=getattr(plan.schema, "asked", None))
    bound: dict[str, tuple[str, str, list]] = {}
    by_flat = {flat(f["table"]): n for n, f in shared.get("facts", {}).items()}
    for t in plan.schema:
        if t.name in by_flat:
            cols = [Column(c, ty) for c, ty in made[by_flat[t.name]][0]]
            # M3KEY1: the combined columns are the gold table's (bound), not the plan's: _carry adds them to the plan with
            # the silver step's names, which a column already there would turn into `_kg` names
            own = {n.lower() for n, _ in (shared.get("combined") or {}).get(t.name, [])}
            s.tables[t.name] = Table(t.name, [c for c in cols if c.name.lower() not in own], list(t.keys),
                                     list(t.foreign_keys), schema=t.schema, tags=dict(t.tags))
            bound[t.name] = (gold, by_flat[t.name], cols)
        else:
            s.tables[t.name] = t
    dim_cols = [Column(c, ty) for c, ty in made["dim_customer"][0]]
    s.tables[SHARED_ENTITY] = Table(SHARED_ENTITY, dim_cols, ["customer_key"], [], schema=gold)
    bound[SHARED_ENTITY] = (gold, "dim_customer", dim_cols)
    rels = list(plan.relationships) + [Relationship(t, ["customer_key"], SHARED_ENTITY, ["customer_key"], "MLC2",
                                                    note="the shared customer key, from the links the person accepted")
                                       for t in by_flat if t in s.tables]
    return replace(plan, schema=s, keys={**plan.keys, SHARED_ENTITY: (["customer_key"], "MLC2")}, relationships=rels), bound


SHARED_ENTITY = "Customer"


def with_concepts(plan: Plan, specs: list[dict]) -> tuple[Plan, dict[str, tuple[str, str, list]]]:
    """XL1: the plan with Product and Supplier shared across the systems (concept_masters.build_specs, one spec per
    concept with an accepted match): an entity type bound to gold's dim_<concept>, keyed on <concept>_key. A concept is
    left out when the plan already has a table of that entity's name. The systems' own master tables stay entity types
    of their own; no relationship is added (no fact is re-keyed in XL1). Returns (plan, {entity: (gold schema, gold
    table, columns)})."""
    from dataclasses import replace
    from . import cross_match as _X
    from .schema import Column, Schema as _Schema, Table
    s = _Schema(schema=plan.schema.schema, asked=getattr(plan.schema, "asked", None))
    s.tables.update(plan.schema.tables)
    keys = dict(plan.keys)
    bound: dict[str, tuple[str, str, list]] = {}
    for sp in specs:
        concept = sp.get("concept") or ""
        ent, key, dim = concept.capitalize(), f"{concept}_key", f"dim_{concept}"
        if not concept or any(t.lower() == ent.lower() for t in s.tables):
            continue
        gold = sp.get("gold_schema") or "gold"
        acc = [{"concept": concept, "from": {"schema": x}, "to": {"schema": x}} for x in sp.get("systems", [])]
        cols = [Column(c, ty) for c, ty in _X.conformed_tables(acc, _X.dotted(plan.schema))[dim][0]]
        s.tables[ent] = Table(ent, cols, [key], [], schema=gold)
        keys[ent] = ([key], "XL1")
        bound[ent] = (gold, dim, cols)
    return replace(plan, schema=s, keys=keys), bound


def ontology_parts(plan: Plan, name: str, *, workspace_id: str, item_id: str, item_name: str, item_kind: str = "Lakehouse",
                   schema: str = "dbo", sql_endpoint: str = "", tables: list[str] | None = None, namespace: str = "default",
                   silver_schema: str | None = None, schemas_enabled: bool | None = None, shared: dict | None = None) -> dict[str, str]:
    """The item definition as {part path: text}. Generation 2 (TMDL). LS1: a partition names its schema only on a source
    with schemas (with_schema_name). MLC2: `shared` (cross_match.build_spec) adds the Customer shared across the
    systems and binds the order tables to their re-keyed gold tables (with_shared); None: exactly as before."""
    if namespace != "default":
        # B2: Learn's ontology definition (read 15 November 2026) says namespaces/default.tmdl is required and referenced
        # by `ref namespace default`, and an unqualified entities/{name}.tmdl is an entity in the default namespace,
        # which is what this writer makes. Another namespace would need `{namespace}#{name}` paths; not written yet.
        raise ValueError(f"only the default namespace is written (asked: {namespace!r})")
    plan, source_of, bound, lay, schema, prefix, model, _ = _parts_model(plan, tables, schema, item_kind, silver_schema,
                                                                          schemas_enabled, shared)
    schema_line = [f"\t\t\tschemaName: {schema}"] if with_schema_name(schema, item_kind, schemas_enabled, lay) else []
    names = {t.name for t, *_ in model}
    # NAMEFIX3: entity types and entity relationships take the drafts' names (_minted_names), and each entity's properties
    # are unique in any case (_definition_names); a plan without such a collision keeps every name it always had
    classes, props, rels, links = _definition_names(plan, model)
    rel_of = {id(r): en for r, en in zip(plan.relationships, rels)}
    single = [r for r in plan.relationships if r.source in names and r.target in names and len(r.source_cols) == 1 and len(r.target_cols) == 1]
    expr = f"DirectLake - {item_name}"
    nl = "\n"
    parts: dict[str, str] = {
        ".platform": json.dumps({"$schema": PLATFORM_SCHEMA, "metadata": {"type": "Ontology", "displayName": name},
                                 "config": {"version": "2.0", "logicalId": "00000000-0000-0000-0000-000000000000"}}, indent=2) + nl,
        "database.tmdl": f"database {_tmdl(name)}{nl}\tcompatibilityLevel: 1000000{nl}",
        f"namespaces/{namespace}.tmdl": f"namespace {_tmdl(namespace)}{nl}\tlineageTag: {namespace}{nl}",
        "expressions.tmdl": nl.join([
            f"expression {_tmdl(expr)} =", "\t\tlet",
            f'\t\t    Source = AzureStorage.DataLake("https://onelake.dfs.fabric.microsoft.com/{workspace_id}/{item_id}", [HierarchicalNavigation=true])',
            "\t\tin", "\t\t    Source", f"\tlineageTag: {_tag(name, 'expression', item_id)}", ""]),
    }
    model_lines = [f"model {_tmdl(name)}", ""]
    model_lines += [f"ref table {_tmdl(classes[t.name])}" for t, *_ in model] + [""]
    model_lines += [f"ref entity {_tmdl(classes[t.name])}" for t, *_ in model] + [""]
    model_lines += [f"ref namespace {_tmdl(namespace)}", ""]
    parts["model.tmdl"] = nl.join(model_lines)

    for t, key, cols, rule in model:
        e = classes[t.name]
        lines = [f"table {_tmdl(e)}", f"\tlineageTag: {_tag(name, 'table', e)}", ""]
        for c in t.columns:
            pn = props[(t.name, c.name)]
            lines += [f"\tcolumn {_tmdl(pn)}", f"\t\tdataType: {prop_type(c.data_type)[0]}",
                      f"\t\tlineageTag: {_tag(name, 'column', e, pn)}", f"\t\tsourceColumn: {source_of.get((t.name, c.name), c.name)}", ""]
        # MLA: a combined plan's source table sits in its own schema (sap_KNA1 is KNA1 in sap)
        in_schema, entity = _multi.unflat(schema, t.name) if _multi.is_multi(schema) else (schema, f"{prefix}{t.name}")
        if t.name in bound:                                    # MLC2: bound to the conformed gold
            in_schema, entity = bound[t.name][0], bound[t.name][1]
        lines += [f"\tpartition {_tmdl(e)} = entity", "\t\tmode: directLake", "\t\tsource", f"\t\t\tentityName: {entity}",
                  *([f"\t\t\tschemaName: {in_schema}"] if schema_line else []), f"\t\t\texpressionSource: {_tmdl(expr)}", ""]
        for k, v in (("ONT_WorkspaceId", workspace_id), ("ONT_ItemId", item_id), ("ONT_ItemKind", item_kind), ("ONT_ItemName", item_name),
                     ("ONT_SqlEndpoint", sql_endpoint), ("ONT_SqlDatabase", item_name)):
            if v:
                lines += [f"\t\tannotation {k} = {one_line(v)}", ""]
        parts[f"tables/{e}.tmdl"] = nl.join(lines)

        desc = f"/// {t.name}: key {'+'.join(cols)} by rule {plan.label(rule, t.name)}" if cols else f"/// {t.name}: no key found (K3)"
        lines = [desc, f"entity {_tmdl(e)}", f"\tlineageTag: {_tag(name, 'entity', e)}", f"\tbackingTable: {_tmdl(e)}"]
        if key:
            lines.append(f"\tkeyProperty: {_tmdl(props.get((t.name, key), key))}")
        lines.append("")
        for c in t.columns:
            pn = props[(t.name, c.name)]
            lines += [f"\tproperty {_tmdl(pn)}", f"\t\tdataType: {prop_type(c.data_type)[0]}",
                      f"\t\tlineageTag: {_tag(name, 'column', e, pn)}", "", "\t\tbackingConfiguration",
                      f"\t\t\tvalueColumn: {_tmdl(e)}.{_tmdl(pn)}", ""]
        parts[f"entities/{e}.tmdl"] = nl.join(lines)

    if single:
        rel_lines, erel_lines = [], []
        for r in single:
            rn = links[id(r)]
            rel_lines += [f"relationship {_tmdl(rn)}", f"\tfromColumn: {_tmdl(classes[r.source])}.{_tmdl(props.get((r.source, r.source_cols[0]), r.source_cols[0]))}",
                          f"\ttoColumn: {_tmdl(classes[r.target])}.{_tmdl(props.get((r.target, r.target_cols[0]), r.target_cols[0]))}", ""]
            en = rel_of[id(r)]
            erel_lines += [f"/// {r.source}.{r.source_cols[0]} -> {r.target}.{r.target_cols[0]} by rule {plan.label(r.rule, r.source)}",
                           f"entityRelationship {_tmdl(en)}", f"\tlabel: {en}", f"\tlineageTag: {_tag(name, 'relationship', en)}",
                           f"\tfromEntity: {_tmdl(classes[r.source])}", f"\ttoEntity: {_tmdl(classes[r.target])}", "",
                           "\tbackingConfiguration", f"\t\trelationship: {_tmdl(rn)}", ""]
        parts["relationships.tmdl"] = nl.join(rel_lines)
        parts["entityRelationships.tmdl"] = nl.join(erel_lines)
    return parts


def _parts_model(plan: Plan, tables: list[str] | None, schema: str, item_kind: str, silver_schema: str | None,
                 schemas_enabled: bool | None, shared: dict | None):
    """The plan as ontology_parts reads it: (plan, source_of, bound, lay, schema, prefix, model). Raises ValueError when
    no table is left."""
    check_tables(plan.schema, tables)
    plan, source_of = safe_plan(plan)                          # TB3: property VBELN, sourceColumn VBAK~VBELN
    bound: dict = {}
    customer = {k: v for k, v in (shared or {}).items() if k != "concepts"}   # XL1: "concepts" is the product and supplier
    if customer:
        plan, bound = with_shared(plan, customer)
        tables = [*tables, SHARED_ENTITY] if tables else tables
    if (shared or {}).get("concepts"):
        plan, more = with_concepts(plan, shared["concepts"])
        bound.update(more)
        tables = [*tables, *more] if tables else tables
    own_keys = dict(plan.keys)
    plan, lay, schema, prefix = _carry(plan, tables, schema, item_kind, silver_schema, schemas_enabled)
    said: list = []
    if bound:                                                  # MLC2: a gold table has its own columns, never silver's
        plan, said = _bound_to_gold(plan, bound, own_keys)
    wanted = {x.lower() for x in tables} if tables else None
    model = _model(plan, wanted)
    if not model:
        raise ValueError("the ontology would be empty: no tables")
    return plan, source_of, bound, lay, schema, prefix, model, said


def _bound_to_gold(plan: Plan, bound: dict, own_keys: dict) -> tuple[Plan, list]:
    """MLC2: the plan with each table bound to gold having the gold table's columns, and only keys and relationships
    on those columns. MLC2FIX1: a combined key column (n226, CONO_ORNO_key) is written by the silver step only; the
    re-keyed gold tables are built from the source tables and do not have it, so a bound table keeps its own key from
    before the combined keys (CONO + ORNO, composite, so keyless as this module writes it) when the gold table has
    those columns, and no key otherwise. A relationship on a column the gold table does not have is left out, as
    before. Returns (plan, said): (table, key before, key now) per key changed and each relationship left out, for
    summary()'s notes."""
    from dataclasses import replace as _replace
    from .schema import Table as _Table
    plan.schema.tables.update({t: _Table(t, list(cols), schema=g) for t, (g, _, cols) in bound.items()})
    have = {t: {x.name for x in cols} for t, (_, _, cols) in bound.items()}
    keys = dict(plan.keys)
    for t in bound:
        cols, _rule = keys.get(t, ([], ""))
        if cols and not all(c in have[t] for c in cols):
            mine, rule = own_keys.get(t, ([], ""))
            keys[t] = (list(mine), rule) if mine and all(c in have[t] for c in mine) else ([], rule)
    said = [(t, plan.keys[t][0], keys[t][0]) for t in bound if keys.get(t) != plan.keys.get(t)]
    rels = [r for r in plan.relationships if all(r2 not in bound or all(c in have[r2] for c in cs)
                                                 for r2, cs in ((r.source, r.source_cols), (r.target, r.target_cols)))]
    said += [r for r in plan.relationships if r not in rels]
    return _replace(plan, keys=keys, relationships=rels), said


def _definition_names(plan: Plan, model) -> tuple[dict, dict, list, dict]:
    """NAMEFIX3: the names in the item definition, by graphql.field_names' rule (unique_names). Entity types (and their
    tables/ and entities/ parts) and entity relationships have the drafts' names (_minted_names): two tables that give
    one entity name (`order_items` and `OrderItems`, `orders` and `Orders`) no longer stop the definition, the one
    already named so keeps it and the other gets `_2`. A property (and its column in the table part) is the column's
    name, unique in any case within its entity (`Amount` and `amount` in a Warehouse table). The relationship between
    the tables is named from the entity names and unique in any case. Returns ({table: entity}, {(table, column):
    property}, [entity relationship or None per plan.relationships], {id(relationship): relationship name}); a plan
    without collisions gets the names it always got."""
    classes, _, rels = _minted_names(plan, model)
    props: dict = {}
    for t, *_ in model:
        got = unique_names([(c.name, c.name, True) for c in t.columns], fold=str.lower)
        props.update({(t.name, c): n for c, n in got.items()})
    names = {t.name for t, *_ in model}
    single = [r for r in plan.relationships if r.source in names and r.target in names and len(r.source_cols) == 1 and len(r.target_cols) == 1]
    links = unique_names([(id(r), f"{classes[r.source]}_{'_'.join(_ident(c) for c in r.source_cols)}_{classes[r.target]}", False)
                          for r in single], fold=str.lower)
    return classes, props, rels, links


def renamed_names(plan: Plan, *, tables: list[str] | None = None, schema: str = "dbo", item_kind: str = "Lakehouse",
                  silver_schema: str | None = None, schemas_enabled: bool | None = None, shared: dict | None = None,
                  **_ignored) -> list[dict]:
    """NAMEFIX3: what ontology_parts (with the same arguments) names otherwise than usual because another table, column
    or relationship has the usual name: [{kind, table or from/to, name, usual, shared_with, words}], in definition order;
    empty for a plan without such a collision. Krusgraph's note for the dry run, never sent."""
    plan, _, _, _, _, _, model, _ = _parts_model(plan, tables, schema, item_kind, silver_schema, schemas_enabled, shared)
    classes, props, rels, links = _definition_names(plan, model)
    out = []
    usual_class = {t.name: entity_name(t.name) for t, *_ in model}
    for t, *_ in model:
        e, u = classes[t.name], usual_class[t.name]
        if e != u:
            other = next((x for x, n in classes.items() if x != t.name and n.lower() == u.lower()), None)
            out.append({"kind": "entity", "table": t.name, "name": e, "usual": u, "shared_with": other,
                        "words": f"the table {t.name} is the entity type {e}, because "
                                 + (f"the table {other} has the name {classes[other]}" if other else f"a relationship type has the name {u}")
                                 + ", and the definition gives each entity type and relationship type its own name, compared without case"})
    for t, *_ in model:
        for c in t.columns:
            pn = props[(t.name, c.name)]
            if pn != c.name:
                other = next((o.name for o in t.columns if o.name != c.name and props[(t.name, o.name)].lower() == c.name.lower()), None)
                out.append({"kind": "property", "table": t.name, "column": c.name, "name": pn, "usual": c.name, "shared_with": other,
                            "words": f"{t.name}.{c.name} is the property {pn} of {classes[t.name]}, because {t.name}.{other} has the "
                                     "same name in another case, and the definition gives each property of an entity type its own name, "
                                     "compared without case"})
    names = set(classes)
    for r, en in zip(plan.relationships, rels):
        if en is None or r.source not in names or r.target not in names:
            continue
        u = _entity_relationship_name(r, plan)
        if en != u:
            out.append({"kind": "relationship", "from": r.source, "to": r.target, "columns": list(r.source_cols), "name": en,
                        "usual": u, "words": f"{r.source}.{'+'.join(r.source_cols)} -> {r.target} is the relationship type {en}, "
                                             f"because {u} is already the name of an entity type or another relationship type"})
    for r in plan.relationships:
        rn = links.get(id(r))
        if rn is None:
            continue
        u = f"{classes[r.source]}_{'_'.join(_ident(c) for c in r.source_cols)}_{classes[r.target]}"
        if rn != u:
            out.append({"kind": "table_relationship", "from": r.source, "to": r.target, "columns": list(r.source_cols), "name": rn,
                        "usual": u, "words": f"the relationship between the tables for {r.source}.{'+'.join(r.source_cols)} -> {r.target} "
                                             f"is {rn}, because another one has the name {u}"})
    return out


def envelope(name: str, parts: dict[str, str], description: str = "") -> dict:
    """The request body for POST /workspaces/{id}/ontologies (or updateDefinition without displayName)."""
    return {"displayName": name, "description": description or f"Generated by Krusgraph from the inferred plan: {len(parts)} parts.",
            "definition": {"parts": [{"path": p, "payload": base64.b64encode(text.encode("utf-8")).decode("ascii"), "payloadType": "InlineBase64"}
                                     for p, text in parts.items()]}}


def _minted_names(plan: Plan, model) -> tuple[dict, dict, list]:
    """TTLFIX1: the local names the Turtle and the RDF/XML drafts give classes, datatype properties and object properties,
    unique together, by graphql.field_names' rule (unique_names): classes and relationships first, compared in any case
    (NAMEFIX3: the item definition, ontology_parts, takes the same names, and TMDL names and part paths differ in more
    than case; a table already named as its class keeps the name, else the first table; a relationship never outranks a
    table), then each class's
    columns (a column already named as its property's part keeps it, else the first in column order). Returns
    ({table: class}, {(table, column): property}, [relationship or None per plan.relationships]); a plan without
    collisions gets the names it always got."""
    tables = {t.name for t, *_ in model}
    graph = [(("t", t.name), entity_name(t.name), entity_name(t.name) == t.name) for t, *_ in model]
    graph += [(("r", i), _entity_relationship_name(r, plan), False) for i, r in enumerate(plan.relationships)
              if r.source in tables and r.target in tables]
    named = unique_names(graph, fold=str.lower)           # NAMEFIX3: in any case, as the item definition needs them
    classes = {t.name: named[("t", t.name)] for t, *_ in model}
    rels = [named.get(("r", i)) for i in range(len(plan.relationships))]
    props_in = [((t.name, c.name), f"{classes[t.name]}__{_ident(c.name)}", _ident(c.name) == c.name) for t, *_ in model for c in t.columns]
    props = unique_names(props_in, reserved=set(named.values()))
    return classes, props, rels


def _ttl_str(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "\\r") + '"'


_XSD = {"int64": "xsd:integer", "double": "xsd:double", "dateTime": "xsd:dateTime", "boolean": "xsd:boolean", "string": "xsd:string"}


def ontology_ttl(plan: Plan, name: str, schema: str = "dbo", tables: list[str] | None = None, base: str = "",
                 silver_schema: str | None = None, schemas_enabled: bool | None = None) -> str:
    """Turtle for the portal's Import ontology (an empty item): classes, datatype properties, object properties, with
    the rule in every description and the table in the class description. Bindings are not part of a TTL import."""
    check_tables(plan.schema, tables)
    plan, _ = safe_plan(plan)
    plan, _, schema, prefix = _carry(plan, tables, schema, silver_schema=silver_schema, schemas_enabled=schemas_enabled)
    wanted = {x.lower() for x in tables} if tables else None
    model = _model(plan, wanted)
    base = base or f"urn:krusgraph:ontology:{_ident(name)}"
    out = ["@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .", "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .",
           "@prefix owl: <http://www.w3.org/2002/07/owl#> .", "@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .",
           "@prefix skos: <http://www.w3.org/2004/02/skos/core#> .", f"@prefix : <{base}#> .", "",
           f"<{base}> a owl:Ontology ;", f"    rdfs:label {_ttl_str(name)} ;",
           f"    rdfs:comment {_ttl_str('Generated by Krusgraph from inferred keys and relationships; every description names the rule (' + _rule_ids.every('-') + ').')} .", ""]
    classes, props, rels = _minted_names(plan, model)
    for t, key, cols, rule in model:
        e = classes[t.name]
        keytxt = f"key {'+'.join(cols)} ({rule})" if cols else "no key (K3)"
        out += [f":{e} a owl:Class ;", f"    rdfs:label {_ttl_str(e)} ;", f"    skos:altLabel {_ttl_str(t.name)} ;",
                f"    rdfs:comment {_ttl_str(f'Table {schema}.{prefix}{t.name}; {keytxt}.')} .", ""]
        for c in t.columns:
            comment = f"Column {c.name} ({c.data_type})" + ("; key." if c.name in cols else ".")
            said = _sap_terms.describe(plan, t.name, c.name)     # SR4: declared texts only
            alt = _sap_terms.alt_label(plan, t.name, c.name)
            out += [f":{props[(t.name, c.name)]} a owl:DatatypeProperty ;", f"    rdfs:label {_ttl_str(c.name)} ;", f"    rdfs:domain :{e} ;",
                    f"    rdfs:range {_XSD[prop_type(c.data_type)[0]]} ;"]
            out += [f"    skos:altLabel {_ttl_str(alt)} ;"] if alt else []
            out += [f"    rdfs:comment {_ttl_str(comment + (' ' + said + '.' if said else ''))} .", ""]
    for r, en in zip(plan.relationships, rels):
        if en is None:
            continue
        comment = f"{r.source}.{'+'.join(r.source_cols)} -> {r.target}.{'+'.join(r.target_cols)} by rule {plan.label(r.rule, r.source)}."
        out += [f":{en} a owl:ObjectProperty ;", f"    rdfs:label {_ttl_str(en)} ;", f"    rdfs:domain :{classes[r.source]} ;",
                f"    rdfs:range :{classes[r.target]} ;", f"    rdfs:comment {_ttl_str(comment)} .", ""]
    return "\n".join(out)


# ---------------------------------------------------------------- RDF/XML for Microsoft's Ontology Playground (n80)
# Ontology Playground (https://github.com/microsoft/Ontology-Playground) imports RDF/XML only, not Turtle. Written in
# Python after its RDF/XML subset as of commit 7bf7acb427424ce68f917fa26f484fb06ca42051: src/lib/rdf/serializer.ts (the
# element shapes), docs/external-rdf-generators.md (what its importer reads) and docs/rdf-export-profiles.md (the
# 8 MiB limit, no DOCTYPE). Copyright (c) Microsoft Corporation, MIT licence
# (https://github.com/microsoft/Ontology-Playground/blob/7bf7acb427424ce68f917fa26f484fb06ca42051/LICENSE; the text is
# also in tests/fixtures/rdf/LICENSE-Ontology-Playground.txt). Differences from serializer.ts, after the generator
# guide: no xml:base (every IRI is absolute), the metadata namespace below bound to `ont:`, no icons or colours.
PLAYGROUND_NS = "https://microsoft.github.io/Ontology-Playground/ns/metadata#"
RDFXML_MAX_BYTES = 8 * 1024 * 1024            # the Playground's limit for an RDF source (MAX_RDF_SOURCE_BYTES)
_XML_FORBIDDEN = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff￾￿]")


def _xml(s: str) -> str:
    """Text or an attribute value as XML: the characters XML 1.0 forbids dropped, the five specials escaped."""
    s = _XML_FORBIDDEN.sub("", str(s))
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;").replace("'", "&apos;")


def graph_id(iri: str) -> str:
    """The id the Playground gives a class or an object property: the IRI's local name (after the last `#`, else the
    last `/`) with only its first character lower-cased (external-rdf-generators.md, "Entities")."""
    local = iri[iri.rfind("#") + 1:] if "#" in iri else iri[iri.rfind("/") + 1:]
    return local[:1].lower() + local[1:]


def ontology_rdfxml(plan: Plan, name: str, schema: str = "dbo", tables: list[str] | None = None, base: str = "") -> str:
    """The plan as RDF/XML for Ontology Playground's Import (a file import): an `owl:Class` with `rdfs:label` per table,
    an `owl:DatatypeProperty` per column with exactly one domain and an XSD range (`ont:isIdentifier` on a single string
    or integer key, as Fabric IQ takes it), an `owl:ObjectProperty` with domain and range per relationship
    (`ont:cardinality`), the table, key and rule in each `rdfs:comment`. Root `rdf:RDF`, no DOCTYPE, no xml:base, absolute
    IRIs only. Ids are made unique after the Playground's own rule (first letter lower-cased), across classes and
    relationships, so its importer never has to number them. Schema only: no rows, no bindings."""
    check_tables(plan.schema, tables)
    plan, _ = safe_plan(plan, refuse=False)            # _xml escapes the names
    plan, _, schema, _prefix = _carry(plan, tables, schema)
    wanted = {x.lower() for x in tables} if tables else None
    model = _model(plan, wanted)
    if not model:
        raise ValueError("the ontology would be empty: no tables")
    ns =(base or f"urn:krusgraph:ontology:{_ident(name)}").rstrip("#") + "#"
    rule = plan.label if hasattr(plan, "label") else (lambda r, t=None: r)
    local_classes, local_props, local_rels = _minted_names(plan, model)       # TTLFIX1: the Turtle draft's names
    classes = {t: ns + local for t, local in local_classes.items()}
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           "<rdf:RDF",
           '    xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"',
           '    xmlns:rdfs="http://www.w3.org/2000/01/rdf-schema#"',
           '    xmlns:owl="http://www.w3.org/2002/07/owl#"',
           '    xmlns:xsd="http://www.w3.org/2001/XMLSchema#"',
           f'    xmlns:ont="{PLAYGROUND_NS}">',
           "",
           f'    <owl:Ontology rdf:about="{_xml(ns[:-1])}">',
           f"        <rdfs:label>{_xml(name)}</rdfs:label>",
           "        <rdfs:comment>Draft generated by Krusgraph from inferred keys and relationships; every description names "
           f"the rule ({_rule_ids.every('-')}). Review before use.</rdfs:comment>",
           "    </owl:Ontology>", ""]
    for t, key, cols, krule in model:
        keytxt = f"key {'+'.join(cols)} ({rule(krule, t.name)})" if cols else "no key (K3)"
        out += [f'    <owl:Class rdf:about="{_xml(classes[t.name])}">',
                f"        <rdfs:label>{_xml(classes[t.name][len(ns):])}</rdfs:label>",
                f"        <rdfs:comment>{_xml(f'Table {schema}.{_prefix}{t.name}; {keytxt}.')}</rdfs:comment>",
                "    </owl:Class>", ""]
    for t, key, cols, krule in model:
        cls = classes[t.name]
        for c in t.columns:
            iri = ns + local_props[(t.name, c.name)]
            comment = f"Column {c.name} ({c.data_type})" + ("; key." if c.name in cols else ".")
            said = _sap_terms.describe(plan, t.name, c.name)     # SR4: declared texts only
            comment += f" {said}." if said else ""
            out += [f'    <owl:DatatypeProperty rdf:about="{_xml(iri)}">',
                    f"        <rdfs:label>{_xml(c.name)}</rdfs:label>",
                    f'        <rdfs:domain rdf:resource="{_xml(cls)}"/>',
                    f'        <rdfs:range rdf:resource="http://www.w3.org/2001/XMLSchema#{_XSD[prop_type(c.data_type)[0]][4:]}"/>',
                    f"        <rdfs:comment>{_xml(comment)}</rdfs:comment>"]
            if key and c.name == key:
                out.append("        <ont:isIdentifier>true</ont:isIdentifier>")
            out += ["    </owl:DatatypeProperty>", ""]
    keys = {t.name: {c.lower() for c in cols} for t, _, cols, _ in model}
    for r, local in zip(plan.relationships, local_rels):
        if local is None:
            continue
        iri = ns + local
        one = keys[r.source] and {c.lower() for c in r.source_cols} == keys[r.source]      # the source's own key: 1:1
        comment = f"{r.source}.{'+'.join(r.source_cols)} -> {r.target}.{'+'.join(r.target_cols)} by rule {rule(r.rule, r.source)}."
        out += [f'    <owl:ObjectProperty rdf:about="{_xml(iri)}">',
                f"        <rdfs:label>{_xml(iri[len(ns):])}</rdfs:label>",
                f'        <rdfs:domain rdf:resource="{_xml(classes[r.source])}"/>',
                f'        <rdfs:range rdf:resource="{_xml(classes[r.target])}"/>',
                f"        <rdfs:comment>{_xml(comment)}</rdfs:comment>",
                f"        <ont:cardinality>{'one-to-one' if one else 'many-to-one'}</ont:cardinality>",
                "    </owl:ObjectProperty>", ""]
    out.append("</rdf:RDF>")
    text = "\n".join(out) + "\n"
    size = len(text.encode("utf-8"))
    if size > RDFXML_MAX_BYTES:
        raise ValueError(f"the RDF/XML is {size:,} bytes; Ontology Playground reads at most {RDFXML_MAX_BYTES:,} (8 MiB). "
                         "Use tables= to export part of the plan.")
    return text


def ontology_files(plan: Plan, name: str, *, workspace_id: str, item_id: str, item_name: str, item_kind: str = "Lakehouse",
                   schema: str = "dbo", sql_endpoint: str = "", tables: list[str] | None = None,
                   schemas_enabled: bool | None = None) -> dict[str, str]:
    """Everything as files under ontology/<name>/: the definition parts, the TTL, the bindings and a README."""
    parts = ontology_parts(plan, name, workspace_id=workspace_id, item_id=item_id, item_name=item_name, item_kind=item_kind,
                           schema=schema, sql_endpoint=sql_endpoint, tables=tables, schemas_enabled=schemas_enabled)
    folder = f"ontology/{_ident(name)}"
    files = {f"{folder}/definition/{p}": text for p, text in parts.items()}
    files[f"{folder}/{_ident(name)}.ttl"] = ontology_ttl(plan, name, schema, tables, schemas_enabled=schemas_enabled)
    files[f"{folder}/{_ident(name)}.rdf"] = ontology_rdfxml(plan, name, schema, tables)
    files[f"{folder}/bindings.json"] = json.dumps(bindings(plan, item_name, schema, tables, schemas_enabled=schemas_enabled), indent=2) + "\n"
    files[f"{folder}/README.generated.md"] = _readme(name, summary(plan, tables, schema, schemas_enabled=schemas_enabled), workspace_id)
    return files


def _readme(name: str, s: dict, workspace_id: str) -> str:
    notes = "".join(f"- {n}\n" for n in s["notes"]) or "- nothing; every entity type has a key and every relationship is single-column\n"
    return f"""# {name}: Fabric IQ ontology draft (generated)

{s['entity_types']} entity types ({s['with_key']} with a key), {s['relationship_types']} relationship types
({s['skipped_relationships']} composite-column relationships left for the portal).
{chr(10) + s['reads'] + chr(10) if s.get('reads') else ''}
Two ways in:

1. **REST / Git:** `definition/` is a generation-2 ontology item definition. Create the item with
   `POST https://api.fabric.microsoft.com/v1/workspaces/{workspace_id}/ontologies` and the parts base64-encoded
   (delegated scope `Item.ReadWrite.All`, Contributor on the workspace), or commit it through Git integration.
2. **Portal:** create an empty ontology item, *Import ontology* with the `.ttl` file (entity types, properties,
   relationships), then bind each entity type to its table following `bindings.json`.
3. **Ontology Playground:** the `.rdf` file is the same schema as RDF/XML, for Microsoft's Ontology Playground
   (Import / Export, file import); a draft to look at and edit there, not a Fabric item.

To review before trusting:

{notes}
Ontology is in preview; its definition format can change. This draft follows the item's own definition as of 2026.
"""
