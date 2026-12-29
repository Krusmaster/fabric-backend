"""MLD (docs/SMOOTH/MULTI-SOURCE-WORKLOAD.md, round MLD; docs/MULTI-SOURCE.md rules X2 and X3): links between the
schemas of one plan, found by name and counted on the rows, for a plan over several schemas of one item (`sales+crm`;
after MLB2 that covers several lakehouses too, as schema shortcuts in one product lakehouse).

Round MLA made the name rules link only inside one schema, and MLC matches only the systems' customer masters. This
module proposes the ordinary foreign keys that cross two schemas (`sales.orders.customer_id` -> `crm.customers`,
`sd.VBAP.MATNR` -> `mm.MARA`), counts each on the one SQL endpoint, and leaves the decision to the person.

**X2 name and key** (a candidate; nothing is linked):
- *R1 shape*: a column of a table in schema A named `<B>_id`, `<singular B>id`, `<B>_key`, `<B>_code`, `<B>_nr`,
  `<B>_no`, `<B>_sk` or `<B>_bk` where B is a table of another schema with a single key column (`infer._ref_candidates`,
  the same names R1 reads inside a schema);
- *R2 shape*: a column named exactly as B's single key column, when that name is not just `id`;
- *SAP pack*: a key link the SAP pack documents between two tables that landed in two schemas (VBAP.MATNR -> MARA.MATNR
  when SD and MM are two schemas), on the target's pack key;
- and in every case the two columns are of the same type family (number, date or text), the column is not its table's
  own single key, has no link inside its own schema already, and was not left ambiguous inside it. A bare generic name
  (`id`, `code`, `no`, `nr`, `key`, `number`: GENERIC) is never matched by the R2 shape (round MLE: a priority `code`
  A-D is found in any code list).

**X4 weaker name, counted** (round MLE; a candidate, nothing is linked): for a column X2 names no table for, the weaker
shapes the name rules use inside one schema, read across schemas (`infer.infer_relationships` and
`infer._r5_candidates` run over the combined tables as if they were one schema, keeping only links that cross two):
- *R4 shape*: the R1/R2 shapes through the synonym table (`kund_nr` -> `crm.customers`), a role before the table's name
  (`ticket_status_id` -> `ops.status`), or an abbreviation of four letters or more (`prod_id` -> `catalog.products`);
- *R5 shape* (the names only; R5 itself counts inside a schema): a code column `<stem>_code` / `_no` / `_key` where
  the table of that stem is keyed by `code` / `no` / `key`, or a role name (`ship_to_id`, `created_by`) whose role word
  says what the table holds;
- *R3 shape*: every column of a composite key of a table in another schema appears in the source table, and at least
  one key column is named like an identifier (`product_id`, not `year` + `week`: a composite of generic words fits any
  calendar or bin table);
- never between two tables a knowledge pack describes (the pack has said it all), never a target with no key, at most
  MAX_TARGETS tables per column (more is said, not counted).
X4 is guarded harder than X2 because the space it searches is larger: counting (X3's statement) is mandatory, at most
MAX_WEAK X4 statements per check besides X2's, and Accept also needs MIN_DISTINCT_WEAK (10) distinct values. A code
list (a status 1-4, a priority A-D) is found whole in any small key; with ten or more values that is no longer chance
(graphs.EVIDENCE_DISTINCT is 10 for the same reason). Accepted, it is built as rule X4 (certainty 0.7, below X3).
The value overlap alone (R6's shape: every value found in some key, no name) is not used across schemas: whole numbers
match any surrogate key.

**X3 verified**: X2 plus one statement per candidate on the one connection (both schemas are in one item): the source
rows, the rows with a value, the distinct values, how many of those values and rows find the target key, and the target
rows, distinct keys and keys held by more than one row. At most MAX_COUNTED statements per Check, within what is left
of the check's max_items; the rest are named "not counted".

**What is offered** (HOLDS, MIN_DISTINCT, MIN_DISTINCT_WEAK for X4): Accept is offered only when at least 95 % of the distinct values and 95 % of
the filled rows find the target key, the target key is unique (no key on two rows: a join on it would repeat rows and
double totals), and the column holds at least two distinct values (one value found says nothing about a link; ten for
X4). One column that holds in two schemas (two `customers` tables both answer) is offered in neither: two tables answer, so the
person adds the link if they know which. Below that a candidate is a finding with its counts, never a link. Nothing is
accepted by a rule: a person accepts, and only accepted links whose offer is still "accept" are built.

Why 95 % and not 100 %: two schemas usually come from two loads (two systems, two shortcuts); a row added to one after
the other was copied leaves a few values not found though the link is true. Five percent of the rows not found show as
blank in a semantic model and are counted on the card; a key held by two rows is never accepted, since that one
doubles totals. 95 % is also the bar MLC's customer links use, so the person sees one bar. Measured on the fixtures
(tests/fixtures/cross_schema.py): every true link lands at 98.5-100 %, every planted false one at 0-33 % or on a key that
is not unique.

**What Accept builds**: the accepted link as a relationship of rule X3 in the plan the review leaves
(workload_api.apply_review): the semantic model's relationship, the ontology's relationship, the views' and gold's
joins and the GraphQL relationship, named `<schema>_<table>` as round MLA builds every table of a combined plan.
"""
from __future__ import annotations

