"""E2E2 (27 December 2026): links by name that the rows contradict, and two shapes of name the rules did not read, behind the
operator switch KRUSGRAPH_LINK_CHECK (off by default: every plan stays as before).

Names propose a link; the rows say whether it can be one. validate_plan counts every link, but the drafts are written
from the plan, and a gold view keeps only the rows whose reference is found: one wrong link by name empties the view.

**1. Two more shapes (rule R4, by name).** Read only for a column no other rule has linked, reported or left ambiguous:

- a role before the target's own key name: `OrderDateKey` and `ShipDateKey` point at a table keyed `DateKey`, whatever the
  table is called. The key's name must be two words or more (`DateKey`, never a bare `Id`), and the longest such key
  wins. The target may be the table itself: `ParentCategoryId` in a table keyed `CategoryId`.
- a role that says "another row of this table": `ParentId`, and `ManagerId` or `SupervisorId` in a table of people.

Two tables that answer alike give no link. The two columns must have the same kind of type when both types are known.

**2. The rows (only with a connection and the row profile).** Each link by name over one column (R1, R2, R4) is counted
once. When the column holds two or more distinct values and not one of them is in the target, which has rows, the link
is taken out of the plan and listed under `proposed` with its count. A link with one value found stays: some orphans are
a fault in the data, none found is a fault in the link. A declared, confirmed or pack link is never taken out. What the
call's limit did not reach is left as it is, and said in plan.profile (`links_not_counted`). These counts have an
allowance of their own (LINK_STATEMENTS): over several schemas the profile's is used up on the keys. A shape of part 1 that points at a key only the rows gave (K6) is taken when
every value is found there, since a name alone never links into such a table.

`own_key` is the same count for one case and needs no switch: see infer.plan.
"""
from __future__ import annotations

import os
from contextlib import contextmanager

FLAG = "KRUSGRAPH_LINK_CHECK"
_ON = {"1", "true", "yes", "on"}
BY_NAME = ("R1", "R2", "R4")
LINK_STATEMENTS = 40                                           # counting statements of part 2 in one call, beside the profile's own
_SELF = {"parent"}                                             # any table
_LEADER = {"manager", "supervisor", "mgr", "boss", "chef", "vorgesetzter", "leiter"}
_PEOPLE = {"employee", "staff", "person", "user", "systemuser", "worker", "personnel", "coworker"}


def on(environ=None) -> bool:
    return (environ if environ is not None else os.environ).get(FLAG, "").strip().lower() in _ON


def links(schema, keys: dict, rels: list, ambiguous: list[dict], pack_tables: set[str]) -> list:
    """The links of part 1 that `rels` and `ambiguous` do not already speak of."""
    from . import multi_schema
    from .infer import Relationship, _bases, _canon_bases, _strip_prefix, _stem, _table_prefix, _words
    from .propose import type_class
    across = multi_schema.is_multi(schema.schema)
    prefixes = {t.name: _table_prefix(t) for t in schema}
    types = {t.name: {c.name: type_class(c.data_type) for c in t.columns} for t in schema}
    single = {t: k[0] for t, (k, _) in keys.items() if len(k) == 1}
    key_words = {t: _words(_strip_prefix(k, prefixes.get(t, ""))) for t, k in single.items()}
    by_words: dict = {}                                        # the key's words -> its tables: one look per suffix of a column's name
    for b, kw in key_words.items():
        if len(kw) >= 2:
            by_words.setdefault(tuple(kw), []).append(b)
    spoken = {(r.source, c.lower()) for r in rels for c in r.source_cols} | {(a["table"], a["column"].lower()) for a in ambiguous}
    out = []
    for t in schema:
        for c in t.column_names:
            if (t.name, c.lower()) in spoken or single.get(t.name, "").lower() == c.lower():
                continue
            bare = _strip_prefix(c, prefixes[t.name])
            words = _words(bare)
            fits = best = []
            for i in range(1, len(words) - 1):                 # the longest key name first
                near = [b for b in by_words.get(tuple(words[i:]), ()) if types[t.name][c] == types[b][single[b]] and types[t.name][c]
                        and not (t.name in pack_tables and b in pack_tables)
                        and not (across and not multi_schema.same_part(schema.schema, t.name, b))]
                if near:
                    fits = best = near
                    break
            why = "a role before the name of the key {k}"
            if not fits and t.name in single and t.name not in pack_tables and types[t.name][c] == types[t.name][single[t.name]] and types[t.name][c]:
                stem, suffix = _stem(bare)
                if suffix and len(stem) == 1 and (stem[0] in _SELF or stem[0] in _LEADER and (_bases(t.name) | _canon_bases(t.name)) & _PEOPLE):
                    best, why = [t.name], f"{stem[0]} names another row of the same table, keyed by {{k}}"
            if len(best) == 1:
                b = best[0]
                out.append(Relationship(t.name, [c], b, [single[b]], "R4", note=why.format(k=f"{b}.{single[b]}")
                                        + ": by name only until the rows are counted (validate_plan)"))
    return out


def _entry(r, reason: str) -> dict:
    ends = {"source": r.source, "source_cols": list(r.source_cols), "target": r.target, "target_cols": list(r.target_cols)}
    return {**ends, "rule": r.rule, "kind": "not in the rows", "reason": reason, "confirmed": dict(ends)}


