"""Round AG1: check an agent's SQL against the checked plan (validate_plan's `query`; docs/LANDSCAPE.md, idea 7).

A data agent, a notebook assistant or a person writes a SELECT over the source. Before anyone reads its numbers, this
module compares the query with the plan (plan_backend) and, when given, the counts of validate_plan:

1. every join: the column equalities between two tables of its FROM (ON, or WHERE for a comma join) against the plan's
   relationships, with the rule that produced the relationship (K/R rules, X2-X4, SAP pack) and its counts;
2. a header amount summed or averaged over the rows of a join with its line table (amounts.header_amounts): the
   one-to-many join repeats the header's amount once per line row, so SUM comes out too large and AVG is weighted by
   the number of lines;
3. tables and columns the plan does not know.

What it answers is what the plan says, nothing else. A join on columns the plan has no relationship for is "not covered
by the plan", never guessed right or wrong; a query the parser cannot read with certainty is "could not read", with the
reason and the line. The parser is sql_sums.py's (one SELECT: FROM with base and derived tables, INNER, LEFT, RIGHT,
FULL and CROSS joins with ON, comma joins with WHERE, UNION, subqueries), read for T-SQL and Spark SQL (`name` quoting,
a LIMIT at the end). Not read: JOIN ... USING, APPLY, PIVOT, LATERAL VIEW, a nested join, more than one statement,
anything but a SELECT.

AG2 (13 December 2026):
- CTEs. WITH a AS (SELECT ...), b AS (SELECT ... FROM a ...) SELECT ... is read by putting each CTE's query where it is
  used as a table, as a derived table under the alias written (or the CTE's name). A CTE over one table of the plan
  (or over such a CTE) keeps that table's columns and rows, or its grouping: a CTE grouped by the header's key joined
  to the header adds one row per header row, so it is never a fan-out. A header amount read through a CTE that joins
  several tables is followed down to its table, and the CTE's own joins decide. Not read, with the reason: WITH
  RECURSIVE or a CTE that reads itself, a CTE with a column list, a CTE defined twice, a WITH inside a CTE.
- Fan-out through a chain of joins. From the header, the line table joined on the relationship, then any table joined
  to one of those on a many-to-one relationship of the plan whose many side it is (header -> item -> schedule line):
  the header amount is repeated once per row at the end of the chain. A table joined to the chain any other way, and
  not on its whole key, is "not judged", as before. Deterministic and pure: no AI, no query is run here; validate_plan counts with its own
queries (the tables the query names, unless tables= is given) and then calls check() with its answer.

QCHECK1 (26 December 2026): a price of the header (amounts.is_price: products.list_price) multiplied by a bare quantity
column of the line table it is joined to (SUM(oi.quantity * p.list_price), also inside parentheses or under AVG) is a
line amount, counted once per line row as it should be, so it is not a fan-out. Only when the line table is the end of
the chain (no table under it repeats its rows) and the price is read directly, not through a CTE. SUM(p.list_price)
over the same join, a price divided by the quantity, added to it or multiplied by anything else still warns.

MEET1 (29 December 2026): the second fan-out, two tables that only meet in a shared parent (customers with contact_info
and with invoices): SUM, AVG or COUNT over the one is repeated by the rows of the other. query_meet.py judges it; its
warnings are in `fan_out` too, with kind "meet_in_parent".

The idea (an agent's query checked against reviewed relationships, the fan-out warning, "not covered" rather than a
guess) comes from gogoymh/auto-ontology-mcp (Apache-2.0); no code of it is used here.
"""
from __future__ import annotations

from . import query_meet as _meet
from . import sql_sums as _s
from .amounts import LEVELS, _one_to_one, header_amounts, is_price, is_quantity_like
from .infer import Plan

AGGREGATES = ("SUM", "AVG")
MAX_LISTED = 50
RULE = ("A join matches when its column equalities between two tables are exactly the columns of a relationship of the "
        "plan; a header amount summed or averaged after a join to its line table on that relationship counts each header "
        "row once per line row.")

# words that read like a column in an expression but are not one (DATEPART(year, d), EXTRACT(YEAR FROM d), ...)
_NOT_COLUMNS = {
    "YEAR", "YY", "YYYY", "QUARTER", "QQ", "Q", "MONTH", "MM", "M", "DAYOFYEAR", "DY", "Y", "DAY", "DD", "D", "WEEK", "WK",
    "WW", "WEEKDAY", "DW", "HOUR", "HH", "MINUTE", "MI", "N", "SECOND", "SS", "S", "MILLISECOND", "MS", "MICROSECOND",
    "NANOSECOND", "ISO_WEEK", "ISOWK", "TZOFFSET", "TRUE", "FALSE", "CURRENT_DATE", "CURRENT_TIMESTAMP", "CURRENT_USER",
    "LOCALTIMESTAMP", "INTERVAL", "NULLS", "FIRST", "LAST", "TIMESTAMP", "STRING", "BOOLEAN", "DOUBLE", "LONG", "DAYS",
    "MONTHS", "YEARS", "HOURS", "MINUTES", "SECONDS"}
_NOT_READ = {"LIMIT": "LIMIT inside the query (only a LIMIT at the very end is read)", "QUALIFY": "QUALIFY",
             "LATERAL": "LATERAL VIEW", "DISTRIBUTE": "DISTRIBUTE BY", "CLUSTER": "CLUSTER BY", "SORT": "SORT BY",
             "USING": "JOIN ... USING", "NATURAL": "a NATURAL JOIN", "SEMI": "a SEMI JOIN", "ANTI": "an ANTI JOIN"}
