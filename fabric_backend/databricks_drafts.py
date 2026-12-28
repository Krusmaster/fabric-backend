"""Databricks drafts from the plan (round n13, Draft only): pure generators that turn a plan into Databricks SQL, a
Lakeflow pipeline, metric views and a bundle. Nothing here calls Databricks; the creating tools in mcp_server.py apply
two of them through the adapter (platforms/databricks.py), dry run by default.

What each piece rests on (docs.databricks.com and Databricks' own repositories, read 26 October 2026; docs.databricks.com
was read through search summaries because this environment could not open it, so the quotes there are close
paraphrases; databricks/cli, databricks/bundle-examples and databricks/dbt-databricks were read as source):

- Informational constraints (sql/language-manual/sql-ref-syntax-ddl-alter-table-add-constraint, tables/constraints,
  sql/user/queries/query-optimization-constraints; GA): `ALTER TABLE t ADD CONSTRAINT name PRIMARY KEY (cols) [RELY]`
  and `... FOREIGN KEY (cols) REFERENCES parent (cols) [RELY]`. Databricks does not enforce them. RELY lets the
  optimizer rewrite queries with the constraint (drop a DISTINCT, an aggregate or a join), and "it is the user's
  responsibility to check whether a constraint is satisfied", so RELY is written only where validate_plan's counts hold
  (a key unique and without NULLs; a reference without orphans to a unique key). A PRIMARY KEY's columns must be NOT
  NULL, and `ALTER TABLE t ALTER COLUMN c SET NOT NULL` is enforced on existing and new data, so it is written only when
  asked (set_not_null) and only for columns the counts show without NULLs. A FOREIGN KEY needs a PRIMARY KEY on the
  parent. There is no ADD CONSTRAINT IF NOT EXISTS: constraints already declared (K0, R0) are left out. Adding one
  needs ownership of the table (ALTER TABLE: "All other operations require ownership of the table"), SET NOT NULL
  needs MODIFY, a foreign key SELECT on the parent.
- The pipeline (Lakeflow pipelines, earlier Lakeflow Spark Declarative Pipelines and, before that, Delta Live Tables;
  ldp/developer/ldp-sql-ref-create-materialized-view, ldp/expectations, ldp/expectation-patterns):
  `CREATE OR REFRESH [PRIVATE] MATERIALIZED VIEW name (CONSTRAINT c EXPECT (expr) ON VIOLATION DROP ROW, ...) COMMENT
  '...' AS query`. An expectation sees one row and "cannot contain a subquery", so each reference is looked up in the
  query and checked on the row, and uniqueness is the query's job (row_number over the key); a PRIVATE materialized
  view is not published to the catalog. A pipeline reads other schemas and catalogs by full name and, in the default
  publishing mode, writes to several schemas. SQL notebooks use the Databricks source format (`-- Databricks notebook
  source`, cells split by `-- COMMAND ----------`).
- Metric views (uc-semantics/metric-views/yaml-reference, uc-semantics/metric-views/joins and
  uc-semantics/metric-views/feature-availability, each read directly on 26 December 2026 and dated 23 December 2026;
  round DBXDRIFT1): `CREATE OR REPLACE VIEW name WITH METRICS LANGUAGE YAML AS $$ ... $$`, YAML version 1.1 with source,
  joins (name, source, on, rely), fields and measures (name, expr), queried with MEASURE(). The key is `fields`: "The
  `dimensions` keyword is accepted as a synonym for backward compatibility", so the draft writes `fields`. A join is
  many-to-one by default, and `rely: {at_most_one_match: true}` "declares that at most one row in the joined table
  matches each row in the source"; "This relationship is not validated at runtime. If multiple rows in the joined table
  match a single source row, measures (such as SUM and COUNT) return incorrect results." So it is written only for a
  join validate_plan counted (_counted below, the rule the FOREIGN KEY ... RELY draft uses), and every other join gets
  a comment with the reason. The joins page words the same warning as "This property is not validated at runtime".
  The feature table lists `rely.at_most_one_match` under Databricks Runtime 18.1. UNIQUE constraints (Public Preview,
  Runtime 18.2) are not read as keys yet: the plan has one declared key per table, its primary key (K0).
- Bundles (Declarative Automation Bundles, the name of Databricks Asset Bundles since March 2026; databricks/cli
  bundle/schema/jsonschema.json and databricks/bundle-examples lakeflow_pipelines_sql, default_sql): databricks.yml
  with bundle.name, include, variables and targets (mode: development / production); resources.pipelines with catalog,
  schema, serverless and libraries; resources.jobs with sql_task (warehouse_id, file) and pipeline_task.

Every target is in a schema of its own and never a source table: the generators refuse before writing anything else.
"""
from __future__ import annotations

import json
import re

from . import draft_totals as _draft, gold as _gold, privacy as _privacy, silver as _silver
from .codegen import one_line as _one_line
from .dialects import DATABRICKS
from .infer import RULES, Plan, PlanInputError

Q = DATABRICKS.quote
LAKEFLOW = "Lakeflow pipeline (Lakeflow Spark Declarative Pipelines, formerly Delta Live Tables)"
NOTEBOOK_HEADER = "-- Databricks notebook source"
CELL = "\n\n-- COMMAND ----------\n\n"
_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,99}\Z")


