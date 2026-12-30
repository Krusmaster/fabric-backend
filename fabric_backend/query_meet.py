"""MEET1 (29 December 2026): two tables that only meet in a shared parent (query_check's second fan-out).

customers has many contact_info rows and many invoices rows. A query that joins all three puts every invoices row next to
every contact_info row of the same customer, so SUM(invoices.amount) counts an invoice once per contact row: 370 instead
of 220 in tests/test_meet1_meet_in_parent.py. join_path says this about the path (paths.fan_out); query_check looked at
amounts on a document header only (amounts.header_amounts). This module reads one SELECT block for it:

1. What an aggregate adds up (SUM, AVG, COUNT, COUNT(*)): the source M whose row settles every column in its argument.
2. Which other sources that row settles: those whose whole key (or grouping, or DISTINCT columns) is bound to a literal,
   to a GROUP BY column, or to a column of a source already settled. They add at most one row per M row.
3. A source O that is not settled, and is the many side of a relationship of the plan to a parent P that M's row settles
   (or shares the key of, when P itself is not in the FROM), repeats M's rows: M and O meet in P. That is the warning.

Not a warning, because the rows are not repeated: each child aggregated in a CTE or subquery of its own before the join, a
join on a unique key, EXISTS and IN, DISTINCT in the aggregate, MIN and MAX, a parent with at most one row in the other
child, one group per row of the other child. Said to be not judged, with the reason: a condition or a GROUP BY that may
leave one row of the other child (type = 'primary', a period, ROW_NUMBER() = 1, a segment's name), a window, SUM(DISTINCT),
an aggregate divided by a count, and an aggregate over columns of two sources neither of which settles the other.

Pure and deterministic: the query's text and the plan, nothing is run. The words are paths.fan_out's."""
from __future__ import annotations

from . import sql_sums as _s
from .amounts import _one_to_one
from .paths import CLIENT_COLUMNS, _fan_out_why, fan_out as _pivot

FUNCTIONS = ("SUM", "AVG", "COUNT", "COUNT_BIG")
KIND = "meet_in_parent"
RULE = ("Two tables on the many side of the same table meet only in it: joined in one query, every row of the one stands "
        "next to every row of the other that shares the parent row, and SUM, AVG and COUNT read each row once per such pair.")
_RANGE = ("<", ">", "<=", ">=", "<>", "!=")


# ------------------------------------------------------------------ the columns that are equal -----------------------

class _Equal:
    """The block's columns in classes of equal ones (its AND-ed equalities), and which classes are fixed to one value."""

    def __init__(self, b: _s.Block):
        self.up: dict[tuple[int, str], tuple[int, str]] = {}
        self.fixed: set[tuple[int, str]] = set()
        for left, right in b.equal:
            x, y = _one(b, left), _one(b, right)
            if x and y:
                self.up[self.find(_k(*x))] = self.find(_k(*y))
        for ref in b.bound_literal:
            x = _one(b, ref)
            if x:
                self.fixed.add(_k(*x))

    def find(self, k):
        self.up.setdefault(k, k)
        while self.up[k] != k:
            k = self.up[k]
        return k

    def same(self, k) -> list[tuple[int, str]]:
        root = self.find(k)
        return [x for x in list(self.up) if self.find(x) == root]

    def is_fixed(self, k) -> bool:
        return any(x in self.fixed for x in self.same(k))


def _k(s: _s.Source, col: str) -> tuple[int, str]:
    return id(s), col


def _one(b: _s.Block, ref: tuple) -> tuple[_s.Source, str] | None:
    got = _s._resolve(b, ref)
    return got[0] if got and len(got) == 1 else None


# ------------------------------------------------------------------ derived tables -----------------------------------