@contextmanager
def _allowance(prof):
    """Part 2's own statements in this call; the call's time limit holds as before."""
    left = prof.left
    if left is not None:
        prof.left = prof.__dict__.setdefault("link_statements", LINK_STATEMENTS)
    try:
        yield
    finally:
        if left is not None:
            prof.link_statements, prof.left = prof.left, left


def _rows(schema, table: str, prof) -> int | None:
    """The table's rows as counted in this call, or counted now; None when that is not possible."""
    from .propose import _int, stats_sql
    if table in prof.key_counts:
        return prof.key_counts[table]["rows"]
    if table not in prof.stats:
        sql, _ = stats_sql(schema.schema, schema[table], prof.dialect)
        row = None if prof.stop() else prof.run(sql)
        return None if row is None else _int(row.get("n"))
    return prof.stats[table]["rows"]


def _looked_up(schema, r, prof) -> tuple[int, int, int] | None:
    """(values, distinct values, values found in the target) of a link over one column; None when it was not counted: the
    kinds of type differ, none is found in a target that is empty or uncounted, or the call's limit is reached."""
    from .propose import _int, inclusion_sql, type_class
    kinds = [next((type_class(c.data_type) for c in schema[t].columns if c.name == x), None)
             for t, x in ((r.source, r.source_cols[0]), (r.target, r.target_cols[0]))]
    if None in kinds or kinds[0] != kinds[1]:
        return None
    row = None if prof.stop() else prof.run(inclusion_sql(schema.schema, r.source, r.source_cols[0], [(r.target, r.target_cols[0])],
                                                          prof.dialect, prof.sample, kinds[0] == "string"))
    if row is None or "m0" not in row:
        prof.links_not_counted = getattr(prof, "links_not_counted", 0) + 1
        return None
    found = _int(row["m0"])
    return None if not found and not _rows(schema, r.target, prof) else (_int(row.get("with_value")), _int(row.get("distinct_values")), found)


def _none_found(schema, r, prof) -> str | None:
    """Why the rows contradict a link by name, or None when they do not (or could not be counted)."""
    from .propose import MIN_DISTINCT
    n = _looked_up(schema, r, prof)
    if n is None or n[2] or n[1] < MIN_DISTINCT:
        return None
    return (f"by name ({r.rule}), and not in the rows: none of the {n[0]} value(s) of {r.source}.{r.source_cols[0]} looked up "
            f"is in {r.target}.{r.target_cols[0]}. Confirm it if the target is only partly loaded")


def into_counted_keys(schema, keys: dict, rels: list, ambiguous: list[dict], pack_tables: set[str], k6: dict, prof) -> list:
    """Part 1 once more for the keys the rows gave (K6: a `Kalender` whose key no name says). A name alone never links into
    such a table, so each of these links is counted, and taken only when every value is there."""
    from .propose import MIN_DISTINCT
    out = []
    for r in links(schema, keys, rels, ambiguous, pack_tables):
        with _allowance(prof):
            n = _looked_up(schema, r, prof) if r.target in k6 else None
        if n and n[1] >= MIN_DISTINCT and n[2] == n[0]:
            r.note = (r.note.split(": by name only")[0] + f", and counted in the rows: {n[2]} of {n[0]} value(s) are there"
                      + (" (a sample: validate_plan counts every row)" if prof.sample and n[1] >= prof.sample else ""))
            out.append(r)
    return out


def contradicted(schema, rels: list, prof) -> tuple[list, list[dict]]:
    """Part 2: (the links that stay, the entries for `proposed`)."""
    keep, out = [], []
    for r in rels:
        with _allowance(prof):
            why = _none_found(schema, r, prof) if r.rule in BY_NAME and len(r.source_cols) == 1 else None
        if why:
            out.append(_entry(r, why))
        else:
            keep.append(r)
    return keep, out


def own_key(schema, rels: list, k6: dict, prof) -> tuple[list, list[dict]]:
    """A table's own single key is no reference to another table; the name rules hold to that for the keys they know. A key
    the rows gave (K6) comes after them, so a link they had drawn from that column is looked at again here: it goes when
    the two columns are not of one kind of type, or none of its values is in the target. One that is found stays: the
    table then extends the other, row for row."""
    from .propose import type_class
    keep, out = [], []
    for r in rels:
        why = None
        if r.rule in BY_NAME and len(r.source_cols) == 1 and k6.get(r.source, ([], ""))[0] == r.source_cols:
            a, b = (next((c.data_type for c in schema[t].columns if c.name == x), "") for t, x in
                    ((r.source, r.source_cols[0]), (r.target, r.target_cols[0])))
            if type_class(a) and type_class(b) and type_class(a) != type_class(b):
                why = (f"by name ({r.rule}); {r.source_cols[0]} is {r.source}'s own key in the rows, and {a} is not compared with "
                       f"{r.target}.{r.target_cols[0]}, {b}")
            else:
                why = _none_found(schema, r, prof)
        if why:
            out.append(_entry(r, why))
        else:
            keep.append(r)
    return keep, out