from dataclasses import replace

from .dialects import TSQL, Dialect

PREFIX = "xlink:"
HOLDS = 0.95
MIN_DISTINCT = 2
MAX_COUNTED = 20
MIN_DISTINCT_WEAK = 10                 # MLE: X4 (a weaker name) needs ten distinct values found, not two
MAX_WEAK = 10                          # MLE: at most this many X4 statements per check, besides X2's MAX_COUNTED
MAX_TARGETS = 3                        # MLE: a column a weaker name points at more tables than this is not counted
GENERIC = {"id", "no", "nr", "key", "code", "number", "num", "nummer"}    # a bare name: never matched by the R2 shape
X2, X3, X4 = "X2", "X3", "X4"
RULE_NAMES = {X2: "name and key", X3: "verified", X4: "weaker name, counted"}
SHAPES = {"R1": "named after the table (<table>_id, singular forms, suffixes)", "R2": "the same name as the table's key",
          "pack": "a key link the SAP pack documents",
          "R3": "every column of the table's composite key",
          "R4": "a weaker name: the synonym table, a role before the table's name, or an abbreviation",
          "R5": "a code or role name (<stem>_code, ship_to_id)"}
WEAK = ("R3", "R4", "R5")              # the X4 shapes
WORDING = ("Links between schemas are found by name and counted on the rows; you decide. A link that holds for 95 % or "
           "more with a unique key can be accepted; the rest stay findings. A weaker name also needs 10 or more values.")


# ------------------------------------------------------------------------------------------------ the candidates
def _part(name: str) -> str:
    return name.split(".", 1)[0] if "." in name else ""


def _family(data_type: str) -> str:
    from .infer import _family as fam
    return fam(data_type or "")


def _types(s, table: str, cols: list[str]) -> list[str]:
    t = s.tables.get(table)
    by = {c.name.lower(): c.data_type for c in (t.columns if t else [])}
    return [str(by.get(c.lower(), "")) for c in cols]


def _ref(s, table: str, cols: list[str]) -> dict:
    return {"schema": _part(table), "system": _part(table), "table": table, "columns": list(cols), "column": "+".join(cols)}


def link_id(source: str, cols: list[str], target: str) -> str:
    return f"{PREFIX}{source}.{'+'.join(cols)}>{target}"


def _cand(s, source: str, cols: list[str], target: str, tcols: list[str], shape: str, why: str, **extra) -> dict:
    return {"id": link_id(source, cols, target), "type": "link", "rule": X2, "rule_name": RULE_NAMES[X2], "class": "key",
            "shape": shape, "shape_words": SHAPES[shape], "why": why, "from": _ref(s, source, cols), "to": _ref(s, target, tcols),
            "types": {"from": _types(s, source, cols), "to": _types(s, target, tcols)}, **extra}


def _same_family(s, c: dict) -> bool:
    a, b = c["types"]["from"], c["types"]["to"]
    return len(a) == len(b) and all(_family(x) == _family(y) for x, y in zip(a, b))


CLIENT = ("MANDT", "RCLNT", "CLIENT")                # SAP's client column: in every key, never what a link is about


def _linked(p) -> set[tuple[str, str]]:
    return {(r.source, c.lower()) for r in list(p.relationships) + list(getattr(p, "extended", []) or [])
            for c in r.source_cols if c.rpartition("~")[2].upper() not in CLIENT}


def _counter(s, table: str, c: str, own: list[str], linked: set[tuple[str, str]]) -> bool:
    """E2E1: whether a whole-number column only counts the rows under a parent: the one part of the table's own composite
    key that links nowhere, beside parts that do (a bank entry's ENTRY_NO inside its statement). Its values 1, 2, 3 ... are in
    any numbered table, so finding them in a same-named key says nothing."""
    rest = [x for x in own if x != c.lower()]
    return (c.lower() in own and bool(rest) and all((table, x) in linked for x in rest)
            and _family(next((x.data_type for x in s.tables[table].columns if x.name == c), "")) == _family("bigint"))


