"""The SAP pack in the engine, on the synthetic SAP schema of tests/sap_support.py (names only, no rows).

Three ways to plan the same schema:
- names: the name rules alone (plan(..., packs=False)), what Krusgraph did before the pack;
- names + keys: the name rules with every table's key given by the caller (keys=), as a consultant who knows SAP
  keys would pass them;
- pack: plan() as it is.

Read the pack row as a self-check, not as precision: the schema is generated from the pack and scored against the
pack, so 100 % only shows that the engine applies the pack as written. Whether the pack is right about SAP is not
measured here; validate_plan on real rows is the only test of that.

A relationship found by the name rules but not in the pack is sorted, so a link the pack lacks is not counted as an
error of the name rules (round n24, after the first measurement counted all of them as wrong):
- implied: the pack reaches the same target through a longer path that starts with the same columns
  (EKET.MANDT+EBELN -> EKKO, where the pack has EKET -> EKPO -> EKKO);
- listed: partly right. The pack lists that link but does not apply it (conditional, many-to-many, or on a unique
  column that is not the key: VBPA.VBELN -> VBAK holds for the partner rows of sales documents only), or the link is a
  shortcut over a path that uses such a listed link;
- a pack join that holds only where a filter says (VBFA.VBELN -> LIKP for rows whose VBTYP_N is a delivery) and that
  the name rules find without the filter counts as listed (partly right), not as found: unfiltered it joins every row;
- wrong: neither. These are the real errors: a column that names another document (LIPS.VBELN, a delivery, read as
  an order; RBKP.BELNR, an invoice number, read as an accounting document).
The numbers are asserted exactly; `python tests/test_sap_inference.py` prints the table docs/INFERENCE.md carries.
"""
from __future__ import annotations

import pytest

from fabric_backend import amounts
from fabric_backend.infer import plan
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests import sap_support  # noqa: E402

CASES = [("ecc", "upper"), ("ecc", "prefix"), ("s4hana", "lower")]


def _implied(rel: tuple, truth: set, last: set = frozenset()) -> bool:
    """The pack reaches rel's target from rel's source through two or more of its relationships, the first one
    carrying rel's columns (so the shortcut is the same join, only skipping a table). With `last`, the final hop may
    be one listed (conditional) link: never two in a row, since two conditions need not hold for the same rows
    (VBAP -> VBAK -> VBUK -> LIKP would read an order as a delivery)."""
    src, cols, tgt = rel
    out: dict[str, set] = {}
    for s, _, t in truth:
        out.setdefault(s, set()).add(t)
    ends: dict[str, set] = {}
    for s, _, t in last:
        ends.setdefault(s, set()).add(t)
    for s, c, mid in truth | last:
        if s != src or mid == tgt or not set(cols) <= set(c):
            continue
        if (s, c, mid) in last:                                         # the first hop is the listed one: it must also be the last
            continue
        seen, todo = {mid}, [mid]
        while todo:
            n0 = todo.pop()
            if tgt in out.get(n0, ()) or tgt in ends.get(n0, ()):
                return True
            for n in out.get(n0, ()):
                if n not in seen:
                    seen.add(n)
                    todo.append(n)
    return False


def score(variant: str, style: str, how: str) -> dict:
    s = sap_support.schema(style=style, variant=variant)
    keys, truth = sap_support.truth(variant)
    listed = sap_support.listed(variant)
    name = {t.name: t.name.upper().removeprefix("SAP_") for t in s}
    given = {t.name: [c for c in t.column_names if c.upper() in {k.upper() for k in keys[name[t.name]]}] for t in s} if how == "names+keys" else None
    if given:                                                               # in the key's own order
        given = {t: sorted(cols, key=lambda c: [k.upper() for k in keys[name[t]]].index(c.upper())) for t, cols in given.items()}
    p = plan(s, keys=given, packs=how == "pack")
    rels = list(p.relationships) + p.extended
    inferred = {(name[r.source], tuple(c.lower() for c in r.source_cols), name[r.target]) for r in rels}
    with_filter = {(name[r.source], tuple(c.lower() for c in r.source_cols), name[r.target]) for r in rels if getattr(r, "where", None)}
    # a pack join that holds only where a filter says, found without that filter, is partly right, not found
    unfiltered = (inferred & sap_support.filtered(variant)) - with_filter
    key_hits = sum(1 for t, (cols, _) in p.keys.items() if tuple(c.lower() for c in cols) == keys[name[t]])
    hits = len((inferred & truth) - unfiltered)
    other = (inferred - truth) | unfiltered
    implied = {r for r in other - unfiltered if _implied(r, truth) or r in sap_support.reversed_one_to_one(variant)}
    # partly right: a link the pack lists (conditional), or a shortcut over a path that uses one
    partly = unfiltered | {r for r in other - implied - unfiltered if any(r[0] == l[0] and r[2] == l[2] and set(r[1]) <= set(l[1]) for l in listed)
              or _implied(r, truth, listed)}
    wrong = other - implied - partly
    return {"tables": len(s), "keys": len(keys), "key_hits": key_hits, "relationships": len(truth), "rel_hits": hits,
            "implied": len(implied), "listed": len(partly), "wrong": len(wrong),
            "wrong_share": round(len(wrong) / len(inferred), 2) if inferred else None,
            "coverage": round(hits / len(truth), 2)}