# a word above that is only that construct when this word follows it (a column may be called sort or cluster)
_FOLLOWED = {"LATERAL": "VIEW", "DISTRIBUTE": "BY", "CLUSTER": "BY", "SORT": "BY", "NATURAL": "JOIN", "SEMI": "JOIN",
             "ANTI": "JOIN"}


class _Ctx(_s._Ctx):
    """sql_sums' context for a query (not a view): a table name resolves by its last part, and a schema part, when
    written, must be the plan's schema; a three-part name's database part is not checked."""

    def __init__(self, plan: Plan):
        super().__init__(plan, "")
        multi = "+" in plan.schema.schema
        self.schemas = {t.name.lower(): ((t.schema or "") if multi else plan.schema.schema).lower() for t in plan.schema}

    def table(self, parts: list[str]) -> str | None:
        if len(parts) > 3 or not parts[-1]:
            return None
        t = self.tables.get(parts[-1].lower())
        if t is None:
            return None
        if len(parts) >= 2 and parts[-2] and parts[-2].lower() != self.schemas[t.name.lower()]:
            return None
        return t.name


def _statement(sql: str) -> list[_s.Tok]:
    """The tokens of one SELECT; Unreadable for anything else."""
    toks = _s._strip_semicolons(_s.tokens(sql or ""))
    if not toks:
        raise _s.Unreadable("an empty query", 1)
    for t in toks:
        if _s._is_op(t, ";"):
            raise _s.Unreadable("more than one statement; one SELECT is checked at a time", t.line)
        if t.word in _s._DYNAMIC:
            raise _s.Unreadable(f"dynamic SQL ({t.text})", t.line)
        if t.word in _s._EXTERNAL:
            raise _s.Unreadable(f"{t.text} reads outside the source", t.line)
    if toks[0].word == "WITH":
        toks = _with(toks)                                              # AG2: each CTE read where it is used
    if toks[0].word != "SELECT":
        raise _s.Unreadable(f"not a SELECT (it starts with {toks[0].text}); only a SELECT is checked", toks[0].line)
    if len(toks) >= 2 and toks[-2].word == "LIMIT" and toks[-1].kind == "num":
        toks = toks[:-2]                                                # Spark SQL: LIMIT n at the end
    for i, t in enumerate(toks):
        nxt = _s._at(toks, i + 1)
        after = nxt.word if nxt is not None else ""
        if t.word in _NOT_READ and _FOLLOWED.get(t.word, after) == after:
            raise _s.Unreadable(_NOT_READ[t.word], t.line)
    return toks


# ------------------------------------------------------------------ CTEs (AG2) ----------------------------------------

_CLAUSE_WORDS = {"SELECT", "FROM", "WHERE", "GROUP", "HAVING", "ORDER", "UNION", "EXCEPT", "INTERSECT"}


def _inline(toks: list[_s.Tok], ctes: dict[str, list[_s.Tok]]) -> list[_s.Tok]:
    """The tokens with every use of a CTE as a table (after FROM or JOIN, or after a comma of a FROM) replaced by its
    query in parentheses, as a derived table under the alias written, or under the CTE's name when none is."""
    out: list[_s.Tok] = []
    clause: list[str | None] = [None]                                   # the clause each parenthesis depth is in
    for i, t in enumerate(toks):
        if _s._is_op(t, "("):
            clause.append(None)
        elif _s._is_op(t, ")"):
            clause.pop() if len(clause) > 1 else None
        elif t.kind == "id" and t.word in _CLAUSE_WORDS:
            clause[-1] = t.word
        prev, nxt = _s._at(toks, i - 1), _s._at(toks, i + 1)
        if (t.kind in ("id", "qid") and t.name.lower() in ctes and prev is not None
                and (prev.word in ("FROM", "JOIN") or (_s._is_op(prev, ",") and clause[-1] == "FROM"))
                and not _s._is_op(nxt, ".") and not _s._is_op(nxt, "(")):
            out += [_s.Tok("op", "(", t.line)] + ctes[t.name.lower()] + [_s.Tok("op", ")", t.line)]
            alias, _ = _s._alias_at(toks, i + 1)
            if alias is None:
                out.append(t)                                           # the CTE's name stands as the alias
            continue
        out.append(t)
    return out


