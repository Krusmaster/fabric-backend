"""EVID1 (1 January 2027): how the tables are used together, as evidence for a link; and one evidence trail per link.

A link between two tables is proposed from names, types, packs and cards (infer.py, graphs.py, cross_links.py) and then
counted in the rows (evidence.py). A system also shows how its tables belong together by how they are USED: a view that
joins A to B on certain columns is an observation that somebody already relies on that link, whatever the columns are
called. This module reads those joins and puts them next to what was already known. Behind the operator switch
KRUSGRAPH_LINK_EVIDENCE, off by default: with it off no function here is called and every answer is as before.

What is read: the view definitions on the connection the caller already has (sql_sums.read: one read-only query on
sys.sql_modules, or INFORMATION_SCHEMA.VIEWS), and, through observe(texts=...), SQL text a caller hands in. Never query
history, never a notebook, never a report. The text is data: it is parsed, never run, and no part of it is put into a
statement. Nothing of it is returned but names of views, tables, columns and functions, and line numbers: no literal,
no comment, no SQL.

The parser is the one already here (sql_sums.py's tokens and SELECT blocks, query_check.py's CTEs); no second one. On
top of it this module follows a column to the table it comes from: through an alias, a derived table, a CTE, a UNION
whose branches agree, and a view that reads another view (MAX_DEPTH levels). It reads the join conditions again, because
sql_sums keeps only `column = column`: here `CAST(a.x AS int) = b.y` is a join through a conversion, and a condition
on one table beside the join (`AND c.typ = ?`) is kept as "the join comes with a condition".

What is not read is counted and named, never skipped in silence: a definition that is not available, too long, cut
off, or written in a way the parser does not read (PIVOT, APPLY, a table function, dynamic SQL, a template), a join
condition with OR, a join to a table outside the plan, a column that is computed, and the views not reached within
MAX_VIEWS, MAX_CHARS and SECONDS.

An observed join is a candidate, never a link: suggest_relationships counts it in the rows with the counting that is
already there (evidence.key_sql, inclusion_sql, relationship_sql; propose.recount_sql when the view joins through a
conversion), says plainly when use and rows disagree, and a person decides. No score and no percentage is made up here.

    on()                                   -> the switch
    observe(plan, rows, ...)               -> what the views join: observations, and what could not be read
    links(plan, reading)                   -> the observations as links, each set against the plan
    suggest(plan, execute, out, check)     -> the `link_evidence` part of suggest_relationships; a trail per candidate
    validate(plan, execute, checks, ...)   -> the `link_evidence` part of validate_plan: a trail per link of the plan
    trail(...)                             -> one evidence trail, the same shape for every source
"""
from __future__ import annotations

import os
import time

from . import query_check as _qc
from . import sql_sums as _s
from .infer import Plan

ENV = "KRUSGRAPH_LINK_EVIDENCE"
_ON = {"1", "true", "yes", "on"}

MAX_VIEWS = 400              # definitions parsed in one call; the rest are counted as not reached
MAX_CHARS = 200_000          # characters in one definition; a longer one is not read
MAX_TOKENS = 60_000          # tokens in one definition
MAX_DEPTH = 32               # a view that reads a view that reads a view ...; deeper than this is not followed
SECONDS = 5.0                # parsing time for one call; the views after that are counted as not reached
MAX_LISTED = 50              # entries per list in an answer; the counts are always complete
MAX_COUNTED = 25             # observed candidates counted in the rows in one call (at most four statements each)
MAX_ANSWER = 40_000          # characters of trails and candidates in one answer; what is over is listed by name only
FEW_VALUES = 10              # fewer distinct values than this: a full match can be a coincidence (graphs.EVIDENCE_DISTINCT)

_AGGREGATES = {"SUM", "COUNT", "COUNT_BIG", "MIN", "MAX", "AVG", "STRING_AGG", "STDEV", "VAR", "ROW_NUMBER", "RANK",
               "DENSE_RANK", "LAG", "LEAD", "FIRST_VALUE", "LAST_VALUE", "NTILE"}
NOT_READ_HERE = ("Only view definitions are read. Not read: query history, stored procedures, notebooks, reports, "
                 "semantic models and the code of applications, so a join that only lives there is not seen.")
NOTE = ("An observed join says that somebody wrote a view that relies on it, not that it is right: the count and a "
        "person decide. Nothing is applied. No literal, comment or SQL text of a view is in this answer.")


def on(environ=None) -> bool:
    return (environ if environ is not None else os.environ).get(ENV, "").strip().lower() in _ON


# ------------------------------------------------------------------ which table a name is -----------------------------

class _Ctx(_s._Ctx):
    """sql_sums' context for a plan over one or several schemas: `erp.auftrag` is the plan's table of that schema, a
    bare name resolves in the view's own schema and then in dbo, as T-SQL does, and a three-part name may be another
    database, so it is not taken for a table of the plan."""

    def __init__(self, plan: Plan, view_schema: str, views: dict):
        super().__init__(plan, view_schema)
        from . import multi_schema
        whole = plan.schema.schema
        self.multi = multi_schema.is_multi(whole)
        self.by: dict[tuple[str, str], str] = {}
        for t in plan.schema:
            sch, name = multi_schema.split(whole, t.name) if self.multi else (whole, t.name)
            self.by[(str(sch).lower(), str(name).lower())] = t.name
        self.views = views
        self.names: dict[str, list[str]] = {}
        for (sch, name), full in self.by.items():
            self.names.setdefault(name, []).append(full)

    def _where(self, parts: list[str]) -> list[tuple[str, str]]:
        if not parts or not parts[-1] or len(parts) > 2 or (len(parts) == 2 and not parts[0]):
            return []
        name = parts[-1].lower()
        if len(parts) == 2:
            return [(parts[0].lower(), name)]
        if self.view_schema:
            return [(self.view_schema, name), ("dbo", name)]
        return [(self.schema, name)] if not self.multi else []

    def table(self, parts: list[str]) -> str | None:
        for key in self._where(parts):
            if key in self.views:
                return None                                             # a view of that name comes first
            if key in self.by:
                return self.by[key]
        if len(parts) == 1 and not self.view_schema and self.multi:     # SQL text without a schema: only when one fits
            hits = self.names.get(parts[0].lower(), [])
            return hits[0] if len(hits) == 1 else None
        return None

    def view(self, parts: list[str]):
        for key in self._where(parts):
            if key in self.views:
                return key
            if key in self.by:
                return None
        return None


class _Origin:
    """Where a column comes from: a column of a table of the plan, and the functions it went through on the way."""
    __slots__ = ("table", "column", "through")

    def __init__(self, table: str, column: str, through: tuple = ()):
        self.table, self.column, self.through = table, column, through

    def __eq__(self, other):
        return isinstance(other, _Origin) and (self.table, self.column, self.through) == (other.table, other.column, other.through)

    def __hash__(self):
        return hash((self.table, self.column, self.through))