def _items(d: _s.Block) -> list[tuple[str | None, list[_s.Tok], str | None]]:
    """(name, expression, star): the SELECT's items; star is '' for *, the qualifier for t.*, None for an expression."""
    out = []
    for item in _s._split_commas(d.select):
        if len(item) == 1 and _s._is_op(item[0], "*"):
            out.append((None, [], ""))
            continue
        if len(item) == 3 and _s._is_op(item[2], "*") and _s._is_op(item[1], "."):
            out.append((None, [], item[0].name.lower()))
            continue
        name, expr = None, item
        if len(item) >= 3 and item[-2].word == "AS":
            name, expr = item[-1].name.strip("'").lower(), item[:-2]
        elif len(item) >= 3 and _s._is_op(item[1], "=") and item[0].kind in ("id", "qid", "str"):
            name, expr = item[0].name.strip("'").lower(), item[2:]
        elif (len(item) >= 2 and item[-1].kind in ("id", "qid") and item[-1].word not in _s._KEYWORDS
              and not _s._is_op(item[-2], ".")):
            name, expr = item[-1].name.lower(), item[:-1]
        r = _s._ref(expr)
        out.append((name or (r[-1] if r else None), expr, None))
    return out


def _expression(d: _s.Block, col: str) -> list[_s.Tok] | None:
    """The expression behind the exposed column `col` of the SELECT d; None when no item gives it."""
    items = _items(d)
    hit = next((e for name, e, star in items if star is None and name == col), None)
    if hit is not None:
        return hit
    stars = [q for _, _, q in items if q is not None]
    if not stars:
        return None
    line = d.select[0].line if d.select else None
    if len(stars) == 1 and stars[0]:
        return [_s.Tok("qid", f"[{stars[0]}]", line), _s.Tok("op", ".", line), _s.Tok("qid", f"[{col}]", line)]
    return [_s.Tok("qid", f"[{col}]", line)]


def _shown_as(d: _s.Block, want: tuple[_s.Source, str]) -> str | None:
    """The name the SELECT d gives the column `want` of one of its sources, or None when it leaves it out."""
    for name, expr, star in _items(d):
        if star is None:
            r = _s._ref(expr)
            if r is not None and name and _same(_one(d, r), want):
                return name
        elif star in ("", want[0].alias.lower()):
            return want[1]
    return None


def _same(a, b) -> bool:
    return a is not None and a[0] is b[0] and a[1] == b[1]


def _aggregated(d: _s.Block) -> bool:
    toks = _s._without_subqueries(d.select)
    for i, t in enumerate(toks):
        if t.word in FUNCTIONS + ("MIN", "MAX") and _s._is_op(_s._at(toks, i + 1), "("):
            after = _s._at(toks, _s._close(toks, i + 1) + 1)
            if after is None or after.word != "OVER":
                return True
    return False


def _unique(ctx, s: _s.Source) -> list[str] | None:
    """Exposed columns of `s` that together have one row per value; [] for a source of one row, None when not known."""
    memo = ctx.__dict__.setdefault("_meet_unique", {})                  # nested CTEs would be read again per level
    if id(s) not in memo:
        memo[id(s)] = _unique_columns(ctx, s)
    return memo[id(s)]


def _unique_columns(ctx, s: _s.Source) -> list[str] | None:
    if not s.derived:
        if not s.table:
            return None
        return ctx.key(s.table) or None
    blocks = s._blocks
    if len(blocks) != 1:
        return None
    d = blocks[0]
    if d.group:
        out = []
        for piece in _s._split_commas(d.group):
            r = _s._ref(piece)
            hit = _one(d, r) if r else None
            name = _shown_as(d, hit) if hit else None
            if name is None:
                return None
            out.append(name)
        return out
    if _aggregated(d):
        return []
    if not d.distinct:
        eq = _Equal(d)
        for g in d.sources:
            u = _unique(ctx, g)
            if u is None or len(_settled(ctx, d, eq, g)) != len(d.sources):
                continue
            names = [_shown_as(d, (g, c)) for c in u]
            if all(names):
                return names
        return None
    names = [name for name, _, star in _items(d) if star is None]
    return names if names and len(names) == len(_items(d)) and all(names) else None


def _origin(plan, b: _s.Block, s: _s.Source, col: str) -> tuple[str, str] | None:
    """(table, column) of the plan behind the exposed column `col` of `s`, through plain and grouped derived tables."""
    for _ in range(20):
        if not s.derived:
            return (s.table, col) if s.table and col in (s.columns or {}) else None
        if len(s._blocks) != 1:
            return None
        b = s._blocks[0]
        r = _s._ref(_expression(b, col) or [])
        hit = _one(b, r) if r else None
        if hit is None:
            return None
        s, col = hit
    return None