def _with(toks: list[_s.Tok]) -> list[_s.Tok]:
    """WITH a AS (SELECT ...), b AS (SELECT ...) SELECT ...: the final SELECT with each CTE inlined as a derived table.
    Only simple, non-recursive CTEs are read; anything else is Unreadable with the reason."""
    ctes: dict[str, list[_s.Tok]] = {}
    i = 1
    if _s._at(toks, i) and toks[i].word == "RECURSIVE":
        raise _s.Unreadable("a recursive CTE (WITH RECURSIVE)", toks[i].line)
    while True:
        t = _s._at(toks, i)
        if t is None or t.kind not in ("id", "qid") or t.word in _s._KEYWORDS:
            raise _s.Unreadable("WITH without a CTE name where one was expected", (t or toks[0]).line)
        name = t.name.lower()
        if name in ctes:
            raise _s.Unreadable(f"the CTE {t.name} is defined twice", t.line)
        if _s._is_op(_s._at(toks, i + 1), "("):
            raise _s.Unreadable(f"a CTE with a column list ({t.name} (...) AS)", t.line)
        if not (_s._at(toks, i + 1) and toks[i + 1].word == "AS" and _s._is_op(_s._at(toks, i + 2), "(")):
            raise _s.Unreadable(f"the CTE {t.name} is not written as name AS (SELECT ...)", t.line)
        j = _s._close(toks, i + 2)
        body = toks[i + 3:j]
        if not body or body[0].word != "SELECT":
            raise _s.Unreadable(f"the CTE {t.name} does not start with SELECT"
                                + (" (a WITH inside a CTE)" if body and body[0].word == "WITH" else ""), t.line)
        if len(_inline(body, {name: []})) != len(body):
            raise _s.Unreadable(f"the CTE {t.name} reads itself (a recursive CTE)", t.line)
        ctes[name] = _inline(body, ctes)
        i = j + 1
        if _s._is_op(_s._at(toks, i), ","):
            i += 1
            continue
        break
    rest = toks[i:]
    if not rest:
        raise _s.Unreadable("WITH without a SELECT after its CTEs", toks[-1].line)
    if rest[0].word != "SELECT":
        raise _s.Unreadable(f"after its CTEs the query is not a SELECT (it continues with {rest[0].text})", rest[0].line)
    return _inline(rest, ctes)


def tables_named(plan: Plan, sql: str) -> list[str]:
    """The plan's tables whose name occurs in the query as a name (what validate_plan counts for it); [] when it
    cannot be read."""
    try:
        toks = _s.tokens(sql or "")
    except _s.Unreadable:
        return []
    names = {t.name.lower() for t in toks if t.kind in ("id", "qid")}
    return sorted(t.name for t in plan.schema if t.name.lower() in names)


# ------------------------------------------------------------------ the parts of one block ----------------------------

def _walk(blocks: list[_s.Block], outer: list[list[_s.Source]] | None = None):
    """(block, enclosing scopes) for every SELECT block, subqueries and derived tables included, outermost first."""
    outer = outer or []
    for b in blocks:
        yield b, outer
        for child in b.children:
            yield from _walk(child, outer + [b.sources])


def _where(s: _s.Source) -> str:
    if s.derived:
        return f"the derived table {s.alias}"
    return ".".join(p for p in s.parts if p)


def _base(s: _s.Source, col: str) -> str | None:
    """The plan column behind the exposed column `col` of `s` (lower case), or None."""
    return (s.columns or {}).get(col) if s.table else None


def _real(plan: Plan, table: str, col: str) -> str:
    return next((c.name for c in plan.schema[table].columns if c.name.lower() == col), col)


def _counted(counts: dict | None, r) -> dict:
    """validate_plan's counts of relationship r, or why there are none."""
    if counts is None:
        return {"counted": False, "why": "not counted: no counts were given"}
    want = (r.source.lower(), tuple(c.lower() for c in r.source_cols), r.target.lower())
    for e in counts.get("relationships") or []:
        if (str(e.get("source", "")).lower(), tuple(str(c).lower() for c in e.get("columns") or []),
                str(e.get("target", "")).lower()) == want:
            return {k: e[k] for k in ("rows_with_value", "orphans", "verdict") if k in e}
    for e in counts.get("not_counted") or []:
        if isinstance(e, dict) and str(e.get("source", "")).lower() == want[0] and str(e.get("target", "")).lower() == want[2]:
            return {"counted": False, "why": str(e.get("reason") or e.get("verdict") or "not counted")}
    return {"counted": False, "why": "not counted in this call"}


def _key_counted(counts: dict | None, table: str) -> str | None:
    for e in (counts or {}).get("keys") or []:
        if str(e.get("table", "")).lower() == table.lower():
            return e.get("verdict")
    return None


def _rel_text(r) -> str:
    return f"{r.source}.{'+'.join(r.source_cols)} → {r.target}.{'+'.join(r.target_cols)}"