def _body(text: str) -> tuple[list, set[str]]:
    """(the tokens of the one SELECT a definition or a SQL text holds with its CTEs put in place, its literals)."""
    if "{{" in text or "{%" in text:
        raise _s.Unreadable("a template ({{ ... }}) that is not rendered here")
    toks = _s.tokens(text)
    literals = {t.text for t in toks if t.kind in ("str", "num")}
    try:
        if len(toks) > MAX_TOKENS:
            raise _s.Unreadable(f"more than {MAX_TOKENS} words and signs in one definition")
        toks = _s._strip_semicolons(toks)
        if not toks:
            raise _s.Unreadable("an empty text", 1)
        if toks[0].word in ("CREATE", "ALTER"):
            toks = _s.view_body(toks)
        for t in toks:
            if _s._is_op(t, ";"):
                raise _s.Unreadable("more than one statement", t.line)
            if t.word in _s._DYNAMIC:
                raise _s.Unreadable(f"dynamic SQL ({t.text})", t.line)
            if t.word in _s._EXTERNAL:
                raise _s.Unreadable(f"{t.text} reads outside the database", t.line)
        if toks[0].word == "WITH":
            toks = _qc._with(toks)
        if toks[0].word != "SELECT":
            raise _s.Unreadable("not a SELECT", toks[0].line)
        for i, t in enumerate(toks):
            nxt = _s._at(toks, i + 1)
            after = nxt.word if nxt is not None else ""
            if t.word in _qc._NOT_READ and _qc._FOLLOWED.get(t.word, after) == after:
                raise _s.Unreadable(_qc._NOT_READ[t.word], t.line)
    except _s.Unreadable as e:
        e.literals = literals
        raise
    return toks, literals


def _clean(reason: str, literals) -> str:
    """A reason with no literal of the text in it (a parser message can name the word it stopped at)."""
    for lit in sorted(literals or (), key=len, reverse=True):
        if lit and lit in reason:
            reason = reason.replace(lit, "?")
    return reason


# ------------------------------------------------------------------ reading ------------------------------------------