def name_candidates(p) -> list[dict]:
    """X2 by the R1 and R2 shapes: every unlinked column whose name points at a single-key table of another schema."""
    from . import multi_schema
    from .infer import _ROW_NUMBERS, _bare, _norm, _ref_candidates, _table_prefix
    s = p.schema
    single = {t: k[0] for t, (k, _) in p.keys.items() if len(k) == 1 and t in s.tables}
    linked = _linked(p)
    ambiguous = {(a.get("table"), str(a.get("column", "")).lower()) for a in p.ambiguous or [] if isinstance(a, dict)}
    prefixes = {t.name: _table_prefix(t) for t in s}
    bares = {t.name: _bare(t, prefixes[t.name]) for t in s}
    by_ref: dict[str, list[str]] = {}
    by_key: dict[str, list[str]] = {}
    for t, k in single.items():
        for n in _ref_candidates(t):
            by_ref.setdefault(n, []).append(t)
        by_key.setdefault(bares[t].get(k, _norm(k)), []).append(t)
    out = []
    for t in s:
        own = [c.lower() for c in p.keys.get(t.name, ([], ""))[0]]
        for c in t.column_names:
            if (len(own) == 1 and c.lower() == own[0]) or (t.name, c.lower()) in linked or (t.name, c.lower()) in ambiguous:
                continue
            n = bares[t.name][c]
            if n in GENERIC or n in _ROW_NUMBERS:              # MLE: a bare `code` or `nr` is in any code list
                continue
            found = [("R1", b) for b in by_ref.get(n, [])]
            if not found:
                found = [("R2", b) for b in by_key.get(n, [])]
            for shape, b in found:
                if b == t.name or multi_schema.same_part(s.schema, t.name, b):
                    continue
                why = (f"{c} is named after {b.split('.', 1)[1]}, whose key is {single[b]}" if shape == "R1"
                       else f"{c} has the same name as the key of {b}")
                extra = {"counter": True} if shape == "R2" and _counter(s, t.name, c, own, linked) else {}
                out.append(_cand(s, t.name, [c], b, [single[b]], shape, why, **extra))
    return out


def pack_candidates(p) -> list[dict]:
    """X2 by the SAP pack: for each two schemas A and B, the pack over A's tables and those of B whose names A does not
    hold (their own names), and the plain key links it documents from a table of one schema to a table of the other, on
    the target's key in this plan. A link the per-schema packs already made is inside one schema; a source column that
    is already linked inside its own schema is never proposed again."""
    from . import multi_schema
    from .infer import PACK_RULE, _pack
    from .schema import Schema, Table
    s = p.schema
    names = multi_schema.parts(s.schema)
    by_part: dict[str, list] = {}
    for t in s:
        by_part.setdefault(_part(t.name), []).append(t)
    inside = {(r.source, tuple(c.lower() for c in r.source_cols if c.upper() not in CLIENT))
              for r in list(p.relationships) + list(getattr(p, "extended", []) or [])}
    out, seen = [], set()
    for a in names:
        for b in names:
            if a == b or not by_part.get(a) or not by_part.get(b):
                continue
            mine = {t.name.split(".", 1)[1].lower() for t in by_part[a]}
            tables = by_part[a] + [t for t in by_part[b] if t.name.split(".", 1)[1].lower() not in mine]
            u = Schema(schema=f"{a}_{b}")
            back = {}
            for t in tables:
                bare = t.name.split(".", 1)[1]
                back[bare] = t.name
                u.tables[bare] = Table(bare, list(t.columns), list(t.keys), [], schema=u.schema, tags=dict(t.tags))
            try:
                summary, _, rels, _ = _pack(u, None)
            except Exception:                                            # noqa: BLE001 - a pack that cannot read the pair proposes nothing
                continue
            if summary is None or summary.get("pack") != "sap":
                continue
            for r in rels:
                if r.get("kind", "key") != "key" or r.get("where"):
                    continue
                src, tgt = back.get(r["source"]), back.get(r["target"])
                if not src or not tgt or _part(src) == _part(tgt):
                    continue
                if (src, tuple(c.lower() for c in r["source_cols"] if c.upper() not in CLIENT)) in inside:
                    continue                                             # linked inside its own schema already
                tk = p.keys.get(tgt, ([], ""))
                if [c.lower() for c in tk[0]] != [c.lower() for c in r["target_cols"]]:
                    continue                                             # the target's key in this plan is another one
                key = (src, tuple(c.lower() for c in r["source_cols"]), tgt)
                if key in seen:
                    continue
                seen.add(key)
                out.append(_cand(s, src, list(r["source_cols"]), tgt, list(r["target_cols"]), "pack",
                                 f"the SAP pack documents {r['source']}.{'+'.join(r['source_cols'])} -> {r['target']} "
                                 f"({r.get('module', 'sap')}); the two tables are in two schemas", pack_rule=PACK_RULE))
    return out

def _identifier(col: str) -> bool:
    """`product_id`, `KundNr`: a name with a stem and a reference suffix (id, key, code, nr, no, sk, bk)."""
    from .infer import _stem
    stem, suf = _stem(col)
    return bool(stem and suf)


def _own(s, table: str, col: str) -> bool:
    """`CUST_ACCOUNT_ID` in `HZ_CUST_ACCOUNTS`: a column named after its own table identifies that table's rows, whatever
    key the names gave; X4 never reads it as a reference to another schema's table."""
    from .infer import _bases, _canon, _stem, _strip_prefix, _table_prefix
    t = s.tables.get(table)
    stem, _ = _stem(_strip_prefix(col, _table_prefix(t)) if t is not None else col)
    if not stem:
        return False
    names = {"".join(stem), _canon(stem)}
    return any(len(n) >= 4 and b.endswith(n) for n in names for b in _bases(table))