def _join_entry(ctx: _Ctx, b: _s.Block, a: _s.Source, c: _s.Source, eqs: list[tuple[str, str]], counts: dict | None) -> dict:
    """One pair of sources joined by the column equalities eqs ((column of a, column of c), exposed names)."""
    plan = ctx.plan
    def name(s: _s.Source, col: str) -> str:
        base = _base(s, col)
        return _real(plan, s.table, base) if base and not s.derived else col
    shown = " AND ".join(f"{a.alias}.{name(a, x)} = {c.alias}.{name(c, y)}" for x, y in eqs)
    entry = {"between": [_where(a), _where(c)], "on": shown, "line": min(a.line, c.line) if a.line and c.line else None}
    for s in (a, c):
        if not s.table:
            entry.update(status="not_covered", why=(f"{_where(s)} is not a table of the plan, so the plan has no "
                                                    "relationship to compare this join with"
                                                    if not s.derived else
                                                    f"{_where(s)} does not read one table of the plan row for row, so the "
                                                    "plan has no relationship to compare this join with"))
            return entry
        if s.grain not in ("rows", "grouped"):
            entry.update(status="not_covered", why=f"the rows of {_where(s)} are not known (an aggregate without GROUP BY, "
                                                   "DISTINCT or TOP), so the plan has no relationship to compare it with")
            return entry
    pairs = set()
    for x, y in eqs:
        bx, by = _base(a, x), _base(c, y)
        if bx is None or by is None:
            entry.update(status="not_covered", why=f"{a.alias}.{x} = {c.alias}.{y} names a computed column of a derived "
                                                   "table, which the plan has no relationship for")
            return entry
        pairs.add((bx, by))
    ta, tc = a.table.lower(), c.table.lower()
    best = None
    for r in plan.relationships:
        for src, tgt, flip in ((ta, tc, False), (tc, ta, True)):
            if (r.source.lower(), r.target.lower()) != (src, tgt):
                continue
            rel = {(s.lower(), t.lower()) for s, t in zip(r.source_cols, r.target_cols)}
            got = {(y, x) for x, y in pairs} if flip else set(pairs)
            if got == rel:
                rank, status = 0, "matches"
            elif got > rel:
                rank, status = 1, "matches_with_more_conditions"
            elif got and got < rel:
                rank, status = 2, "partial"
            else:
                continue
            if best is None or rank < best[0]:
                best = (rank, status, r, rel, got)
    if best is None:
        known = [r for r in plan.relationships if {r.source.lower(), r.target.lower()} == {ta, tc}]
        entry["status"] = "not_covered"
        if known:
            entry["why"] = (f"the plan has no relationship on these columns; it joins {a.table} and {c.table} on "
                            + "; ".join(f"{_rel_text(r)} (rule {r.rule})" for r in known))
            entry["plan_relationships"] = [{"relationship": _rel_text(r), "rule": r.rule, **_counted(counts, r)} for r in known]
        else:
            entry["why"] = (f"the plan has no relationship between {a.table} and {c.table}; join_path shows how the plan "
                            "connects them, if it does")
        return entry
    _, status, r, rel, got = best
    entry.update(status=status, relationship=_rel_text(r), rule=r.rule, counts=_counted(counts, r))
    many, one = r.source, r.target
    entry["rows"] = (f"many-to-one: each {many} row meets at most one {one} row when the key of {one} holds, and each {one} row "
                     f"may meet many {many} rows")
    key = _key_counted(counts, one)
    if key:
        entry["target_key"] = f"{one}: {key}"
    if r.note:
        entry["note"] = r.note
    if status == "partial":
        missing = sorted(rel - got)
        entry["why"] = ("joins on part of the relationship's columns; missing: "
                        + ", ".join(f"{r.source}.{_real(plan, r.source, s)} = {r.target}.{_real(plan, r.target, t)}"
                                    for s, t in missing)
                        + ". Rows that differ only in the missing columns meet each other, which can repeat rows")
    elif status == "matches_with_more_conditions":
        entry["why"] = "the relationship's columns and more conditions between the same two tables"
    for s in (a, c):
        if s.derived and s.grain == "grouped":
            entry.setdefault("through", []).append(f"{s.alias} reads {s.table} grouped by {', '.join(s.group)}")
    return entry


def _joins(ctx: _Ctx, b: _s.Block, counts: dict | None, unread: list) -> list[dict]:
    groups: dict[tuple[int, int], tuple[_s.Source, _s.Source, list]] = {}
    for left, right in b.equal:
        ra, rc = _s._resolve(b, left), _s._resolve(b, right)
        if ra is None or rc is None or len(ra) != 1 or len(rc) != 1:
            if ra != [] and rc != []:                                   # [] is an outer query's column: not a join here
                unread.append({"reason": f"{'.'.join(left)} = {'.'.join(right)}: which table each side is from is not "
                                         "certain (a column of more than one table, or of a derived table whose columns "
                                         "are not known)", "line": None})
            continue
        (sa, ca), (sc, cc) = ra[0], rc[0]
        if sa is sc:
            continue
        ia, ic = b.sources.index(sa), b.sources.index(sc)
        if ia > ic:
            sa, ca, sc, cc, ia, ic = sc, cc, sa, ca, ic, ia
        groups.setdefault((ia, ic), (sa, sc, []))[2].append((ca, cc))
    out = [_join_entry(ctx, b, a, c, sorted(set(eqs)), counts) for _, (a, c, eqs) in sorted(groups.items())]
    joined = {i for k in groups for i in k}
    if len(b.sources) > 1:
        for i, s in enumerate(b.sources):
            if i not in joined:
                cross = any(src is s and not toks for src, toks in b.joins) and i > 0
                out.append({"between": [_where(s)], "on": "", "line": s.line, "status": "not_covered",
                            "why": (f"{_where(s)} is joined to no other table of the FROM by a column equality"
                                    + (" (CROSS JOIN or a comma join without a WHERE equality)" if cross else "")
                                    + ": every row meets every row of the others")})
    return out


def _aggregates(b: _s.Block) -> list[tuple[str, list[_s.Tok], int, bool, bool, list[_s.Tok]]]:
    """(function, tokens, line, distinct, window, argument) of every SUM and AVG in SELECT, HAVING and ORDER BY."""
    out = []
    for part in (b.select, b.parts.get("HAVING", []), b.parts.get("ORDER", [])):
        toks = _s._without_subqueries(part)
        for i, t in enumerate(toks):
            if t.word in AGGREGATES and _s._is_op(_s._at(toks, i + 1), "("):
                j = _s._close(toks, i + 1)
                arg = toks[i + 2:j]
                distinct = bool(arg) and arg[0].word == "DISTINCT"
                if arg and arg[0].word in ("ALL", "DISTINCT"):
                    arg = arg[1:]
                window = bool(_s._at(toks, j + 1)) and toks[j + 1].word == "OVER"
                out.append((t.word, toks[i:j + 1], t.line, distinct, window, arg))
    return out


