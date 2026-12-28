"""Snowflake drafts from the plan (round PLAT1, Draft only): a pure generator that turns a plan into a Snowflake
semantic view as YAML. Nothing here calls Snowflake. The views and the dbt sources file need no module of their own:
views.py with dialects.SNOWFLAKE and dbt.py with the database as `database` write them.

What the semantic view rests on, read 22 December 2026:
- "YAML specification for semantic views" (docs.snowflake.com/en/user-guide/views-semantic/semantic-view-yaml-spec):
  name, description; tables with name, description, base_table {database, schema, table}, primary_key {columns} (0 or
  1), dimensions, time_dimensions, facts (name, description, expr, data_type) and metrics (name, description, expr, an
  aggregate such as SUM(orders.f_order_total) over a table's facts); relationships with name, left_table (the table with
  the foreign key), right_table (the table referenced) and relationship_columns {left_column, right_column}. Semantic
  views infer the relationship type from the keys and need no join_type or relationship_type, so none is written.
- "SYSTEM$CREATE_SEMANTIC_VIEW_FROM_YAML" (docs.snowflake.com/en/sql-reference/stored-procedures/
  system_create_semantic_view_from_yaml): CALL with the schema qualified by its database, the YAML (a dollar-quoted
  string), and verify_only (TRUE checks, creates nothing; default FALSE). Creating needs CREATE SEMANTIC VIEW on the
  schema and SELECT on the tables; replacing one needs OWNERSHIP.
Not confirmed: how the YAML resolves a lower-case quoted column name; run the draft's `verify_sql` before `create_sql`.

A relationship is written only where the right table has a key in the plan and the relationship points at exactly that
key, because a semantic view joins to a table's primary or unique key. Personal columns (privacy.py) are left out.

SNOWDRIFT1 (26 December 2026): a semantic view joins along every relationship it lists, and the plan's relationships
come from names (R1-R4) or from declared constraints Snowflake does not enforce (R0). With `validation`
(evidence.validate's answer, the parameter databricks_drafts.constraints takes) only a relationship whose count held goes
under `relationships:`: every row with a value found its row, and the key it points at was counted unique. The others
(counted and failed, or not counted) are listed in a comment block at the end of the YAML with the rule, the count and
the reason. Without `validation` the relationships are written as before, each marked "not counted" in a comment. The
YAML keys were read again on 26 December 2026 on the specification page above and are unchanged.
"""
from __future__ import annotations

import json
import re

from . import draft_totals as _draft, privacy as _privacy
from .infer import RULES, Plan, PlanInputError

_PLAIN_UPPER = re.compile(r"^[A-Z_][A-Z0-9_$]*$")
_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_$]{0,254}\Z")


def _y(text) -> str:
    """A YAML double-quoted scalar (JSON's string syntax is valid YAML). `$$` is written `$\\x24`, the same text to a YAML
    reader, so that a name cannot end the dollar-quoted CALL."""
    return json.dumps(str(text), ensure_ascii=False).replace("$$", "$\\x24")


def col_expr(name: str) -> str:
    """A column in a semantic view expression: as it is when Snowflake would read it unquoted (upper case), else quoted."""
    return name if _PLAIN_UPPER.match(name) else '"' + name.replace('"', '""') + '"'


def logical(name: str) -> str:
    """A logical name for the YAML (tables, dimensions, facts, metrics): lower case, letters, digits and _."""
    out = re.sub(r"[^a-z0-9_]+", "_", str(name).lower()).strip("_") or "x"
    return out if not out[0].isdigit() else "_" + out


def sf_type(data_type: str) -> str:
    t = (data_type or "").lower()
    if t.startswith(("number", "decimal", "numeric", "int", "bigint", "smallint", "tinyint")):
        return "NUMBER"
    if t.startswith(("float", "double", "real")):
        return "FLOAT"
    if t.startswith("timestamp") or t.startswith("datetime"):
        return "TIMESTAMP"
    if t == "date":
        return "DATE"
    if t == "boolean":
        return "BOOLEAN"
    return "VARCHAR"


def _rule_text(rule: str | None) -> str:
    return RULES.get(rule or "", rule or "")


NOT_COUNTED = "not counted"


def _comment(text) -> str:
    """Text for one YAML comment line inside the dollar-quoted CALL: one line, and no `$$` that would end the string."""
    return " ".join(str(text).split()).replace("$$", "$ $")