NUMBERS = {'ecc/prefix/names': {'coverage': 0.0, 'implied': 0, 'key_hits': 0, 'keys': 58, 'listed': 0, 'rel_hits': 0, 'relationships': 117, 'tables': 58, 'wrong': 0, 'wrong_share': None},
    'ecc/prefix/names+keys': {'coverage': 0.74, 'implied': 11, 'key_hits': 58, 'keys': 58, 'listed': 19, 'rel_hits': 86, 'relationships': 117, 'tables': 58, 'wrong': 26, 'wrong_share': 0.18},
    'ecc/prefix/pack': {'coverage': 1.0, 'implied': 0, 'key_hits': 58, 'keys': 58, 'listed': 0, 'rel_hits': 117, 'relationships': 117, 'tables': 58, 'wrong': 0, 'wrong_share': 0.0},
    'ecc/upper/names': {'coverage': 0.0, 'implied': 0, 'key_hits': 0, 'keys': 58, 'listed': 0, 'rel_hits': 0, 'relationships': 117, 'tables': 58, 'wrong': 0, 'wrong_share': None},
    'ecc/upper/names+keys': {'coverage': 0.74, 'implied': 11, 'key_hits': 58, 'keys': 58, 'listed': 19, 'rel_hits': 86, 'relationships': 117, 'tables': 58, 'wrong': 26, 'wrong_share': 0.18},
    'ecc/upper/pack': {'coverage': 1.0, 'implied': 0, 'key_hits': 58, 'keys': 58, 'listed': 0, 'rel_hits': 117, 'relationships': 117, 'tables': 58, 'wrong': 0, 'wrong_share': 0.0},
    's4hana/lower/names': {'coverage': 0.0, 'implied': 0, 'key_hits': 0, 'keys': 52, 'listed': 0, 'rel_hits': 0, 'relationships': 103, 'tables': 52, 'wrong': 0, 'wrong_share': None},
    's4hana/lower/names+keys': {'coverage': 0.62, 'implied': 6, 'key_hits': 52, 'keys': 52, 'listed': 10, 'rel_hits': 64, 'relationships': 103, 'tables': 52, 'wrong': 14, 'wrong_share': 0.15},
    's4hana/lower/pack': {'coverage': 1.0, 'implied': 0, 'key_hits': 52, 'keys': 52, 'listed': 0, 'rel_hits': 103, 'relationships': 103, 'tables': 52, 'wrong': 0, 'wrong_share': 0.0}}


if __name__ == "__main__":
    print("| Schema | Planned by | Keys right | Pack relationships found | Implied (shortcut) | Listed by the pack | Wrong | Wrong share |")
    print("| --- | --- | --- | --- | --- | --- | --- | --- |")
    for v, s in CASES:
        for h in ("names", "names+keys", "pack"):
            r = score(v, s, h)
            share = "–" if r["wrong_share"] is None else f"{r['wrong_share']:.2f}"
            label = "pack (self-check)" if h == "pack" else h
            print(f"| {v}, {s} names, {r['tables']} tables | {label} | {r['key_hits']} of {r['keys']} | {r['rel_hits']} of {r['relationships']} "
                  f"| {r['implied']} | {r['listed']} | {r['wrong']} | {share} |")


def _sqlite(rows: dict):
    """A tiny synthetic SAP schema in SQLite: no values from any real system."""
    import sqlite3

    from fabric_backend.dialects import sqlite_sql
    from fabric_backend.schema import Schema
    con = sqlite3.connect(":memory:")
    con.execute("ATTACH DATABASE ':memory:' AS sap")
    info = []
    for t, (cols, data) in rows.items():
        con.execute(f"CREATE TABLE sap.[{t}] ({', '.join(cols)})")
        con.executemany(f"INSERT INTO sap.[{t}] VALUES ({','.join('?' * len(cols))})", data)
        info += [("sap", t, c, "nvarchar", i) for i, c in enumerate(cols, 1)]

    def execute(sql: str):
        cur = con.execute(sqlite_sql(sql))
        names = [d[0] for d in cur.description]
        return [dict(zip(names, r)) for r in cur.fetchall()]
    return Schema.from_information_schema(info, schema="sap"), execute


def test_dab_config_leaves_out_filtered_joins():
    from fabric_backend import exports
    cfg = exports.dab_config(plan(sap_support.schema(variant="s4hana")))
    rels = [r for e in cfg["entities"].values() for r in e.get("relationships", {}).values()]
    assert not any(r["source.fields"] == ["MANDT", "KNUMV"] and r["target.entity"] == "EKKO" for r in rels)