class _Reader:
    def __init__(self, plan: Plan, rows, read_with: str | None, texts: dict | None, clock):
        self.plan = plan
        self.clock, self.start = clock, clock()
        self.truncated_at = _s.INFO_LIMIT if read_with == _s.DEFINITIONS_SQL_INFO else None
        self.defs: dict[tuple[str, str], tuple[str, str | None]] = {}     # (schema, name) -> (shown name, definition)
        for schema, name, definition in (_s._row(r) for r in rows or []):
            self.defs[(schema.lower(), name.lower())] = (f"{schema}.{name}" if schema else name, definition)
        self.texts = dict(texts or {})
        self.parsed: dict[tuple[str, str], object] = {}                   # key -> blocks, or an Unreadable
        self.observations: list[dict] = []
        self.unread: list[dict] = []
        self.partly: list[dict] = []
        self.outside: dict[str, int] = {}
        self.described: list = []                                         # sources whose columns are remembered
        self.cut = False                                                  # a chain of views was cut at MAX_DEPTH
        self.counts = {"found": len(self.defs) + len(self.texts), "read": 0, "with_joins": 0, "could_not_be_read": 0,
                       "not_reached": 0, "partly_read": 0}

    # -- one definition -> blocks (remembered; a view read through another view is parsed once)
    def blocks(self, key, stack: tuple = ()):
        if key in self.parsed:
            got = self.parsed[key]
        else:
            shown, definition = self.defs[key]
            try:
                if definition is None:
                    raise _s.Unreadable("the definition is not available (encrypted, or no permission to see it)")
                if len(definition) > MAX_CHARS:
                    raise _s.Unreadable(f"the definition is longer than {MAX_CHARS} characters")
                if self.truncated_at and len(definition) >= self.truncated_at:
                    raise _s.Unreadable(f"INFORMATION_SCHEMA.VIEWS gives the first {self.truncated_at} characters only; "
                                        "the definition may be cut there")
                toks, _ = _body(definition)
                got = _s.parse_query(toks)
            except _s.Unreadable as e:
                e.reason = _clean(e.reason, getattr(e, "literals", None) or _literals(definition))
                got = e
            except (IndexError, KeyError, ValueError, AttributeError, TypeError, RecursionError):
                got = _s.Unreadable("syntax the parser does not read")
            self.parsed[key] = got
        if isinstance(got, _s.Unreadable):
            raise got
        return got

    # -- what the sources of a block are
    def describe(self, ctx: _Ctx, b, depth: int, stack: tuple) -> None:
        for s in b.sources:
            if hasattr(s, "_cols"):
                continue
            s._via, s._outside = None, False
            if s.derived:
                s._cols = self.exposed(ctx, s._blocks, depth, stack)
                s._via = "a CTE or derived table"
            else:
                table = ctx.table(s.parts)
                if table:
                    s.table = table
                    s._cols = {c.name.lower(): _Origin(table, c.name) for c in self.plan.schema[table].columns}
                else:
                    key = ctx.view(s.parts)
                    s._cols = None
                    if key is not None and key not in stack and depth < MAX_DEPTH:
                        try:
                            inner = self.blocks(key, stack)
                            s._cols = self.exposed(_Ctx(self.plan, key[0], self.defs), inner, depth + 1, stack + (key,))
                        except _s.Unreadable:
                            s._cols = None
                        s._via = f"the view {self.defs[key][0]}"
                    elif key is not None:
                        self.cut = self.cut or key not in stack
                        s._via = f"the view {self.defs[key][0]} (not followed: more than {MAX_DEPTH} views deep, or it reads itself)"
                    else:
                        s._outside = True
            s.columns = None if s._cols is None else {k: k for k in s._cols}
            self.described.append(s)

    def exposed(self, ctx: _Ctx, blocks, depth: int, stack: tuple):
        """Exposed column name -> its origin (None when computed); None when the names are not known (a * over an
        unknown table). For a UNION the first branch names the columns, and a column has an origin only when every
        branch gives the same one."""
        maps = [self._exposed_one(ctx, d, depth, stack) for d in blocks]
        if not maps or any(m is None for m in maps):
            return None
        if len(maps) == 1:
            return maps[0]
        lists = [list(m.items()) for m in maps]
        if len({len(x) for x in lists}) != 1:
            return {k: None for k in maps[0]}
        return {k: (v if all(x[i][1] == v for x in lists) else None) for i, (k, v) in enumerate(lists[0])}

    def _exposed_one(self, ctx: _Ctx, d, depth: int, stack: tuple):
        self.describe(ctx, d, depth, stack)
        out: dict[str, _Origin | None] = {}
        for item in _s._split_commas(d.select):
            if _s._is_op(item[-1], "*"):
                if len(item) == 1:
                    srcs = d.sources
                elif len(item) >= 3 and _s._is_op(item[-2], "."):
                    srcs = [s for s in d.sources if s.alias.lower() == item[-3].name.lower()]
                    if not srcs:
                        return None
                else:
                    continue                                            # x * y with no alias: unnamed
                for s in srcs:
                    if s._cols is None:
                        return None
                    out.update(s._cols)
                continue
            alias = None
            if len(item) >= 3 and item[-2].word == "AS":
                alias, item = item[-1].name.strip("'").lower(), item[:-2]
            elif len(item) >= 3 and _s._is_op(item[1], "=") and item[0].kind in ("id", "qid", "str"):
                alias, item = item[0].name.strip("'").lower(), item[2:]
            elif (len(item) >= 2 and item[-1].kind in ("id", "qid") and item[-1].word not in _s._KEYWORDS
                  and not _s._is_op(item[-2], ".")):
                alias, item = item[-1].name.lower(), item[:-1]
            side = _side(item)
            got = self.origin(d, side[1], side[2])[1] if side[0] == "col" else None
            name = alias or (side[1][-1] if side[0] == "col" and not side[2] else None)
            if name is not None:
                out[name] = got
        return out

    def origin(self, b, ref: tuple, through: tuple = (), outer=()):
        """(source, origin) of a column reference in block b; the origin is None when it is not a column of a table of
        the plan. A name the block does not have is looked for in the blocks around it (a subquery's outer reference)."""
        got = _s._resolve(b, ref)
        if not got:
            for scope in reversed(outer):
                hits = [(s, ref[-1]) for s in scope if (s.alias.lower() == ref[-2] if len(ref) >= 2
                                                        else s.columns is not None and ref[-1] in s.columns)]
                if hits:
                    got = hits
                    break
        if not got or len(got) != 1:
            return None, None
        s, col = got[0]
        o = (s._cols or {}).get(col)
        if o is not None and through:
            o = _Origin(o.table, o.column, tuple(sorted(set(o.through) | set(through))))
        return s, o

    # -- the joins of one block
    def joins(self, b, outer, view: str) -> tuple[list[dict], int]:
        conds = [(cond, "join") for _, cond in b.on] + ([(b.parts["WHERE"], "where")] if b.parts.get("WHERE") else [])
        pairs: dict[tuple[int, int], dict] = {}
        held: dict[int, dict[str, set]] = {}                              # source -> {"join": {columns}, "where": {columns}}
        skipped = 0
        order = {id(s): i for i, s in enumerate(b.sources)}
        for toks, where in conds:
            pieces = _pieces(_s._without_subqueries(toks))
            if pieces is None:
                if where == "join" or any(not j for _, j in b.joins[1:]):
                    self._part(view, "a join condition with OR", toks[0].line if toks else None)
                continue
            for p in pieces:
                eq = [k for k, t in _s._top(p) if _s._is_op(t, "=")]
                left = _side(p[:eq[0]]) if len(eq) == 1 else ("expr",)
                right = _side(p[eq[0] + 1:]) if len(eq) == 1 else ("expr",)
                if left[0] == "col" and right[0] == "col":
                    (sa, oa), (sb, ob) = self.origin(b, left[1], left[2], outer), self.origin(b, right[1], right[2], outer)
                    if sa is None or sb is None or sa is sb:
                        continue                                        # a name that is not a column here, or one table with itself
                    if oa is None or ob is None:
                        skipped += 1
                        for s, o in ((sa, oa), (sb, ob)):
                            if o is None and getattr(s, "_outside", False):
                                name = ".".join(x for x in s.parts if x)
                                self.outside[name] = self.outside.get(name, 0) + 1
                        continue
                    if order.get(id(sa), 0) > order.get(id(sb), 0):
                        sa, oa, sb, ob = sb, ob, sa, oa
                    e = pairs.setdefault((id(sa), id(sb)), {"a": sa, "b": sb, "eq": [], "line": p[0].line})
                    if (oa, ob) not in e["eq"]:
                        e["eq"].append((oa, ob))
                    continue
                one = left if left[0] == "col" and right[0] == "lit" else right if right[0] == "col" and left[0] == "lit" else None
                refs = [one[1]] if one else ([r for r, _ in _s._refs(p) if r[-1].upper() not in _qc._NOT_COLUMNS]
                                             if where == "join" else [])
                for r in refs:
                    s, o = self.origin(b, r, (), outer)
                    if s is not None and o is not None:
                        held.setdefault(id(s), {"join": set(), "where": set()})[where].add(f"{o.table}.{o.column}")
        out = []
        for e in pairs.values():
            sa, sb = e["a"], e["b"]
            tables = {o.table for o, _ in e["eq"]} | {o.table for _, o in e["eq"]}
            ta, tb = {o.table for o, _ in e["eq"]}, {o.table for _, o in e["eq"]}
            if len(ta) != 1 or len(tb) != 1:
                skipped += 1                                            # one alias, columns of several tables: a derived join
                continue
            conv = sorted({f for oa, ob in e["eq"] for f in oa.through + ob.through})
            cond = sorted({c for s in (sa, sb) for w in ("join", "where") for c in held.get(id(s), {}).get(w, ())
                           if c.split(".")[0] != "" and c.rsplit(".", 1)[0] in tables})
            via = sorted({s._via for s in (sa, sb) if s._via})
            out.append({"view": view, "line": e["line"], "a": next(iter(ta)), "b": next(iter(tb)),
                        "pairs": [(oa.column, ob.column) for oa, ob in e["eq"]],
                        **({"conversion": conv} if conv else {}), **({"condition_on": cond} if cond else {}),
                        **({"through": via} if via else {})})
        return out, skipped

    def _part(self, view: str, reason: str, line) -> None:
        self.partly.append({"view": view, "reason": reason, "line": line})

    # -- every definition
    def run(self) -> None:
        items = list(self.defs) + [("", str(n)) for n in self.texts]
        for n, text in self.texts.items():
            self.defs[("", str(n).lower())] = (str(n), text)
        items = list(dict.fromkeys(list(self.defs)))
        for i, key in enumerate(items):
            if i >= MAX_VIEWS or self.clock() - self.start > SECONDS:
                self.counts["not_reached"] = len(items) - i
                break
            shown = self.defs[key][0]
            try:
                blocks = self.blocks(key)
                ctx = _Ctx(self.plan, key[0], self.defs)
                found, skipped = [], 0
                for b, outer in _qc._walk(blocks):
                    self.describe(ctx, b, 0, (key,))
                    got, n = self.joins(b, outer, shown)
                    found += got
                    skipped += n
            except _s.Unreadable as e:
                self.unread.append({"view": shown, "reason": e.reason, "line": e.line})
                self.counts["could_not_be_read"] += 1
                continue
            except (IndexError, KeyError, ValueError, AttributeError, TypeError, RecursionError):
                self.unread.append({"view": shown, "reason": "syntax the parser does not read", "line": None})
                self.counts["could_not_be_read"] += 1
                continue
            if self.cut:                                                # what was cut short here is not remembered for the next view
                for src in self.described:
                    del src._cols
                self.described, self.cut = [], False
            self.counts["read"] += 1
            seen = set()
            for o in found:                                             # a CTE used twice is read twice
                k = (o["a"], o["b"], tuple(o["pairs"]))
                if k not in seen:
                    seen.add(k)
                    self.observations.append(o)
            self.counts["with_joins"] += bool(found)
            if skipped:
                self._part(shown, f"{skipped} join condition(s) on a computed column or on a table outside the plan", None)
        self.counts["partly_read"] = len({p["view"] for p in self.partly})


def _literals(text: str | None) -> set[str]:
    try:
        return {t.text for t in _s.tokens(text or "") if t.kind in ("str", "num")}
    except _s.Unreadable:
        return set()


def _pieces(toks: list) -> list[list] | None:
    """The conditions of an AND chain, each without the parentheses around it; None when an OR joins them."""
    if any(t.word == "OR" for _, t in _s._top(toks)):
        return None
    out, start, between = [], 0, False
    for i, t in _s._top(toks):
        if t.word == "BETWEEN":
            between = True
        elif t.word == "AND":
            if between:
                between = False
                continue
            out.append(toks[start:i])
            start = i + 1
    out.append(toks[start:])
    done = []
    for p in out:
        while len(p) >= 2 and _s._is_op(p[0], "(") and _s._close(p, 0) == len(p) - 1:
            p = p[1:-1]
        if p and any(t.word == "OR" for _, t in _s._top(p)):
            continue                                                    # (a OR b) inside the chain: not taken
        if p:
            done.append(p)
    return done