# ------------------------------------------------------------------ what one row settles ------------------------------

def _settled(ctx, b: _s.Block, eq: _Equal, m: _s.Source) -> set[int]:
    """The ids of the block's sources that give at most one row per row of `m` (m included)."""
    done = {id(m)}
    grown = True
    while grown:
        grown = False
        for s in b.sources:
            if id(s) in done:
                continue
            u = _unique(ctx, s)
            if u is not None and all(eq.is_fixed(_k(s, c)) or any(i in done for i, _ in eq.same(_k(s, c))) for c in u):
                done.add(id(s))
                grown = True
    return done


def _pieces(toks: list[_s.Tok]) -> list[list[_s.Tok]]:
    """The conditions AND-ed together at the top of a WHERE or an ON (BETWEEN's own AND is not one)."""
    while len(toks) >= 2 and _s._is_op(toks[0], "(") and _s._close(toks, 0) == len(toks) - 1:
        toks = toks[1:-1]
    if any(t.word == "OR" for _, t in _s._top(toks)):
        return [toks]
    out, start, between = [], 0, False
    for i, t in _s._top(toks):
        if t.word == "BETWEEN":
            between = True
        elif t.word == "AND" and between:
            between = False
        elif t.word == "AND":
            out.append(toks[start:i])
            start = i + 1
    out.append(toks[start:])
    if len(out) == 1:
        return [p for p in out if p]
    return [q for p in out if p for q in _pieces(p)]


def _conditions(b: _s.Block) -> list[tuple[_s.Source, str, str]]:
    """(source, column, the condition) for every condition that may leave one row of the source where there were many: an
    equality with a value, a period, IS NULL, anything with OR or with two sources. A plain comparison, a list, LIKE or IS
    NOT NULL on one column does not, and the joins' own equalities are read elsewhere."""
    out: list[tuple[_s.Source, str, str]] = []
    ranges: dict[int, dict[str, tuple[_s.Source, str]]] = {}
    for part in [b.parts.get("WHERE", [])] + [toks for _, toks in b.on]:
        for p in _pieces(_s._without_subqueries(part)):
            hits = [h for h in (_one(b, r) for r, _ in _s._refs(p)) if h]
            if not hits:
                continue
            text = _s._shown(p)
            eqs = [i for i, t in _s._top(p) if _s._is_op(t, "=")]
            words = {t.word for _, t in _s._top(p) if t.kind == "id"}
            if len(eqs) == 1 and _s._ref(p[:eqs[0]]) and _s._ref(p[eqs[0] + 1:]):
                if hits[0][0] is not hits[-1][0]:
                    continue                                            # column = column of two sources: a join
            single = len({_k(*h) for h in hits}) == 1 and len(hits) == 1 and not eqs and "OR" not in words
            if single:
                if words & {"LIKE", "BETWEEN"} or ({"IS", "NOT", "NULL"} <= words):
                    continue
                if "IN" in words:
                    if "NOT" in words or sum(1 for t in p if _s._is_op(t, ",")):
                        continue
                elif any(t.kind == "op" and t.text in _RANGE for _, t in _s._top(p)):
                    s, col = hits[0]
                    if not any(t.kind == "op" and t.text in ("<>", "!=") for _, t in _s._top(p)):
                        ranges.setdefault(id(s), {})[col] = (s, text)
                    continue
            out += [(s, col, text) for s, col in hits]
    for cols in ranges.values():
        if len(cols) > 1:                                               # valid_from <= x AND valid_to > x: a period
            text = " AND ".join(t for _, t in cols.values())
            out += [(s, col, text) for col, (s, _) in cols.items()]
    return out


# ------------------------------------------------------------------ M and O meet in P --------------------------------