def _rule_text(rule: str | None) -> str:
    return RULES.get(rule or "", rule or "").split(";")[0].split(" — ")[0]


def _name(*parts: str) -> str:
    return re.sub(r"[^a-z0-9_]+", "_", "_".join(parts).lower()).strip("_")[:120]


def _full(catalog: str, schema: str, table: str) -> str:
    return ".".join(Q(x) for x in (catalog, schema, table))


def _check_schema(label: str, value: str) -> str:
    value = (value or "").strip()
    if not _IDENT.match(value):
        raise PlanInputError(f"{label}: letters, digits and underscores, starting with a letter")
    return value


def _never_a_source(plan: Plan, catalog: str, targets: list[tuple[str, str]]) -> None:
    """Refuse when a target (schema, name) is one of the source tables."""
    sources = {(plan.schema.schema.lower(), t.name.lower()) for t in plan.schema}
    hit = [f"{catalog}.{s}.{n}" for s, n in targets if (s.lower(), n.lower()) in sources]
    if hit:
        raise PlanInputError(f"{', '.join(hit)} would be written, and {'it is a source table' if len(hit) == 1 else 'they are source tables'}; "
                             "choose another target schema")


# ------------------------------------------------------------------ informational constraints --------------------

def _counted(plan: Plan, r, checked_keys: dict, checked_rels: dict, declared_is_enough: bool = False) -> tuple[dict | None, bool, str]:
    """(the relationship's entry in validate_plan's answer or None, whether the counts hold, the reason in words). The
    counts hold when every referencing value finds a row and the referenced key was counted unique. One rule for both
    promises Databricks does not check itself: RELY on a FOREIGN KEY and rely.at_most_one_match on a metric view join.
    declared_is_enough: a declared key (K0) that this run did not count is taken as unique (the FOREIGN KEY draft, where
    the PRIMARY KEY it points at is declared already); a key that was counted and is not unique never is."""
    v = checked_rels.get((r.source, tuple(c.lower() for c in r.source_cols), r.target))
    if v is None:
        return None, False, "not checked against the data"
    if not v["verdict"].startswith("holds"):
        return v, False, v["verdict"]
    k = checked_keys.get(r.target)
    if k is None:
        if declared_is_enough and plan.keys[r.target][1] == "K0":
            return v, True, v["verdict"]
        return v, False, f"the key of {r.target} was not counted"
    if not k["verdict"].startswith("unique"):
        return v, False, f"the key of {r.target} is {k['verdict']}"
    if sorted(c.lower() for c in k["columns"]) != sorted(c.lower() for c in r.target_cols):
        return v, False, f"{r.target}.{'+'.join(r.target_cols)} is not the key that was counted ({'+'.join(k['columns'])})"
    return v, True, f"{v['verdict']}; {r.target}.{'+'.join(r.target_cols)} {k['verdict']}"


