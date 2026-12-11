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
  own single key, has no link inside its own schema already, and was not left ambiguous inside it. The weaker R3/R4
  shapes (synonyms, abbreviations, a role before the name) are never used across schemas (MULTI-SOURCE.md: there is
  no shared naming convention to lean on).

**X3 verified**: X2 plus one statement per candidate on the one connection (both schemas are in one item): the source
rows, the rows with a value, the distinct values, how many of those values and rows find the target key, and the target
rows, distinct keys and keys held by more than one row. At most MAX_COUNTED statements per Check, within what is left
of the check's max_items; the rest are named "not counted".

**What is offered** (HOLDS, MIN_DISTINCT): Accept is offered only when at least 95 % of the distinct values and 95 % of
the filled rows find the target key, the target key is unique (no key on two rows: a join on it would repeat rows and
double totals), and the column holds at least two distinct values (one value found says nothing about a link). One
column that holds in two schemas (two `customers` tables both answer) is offered in neither: two tables answer, so the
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
X2, X3 = "X2", "X3"
RULE_NAMES = {X2: "name and key", X3: "verified"}
SHAPES = {"R1": "named after the table (<table>_id, singular forms, suffixes)", "R2": "the same name as the table's key",
          "pack": "a key link the SAP pack documents"}
WORDING = ("Links between schemas are found by name and counted on the rows; you decide. A link that holds for 95 % or "
           "more with a unique key can be accepted; the rest stay findings.")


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
            for c in r.source_cols if c.upper() not in CLIENT}


def name_candidates(p) -> list[dict]:
    """X2 by the R1 and R2 shapes: every unlinked column whose name points at a single-key table of another schema."""
    from . import multi_schema
    from .infer import _bare, _norm, _ref_candidates, _table_prefix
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
            if n == "id":
                continue
            found = [("R1", b) for b in by_ref.get(n, [])]
            if not found:
                found = [("R2", b) for b in by_key.get(n, [])]
            for shape, b in found:
                if b == t.name or multi_schema.same_part(s.schema, t.name, b):
                    continue
                why = (f"{c} is named after {b.split('.', 1)[1]}, whose key is {single[b]}" if shape == "R1"
                       else f"{c} has the same name as the key of {b}")
                out.append(_cand(s, t.name, [c], b, [single[b]], shape, why))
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


def candidates(p) -> dict:
    """{candidates, not_same_type}: every X2 candidate of a plan over several schemas (names only; nothing counted), the
    pack's first, then by name; one per source columns and target. A plan over one schema has none."""
    from . import multi_schema
    if not multi_schema.is_multi(p.schema.schema):
        return {"candidates": [], "not_same_type": []}
    confirmed = {(r.source, tuple(c.lower() for c in r.source_cols), r.target) for r in p.relationships}
    seen, out, other = set(), [], []
    for c in pack_candidates(p) + name_candidates(p):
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
    rank = lambda c: (0 if c["shape"] == "pack" else 1, order.get(c["from"]["schema"].lower(), 99),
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
    name alone needs MIN_DISTINCT."""
    least = 1 if shape == "pack" else MIN_DISTINCT
    share_v = k["values_found"] / k["source_values"] if k["source_values"] else 0.0
    share_r = k["rows_found"] / k["source_filled"] if k["source_filled"] else 0.0
    why_not = []
    if not k["source_values"]:
        why_not.append("the column holds no value")
    elif k["source_values"] < least:
        why_not.append(f"the column holds {k['source_values']} distinct value: too few to show a link")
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


def count(p, execute, d: Dialect = TSQL, limit: int = MAX_COUNTED) -> dict:
    """{candidates (each with counts, its rule X3 when it holds, else X2, or not_counted with the reason), not_same_type,
    queries}. Never raises: a statement that fails leaves its candidate not counted, said."""
    found = candidates(p)
    out, queries = [], 0
    for i, c in enumerate(found["candidates"]):
        if i >= limit:
            out.append({**c, "not_counted": f"more than {limit} candidates: not counted in this check"})
            continue
        try:
            row = next(iter(execute(count_sql(c, p.schema.schema, d))))
            queries += 1
        except Exception as e:                                           # noqa: BLE001 - said on the card
            out.append({**c, "not_counted": (str(e) or type(e).__name__).splitlines()[0][:160]})
            continue
        out.append({**c, "counts": judge({f: _int(row.get(f)) for f in FIELDS}, c["shape"])})
    out = _rivals(out)
    for c in out:
        if (c.get("counts") or {}).get("offer") == "accept":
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
    return {"candidates": len(result["candidates"]), "counted": len(cs), "accept": acc, "finding": fin, "not_counted": nc,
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
            raise LinkDecisionError(f"{mid} cannot be accepted: it does not hold (95 % of its values found and a unique key), "
                                    "or it was not counted. Leave it out, or fix the data and check again.")
        by[mid]["review"], by[mid]["reason"] = review, str(dc.get("reason", ""))[:500]
    return [by[m["id"]] for m in links]


def accepted(links: list[dict] | None) -> list[dict]:
    return [m for m in links or [] if isinstance(m, dict) and m.get("review") == "accepted" and m.get("offer") == "accept"
            and m.get("rule") == X3]


def relationships(p, links: list[dict] | None):
    """The plan with the accepted X3 links added as relationships of rule X3 (field names as infer gives them); links whose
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
        r = Relationship(src.name, sc, tgt.name, tc, X3,
                         note=f"accepted in the review: {round(100 * (m.get('counts') or {}).get('share_values', 0))} % of the "
                              f"values found, unique key ({m['id']})")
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
    """The MCP tools' `cross_schema`: plan_backend lists the X2 candidates (names only), validate_plan the counted ones;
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
    out = {"rule": "X2 name and key; X3 verified on the rows (docs/MULTI-SOURCE.md)", "wording": WORDING, "candidates": items}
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