def _counted(r, validation: dict) -> tuple[bool, str, str]:
    """(held, count, reason) of one relationship in a validate run. Held only when it was counted, at least one row has
    a value, each of them found its row, nothing was added to the verdict (a target key that is not unique, a row in
    several periods) and the key it points at was counted unique in the same run."""
    from .evidence import target_key_unique
    v = next((x for x in validation.get("relationships", [])
              if x.get("source") == r.source and x.get("target") == r.target
              and [str(c).lower() for c in x.get("columns", [])] == [c.lower() for c in r.source_cols]), None)
    if v is None or not isinstance(v.get("rows_with_value"), int) or not isinstance(v.get("orphans"), int):
        return False, NOT_COUNTED, "validate_plan did not count this relationship (max_items, the time budget, or a query that failed)"
    with_value, orphans = v["rows_with_value"], v["orphans"]
    count = f"{with_value - orphans} of {with_value}"
    if with_value == 0:
        return False, count, "no row has a value in the referencing column, so there was nothing to count"
    if orphans:
        return False, count, f"{orphans} of {with_value} rows with a value find no row in {r.target}"
    key = next((k for k in validation.get("keys", []) if k.get("table") == r.target), None)
    if not target_key_unique(validation.get("keys", []), r.target, r.target_cols):
        return False, count, (f"every row finds a row, but the key of {r.target} was not counted unique"
                              + (f" ({key['verdict']})" if key and key.get("verdict") else " (not counted)"))
    verdict = str(v.get("verdict", ""))
    if not verdict.startswith("holds") or "; but" in verdict or v.get("several"):
        return False, count, verdict or "the count did not hold"
    return True, count, verdict


