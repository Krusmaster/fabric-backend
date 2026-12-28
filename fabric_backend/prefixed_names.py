"""Column names written `TABLE~FIELD` (round TB3, 11 December 2026).

Some SAP extractions name a column after its table and field joined by a tilde: `VBAK~VBELN`, `MAKT~MAKTX` (the
`TABLE~FIELD` column naming some SAP extraction tools use; `fabric-backend sap-demo mirror --tilde-names` writes the
synthetic SAP tables that way). Krusgraph reads such a column as its field, and only when the part before the tilde is
the table's own SAP name:

- `TABLE~FIELD` is the table's own when TABLE equals the table's SAP name without case, after the usual handling of a
  landing prefix or suffix (`VBAK~VBELN` in `VBAK`, `vbak`, `sap_vbak`, `P01_VBAK`). Planning matches it as FIELD: the
  SAP pack's keys and links, the name rules (K2, R1-R4) and the client column.
- Any other `X~Y` (`KNA1~NAME1` in VBAK) is a foreign name: it is left as it is for matching and reported
  (`foreign_names`), never guessed.
- The source column is never renamed. Every query that reads the source names the original column, quoted.
- What Krusgraph builds gets a safe name instead (`safe_name`): FIELD, or TABLE_FIELD when FIELD would collide with
  another column of the same table; a foreign `X~Y` becomes `X_Y`. No `~` reaches a GraphQL field, a semantic model
  column (its sourceColumn stays the original), an ontology property, a view column or a notebook's output column.

Tried on the synthetic SAP tables only (tests/test_tb3_tilde_names.py); not on an SAP extraction.

    split(column)                -> (TABLE, FIELD) or None
    own_field(table, column)     -> FIELD when the column is the table's own TABLE~FIELD, else None
    field(column)                -> FIELD of any TABLE~FIELD, else the column (is it the client column?)
    safe_validation(answer, back) -> validate_plan's answer under safe_plan's names
    plain(table, column)         -> FIELD for the table's own TABLE~FIELD, else the column as it is (for matching)
    safe_names(table, columns)   -> {original: safe name} for every column of a table
    safe_name(table, column, columns) -> one column's safe name
    foreign_names(schema)        -> [{table, column, why}] for X~Y names that are not the table's own
"""
from __future__ import annotations

import re
from functools import lru_cache

from .refused_names import check

SEP = "~"


def split(column: str) -> tuple[str, str] | None:
    """(`VBAK`, `VBELN`) for `VBAK~VBELN`; None for a name without exactly one tilde between two non-empty parts."""
    if not isinstance(column, str) or column.count(SEP) != 1:
        return None
    table, field = column.split(SEP)
    return (table, field) if table.strip() and field.strip() else None