def _side(toks: list) -> tuple:
    """One side of a comparison, or a SELECT item: ("col", reference, functions it goes through), ("lit",) for a value,
    ("expr",) for anything else (several columns, an aggregate, a subquery)."""
    while len(toks) >= 2 and _s._is_op(toks[0], "(") and _s._close(toks, 0) == len(toks) - 1:
        toks = toks[1:-1]
    r = _s._ref(toks)
    if r:
        return ("col", r, ())
    if not toks or any(t.kind == "sub" or t.word in ("SELECT", "CASE", "OVER") for t in toks):
        return ("expr",)
    refs = [x for x, _ in _s._refs(toks) if x[-1].upper() not in _qc._NOT_COLUMNS]
    funcs = sorted({t.word for i, t in enumerate(toks) if t.kind == "id" and _s._is_op(_s._at(toks, i + 1), "(")})
    if not refs:
        return ("lit",)
    if len(refs) == 1 and not set(funcs) & _AGGREGATES:
        return ("col", refs[0], tuple(funcs) or ("an expression",))
    return ("expr",)


def observe(plan: Plan, rows=None, read_with: str | None = _s.DEFINITIONS_SQL, texts: dict | None = None,
            clock=time.monotonic) -> dict:
    """What the definitions join. `rows`: the rows of the view-definitions query (view schema, view name, definition);
    `texts`: {name: SQL text} a caller hands in (one CREATE VIEW or one SELECT each). No connection, no statement."""
    r = _Reader(plan, rows, read_with, texts, clock)
    r.run()
    return {"observations": r.observations, "views": r.counts, "could_not_be_read": r.unread, "partly_read": r.partly,
            "outside_the_plan": dict(sorted(r.outside.items())), "read": read_with if rows is not None else None}


# ------------------------------------------------------------------ observations -> links -----------------------------

def _lower(cols) -> tuple:
    return tuple(str(c).lower() for c in cols)


def _key_of(plan: Plan, table: str) -> set[str]:
    return set(_lower(plan.keys.get(table, ([], ""))[0]))


def _same(plan_rel, a: str, a_cols, b: str, b_cols) -> bool:
    """The relationship joins a and b on exactly these column pairs, whichever way round."""
    rel = set(zip(_lower(plan_rel.source_cols), _lower(plan_rel.target_cols)))
    if (plan_rel.source, plan_rel.target) == (a, b) and rel == set(zip(_lower(a_cols), _lower(b_cols))):
        return True
    return (plan_rel.source, plan_rel.target) == (b, a) and rel == set(zip(_lower(b_cols), _lower(a_cols)))


def links(plan: Plan, reading: dict) -> list[dict]:
    """Every distinct join the views make, as a link: its two sides, the views that use it, whether the plan already
    has it (`in_plan`: the rule), and which way it points when the plan's keys say so (`source` is the side that
    refers, `target` the side referred to; `direction` says how that was decided)."""
    from . import multi_schema
    grouped: dict[tuple, dict] = {}
    for o in reading["observations"]:
        pairs = sorted(o["pairs"], key=lambda p: (p[0].lower(), p[1].lower()))
        a, b, ac, bc = o["a"], o["b"], [p[0] for p in pairs], [p[1] for p in pairs]
        if (b, _lower(bc)) < (a, _lower(ac)):
            pairs = sorted(((y, x) for x, y in pairs), key=lambda p: (p[0].lower(), p[1].lower()))
            a, b, ac, bc = b, a, [p[0] for p in pairs], [p[1] for p in pairs]
        if a == b and _lower(ac) == _lower(bc):
            continue                                                    # a table joined to itself on the same columns
        e = grouped.setdefault((a, _lower(ac), b, _lower(bc)), {"a": a, "a_cols": ac, "b": b, "b_cols": bc, "used_in": []})
        e["used_in"].append({k: o[k] for k in ("view", "line", "conversion", "condition_on", "through") if k in o})
    out = []
    whole = plan.schema.schema
    for e in grouped.values():
        a, b, ac, bc = e["a"], e["b"], e["a_cols"], e["b_cols"]
        known = next((r for r in list(plan.relationships) + list(plan.extended) if _same(r, a, ac, b, bc)), None)
        a_key, b_key = bool(_key_of(plan, a)) and set(_lower(ac)) == _key_of(plan, a), bool(_key_of(plan, b)) and set(_lower(bc)) == _key_of(plan, b)
        if known is not None:
            flip, direction = known.source != a, f"the plan (rule {known.rule})"
        elif b_key and not a_key:
            flip, direction = False, f"{b}'s key in the plan"
        elif a_key and not b_key:
            flip, direction = True, f"{a}'s key in the plan"
        elif a_key and b_key:
            flip, direction = False, "both sides are the key of their table"
        else:
            flip, direction = False, "not known: neither side is a key in the plan"
        s, sc, t, tc = (b, bc, a, ac) if flip else (a, ac, b, bc)
        link = {"source": s, "source_cols": sc, "target": t, "target_cols": tc, "direction": direction,
                "used_in": sorted(e["used_in"], key=lambda u: (u["view"], u["line"] or 0)),
                "in_plan": known.rule if known is not None else None, "both_keys": a_key and b_key and known is None}
        if multi_schema.is_multi(whole) and not multi_schema.same_part(whole, s, t):
            link["across"] = [multi_schema.part_of(whole, s), multi_schema.part_of(whole, t)]
        out.append(link)
    out.sort(key=lambda x: (x["source"], _lower(x["source_cols"]), x["target"], _lower(x["target_cols"])))
    return out


def _text(source: str, scols, target: str, tcols) -> str:
    return f"{source}.{' + '.join(scols)} -> {target}.{' + '.join(tcols)}"


def _rows_said(counted: dict | None) -> str:
    if not counted or not counted.get("counted"):
        return ""
    n, miss = counted["rows_with_value"], counted["not_found"]
    after = counted.get("after_normalising")
    if miss and after and after["matched"] == n:
        return "; there every row finds a row once the leading zeros are removed"
    return f"; there {miss} of {n} rows find nothing" if miss else f"; there all {n} rows find a row"