def constraints(plan: Plan, catalog: str, validation: dict | None = None, set_not_null: bool = False) -> dict:
    """ALTER TABLE statements for the plan's keys (PRIMARY KEY) and relationships (FOREIGN KEY) that Unity Catalog does
    not declare yet, each with the rule behind it. With `validation` (evidence.validate's answer) RELY is added where the
    counts hold and a key the data contradicts is left out; without it nothing gets RELY."""
    schema = plan.schema.schema
    checked_keys = {k["table"]: k for k in (validation or {}).get("keys", [])}
    checked_rels = {(r["source"], tuple(c.lower() for c in r["columns"]), r["target"]): r for r in (validation or {}).get("relationships", [])}
    statements, skipped, declared = [], [], []
    pk_ok: set[str] = set()
    for table, (cols, rule) in sorted(plan.keys.items(), key=lambda kv: kv[0].lower()):
        t = plan.schema[table]
        full = _full(catalog, schema, table)
        if rule == "K0":
            declared.append({"table": table, "constraint": "PRIMARY KEY", "columns": cols})
            pk_ok.add(table)
            continue
        v = checked_keys.get(table)
        if v is not None and not v["verdict"].startswith("unique"):
            skipped.append({"table": table, "constraint": "PRIMARY KEY", "columns": cols, "rule": rule,
                            "why": f"validate_plan: {v['verdict']}; a primary key the data contradicts would mislead every reader of it"})
            continue
        nullable = [c for c in cols if next((x.nullable for x in t.columns if x.name == c), None) is not False]
        if nullable and not set_not_null:
            skipped.append({"table": table, "constraint": "PRIMARY KEY", "columns": cols, "rule": rule,
                            "why": f"{', '.join(nullable)} may hold NULLs by its definition, and a PRIMARY KEY needs NOT NULL columns; "
                                   "set_not_null=true adds ALTER COLUMN ... SET NOT NULL first (Delta enforces it on every later write)"})
            continue
        if nullable and v is None:
            skipped.append({"table": table, "constraint": "PRIMARY KEY", "columns": cols, "rule": rule,
                            "why": "SET NOT NULL fails on a column with NULLs and is enforced afterwards; validate=true first, so the "
                                   "counts show there are none"})
            continue
        rely = v is not None
        for c in nullable:
            statements.append({"kind": "not_null", "table": table, "columns": [c], "rule": rule,
                               "why": f"a PRIMARY KEY needs NOT NULL columns; validate_plan found no NULL in {table}.{c}",
                               "sql": f"ALTER TABLE {full} ALTER COLUMN {Q(c)} SET NOT NULL"})
        name = _name(table, "pk")
        statements.append({"kind": "primary_key", "table": table, "columns": cols, "rule": rule, "name": name, "rely": rely,
                           "why": f"key {' + '.join(cols)} by rule {rule} ({_rule_text(rule)})"
                                  + (f"; RELY because validate_plan: {v['verdict']}" if rely else "; NORELY: not checked against the data"),
                           "sql": f"ALTER TABLE {full} ADD CONSTRAINT {Q(name)} PRIMARY KEY ({', '.join(Q(c) for c in cols)})" + (" RELY" if rely else "")})
        pk_ok.add(table)
    for r in plan.relationships:
        if r.rule == "R0":
            declared.append({"table": r.source, "constraint": "FOREIGN KEY", "columns": r.source_cols, "references": r.target})
            continue
        if r.target not in pk_ok:
            skipped.append({"table": r.source, "constraint": "FOREIGN KEY", "columns": r.source_cols, "references": r.target, "rule": r.rule,
                            "why": f"a FOREIGN KEY needs a PRIMARY KEY on {r.target}, and that one is left out above"})
            continue
        v, rely, why = _counted(plan, r, checked_keys, checked_rels, declared_is_enough=True)
        name = _name(r.source, *r.source_cols, "fk", r.target)
        statements.append({"kind": "foreign_key", "table": r.source, "columns": list(r.source_cols), "references": r.target,
                           "target_columns": list(r.target_cols), "rule": r.rule, "name": name, "rely": rely,
                           "why": f"{r.source}.{'+'.join(r.source_cols)} -> {r.target}.{'+'.join(r.target_cols)} by rule {r.rule} "
                                  f"({_rule_text(r.rule)}{'; ' + r.note if r.note else ''})"
                                  + (f"; RELY because validate_plan: {v['verdict']}" if rely else f"; NORELY: {why}"),
                           "sql": f"ALTER TABLE {_full(catalog, schema, r.source)} ADD CONSTRAINT {Q(name)} FOREIGN KEY "
                                  f"({', '.join(Q(c) for c in r.source_cols)}) REFERENCES {_full(catalog, schema, r.target)} "
                                  f"({', '.join(Q(c) for c in r.target_cols)})" + (" RELY" if rely else "")})
    lines = [_one_line(f"-- Informational constraints for {catalog}.{schema}, generated by Krusgraph from the plan. Databricks does not enforce"),
             "-- PRIMARY KEY or FOREIGN KEY; RELY lets the optimizer use one, so it is written only where the counts held.",
             "-- Adding a constraint needs ownership of the table; ALTER COLUMN ... SET NOT NULL needs MODIFY and is enforced."]
    for st in statements:
        lines += ["", _one_line(f"-- {st['why']}"), st["sql"] + ";"]
    return {"catalog": catalog, "schema": schema, "statements": statements, "skipped": skipped, "declared": declared,
            "validated": validation is not None, "sql": "\n".join(lines) + "\n"}


# ------------------------------------------------------------------ the pipeline -------------------------------------

def _struct(cols: list[str], masked: set[str], alias: str = "") -> str:
    """to_json(named_struct(...)) of a row, personal columns as '***'; `alias` qualifies the columns (r.) where the
    query joins another table that may have a column of the same name."""
    parts = []
    for c in cols:
        parts.append("'" + c.replace("\\", "").replace("'", "") + "', " + ("'***'" if c.lower() in masked else alias + Q(c)))
    return "to_json(named_struct(" + ", ".join(parts) + "))"


def _no_reference(chk: dict) -> list[str]:
    """The values SAP writes for "no reference" in this check's columns, as predicates ({a} is the alias): a blank outside
    the client column, and the initial value the SAP pack names (silver.has_reference reads the same two lists)."""
    return ([f"trim({{a}}{Q(c)}) = ''" for c in chk.get("blank") or []] + [f"trim({{a}}{Q(c)}) RLIKE '^0+$'" for c in chk.get("initial") or []])