def _weak_why(p, shape: str, src: str, cols: list[str], tgt: str, note: str = "", kind: str = "") -> str:
    from .infer import _abbreviates, _stem, _strip_prefix, _synonym_words, _table_prefix
    if shape == "R3":
        return f"{'+'.join(cols)} hold every column of the composite key of {tgt}"
    if shape == "R5":
        return (f"{cols[0]} is a code column and {tgt} is keyed by its code" if kind == "code"
                else f"{cols[0]} is a role name and {tgt} holds what the role points at")
    if note:
        return f"{cols[0]} points at {tgt} {note}"
    syn = _synonym_words(cols[0], tgt)
    if syn:
        return f"{cols[0]} points at {tgt} through the synonym table: {syn}"
    stem, _ = _stem(_strip_prefix(cols[0], _table_prefix(p.schema.tables[src])))
    if len(stem) == 1 and _abbreviates(stem[0], tgt):
        return f"{cols[0]} abbreviates the name of {tgt}"
    return f"{cols[0]} names {tgt} after a role"


def weak_candidates(p, taken: set[tuple[str, str]]) -> list[dict]:
    """X4 (round MLE): the R3, R4 and R5 name shapes across schemas, for columns X2 names no table for (`taken`). The
    name rules run over the combined tables as one schema; only links from one schema to another are kept. Nothing is
    linked: each is counted like X2 (X3's statement) and offered only with MIN_DISTINCT_WEAK values."""
    from .infer import _r5_candidates, infer_relationships
    from .schema import Schema
    s = p.schema
    one = Schema(tables=dict(s.tables), schema="__x4__")              # not "a+b": the name rules do not stop at a schema
    from .packs_together import every
    pack = {t for _, tables in every(p.pack) for t in tables}
    linked = _linked(p)
    ambiguous = {(a.get("table"), str(a.get("column", "")).lower()) for a in p.ambiguous or [] if isinstance(a, dict)}
    inside = {(r.source, tuple(c.lower() for c in r.source_cols)) for r in list(p.relationships) + list(getattr(p, "extended", []) or [])}
    keys = {t: v for t, v in p.keys.items() if t in s.tables}
    try:
        rels, amb = infer_relationships(one, keys, None, None, None, pack)
    except Exception:                                                    # noqa: BLE001 - a shape that cannot be read proposes nothing
        return []
    free = lambda t, c: ((t, c.lower()) not in linked and (t, c.lower()) not in ambiguous and (t, c.lower()) not in taken
                         and [x.lower() for x in keys.get(t, ([], ""))[0]] != [c.lower()] and not _own(s, t, c))
    found: dict[tuple[str, str], list[tuple]] = {}                     # (table, column) -> [(shape, target, tcols, note, kind)]
    out = []
    for r in rels:
        if _part(r.source) == _part(r.target):
            continue
        if r.rule == "R3":
            tk = keys.get(r.target, ([], ""))[0]
            if (r.source, tuple(c.lower() for c in r.source_cols)) in inside or not any(_identifier(c) for c in tk):
                continue                                                # a composite of generic words (year + week): never
            if r.source in pack and r.target in pack:
                continue
            out.append(_cand(s, r.source, list(r.source_cols), r.target, list(r.target_cols), "R3",
                             _weak_why(p, "R3", r.source, list(r.source_cols), r.target), rule=X4, rule_name=RULE_NAMES[X4]))
        elif r.rule == "R4" and len(r.source_cols) == 1 and free(r.source, r.source_cols[0]):
            found.setdefault((r.source, r.source_cols[0]), []).append(("R4", r.target, list(r.target_cols), r.note, ""))
    for a in amb:
        if a.get("rule") != "R4" or not free(a["table"], a["column"]):
            continue
        for b in a.get("candidates") or []:
            if _part(b) != _part(a["table"]) and len(keys.get(b, ([], ""))[0]) == 1:
                found.setdefault((a["table"], a["column"]), []).append(("R4", b, list(keys[b][0]), "", ""))
    near = linked | {(r.source, c.lower()) for r in rels for c in r.source_cols} | \
        {(a["table"], str(a["column"]).lower()) for a in amb}
    for c5 in _r5_candidates(one, keys, near, pack):
        if not free(c5["source"], c5["column"]):
            continue
        for b, k, needs_key in c5["targets"]:
            if not needs_key and _part(b) != _part(c5["source"]):
                found.setdefault((c5["source"], c5["column"]), []).append(("R5", b, [k], "", c5["kind"]))
    for (t, c), targets in found.items():
        if len({b for _, b, *_ in targets}) > MAX_TARGETS:
            first = targets[0]
            out.append({**_cand(s, t, [c], first[1], first[2], first[0], f"{c} answers to {len(targets)} tables in other schemas",
                                rule=X4, rule_name=RULE_NAMES[X4]),
                        "not_counted": f"{len(targets)} tables in other schemas answer to the name (more than {MAX_TARGETS}): "
                                       "too many to count; add the link yourself if you know which"})
            continue
        for shape, b, tcols, note, kind in targets:
            out.append(_cand(s, t, [c], b, tcols, shape, _weak_why(p, shape, t, [c], b, note, kind), rule=X4,
                             rule_name=RULE_NAMES[X4]))
    return out


