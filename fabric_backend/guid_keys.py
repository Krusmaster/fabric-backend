"""GUID keys and GUID references (round GUID2), behind the operator switch KRUSGRAPH_GUID2, off by default.

With the switch off nothing here runs and every plan is what it was before, byte for byte.

With it on, a column holds a GUID when its type is a GUID type (`uniqueidentifier`, `uuid`, `guid`) or its last name word
is `guid` or `uuid` (`customer_guid`, `CustomerGuid`, `order_uuid`). Three named steps of rule K2 then run after the
name rules have chosen their keys, and one step of rule R1 after the name rules have linked their columns:

  K2 GUID key        a GUID column named after its own table with the suffix guid or uuid (`customers.customer_guid`), or
                     named `guid` or `uuid` alone, is a key candidate on the same footing as the K2 names. A table that
                     no other name gives a key is keyed by it (rule K2).
  K2 GUID tie-break  a table whose K2 key is another column (`customers.customer_no`) and that also has a GUID key
                     candidate: the GUID column becomes the key when columns of other tables point at it by name (a GUID
                     column named after the table: `orders.customer_guid`) and none points at the K2 column by name (R1
                     or R2 shape). Otherwise the K2 column stays the key. Either way the column that is not the key is
                     the table's alternate key, reported under plan.guid_keys["alternate"].
  R1 GUID            a GUID column named after another table with the suffix guid or uuid (`orders.cust_uuid` does not
                     count, `orders.customer_uuid` does) points at that table: at its key when the key is that table's
                     GUID column (rule R1; the same name as the key is already R2's), or at its alternate GUID key, as an
                     extended relationship of kind "unique" (plan.extended, rule R1), because everything built from
                     plan.relationships joins on the target's key. Two tables answering: ambiguous, not applied. The
                     two types must both be GUID or text (a GUID often lands as text) when both are known.

suggest_relationships (graphs.candidates) also offers a column against an alternate GUID key with the switch on.

What a step did is reported on plan.guid_keys (an attribute set only with the switch on), so a person can overrule it
with the keys or confirmed arguments as any other rule. Nothing here reads rows; the row profile and validate_plan
count a GUID key as they count any K2 key.
"""
from __future__ import annotations

import os

SWITCH = "KRUSGRAPH_GUID2"
GUID_TYPES = ("uniqueidentifier", "uuid", "guid")
GUID_WORDS = ("guid", "uuid")
_TEXT = ("varchar", "nvarchar", "char", "nchar", "string", "text", "ntext", "str")

STEP_KEY = "K2 GUID key"
STEP_TIE = "K2 GUID tie-break"
STEP_ALT = "K2 GUID alternate key"
STEP_REF = "R1 GUID"


def enabled(environ=None) -> bool:
    """Off unless the operator sets KRUSGRAPH_GUID2 to 1, true, yes or on."""
    return (os.environ if environ is None else environ).get(SWITCH, "").strip().lower() in ("1", "true", "yes", "on")


def _type(data_type: str | None) -> str:
    return (data_type or "").strip().lower().split("(")[0].strip()


def is_guid(t, column: str) -> bool:
    """The column holds a GUID: a GUID type, or a name whose last word is guid or uuid."""
    from .infer import _words
    c = next((x for x in t.columns if x.name == column), None)
    if c is not None and _type(c.data_type) in GUID_TYPES:
        return True
    w = _words(column)
    return bool(w) and w[-1] in GUID_WORDS


def _types_fit(a: str | None, b: str | None) -> bool:
    """Both GUID or text (a GUID landed as text compares with one typed uniqueidentifier); a type not known is not compared."""
    a, b = _type(a), _type(b)
    if a in ("", "unknown") or b in ("", "unknown"):
        return True
    return all(x in GUID_TYPES or x in _TEXT for x in (a, b))


def _guid_names(table: str) -> set[str]:
    from .infer import _bases
    return {b + w for b in _bases(table) for w in GUID_WORDS}


def key_candidates(t) -> list[str]:
    """K2 GUID key: the GUID columns named after the table with guid or uuid, or named guid or uuid alone."""
    from .infer import _bare, _table_prefix
    bare = _bare(t, _table_prefix(t))
    names = _guid_names(t.name) | set(GUID_WORDS)
    return [c for c in t.column_names if bare[c] in names and is_guid(t, c)]


def _pointed_at(schema, table: str, column: str, guid: bool) -> list[str]:
    """Columns of other tables that point at table.column by name: for a GUID column, GUID columns named after the table
    with guid or uuid, or of the column's own name; for another column, the R1 shape (<table>_id, _no …) or R2's same name."""
    from .infer import _bare, _ref_candidates, _table_prefix
    tt = schema[table] if hasattr(schema, "__getitem__") else None
    own = _bare(tt, _table_prefix(tt))[column] if tt is not None else column.lower()
    wanted = (_guid_names(table) | {own}) if guid else (_ref_candidates(table) | ({own} if own != "id" else set()))
    out = []
    for o in schema:
        if o.name == table:
            continue
        bare = _bare(o, _table_prefix(o))
        out += [f"{o.name}.{c}" for c in o.column_names if bare[c] in wanted and (not guid or is_guid(o, c))]
    return out