def _silver_cells(plan: Plan, s: dict, catalog: str) -> tuple[list[str], list[str]]:
    """(cells, quarantine selects) of the silver notebook, one cell per table in the spec's order."""
    schema, silver_schema = s["source"]["schema"], s["silver_schema"]
    chosen = {t["table"] for t in s["tables"]}
    cells, quarantine = [], []
    for spec_t in s["tables"]:
        t = spec_t["table"]
        cols = plan.schema[t].column_names
        masked = {c.lower() for c in s["personal"].get(t, [])} if s["mask_personal_data"] else set()
        key, rule = spec_t["key"], spec_t["key_rule"]
        src = _full(catalog, schema, t)
        ranked, checked = _name(t, "_ranked"), _name(t, "_checked")
        ranked, checked = f"{t.lower()}__ranked" if _IDENT.match(f"{t}__ranked") else ranked, f"{t.lower()}__checked" if _IDENT.match(f"{t}__checked") else checked
        notes = [f"-- {t}: from {catalog}.{schema}.{t} into {catalog}.{silver_schema}.{t}."]
        if key and not spec_t.get("dedupe") and not spec_t.get("fix_key"):     # n208: a guessed key removes no rows
            notes.append(f"-- Key {' + '.join(key)} by rule {rule} ({_rule_text(rule)}), {spec_t.get('key_basis', 'not checked')}: every row "
                         f"is kept, {_silver.NOT_CHECKED}.")
            rank = "1"
        elif key:
            notes.append(f"-- Key {' + '.join(key)} by rule {rule} ({_rule_text(rule)}); a row without it identifies nothing and is dropped.")
            if spec_t["order_by"]:
                order = f"{Q(spec_t['order_by'])} DESC NULLS LAST"
                notes.append(f"-- Rows that share the key: the latest by {spec_t['order_by']} wins ({spec_t['order_why']}).")
            else:
                order = "xxhash64(" + ", ".join(Q(c) for c in cols) + ")"
                notes.append("-- Rows that share the key: one per key by a hash of its content, so a re-run keeps the same row "
                             "(no column is named like a load or change time; order_by names one).")
            rank = f"row_number() OVER (PARTITION BY {', '.join(Q(c) for c in key)} ORDER BY {order})"
        else:
            notes.append("-- No key (rule K3): copied without de-duplication.")
            rank = "1"
        if not (spec_t.get("dedupe") or spec_t.get("fix_key")):
            key = []                                                  # n208: from here on, no row is dropped for its key
        expectations, lookups, helpers = [], [], []
        if key:
            expectations.append((f"-- {rule}: the key {' + '.join(key)} must be present",
                                 f"CONSTRAINT {_name(t, 'key', 'present')} EXPECT ({' AND '.join(Q(c) + ' IS NOT NULL' for c in key)}) ON VIOLATION DROP ROW"))
        for i, chk in enumerate(spec_t["checks"], 1):
            parent = chk["parent"]
            from_silver = chk["parent_from"] == "silver" and parent != t and parent in chosen
            ptable = _full(catalog, silver_schema, parent) if from_silver else _full(catalog, schema, parent)
            helper = f"_krusgraph_found_{i}"
            helpers.append(helper)
            on = " AND ".join(f"r.{Q(a)} = p{i}.{Q(b)}" for a, b in zip(chk["columns"], chk["parent_columns"]))
            lookups.append(f"LEFT JOIN (SELECT DISTINCT {', '.join(Q(c) for c in chk['parent_columns'])} FROM {ptable}) AS p{i} ON {on}")
            where = "silver" if from_silver else "source"
            why = (f"-- {chk['rule']}: {t}.{'+'.join(chk['columns'])} points at {parent}.{'+'.join(chk['parent_columns'])} "
                   f"({_rule_text(chk['rule'])}{'; ' + chk['note'] if chk.get('note') else ''}), checked against the {where} table; "
                   "a row whose reference finds nothing is dropped, a NULL reference stays (unknown, not wrong)")
            keep = bool(chk.get("keep"))                                  # DRAFTSUM1: set only with KRUSGRAPH_TRUE_TOTALS on
            if keep:
                why = why.replace("a row whose reference finds nothing is dropped", "a row whose reference finds nothing is kept, so no "
                                  "amount goes missing, and the expectation counts it")
            cond = "(" + " OR ".join(f"{Q(c)} IS NULL" for c in chk["columns"]) + f") OR {Q(helper)} IS NOT NULL"
            blank = _no_reference(chk) if _draft.on() else []             # DRAFTSUM1: an empty SAP field is no reference
            if blank:
                cond = f"{cond} OR " + " OR ".join(x.format(a="") for x in blank)
            expectations.append((why, f"CONSTRAINT {_name(t, *chk['columns'], 'in', parent)} EXPECT ({cond})" + ("" if keep else " ON VIOLATION DROP ROW")))
            q_sel = (f"SELECT {DATABRICKS.literal(t)} AS source_table, {DATABRICKS.literal(chk['rule'])} AS rule, "
                     f"{DATABRICKS.literal('reference ' + '+'.join(chk['columns']) + ' finds no row in ' + parent + ('; kept in silver as it is' if keep else ''))} AS reason, "
                     f"{_struct(cols, masked, 'r.')} AS row_json, current_timestamp() AS checked_at\n"
                     f"FROM {ranked} AS r {lookups[-1]}\nWHERE r._krusgraph_rank = 1"
                     + "".join(f" AND r.{Q(c)} IS NOT NULL" for c in key)
                     + "".join(f" AND r.{Q(c)} IS NOT NULL" for c in chk["columns"])
                     + "".join(f" AND NOT ({x.format(a='r.')})" for x in blank)
                     + f" AND p{i}.{Q(chk['parent_columns'][0])} IS NULL")
            quarantine.append(q_sel)
        stage1 = (f"CREATE OR REFRESH PRIVATE MATERIALIZED VIEW {ranked}\n"
                  f"COMMENT {DATABRICKS.literal(f'rows of {t} numbered within their key; not published')}\n"
                  f"AS SELECT *, {rank} AS _krusgraph_rank\nFROM {src}")
        constraint_lines = ",\n".join(f"  {_one_line(w)}\n  {c}" for w, c in expectations)
        stage2 = (f"CREATE OR REFRESH PRIVATE MATERIALIZED VIEW {checked}"
                  + (f" (\n{constraint_lines}\n)" if expectations else "")
                  + f"\nCOMMENT {DATABRICKS.literal(f'rows of {t} with their references looked up; not published')}\n"
                  + "AS SELECT r.*" + "".join(f", p{i}.{Q(chk['parent_columns'][0])} AS {Q(h)}" for i, (chk, h) in enumerate(zip(spec_t["checks"], helpers), 1))
                  + f"\nFROM {ranked} AS r" + "".join("\n" + lk for lk in lookups) + "\nWHERE r._krusgraph_rank = 1")
        drop = ", ".join(["_krusgraph_rank"] + helpers)
        stage3 = (f"CREATE OR REFRESH MATERIALIZED VIEW {_full(catalog, silver_schema, t)}\n"
                  f"COMMENT {DATABRICKS.literal(f'Krusgraph silver table of {schema}.{t}, generated from the plan; rules in the comments of the pipeline source')}\n"
                  f"AS SELECT * EXCEPT ({drop})\nFROM {checked}")
        cells.append("\n".join(_one_line(n) for n in notes) + "\n" + stage1 + ";\n\n" + stage2 + ";\n\n" + stage3 + ";")
        if key:
            quarantine.append(f"SELECT {DATABRICKS.literal(t)} AS source_table, {DATABRICKS.literal(rule)} AS rule, "
                              f"{DATABRICKS.literal('the key ' + '+'.join(key) + ' is NULL')} AS reason, "
                              f"{_struct(cols, masked)} AS row_json, current_timestamp() AS checked_at\nFROM {src}\nWHERE "
                              + " OR ".join(f"{Q(c)} IS NULL" for c in key))
            quarantine.append(f"SELECT {DATABRICKS.literal(t)} AS source_table, {DATABRICKS.literal(rule)} AS rule, "
                              f"{DATABRICKS.literal('another row with the same key ' + '+'.join(key) + ' won')} AS reason, "
                              f"{_struct(cols, masked)} AS row_json, current_timestamp() AS checked_at\nFROM {ranked}\nWHERE _krusgraph_rank > 1"
                              + "".join(f" AND {Q(c)} IS NOT NULL" for c in key))
    return cells, quarantine