def candidates(p) -> dict:
    """{candidates, not_same_type}: every X2 and X4 candidate of a plan over several schemas (names only; nothing
    counted), the pack's first, then by name, then X4's weaker names; one per source columns and target. A plan over one
    schema has none."""
    from . import multi_schema
    if not multi_schema.is_multi(p.schema.schema):
        return {"candidates": [], "not_same_type": []}
    confirmed = {(r.source, tuple(c.lower() for c in r.source_cols), r.target) for r in p.relationships}
    seen, out, other = set(), [], []
    strong = pack_candidates(p) + name_candidates(p)
    taken = {(c["from"]["table"], x.lower()) for c in strong for x in c["from"]["columns"] if len(c["from"]["columns"]) == 1}
    for c in strong + weak_candidates(p, taken):
        key = (c["from"]["table"], tuple(x.lower() for x in c["from"]["columns"]), c["to"]["table"])
        if key in seen or key in confirmed:
            continue
        seen.add(key)
        if _same_family(p.schema, c):
            out.append(c)
        else:
            other.append({**c, "not_counted": "the two columns are not of the same type ("
                          + ", ".join(c["types"]["from"]) + " and " + ", ".join(c["types"]["to"]) + "): not a link by X2"})
    order = {x.lower(): i for i, x in enumerate(multi_schema.parts(p.schema.schema))}
    rank = lambda c: (0 if c["shape"] == "pack" else 2 if c["rule"] == X4 else 1, order.get(c["from"]["schema"].lower(), 99),
                      order.get(c["to"]["schema"].lower(), 99), c["id"])
    return {"candidates": sorted(out, key=rank), "not_same_type": sorted(other, key=rank)}


# ------------------------------------------------------------------------------------------------ counting
FIELDS = ("source_rows", "source_filled", "source_values", "values_found", "rows_found", "target_rows", "target_keys",
          "target_duplicated")


def count_sql(c: dict, schema: str, d: Dialect = TSQL) -> str:
    """The one statement that counts a candidate: the inclusion of the source's values in the target key, and whether the
    target key is unique. Counts only, never a value."""
    q, n = d.quote, d.count
    src, tgt = d.table(schema, c["from"]["table"]), d.table(schema, c["to"]["table"])
    sc, tc = c["from"]["columns"], c["to"]["columns"]
    texts = c["types"]["from"]
    # empty: NULL, and for a text column (not SAP's client) a blank, SAP's initial value ('' or spaces), as validate_plan
    filled = " AND ".join(f"x.{q(a)} IS NOT NULL" + (f" AND LTRIM(RTRIM(x.{q(a)})) <> ''"
                                                      if _family(texts[i] if i < len(texts) else "") == "text" and a.upper() not in CLIENT else "")
                          for i, a in enumerate(sc))
    vs = ", ".join(f"x.{q(a)} AS v{i}" for i, a in enumerate(sc))
    vt = ", ".join(f"y.{q(b)} AS v{i}" for i, b in enumerate(tc))
    tnot = " AND ".join(f"y.{q(b)} IS NOT NULL" for b in tc)
    gt = ", ".join(f"y.{q(b)}" for b in tc)
    on_s = " AND ".join(f"s.v{i} = t.v{i}" for i in range(len(sc)))
    on_x = " AND ".join(f"t.v{i} = x.{q(a)}" for i, a in enumerate(sc))
    return (f"WITH s AS (SELECT DISTINCT {vs} FROM {src} AS x WHERE {filled}),\n"
            f"t AS (SELECT {vt}, {n}(*) AS n FROM {tgt} AS y WHERE {tnot} GROUP BY {gt})\n"
            f"SELECT (SELECT {n}(*) FROM {src}) AS source_rows, "
            f"(SELECT {n}(*) FROM {src} AS x WHERE {filled}) AS source_filled, "
            f"(SELECT {n}(*) FROM s) AS source_values, "
            f"(SELECT {n}(*) FROM s JOIN t ON {on_s}) AS values_found, "
            f"(SELECT {n}(*) FROM {src} AS x WHERE {filled} AND EXISTS (SELECT 1 FROM t WHERE {on_x})) AS rows_found, "
            f"(SELECT {n}(*) FROM {tgt}) AS target_rows, "
            f"(SELECT {n}(*) FROM t) AS target_keys, "
            f"(SELECT {n}(*) FROM t WHERE n > 1) AS target_duplicated")


def _int(v) -> int:
    try:
        return int(v or 0)
    except (TypeError, ValueError):
        return 0