def _key(name: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", name.upper())


@lru_cache(maxsize=4096)
def _own_names(table: str) -> frozenset:
    """The names a table answers to as TABLE in TABLE~FIELD: its SAP name after the landing prefix or suffix is set aside
    (`sap_vbak`, `P01_VBAK`, `bronze.VBAK_800` -> VBAK), and its own name without schema."""
    from . import sap_pack
    own = table.split(".")[-1]
    out = {_key(own), _key(sap_pack.table_name(table))}
    found = sap_pack.pack_table(table)
    if found:
        out.add(_key(found))
    return frozenset(x for x in out if x)


def own_field(table: str, column: str) -> str | None:
    """FIELD when `column` is TABLE~FIELD and TABLE is `table`'s own SAP name; None otherwise."""
    parts = split(column)
    if parts is None:
        return None
    return parts[1] if _key(parts[0]) in _own_names(table) else None


def plain(table: str, column: str) -> str:
    """The name planning matches a column by: FIELD for the table's own TABLE~FIELD, the column itself otherwise."""
    return own_field(table, column) or column


def field(column: str) -> str:
    """FIELD of any TABLE~FIELD, the name itself otherwise: for a test that needs no table, such as "is it SAP's client"."""
    parts = split(column)
    return parts[1] if parts else column


def has_tilde(columns) -> bool:
    return any(SEP in str(c) for c in columns)


def safe_names(table: str, columns: list[str]) -> dict[str, str]:
    """{original column: the name built items use}. A column without a tilde keeps its name. The table's own
    TABLE~FIELD becomes FIELD, or TABLE_FIELD when FIELD is already a name in the table (another column, or another
    TABLE~FIELD with the same field); a foreign X~Y becomes X_Y. Every name returned is free of `~`."""
    out: dict[str, str] = {}
    if not has_tilde(columns):
        return {c: c for c in columns}
    plain_names = {c.lower() for c in columns if SEP not in c}
    fields: dict[str, int] = {}
    for c in columns:
        f = own_field(table, c)
        if f:
            fields[f.lower()] = fields.get(f.lower(), 0) + 1
    taken = set(plain_names)
    for c in columns:
        if SEP not in c:
            out[c] = c
            continue
        parts = split(c)
        f = own_field(table, c)
        if f and f.lower() not in plain_names and fields.get(f.lower()) == 1:
            name = f
        elif parts:
            name = f"{parts[0]}_{parts[1]}"
        else:
            name = c
        name = name.replace(SEP, "_")
        while name.lower() in taken:
            name += "_"
        taken.add(name.lower())
        out[c] = name
    return out


def safe_name(table: str, column: str, columns: list[str] | None = None) -> str:
    """One column's safe name; `columns` (the table's columns) decides collisions. Without it only the column itself is
    looked at: FIELD for the table's own TABLE~FIELD, X_Y for a foreign one."""
    if SEP not in str(column):
        return column
    return safe_names(table, list(columns) if columns else [column]).get(column, column.replace(SEP, "_"))


def table_safe(t) -> dict[str, str]:
    """safe_names for a schema Table."""
    return safe_names(t.name, [c.name for c in t.columns])


def in_schema(schema, table: str, column: str) -> str:
    """The safe name of `column` of `table` in a schema (or a plan's schema); the column itself when it has no tilde."""
    if SEP not in str(column):
        return column
    t = schema.tables.get(table) if hasattr(schema, "tables") else None
    return safe_name(table, column, [c.name for c in t.columns] if t is not None else None)


def foreign_names(schema) -> list[dict]:
    """The X~Y columns whose X is not the table's own SAP name: left untouched for matching, reported."""
    out = []
    for t in schema:
        for c in t.column_names:
            if split(c) and own_field(t.name, c) is None:
                out.append({"table": t.name, "column": c,
                            "why": f"{c} in {t.name}: {split(c)[0]} is not {t.name}'s own SAP name, so the column is read "
                                   f"under its full name and not matched as {split(c)[1]}"})
    return out


def own_count(schema) -> int:
    """How many columns are a table's own TABLE~FIELD."""
    return sum(1 for t in schema for c in t.column_names if own_field(t.name, c))


def safe_plan(plan, refuse: bool = True):
    """(plan', back): a copy of the plan whose columns carry their safe names everywhere (schema, keys, relationships,
    extended joins, ambiguous columns, pack amounts, checked keys), and back = {(table, safe name): original column},
    for an output that names Krusgraph's own columns and must still point at the source's (a semantic model's
    sourceColumn). (plan, {}) when no column has a tilde: the plan itself, untouched. The model and the ontology drafts
    all start here, so a plan made by hand with a control character in a name is refused here (HARDEN1); refuse=False
    for RDF/XML, whose writer escapes every name and drops the characters XML has no place for."""
    if refuse:
        check(plan)
    if not any(has_tilde(t.column_names) or has_tilde(c.name for c in t.columns) for t in plan.schema):
        return plan, {}
    import copy
    p = copy.deepcopy(plan)
    maps = {t.name: table_safe(t) for t in p.schema}

    def m(table, cols):
        mt = maps.get(table, {})
        return [mt.get(c, c) for c in cols]

    def one(table, c):
        return maps.get(table, {}).get(c, c) if c else c
    back = {(t, s): o for t, mt in maps.items() for o, s in mt.items() if s != o}
    for t in p.schema:
        mt = maps[t.name]
        for c in t.columns:
            c.name = mt.get(c.name, c.name)
        t.keys = m(t.name, t.keys)
        t.foreign_keys = [(m(t.name, a), tgt, m(tgt, b)) for a, tgt, b in t.foreign_keys]
        t.tags = {mt.get(k, k): v for k, v in t.tags.items()}
    p.keys = {t: (m(t, cols), rule) for t, (cols, rule) in p.keys.items()}
    for r in list(p.relationships) + list(p.extended):
        r.source_cols, r.target_cols = m(r.source, r.source_cols), m(r.target, r.target_cols)
    for r in p.extended:
        if r.valid_on:
            r.valid_on = {k: (one(r.source, v) if k == "source_date" else one(r.target, v) if k in ("target_from", "target_to") else v)
                          for k, v in r.valid_on.items()}
        r.where = [{**w, "column": one(r.source if w.get("side") == "source" else r.target, w.get("column"))} for w in r.where]
    p.ambiguous = [{**a, "column": one(a.get("table"), a.get("column"))} if a.get("table") else a for a in p.ambiguous]
    if p.pack and p.pack.get("amounts"):
        p.pack["amounts"] = [{**a, "column": one(a["table"], a.get("column")), "currency": one(a["table"], a.get("currency"))}
                             for a in p.pack["amounts"]]
    p.checked_keys = {t: ({**v, "columns": m(t, v.get("columns") or [])} if isinstance(v, dict) else v) for t, v in p.checked_keys.items()}
    return p, back


def safe_validation(validation, back: dict):
    """validate_plan's answer with the columns safe_plan renamed under their new names, so that what was counted on
    VBRK~WAERK is found for WAERK (LEFT1). `back` is safe_plan's second answer; without a renamed column the same object.
    An exact name is replaced, alone or as table.column, never a part of a text or a statement."""
    if not back or not validation:
        return validation
    names: dict = {}
    for (t, safe), own in back.items():
        names[f"{t}.{own}"] = f"{t}.{safe}"
        names[own] = safe if names.get(own, safe) == safe else own      # two tables' foreign X~Y with two new names: left

    def walk(x):
        if isinstance(x, dict):
            return {names.get(k, k) if isinstance(k, str) else k: walk(v) for k, v in x.items()}
        if isinstance(x, (list, tuple)):
            return type(x)(walk(v) for v in x)
        return names.get(x, x) if isinstance(x, str) else x
    return walk(validation)


def report(schema) -> dict | None:
    """For an answer, only when a column has a tilde: how many TABLE~FIELD columns were read as their field, how built
    items name them, and the foreign X~Y names left as they are (a finding each). None otherwise."""
    if not any(SEP in c for t in schema for c in t.column_names):
        return None
    own = own_count(schema)
    out = {"own_columns": own,
           "said": (f"{own} column(s) are named TABLE~FIELD after their own table (VBAK~VBELN in VBAK); keys, links and the name "
                    "rules read them as FIELD. Queries read the source column under its full name, quoted; what Krusgraph builds "
                    "names it FIELD (TABLE_FIELD where FIELD is taken). Tried on synthetic data only.")}
    foreign = foreign_names(schema)
    if foreign:
        out["foreign"] = foreign
    return out