def _rivals(link: dict, all_links: list[dict], plan: Plan, named: list[dict] | None = None) -> list[dict]:
    """What competes with a link: another view that joins the same two tables on other columns, and another target for
    the same column (in a view, in the plan, or among the candidates read from names). Each {kind, text, holds}."""
    me = (link["source"], _lower(link["source_cols"]), link["target"], _lower(link["target_cols"]))
    out = []
    for other in all_links:
        you = (other["source"], _lower(other["source_cols"]), other["target"], _lower(other["target_cols"]))
        if you == me or (you[2], you[3], you[0], you[1]) == me:
            continue
        views = ", ".join(dict.fromkeys(u["view"] for u in other["used_in"]))
        counted = other.get("_counted")
        holds = None if not counted or not counted.get("counted") else not counted["not_found"] or bool(
            counted.get("after_normalising") and counted["after_normalising"]["matched"] == counted["rows_with_value"])
        shown = _text(other["source"], other["source_cols"], other["target"], other["target_cols"])
        if {other["source"], other["target"]} == {link["source"], link["target"]}:
            out.append({"kind": "other_columns", "holds": holds, "views": views,
                        "text": f"The view {views} joins the same two tables on other columns: {shown}{_rows_said(counted)}."})
        elif (other["source"], you[1]) == (me[0], me[1]) or (other["target"], you[3]) == (me[0], me[1]):
            out.append({"kind": "other_table", "holds": holds, "views": views,
                        "text": f"The view {views} joins the same column to another table: {shown}{_rows_said(counted)}."})
    for r in plan.relationships:
        if (r.source, _lower(r.source_cols)) == (me[0], me[1]) and (r.target, _lower(r.target_cols)) != (me[2], me[3]):
            out.append({"kind": "plan", "holds": None, "views": "",
                        "text": f"The plan already links this column to another table: {_text(r.source, r.source_cols, r.target, r.target_cols)} (rule {r.rule})."})
    for c in named or []:
        ev = c.get("evidence") or {}
        if (c["source"], _lower(c["source_cols"])) == (me[0], me[1]) and (c["target"], _lower(c["target_cols"])) != (me[2], me[3]) \
                and ev.get("rows_with_value") and ev.get("matched") == ev.get("rows_with_value"):
            out.append({"kind": "names", "holds": True, "views": "",
                        "text": f"The same column fits another table just as well in the rows: {_text(c['source'], c['source_cols'], c['target'], c['target_cols'])}."})
    seen, once = set(), []
    for r in out:
        if r["text"] not in seen:
            seen.add(r["text"])
            once.append(r)
    return once


# ------------------------------------------------------------------ counting, with the counting that is already there ---

def _type(plan: Plan, table: str, col: str) -> str | None:
    return next((c.data_type for c in plan.schema[table].columns if c.name.lower() == col.lower()), None)


def count(plan: Plan, link: dict, execute) -> dict:
    """An observed link counted in the rows: is each side unique, and how many rows of the source side find the target.
    evidence.key_sql, inclusion_sql (one column) or relationship_sql (several); when the view joins through a conversion
    and the stored values do not all match, propose.recount_sql says how many match after trimming, upper case and
    removing leading zeros. Read-only, counts only, at most four statements. The rows decide which way a link the plan does
    not have points: the side that is unique is the one referred to; when both are, the side with more rows; when neither
    is, the side the view puts a condition on."""
    from . import evidence, graphs, propose
    from .dialects import of as dialect_of
    d, schema, n = dialect_of(execute), plan.schema.schema, 0
    s, sc, t, tc = link["source"], link["source_cols"], link["target"], link["target_cols"]
    for a, b in zip(sc, tc):
        if graphs._types_never_match(_type(plan, s, a), _type(plan, t, b)):
            return {"counted": False, "statements": 0,
                    "why": f"{s}.{a} ({_type(plan, s, a)}) and {t}.{b} ({_type(plan, t, b)}) are of types that never compare equal"}

    def key(table, cols):
        row = (list(execute(evidence.key_sql(schema, table, cols, d))) or [{}])[0]
        rows, nulls, distinct = (evidence._int(row.get(k)) for k in ("n", "nulls", "distinct_keys"))
        return {"rows": rows, "nulls": nulls, "distinct": distinct, "unique": bool(rows) and not nulls and distinct == rows}
    try:
        tk, sk = key(t, tc), key(s, sc)
        n += 2
        turned, cond = False, {c.rsplit(".", 1)[0] for u in link["used_in"] for c in u.get("condition_on", [])}
        if link.get("in_plan") is None:
            if sk["unique"] and not tk["unique"]:
                turned = True                                           # only the other side is unique: it is the one referred to
            elif sk["unique"] and tk["unique"] and sk["rows"] > tk["rows"]:
                turned = True                                           # both unique: the side with fewer rows refers to the other
            elif not sk["unique"] and not tk["unique"] and cond == {s}:
                turned = True                                           # neither unique: the side the view puts a condition on
        if turned:
            s, sc, t, tc, tk, sk = t, tc, s, sc, sk, tk
        if len(sc) == 1:
            row = (list(execute(evidence.inclusion_sql(schema, s, sc[0], t, tc[0], d))) or [{}])[0]
            with_value, matched, distinct = (evidence._int(row.get(k)) for k in ("with_value", "matched", "distinct_values"))
        else:
            row = (list(execute(evidence.relationship_sql(schema, s, sc, t, tc, d))) or [{}])[0]
            with_value, distinct = evidence._int(row.get("with_value")), None
            matched = with_value - evidence._int(row.get("orphans"))
        n += 1
        out = {"counted": True, "source": s, "source_cols": sc, "target": t, "target_cols": tc, "turned": turned,
               "rows_with_value": with_value, "matched": matched, "not_found": with_value - matched,
               "distinct_values": distinct, "target_rows": tk["rows"], "target_unique": tk["unique"],
               "target_duplicates": max(0, tk["rows"] - tk["nulls"] - tk["distinct"]), "target_empty": tk["nulls"],
               "source_unique": sk["unique"]}
        if any(u.get("conversion") for u in link["used_in"]) and with_value and matched < with_value:
            row = (list(execute(propose.recount_sql(schema, s, sc, t, tc, d))) or [{}])[0]
            n += 1
            out["after_normalising"] = {"how": "trimmed, upper case, leading zeros removed (the engine's own fixed steps, not the view's expression)",
                                        "matched": evidence._int(row.get("zeros_stripped"))}
        out["statements"] = n
        return out
    except Exception as e:                                              # noqa: BLE001 - a count that fails is said, never guessed
        return {"counted": False, "statements": n, "why": f"the count failed: {evidence.failed_reason(e)}"}


# ------------------------------------------------------------------ the trail ----------------------------------------

def _views_sentence(used: list[dict]) -> str:
    names = list(dict.fromkeys(f"{u['view']} (line {u['line']})" if u.get("line") else u["view"] for u in used))
    more = f" and {len(names) - 5} more" if len(names) > 5 else ""
    n = len({u["view"] for u in used})
    return f"Used in {n} view{'s' if n != 1 else ''}: {', '.join(names[:5])}{more}"


def _examined(reading: dict | None) -> list[str]:
    """What was not looked at, from one reading of the views."""
    if reading is None:
        return ["How the tables are used: no view definition was read in this call."]
    v, out = reading["views"], []
    if reading.get("error"):
        out.append(f"How the tables are used: the view definitions could not be read ({reading['error']}).")
    elif not v["found"]:
        out.append("How the tables are used: the source has no view to read.")
    if v["could_not_be_read"]:
        out.append(f"{v['could_not_be_read']} of {v['found']} view(s) could not be read; they may join these tables "
                   "(could_not_be_read names them).")
    if v["not_reached"]:
        out.append(f"{v['not_reached']} view(s) were not reached within this call's limits.")
    out.append(NOT_READ_HERE)
    return out