def _chains(ctx: _Ctx, b: _s.Block, hs: _s.Source, f: dict) -> dict[int, tuple[_s.Source, list[dict]]]:
    """AG2: {id(source): (source, chain)} for the sources of b that hang off the header source hs on the plan's
    relationships, many side away from hs: the line table joined to hs on f's relationship, then any source joined to
    one of those on a many-to-one relationship of the plan whose many side it is (header -> item -> schedule line).
    Each step of a chain: {relationship, rule, table, from (the source it hangs off)}."""
    pairs = list(zip(f["line_columns"], f["header_columns"]))
    first = {"relationship": f"{f['line']}.{'+'.join(f['line_columns'])} → {f['header']}.{'+'.join(f['header_columns'])}",
             "rule": f["rule"], "table": f["line"], "from": hs}
    rows = [o for o in b.sources if o is not hs and o.table and o.grain == "rows"]
    chains: dict[int, tuple[_s.Source, list[dict]]] = {}
    for o in rows:
        if o.table.lower() == f["line"].lower() and _s._joined_on(b, o, hs, pairs):
            chains[id(o)] = (o, [first])
    grown = True
    while grown:
        grown = False
        for o in rows:
            if id(o) in chains:
                continue
            for m, chain in list(chains.values()):
                r = next((r for r in ctx.plan.relationships
                          if r.source.lower() == o.table.lower() and r.target.lower() == m.table.lower()
                          and r.source != r.target and r.target in ctx.plan.keys and not _one_to_one(ctx.plan, r)
                          and _s._joined_on(b, o, m, list(zip(r.source_cols, r.target_cols)))), None)
                if r is not None:
                    chains[id(o)] = (o, chain + [{"relationship": _rel_text(r), "rule": r.rule, "table": r.source, "from": m}])
                    grown = True
                    break
    return chains


def _repeats(ctx: _Ctx, b: _s.Block, o: _s.Source, chains: dict) -> bool:
    """A chain source repeats the rows it hangs off unless its whole key is bound by a literal or by a source that does
    not hang off it (a key bound by its own schedule lines, say, does not make it one row)."""
    below = {i for i, (_, c) in chains.items() if any(step["from"] is o for step in c)}
    if not below:
        return not _s._at_most_one(ctx, b, o)
    import copy
    b2 = copy.copy(b)

    def from_below(ref) -> bool:
        got = _s._resolve(b, ref)
        return bool(got) and len(got) == 1 and id(got[0][0]) in below
    b2.equal = [(x, y) for x, y in b.equal if not (from_below(x) or from_below(y))]
    return not _s._at_most_one(ctx, b2, o)


def _item_ref(d: _s.Block, col: str) -> tuple | None:
    """The column reference behind the exposed column `col` of the plain SELECT d (a bare column, maybe aliased)."""
    for item in _s._split_commas(d.select):
        if len(item) == 1 and _s._is_op(item[0], "*"):
            return (col,)
        if len(item) == 3 and _s._is_op(item[-1], "*") and _s._is_op(item[1], "."):
            return (item[0].name.lower(), col)
        name, expr = None, item
        if len(item) >= 3 and item[-2].word == "AS":
            name, expr = item[-1].name.strip("'").lower(), item[:-2]
        elif len(item) >= 3 and _s._is_op(item[1], "=") and item[0].kind in ("id", "qid", "str"):
            name, expr = item[0].name.strip("'").lower(), item[2:]
        elif len(item) >= 2 and item[-1].kind in ("id", "qid") and item[-1].word not in _s._KEYWORDS and not _s._is_op(item[-2], "."):
            name, expr = item[-1].name.lower(), item[:-1]
        r = _s._ref(expr)
        if r is not None and (name or r[-1]) == col:
            return r
    return None


def _plain(d: _s.Block) -> bool:
    """A SELECT that returns its FROM's rows as they are: no GROUP BY, DISTINCT, TOP or aggregate."""
    return not (d.group or d.distinct or d.top or d.sums
                or any(t.word in ("COUNT", "MIN", "MAX", "AVG", "COUNT_BIG", "SUM") for t in d.select))


def _down(b: _s.Block, src: _s.Source, col: str) -> list[tuple[_s.Block, _s.Source, str]]:
    """AG2: from a column of a derived table (a CTE) that joins several tables, down to the table it is a column of:
    [(block, source, exposed column)], outermost first. Follows plain SELECTs only."""
    path = [(b, src, col)]
    while src.derived and src.table is None and len(src._blocks) == 1 and _plain(src._blocks[0]):
        d = src._blocks[0]
        r = _item_ref(d, col)
        got = _s._resolve(d, r) if r is not None else None
        if not got or len(got) != 1:
            break
        src, col = got[0]
        path.append((d, src, col))
    return path