def _gold_cells(s: dict, catalog: str) -> list[str]:
    cells = []
    for v in s["views"]:
        gold_schema, name = v["name"].split(".", 1)
        lines = [_one_line(f"-- {v['why']}.")]
        lines += [_one_line(f"-- join {j['from']}.{'+'.join(j['source_cols'])} -> {j['to']}.{'+'.join(j['target_cols'])}: rule {j['rule']}")
                  for j in v["joins"]]
        lines.append(f"CREATE OR REFRESH MATERIALIZED VIEW {_full(catalog, gold_schema, name)}")
        if v["constraints"]:
            lines.append("(")
            for i, c in enumerate(v["constraints"]):
                lines.append(_one_line(f"  -- {c['why']}"))
                lines.append(f"  CONSTRAINT {c['name']} EXPECT ({c['check']}) ON VIOLATION DROP ROW" + ("," if i < len(v["constraints"]) - 1 else ""))
            lines.append(")")
        lines.append("COMMENT " + DATABRICKS.literal(f"Krusgraph gold view of {v['fact']} from {s['silver_schema']}, generated from the plan; "
                                                      "rules in the expectation and WHERE comments"))
        cols = ",\n    ".join(f"{c['alias']}.{Q(c['column'])} AS {Q(c['as'])}" for c in v["columns"])
        if v.get("signed") or v.get("kept_links"):                       # GOLDSUM1
            from .gold_totals import computed_sql
            cols += "".join(f",\n    {e} AS {Q(n)}" for e, n in computed_sql(v, Q))
        where = _gold.where_sql(v, Q, comments=True).replace("{SILVER}", f"{Q(catalog)}.{Q(s['silver_schema'])}.")
        joins = "".join(f"\n    LEFT JOIN {_full(catalog, s['silver_schema'], j['to'])} AS {j['alias']} ON "
                        + " AND ".join(f"{j['from_alias']}.{Q(a)} = {j['alias']}.{Q(b)}" for a, b in zip(j["source_cols"], j["target_cols"]))
                        for j in v["joins"])
        # n209: the join rules are the WHERE of the SELECT (an expectation sees only the view's columns, and the joined key
        # column is no longer one of them: it equals the referencing column)
        lines.append(f"AS SELECT\n    {cols}\nFROM {_full(catalog, s['silver_schema'], v['fact'])} AS f{joins}{where}")
        cells.append("\n".join(lines) + ";")
    return cells