def keys(schema, k: dict) -> tuple[dict, dict]:
    """The K2 GUID steps over the keys the name rules gave: (keys, report). Keys of K0, K1, a pack or a later rule are
    never touched; only a table keyed by K2, or one with no key yet."""
    out = dict(k)
    report: dict = {"switch": SWITCH, "keys": [], "alternate": {}, "links": []}
    for t in schema:
        cands = key_candidates(t)
        cols, rule = out.get(t.name, ([], ""))
        if not cands or (t.name in out and rule != "K2"):
            continue
        if t.name not in out:
            out[t.name] = ([cands[0]], "K2")
            report["keys"].append({"table": t.name, "columns": [cands[0]], "rule": "K2", "step": STEP_KEY,
                                   "why": f"{cands[0]} holds a GUID and is named after {t.name}; no other name gives the table a key"})
            continue
        if len(cols) != 1 or cols[0] in cands:
            continue
        g, x = cands[0], cols[0]
        to_g, to_x = _pointed_at(schema, t.name, g, True), _pointed_at(schema, t.name, x, False)
        if to_g and not to_x:
            out[t.name] = ([g], "K2")
            report["keys"].append({"table": t.name, "columns": [g], "rule": "K2", "step": STEP_TIE, "instead_of": [x],
                                   "why": f"{t.name} has two key candidates by name, {x} and the GUID column {g}; "
                                          f"{', '.join(to_g)} point(s) at {g} by name and no column points at {x}, so {g} is the "
                                          f"key and {x} the alternate key"})
            report["alternate"][t.name] = [x]
        else:
            report["alternate"][t.name] = [g]
            report["keys"].append({"table": t.name, "columns": [g], "rule": "K2", "step": STEP_ALT,
                                   "why": f"{g} holds a GUID and is named after {t.name}, but {x} stays the key ("
                                          + (f"{', '.join(to_x)} point(s) at it by name" if to_x else "no column points at either by name")
                                          + f"); {g} is the alternate key"})
    return out, report


def links(schema, k: dict, rels: list, ambiguous: list, report: dict) -> tuple[list, list, list]:
    """R1 GUID: (relationships, ambiguous, extended) with the GUID references the name rules left unlinked."""
    from .infer import (
        ExtendedRelationship,
        Relationship,
        _bare,
        _name_fields,
        _table_prefix,
    )
    linked = {(r.source, c.lower()) for r in rels for c in r.source_cols}
    unsure = {(a["table"], a["column"].lower()) for a in ambiguous}
    by_name: dict[str, list[tuple[str, str, bool]]] = {}     # a GUID reference name -> (table, column, is the table's key)
    for t in schema:
        cols, _ = k.get(t.name, ([], ""))
        own = cols[0] if len(cols) == 1 and is_guid(t, cols[0]) and cols[0] in key_candidates(t) else None
        alt = [c for c in report["alternate"].get(t.name, []) if is_guid(t, c)]
        for target_col, is_key in ([(own, True)] if own else []) + [(c, False) for c in alt]:
            for n in _guid_names(t.name):
                by_name.setdefault(n, []).append((t.name, target_col, is_key))
    rels, ambiguous, extended = list(rels), list(ambiguous), []
    for t in schema:
        bare = _bare(t, _table_prefix(t))
        own_key = [c.lower() for c in k.get(t.name, ([], ""))[0]]
        for c in t.column_names:
            if (t.name, c.lower()) in linked or (t.name, c.lower()) in unsure or own_key == [c.lower()] or not is_guid(t, c):
                continue
            mine = next(x.data_type for x in t.columns if x.name == c)
            hits = [(b, bc, is_key) for b, bc, is_key in by_name.get(bare[c], []) if b != t.name
                    and _types_fit(mine, next(x.data_type for x in schema[b].columns if x.name == bc))]
            if len(hits) > 1:
                ambiguous.append({"table": t.name, "column": c, "candidates": [h[0] for h in hits], "rule": "R1"})
                report["links"].append({"source": t.name, "column": c, "step": STEP_REF, "applied": False,
                                        "why": f"{c} answers to {len(hits)} tables: ambiguous, not applied"})
                continue
            if not hits:
                continue
            b, bc, is_key = hits[0]
            note = f"{c} holds a GUID and is named after {b}, whose " + ("key" if is_key else "alternate key") + f" {bc} holds one (GUID2)"
            if is_key:
                rels.append(Relationship(t.name, [c], b, [bc], "R1", note=note))
            else:
                extended.append(ExtendedRelationship(t.name, [c], b, [bc], "R1", note=note, kind="unique"))
            report["links"].append({"source": t.name, "column": c, "target": b, "target_cols": [bc], "step": STEP_REF, "applied": True,
                                    "as": "relationship" if is_key else "extended (unique, the target's alternate key)", "why": note})
    _name_fields(rels, {t.name: _table_prefix(t) for t in schema})
    return rels, ambiguous, extended


def alternate_pairs(plan) -> list[tuple[str, str]]:
    """(table, column) of every single-column alternate GUID key of the plan, for suggest_relationships."""
    rep = getattr(plan, "guid_keys", None) or {}
    return [(t, cols[0]) for t, cols in sorted((rep.get("alternate") or {}).items()) if len(cols) == 1]


def summary_line(plan) -> str:
    rep = plan.guid_keys
    steps = [x["step"] for x in rep["keys"]]
    return (f"GUID keys (switch {SWITCH}): {steps.count(STEP_KEY)} key(s) from a GUID column, {steps.count(STEP_TIE)} tie-break(s) "
            f"to a GUID key, {len(rep['alternate'])} alternate key(s), {sum(1 for x in rep['links'] if x['applied'])} GUID "
            "reference(s) linked — see plan.guid_keys")
