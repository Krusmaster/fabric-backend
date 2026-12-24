"""Round FK1: keys for the data agent, as a T-SQL draft that creates nothing.

From the plan and validate_plan's counts (evidence.validate), the draft writes one
`ALTER TABLE ... ADD CONSTRAINT ... PRIMARY KEY NONCLUSTERED (...) NOT ENFORCED` per key that was counted unique, and one
`ALTER TABLE ... ADD CONSTRAINT ... FOREIGN KEY (...) REFERENCES ... (...) NOT ENFORCED` per relationship that was
counted without orphans and points at such a key. Everything else is under `left_out` with the reason. Krusgraph never
runs these statements: the user reads them and runs them in the warehouse or the SQL analytics endpoint themselves.

Shown in create_data_agent's answer with validate=true, behind the operator switch KRUSGRAPH_FK1 (off by default; off,
every answer is as before). docs/CONSTRAINTS.md.

What Learn says (read 24 December 2026):
- learn.microsoft.com/fabric/data-warehouse/table-constraints ("Primary keys, foreign keys, and unique keys", updated
  9 September 2026), "Applies to: SQL analytics endpoint and Warehouse": PRIMARY KEY only with NONCLUSTERED and NOT
  ENFORCED, FOREIGN KEY only with NOT ENFORCED, UNIQUE only with NONCLUSTERED and NOT ENFORCED; added with ALTER TABLE,
  not inline in CREATE TABLE; limitations with Git integration.
- learn.microsoft.com/fabric/data-warehouse/tsql-surface-area (updated 14 October 2026) lists ADD PRIMARY KEY, UNIQUE
  and FOREIGN KEY ... NOT ENFORCED under "ALTER TABLE operations in Warehouse", and says creating and altering tables is
  "only supported in Warehouse ..., not in the SQL analytics endpoint of the Lakehouse".
- learn.microsoft.com/sql/t-sql/statements/alter-table-transact-sql?view=fabric (updated 2 November 2026) applies to
  Warehouse and SQL database in Fabric and does not name the SQL analytics endpoint.
- learn.microsoft.com/fabric/data-engineering/lakehouse-sql-analytics-endpoint (updated 19 November 2026), Limitations:
  "If you add a foreign key constraint between tables in the SQL analytics endpoint, you won't be able to make any
  further schema changes (for example, adding the new columns)."
The sources disagree on the SQL analytics endpoint: the constraints page and the endpoint page say keys can be added
there, the surface-area page and the ALTER TABLE reference name only the Warehouse. The draft says so for a lakehouse or
a mirrored database, with the endpoint page's warning about foreign keys.

Pure string building; nothing here runs a query.
"""
from __future__ import annotations

import hashlib
import os
import re

from .codegen import sql_comment
from .dialects import TSQL

SWITCH = "KRUSGRAPH_FK1"
_ON = {"1", "true", "yes", "on"}
MAX_NAME = 128                     # sysname: T-SQL identifiers are at most 128 characters
_READABLE = 100                    # the readable part of a constraint name; a hash of 8 follows

DOC_CONSTRAINTS = "https://learn.microsoft.com/fabric/data-warehouse/table-constraints"
DOC_SURFACE = "https://learn.microsoft.com/fabric/data-warehouse/tsql-surface-area"
DOC_ALTER = "https://learn.microsoft.com/sql/t-sql/statements/alter-table-transact-sql?view=fabric"
DOC_ENDPOINT = "https://learn.microsoft.com/fabric/data-engineering/lakehouse-sql-analytics-endpoint"
SOURCES = [DOC_CONSTRAINTS, DOC_SURFACE, DOC_ALTER, DOC_ENDPOINT]

RUNS = ("A draft: Krusgraph runs none of these statements, and nothing in Fabric changes. Read them and run them "
        "yourself in the warehouse or the SQL analytics endpoint. NOT ENFORCED means Fabric does not check the rows: the "
        "counts below are why each key and link is in the draft, and new rows can change them.")
WHY = ("Fabric data agents are to follow declared foreign keys between SQL tables (Microsoft's roadmap: Relationship "
       "Context for SQL Sources, a preview). Declaring the keys the counts support gives the agent the same joins "
       "Krusgraph checked.")
ENDPOINT_WARNING = ("Learn disagrees on the SQL analytics endpoint: the constraints page applies to it and the endpoint "
                    "page names foreign keys there, but the T-SQL surface-area page and the ALTER TABLE reference name "
                    "only the Warehouse. The endpoint page also says that after a foreign key is added in the SQL "
                    "analytics endpoint, no further schema changes reach that table (new Delta columns, for example). "
                    "Try one statement first; if the endpoint refuses it, the same keys can be declared in a warehouse "
                    "over the same tables.")