def _meet(ctx, b: _s.Block, eq: _Equal, m_table: str | None, m: _s.Source, done: set[int], own: set[int],
          o: _s.Source) -> dict | None:
    """How `o` (not settled by m) hangs under a parent that m's row settles: {parent, columns, relationships, link}, or
    {"below": True} when that parent is the table being added up or one of its own lines (`own`), or None."""
    plan = ctx.plan
    exposed = {c for i, c in eq.up if i == id(o)}
    behind = {c: _origin(plan, b, o, c) for c in sorted(exposed)}
    best = None
    for s in b.sources:
        if id(s) not in done:
            continue
        link = {}                                                       # o's column -> the columns behind s's equal ones
        for c in behind:
            for i, sc in eq.same(_k(o, c)):
                if i == id(s):
                    link.setdefault(c, set()).add(_origin(plan, b, s, sc))
        for r in plan.relationships:
            if r.source == r.target or r.target not in plan.keys or _one_to_one(plan, r):
                continue
            pairs = list(zip([c.lower() for c in r.source_cols], [c.lower() for c in r.target_cols]))
            mine = {c: t for c in link for sc, t in pairs if behind[c] == (r.source, sc)}
            if set(mine.values()) != {t for _, t in pairs}:
                continue
            if all((r.target, t) in link[c] for c, t in mine.items()):
                if id(s) in own or (s is m and m_table == r.target):
                    return {"below": True}
                found = {"parent": r.target, "r": r, "other": None, "columns": set(mine), "in_from": True}
                if best is None or not best["in_from"]:
                    best = found
                continue
            for r2 in plan.relationships:                               # both carry the parent's key; it is not read here
                if r2.target != r.target or r2.source == r2.target:
                    continue
                to = {t.lower(): c.lower() for c, t in zip(r2.source_cols, r2.target_cols)}
                if set(to) == {t for _, t in pairs} and all((r2.source, to[t]) in link[c] for c, t in mine.items()):
                    if best is None:
                        best = {"parent": r.target, "r": r, "other": r2, "columns": set(mine), "in_from": False}
                    break
    return best


def _rel(r) -> dict:
    return {"relationship": f"{r.source}.{'+'.join(r.source_cols)} → {r.target}.{'+'.join(r.target_cols)}", "rule": r.rule}


def _table_of(plan, s: _s.Source) -> str:
    return s.table or s.alias


def _under(plan, b: _s.Block, s: _s.Source, refs: list[tuple]) -> tuple[_s.Block, list[tuple]] | None:
    """One level down: a plain derived table `s` whose columns `refs` are read: its block, and the references behind."""
    if not s.derived or s.table is not None or len(s._blocks) != 1:
        return None
    d = s._blocks[0]
    if d.group or _aggregated(d):
        return None                                                     # its own aggregates are judged in its own block
    down = []
    for r in refs:
        e = _expression(d, r[-1])
        if e is None:
            return None
        down += [x for x, _ in _s._refs(_s._without_subqueries(e))]
    return d, down


def _totals_too(b: _s.Block) -> bool:
    return any(t.word in ("ROLLUP", "CUBE", "GROUPING") for t in b.group)


def _groups(b: _s.Block) -> list[tuple]:
    """The plain columns of the GROUP BY; none when it also makes totals over them (ROLLUP, CUBE, GROUPING SETS)."""
    if _totals_too(b):
        return []
    out = []
    for r in filter(None, (_s._ref(p) for p in _s._split_commas(b.group))):
        if len(r) == 1 and _one(b, r) is None:                          # Spark SQL: GROUP BY a name of the SELECT
            r = next((_s._ref(e) for name, e, star in _items(b) if star is None and name == r[0]), None) or r
        out.append(r)
    return out