def judge(k: dict, shape: str = "R1") -> dict:
    """The counts read: the shares, the offer (accept | finding) and why not, in words. A link the SAP pack documents
    needs one distinct value found (SAP's documentation is the evidence; the rows must not contradict it); a link by
    name alone needs MIN_DISTINCT; a weaker name (X4's R3, R4 and R5 shapes) needs MIN_DISTINCT_WEAK."""
    least = 1 if shape == "pack" else MIN_DISTINCT_WEAK if shape in WEAK else MIN_DISTINCT
    share_v = k["values_found"] / k["source_values"] if k["source_values"] else 0.0
    share_r = k["rows_found"] / k["source_filled"] if k["source_filled"] else 0.0
    why_not = []
    if not k["source_values"]:
        why_not.append("the column holds no value")
    elif k["source_values"] < least:
        why_not.append(f"the column holds {k['source_values']} distinct {'value' if k['source_values'] == 1 else 'values'}: too "
                       f"few to show a link" + (f" by a weaker name ({MIN_DISTINCT_WEAK} needed)" if shape in WEAK else ""))
    if k["source_values"] and share_v < HOLDS:
        why_not.append(f"{round(100 * share_v)} % of the distinct values are found (95 % needed)")
    if k["source_filled"] and share_r < HOLDS and share_v >= HOLDS:
        why_not.append(f"{round(100 * share_r)} % of the rows find the key (95 % needed)")
    if k["target_duplicated"]:
        why_not.append(f"{k['target_duplicated']} target {'key is' if k['target_duplicated'] == 1 else 'keys are'} on more "
                       "than one row: a join would repeat rows")
    offer = "finding" if why_not else "accept"
    return {**k, "share_values": round(share_v, 4), "share_rows": round(share_r, 4), "share": round(min(share_v, share_r), 4),
            "not_found_values": k["source_values"] - k["values_found"], "not_found_rows": k["source_filled"] - k["rows_found"],
            "empty_rows": k["source_rows"] - k["source_filled"], "unique": not k["target_duplicated"], "offer": offer,
            "why_not": why_not}


def _rivals(out: list[dict]) -> list[dict]:
    """One column that holds in two or more tables of other schemas is offered in none: two tables answer."""
    by: dict[tuple, list[dict]] = {}
    for c in out:
        if (c.get("counts") or {}).get("offer") == "accept":
            by.setdefault((c["from"]["table"], tuple(x.lower() for x in c["from"]["columns"])), []).append(c)
    for group in by.values():
        if len(group) < 2:
            continue
        names = [g["to"]["table"] for g in group]
        for g in group:
            g["counts"] = {**g["counts"], "offer": "finding",
                           "why_not": g["counts"]["why_not"] + [f"it holds in {len(names)} tables ({', '.join(names)}): "
                                                                "two tables answer, so none is offered; add the link yourself "
                                                                "if you know which"]}
    return out


def count(p, execute, d: Dialect = TSQL, limit: int = MAX_COUNTED, weak_limit: int = MAX_WEAK,
          budget: int | None = None) -> dict:
    """{candidates (each with counts, its rule X3 when it holds, else X2; X4 stays X4; or not_counted with the reason),
    not_same_type, queries}. At most `limit` X2 statements and `weak_limit` X4 statements, and `budget` in all when
    given. Never raises: a statement that fails leaves its candidate not counted, said."""
    found = candidates(p)
    out, queries = [], 0
    n2 = n4 = 0
    for c in found["candidates"]:
        if c.get("not_counted"):
            out.append(c)
            continue
        weak = c["rule"] == X4
        cap = weak_limit if weak else limit
        if (n4 if weak else n2) >= cap or (budget is not None and n2 + n4 >= budget):
            what = "weaker-name (X4) " if weak else ""
            out.append({**c, "not_counted": f"more than {cap if (n4 if weak else n2) >= cap else budget} {what}candidates: "
                                            "not counted in this check"})
            continue
        if weak:
            n4 += 1
        else:
            n2 += 1
        try:
            row = next(iter(execute(count_sql(c, p.schema.schema, d))))
            queries += 1
        except Exception as e:                                           # noqa: BLE001 - said on the card
            from .propose import error_text                             # SEC2: the driver's message without values
            out.append({**c, "not_counted": error_text(e, p.schema)})
            continue
        k = judge({f: _int(row.get(f)) for f in FIELDS}, c["shape"])
        if c.get("counter"):
            k = {**k, "offer": "finding", "why_not": k["why_not"] + [
                f"{c['from']['columns'][0]} only counts the rows inside its own parent (1, 2, 3 ...), and such numbers are found in "
                "any numbered table: no link is shown. Confirm it yourself if you know it is one"]}
        out.append({**c, "counts": k})
    out = _rivals(out)
    for c in out:
        if (c.get("counts") or {}).get("offer") == "accept" and c["rule"] == X2:
            c["rule"], c["rule_name"] = X3, RULE_NAMES[X3]
    return {"candidates": out, "not_same_type": found["not_same_type"], "queries": queries, "wording": WORDING}


# ------------------------------------------------------------------------------------------------ the words
def _pl(noun: str, n: int) -> str:
    return noun if n == 1 else noun + "s"


def _short(r: dict) -> str:
    return r["table"]