WAREHOUSE_NOTE = ("Learn (table constraints, ALTER TABLE for Fabric): keys are added with ALTER TABLE, PRIMARY KEY only "
                  "NONCLUSTERED and NOT ENFORCED, FOREIGN KEY only NOT ENFORCED. Adding constraints has limitations "
                  "with Git integration.")
SQL_DATABASE_NOTE = ("No statements for a SQL database: NOT ENFORCED is the syntax of Fabric Warehouse and the SQL "
                     "analytics endpoint. A SQL database declares enforced keys in its own schema, and Krusgraph does not "
                     "draft those.")
ENDPOINT_KINDS = {"Lakehouse", "MirroredDatabase", "MirroredAzureDatabricksCatalog"}


def on(environ=None) -> bool:
    return (os.environ if environ is None else environ).get(SWITCH, "").strip().lower() in _ON


def _lit(text: str) -> str:
    """An N'...' literal: single quotes doubled."""
    return "N'" + str(text).replace("'", "''") + "'"


def constraint_name(prefix: str, *parts: str) -> str:
    """A deterministic name within 128 characters: the prefix and the parts with every character outside letters, digits
    and underscores made an underscore, cut to 100 characters, then an underscore and 8 characters of a hash of the
    exact parts, so two keys whose readable names agree still get different names."""
    readable = "_".join([prefix] + [re.sub(r"[^A-Za-z0-9_]", "_", str(p)) for p in parts])[:_READABLE]
    digest = hashlib.sha1("\x1f".join([prefix, *map(str, parts)]).encode("utf-8")).hexdigest()[:8]
    name = f"{readable}_{digest}"
    assert len(name) <= MAX_NAME
    return name


def _table(schema: str, table: str) -> str:
    return TSQL.table(schema, table)


def _cols(cols) -> str:
    return ", ".join(TSQL.quote(c) for c in cols)


def _guarded(catalog: str, name: str, table_sql: str, alter: str) -> str:
    """IF NOT EXISTS against the catalog view, then the ALTER TABLE through EXEC, so a second run changes nothing."""
    return (f"IF NOT EXISTS (SELECT 1 FROM {catalog} WHERE name = {_lit(name)} "
            f"AND parent_object_id = OBJECT_ID({_lit(table_sql)}))\n"
            f"    EXEC({_lit(alter)});")


def _key_ok(k: dict) -> bool:
    n, nulls, distinct = int(k.get("rows") or 0), int(k.get("nulls") or 0), int(k.get("distinct") or 0)
    return n > 0 and nulls == 0 and distinct == n and str(k.get("verdict", "")).startswith("unique")


def _rel_ok(r: dict) -> str | None:
    """None when the counts support a foreign key, else the reason it is left out."""
    if r.get("kind"):
        return f"a {r['kind']} link (rule {r.get('rule')}) is not a plain foreign key: {r.get('verdict')}"
    with_value, orphans = int(r.get("rows_with_value") or 0), int(r.get("orphans") or 0)
    verdict = str(r.get("verdict", ""))
    if with_value == 0:
        return f"no rows with a value were counted: {verdict}"
    if orphans:
        why = f"{orphans} of {with_value} rows point at nothing"
        if r.get("recount_match"):
            why += " (they match only after trimming or stripping zeros, which a foreign key does not do)"
        return why
    if not verdict.startswith("holds") or "; but" in verdict:
        return verdict or "the count does not show the link holds"
    return None