def _judge(ctx, b: _s.Block, refs: list[tuple], held: dict, depth: int = 0) -> dict:
    """What repeats the rows an aggregate over the references `refs` of block b reads:
    {"m": label, "found": [...], "maybe": [...], "loose": [...], "below": bool, "why_not": str | None, "o": {ids}}.
    `held` is what the queries outside b fix: {"fixed": [refs], "narrow": [(ref, text)], "whole": reason | None}."""
    out = {"m": None, "found": [], "maybe": [], "loose": [], "below": False, "why_not": None, "ids": set()}
    plan = ctx.plan
    eq = _Equal(b)
    for r in list(held["fixed"]) + _groups(b):
        hit = _one(b, r)
        if hit:
            eq.fixed.add(_k(*hit))
    narrow = _conditions(b) + [(*hit, text) for r, text in held["narrow"] if (hit := _one(b, r))]
    for piece in ([] if _totals_too(b) else _s._split_commas(b.group)):   # a group per value of a column of the other child
        for r, _ in _s._refs(_s._without_subqueries(piece)):
            hit = _one(b, r)
            if hit:
                narrow.append((*hit, f"GROUP BY {_s._shown(piece)}"))
    hits = [_one(b, r) for r in refs]
    if any(h is None for h in hits):
        return out
    used = {id(h[0]) for h in hits}
    settled = {id(s): _settled(ctx, b, eq, s) for s in b.sources}
    everything = {id(s) for s in b.sources}
    if used:
        # the most detailed source read settles the others; a price times a quantity is the quantity's row
        ms = [s for s in b.sources if id(s) in used and used <= settled[id(s)]]
        if not ms:
            if any(_judge(ctx, b, [r], held, depth)["found"] for r in refs):
                out["why_not"] = "it combines columns of tables that repeat each other's rows"
            return out
        ms = ms[:1]
    else:                                                               # COUNT(*): the rows themselves
        ms = [s for s in b.sources if settled[id(s)] == everything]
        whole = bool(ms)
        ms = ms[:1] if whole else [s for s in b.sources
                                   if not any(id(s) in settled[id(x)] and id(x) not in settled[id(s)] for x in b.sources)]
    for m in ms:
        got = _around(ctx, b, eq, m, settled, narrow, [h[1] for h in hits if h[0] is m], refs, held, depth)
        for k in ("found", "maybe", "loose"):
            out[k] += got[k]
        out["ids"] |= got["ids"]
        out["below"] |= got["below"]
        out["m"] = out["m"] or got["m"]
        if got["found"] or got["maybe"] or (got["loose"] and not used):
            break                                                       # COUNT(*): the pair is said once, from one side
    return out


def _one_row_each(ctx, b: _s.Block, eq: _Equal, m: _s.Source, done: set[int], items: list[list[_s.Tok]]) -> bool:
    """The SELECT DISTINCT of block b keeps every row of `m` once: it returns m's whole key, and nothing that differs
    between the repeated rows (a column of a source m does not settle, unless the query outside groups by it)."""
    key = _unique(ctx, m)
    if not key:
        return False
    out = {(id(h[0]), h[1]) for h in (_one(b, r) for r in map(_s._ref, items) if r) if h}
    if not all(any(k in out for k in eq.same(_k(m, c))) for c in key):
        return False
    for e in items:
        for r, _ in _s._refs(e):
            hit = _one(b, r)
            if hit is None or not (id(hit[0]) in done or eq.is_fixed(_k(*hit)) or any(i in done for i, _ in eq.same(_k(*hit)))):
                return False
    return True