def line(c: dict) -> str:
    """The card's line (at most 25 words): '10 of 10 distinct sales.orders.customer_id values found in crm.customers
    (100 %), unique key. Accept is offered.'"""
    if c.get("not_counted"):
        return f"{_short(c['from'])} -> {_short(c['to'])}: not counted."
    k = c["counts"]
    head = (f"{k['values_found']} of {k['source_values']} distinct {_short(c['from'])}.{c['from']['column']} values found in "
            f"{_short(c['to'])} ({round(100 * k['share_values'])} %)")
    tail = "Accept is offered." if k["offer"] == "accept" else "A finding, not a link."
    return f"{head}, {'unique key' if k['unique'] else 'key not unique'}. {tail}"


def evidence(c: dict) -> list[str]:
    """The counted evidence under a card: what was compared, both counts, and why it is or is not offered."""
    fr, to = c["from"], c["to"]
    out = [f"{c['rule']} ({c['rule_name']}): {c['why']}. {fr['table']}.{fr['column']} = {to['table']}.{to['column']}, "
           f"{' and '.join(sorted(set(_family(t) for t in c['types']['from'])))}, compared as stored."]
    if c.get("not_counted"):
        return out + [f"Not counted: {c['not_counted']}."]
    k = c["counts"]
    out += [f"{fr['table']}: {k['source_rows']} rows, {k['source_filled']} with a value ({k['empty_rows']} empty or blank), "
            f"{k['source_values']} distinct; {k['values_found']} of the values ({round(100 * k['share_values'])} %) and "
            f"{k['rows_found']} of the rows ({round(100 * k['share_rows'])} %) find the key.",
            f"{to['table']}: {k['target_rows']} rows, {k['target_keys']} distinct keys, "
            + ("the key is unique." if k["unique"] else f"{k['target_duplicated']} {_pl('key', k['target_duplicated'])} on more than one row.")]
    if k["offer"] == "accept":
        miss = k["not_found_rows"]
        out.append("Accept builds this link (semantic model, ontology, views and gold, GraphQL); nothing is built until you accept."
                   + (f" {miss} {_pl('row', miss)} not found show as blank." if miss else ""))
    else:
        out.append("Not offered: " + "; ".join(k["why_not"]) + ". Shown so you can see it; never a link.")
    return out


def card(c: dict) -> dict:
    """What the editor shows of one candidate (counts only, never a row value), in the shape of MLC's match cards."""
    base = {"id": c["id"], "type": "link", "rule": c["rule"], "rule_name": c["rule_name"], "class": "key", "shape": c["shape"],
            "from": dict(c["from"]), "to": dict(c["to"]), "why": c["why"], "types": c["types"]}
    if c.get("not_counted"):
        return {**base, "offer": "not_counted", "not_counted": c["not_counted"], "line": line(c), "evidence": evidence(c)}
    k = c["counts"]
    return {**base, "offer": k["offer"], "counts": {x: v for x, v in k.items() if x != "why_not"}, "warnings": list(k["why_not"]),
            "line": line(c), "evidence": evidence(c)}


def summary(result: dict) -> dict:
    cs = [c for c in result["candidates"] if c.get("counts")]
    acc = sum(1 for c in cs if c["counts"]["offer"] == "accept")
    fin = len(cs) - acc
    nc = len(result["candidates"]) - len(cs)
    weak = [c for c in result["candidates"] if c.get("rule") == X4]
    return {"candidates": len(result["candidates"]), "counted": len(cs), "accept": acc, "finding": fin, "not_counted": nc,
            "weaker": {"candidates": len(weak), "accept": sum(1 for c in weak if (c.get("counts") or {}).get("offer") == "accept")},
            "not_same_type": len(result.get("not_same_type") or []), "queries": result.get("queries", 0),
            "line": (f"Between schemas: {acc} {_pl('link', acc)} to accept, {fin} {_pl('finding', fin)}"
                     + (f", {nc} not counted" if nc else "") + ".")}


# ------------------------------------------------------------------------------------------------ decisions
REVIEW_STATES = ("proposed", "accepted", "rejected")


class LinkDecisionError(ValueError):
    """An Accept the counts do not allow, or a decision on a link that is not in the review."""


def merge(fresh: list[dict], previous: list[dict] | None) -> list[dict]:
    """The review file's cross-schema links: each counted card with the person's earlier decision carried; an accepted
    link whose offer is no longer 'accept' goes back to proposed, said."""
    old = {m["id"]: m for m in previous or [] if isinstance(m, dict) and m.get("id")}
    out = []
    for c in fresh:
        item = {**c, "type": "link", "review": "proposed", "reason": ""}
        was = old.get(c["id"])
        if was and was.get("review") in ("accepted", "rejected"):
            if was["review"] == "accepted" and c.get("offer") != "accept":
                item["reason"] = "Was accepted; the rows no longer hold it (below 95 %, a key not unique, or not counted), so it is not built."
            else:
                item["review"], item["reason"] = was["review"], was.get("reason", "")
        out.append(item)
    return out