def _split_top(toks: list[_s.Tok], ops: tuple[str, ...]) -> list[tuple[str | None, list[_s.Tok]]]:
    """The parts of an expression between the operators `ops` outside parentheses, each with the operator before it."""
    out: list[tuple[str | None, list[_s.Tok]]] = []
    op, start = None, 0
    for i, t in _s._top(toks):
        if t.kind == "op" and t.text in ops:
            out.append((op, toks[start:i]))
            op, start = t.text, i + 1
    out.append((op, toks[start:]))
    return out


def _column_type(plan: Plan, table: str, col: str) -> str:
    return next((c.data_type for c in plan.schema[table].columns if c.name.lower() == col), "unknown")


def _priced_per_line(ctx: _Ctx, b: _s.Block, arg: list[_s.Tok]) -> list[tuple[tuple, int]]:
    """QCHECK1: the references of an aggregate's argument, each with the id of the source whose quantity it is
    multiplied by (0 when none). A price of the header (products.list_price) in a product with a bare quantity column
    of a line source (oi.quantity * p.list_price) is a line amount: it is counted at the line's grain, once per line
    row, which is what the sum is meant to do. Only a price (amounts.is_price) and only a quantity (is_quantity_like)
    joined by '*' in the same term of a sum or difference; a price divided, added or alone gets 0."""
    out: list[tuple[tuple, int]] = []
    for _, term in _split_top(arg, ("+", "-")):
        factors = _split_top(term, ("*", "/"))
        qty = 0
        for op, fac in factors:
            r = _s._ref(fac)
            got = _s._resolve(b, r) if r is not None and op != "/" else None
            if got and len(got) == 1 and got[0][0].table and got[0][0].grain == "rows":
                src, col = got[0]
                base = _base(src, col)
                if base and is_quantity_like(_real(ctx.plan, src.table, base), _column_type(ctx.plan, src.table, base)):
                    qty = id(src)
                    break
        for op, fac in factors:
            for ref, _ in _s._refs(fac):
                weighted = 0
                if qty and op != "/":
                    got = _s._resolve(b, ref)
                    if got and len(got) == 1 and id(got[0][0]) != qty and got[0][0].table:
                        base = _base(*got[0])
                        if base and is_price(_real(ctx.plan, got[0][0].table, base),
                                             _column_type(ctx.plan, got[0][0].table, base)):
                            weighted = qty
                out.append((ref, weighted))
    return out


def _fan_out(ctx: _Ctx, b: _s.Block, findings: list[dict], counts: dict | None, unread: list,
             judged_too: set = frozenset()) -> list[dict]:
    """The header amounts repeated by their lines. `judged_too`: the (aggregate, line, source) query_meet has judged."""
    out = []
    levels = {(f["header"].lower(), f["line"].lower()): f.get("rows_per_header")
              for f in ((counts or {}).get("amount_levels") or {}).get("findings") or []}
    for fn, toks, line, distinct, window, arg in _aggregates(b):
        text = _s._shown(toks)
        for ref, per_line in _priced_per_line(ctx, b, arg):
            got = _s._resolve(b, ref)
            if not got or len(got) != 1:
                continue
            path = _down(b, *got[0])
            blk, hs, col = path[-1]
            base = _base(hs, col)
            if base is None or hs.grain != "rows":
                continue
            mine = [f for f in findings if f["header"].lower() == hs.table.lower() and base in {c.lower() for c in f["amount_columns"]}]
            if not mine:
                continue
            if distinct or window:
                unread.append({"reason": f"{text}: {'DISTINCT' if distinct else 'a window (OVER)'} over a header "
                                         "amount is not judged", "line": line})
                continue
            amount = f"{mine[0]['header']}.{_real(ctx.plan, mine[0]['header'], base)}"
            through = [s.alias for _, s, _ in path[:-1]]
            for ob, os_, _ in path[:-1]:                                # the outer queries add rows of their own?
                for o in ob.sources:
                    if o is not os_ and not _s._at_most_one(ctx, ob, o) and (text, line, id(o)) not in judged_too:
                        unread.append({"reason": f"{text} reads {amount} through {os_.alias}, and the query joins "
                                                 f"{_where(o)} to it, which may repeat its rows; not judged", "line": line})
            judged: set[int] = set()
            for f in mine:
                chains = _chains(ctx, blk, hs, f)
                judged |= set(chains)
                for o, chain in chains.values():
                    if len(chain) != 1:
                        continue
                    under = [c for x, c in chains.values() if c[:1] == chain and _repeats(ctx, blk, x, chains)]
                    if not under:
                        continue                                        # joined on its whole key: one row
                    deepest = max(under, key=len)
                    if per_line == id(o) and len(deepest) == 1 and not through:
                        continue                                        # QCHECK1: quantity of o times the price
                    last = deepest[-1]["table"]
                    e = {"aggregate": text, "line": line, "amount": amount, "line_table": f["line"],
                         "relationship": chain[0]["relationship"], "rule": f["rule"],
                         "warning": (f"{amount} is on {f['header']}, one value per {f['header']} row; the join to "
                                     + (f"{f['line']} repeats it on every {f['line']} row of that {f['header']} row, so "
                                        if len(deepest) == 1 else
                                        f"{' and on to '.join(c['table'] for c in deepest)} repeats it on every {last} row "
                                        f"of that {f['header']} row, so ")
                                     + (f"SUM counts each {f['header']} amount once per {last} row and the total "
                                        "comes out too large" if fn == "SUM" else
                                        f"AVG weights each {f['header']} amount by its number of {last} rows")),
                         "do_instead": (f"{fn} {amount} on {f['header']} itself (one row per {f['header']} row) and join "
                                        f"the result, or {fn} an amount of {f['line']}: {LEVELS}.")}
                    if len(deepest) > 1:                                # AG2: header -> item -> schedule line
                        e["chain"] = [{"relationship": c["relationship"], "rule": c["rule"]} for c in deepest]
                        e["repeated_per"] = last
                    if through:
                        e["through"] = f"the CTE or derived table {', '.join(through)}"
                    per = levels.get((f["header"].lower(), f["line"].lower()))
                    if per:
                        e["rows_per_header"] = per
                    out.append(e)
            for o in blk.sources:
                if (o is not hs and id(o) not in judged and not _s._at_most_one(ctx, blk, o)
                        and (text, line, id(o)) not in judged_too):
                    unread.append({"reason": f"{text} after a join to {_where(o)}, which may repeat {hs.table} rows "
                                             "(it is not joined on its whole key nor on a relationship of the plan that "
                                             f"leads to {hs.table}); not judged", "line": line})
    return out