def trail(source: str, source_cols, target: str, target_cols, *, basis: list[str] | None = None, used: list[dict] | None = None,
          counted: dict | None = None, rivals: list[dict] | None = None, reading: dict | None = None,
          both_keys: bool = False, not_counted: str | None = None, said: tuple | None = None) -> dict:
    """One evidence trail, the same shape whatever the link rests on: the question, what speaks for it, what speaks
    against it, what was not examined, and the one thing that would settle it. `state` is one of a fixed few words; no
    number in a trail is anything but a count of rows, values or views. `said`: (holds, sentence) of a count another
    part of the answer already made (cross_schema's), used when `counted` is not given."""
    sc, tc = list(source_cols), list(target_cols)
    link = _text(source, sc, target, tc)
    cols, tcols = " + ".join(sc), " + ".join(tc)
    speaks_for, against, unseen = list(basis or []), [], []
    used = used or []
    conv = sorted({f for u in used for f in u.get("conversion", [])})
    cond = sorted({c for u in used for c in u.get("condition_on", [])})
    if used:
        speaks_for.append(_views_sentence(used) + ".")
        via = sorted({x for u in used for x in u.get("through", [])})
        if via:
            speaks_for.append(f"Followed through {', '.join(via)} to the tables' own columns.")
    settle = None
    if counted and counted.get("counted"):
        n, m, miss = counted["rows_with_value"], counted["matched"], counted["not_found"]
        d = counted.get("distinct_values")
        if n and not miss:
            speaks_for.append(f"Counted in the rows: all {n} rows of {source} with a value in {cols} find a row in {target}"
                              + (f" ({d} distinct values)." if d is not None else "."))
        elif n:
            against.append(f"Counted in the rows: {miss} of {n} rows of {source} with a value in {cols} find no row in {target}.")
        else:
            unseen.append(f"{source}.{cols} holds no value in any row, so there was nothing to count.")
        if counted["target_unique"]:
            speaks_for.append(f"{target}.{tcols} is unique in all {counted['target_rows']} rows.")
        elif counted["target_rows"]:
            what = [f"{counted['target_duplicates']} row(s) repeat a value" if counted["target_duplicates"] else "",
                    f"{counted['target_empty']} row(s) are empty" if counted["target_empty"] else ""]
            against.append(f"{target}.{tcols} is not unique ({' and '.join(w for w in what if w)}), so one row of {source} can "
                           "meet several and a sum over the join counts them again.")
        if d is not None and n and not miss and d < FEW_VALUES:
            against.append(f"Only {d} distinct value(s): a full match this small can be a coincidence.")
        after = counted.get("after_normalising")
        if after:
            if after["matched"] == n:
                speaks_for.append(f"After the values are {after['how'].split(' (')[0]}, all {n} rows find a row.")
                unseen.append(f"Whether {target}.{tcols} is still unique once the leading zeros are removed.")
            else:
                against.append(f"After the values are {after['how'].split(' (')[0]}, {n - after['matched']} of {n} rows still find no row.")
    elif said is not None:
        (speaks_for if said[0] else against).append(said[1])
    elif used or basis:
        unseen.append("The rows: " + (not_counted or (counted or {}).get("why") or "this link was not counted in this call") + ".")
    if conv:
        (against if counted and counted.get("counted") and counted["not_found"] else unseen).append(
            f"The view compares the values through {', '.join(conv)}; the count compares them as they are stored.")
    if cond:
        (against if counted and counted.get("counted") and not counted["target_unique"] else unseen).append(
            f"In the view the join comes with a condition on {', '.join(cond)}; the count was made without it.")
    if both_keys:
        against.append("Both sides are the key of their own table: it is the same record in two places, or two numberings "
                       "that happen to overlap. The count cannot tell which.")
    rivals = rivals or []
    against += [r["text"] for r in rivals]
    unseen += _examined(reading)
    ok = bool(counted and counted.get("counted") and counted["rows_with_value"] and not counted["not_found"]
              and counted["target_unique"])
    normal_ok = bool(counted and counted.get("counted") and counted.get("after_normalising")
                     and counted["after_normalising"]["matched"] == counted["rows_with_value"] and counted["target_unique"])
    if said is not None and not (counted and counted.get("counted")):
        ok = bool(said[0])
        state = ("use and rows agree" if ok else "use and rows disagree") if used else \
                ("rows agree, no view uses it" if ok else "rows disagree, no view uses it")
    elif not (counted and counted.get("counted")):
        state = "used, not counted" if used else "named, not counted"
        settle = f"Count it: validate_plan with this link in confirmed counts {source}.{cols} against {target}.{tcols} in the rows."
    elif used and ok:
        state = "use and rows agree"
    elif used and normal_ok:
        state = "use and rows agree after a conversion"
        settle = (f"Store {source}.{cols} and {target}.{tcols} the same way in silver (without the leading zeros), or keep "
                  "the view's conversion in the join; as stored, the link finds nothing.")
    elif used:
        state = "use and rows disagree"
    else:
        state = "rows agree, no view uses it" if ok else "rows disagree, no view uses it"
    views = [r for r in rivals if r["kind"] in ("other_columns", "other_table")]
    if settle is None or (views and state == "use and rows agree"):
        holds = ok or normal_ok
        if cond and counted and counted.get("counted") and not counted["target_unique"]:
            settle = (f"Ask whether {target} holds several lists in one table: if {', '.join(cond)} picks one list, the link "
                      "holds only together with that condition, and the plan needs that list as a table of its own.")
        elif views and used and holds and all(r["holds"] is False for r in views):
            settle = (f"The rows support this join and not the other one ({', '.join(dict.fromkeys(r['views'] for r in views))}): "
                      f"a person who knows {source} says yes, and the other view is worth a look.")
        elif views and used and not holds and any(r["holds"] for r in views):
            settle = (f"The rows support the other join ({', '.join(dict.fromkeys(r['views'] for r in views if r['holds']))}), not "
                      f"this one: ask whoever owns {', '.join(dict.fromkeys(u['view'] for u in used))} what it is for before anyone uses it.")
        elif views and used:
            settle = ("Two views join this differently: ask the people who own them which column carries the link, and "
                      "look at the rows only one of the joins finds.")
        elif views:
            settle = (f"A view joins these tables on other columns ({', '.join(dict.fromkeys(r['views'] for r in views))}): ask its "
                      f"owner whether {cols} is still in use. Do not accept this link on its name.")
        elif counted and counted.get("counted") and counted["not_found"]:
            settle = (f"Look at the {counted['not_found']} rows of {source} that find nothing (sample_rows): old rows, test "
                      "rows, or another numbering?")
        elif said is not None and not ok:
            settle = f"Look at the rows of {source} that find nothing (sample_rows): old rows, test rows, or another numbering?"
        elif both_keys or rivals:
            settle = f"A person who knows {source} says which table {cols} refers to; the rows fit more than one answer."
        elif ok:
            settle = f"A person who knows {source} says yes; then pass the `confirmed` entry to plan_backend."
        else:
            settle = f"A person who knows {source} says what {cols} holds."
    return {"link": link, "question": f"Does {cols} in {source} say which row of {target} the row belongs to (through {tcols})?",
            "state": state, "speaks_for": speaks_for, "speaks_against": against, "not_examined": unseen,
            "would_settle_it": settle}


# ------------------------------------------------------------------ the answers --------------------------------------

def _read(plan: Plan, execute) -> dict:
    rows, used, error = _s.read(execute)
    reading = observe(plan, rows if used else [], used)
    reading["read"] = used
    if used is None:
        reading["error"] = error
    return reading


def _head(reading: dict) -> dict:
    v = reading["views"]
    out = {"read": reading.get("read"), "views": v}
    if reading.get("error"):
        out["error"] = reading["error"]
    if reading["could_not_be_read"]:
        out["could_not_be_read"] = reading["could_not_be_read"][:MAX_LISTED]
    if reading["partly_read"]:
        out["partly_read"] = reading["partly_read"][:MAX_LISTED]
    if reading["outside_the_plan"]:
        out["joins_to_tables_outside_the_plan"] = dict(list(reading["outside_the_plan"].items())[:MAX_LISTED])
    return out