def decide(links: list[dict], decisions: list[dict]) -> list[dict]:
    """The person's taps on link items. Accept is refused for a link whose offer is not 'accept': the API enforces it."""
    by = {m["id"]: dict(m) for m in links}
    for dc in decisions:
        mid, review = dc.get("item"), dc.get("review", "accepted")
        if mid not in by:
            raise LinkDecisionError(f"{mid} is not a link between schemas of this review; run Check again")
        if review not in REVIEW_STATES:
            raise LinkDecisionError(f"decision for {mid}: review must be one of {', '.join(REVIEW_STATES)}")
        if review == "accepted" and by[mid].get("offer") != "accept":
            raise LinkDecisionError(f"{mid} cannot be accepted: it does not hold (95 % of its values found and a unique key; "
                                    f"{MIN_DISTINCT_WEAK} values for a weaker name), or it was not counted. Leave it out, or "
                                    "fix the data and check again.")
        by[mid]["review"], by[mid]["reason"] = review, str(dc.get("reason", ""))[:500]
    return [by[m["id"]] for m in links]


def accepted(links: list[dict] | None) -> list[dict]:
    return [m for m in links or [] if isinstance(m, dict) and m.get("review") == "accepted" and m.get("offer") == "accept"
            and m.get("rule") in (X3, X4)]


def relationships(p, links: list[dict] | None):
    """The plan with the accepted links added as relationships of rule X3, or X4 for a weaker name (field names as infer
    gives them); links whose
    tables or columns the plan no longer has, or that the plan already has, are left out. Returns (plan, added ids)."""
    from .infer import Relationship, _name_fields, _table_prefix
    acc = accepted(links)
    if not acc:
        return p, []
    s = p.schema
    have = {r.key for r in p.relationships}
    new, ids = [], []
    for m in acc:
        src, tgt = s.tables.get(m["from"]["table"]), s.tables.get(m["to"]["table"])
        if src is None or tgt is None:
            continue
        cols = {c.lower(): c for c in src.column_names}
        tcols = {c.lower(): c for c in tgt.column_names}
        sc = [cols.get(str(c).lower()) for c in m["from"]["columns"]]
        tc = [tcols.get(str(c).lower()) for c in m["to"]["columns"]]
        if None in sc or None in tc:
            continue
        r = Relationship(src.name, sc, tgt.name, tc, m["rule"],
                         note=f"accepted in the review: {round(100 * (m.get('counts') or {}).get('share_values', 0))} % of the "
                              f"values found, unique key ({m['id']}"
                              + (f"; {SHAPES.get(m.get('shape'), m.get('shape'))}" if m["rule"] == X4 else "") + ")")
        if r.key in have:
            continue
        have.add(r.key)
        new.append(r)
        ids.append(m["id"])
    if not new:
        return p, []
    rels = [replace(r) for r in p.relationships] + new
    _name_fields(rels, {t.name: _table_prefix(t) for t in s})
    return replace(p, relationships=rels), ids


def confirmed_entry(c: dict) -> dict:
    """The entry for plan_backend's and validate_plan's `confirmed`: how the chat accepts a link that holds."""
    return {"source": c["from"]["table"], "source_cols": list(c["from"]["columns"]), "target": c["to"]["table"],
            "target_cols": list(c["to"]["columns"])}


def answer(result: dict, counted: bool) -> dict:
    """The MCP tools' `cross_schema`: plan_backend lists the X2 and X4 candidates (names only), validate_plan the counted ones;
    an entry that holds carries the `confirmed` entry that accepts it. Counts only, never a value."""
    items = []
    for c in result["candidates"]:
        e = {"id": c["id"], "rule": c["rule"], "shape": c["shape"], "from": c["from"]["table"] + "." + c["from"]["column"],
             "to": c["to"]["table"] + "." + c["to"]["column"], "why": c["why"]}
        if counted:
            cd = card(c)
            e.update({"offer": cd["offer"], "line": cd["line"], "evidence": cd["evidence"]})
            if cd["offer"] == "accept":
                e["confirmed"] = confirmed_entry(c)
        items.append(e)
    from . import plain_states                           # WORD2: KRUSGRAPH_PLAIN_STATES, on by default
    out = {"rule": ("X2 name and key; " + plain_states.text("X3 verified on the rows", plain_states.X3) + "; X4 a weaker name (the R3, R4 and R5 shapes), counted, "
                    f"{MIN_DISTINCT_WEAK} or more values (docs/MULTI-SOURCE.md)"), "wording": WORDING, "candidates": items}
    if result.get("not_same_type"):
        out["not_same_type"] = [{"from": c["from"]["table"] + "." + c["from"]["column"], "to": c["to"]["table"] + "."
                                 + c["to"]["column"], "why": c["not_counted"]} for c in result["not_same_type"]]
    if counted:
        out["summary"] = summary(result)
        out["hint"] = ("Nothing is linked by a rule. To accept a link that holds, pass its `confirmed` entry to plan_backend "
                       "or create_backend's confirmed=[...]; a finding is never offered.")
    else:
        out["hint"] = ("Names only. validate_plan on the same schemas counts each candidate on the rows (X3) and says which "
                       "hold; nothing is linked until you pass it in confirmed=[...].")
    return out