def pipeline(plan: Plan, catalog: str, silver_schema: str = "silver", gold_schema: str = "gold", order_by: dict | None = None,
             tables: list[str] | None = None, show_personal_data: bool = False, name: str = "krusgraph") -> dict:
    """The silver and gold rules of the Fabric notebooks as a Lakeflow pipeline in SQL: two notebooks in Databricks'
    source format and the pipeline settings. Silver: per table, rows numbered within their key (the latest by the ordering
    column first), the key and every reference as expectations that drop the row, the clean rows published in
    `silver_schema`, and krusgraph_quarantine with each dropped row and its rule. Gold: one materialized view per fact
    table over the silver tables, joined over the safest many-to-one paths, the plan's keys and relationships as
    expectations. Personal columns are masked in the quarantine and left out of gold unless show_personal_data."""
    schema = plan.schema.schema
    silver_schema, gold_schema = _check_schema("silver_schema", silver_schema), _check_schema("gold_schema", gold_schema)
    info = {"schema": schema, "schemas_enabled": True, "item_name": f"{catalog}.{schema}", "item_id": f"{catalog}.{schema}"}
    s = _silver.spec(plan, info, silver_schema, order_by, tables, show_personal_data)
    g = _gold.spec(plan, info, silver_schema, gold_schema, None, show_personal_data, within=[t["table"] for t in s["tables"]])
    targets = [(silver_schema, t["table"]) for t in s["tables"]] + [(silver_schema, _silver.QUARANTINE)] + \
              [tuple(v["name"].split(".", 1)) for v in g["views"]]
    _never_a_source(plan, catalog, targets)
    cells, quarantine = _silver_cells(plan, s, catalog)
    if quarantine:
        kept = any(chk.get("keep") for t in s["tables"] for chk in t["checks"])
        cells.append("-- The rows the expectations above drop" + (" or note" if kept else "") + ", with the rule and the reason (personal columns masked unless\n"
                     "-- show_personal_data); Databricks also counts them per expectation in the pipeline's event log.\n"
                     f"CREATE OR REFRESH MATERIALIZED VIEW {_full(catalog, silver_schema, _silver.QUARANTINE)}\n"
                     f"COMMENT 'Krusgraph quarantine: the rows the silver rules dropped, with the rule'\nAS\n"
                     + "\nUNION ALL\n".join(quarantine) + ";")
    head = (f"{NOTEBOOK_HEADER}\n\n" + _one_line(f"-- Silver tables for {catalog}.{schema}, generated by Krusgraph from the plan as a {LAKEFLOW}.") + "\n"
            + _one_line("-- Never over a source table: every target is in " + f"{catalog}.{silver_schema}. Draft only; not yet run in Databricks."))
    silver_sql = head + CELL + CELL.join(cells) + "\n"
    gold_cells = _gold_cells(g, catalog)
    gold_sql = (f"{NOTEBOOK_HEADER}\n\n" + _one_line(f"-- Gold views for {catalog}.{schema}, generated by Krusgraph from the plan as a {LAKEFLOW}.") + "\n"
                + _one_line(f"-- Read from {catalog}.{silver_schema}, written to {catalog}.{gold_schema}. Draft only; not yet run in Databricks.")
                + (CELL + CELL.join(gold_cells) if gold_cells else "\n-- No fact table in the plan: nothing to build.") + "\n")
    settings = {"name": name, "catalog": catalog, "schema": silver_schema, "serverless": True,
                "libraries": [{"notebook": {"path": "silver"}}, {"notebook": {"path": "gold"}}]}
    return {"catalog": catalog, "schema": schema, "silver_schema": silver_schema, "gold_schema": gold_schema,
            "files": {"silver.sql": silver_sql, "gold.sql": gold_sql}, "settings": settings,
            "silver_tables": [f"{catalog}.{silver_schema}.{t['table']}" for t in s["tables"]],
            "quarantine": f"{catalog}.{silver_schema}.{_silver.QUARANTINE}",
            "gold_views": [f"{catalog}.{v['name']}" for v in g["views"]],
            "steps": _silver.steps(s), "not_checked": s["not_checked"], "personal_data": g["personal_data"],
            **({"true_totals": g["true_totals"]} if g.get("true_totals") else {})}


# ------------------------------------------------------------------ metric views ----------------------------------

def _yaml_str(text: str) -> str:
    # A JSON string is a valid YAML double-quoted scalar; `$$` in a name is written `$\x24`, the same text to a YAML reader,
    # so that it cannot end the dollar-quoted text the YAML stands in.
    return json.dumps(str(text), ensure_ascii=False).replace("$$", "$\\x24")


def _yaml_comment(text: str) -> str:
    return _one_line(text).replace("$$", "$ $")


_PLAIN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*\Z")


def _yaml_name(*parts: str) -> str:
    """A table or join name for the YAML: catalog.schema.table as the docs write it when every part is a plain identifier,
    else in backticks inside a quoted string."""
    if all(_PLAIN.match(p) for p in parts):
        return ".".join(parts)
    return _yaml_str(".".join(Q(p) for p in parts))


def _ref(name: str) -> str:
    return name if _PLAIN.match(name) else Q(name)