def semantic_view(plan: Plan, database: str, target_schema: str = "krusgraph", name: str | None = None,
                  show_personal_data: bool = False, validation: dict | None = None) -> dict:
    """The plan as one semantic view: every table with its key, its columns as dimensions (dates as time dimensions),
    the numbers summarizeBy sums in fact tables as facts with a SUM metric, a row count metric per fact table, and the
    many-to-one relationships that point at a table's key. With `validation` (evidence.validate's answer) only the
    relationships whose count held are written, and the rest are listed in a comment block at the end; without it every
    relationship is written and marked "not counted"."""
    from . import graphs, semantic_model
    schema = plan.schema.schema
    for label, value in (("target_schema", target_schema), ("database", database)):
        if not _IDENT.match(str(value or "")):
            raise PlanInputError(f"{label} {value!r}: letters, digits, _ and $ only")
    view = logical(name or f"{schema}_semantic_view")
    roles = {t: r["role"] for t, r in graphs.analyze(plan)["roles"].items()}
    ref_cols = {(r.source, c.lower()) for r in plan.relationships for c in r.source_cols}
    flagged = {} if show_personal_data else _privacy.personal_columns(plan.schema)
    lines = [f"name: {view}", f"description: {_y(f'Krusgraph semantic view of {database}.{schema}, generated from the plan (Draft only)')}",
             "tables:"]
    omitted, metrics, keyed, live = [], [], {}, {}
    for t in sorted(plan.schema, key=lambda x: x.name.lower()):
        key = plan.keys.get(t.name, ([], ""))
        measures = semantic_model.suggested_measures(plan, [t], roles, ref_cols)
        summed = {m["column"] for m in measures if m["column"]}
        rows = _draft.source_sql(plan, t.name, lambda x: f"{col_expr(database)}.{col_expr(schema)}.{col_expr(x)}", col_expr) if measures else None
        signed = rows["signed"] if rows else {}                       # DRAFTSUM1
        if measures:
            live[t.name] = rows
        lines += [f"  - name: {logical(t.name)}",
                  f"    description: {_y(f'{t.name} ({roles.get(t.name, 'table')})')}",
                  *(f"    # {_comment(x)}" for x in _draft.comments(rows, t.name)),
                  "    base_table:", *([f"      definition: {_y(' '.join(rows['sql'].split()))}"] if rows else
                                       [f"      database: {_y(database)}", f"      schema: {_y(schema)}", f"      table: {_y(t.name)}"])]
        if key[0]:
            keyed[t.name] = [c.lower() for c in key[0]]
            lines += [f"    # {key[1]}: {_rule_text(key[1])}", "    primary_key:", "      columns:"]
            lines += [f"        - {_y(c)}" for c in key[0]]
        dims, times, facts = [], [], []
        for c in t.columns:
            if (t.name, c.name) in flagged:
                omitted.append({"table": t.name, "column": c.name, **flagged[(t.name, c.name)]})
                continue
            entry = (logical(f"{t.name}_{c.name}") if logical(c.name) in ("name", "id") else logical(c.name), col_expr(c.name), sf_type(c.data_type))
            if c.name in signed:                                      # the signed column is the fact that is summed
                facts.append((logical(signed[c.name]), col_expr(signed[c.name]), entry[2]))
            (facts if c.name in summed else times if entry[2] in ("DATE", "TIMESTAMP") else dims).append(entry)
        for section, entries in (("dimensions", dims), ("time_dimensions", times), ("facts", facts)):
            if entries:
                lines.append(f"    {section}:")
                for n, e, dt in entries:
                    lines += [f"      - name: {n}", f"        expr: {_y(e)}", f"        data_type: {dt}"]
        table_metrics = []
        for m in measures:
            expr = "COUNT(1)" if m["column"] is None else f"SUM({logical(t.name)}.{logical(signed.get(m['column'], m['column']))})"
            table_metrics.append((logical(m["name"]), expr, m["why"]))
        if table_metrics:
            lines.append("    metrics:")
            for n, e, why in table_metrics:
                lines += [f"      - name: {n}", f"        expr: {_y(e)}", f"        description: {_y(why)}"]
            metrics += [n for n, _, _ in table_metrics]
    rels, skipped, held_back = [], [], []
    for r in plan.relationships:
        label = f"{r.source}.{'+'.join(r.source_cols)} -> {r.target}.{'+'.join(r.target_cols)}"
        if r.target not in keyed or [c.lower() for c in r.target_cols] != keyed[r.target] or r.source == r.target:
            skipped.append({"relationship": label,
                            "why": "the right table has no key in the plan, or the relationship does not point at that key"})
            continue
        if validation is None:
            rels.append((r, NOT_COUNTED))
            continue
        held, count, why = _counted(r, validation)
        if held:
            rels.append((r, f"counted: {why}"))
        else:
            held_back.append({"relationship": label, "rule": r.rule, "count": count, "why": why})
    if rels:
        if validation is None:
            lines += ["# NOT COUNTED: no relationship below was counted against the rows. Each comes from the plan's rules alone",
                      "# (names, or a declared constraint that Snowflake does not enforce). A semantic view joins along every",
                      "# relationship it lists; validate=true counts them first and writes only those whose count held."]
        lines.append("relationships:")
        used: set[str] = set()
        for r, state in rels:
            rn = logical(f"{r.source}_{'_'.join(r.source_cols)}_{r.target}")
            while rn in used:
                rn += "_2"
            used.add(rn)
            lines += [f"  - name: {rn}", f"    # {r.rule}: {_rule_text(r.rule)}", f"    # {_comment(state)}",
                      f"    left_table: {logical(r.source)}", f"    right_table: {logical(r.target)}", "    relationship_columns:"]
            for a, b in zip(r.source_cols, r.target_cols):
                lines += [f"      - left_column: {_y(a)}", f"        right_column: {_y(b)}"]
    if held_back:
        lines += ["# Left out of relationships (Krusgraph): the count did not hold, or there was no count. A semantic view joins",
                  "# along every relationship it lists, so these are not written. Relationship | rule | count (rows with a value",
                  "# that found their row) | reason"]
        lines += [f"#   {_comment(h['relationship'])} | {h['rule']} | {h['count']} | {_comment(h['why'])}" for h in held_back]
    not_counted = len(rels) if validation is None else sum(1 for h in held_back if h["count"] == NOT_COUNTED)
    if validation is None:
        counts = (f"{NOT_COUNTED}: {len(rels)} relationship(s) are written from the plan's rules alone and none was counted against the "
                  "rows; validate=true counts them and writes only those whose count held" if rels
                  else f"{NOT_COUNTED}: no relationship is written")
    else:
        counts = (f"{len(rels)} relationship(s) written, each counted (every row with a value found its row, and the key it points at "
                  f"is unique); {len(held_back)} left out and listed in a comment at the end of the YAML"
                  f" ({len(held_back) - not_counted} counted and failed, {not_counted} {NOT_COUNTED})")
    yaml = "\n".join(lines) + "\n"
    where = f"{database}.{target_schema}"
    call = "CALL SYSTEM$CREATE_SEMANTIC_VIEW_FROM_YAML({where}, $$\n{yaml}$$, {verify})"
    return {"name": view, "database": database, "schema": schema, "target": where, "yaml": yaml,
            "verify_sql": call.format(where=_sql_literal(where), yaml=yaml, verify="TRUE"),
            "create_sql": call.format(where=_sql_literal(where), yaml=yaml, verify="FALSE"),
            "tables": len(plan.schema), "relationships": len(rels), "relationships_left_out": skipped,
            "validated": validation is not None, "counts": counts, "relationships_not_counted": not_counted,
            "relationships_held_back": held_back, "metrics": metrics,
            **({"true_totals": x} if (x := _draft.said(plan, live)) else {}),
            "personal_data": {"shown": bool(show_personal_data), "omitted": omitted}}


def _sql_literal(text: str) -> str:
    return "'" + str(text).replace("'", "''") + "'"