def _aliases(b: _s.Block) -> set[str]:
    """The names the SELECT gives its columns (ORDER BY and, in Spark SQL, GROUP BY may use them)."""
    out = set()
    for item in _s._split_commas(b.select):
        if len(item) >= 3 and item[-2].word == "AS" and item[-1].kind in ("id", "qid", "str"):
            out.add(item[-1].name.strip("'").lower())
        elif len(item) >= 3 and _s._is_op(item[1], "=") and item[0].kind in ("id", "qid"):
            out.add(item[0].name.lower())
        elif (len(item) >= 2 and item[-1].kind in ("id", "qid") and item[-1].word not in _s._KEYWORDS
              and not _s._is_op(item[-2], ".") and (_s._is_op(item[-2], ")") or item[-2].kind in ("id", "qid", "num", "str"))):
            out.add(item[-1].name.lower())
    return out


def _expression_parts(b: _s.Block) -> list[list[_s.Tok]]:
    parts = [b.select] + [toks for _, toks in b.on]
    parts += [b.parts[k] for k in ("WHERE", "GROUP", "HAVING", "ORDER") if k in b.parts]
    return [_s._without_subqueries(p) for p in parts]


def _unknown_columns(ctx: _Ctx, b: _s.Block, outer: list[list[_s.Source]], unknown: list, seen: set) -> None:
    aliases = _aliases(b)
    scopes = [b.sources] + outer[::-1]
    select_items = {id(t) for item in _s._split_commas(b.select) if len(item) >= 2 and item[-1].kind in ("id", "qid")
                    and not _s._is_op(item[-2], ".") for t in item[-1:]}
    for part in _expression_parts(b):
        for i, t in enumerate(part):
            if id(t) in select_items and t.name.lower() in aliases:
                part[i] = _s.Tok("op", ",", t.line)                    # a trailing column alias: not a reference
        for ref, line in _s._refs(part):
            col = ref[-1]
            if len(ref) >= 2:
                q = ref[-2]
                src = next((s for scope in scopes for s in scope if s.alias.lower() == q), None)
                if src is None:
                    key = (".".join(ref), "qualifier")
                    if key not in seen:
                        seen.add(key)
                        unknown.append({"column": ".".join(ref), "line": line,
                                        "why": f"{q} is not a table or alias of the query's FROM"})
                    continue
                if src.columns is None or col in src.columns:
                    continue
                what = src.table if (src.table and not src.derived) else _where(src)
                key = (f"{what}.{col}", "column")
                if src.table or src.derived:
                    if key not in seen:
                        seen.add(key)
                        unknown.append({"column": ".".join(ref), "line": line,
                                        "why": f"{what} has no column {ref[-1]} in the plan" if not src.derived
                                        else f"{what} exposes no column {ref[-1]}"})
                continue
            if col in aliases or col.upper() in _NOT_COLUMNS:
                continue
            found, blind = False, False
            for scope in scopes:
                if any(s.columns is None for s in scope):
                    blind = True
                    break
                if any(col in (s.columns or {}) for s in scope):
                    found = True
                    break
            if found or blind:
                continue
            key = (col, "bare")
            if key not in seen:
                seen.add(key)
                unknown.append({"column": col, "line": line,
                                "why": "no table of its FROM (nor of an enclosing query) has this column in the plan"})


def _unknown_tables(ctx: _Ctx, b: _s.Block, unknown: list, seen: set) -> None:
    for s in b.sources:
        if s.derived or s.table:
            continue
        name = ".".join(p for p in s.parts if p)
        if name.lower() in seen:
            continue
        seen.add(name.lower())
        t = ctx.tables.get(s.parts[-1].lower()) if s.parts and s.parts[-1] else None
        if t is not None:
            why = (f"{t.name} is a table of the plan in schema {ctx.schemas[t.name.lower()]}; this name points at "
                   f"{'another schema' if len(s.parts) <= 3 else 'another database'}, which the plan does not cover")
        else:
            why = f"no table of the plan (schema {ctx.plan.schema.schema}) is named {s.parts[-1] if s.parts else name}"
        unknown.append({"table": name, "line": s.line, "why": why})


# ------------------------------------------------------------------ the check ------------------------------------------