def _around(ctx, b, eq, m, settled, narrow, cols, refs, held, depth) -> dict:
    plan = ctx.plan
    out = {"m": _table_of(plan, m), "found": [], "maybe": [], "loose": [], "below": False, "ids": set()}
    done = settled[id(m)]
    if held.get("distinct") and _one_row_each(ctx, b, eq, m, done, held["distinct"]):
        return out                                                      # SELECT DISTINCT key, amount: each m row once
    inner = _under(plan, b, m, [(c,) for c in dict.fromkeys(cols)]) if depth < 20 else None
    if inner:                                                           # through a CTE that joins several tables
        d, down = inner
        def below(r):                                                   # an outer reference to m -> those behind it
            hit = _one(b, r)
            e = _expression(d, hit[1]) if hit and hit[0] is m else None
            return e or []
        whole = held["whole"]
        if d.distinct or d.top:
            whole = whole or f"it is read through {m.alias}, a SELECT with {'DISTINCT' if d.distinct else 'TOP'}"
        fixed, thin = [], []
        for r in list(held["fixed"]) + _groups(b):
            e = below(r)
            if _s._ref(e):
                fixed.append(_s._ref(e))
        for s, col, text in narrow + [(s, c, "a join on it") for s in b.sources if s is m for i, c in eq.up if i == id(m)]:
            if s is not m:
                continue
            e = _expression(d, col) or []
            if any(t.word == "OVER" for t in e):
                whole = whole or f"{text} keeps some of the rows a window function numbered"
            thin += [(r, text) for r, _ in _s._refs(_s._without_subqueries(e))]
        got = _judge(ctx, d, down, {"fixed": fixed, "narrow": thin, "whole": whole,
                                    "distinct": [e for _, e, star in _items(d) if star is None] if d.distinct and not d.top
                                    and all(star is None for _, _, star in _items(d)) else None}, depth + 1)
        for k in ("found", "maybe"):
            out[k] += [{**x, "through": [m.alias] + x.get("through", [])} for x in got[k]]
        out["ids"] |= got["ids"]
        out["below"] = got["below"]
        out["m"] = got["m"] or out["m"]
    own: set[int] = set()                                               # m's own lines that a literal made one row
    for _ in b.sources:
        own |= {id(s) for s in b.sources if id(s) in done and s is not m and id(s) not in own
                and "below" in (_meet(ctx, b, eq, out["m"], m, own | {id(m)}, own, s) or {})}
    for o in b.sources:
        if id(o) in done:
            continue
        hit = _meet(ctx, b, eq, out["m"], m, done, own, o)
        if hit is None:
            out["loose"].append(o)
            continue
        if "below" in hit:
            out["below"] = True
            continue
        out["ids"].add(id(o))
        e = {"m": out["m"], "m_alias": m.alias, "m_grouped": m.grain == "grouped", "o": hit["r"].source, "o_alias": o.alias, "parent": hit["parent"],
             "key": [c for c in hit["r"].target_cols], "r": hit["r"], "r2": hit["other"], "in_from": hit["in_from"]}
        reason = held["whole"]
        if reason is None:
            extra = [c for i, c in eq.up if i == id(o) and c not in hit["columns"] and c not in CLIENT_COLUMNS
                     and any(j in done for j, _ in eq.same(_k(o, c)))]
            if extra:
                reason = f"{o.alias} is also joined on {', '.join(sorted(extra))}, which may leave one row of it"
        if reason is None:
            near = settled[id(o)] - done                                # o and what its row settles (a bridge's other end)
            thin = next((text for s, col, text in narrow if id(s) in near and col not in (hit["columns"] if s is o else ())
                         and not any(j in done for j, _ in eq.same(_k(s, col)))), None)
            if thin:
                reason = f"{thin} may leave one row of {hit['r'].source} per {hit['parent']} row"
        (out["maybe"] if reason else out["found"]).append({**e, "reason": reason} if reason else e)
    return out


# ------------------------------------------------------------------ the answer ----------------------------------------

def _aggregates(b: _s.Block) -> list[dict]:
    out = []
    for part in (b.select, b.parts.get("HAVING", []), b.parts.get("ORDER", [])):
        for item in _s._split_commas(_s._without_subqueries(part)):
            divided = any(_s._is_op(t, "/") for t in item) and any(t.word in ("COUNT", "COUNT_BIG") for t in item)
            for i, t in enumerate(item):
                if t.word not in FUNCTIONS or not _s._is_op(_s._at(item, i + 1), "("):
                    continue
                j = _s._close(item, i + 1)
                arg = item[i + 2:j]
                distinct = bool(arg) and arg[0].word == "DISTINCT"
                if arg and arg[0].word in ("ALL", "DISTINCT"):
                    arg = arg[1:]
                after = _s._at(item, j + 1)
                why = None
                if after is not None and after.word == "OVER":
                    why = "a window (OVER) over it is not read"
                elif after is not None and after.word == "FILTER":
                    why = "its FILTER is not read"
                elif distinct:
                    why = "DISTINCT counts equal values once, also when they are on different rows"
                elif divided:
                    why = "it is divided by a count, or is that count"
                out.append({"fn": "COUNT" if t.word == "COUNT_BIG" else t.word, "text": _s._shown(item[i:j + 1]), "line": t.line,
                            "arg": arg, "skip": distinct and t.word != "SUM", "why_not": why})
    return out


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:]


