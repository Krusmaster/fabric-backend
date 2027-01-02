"""SAPPLANT1: room in the sap_pack_draft answer, without raising the limit and without a link falling out.

Two things, both by fixed rules:

1. `by_id(rows, sources)`: each public source is listed once, under the answer's `sources` by its id, and a table or a
   link points at it with that id. Before, every table and link repeated title, URL and read date; on the
   seventeen-table sample that was 60 mentions of 17 pages, a quarter of the answer.
2. `fit(body, limit)`: an answer that is still too long gives up text in a fixed order and says so under `left_out`:
   first the text of traps about modules the schema has no table of, then the text of every trap (titles stay), then
   the notes on tables, then the long form of links (each stays as one line under `relationships_short`: tables,
   columns, cardinality and whether the plan has it), then the long form of tables. A link is never dropped. SAPMORE2
   added two steps for a source with the tables of every module at once (fifty tables, 148 thousand characters whole):
   the links that are listed but not applied go to one line each, then the sources give up their titles and keep
   their addresses. Only when all of that is not enough does the general cut of compact.bounded apply, and it says so
   too.

No reading of Fabric or SAP; the same input gives the same answer.
"""
from __future__ import annotations

import json

HOW = "A schema with fewer SAP tables gives the long form; docs/SAP.md and docs/SAP-MODULES.md hold every trap's text."


def by_id(rows: list[dict], known: dict) -> dict:
    """The sources the rows name, once each: {id: {title, url, fetched}}, in the order they are first named."""
    out: dict = {}
    for row in rows:
        for i in row.get("sources", []):
            if i not in out:
                out[i] = {"title": known[i]["title"], "url": known[i]["url"], "fetched": known[i]["fetched"]}
    return out


def one_line(r: dict) -> str:
    """A link in one line; enough to find it, to see whether the plan has it and to look up its source."""
    kind = "" if r.get("kind", "key") == "key" else f", {r['kind']}"
    role = f", role {r['role']}" if r.get("role") else ""
    return (f"{r['source']} ({', '.join(r['source_cols'])}) -> {r['target']} ({', '.join(r['target_cols'])}), "
            f"{r['cardinality']}{kind}{role}; in plan: {r.get('in_plan', '')}; sources: {', '.join(r.get('sources', []))}")


def table_line(t: dict) -> str:
    """A recognised table in one line: its name here, the pack's name, the key and the source ids."""
    return f"{t['table']} = {t['pack_table']}, key {', '.join(t['key'])}; sources: {', '.join(t.get('sources', []))}"


def not_applied_line(r: dict) -> str:
    """A link the pack has and this schema cannot use, in one line: the tables, the pack's columns and why."""
    return (f"{r['source']} ({', '.join(r.get('pack_source_cols', []))}) -> {r['target']}: {r.get('why', '')}; "
            f"sources: {', '.join(r.get('sources', []))}")


def _size(body: dict) -> int:
    return len(json.dumps(body, indent=2, default=str))


def _put(body: dict, left: list[str]) -> dict:
    """The body with left_out placed before the long lists, so it is read first."""
    if not left:
        return body
    out = {}
    for k, v in body.items():
        if k == "tables":
            out["left_out"] = left + [HOW]
        out[k] = v
    out.setdefault("left_out", left + [HOW])
    return out


def _without(rows: list[dict], key: str) -> list[dict]:
    return [{k: v for k, v in r.items() if k != key} for r in rows]


def steps(body: dict):
    """The answer after each step, with what that step left out; each step builds on the one before."""
    here = {t.get("module") for t in body.get("tables", [])}
    traps = body.get("traps", [])
    other = [t for t in traps if t.get("module") and t["module"] not in here]
    if other:                                                          # 1. traps of modules with no table in this schema
        body = dict(body, traps=[{k: v for k, v in t.items() if k != "text"} if t in other else t for t in traps])
        yield body, [f"the text of {len(other)} trap(s) about modules this schema has no table of "
                     f"({', '.join(sorted({t['module'] for t in other}))}); their titles are listed"]
    left = []
    if traps:                                                          # 2. every trap's text
        body = dict(body, traps=_without(body["traps"], "text"))
        left = [f"the text of all {len(traps)} traps; their titles are listed"]
        yield body, left
    n = sum("note" in t for t in body.get("tables", []))
    if n:                                                              # 3. notes on tables
        body = dict(body, tables=_without(body["tables"], "note"))
        left = left + [f"the note on {n} table(s)"]
        yield body, left
    rels = body.get("relationships", [])
    if rels:                                                           # 4. the long form of links, from the end; none is dropped
        for keep in range(len(rels) - 1, -1, -1):
            yield (dict(body, relationships=rels[:keep], relationships_short=[one_line(r) for r in rels[keep:]]),
                   left + [f"the long form of {len(rels) - keep} of {len(rels)} link(s) (condition and date rule): each is one line "
                           "under relationships_short, none is dropped"])
        body = dict(body, relationships=[], relationships_short=[one_line(r) for r in rels])
        left = left + [f"the long form of all {len(rels)} link(s) (condition and date rule): each is one line under "
                       "relationships_short, none is dropped"]
    tables = body.get("tables", [])
    if tables:                                                         # 5. the long form of tables; none is dropped
        body = dict(body, tables=[], tables_short=[table_line(t) for t in tables])
        left = left + [f"the long form of all {len(tables)} table(s) (level, description): each is one line under tables_short"]
        yield body, left
    rest = body.get("not_applied", [])
    if rest:                                                           # 6. links listed but not applied, one line each
        body = dict(body, not_applied=[], not_applied_short=[not_applied_line(r) for r in rest])
        left = left + [f"the long form of all {len(rest)} link(s) listed but not applied: each is one line under not_applied_short"]
        yield body, left
    known = body.get("sources", {})
    if known:                                                          # 7. the titles of sources; each keeps its address
        body = dict(body, sources={i: {k: v for k, v in s.items() if k != "title"} for i, s in known.items()})
        left = left + [f"the title of all {len(known)} source(s); each keeps its address"]
        yield body, left


def fit(body: dict, limit: int, hint: str = "") -> str:
    """The answer as JSON of at most `limit` characters. Nothing leaves without a line in `left_out`, and a link or a
    table is shortened to one line before anything is cut."""
    text = json.dumps(body, indent=2, default=str)
    if len(text) <= limit:
        return text
    last = body
    for shaped, left in steps(body):
        last = _put(shaped, left)
        text = json.dumps(last, indent=2, default=str)
        if len(text) <= limit:
            return text
    from . import compact                                              # the general cut, which names itself under `truncated`
    return compact.bounded(last, limit, hint or compact.NARROW_HINT)