def draft(plan, validation: dict | None, item_kind: str = "", counted_at: str = "") -> dict:
    """The constraints draft for create_data_agent's answer. `validation` is evidence.validate's answer for this plan;
    `counted_at` the time of that call (UTC, ISO 8601). Primary keys come before foreign keys."""
    schema = plan.schema.schema
    out: dict = {"runs": RUNS, "why": WHY, "counted_at": counted_at or None, "statements": [], "left_out": [],
                 "sources": SOURCES}
    if item_kind == "SQLDatabase":
        out["note"] = SQL_DATABASE_NOTE
        out["script"] = ""
        return out
    out["note"] = ENDPOINT_WARNING if item_kind in ENDPOINT_KINDS else WAREHOUSE_NOTE
    if not validation:
        out["note"] = "Nothing was counted, so no key is drafted: call create_data_agent with validate=true. " + out["note"]
        out["script"] = ""
        return out
    when = f", counted {counted_at}" if counted_at else ""
    counted_keys = {k["table"]: k for k in validation.get("keys") or []}
    pks: dict[str, list[str]] = {}
    for table, (cols, rule) in plan.keys.items():
        k = counted_keys.get(table)
        kid = f"key:{table}"
        if k is None:
            out["left_out"].append({"id": kid, "rule": rule, "reason": "not counted (validate_plan's max_items or time ran out, or the query failed)"})
            continue
        if list(k.get("columns") or cols) != list(cols):
            out["left_out"].append({"id": kid, "rule": rule, "reason": "the counted columns are not the plan's key"})
            continue
        if not _key_ok(k):
            out["left_out"].append({"id": kid, "rule": rule, "reason": k.get("verdict") or "not unique when counted"})
            continue
        name = constraint_name("PK", table)
        t = _table(schema, table)
        alter = f"ALTER TABLE {t} ADD CONSTRAINT {TSQL.quote(name)} PRIMARY KEY NONCLUSTERED ({_cols(cols)}) NOT ENFORCED"
        counts = {"rows": k.get("rows"), "nulls": k.get("nulls"), "distinct": k.get("distinct")}
        comment = sql_comment(f"{rule} {table}({', '.join(cols)}): {k.get('verdict')} ({counts['rows']} rows, "
                              f"{counts['nulls']} NULLs, {counts['distinct']} distinct{when})")
        pks[table] = list(cols)
        out["statements"].append({"kind": "primary_key", "name": name, "table": table, "columns": list(cols), "rule": rule,
                                  "counts": counts, "sql": comment + "\n" + _guarded("sys.key_constraints", name, t, alter)})
    counted_rels = {}
    for r in validation.get("relationships") or []:
        counted_rels.setdefault((r["source"], tuple(r.get("columns") or []), r["target"]), []).append(r)
    seen = set()
    for r in list(plan.relationships) + list(getattr(plan, "extended", [])):
        ident = (r.source, tuple(r.source_cols), r.target)
        rid = f"rel:{r.source}.{'+'.join(r.source_cols)}>{r.target}"
        if ident in seen:
            continue
        seen.add(ident)
        entries = counted_rels.get(ident) or []
        if not entries:
            out["left_out"].append({"id": rid, "rule": r.rule, "reason": "not counted (validate_plan's max_items or time ran out, or the query failed)"})
            continue
        e = entries[0]
        why = next((w for w in (_rel_ok(x) for x in entries) if w), None)
        if why:
            out["left_out"].append({"id": rid, "rule": r.rule, "reason": why})
            continue
        target_key = pks.get(r.target)
        tcols = list(e.get("target_columns") or r.target_cols)
        if target_key is None:
            out["left_out"].append({"id": rid, "rule": r.rule, "reason": f"the key of {r.target} is not in the draft, and a foreign key needs it"})
            continue
        if sorted(tcols) != sorted(target_key) or len(tcols) != len(r.source_cols):
            out["left_out"].append({"id": rid, "rule": r.rule, "reason": f"it points at {', '.join(tcols)}, which is not the key of {r.target} ({', '.join(target_key)})"})
            continue
        pairs = dict(zip(tcols, r.source_cols))
        scols = [pairs[c] for c in target_key]                       # in the order of the referenced key
        name = constraint_name("FK", r.source, *scols, r.target)
        s = _table(schema, r.source)
        alter = (f"ALTER TABLE {s} ADD CONSTRAINT {TSQL.quote(name)} FOREIGN KEY ({_cols(scols)}) "
                 f"REFERENCES {_table(schema, r.target)} ({_cols(target_key)}) NOT ENFORCED")
        counts = {"rows_with_value": e.get("rows_with_value"), "orphans": e.get("orphans")}
        comment = sql_comment(f"{r.rule} {r.source}({', '.join(scols)}) -> {r.target}({', '.join(target_key)}): "
                              f"{e.get('verdict')} ({counts['rows_with_value']} rows with a value, {counts['orphans']} orphans{when})")
        out["statements"].append({"kind": "foreign_key", "name": name, "table": r.source, "columns": scols,
                                  "references": {"table": r.target, "columns": target_key}, "rule": r.rule, "counts": counts,
                                  "sql": comment + "\n" + _guarded("sys.foreign_keys", name, s, alter)})
    head = [sql_comment("Keys for the data agent (Krusgraph draft). Krusgraph runs none of this; nothing is created until you run it."),
            sql_comment("Each statement is guarded by IF NOT EXISTS, so running the script again changes nothing."),
            sql_comment(f"Learn: {DOC_CONSTRAINTS}")]
    out["script"] = "\n".join(head) + ("\n\n" + "\n\n".join(x["sql"] for x in out["statements"]) if out["statements"] else "") + "\n"
    out["summary"] = (f"{sum(x['kind'] == 'primary_key' for x in out['statements'])} primary keys and "
                      f"{sum(x['kind'] == 'foreign_key' for x in out['statements'])} foreign keys drafted; "
                      f"{len(out['left_out'])} left out")
    return out


def now() -> str:
    """The time of a count, UTC, to the second."""
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