def _unread(sql: str, reason: str, line: int | None) -> dict:
    return {"summary": f"could not read the query: {reason}" + (f" (line {line})" if line else "") + ". Nothing was judged.",
            "status": "could_not_read", "reason": reason, "line": line, "rule": RULE,
            "note": "A query that cannot be read with certainty is not judged either way; nothing is guessed."}


def _once(entries: list[dict]) -> list[dict]:
    import json
    seen, out = set(), []
    for e in entries:
        k = json.dumps(e, sort_keys=True, default=str)
        if k not in seen:
            seen.add(k)
            out.append(e)
    return out


def meeting(plan: Plan, sql: str) -> dict[str, list[str]]:
    """MEET1, for the drafts Krusgraph writes itself: {"repeats": the tables whose rows repeat what an aggregate of the
    query adds up, because the two only meet in a third, "maybe": those it cannot judge}. Both empty when it is not read."""
    out: dict[str, list[str]] = {"repeats": [], "maybe": []}
    try:
        blocks = _s.parse_query(_statement(sql))
        ctx = _Ctx(plan)
        walked = [b for b, _ in _walk(blocks)]
        for s in [s for b in walked for s in b.sources]:
            _s._describe(ctx, s)
        for b in walked:
            got = _meet.read(ctx, b)
            out["repeats"] += got["repeats"]
            out["maybe"] += got["maybe"]
    except (_s.Unreadable, IndexError, KeyError, ValueError, AttributeError, TypeError, RecursionError):
        return {"repeats": [], "maybe": []}
    return {k: list(dict.fromkeys(v)) for k, v in out.items()}


def check(plan: Plan, sql: str, counts: dict | None = None) -> dict:
    """The query against the plan. `counts`: validate_plan's full answer (evidence.validate) for the plan, or None.
    Returns {summary, status: read | could_not_read, joins, fan_out, unknown_tables, unknown_columns, not_judged, ...}."""
    try:
        blocks = _s.parse_query(_statement(sql))
        ctx = _Ctx(plan)
        walked = list(_walk(blocks))
        for b, _ in walked:
            for s in b.sources:
                _s._describe(ctx, s)
        findings = header_amounts(plan)
        joins, fan, tables, columns, unread = [], [], [], [], []
        seen_t, seen_c = set(), set()
        for b, outer in walked:
            joins += _joins(ctx, b, counts, unread)
            meet = _meet.read(ctx, b, counts)                           # MEET1: two tables that meet in a third
            told = len(unread), len(fan)
            fan += _fan_out(ctx, b, findings, counts, unread, meet["judged"]) + meet["warnings"]
            unread += meet["unread"]
            said = [u["reason"] for u in unread[told[0]:]] + [w["aggregate"] for w in fan[told[1]:]]
            unread += [{"reason": f"{x['text']} after a join to {_where(x['source'])}, which may repeat {x['m']} rows (it is not "
                                  "joined on its whole key nor on a relationship of the plan that leads there); not judged",
                        "line": x["line"]} for x in meet["loose"] if not any(r.startswith(x["text"]) for r in said)]
            _unknown_tables(ctx, b, tables, seen_t)
            _unknown_columns(ctx, b, outer, columns, seen_c)
        joins, fan, unread = _once(joins), _once(fan), _once(unread)    # AG2: a CTE used twice is read twice
    except _s.Unreadable as e:
        return _unread(sql, e.reason, e.line)
    except (IndexError, KeyError, ValueError, AttributeError, TypeError, RecursionError):
        return _unread(sql, "syntax the parser does not read", None)
    by = {}
    for j in joins:
        by[j["status"]] = by.get(j["status"], 0) + 1
    words = {"matches": "matching a relationship of the plan", "matches_with_more_conditions": "matching one with more conditions",
             "partial": "on part of a relationship's columns", "not_covered": "not covered by the plan"}
    parts = [f"{n} {words[k]}" for k, n in by.items()]
    met = sum(w.get("kind") == _meet.KIND for w in fan)
    summary = (f"{len(joins)} join(s)" + (": " + ", ".join(parts) if parts else "")
               + f"; {len(fan) - met} warning(s) of a header amount repeated by a one-to-many join"
               + (f"; {met} warning(s) of rows repeated by two tables that only meet in a third" if met else "")
               + f"; {len(tables)} table(s) and {len(columns)} column(s) the plan does not know"
               + (f"; {len(unread)} part(s) not judged" if unread else ""))
    out = {"summary": summary, "status": "read", "rule": RULE + (f" {_meet.RULE}" if met else ""),
           "joins": joins[:MAX_LISTED], "fan_out": fan[:MAX_LISTED],
           "unknown_tables": tables[:MAX_LISTED], "unknown_columns": columns[:MAX_LISTED]}
    if unread:
        out["not_judged"] = unread[:MAX_LISTED]
    if max(len(joins), len(fan), len(tables), len(columns), len(unread)) > MAX_LISTED:
        out["listed"] = f"at most {MAX_LISTED} entries per list; the summary's numbers are complete"
    out["counts"] = ("validate_plan's counts of this call" if counts is not None
                     else "not counted: the joins carry their rule only")
    out["note"] = ("Read from the query's text and the plan only; the query itself is not run. A join that matches a "
                   "relationship says what the plan says about it, not that the question is answered right; a join the "
                   "plan has no relationship for is not covered by the plan, not judged wrong. String and number literals "
                   "in the SQL shown are replaced by ?.")
    return out