def _views_words(reading: dict) -> str:
    v = reading["views"]
    if reading.get("error"):
        return f"the view definitions could not be read: {reading['error']}"
    return (f"{v['read']} of {v['found']} view(s) read, {v['with_joins']} with a join between tables of the plan"
            + (f", {v['could_not_be_read']} could not be read" if v["could_not_be_read"] else "")
            + (f", {v['not_reached']} not reached" if v["not_reached"] else ""))


def _name_basis(c: dict) -> list[str]:
    """What a candidate read from names rests on, in plain words (graphs.candidates' fields)."""
    out = []
    if c.get("name_similarity"):
        out.append(f"The name: {c['source_cols'][0]} reads like {c['target']} ({c.get('name_basis') or 'name'}).")
    elif c["source_cols"][0].lower() == c["target_cols"][0].lower():
        out.append(f"The name: both columns are called {c['target_cols'][0]}.")
    if c.get("type_similarity"):
        out.append(f"The type fits {c['target']}.{c['target_cols'][0]}.")
    return out


def _named_counted(c: dict) -> dict | None:
    """graphs.suggest's `evidence` of a candidate in this module's counted shape; the target is a key of the plan, and
    whether it is unique in the rows is validate_plan's count, not this one's."""
    ev = c.get("evidence")
    if not ev:
        return None
    return {"counted": True, "rows_with_value": ev["rows_with_value"], "matched": ev["matched"],
            "not_found": ev["rows_with_value"] - ev["matched"], "distinct_values": ev["distinct_values"],
            "target_rows": 0, "target_unique": True, "target_duplicates": 0, "target_empty": 0, "_key_not_counted": True}


def suggest(plan: Plan, execute, out: dict, check: int = 15) -> dict:
    """The `link_evidence` part of suggest_relationships, and a `trail` on each of its candidates. Reads the view
    definitions once, counts at most min(check, MAX_COUNTED) observed links the plan does not have, and applies nothing."""
    reading = _read(plan, execute)
    found = links(plan, reading)
    named = out.get("candidates") or []
    by = {(l["source"], _lower(l["source_cols"]), l["target"], _lower(l["target_cols"])): l for l in found}
    new = [l for l in found if l["in_plan"] is None]
    budget, statements, cands, spent = max(0, min(int(check), MAX_COUNTED)), 0, [], 0
    new.sort(key=lambda x: (-len({u["view"] for u in x["used_in"]}), x["source"], x["source_cols"], x["target"]))
    for i, l in enumerate(new):                                         # count first: a trail names what its rivals' rows say
        counted = l["_counted"] = count(plan, l, execute) if i < budget else None
        if counted:
            statements += counted.pop("statements", 0)
            if counted.get("turned"):
                l.update(source=counted["source"], source_cols=counted["source_cols"], target=counted["target"],
                         target_cols=counted["target_cols"], direction="the rows")
            elif counted.get("counted") and not l["direction"].startswith("the plan"):
                l["direction"] = "the rows" if counted["target_unique"] else "not known: neither side is unique in the rows"
            if counted.get("counted") and l["both_keys"]:
                l["both_keys"] = counted["target_unique"] and counted["source_unique"]
    by = {(l["source"], _lower(l["source_cols"]), l["target"], _lower(l["target_cols"])): l for l in found}
    for i, l in enumerate(new):
        counted = l["_counted"]
        name = next((c for c in named if (c["source"], _lower(c["source_cols"]), c["target"], _lower(c["target_cols"]))
                     == (l["source"], _lower(l["source_cols"]), l["target"], _lower(l["target_cols"]))), None)
        t = trail(l["source"], l["source_cols"], l["target"], l["target_cols"], basis=_name_basis(name) if name else None,
                  used=l["used_in"], counted=counted, rivals=_rivals(l, found, plan, named), reading=reading,
                  both_keys=l["both_keys"], not_counted=None if i < budget else f"more than {budget} observed links; raise check")
        e = {"source": l["source"], "source_cols": l["source_cols"], "target": l["target"], "target_cols": l["target_cols"],
             **({"across": l["across"]} if l.get("across") else {}), "direction": l["direction"],
             "used_in": l["used_in"][:MAX_LISTED], "state": t["state"]}
        if counted:
            e["evidence"] = {k: v for k, v in counted.items() if k not in ("source", "source_cols", "target", "target_cols", "turned", "source_unique")}
        if t["state"] == "use and rows agree":
            e["confirmed"] = {"source": l["source"], "source_cols": l["source_cols"], "target": l["target"], "target_cols": l["target_cols"]}
        e["trail"] = t
        cands.append(e)
    rank = {"use and rows agree": 0, "use and rows agree after a conversion": 1, "use and rows disagree": 2, "used, not counted": 3}
    cands.sort(key=lambda e: (rank.get(e["state"], 9), e["source"], e["source_cols"], e["target"]))
    for c in named:                                                     # the candidates read from names: the same trail
        me = by.get((c["source"], _lower(c["source_cols"]), c["target"], _lower(c["target_cols"]))) \
            or by.get((c["target"], _lower(c["target_cols"]), c["source"], _lower(c["source_cols"])))
        probe = {"source": c["source"], "source_cols": c["source_cols"], "target": c["target"], "target_cols": c["target_cols"], "used_in": []}
        counted, rivals = _named_counted(c), _rivals(probe, found, plan, named)
        if not (counted or me or rivals):
            continue                                                    # named only, not counted, no view near it: nothing to add
        t = trail(c["source"], c["source_cols"], c["target"], c["target_cols"], basis=_name_basis(c),
                  used=me["used_in"] if me else None, counted=counted, rivals=rivals, reading=reading,
                  not_counted="not among the candidates counted in this call (check)")
        if counted:                                                     # its key was not counted here: do not say it was
            t["speaks_for"] = [s for s in t["speaks_for"] if "is unique in all" not in s]
            t["not_examined"].insert(0, f"Whether {c['target']}.{c['target_cols'][0]} is unique in the rows: validate_plan counts the key.")
        spent += len(str(t))
        if spent > MAX_ANSWER:
            break
        c["trail"] = t
    shown, more = _fit(cands)
    states: dict[str, int] = {}
    for e in cands:
        states[e["state"]] = states.get(e["state"], 0) + 1
    known = [l for l in found if l["in_plan"] is not None]
    block = {"summary": (f"{_views_words(reading)}; {len(found)} distinct join(s) observed: {len(known)} already in the plan, "
                         f"{len(new)} the plan does not have"
                         + (" (" + ", ".join(f"{n} {s}" for s, n in sorted(states.items(), key=lambda x: rank.get(x[0], 9))) + ")" if states else "")),
             **_head(reading), "counting_statements": statements,
             "counting": "evidence.key_sql for each side, inclusion_sql or relationship_sql for the link, propose.recount_sql after a conversion: at most four per candidate",
             "candidates": shown,
             "already_in_the_plan": [{"link": _text(l["source"], l["source_cols"], l["target"], l["target_cols"]), "rule": l["in_plan"],
                                      "views": len({u["view"] for u in l["used_in"]})} for l in known][:MAX_LISTED],
             "not_read": NOT_READ_HERE, "note": NOTE}
    if more:
        block["more_candidates"] = more
    if more or len(known) > MAX_LISTED:
        block["listed"] = (f"at most {MAX_LISTED} entries per list and about {MAX_ANSWER} characters of trails; what did not fit is "
                           "named under more_candidates with its state; the summary's numbers are complete")
    block["trails"] = ("Every candidate here has a trail. A candidate read from names (candidates, above) has one when it was "
                       "counted or when a view joins its tables.")
    return block