def metric_views(plan: Plan, catalog: str, metrics_schema: str = "krusgraph", show_personal_data: bool = False,
                 validation: dict | None = None) -> dict:
    """One metric view per fact table over its source table: the measures semantic_model_draft suggests (the row count,
    and sums only where summarizeBy sums) as SQL, the fact's own columns and those of the tables one many-to-one step
    away as fields (the YAML key `fields`; `dimensions` is its earlier name; personal columns left out unless
    show_personal_data), those tables as star joins. With `validation` (evidence.validate's answer) a join whose counts
    hold gets `rely: {at_most_one_match: true}`; every other join gets a comment with the reason, and without
    `validation` no join gets it."""
    from . import graphs, semantic_model
    schema = plan.schema.schema
    metrics_schema = _check_schema("metrics_schema", metrics_schema)
    if metrics_schema.lower() == schema.lower():
        raise PlanInputError(f"metrics_schema {metrics_schema!r} is the source schema; the metric views need a schema of their own")
    roles = graphs.analyze(plan)["roles"]
    role_of = {t: r["role"] for t, r in roles.items()}
    facts = sorted((t.name for t in plan.schema if role_of.get(t.name) == "fact"), key=str.lower)
    ref_cols = {(r.source, c.lower()) for r in plan.relationships for c in r.source_cols}
    flagged = {} if show_personal_data else _privacy.personal_columns(plan.schema)
    views, omitted, live = [], [], {}
    checked_keys = {k["table"]: k for k in (validation or {}).get("keys", [])}
    checked_rels = {(r["source"], tuple(c.lower() for c in r["columns"]), r["target"]): r for r in (validation or {}).get("relationships", [])}
    _never_a_source(plan, catalog, [(metrics_schema, f"{f}_metrics") for f in facts])
    for fact in facts:
        t = plan.schema[fact]
        measures = semantic_model.suggested_measures(plan, [t], role_of, ref_cols)
        rows = live[fact] = _draft.source_sql(plan, fact, lambda x: _full(catalog, schema, x), Q)       # DRAFTSUM1
        signed = rows["signed"] if rows else {}
        joins = [r for r in plan.relationships if r.source == fact and r.target in plan.keys and r.target != fact]
        seen: set[str] = set()
        join_lines, dims, relied, not_relied = [], [], [], []
        for r in sorted(joins, key=lambda x: (x.target, x.source_cols)):
            if r.target in seen:
                continue                                              # one join per table; a second role needs its own name, by hand
            seen.add(r.target)
            on = " AND ".join(f"source.{Q(a)} = {_ref(r.target)}.{Q(b)}" for a, b in zip(r.source_cols, r.target_cols))
            _v, rely, why = _counted(plan, r, checked_keys, checked_rels)
            join_lines += [f"  - name: {_yaml_name(r.target)}", f"    source: {_yaml_name(catalog, schema, r.target)}", f"    'on': {_yaml_str(on)}"]
            if rely:
                relied.append(r.target)
                join_lines += ["    rely:", "      at_most_one_match: true"]
            else:
                not_relied.append({"join": r.target, "why": why})
            join_lines += [_yaml_comment(f"    # {r.rule}: {fact}.{'+'.join(r.source_cols)} -> {r.target}.{'+'.join(r.target_cols)} ({_rule_text(r.rule)})"),
                           _yaml_comment(f"    # rely.at_most_one_match because validate_plan: {why}" if rely else
                                     f"    # no rely.at_most_one_match: {why}; Databricks does not check it when the view is queried")]
        key = {c.lower() for c in plan.keys.get(fact, ([], ""))[0]}
        for c in t.column_names:
            if (fact, c) in flagged:
                omitted.append({"view": f"{fact}_metrics", "table": fact, "column": c, **flagged[(fact, c)]})
                continue
            if c.lower() in key or (fact, c.lower()) in ref_cols or any(m["column"] == c for m in measures):
                continue
            dims.append((f"{fact} {c}", Q(c)))
        for target in sorted(seen):
            tk = {x.lower() for x in plan.keys.get(target, ([], ""))[0]}
            for c in plan.schema[target].column_names:
                if (target, c) in flagged:
                    omitted.append({"view": f"{fact}_metrics", "table": target, "column": c, **flagged[(target, c)]})
                    continue
                if c.lower() not in tk:
                    dims.append((f"{target} {c}", f"{_ref(target)}.{Q(c)}"))
        yaml = ["version: 1.1", f"comment: {_yaml_str(f'Krusgraph metric view of {schema}.{fact}, generated from the plan')}",
                *(f"# {_yaml_comment(x)}" for x in _draft.comments(rows, fact)),
                f"source: {_yaml_str(' '.join(rows['sql'].split())) if rows else _yaml_name(catalog, schema, fact)}"]
        if join_lines:
            yaml += ["joins:"] + join_lines
        if dims:
            yaml += ["fields:"] + [line for n, e in dims for line in (f"  - name: {_yaml_str(n)}", f"    expr: {_yaml_str(e)}")]
        yaml += ["measures:"]
        for m in measures:
            expr = "COUNT(1)" if m["column"] is None else f"SUM({Q(signed.get(m['column'], m['column']))})"
            yaml += [f"  - name: {_yaml_str(m['name'])}", f"    expr: {_yaml_str(expr)}", f"    comment: {_yaml_str(m['why'])}"]
        body = "\n".join(yaml)
        target = _full(catalog, metrics_schema, f"{fact}_metrics")
        views.append({"fact": fact, "name": f"{catalog}.{metrics_schema}.{fact}_metrics", "yaml": body,
                      "sql": f"CREATE OR REPLACE VIEW {target}\nWITH METRICS\nLANGUAGE YAML\nAS $$\n{body}\n$$",
                      "measures": [m["name"] for m in measures], "fields": [n for n, _ in dims], "dimensions": [n for n, _ in dims],
                      "joins": sorted(seen), "rely": relied, "no_rely": not_relied})
    script = "\n\n".join([f"CREATE SCHEMA IF NOT EXISTS {Q(catalog)}.{Q(metrics_schema)};"] + [v["sql"] + ";" for v in views]) + "\n"
    return {"catalog": catalog, "schema": schema, "metrics_schema": metrics_schema, "views": views, "sql": script,
            "validated": validation is not None, "personal_data": {"shown": bool(show_personal_data), "omitted": omitted},
            **({"true_totals": x} if (x := _draft.said(plan, live)) else {}),
            "query": ("SELECT `<field>`, MEASURE(`<measure>`) FROM <metric view> GROUP BY ALL" if views else "")}