def _warning(a: dict, f: dict) -> dict:
    m, o, p = f["m"], f["o"], f["parent"]
    if m == o:                                                          # the same table twice
        m, o = f"{m} ({f['m_alias']})", f"{o} ({f['o_alias']})"
    elif f["m_grouped"]:                                                # one row per group of m, read from a CTE
        m = f"{m} ({f['m_alias']}, grouped)"
    tables = [m, p, o]
    pivot = _pivot(tables, [{"direction": "many-to-one"}, {"direction": "one-to-many"}])
    key = "+".join(f["key"])
    if a["rows"]:
        what = (f"{a['text']} counts every pair of {'an' if m[:1].lower() in 'aeiou' else 'a'} {m} row and "
                f"{'an' if o[:1].lower() in 'aeiou' else 'a'} {o} row of the same {p} row, not the rows of either table")
    elif a["fn"] == "AVG":
        what = f"AVG weights each {m} row by the number of {o} rows of the same {p} row"
    else:
        what = (f"{a['fn']} reads each {m} row once per {o} row of the same {p} row, so a "
                f"{'total' if a['fn'] == 'SUM' else 'count'} of {m} comes out too large as soon as one {p} row has two {o} rows")
    rels = ([_rel(f["r2"])] if f["r2"] is not None else []) + [_rel(f["r"])]
    e = {"kind": KIND, "aggregate": a["text"], "line": a["line"], "children": [m, o], "parent": p, "shared_key": f"{p}.{key}",
         "repeated": m, "repeated_per": o, "relationships": rels, "why": _fan_out_why(m, o, pivot),
         "warning": f"In this query {m} and {o} meet only in {p} (on {p}.{key}): {_fan_out_why(m, o, pivot)}. {_cap(what)}",
         "do_instead": (f"Aggregate {f['m']} per {p}.{key} in a subquery or CTE of its own, do the same with {f['o']}, and join the two "
                        f"results on {key}: then each has one row per {p} row. If {o} is only there as a filter, use EXISTS "
                        "instead of the join.")}
    if not f["in_from"]:
        e["parent_not_in_query"] = f"{p} is not in this FROM; the two are joined directly on its key"
    if f.get("through"):
        e["through"] = f"the CTE or derived table {', '.join(f['through'])}"
    return e


def _at_most_one_counted(counts: dict | None, parent: str, other: str) -> bool:
    """validate_plan counted the other child's rows per parent row in this call, and no parent row has two."""
    for f in ((counts or {}).get("amount_levels") or {}).get("findings") or []:
        per = f.get("rows_per_header")
        if (str(f.get("header", "")).lower(), str(f.get("line", "")).lower()) == (parent.lower(), other.lower()):
            return isinstance(per, dict) and per.get("max_lines") is not None and per["max_lines"] <= 1
    return False


def read(ctx, b: _s.Block, counts: dict | None = None) -> dict:
    """One SELECT block: {"warnings": [...], "unread": [...], "loose": [...], "judged": {(text, line, id(source))}, "repeats" and "maybe": the other
    tables of the warnings and of what is not judged}. `loose` is what neither a key nor a relationship explains; query_check says it when nothing else is said about it."""
    out = {"warnings": [], "unread": [], "loose": [], "judged": set(), "repeats": [], "maybe": []}
    for a in _aggregates(b):
        if a["skip"]:
            continue
        refs = [r for r, _ in _s._refs(a["arg"])]
        a["rows"] = not refs
        got = _judge(ctx, b, refs, {"fixed": [], "narrow": [], "whole": None})
        say = lambda why: out["unread"].append({"reason": f"{a['text']}: {why}; not judged", "line": a["line"]})  # noqa: E731
        if got["why_not"]:
            say(got["why_not"])
        for f in got["found"] + got["maybe"]:
            meet = f"{f['m']} and {f['o']} meet only in {f['parent']}, which can repeat rows"
            if a["why_not"] or f.get("reason"):
                out["maybe"].append(f["o"])
                say(f"{meet}, but {a['why_not'] or f['reason']}")
            elif _at_most_one_counted(counts, f["parent"], f["o"]):
                say(f"{meet}, but no {f['parent']} row has two {f['o']} rows in this call's counts, so nothing is repeated in "
                    "today's rows")
            else:
                out["repeats"].append(f["o"])
                out["warnings"].append(_warning(a, f))
        out["judged"] |= {(a["text"], a["line"], i) for i in got["ids"]}
        if got["loose"] and not (got["found"] or got["maybe"] or got["below"] or a["why_not"]):
            for o in got["loose"]:
                if not o.derived and o.table is None or got["m"] not in ctx.plan.schema:
                    continue                                            # a table the plan does not know: said in its own list
                out["loose"].append({"text": a["text"], "line": a["line"], "source": o, "m": got["m"]})
    return out