def _fit(entries: list[dict], key: str = "link") -> tuple[list[dict], list[dict]]:
    """The entries that fit in MAX_LISTED and MAX_ANSWER, and the rest by name and state only."""
    shown, size = [], 0
    for e in entries:
        size += len(str(e))
        if len(shown) >= MAX_LISTED or size > MAX_ANSWER:
            break
        shown.append(e)
    rest = [{"link": (e.get("trail") or e)["link"], "state": e["state"]} for e in entries[len(shown):]]
    return shown, rest


def _rule_basis(r) -> list[str]:
    from .evidence_report import _basis
    words = _basis(r.rule, r.note)
    return [words[0].upper() + words[1:] + (f" (rule {r.rule})." if r.rule not in words else ".")]


def _plan_counted(plan: Plan, checks: dict, r) -> dict | None:
    """validate_plan's counts of a relationship of the plan, and of its target key, in this module's counted shape."""
    want = (r.source, _lower(r.source_cols), r.target)
    e = next((x for x in checks.get("relationships") or []
              if (x.get("source"), _lower(x.get("columns") or []), x.get("target")) == want and "rows_with_value" in x), None)
    if e is None:
        return None
    n, orphans = int(e.get("rows_with_value") or 0), int(e.get("orphans") or 0)
    k = next((x for x in checks.get("keys") or [] if x.get("table") == r.target
              and _lower(x.get("columns") or []) == _lower(r.target_cols)), None)
    rows, nulls, distinct = (int((k or {}).get(f) or 0) for f in ("rows", "nulls", "distinct"))
    return {"counted": True, "rows_with_value": n, "matched": n - orphans, "not_found": orphans, "distinct_values": None,
            "target_rows": rows, "target_unique": k is None or (bool(rows) and not nulls and distinct == rows),
            "target_duplicates": max(0, rows - nulls - distinct) if k else 0, "target_empty": nulls, "_key_not_counted": k is None}


def validate(plan: Plan, execute, checks: dict, cross: dict | None = None, same: dict | None = None, keep=None,
             only_open: bool = False) -> dict:
    """The `link_evidence` part of validate_plan: one trail per relationship of the plan this call counted, per link
    between the schemas (cross_schema) and per same-record match (same_across_systems), from the counts the call already
    made. One more read on the connection, the view definitions; no more counting. `only_open`: only the trails with
    something against them (validate_plan's summary detail)."""
    reading = _read(plan, execute)
    found = links(plan, reading)
    by = {(l["source"], _lower(l["source_cols"]), l["target"], _lower(l["target_cols"])): l for l in found}
    trails, total = [], 0
    for r in list(plan.relationships) + list(plan.extended):
        if keep is not None and not (r.source in keep and r.target in keep):
            continue
        me = by.get((r.source, _lower(r.source_cols), r.target, _lower(r.target_cols)))
        counted = _plan_counted(plan, checks, r)
        probe = {"source": r.source, "source_cols": r.source_cols, "target": r.target, "target_cols": r.target_cols, "used_in": []}
        rivals = [x for x in _rivals(probe, found, plan) if x["kind"] != "plan"]
        t = trail(r.source, r.source_cols, r.target, r.target_cols, basis=_rule_basis(r), used=me["used_in"] if me else None,
                  counted=counted, rivals=rivals, reading=reading, not_counted="validate_plan did not reach it in this call (max_items, tables)")
        if counted and counted.get("_key_not_counted"):
            t["speaks_for"] = [s for s in t["speaks_for"] if "is unique in all" not in s]
            t["not_examined"].insert(0, f"Whether {r.target}.{' + '.join(r.target_cols)} is unique: not counted in this call.")
        t["rule"] = r.rule
        total += 1
        if not only_open or t["speaks_against"]:
            trails.append(t)
    for c in (cross or {}).get("candidates") or []:                      # links between the schemas, counted by cross_links
        (s, sc), (t_, tc) = c["from"].rsplit(".", 1), c["to"].rsplit(".", 1)
        me = by.get((s, (sc.lower(),), t_, (tc.lower(),))) or by.get((t_, (tc.lower(),), s, (sc.lower(),)))
        probe = {"source": s, "source_cols": [sc], "target": t_, "target_cols": [tc], "used_in": []}
        t = trail(s, [sc], t_, [tc], basis=[f"Between two systems, by name (rule {c['rule']}): {c['why']}."],
                  used=me["used_in"] if me else None, rivals=_rivals(probe, found, plan), reading=reading,
                  not_counted="named only in this call",
                  said=(c.get("offer") == "accept", f"Counted in the rows (cross_schema): {c['line']}") if c.get("line") else None)
        t["rule"] = c["rule"]
        total += 1
        if not only_open or t["speaks_against"]:
            trails.append(t)
    for m in (same or {}).get("matches") or []:                          # the same record in two systems (cross_match)
        offer = m.get("offer")
        t = {"link": m.get("id") or m["line"].split(":")[0], "question": f"Is it the same {m.get('concept', 'record')} in both systems?",
             "state": {"accept": "rows agree", "finding": "rows disagree", "review": "for a person to review"}.get(offer, "named, not counted"),
             "speaks_for": [m["line"]] if offer == "accept" else [], "speaks_against": ([m["line"]] if offer == "finding" else []) + list(m.get("warnings") or []),
             "not_examined": (["The rows: named by column names only."] if offer == "not_counted" else [])
                             + ["Whether a view joins the two: a match compares the values after a fixed normalisation, which a view's join is not followed through."],
             "would_settle_it": "A person accepts or rejects the match in the Krusgraph item's Decide step.", "rule": "same record"}
        if offer == "review":
            t["not_examined"].insert(0, m["line"])
        total += 1
        if not only_open or t["speaks_against"]:
            trails.append(t)
    trails.sort(key=lambda t: not t["speaks_against"])                  # what has something against it comes first
    shown, more = _fit(trails)
    new = [l for l in found if l["in_plan"] is None]
    block = {"summary": (f"{_views_words(reading)}; {total} link(s) with a trail" + (f", {len(trails)} of them with something "
                         "against them, shown here" if only_open else "")
                         + f"; {len(new)} join(s) in the views that the plan does not have (suggest_relationships counts them)"),
             **_head(reading), "trails": shown,
             "observed_not_in_the_plan": [{"link": _text(l["source"], l["source_cols"], l["target"], l["target_cols"]),
                                           "views": len({u["view"] for u in l["used_in"]})} for l in new][:MAX_LISTED],
             "not_read": NOT_READ_HERE, "note": NOTE}
    if more:
        block["more_trails"] = more
    if more or len(new) > MAX_LISTED:
        block["listed"] = (f"at most {MAX_LISTED} entries per list and about {MAX_ANSWER} characters of trails; what did not fit is "
                           "named under more_trails with its state; tables=[...] gives the trails of a few tables in full")
    return block
