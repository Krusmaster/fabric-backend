"""Round BIN1, 23 December 2026: binary columns are left out of every Direct Lake semantic model Krusgraph writes.

A live create of a Direct Lake model on gold views failed with HTTP 400: "Column '<column>' with binary data type is
not allowed in Direct Lake table '<table>'". The column was a photo carried onto a fact view, so the rule applies to
every table, fact or dimension. This is a fix, not an option: a model with such a column can never be created.

What Learn says (read on 23 December 2026):

- Direct Lake overview, https://learn.microsoft.com/en-us/fabric/fundamentals/direct-lake-overview (last updated
  25 November 2026), the comparison of Direct Lake on OneLake and on SQL endpoints, both columns "Not supported":
  "Direct Lake storage mode tables don't support complex Delta table column types. Binary and GUID semantic types are
  also unsupported. You must convert these data types into strings or other supported data types."
- Fabric's create answers the same with the HTTP 400 quoted above, so Learn and the service agree on binary. GUID is
  round GUID1's (guid_columns.py): a warehouse stores a uniqueidentifier as a binary type in Delta (Data types in
  Fabric Data Warehouse), so this note's first reading, that such a column reaches the model as a string, held for a
  lakehouse only.
- Learn says to convert the type; Krusgraph leaves the column out instead and says so, because a gold view that casts
  the bytes to text is a decision about the data that the person makes (the README says how).

What counts as binary: every type `semantic_model.data_type` maps to the TMDL dataType `binary`, which is SQL's binary,
varbinary and image and Delta/Spark's binary, however the reader spells them (varbinary(max), BINARY, binarytype).

`drop(plan)` answers (plan, None) when no column is binary: the very same plan, so every model without one is drafted
byte for byte as before. Otherwise it answers a copy without those columns, and without every key, relationship,
extended join and declared foreign key that uses one, plus what it left out and why, in plain words, for the draft's
summary and README. A measure, a sort-by, a hierarchy or a report visual is built from the model's own columns
(semantic_model.draft, report.visuals reads the model's TMDL), so none can name a column that is not there.
"""
from __future__ import annotations

REASON = "binary columns are not allowed in a Direct Lake table"
LEARN = "https://learn.microsoft.com/en-us/fabric/fundamentals/direct-lake-overview"


def is_binary(sql_type: str) -> bool:
    """True for a type the model would write as dataType binary (binary, varbinary(n), image; Spark's binary)."""
    from .semantic_model import data_type
    return data_type(sql_type or "") == "binary"


def binary_columns(plan) -> dict[str, set[str]]:
    """{table: {column lower-cased}} of the plan's binary columns; empty when there are none."""
    out: dict[str, set[str]] = {}
    for t in plan.schema:
        cols = {c.name.lower() for c in t.columns if is_binary(c.data_type)}
        if cols:
            out[t.name] = cols
    return out


def said(columns: list[dict]) -> str:
    """The line the answers show: which columns were left out and why."""
    return (f"Binary columns are not allowed in a Direct Lake table; Krusgraph left out: "
            + ", ".join(f"{c['table']}.{c['column']}" for c in columns) + ".")


def drop(plan):
    """(plan', left_out): plan' without binary columns and without what uses them; left_out = {columns, keys,
    relationships, said, source} or None, with (plan, None) when no column is binary."""
    found = binary_columns(plan)
    if not found:
        return plan, None
    return drop_found(plan, found, "binary", REASON, said)


def drop_found(plan, found: dict[str, set[str]], word: str, reason: str, say):
    """BIN1's removal for any set of columns ({table: {column lower-cased}}): `word` names the kind in the reasons
    ("binary"; GUID1 passes "GUID"), `reason` is the rule, `say(columns)` the summary line."""
    import copy
    p = copy.deepcopy(plan)

    def uses(table: str, cols) -> list[str]:
        bad = found.get(table, set())
        return [c for c in cols if c and c.lower() in bad]

    columns = [{"table": t.name, "column": c.name, "data_type": c.data_type}
               for t in plan.schema for c in t.columns if c.name.lower() in found.get(t.name, set())]
    keys, relationships = [], []
    for t in p.schema:
        bad = found.get(t.name, set())
        if not bad:
            continue
        t.columns = [c for c in t.columns if c.name.lower() not in bad]
        if uses(t.name, t.keys):
            t.keys = []
        t.foreign_keys = [fk for fk in t.foreign_keys if not uses(t.name, fk[0])]
        t.tags = {k: v for k, v in t.tags.items() if k.lower() not in bad}
    for t in p.schema:                                    # a declared foreign key onto such a column of another table
        t.foreign_keys = [fk for fk in t.foreign_keys if not uses(fk[1], fk[2])]
    for t, (cols, rule) in list(p.keys.items()):
        hit = uses(t, cols)
        if hit:
            del p.keys[t]
            keys.append({"table": t, "columns": list(cols), "rule": rule,
                         "why": f"the key {t}.{'+'.join(cols)} has a {word} column ({', '.join(hit)}): {reason}, so {t} has no key in the model"})

    def keep(rs: list) -> list:
        kept = []
        for r in rs:
            hit = [f"{r.source}.{c}" for c in uses(r.source, r.source_cols)] + [f"{r.target}.{c}" for c in uses(r.target, r.target_cols)]
            if hit:
                relationships.append({"source": r.source, "columns": list(r.source_cols), "target": r.target,
                                      "target_columns": list(r.target_cols), "rule": r.rule,
                                      "why": f"it relates on a {word} column ({', '.join(hit)}): {reason}"})
            else:
                kept.append(r)
        return kept
    p.relationships = keep(p.relationships)
    p.extended = keep(p.extended)
    for t in [k for k, v in p.checked_keys.items() if isinstance(v, dict) and uses(k, v.get("columns") or [])]:
        del p.checked_keys[t]
    out = {"columns": columns, "said": say(columns), "source": LEARN}
    if keys:
        out["keys"] = keys
    if relationships:
        out["relationships"] = relationships
    return p, out


def readme(left_out: dict) -> list[str]:
    """The README lines, under Decisions to check."""
    lines = [f"- **{left_out['said']}** Direct Lake refuses a model with one ({left_out['source']}); keep the bytes in the "
             "lakehouse, or add a text column (a file name or URL) in a gold view if a report needs to point at them."]
    lines += [f"- `{k['table']}` key `{'+'.join(k['columns'])}` is not in the model: {k['why']}." for k in left_out.get("keys", [])]
    lines += [f"- `{r['source']}.{'+'.join(r['columns'])} -> {r['target']}.{'+'.join(r['target_columns'])}` is not in the model: {r['why']}."
              for r in left_out.get("relationships", [])]
    return lines