# ------------------------------------------------------------------ the bundle ------------------------------------

def bundle(name: str, catalog: str, pipeline_draft: dict, constraints_draft: dict, views_sql: str, metrics_draft: dict,
           host: str = "") -> dict[str, str]:
    """A Declarative Automation Bundle (formerly Databricks Asset Bundle) folder: databricks.yml, the pipeline and a job
    as resources, the notebooks and SQL files under src/. `databricks bundle validate` and `deploy` are run by you."""
    key = _name(name) or "krusgraph"
    host_line = f"      host: {host}" if host else "      host: https://<your-workspace>.cloud.databricks.com"
    files = {
        "databricks.yml": "\n".join([
            "# Generated by Krusgraph from the plan. Declarative Automation Bundles (formerly Databricks Asset Bundles):",
            "#   databricks bundle validate -t dev && databricks bundle deploy -t dev",
            "bundle:", f"  name: {key}", "", "include:", "  - resources/*.yml", "", "variables:",
            "  catalog:", "    description: The catalog that holds the source schema", f"    default: {catalog}",
            "  warehouse_id:", "    description: The SQL warehouse that runs the SQL files", "",
            "targets:", "  dev:", "    mode: development", "    default: true", "    workspace:", host_line,
            "  prod:", "    mode: production", "    workspace:", host_line, ""]),
        f"resources/{key}.pipeline.yml": "\n".join([
            "resources:", "  pipelines:", f"    {key}_pipeline:", f"      name: {key}_pipeline", "      catalog: ${var.catalog}",
            f"      schema: {pipeline_draft['silver_schema']}", "      serverless: true", "      libraries:",
            "        - notebook:", "            path: ../src/silver.sql", "        - notebook:", "            path: ../src/gold.sql", ""]),
        f"resources/{key}.job.yml": "\n".join([
            "# The SQL files run on the SQL warehouse; the pipeline refresh builds silver and gold. constraints.sql changes the",
            "# source tables' metadata (and SET NOT NULL, if present, their column definitions): it is a separate job, run it on purpose.",
            "resources:", "  jobs:", f"    {key}_build:", f"      name: {key}_build", "      tasks:",
            "        - task_key: views", "          sql_task:", "            warehouse_id: ${var.warehouse_id}", "            file:",
            "              path: ../src/views.sql",
            "        - task_key: refresh_pipeline", "          pipeline_task:", f"            pipeline_id: ${{resources.pipelines.{key}_pipeline.id}}",
            "        - task_key: metric_views", "          depends_on:", "            - task_key: refresh_pipeline", "          sql_task:",
            "            warehouse_id: ${var.warehouse_id}", "            file:", "              path: ../src/metric_views.sql",
            f"    {key}_constraints:", f"      name: {key}_constraints", "      tasks:", "        - task_key: constraints", "          sql_task:",
            "            warehouse_id: ${var.warehouse_id}", "            file:", "              path: ../src/constraints.sql", ""]),
        "src/silver.sql": pipeline_draft["files"]["silver.sql"],
        "src/gold.sql": pipeline_draft["files"]["gold.sql"],
        "src/constraints.sql": constraints_draft["sql"],
        "src/views.sql": views_sql,
        "src/metric_views.sql": metrics_draft["sql"],
    }
    files["README.generated.md"] = "\n".join([
        f"# {key}: generated by Krusgraph", "",
        f"A bundle for `{catalog}.{pipeline_draft['schema']}`, from the plan Krusgraph inferred (draft only; not yet deployed or run in",
        "Databricks). Check every file before you deploy it.", "",
        "| File | What it does |", "| --- | --- |",
        "| `databricks.yml` | the bundle, its variables (`catalog`, `warehouse_id`) and the `dev` / `prod` targets; set the workspace host |",
        f"| `resources/{key}.pipeline.yml` | the {LAKEFLOW} with the two notebooks, serverless |",
        f"| `resources/{key}.job.yml` | `{key}_build`: views, a pipeline refresh, metric views; `{key}_constraints`: the constraints, on its own |",
        f"| `src/silver.sql` | silver tables in `{pipeline_draft['silver_schema']}` with expectations per key and reference, and the quarantine |",
        f"| `src/gold.sql` | gold materialized views in `{pipeline_draft['gold_schema']}`, one per fact table |",
        "| `src/constraints.sql` | informational PRIMARY KEY / FOREIGN KEY constraints; RELY only where the counts held |",
        "| `src/views.sql` | wide views in a schema of their own |",
        "| `src/metric_views.sql` | one metric view per fact table |", "",
        "Rights: CREATE MATERIALIZED VIEW and USE SCHEMA on the silver and gold schemas; CREATE TABLE on the views' and metric views'",
        "schema; ownership of the source tables for the constraints; CAN USE on the SQL warehouse.", ""])
    return files
