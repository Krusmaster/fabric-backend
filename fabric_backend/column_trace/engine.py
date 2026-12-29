"""What each column is made of, from statements (read.py). By rules only, and in one direction: an answer is given when
SQL's own rules leave no other, and otherwise the reason it is not is.

The rules a reader may want to check:

- A name without a table in front belongs to the one table that can have it. When a table's columns are not known, every
  other table must be known not to have it. A column that one table is known to have is that table's, whatever is not
  known about the others: a name that two tables have is an error in SQL, and the file is taken to run.
- Inside a subquery, a name that the inner table is not known to have may belong to the outer query, and is then not certain.
- SELECT * is spelled out when the table's columns are known. When they are not, a column that a later step asks for is
  followed through it if there is one table it can come from.
- UNION goes by position; its names are the first query's.
- A table that is written several times in one file, procedure or notebook has one state after each statement, and each
  statement reads the state before it. Between files there is no order: additions from several files are all shown; when
  two files make the table from scratch, the trace stops there and says so.
- Names are compared without regard to upper and lower case. A name with fewer parts than another is not taken to be the
  same object; the person is asked.

Only sqlglot's parser is used. Its lineage() was compared (tests/test_collin1_column_trace.py) and is not."""
from __future__ import annotations

import re
from collections import deque
from dataclasses import dataclass, field
from functools import lru_cache

from .read import CHAIN, DEPTH, Piece, Read as Files, line_at, one_line, word

ROLES = ("value", "condition", "partition", "order")
_DATEPARTS = {"year", "yy", "yyyy", "quarter", "qq", "q", "month", "mm", "m", "dayofyear", "dy", "y", "day", "dd", "d", "week", "wk", "ww", "weekday", "dw", "hour", "hh",
              "minute", "mi", "n", "second", "ss", "s", "millisecond", "ms", "microsecond", "mcs", "nanosecond", "ns", "iso_week", "isowk", "isoww"}
_AGG_NAMES = {"checksum_agg", "string_agg", "approx_percentile_cont", "approx_percentile_disc", "stdevp", "varp", "bool_and", "bool_or", "every", "some", "any", "mode", "histogram_numeric",
              "percentile", "regr_count", "bit_xor", "try_sum", "try_avg", "product", "listagg", "grouping_id"}
_GENERATORS = {"explode", "explode_outer", "posexplode", "posexplode_outer", "inline", "inline_outer", "json_tuple", "stack", "parse_url_tuple", "variant_explode", "string_split", "openjson",
               "generate_series", "posexplodeouter", "explodeouter"}
_XML = {"value", "query", "nodes", "exist", "modify"}


@lru_cache(maxsize=65536)
def norm(name: str) -> str:
    return name.casefold()


@dataclass
class Src:
    rel: object
    col: str
    role: str = "value"


@dataclass
class Out:
    """One column of a query, or what one statement writes to a column."""
    name: str | None
    kind: str                            # column, cast, calculated, aggregated, window, constant; "not certain" when only `probs` is known
    text: str = ""
    srcs: list = field(default_factory=list)
    probs: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    st: object = None
    line: int = 0
    through: bool = False                # the column as it was, in the next state of a DataFrame: not a step of its own


# ------------------------------------------------------------------------------------------------ what a query can read

class Local:
    """A CTE, a subquery, or the query of a statement: one branch, or several for UNION."""
    def __init__(self, label: str, st, names: list[str] | None = None):
        self.label, self.st, self.names = label, st, names
        self.branches: list[Branch] = []
        self.recursive = self.busy = False
        self._at: tuple = ()
        self.limit = None                                   # INSERT: how many columns the target takes

    def flats(self):
        got = [b.flat() for b in self.branches]
        return None if not got or any(g is None for g in got) else got

    def at(self, f: list) -> dict[str, list[int]]:
        """Where each name stands, for a query whose columns are all known (f)."""
        key = (id(f[0]), id(self.names))
        if not self._at or self._at[0] != key:
            where: dict[str, list[int]] = {}
            for i, x in enumerate(self.names or [o.name for o in f[0]]):
                where.setdefault(norm(x or f"column {i + 1}"), []).append(i)
            self._at = (key, where)
        return self._at[1]

    def columns(self) -> list[str] | None:
        f = self.flats()
        if f is None:
            return None
        return [n or f"column {i}" for i, n in enumerate(self.names or [o.name for o in f[0]], 1)]

    def has(self, n: str) -> bool | None:
        if self.busy:
            return None
        self.busy = True
        try:
            f = self.flats()
            if f is not None:
                return n in self.at(f)
            if self.names is not None:
                return n in map(norm, self.names)
            return self.branches[0].has(n) if self.branches else None
        finally:
            self.busy = False

    def get(self, n: str) -> list[Out]:
        st, f = self.st, self.flats()
        if f is not None:
            at = self.at(f).get(n, [])
            if len(at) != 1:
                return [st.bad(f"Column {n}", f"{self.label} has {'two columns' if at else 'no column'} with that name")]
            i = at[0]
            return [b[i] if i < len(b) else st.bad(f"Column {n}", f"the queries that UNION puts together in {self.label} have different numbers of columns") for b in f]
        if self.names is not None:
            return [st.bad(f"Column {n}", f"{self.label} names its columns by position, over a SELECT * whose columns are not known", self.need())]
        out = self.branches[0].lookup(n, self) if self.branches else [st.bad(f"Column {n}", f"{self.label} was not read")]
        if len(self.branches) > 1:
            out = out + [st.bad(f"Column {n}", f"the other queries of the UNION in {self.label} match by position, and a SELECT * in it is not known", self.need())]
        return out

    def need(self) -> str:
        """What to add so that the SELECT * can be spelled out."""
        names = list(dict.fromkeys(x for b in self.branches for x in b.unknown()))
        return f"Add the columns of {', '.join(names)}, for example from its CREATE TABLE." if names else ""

    def known(self) -> list[str]:
        """The columns that can be named, also when a SELECT * leaves others open."""
        if self.flats() is not None:
            return self.columns() or []
        if self.names is not None:
            return self.names
        if self.busy or not self.branches:
            return []
        self.busy = True
        try:
            return self.branches[0].known()
        finally:
            self.busy = False


class Star:
    def __init__(self, rels, using=(), without=(), instead=None, text="*", broken=""):
        self.rels, self.using, self.without, self.instead, self.text, self.broken = rels, list(using), set(without), instead or {}, text, broken
        self.through, self.skip = False, set()              # frames.py: a DataFrame's columns as they were; (one side of a join, a column) that is dropped


class Branch:
    def __init__(self, st, line: int):
        self.items, self.st, self.line = [], st, line
        self._flat, self.busy, self.implied, self._passed = 0, False, {}, {}

    def _pass(self, name: str, rels, text: str, through: bool = False) -> Out:
        key = (norm(name), id(rels[0]))
        if key not in self._passed:
            self._passed[key] = Out(name, "column" if len(rels) == 1 else "calculated", text, [Src(r, name) for r in rels], st=self.st, line=self.line, through=through and len(rels) == 1)
        return self._passed[key]

    def flat(self) -> list[Out] | None:
        if self._flat != 0:
            return self._flat
        if self.busy:
            return None
        self.busy = True
        try:
            out = []
            for it in self.items:
                if isinstance(it, Out):
                    out.append(it)
                    continue
                if it.broken:
                    self._flat = None
                    return None
                keys = set()
                for name, rels in it.using:
                    keys.add(norm(name))
                    out.append(self._pass(name, rels, it.text, it.through))
                for rel in it.rels:
                    cols = rel.columns()
                    if cols is None:
                        return None                          # not kept: a recursive CTE is known a moment later
                    for c in cols:
                        n = norm(c)
                        if n in it.instead:
                            out.append(it.instead[n])
                        elif n not in it.without and n not in keys and (id(rel), n) not in it.skip:
                            out.append(self._pass(c, [rel], it.text, it.through))
            self._flat = out
            return out
        finally:
            self.busy = False

    def _from_star(self, it: Star, n: str):
        """(sure, maybe): the tables of this SELECT * that have the column, and those that may."""
        new = next((o for o in it.instead.values() if norm(o.name) == n), None)
        if new is not None:
            return [new], []
        if it.broken or n in it.without or n in it.instead:
            return [], []
        for name, rels in it.using:
            if norm(name) == n:
                return [rels], []
        got = [(r, r.has(n)) for r in it.rels if (id(r), n) not in it.skip]
        return [[r] for r, h in got if h], [[r] for r, h in got if h is None]

    def has(self, n: str) -> bool | None:
        if any(isinstance(i, Out) and i.name and norm(i.name) == n for i in self.items):
            return True
        sure = [self._from_star(i, n) for i in self.items if isinstance(i, Star)]
        return True if any(s for s, _m in sure) else None if any(m for _s, m in sure) or any(isinstance(i, Star) and i.broken for i in self.items) else False

    def lookup(self, n: str, local: Local) -> list[Out]:
        named = [i for i in self.items if isinstance(i, Out) and i.name and norm(i.name) == n]
        if len(named) == 1:
            return named
        if named:
            return [self.st.bad(f"Column {n}", f"{local.label} has two columns with that name")]
        stars = [i for i in self.items if isinstance(i, Star)]
        broken = next((i.broken for i in stars if i.broken), "")
        sure, maybe = [], []
        for it in stars:
            s, m = self._from_star(it, n)
            sure += s
            maybe += m
        pick = sure if sure else maybe
        if len(pick) != 1 or broken and not sure:
            why = broken or (f"it comes through SELECT * in {local.label}, and could be in more than one of the tables there" if pick else f"{local.label} has no such column")
            return [self.st.bad(f"Column {n}", why, local.need())]
        if isinstance(pick[0], Out):
            return [pick[0]]
        spelled = next((c for c in (pick[0][0].columns() or []) if norm(c) == n), None) or self.st.engine.spelling.get(n, n)
        self.implied.setdefault(n, spelled)
        return [self._pass(self.implied[n], pick[0], "*", any(i.through for i in stars))]

    def known(self) -> list[str]:
        names: dict[str, str] = {}
        for it in self.items:
            if isinstance(it, Out):
                got = [it.name] if it.name else []
            else:
                got = [o.name for o in it.instead.values()] + [n for n, _r in it.using]
                for r in it.rels:
                    got += [c for c in (r.known() if isinstance(r, Local) else r.columns() or []) if norm(c) not in it.without and norm(c) not in it.instead and (id(r), norm(c)) not in it.skip]
            for c in got:
                names.setdefault(norm(c), c)
        for n, c in self.implied.items():
            names.setdefault(n, c)
        return list(names.values())

    def unknown(self) -> list[str]:
        out = []
        for it in self.items:
            if isinstance(it, Star):
                for r in it.rels:
                    if r.columns() is None:
                        out += r.branches[0].unknown() if isinstance(r, Local) and r.branches and not r.recursive else [r.label]
        return list(dict.fromkeys(out))


class Opaque:
    """Something in FROM that the rules do not read: every column from it is not certain, with the reason."""
    def __init__(self, st, label: str, why: str):
        self.st, self.label, self.why = st, label, why

    def columns(self):
        return None

    def has(self, n):
        return None

    def get(self, n):
        return [self.st.bad(f"Column {n}", self.why)]


class Read:
    """A table or view read by name. What it is made of depends on where it is read (engine.versions)."""
    def __init__(self, engine, st, obj, label: str, view: bool):
        self.engine, self.st, self.obj, self.label, self.view = engine, st, obj, label, view
        self._v = None

    def versions(self):
        if self._v is None:
            self._v = self.engine.versions(self.obj, self.st, self.view)
        return self._v

    def columns(self):
        given = self.engine.given.get(self.obj.key)
        if given:
            return given
        for v in self.versions()[2]:
            c = v.columns()
            if c is not None:
                return c
        return None

    def has(self, n):
        c = self.columns()
        if c is not None:
            return n in map(norm, c)
        return True if any(v.has(n) for v in self.versions()[0]) else None

    def get(self, n):
        """[Out], or None and a note: the trace ends here."""
        vs, why, _all = self.versions()
        if why:
            return [self.st.bad(f"Column {n} of {self.label}", why[0], why[1])], ""
        if not vs:
            return None, ""
        outs = [o for v in vs for o in v.get(n)]
        if outs:
            return outs, ""
        if any(v.unnamed for v in vs):
            return [self.st.bad(f"Column {n} of {self.label}", "the statement that fills it does not name the columns, and the table's columns are not known", f"Add the columns of {self.label}, for example from its CREATE TABLE.")], ""
        if self.has(n) is False:
            return [self.st.bad(f"Column {n} of {self.label}", "the statements that make it, as they were read, give it no such column")], ""
        return None, "" if all(v.ddl for v in vs) else "no statement that was read writes this column"


class Version:
    """The state of a table after one statement."""
    def __init__(self, obj, st, prev, full: bool):
        self.obj, self.st, self.prev, self.full = obj, st, None if full else prev, full
        self.before = prev
        self._nodes: list[Local] = []
        self.names: list[str] | None = None                 # from CREATE TABLE
        self.filled: set[str] = set()                       # those of them an INSERT without a list skips
        self.ddl = self.unnamed = False
        self.why = ""                                       # the statement that wrote it was not read

    @property
    def nodes(self) -> list[Local]:
        """What the statement writes; worked out when it is first asked for, once every statement is known."""
        self.st.build()
        return self._nodes

    def columns(self):
        if self.names is not None:
            return self.names
        self.st.build()
        if self.why or self.unnamed:
            return None
        if self.full and len(self.nodes) == 1:
            return self.nodes[0].columns()
        return self.prev.columns() if self.prev else None

    def has(self, n):
        c = self.columns()
        if c is not None:
            return n in map(norm, c)
        return True if any(x.has(n) for x in self.nodes) or self.prev and self.prev.has(n) else None

    def get(self, n):
        self.st.build()
        out = [self.st.bad(f"Column {n} of {self.obj.label}", self.why)] if self.why else []
        for node in [] if self.unnamed else self.nodes:
            if node.has(n) is not False:
                out += node.get(n)
        return (self.prev.get(n) if self.prev else []) + out

    def closed(self) -> bool:
        """Whether nothing from before this unit can be left in the table."""
        return self.full or bool(self.prev and self.prev.closed())

    def content(self) -> bool:
        return not self.ddl or bool(self.prev and self.prev.content())


class Obj:
    def __init__(self, key, label: str, temp=None):
        self.key, self.label, self.temp = key, label, temp
        self.by_unit: dict[int, list[Version]] = {}
        self.kind = ""
        self.read_by: list = []


# ------------------------------------------------------------------------------------------------ one statement

class Statement:
    def __init__(self, engine, piece: Piece, number: int, at: int):
        self.engine, self.piece, self.number, self.at = engine, piece, number, at        # at: its place in the unit
        self.what, self.target, self.reads, self.conditions = "", None, [], []
        self.where, self.dialect, self.line = piece.where, piece.dialect if piece.dialect != "python" else "spark", piece.line
        self.use: list[str] = []
        self.later, self.version = None, None               # what build() has left to do, and the state it fills in

    def build(self) -> None:
        """The second half of reading a statement: which column is which. It waits until every statement has said what it
        writes, so that the order of the files does not matter."""
        todo, self.later = self.later, None
        if todo is not None:
            try:
                todo()
            except RecursionError:
                self.bad(self.what, "it is nested too deeply to be read")
                if self.version is not None:
                    self.version.why = f"the statement in {self.where}, line {self.line}, is nested too deeply to be read"
            except Exception as e:                           # noqa: BLE001 - one statement the rules did not foresee must not take the others down
                self.engine.faults.append((self.where, self.line, repr(e)))
                self.bad(self.what, ODD)
                if self.version is not None:
                    self.version.why = f"the statement in {self.where}, line {self.line}, could not be read"

    def bad(self, what: str, why: str, fix: str = "", line: int = 0) -> Out:
        self.engine.files.problem(self.where, line or self.line, what, why, fix)
        return Out(None, "not certain", "", probs=[why], st=self, line=line or self.line)

    def line_of(self, e) -> int:
        sp = _span(e)
        return self.piece.line0 + 1 + line_at(self.piece.text, sp[0]) if sp else self.line

    def code(self, e) -> str:
        sp = _span(e)
        if sp:
            return one_line(self.piece.text[sp[0]:sp[1]], self.dialect)
        return " ".join(e.sql(dialect=self.dialect, comments=False).split())

    def condition(self, inside: str, kind: str, other: str, text: str, e=None) -> None:
        self.conditions.append({"in": inside, "type": kind, "with": other, "text": text, "line": self.line_of(e) if e is not None else self.line})


def _span(e):
    return e.meta.get("sp") if e is not None and e._meta else None


@dataclass
class Source:
    alias: str
    parts: list
    rel: object
    label: str
    shown: bool = True                   # false: a semi or anti join, whose columns do not come out

    def matches(self, q: list[str]) -> bool:
        return q == [norm(self.alias)] if self.alias else q == self.parts[-len(q):]


class Scope:
    def __init__(self, parent=None):
        self.sources: list[Source] = []
        self.parent, self.using, self.natural = parent, {}, False
        self.aliases: dict[str, Out] = {}


class Env:
    """What names mean inside one statement: its CTEs, and the label of the query being read."""
    def __init__(self, st, ctes=None, view=False):
        self.st, self.ctes, self.view = st, dict(ctes or {}), view


# ------------------------------------------------------------------------------------------------ the engine

_PARSERS: dict = {}


def _parser(dialect: str):
    """The dialect's parser, noting where in the text each expression stands."""
    if dialect not in _PARSERS:
        from sqlglot.dialects.dialect import Dialect
        from sqlglot.errors import ErrorLevel
        d = Dialect.get_or_raise(dialect)

        def noting(name):
            base = getattr(d.parser_class, name)

            def method(self, *a, **k):
                start = self._curr
                e = base(self, *a, **k)
                if e is not None and start is not None and self._prev is not None and hasattr(e, "meta"):
                    e.meta["sp"] = (start.start, self._prev.end + 1)
                return e
            return method
        cls = type("Noting", (d.parser_class,), {n: noting(n) for n in ("_parse_expression", "_parse_assignment", "_parse_disjunction")})
        _PARSERS[dialect] = lambda: cls(dialect=d, error_level=ErrorLevel.IMMEDIATE)
    return _PARSERS[dialect]()


ODD = "it is written in a way that these rules do not cover"


class Engine:
    def __init__(self, files: Files, given: dict[tuple, list[str]], same: list):
        self.files, self.objects, self.statements, self.passed = files, {}, [], {}
        self.spelling: dict[str, str] = {}
        self.alias = {tuple(map(norm, a)): tuple(map(norm, b)) for a, b in same}
        self.given = {self.canonical(k): v for k, v in given.items()}
        self.fresh: set = set()                             # (object, unit): emptied, so the next write begins from nothing
        self.use: dict[int, list[str]] = {}
        self.faults: list = []                              # statements that broke a rule instead of being refused by one: for the tests

    # ------------------------------------------------------------------ names and objects
    def canonical(self, key: tuple) -> tuple:
        seen = set()
        while key in self.alias and key not in seen:
            seen.add(key)
            key = self.alias[key]
        return key

    def obj(self, parts: list[str], unit, temp: str = "") -> Obj:
        """The object a name stands for. `temp`: '#' and '@' names and temporary views live in one unit only."""
        if temp:
            key, label = (temp, id(unit), norm(parts[-1])), parts[-1]
        else:
            key, label = self.canonical(tuple(map(norm, parts))), ".".join(parts)
        if key not in self.objects:
            self.objects[key] = Obj(key, label, temp)
        elif not temp and len(parts) == len(key) and not self.objects[key].by_unit and key == tuple(map(norm, parts)):
            pass
        return self.objects[key]

    def table_name(self, t, st) -> tuple[list[str], str]:
        """(parts, temp) of a sqlglot Table."""
        from sqlglot import exp
        parts, temp = [], ""
        for p in t.parts:
            if isinstance(p, exp.Identifier):
                if p.args.get("temporary") or p.args.get("global_"):
                    temp = "" if p.args.get("global_") else "#"
                    parts.append(("##" if p.args.get("global_") else "#") + p.name)
                else:
                    parts.append(p.name)
            elif isinstance(p, exp.Parameter):
                temp = "@"
                parts.append("@" + p.name)
            elif isinstance(p, exp.Dot):
                parts += [x.name for x in p.flatten()] if hasattr(p, "flatten") else [p.sql()]
            else:
                parts.append(p.name or p.sql())
        parts = [p for p in parts if p]
        if not temp and parts and parts[-1].startswith("#") and not parts[-1].startswith("##"):
            temp = "#"
        use = st.use
        if use and not temp:
            if st.dialect == "spark" and len(parts) == 1:
                parts = [*use, *parts]
            elif st.dialect != "spark" and len(parts) == 2:
                parts = [*use[:1], *parts]
        return parts, temp

    def find(self, parts, temp, st) -> Obj:
        if not temp and st.dialect == "spark":
            name = parts[-1:] if len(parts) == 1 or st.use == parts[:-1] else None
            view = self.objects.get(("view", id(st.piece.unit), norm(name[0]))) if name else None
            if view and any(v.st.at < st.at for vs in view.by_unit.values() for v in vs):
                return view
        return self.obj(parts, st.piece.unit, temp)

    def reading(self, obj: Obj, st, view: bool) -> Read:
        r = Read(self, st, obj, obj.label, view)
        st.reads.append(obj)
        obj.read_by.append(st)
        return r

    def versions(self, obj: Obj, st, view: bool):
        """([versions a reader sees], why not | None, [every version that can tell its columns])."""
        unit = id(st.piece.unit)
        finals = {u: v[-1] for u, v in obj.by_unit.items()}
        if not view and unit in obj.by_unit:
            earlier = [v for v in obj.by_unit[unit] if v.st.at < st.at]
            others = [v for u, v in finals.items() if u != unit]
            if earlier:
                mine = earlier[-1]
                return ([mine] if mine.closed() and mine.content() else [mine, *others]), None, [mine, *others]
            if not others:
                return [], (f"it is read before this {'notebook' if 'cell' in st.where else 'file'} writes it, so it holds what an earlier run left: a loop", ""), list(finals.values())
            finals = {u: v for u, v in finals.items() if u != unit}
        vs = list(finals.values())
        scratch = [v for v in vs if v.closed() and v.content()]
        if len(scratch) > 1:
            where = ", ".join(sorted({v.st.where for v in scratch}))
            return [], (f"it is made from scratch in more than one place ({where}), and the files do not say which one runs last", "Open only the files that belong together."), vs
        full = [v for v in vs if v.content()]
        return (full or vs), None, vs

    def write(self, st, obj: Obj, full: bool) -> Version:
        unit = id(st.piece.unit)
        mine = obj.by_unit.setdefault(unit, [])
        fresh = (obj.key, unit) in self.fresh
        self.fresh.discard((obj.key, unit))
        v = Version(obj, st, mine[-1] if mine else None, (full or fresh) and not st.piece.conditional)
        if fresh and not full and v.before:
            v.names, v.filled = _names_of(v.before)
        st.target, st.version = obj, v
        mine.append(v)
        return v

    # ------------------------------------------------------------------ statements
    def run(self) -> None:
        places: dict[int, int] = {}
        for unit in self.files.units:
            for piece in unit.pieces:
                places[id(unit)] = places.get(id(unit), 0) + 1
                st = Statement(self, piece, len(self.statements) + 1, places[id(unit)])
                self.statements.append(st)
                st.use = self.use.get(id(unit), [])
                try:
                    if piece.call is not None:
                        from . import frames
                        frames.statement(self, st)
                    else:
                        self._sql(st)
                except RecursionError:
                    self._unread(st, "it is nested too deeply to be read")
                except Exception as e:                       # noqa: BLE001 - as in Statement.build
                    self.faults.append((st.where, st.line, repr(e)))
                    if st.version is None:
                        self._unread(st, ODD)
                    else:
                        st.bad(st.what, ODD)
                        st.version.why = f"the statement in {st.where}, line {st.line}, could not be read"
        for st in self.statements:
            st.build()

    def _sql(self, st) -> None:
        import logging
        from sqlglot.errors import SqlglotError
        logging.getLogger("sqlglot").setLevel(logging.CRITICAL)
        words = [word(t) for t in st.piece.tokens[:16]]
        if _no_columns(words):
            return self._pass_over(words[0])
        why = _too_deep(st.piece.tokens)
        if why:
            return self._unread(st, why)
        toks = st.piece.tokens
        if words[0] == "CREATE" and "MATERIALIZED" in words:
            toks = _lighter(toks)
        try:
            trees = _parser(st.dialect).parse(toks, st.piece.text)
        except SqlglotError as e:
            less = _lighter(st.piece.tokens)
            try:
                trees = _parser(st.dialect).parse(less, st.piece.text) if len(less) != len(st.piece.tokens) else None
            except Exception:                                # noqa: BLE001 - as below
                trees = None
            if trees and len(trees) == 1 and trees[0] is not None:
                return self.dispatch(st, trees[0])
            err = (getattr(e, "errors", None) or [{}])[0]
            line = err.get("line")
            return self._unread(st, "the parser does not understand it" + (f": it stops at line {st.piece.line0 + line}" if line else ""))
        except Exception:                                    # noqa: BLE001 - a parser's own fault on odd input is one unread statement
            return self._unread(st, "the parser does not understand it")
        tree = trees[0] if len(trees) == 1 else None
        if tree is None:
            return
        self.dispatch(st, tree)

    def dispatch(self, st, tree) -> None:
        from sqlglot import exp
        for c in tree.find_all(exp.Column):
            self.spelling.setdefault(norm(c.name), c.name)
        env = Env(st)
        first = word(st.piece.tokens[0]) if st.piece.tokens else "SELECT"
        if isinstance(tree, exp.Create):
            return self._create(st, tree, env)
        if isinstance(tree, exp.Alter):
            return self._alter(st, tree, env)
        if isinstance(tree, exp.Insert):
            return self._insert(st, tree, env)
        if isinstance(tree, exp.Merge):
            return self._merge(st, tree, env)
        if isinstance(tree, exp.Update):
            return self._update(st, tree, env)
        if isinstance(tree, exp.Query):
            return self._select(st, tree, env)
        if isinstance(tree, exp.Delete):
            st.what = "DELETE"
            obj = self.find(*self.table_name(_target(tree), st), st)
            if tree.args.get("where"):
                st.target = obj
                st.condition(obj.label, "DELETE WHERE", "", st.code(tree.args["where"].this), tree.args["where"].this)
            elif not st.piece.conditional and not tree.args.get("using") and not tree.find(exp.Join) and all(norm(t.name) != "top" for t in tree.args.get("tables") or []):
                self.fresh.add((obj.key, id(st.piece.unit)))
            return None
        if isinstance(tree, (exp.TruncateTable, exp.Drop)):
            st.what = first
            tables = tree.expressions if isinstance(tree, exp.TruncateTable) else tree.args.get("tables") or [tree.this]
            for t in tables:
                if isinstance(t, exp.Table) and not st.piece.conditional:
                    obj = self.find(*self.table_name(t, st), st)
                    self.fresh.add((obj.key, id(st.piece.unit)))
                    if not obj.by_unit and not obj.read_by and obj.key not in self.given:
                        self.objects.pop(obj.key, None)
            return self._pass_over(first)
        if isinstance(tree, exp.Use):
            t = tree.this
            if isinstance(t, exp.Table):
                self.use[id(st.piece.unit)] = [p.name for p in t.parts]
            return self._pass_over("USE")
        if isinstance(tree, exp.Declare):
            for item in tree.expressions:
                if isinstance(item.args.get("kind"), exp.Schema):
                    for name in item.this if isinstance(item.this, list) else [item.this]:
                        v = self.write(st, self.obj(["@" + name.name], st.piece.unit, "@"), True)
                        self._ddl(st, v, item.args["kind"], env)
                        v.obj.kind = "table variable"
            return self._pass_over("DECLARE")
        if first in ("EXEC", "EXECUTE"):
            text = one_line(st.piece.text[st.piece.tokens[0].start:st.piece.tokens[-1].end + 1], st.dialect)
            dynamic = "(" in text[:12] or "sp_executesql" in text.lower()
            return self._unread(st, "SQL that is put together while it runs is not read" if dynamic else "what the procedure does is read where the procedure itself is in the files, not from the call", soft=not dynamic)
        if first in ("INSERT", "MERGE", "UPDATE", "CREATE", "COPY", "BULK", "SELECT", "WITH", "FROM", "REPLACE", "LOAD") or isinstance(tree, exp.Command) and first in ("ALTER",):
            return self._unread(st, "this form is not read")
        return self._pass_over(first)

    def _pass_over(self, word_: str) -> None:
        self.passed[word_] = self.passed.get(word_, 0) + 1

    def _unread(self, st, why: str, soft: bool = False) -> None:
        """The statement goes to "Not read"; a table it seems to write is then not certain from there on."""
        toks = st.piece.tokens
        words = [word(t) for t in toks[:40]]
        head = words[0] if words else ""
        name, full = [], False
        i = 0
        if head in ("INSERT", "MERGE", "UPDATE", "COPY", "CREATE", "ALTER"):
            skip = {"INSERT", "MERGE", "UPDATE", "COPY", "CREATE", "ALTER", "OR", "REPLACE", "INTO", "OVERWRITE", "TABLE", "VIEW", "TEMP", "TEMPORARY", "IF", "NOT", "EXISTS", "EXTERNAL",
                    "MATERIALIZED", "LIVE", "GLOBAL"}
            while i < len(words) and words[i] in skip:
                i += 1
            full = head == "CREATE" and "EXISTS" not in words[:i]
            while i < len(toks) and (toks[i].text == "." or not name or toks[i - 1].text == "."):
                if toks[i].text != ".":
                    if toks[i].text in ("#", "@") and i + 1 < len(toks):
                        name.append(toks[i].text + toks[i + 1].text)
                        i += 1
                    else:
                        name.append(toks[i].text)
                i += 1
            if head in ("CREATE", "ALTER") and not {"TABLE", "VIEW"} & set(words[:i]):
                name = []
        if name and name[-1].upper() in ("WITH", "SET", "FROM", "SELECT", "ON"):
            name = []
        st.what = head
        what = f"{head} {'.'.join(name)}".strip() if name else f"A statement that begins with {head}" if head else "A statement"
        self.files.problem(st.where, st.line, what, why, "")
        if name and re.fullmatch(r"[#@\w][\w .$-]*", name[-1]):
            temp = name[-1][0] if name[-1][0] in "#@" else ""
            v = self.write(st, self.obj(name, st.piece.unit, temp), full)
            v.why = f"the statement in {st.where}, line {st.line}, writes to it and was not read"
            if head != "UPDATE":
                v.obj.kind = v.obj.kind or ("view" if "VIEW" in words[:6] else "table")

    def _create(self, st, tree, env) -> None:
        from sqlglot import exp
        kind = str(tree.args.get("kind") or "").upper()
        if kind not in ("TABLE", "VIEW"):
            if kind == "FUNCTION":
                return self._unread(st, "what a function does inside is not read")
            return self._pass_over("CREATE " + kind)
        schema = tree.this if isinstance(tree.this, exp.Schema) else None
        table = schema.this if schema else tree.this
        parts, temp = self.table_name(table, st)
        props = tree.args.get("properties")
        temporary = bool(props and props.find(exp.TemporaryProperty))
        if kind == "VIEW" and temporary and not (props.find(exp.GlobalProperty)):
            obj = self.obj(parts[-1:], st.piece.unit, "view")
        else:
            if kind == "VIEW" and temporary:
                parts = ["global_temp", parts[-1]]
            obj = self.obj(parts, st.piece.unit, temp)
        obj.label = parts[-1] if temporary and kind == "VIEW" and "global_temp" not in parts else ".".join(parts) if not temp else parts[-1]
        obj.kind = ("temporary view" if temporary else "view") if kind == "VIEW" else "temporary table" if temp else "table"
        q, st.what = tree.args.get("expression"), f"CREATE {kind}" + (" AS SELECT" if kind == "TABLE" and tree.args.get("expression") is not None else "")
        if tree.args.get("clone") or props and props.find(exp.LikeProperty):
            return self._unread(st, "a copy of another table's definition is not read")
        names = [c.name for c in schema.expressions if isinstance(c, (exp.Identifier, exp.ColumnDef, exp.Column))] if schema else None
        if q is None:
            v = self.write(st, obj, not tree.args.get("exists"))
            if kind == "TABLE" and names:
                self._ddl(st, v, schema, env)
            else:
                v.ddl = True
            return None
        env.view = kind == "VIEW" and not temporary
        v = self.write(st, obj, not tree.args.get("exists"))
        st.later = lambda: v._nodes.append(self.query(q, env, None, obj.label, names))
        return None

    def _ddl(self, st, v: Version, schema, env) -> None:
        from sqlglot import exp
        v.ddl, v.names = True, []
        formulas = []
        for c in schema.expressions:
            if not isinstance(c, exp.ColumnDef):
                continue
            v.names.append(c.name)
            kinds = [k.args.get("kind") for k in c.args.get("constraints") or []]
            made = next((k for k in kinds if isinstance(k, exp.ComputedColumnConstraint)), None)
            if made is not None or any(isinstance(k, exp.GeneratedAsIdentityColumnConstraint) for k in kinds) or str(getattr(c.args.get("kind"), "this", "")).endswith(("ROWVERSION", "TIMESTAMP")) and st.dialect == "tsql" and "TIMESTAMP" in str(c.args["kind"].this):
                v.filled.add(norm(c.name))
            if made is not None:
                formulas.append((c.name, made.this))
        if not formulas:
            return

        def build() -> None:
            scope = Scope()
            scope.sources.append(Source("", list(map(norm, v.obj.label.split("."))), self.reading(v.obj, st, True), v.obj.label))
            b = Branch(st, st.line)
            for name, e in formulas:
                b.items.append(self.column(e, scope, env, name))
                b.items[-1].notes.append("computed in the table's definition")
            local = Local(v.obj.label, st)
            local.branches.append(b)
            v._nodes.append(local)
        st.later = build

    def _alter(self, st, tree, env) -> None:
        from sqlglot import exp
        actions = tree.args.get("actions") or []
        kind = str(tree.args.get("kind") or "").upper()
        if kind == "VIEW":
            q = next((a for a in actions if isinstance(a, exp.Query)), None)
            if q is None:
                return self._unread(st, "this form is not read")
            schema = tree.this if isinstance(tree.this, exp.Schema) else None
            obj = self.obj(*[(p, st.piece.unit, t) for p, t in [self.table_name(schema.this if schema else tree.this, st)]][0])
            obj.kind, st.what = "view", "ALTER VIEW"
            env.view = True
            v = self.write(st, obj, True)
            st.later = lambda: v._nodes.append(self.query(q, env, None, obj.label, [c.name for c in schema.expressions] if schema else None))
            return None
        if kind != "TABLE" or not isinstance(tree.this, exp.Table):
            return self._pass_over("ALTER " + kind)
        added = [c for a in actions for c in ([a] if isinstance(a, exp.ColumnDef) else a.expressions if isinstance(a, exp.Schema) else []) if isinstance(c, exp.ColumnDef)]
        dropped = [a for a in actions if isinstance(a, exp.Drop)]
        renamed = [a for a in actions if isinstance(a, (exp.RenameColumn, exp.AlterRename))]
        if renamed or dropped and any(str(a.args.get("kind")).upper() == "COLUMN" for a in dropped):
            return self._unread(st, "a column or a table that gets a new name, or a column that is dropped, is not followed")
        if added:
            st.what = "ALTER TABLE"
            obj = self.find(*self.table_name(tree.this, st), st)
            mine = obj.by_unit.get(id(st.piece.unit))
            names, filled = _names_of(mine[-1]) if mine else (None, set())
            v = self.write(st, obj, False)
            v.ddl, v.filled = True, filled
            v.names = [*names, *(c.name for c in added)] if names is not None else None
            return None
        return self._pass_over("ALTER TABLE")

    def target_columns(self, obj: Obj, st) -> list[str] | None:
        """The columns an INSERT without a column list fills, in order; None when they are not known."""
        given = self.given.get(obj.key)
        unit = id(st.piece.unit)
        mine = [v for v in obj.by_unit.get(unit, []) if v.st.at < st.at][-1:]
        for v in mine + [vs[-1] for u, vs in obj.by_unit.items() if u != unit]:
            names, filled = _names_of(v)
            if names is not None:
                return [n for n in names if norm(n) not in filled]
            if v.columns() is not None:
                return v.columns()
        return given

    def _insert(self, st, tree, env) -> None:
        from sqlglot import exp
        t = tree.this
        listed = [c.name for c in t.expressions] if isinstance(t, exp.Schema) else None
        t = t.this if isinstance(t, exp.Schema) else t
        if not isinstance(t, exp.Table):
            return self._unread(st, "this form is not read")
        parts, temp = self.table_name(t, st)
        obj = self.find(parts, temp, st)
        obj.kind = obj.kind or ("temporary table" if temp else "table")
        over = bool(tree.args.get("overwrite"))
        st.what = "INSERT OVERWRITE" if over else "INSERT"
        q = tree.args.get("expression")
        if q is None or isinstance(q, exp.Command):
            return self._pass_over("INSERT")
        if isinstance(q, exp.Values):
            st.what = "INSERT VALUES"
        part = t.args.get("partition") or tree.args.get("partition")
        v = self.write(st, obj, over and not part)
        st.later = lambda: self._insert_build(st, tree, env, v, q, listed, part)
        return None

    def _insert_build(self, st, tree, env, v, q, listed, part) -> None:
        from sqlglot import exp
        obj = v.obj
        self.with_(tree, env)
        fixed = []
        for e in part.expressions if isinstance(part, exp.Partition) else []:
            if isinstance(e, exp.EQ):
                fixed.append(self.column(e.expression, Scope(), env, e.this.name))
        local = self.query(q, env, None, obj.label, None)
        known = listed
        if listed is None and not tree.args.get("by_name"):
            cols = self.target_columns(obj, st)
            known = [c for c in cols if norm(c) not in {norm(f.name) for f in fixed}] if cols is not None else None
        if tree.args.get("by_name"):
            pass
        elif known is None:
            v.unnamed = True
            v._nodes.append(local)
            self.files.problem(st.where, st.line, f"INSERT into {obj.label}", "it names no columns, and the table's columns are not in the files, so what lands in which column is known by position only",
                               f"Add the columns of {obj.label} in their order, for example from its CREATE TABLE.")
            return None
        else:
            flat = local.flats()
            if flat is not None and any(len(f) != len(known) for f in flat):
                v.why = f"the statement in {st.where}, line {st.line}, gives {len(flat[0])} columns where {len(known)} are expected"
                self.files.problem(st.where, st.line, f"INSERT into {obj.label}", f"it gives {len(flat[0])} columns, and the table takes {len(known)}", f"Check the column list of {obj.label}.")
                return None
            local.names = known
        v._nodes.append(local)
        if fixed:
            extra = Local(obj.label, st)
            b = Branch(st, st.line)
            b.items = fixed
            extra.branches.append(b)
            v._nodes.append(extra)
        return None

    def _select(self, st, tree, env) -> None:
        from sqlglot import exp
        left = tree
        while isinstance(left, (exp.SetOperation, exp.Subquery)):
            left = left.this
        into = left.args.get("into") if isinstance(left, exp.Select) else None
        if into is not None and isinstance(into.this, exp.Table):
            parts, temp = self.table_name(into.this, st)
            obj = self.obj(parts, st.piece.unit, temp)
            obj.label = parts[-1] if temp else ".".join(parts)
            obj.kind, st.what = "temporary table" if temp else "table", "SELECT INTO"
            v = self.write(st, obj, True)
            st.later = lambda: v._nodes.append(self.query(tree, env, None, obj.label, None))
            return None
        if isinstance(left, exp.Select) and any(isinstance(e, exp.EQ) and isinstance(e.this, exp.Parameter) or isinstance(e, exp.PropertyEQ) for e in left.expressions):
            st.what = "SELECT into a variable"
            st.later = lambda: self.query(tree, env, None, "a variable", None) and None
            return None
        st.what = "SELECT"
        label = f"query at line {st.line} of {st.where}"
        obj = Obj(("query", st.number), label)
        self.objects[obj.key] = obj
        obj.kind = "query"
        v = self.write(st, obj, True)
        st.later = lambda: v._nodes.append(self.query(tree, env, None, label, None))
        return None

    def _update(self, st, tree, env) -> None:
        from sqlglot import exp
        st.what = "UPDATE"
        frm = tree.args.get("from_") or tree.args.get("from")
        t = tree.this
        if not isinstance(t, exp.Table):
            return self._unread(st, "this form is not read")
        parts, temp = self.table_name(t, st)
        w = tree.args.get("with_") or tree.args.get("with")
        if len(parts) == 1 and any(norm(c.alias) == norm(parts[0]) for c in (w.expressions if w is not None else [])):
            return self._unread(st, "an UPDATE through a CTE is not read")
        names = parts
        if frm is not None and len(parts) == 1:                 # UPDATE o ... FROM orders o: the target is what FROM calls o
            tables = [x for x in [frm.this, *(j.this for j in frm.this.args.get("joins") or []), *(j.this for j in tree.args.get("joins") or [])] if x is not None]
            hit = [x for x in tables if norm(x.alias or "") == norm(parts[0])]
            if len(hit) == 1:
                if not isinstance(hit[0], exp.Table):
                    return self._unread(st, "an UPDATE through a subquery is not read")
                names, temp = self.table_name(hit[0], st)
                if len(names) == 1 and any(norm(c.alias) == norm(names[0]) for c in (w.expressions if w is not None else [])):
                    return self._unread(st, "an UPDATE through a CTE is not read")
        obj = self.find(names, temp, st)
        obj.kind = obj.kind or "table"
        v = self.write(st, obj, False)
        st.later = lambda: self._update_build(st, tree, env, v, frm, parts)
        return None

    def _update_build(self, st, tree, env, v, frm, parts) -> None:
        from sqlglot import exp
        obj, scope = v.obj, Scope()
        self.with_(tree, env)
        if frm is not None:
            self.source(frm.this, scope, env, st, obj.label)
        for j in tree.args.get("joins") or []:
            self.join(j, scope, env, st, obj.label)
        q = list(map(norm, parts))
        if not any(s.matches(q) or s.parts == q or isinstance(s.rel, Read) and s.rel.obj is obj for s in scope.sources):
            scope.sources.insert(0, Source(tree.this.alias, q, self.reading(obj, st, False), obj.label))
        local, b = Local(obj.label, st), Branch(st, st.line)
        for e in tree.expressions:
            if isinstance(e, exp.EQ) and isinstance(e.this, exp.Column):
                o = self.column(e.expression, scope, env, e.this.name)
                o.notes.append("UPDATE: only for the rows its conditions pick")
                b.items.append(o)
            elif not (isinstance(e, exp.EQ) and isinstance(e.this, exp.Parameter)):
                st.bad(f"UPDATE {obj.label}", "one of its assignments is not read", line=st.line_of(e))
        self.where(tree, st, scope, env, obj.label)
        local.branches.append(b)
        v._nodes.append(local)

    def _merge(self, st, tree, env) -> None:
        st.what = "MERGE"
        parts, temp = self.table_name(tree.this, st)
        obj = self.find(parts, temp, st)
        obj.kind = obj.kind or "table"
        v = self.write(st, obj, False)
        st.later = lambda: self._merge_build(st, tree, env, v, parts)

    def _merge_build(self, st, tree, env, v, parts) -> None:
        from sqlglot import exp
        obj, t = v.obj, tree.this
        self.with_(tree, env)
        me = self.reading(obj, st, False)
        scope = Scope()
        self.source(tree.args["using"], scope, env, st, obj.label)
        using = scope.sources[:]
        scope.sources.insert(0, Source(t.alias, list(map(norm, parts)), me, obj.label))
        if tree.args.get("on") is not None:
            st.condition(obj.label, "MERGE ON", using[0].label if using else "", st.code(tree.args["on"]), tree.args["on"])
        whens = tree.args.get("whens")
        for w in whens.expressions if whens is not None else []:
            head = "when matched" if w.args.get("matched") else "when only the target has the row" if w.args.get("source") else "when not matched"
            if w.args.get("condition") is not None:
                st.condition(obj.label, f"MERGE {head} AND", "", st.code(w.args["condition"]), w.args["condition"])
            then = w.args.get("then")
            b = Branch(st, st.line)
            seen = Scope()
            seen.sources = scope.sources if w.args.get("matched") else using if not w.args.get("source") else scope.sources[:1]
            if isinstance(then, exp.Update):
                if any(isinstance(e, exp.Star) for e in then.expressions) or then.args.get("this") is not None and isinstance(then.this, exp.Star):
                    b.items.append(Star([s.rel for s in using], text="UPDATE SET *"))
                for e in then.expressions:
                    if isinstance(e, exp.EQ) and isinstance(e.this, exp.Column):
                        b.items.append(self.column(e.expression, seen, env, e.this.name))
            elif isinstance(then, exp.Insert):
                if isinstance(then.this, exp.Star):
                    b.items.append(Star([s.rel for s in using], text="INSERT *"))
                else:
                    cols = [c.name for c in then.this.expressions] if then.args.get("this") is not None else self.target_columns(obj, st)
                    vals = then.expression.expressions if then.args.get("expression") is not None else []
                    if cols is None or len(cols) != len(vals):
                        st.bad(f"MERGE into {obj.label}", "its INSERT names no columns, or not as many as it has values, and the table's columns are not known", f"Add the columns of {obj.label}.")
                        b.items = []
                    else:
                        b.items += [self.column(x, seen, env, n) for n, x in zip(cols, vals)]
            else:
                st.condition(obj.label, f"MERGE {head}", "", "DELETE")
                continue
            for o in b.items:
                if isinstance(o, Out):
                    o.notes.append(f"MERGE, {head}")
            local = Local(obj.label, st)
            local.branches.append(b)
            v._nodes.append(local)

    # ------------------------------------------------------------------ queries
    def with_(self, q, env: Env) -> None:
        from sqlglot import exp
        w = q.args.get("with_") or q.args.get("with")
        for cte in w.expressions if w is not None else []:
            name = cte.alias
            names = [c.name for c in cte.args["alias"].args.get("columns") or []] or None
            label = f"{name} (CTE)"
            local = Local(label, env.st, names)
            uses = any(isinstance(t.this, exp.Identifier) and norm(t.name) == norm(name) and not t.args.get("db") for t in cte.this.find_all(exp.Table))
            own = Env(env.st, env.ctes, env.view)
            if uses and (w.args.get("recursive") or env.st.dialect == "tsql"):
                local.recursive = True
                own.ctes[norm(name)] = local
                if not isinstance(cte.this, exp.SetOperation):
                    env.st.bad(f"CTE {name}", "it reads itself without a first query to start from")
            self.query(cte.this, own, None, label, names, into=local)
            env.ctes[norm(name)] = local

    def query(self, q, env: Env, parent, label: str, names, into: Local | None = None) -> Local:
        from sqlglot import exp
        local = into or Local(label, env.st, names)
        st = env.st
        env = Env(st, env.ctes, env.view)
        self.with_(q, env)
        todo = [q]
        while todo:                                          # UNION chains are left-deep: a loop, not a recursion
            x = todo.pop()
            if isinstance(x, exp.SetOperation):
                if x is not q:
                    self.with_(x, env)
                if x.args.get("by_name"):
                    st.bad(f"UNION BY NAME in {label}", "columns matched by name in a UNION are not read")
                    local.branches.append(_broken(st, "columns matched by name in a UNION are not read"))
                    continue
                kind = type(x).__name__.upper()
                if kind != "UNION":
                    st.condition(label, kind, "", st.code(x.expression), x.expression)
                    self.query(x.expression, env, parent, f"{label}, {kind}", None)
                    todo.append(x.this)
                else:
                    todo += [x.expression, x.this]
            elif isinstance(x, exp.Subquery) and not x.args.get("pivots") and not x.args.get("joins"):
                if isinstance(x.this, exp.Table):
                    local.branches.append(_broken(st, "this form is not read"))
                else:
                    if x is not q:
                        self.with_(x, env)
                    todo.append(x.this)
            elif isinstance(x, exp.Select):
                if x is not q:
                    self.with_(x, env)
                local.branches.append(self.select(x, env, parent, label))
            elif isinstance(x, exp.Values):
                local.branches.append(self.values(x, st))
            elif isinstance(x, exp.Table):
                b = Branch(st, st.line)
                scope = Scope(parent)
                self.source(x, scope, env, st, label)
                b.items.append(Star([s.rel for s in scope.sources]))
                local.branches.append(b)
            else:
                st.bad(f"A query in {label}", "this form is not read", line=st.line_of(x))
                local.branches.append(_broken(st, "this form of query is not read"))
        for b in local.branches[1:]:
            for i in b.items:
                if isinstance(i, Out) and "UNION" not in " ".join(i.notes):
                    i.notes.append("a later query of a UNION")
        return local

    def values(self, x, st, names=None) -> Branch:
        from sqlglot import exp
        b = Branch(st, st.line)
        rows = [r.expressions if isinstance(r, exp.Tuple) else [r] for r in x.expressions]
        for i in range(len(rows[0]) if rows else 0):
            col = [r[i] for r in rows if i < len(r)]
            outs = [self.column(c, Scope(), Env(st), names[i] if names and i < len(names) else None) for c in col[:200]]
            o = outs[0]
            if len(col) > 1:
                o = Out(o.name, "constant" if all(k.kind == "constant" for k in outs) else "calculated", f"one of {len(col)} listed values", [s for k in outs for s in k.srcs],
                        [p for k in outs for p in k.probs], ["a list of values in the code"], st, o.line)
            b.items.append(o)
        return b

    def select(self, x, env: Env, parent, label: str) -> Branch:
        st = env.st
        scope = Scope(parent)
        b = Branch(st, st.line_of(x.expressions[0]) if x.expressions else st.line)
        frm = x.args.get("from_") or x.args.get("from")
        if frm is not None:
            self.source(frm.this, scope, env, st, label)
        for j in x.args.get("joins") or []:
            self.join(j, scope, env, st, label)
        for lat in x.args.get("laterals") or []:
            self.source(lat, scope, env, st, label)
        for e in x.expressions:
            self.project(e, b, scope, env)
        self.where(x, st, scope, env, label)
        if x.args.get("distinct") is not None:
            st.condition(label, "DISTINCT", "", "each row once")
        g = x.args.get("group")
        if g is not None:
            text = ", ".join(st.code(e) for e in g.expressions) or st.code(g).removeprefix("GROUP BY ")
            if any(g.args.get(k) for k in ("grouping_sets", "cube", "rollup")):
                text = st.code(g).removeprefix("GROUP BY ")
            st.condition(label, "GROUP BY", "", text, g.expressions[0] if g.expressions else None)
        lim = x.args.get("limit") or x.args.get("offset") or x.args.get("fetch")
        if lim is not None:
            o = x.args.get("order")
            n = lim.args.get("expression") or lim.args.get("count")
            st.condition(label, "TOP or LIMIT", "", (st.code(n) if n is not None else "a limited number of rows") + (", ORDER BY " + ", ".join(st.code(e) for e in o.expressions) if o is not None else ""))
        if x.args.get("for_") is not None:
            b.items = [_star_broken("FOR XML and FOR JSON are not read")]
            st.bad(f"FOR in {label}", "FOR XML and FOR JSON are not read")
        return b

    def where(self, x, st, scope, env, label) -> None:
        from sqlglot import exp
        for key, kind in (("where", "WHERE"), ("having", "HAVING"), ("qualify", "QUALIFY")):
            w = x.args.get(key)
            if w is not None and not isinstance(w, bool):
                st.condition(label, kind, "", st.code(w.this), w.this)
                self._reads_in(w.this, env, scope, exp)

    def _reads_in(self, e, env, scope, exp) -> None:
        """The tables a condition's subqueries read: they belong to the statement, though they feed no column."""
        for t in e.find_all(exp.Table):
            if isinstance(t.this, (exp.Identifier, exp.Parameter)):
                parts, temp = self.table_name(t, env.st)
                if not (len(parts) == 1 and norm(parts[0]) in env.ctes):
                    self.reading(self.find(parts, temp, env.st), env.st, env.view)

    def join(self, j, scope: Scope, env: Env, st, label: str) -> None:
        side, kind, method = (str(j.args.get(k) or "").upper() for k in ("side", "kind", "method"))
        before = len(scope.sources)
        shown = kind not in ("SEMI", "ANTI")
        self.source(j.this, scope, env, st, label)
        new = scope.sources[before:]
        for s in new:
            s.shown = shown
        applied = getattr(j.this, "args", {}).get("cross_apply")
        kind_text = ("CROSS APPLY" if applied else "OUTER APPLY") if applied is not None else " ".join(w for w in (method, side, kind if kind != "OUTER" else "", "JOIN") if w)
        text = st.code(j.args["on"]) if j.args.get("on") is not None else ""
        if j.args.get("on") is not None:
            from sqlglot import exp
            self._reads_in(j.args["on"], env, scope, exp)
        using = [u.name for u in j.args.get("using") or []]
        if using:
            text = "USING (" + ", ".join(using) + ")"
            for u in using:
                have = scope.using.get(norm(u), (u, []))[1] or [s.rel for s in scope.sources[:before] if s.shown][:1]
                left_known = [s.rel for s in scope.sources[:before] if s.shown and s.rel.has(norm(u))]
                if norm(u) not in scope.using and len([s for s in scope.sources[:before] if s.shown]) > 1:
                    have = left_known[:1] if len(left_known) == 1 else []
                right = [s.rel for s in new]
                if not shown:
                    continue
                pick = right if side == "RIGHT" else have + right if side == "FULL" else have
                scope.using[norm(u)] = (u, pick)
        if method == "NATURAL":
            scope.natural = True
            st.bad(f"NATURAL JOIN in {label}", "which columns it matches depends on the tables' columns, and is not read")
        st.condition(label, kind_text, ", ".join(s.label for s in new), text, j.args.get("on"))

    def source(self, x, scope: Scope, env: Env, st, label: str) -> None:
        from sqlglot import exp
        alias = x.args.get("alias")
        name = alias.name if isinstance(alias, exp.TableAlias) and alias.this is not None else x.alias if not isinstance(alias, exp.TableAlias) else ""
        cols = [c.name for c in alias.args.get("columns") or []] if isinstance(alias, exp.TableAlias) else []
        pivots = [p for p in x.args.get("pivots") or [] if p]
        if pivots:
            p = pivots[-1]
            pname = p.alias or name
            word_ = "UNPIVOT" if p.args.get("unpivot") else "PIVOT"
            inner = Scope(scope.parent)
            bare = x.copy()
            bare.set("pivots", None)
            self.source(bare, inner, env, st, label)
            st.bad(f"{word_} in {label}", f"the columns that {word_} makes are not read", line=st.line_of(x))
            scope.sources.append(Source(pname, [], Opaque(st, word_, f"it comes out of {word_}, which is not read"), f"{pname} ({word_})"))
        elif isinstance(x, exp.Table) and isinstance(x.this, (exp.Identifier, exp.Parameter, exp.Dot)):
            parts, temp = self.table_name(x, st)
            cte = env.ctes.get(norm(parts[0])) if len(parts) == 1 and not temp else None
            if cte is None and not x.args.get("db") and isinstance(x.this, exp.Identifier):
                cte = env.ctes.get(norm(x.name))                 # USE does not reach a CTE's name
            rel = cte or self.reading(self.find(parts, temp, st), st, env.view)
            text = rel.label
            if cols:
                rel = _renamed(rel, cols, st, f"{name} ({text})")
            scope.sources.append(Source(name, list(map(norm, parts)), rel, text + (f" as {name}" if name and norm(name) != norm(parts[-1]) else "")))
        elif isinstance(x, exp.Subquery) and isinstance(x.this, exp.Table):
            self.source(x.this, scope, env, st, label)
        elif isinstance(x, (exp.Subquery, exp.Select, exp.SetOperation)):
            rel = self.query(x, env, scope.parent, f"{name or 'subquery'} (subquery)", cols or None)
            scope.sources.append(Source(name, [], rel, rel.label))
        elif isinstance(x, exp.Values):
            rel = Local(f"{name or 'VALUES'} (list of values)", st, cols or None)
            rel.branches.append(self.values(x, st))
            scope.sources.append(Source(name, [], rel, rel.label))
        elif isinstance(x, exp.Lateral) and isinstance(x.this, exp.Subquery):
            rel = self.query(x.this, env, scope, f"{name or 'APPLY'} (subquery)", cols or None)
            scope.sources.append(Source(name, [], rel, rel.label))
        else:
            fn = x.this if isinstance(x, (exp.Lateral, exp.Table)) else x
            scope.sources.append(self.function(fn, name, cols, scope, env, st, label, x))
        for j in x.args.get("joins") or []:
            self.join(j, scope, env, st, label)
        for lat in x.args.get("laterals") or []:
            self.source(lat, scope, env, st, label)

    def function(self, fn, name: str, cols: list, scope, env, st, label, at) -> Source:
        """A table that a function makes. The built-in ones that spread out one value depend on that value alone."""
        from sqlglot import exp
        key = (fn.name if isinstance(fn, exp.Anonymous) else getattr(fn, "sql_name", lambda: type(fn).__name__)()).lower() if fn is not None else ""
        key = {"open_j_s_o_n": "openjson"}.get(key, key)
        shown = f"{name or key} ({key.upper()})"
        plain = key.replace("_", "")
        if isinstance(fn, exp.Func) and (key in _GENERATORS or plain in {g.replace("_", "") for g in _GENERATORS}):
            if not cols and isinstance(fn, exp.OpenJSON) and fn.expressions:
                cols = [c.name for c in fn.expressions]
            if not cols:
                cols = {"openjson": ["key", "value", "type"], "stringsplit": ["value", "ordinal"], "generateseries": ["value"], "explode": ["col"], "explodeouter": ["col"], "posexplode": ["pos", "col"],
                        "posexplodeouter": ["pos", "col"]}.get(plain)
            if cols:
                args = Scope(scope)
                base = self.column(fn, args, env, None, nowhere=True)
                rel = Local(shown, st)
                b = Branch(st, st.line_of(at))
                for c in cols:
                    b.items.append(Out(c, "calculated", st.code(fn), list(base.srcs), list(base.probs), list(base.notes), st, b.line))
                rel.branches.append(b)
                return Source(name, [], rel, shown)
        why = f"what {key.upper() or 'this'} returns is not in the files"
        st.bad(f"{key.upper() or 'A table'} in {label}", why, line=st.line_of(at))
        return Source(name, [], Opaque(st, shown, why), shown)

    # ------------------------------------------------------------------ columns
    def project(self, e, b: Branch, scope: Scope, env: Env) -> None:
        from sqlglot import exp
        st = env.st
        star = e if isinstance(e, exp.Star) else e.this if isinstance(e, exp.Column) and isinstance(e.this, exp.Star) else None
        if star is not None:
            shown = [s for s in scope.sources if s.shown]
            q = [norm(p.name) for p in e.parts[:-1]] if isinstance(e, exp.Column) else []
            text = ".".join([*(p.name for p in e.parts[:-1]), "*"]) if q else "*"
            if q:
                shown = [s for s in shown if s.matches(q)]
                if len(shown) != 1:
                    st.bad(f"{text}", f"no table is called {text[:-2]} here" if not shown else "two tables have that name", line=st.line_of(e))
                    b.items.append(_star_broken(f"it comes through {text}, which was not read"))
                    return
            without = {norm(c.name) for c in star.args.get("except_") or star.args.get("except") or []}
            instead = {}
            for r in star.args.get("replace") or []:
                instead[norm(r.alias)] = self.column(r.this, scope, env, r.alias)
            broken = "NATURAL JOIN is not read" if scope.natural and not q else "SELECT * with RENAME is not read" if star.args.get("rename") else "" if shown else "there is no table to take * from"
            b.items.append(Star([s.rel for s in shown], [] if q else [v for v in scope.using.values() if v[1]], without, instead, text, broken))
            return
        if isinstance(e, exp.Aliases):
            for a in e.aliases:
                b.items.append(self.column(e.this, scope, env, a if isinstance(a, str) else a.name))
            return
        name = e.alias if isinstance(e, exp.Alias) else e.name if isinstance(e, exp.Column) else e.expression.name if isinstance(e, exp.Dot) and isinstance(e.expression, exp.Identifier) else None
        o = self.column(e.this if isinstance(e, exp.Alias) else e, scope, env, name or None)
        if isinstance(e, exp.Alias) and not _span(e.this) and _span(e):
            o.line = st.line_of(e)
        b.items.append(o)
        if name:
            scope.aliases.setdefault(norm(name), o)

    def column(self, e, scope: Scope, env: Env, name: str | None, nowhere: bool = False) -> Out:
        """What one expression is made of. A loop over its parts: a chain of a thousand + is only long, not deep."""
        from sqlglot import exp
        st = env.st
        o = Out(name, "", st.code(e), st=st, line=st.line_of(e))
        core = e
        while isinstance(core, exp.Paren):
            core = core.this
        window = agg = columns = False
        inner_kind = ""
        todo = [(e, "value")]
        add = lambda items, role: todo.extend((i, role) for i in reversed([x for x in items if isinstance(x, exp.Expression)]))              # noqa: E731
        while todo:
            x, role = todo.pop()
            turn = lambda new: new if role == "value" else role                                # noqa: B023, E731
            if isinstance(x, exp.Column):
                if isinstance(x.this, exp.Star):
                    o.notes.append("counts rows")
                    continue
                par = x.parent
                if isinstance(par, exp.Anonymous) and par.name.lower().startswith(("date", "time")) and not x.args.get("table") and norm(x.name) in _DATEPARTS and par.expressions[:1] == [x]:
                    continue
                if x.name.startswith("$"):
                    o.probs.append(f"{x.name} is not read")
                    st.bad(x.name, "it is not read", line=o.line)
                    continue
                columns = True
                self.resolve(x, scope, env, o, role)
            elif isinstance(x, exp.Star):
                o.notes.append("counts rows")
            elif isinstance(x, (exp.Subquery, exp.Select, exp.SetOperation)):
                inner = self.query(x, env, scope, f"{name or 'a column'} (subquery)", None)
                flat = inner.flats()
                if flat is None or any(len(f) < 1 for f in flat):
                    o.probs.append("a subquery in it was not read")
                    st.bad(f"A subquery in {name or 'a column'}", "its column is not known", inner.need(), o.line)
                    continue
                for f in flat:
                    columns = columns or bool(f[0].srcs)
                    inner_kind = f[0].kind
                    o.srcs += [Src(s.rel, s.col, turn(s.role) if role == "value" else role) for s in f[0].srcs]
                    o.probs += f[0].probs
                    o.notes += [n for n in f[0].notes if n not in o.notes]
            elif isinstance(x, exp.Exists):
                q = x.this
                if isinstance(q, exp.Query):
                    self.query(q, env, scope, f"{name or 'a column'} (EXISTS)", None)
                    o.notes.append("depends on whether the subquery finds a row")
                else:
                    add(x.iter_expressions(), role)
            elif isinstance(x, exp.In):
                add([x.this, *x.expressions, x.args.get("unnest"), x.args.get("field")], turn("condition"))
                if x.args.get("query") is not None:
                    add([x.args["query"]], turn("condition"))
            elif isinstance(x, exp.Window):
                window = True
                add([x.this], role)
                add(x.args.get("partition_by") or [], turn("partition"))
                order = x.args.get("order")
                add(order.expressions if order is not None else [], turn("order"))
                if x.args.get("alias") is not None and not x.args.get("partition_by"):
                    o.notes.append(f"its window {x.args['alias'].name} is defined further down in the query")
                    o.probs.append("the columns of a named window are not read")
                    st.bad(f"The window {x.args['alias'].name}", "the columns of a named window are not read", "Write the OVER (...) out in the column.", o.line)
            elif isinstance(x, exp.Case):
                add([x.this], turn("condition"))
                for i in x.args.get("ifs") or []:
                    add([i.this], turn("condition"))
                    add([i.args.get("true")], role)
                add([x.args.get("default")], role)
            elif isinstance(x, exp.If):
                add([x.this], turn("condition"))
                add([x.args.get("true"), x.args.get("false")], role)
            elif isinstance(x, exp.Filter):
                add([x.this], role)
                add([x.expression.this if isinstance(x.expression, exp.Where) else x.expression], turn("condition"))
            elif isinstance(x, exp.WithinGroup):
                add([x.this], role)
                value = isinstance(x.this, (exp.PercentileCont, exp.PercentileDisc)) or "percentile" in x.this.sql().lower()
                agg = agg or value
                add([x.expression], role if value else turn("order"))
            elif isinstance(x, exp.Dot):
                right = x.expression
                if isinstance(right, exp.Func):
                    if right.name.lower() in _XML and isinstance(right, exp.Anonymous) and st.dialect == "tsql":
                        o.probs.append("an XML method is not read")
                        st.bad(f"{name or 'A column'}", "an XML method (.value, .query) is not read", line=o.line)
                    else:
                        fn = one_line(x.sql(dialect=st.dialect), st.dialect).split("(")[0].replace("[", "").replace("]", "").replace("`", "")
                        o.notes.append(f"{fn} is a function of your own: what it does inside is not read")
                        self.files.problem(st.where, o.line, f"Function {fn}", "what it does inside is not read; the columns that go into it are in the mapping", "")
                    add(right.expressions if isinstance(right, exp.Anonymous) else list(right.iter_expressions()), role)
                else:
                    o.notes.append("one field of the column")
                    add([x.this], role)
            elif isinstance(x, exp.NextValueFor):
                o.notes.append("the next number of a sequence")
            elif isinstance(x, (exp.Parameter, exp.SessionParameter, exp.Placeholder)):
                if "a variable: where its value comes from is not traced" not in o.notes:
                    o.notes.append("a variable: where its value comes from is not traced")
            elif isinstance(x, (exp.DataType, exp.Identifier, exp.Var, exp.Literal)):
                continue
            else:
                if isinstance(x, exp.AggFunc) or isinstance(x, exp.Anonymous) and x.name.lower() in _AGG_NAMES:
                    agg = True
                order = x.args.get("order") if isinstance(x, exp.AggFunc) else None
                if isinstance(x, exp.Order):
                    add(x.expressions, turn("order") if role == "value" and not agg else role)
                    continue
                add([i for i in x.iter_expressions() if i is not order], role)
                add([order], role)
        merged: dict[tuple, Src] = {}
        for s in o.srcs:
            k = (id(s.rel), norm(s.col))
            if k not in merged:
                merged[k] = Src(s.rel, s.col, s.role)
            elif s.role not in merged[k].role.split(", "):
                merged[k].role = ", ".join(sorted({*merged[k].role.split(", "), s.role}, key=ROLES.index))
        o.srcs, o.probs, o.notes = list(merged.values()), list(dict.fromkeys(o.probs)), list(dict.fromkeys(o.notes))
        inside = core
        while isinstance(inside, (exp.Cast, exp.Convert, exp.Paren, exp.Neg)) if not isinstance(core, exp.Neg) else isinstance(inside, exp.Neg):
            inside = inside.args.get("expression") if isinstance(inside, exp.Convert) else inside.this
        if isinstance(core, exp.Column) and "one field of the column" not in o.notes:
            o.kind = "column"
        elif isinstance(core, (exp.Subquery, exp.Select)) and inner_kind:
            o.kind = inner_kind
        elif isinstance(inside, exp.Column) and isinstance(core, (exp.Cast, exp.Convert)):
            o.kind = "cast"
        elif isinstance(inside, (exp.Literal, exp.Boolean, exp.Null, exp.National)):
            o.kind = "constant"
        else:
            o.kind = "window" if window else "aggregated" if agg else "calculated"
        if o.kind == "column" and not o.srcs:
            o.kind = "not certain" if o.probs else "calculated"
        return o

    def resolve(self, c, scope: Scope, env: Env, o: Out, role: str) -> None:
        """Whose column a name is: adds a source to `o`, or the reason there is none."""
        st = env.st
        parts = [p.name for p in c.parts]
        low = list(map(norm, parts))
        text = ".".join(parts)

        def fail(why: str, fix: str = "") -> None:
            o.probs.append(why)
            st.bad(f"Column {text}", why, fix, o.line)
        # a table in front of the name: the nearest query that has a table of that name
        lengths = range(len(parts) - 1, 0, -1) if st.dialect == "spark" else [len(parts) - 1] if len(parts) > 1 else []
        for n in lengths:
            s_ = scope
            while s_ is not None:
                hit = [s for s in s_.sources if s.matches(low[:n])]
                if len(hit) > 1:
                    return fail(f"two tables here are called {'.'.join(parts[:n])}")
                if hit:
                    col = parts[n]
                    if hit[0].rel.has(low[n]) is False:
                        return fail(f"{hit[0].label} has no column {col}, as it was read")
                    o.srcs.append(Src(hit[0].rel, col, role))
                    if n + 1 < len(parts):
                        o.notes.append("one field of the column")
                    return None
                s_ = s_.parent
        if len(parts) > 1 and st.dialect != "spark":
            return fail(f"no table is called {'.'.join(parts[:-1])} here")
        name, key = parts[0], low[0]
        s_, first = scope, True
        open_above = []                                      # inner tables that may have the name, though they are not known to
        while s_ is not None:
            shown = [s for s in s_.sources if s.shown]
            if key in s_.using:
                rels = s_.using[key][1]
                if not rels:
                    return fail(f"{name} is a column of the join, and which table it comes from is not known", "Write the table in front of the column.")
                o.srcs += [Src(r, name, role) for r in rels]
                return None
            sure = [s for s in shown if s.rel.has(key)]
            maybe = [s for s in shown if s.rel.has(key) is None]
            alias = s_.aliases.get(key) if st.dialect == "spark" and first else None
            if sure and not open_above:
                if len(sure) > 1:
                    return fail(f"it could be in {' or '.join(s.label for s in sure)}", "Write the table in front of the column.")
                o.srcs.append(Src(sure[0].rel, name, role))
                if len(parts) > 1:
                    o.notes.append("one field of the column")
                return None
            if alias is not None and not maybe:
                o.srcs += [Src(x.rel, x.col, x.role if role == "value" else role) for x in alias.srcs]
                o.probs += alias.probs
                o.notes += [f"{name} is the column before it in the same SELECT: {alias.text}"]
                return None
            if maybe or sure:
                up = s_.parent
                higher = False
                while up is not None and not higher:
                    higher = any(s.rel.has(key) is not False for s in up.sources if s.shown)
                    up = up.parent
                every = open_above + maybe + sure
                names = " or ".join(dict.fromkeys(s.label for s in every))
                if alias is not None:
                    return fail(f"it can be a column of {names} or the alias {name} in the same SELECT", f"Add the columns of {names}, or write the table in front of the column.")
                if len(every) == 1 and not higher:
                    o.srcs.append(Src(maybe[0].rel, name, role))
                    if len(parts) > 1:
                        o.notes.append("one field of the column")
                    return None
                if higher:
                    open_above = every
                    s_, first = s_.parent, False
                    continue
                unknown = [s for s in every if s.rel.columns() is None]
                return fail(f"it could be in {names}: the columns of {', '.join(dict.fromkeys(s.label for s in unknown))} are not in the files", "Add those columns, or write the table in front of the column.")
            s_, first = s_.parent, False
        if open_above:
            return fail(f"it could be in {' or '.join(dict.fromkeys(s.label for s in open_above))}, or in the query around it", "Write the table in front of the column.")
        return fail("no table here is known to have it" if scope.sources else "there is no table it could come from")


_ASIDE = {"PRINT", "RAISERROR", "THROW", "RETURN", "GRANT", "REVOKE", "DENY", "DBCC", "WAITFOR", "GOTO", "BREAK", "CONTINUE", "OPEN", "CLOSE", "DEALLOCATE", "COMMIT", "ROLLBACK", "SAVE", "CHECKPOINT",
          "RECONFIGURE", "ATOMIC", "DISABLE", "ENABLE", "SHOW", "DESCRIBE", "DESC", "EXPLAIN", "ANALYZE", "OPTIMIZE", "VACUUM", "REFRESH", "CACHE", "UNCACHE", "CLEAR", "COMMENT", "BACKUP", "RESTORE", "KILL"}
_THINGS = {"TABLE", "VIEW", "MATERIALIZED", "PROC", "PROCEDURE", "FUNCTION", "TRIGGER", "LIVE", "STREAMING"}


def _no_columns(words: list[str]) -> bool:
    """A statement that moves no column between tables: PRINT, GRANT, CREATE SCHEMA, ALTER INDEX, SELECT @x = ... and so on."""
    head = words[0] if words else ""
    if head in _ASIDE:
        return True
    if head in ("CREATE", "ALTER"):
        rest = [w for w in words[1:] if w not in ("OR", "REPLACE", "TEMP", "TEMPORARY", "GLOBAL", "EXTERNAL", "EDGE", "NODE")]
        if head == "ALTER" and rest[:1] == ["TABLE"]:
            i = 1
            while rest[i + 1:i + 2] == ["."]:
                i += 2
            act = rest[i + 1:]
            act = act[2:] if act[:1] == ["WITH"] else act
            return act[:1] in (["CHECK"], ["NOCHECK"], ["ENABLE"], ["DISABLE"], ["REBUILD"], ["SET"], ["UNSET"]) or act[:1] in (["ADD"], ["DROP"]) and act[1:2] in (["CONSTRAINT"], ["PRIMARY"], ["FOREIGN"], ["DEFAULT"], ["CHECK"], ["INDEX"])
        return bool(rest) and rest[0] not in _THINGS
    if head in ("SET", "SELECT") and words[1:2] == ["@"] or head in ("SET", "SELECT") and words[1:2] and words[1].startswith("@"):
        after = words[3:5] if words[1] == "@" else words[2:4]
        return head == "SET" or after[:1] == ["="] or after[:1] in (["+"], ["-"], ["*"], ["/"]) and after[1:] == ["="] or after[:1] in (["+="], ["-="])
    return False


def _close(toks: list, i: int) -> int:
    """The index after the bracket that opens at i."""
    depth = 0
    while i < len(toks):
        depth += {"(": 1, ")": -1}.get(toks[i].text, 0)
        i += 1
        if not depth:
            break
    return i


def _lighter(toks: list) -> list:
    """The same statement without what says how a table is stored: hints, distribution, indexes, constraints. Used when the
    parser stops at one of them; what remains is read as it is written."""
    words = [word(t) for t in toks]
    head = words[0] if words else ""
    if head == "INSERT":
        for i, w in enumerate(words[:14]):
            if w == "WITH" and words[i + 1:i + 2] == ["("]:
                return toks[:i] + toks[_close(toks, i + 1):]
        return toks
    if head in ("UPDATE", "WITH", "MERGE"):
        out, i, col = [], 0, []
        while i < len(toks):
            w = toks[i].text
            if w in ("+=", "-=", "*=", "/=", "%=") or w in "+-*/%" and words[i + 1:i + 2] == ["="]:
                j = len(out)                                 # x -= y is x = x - y
                while j and (out[j - 1].text == "." or (j == len(out) or out[j].text == ".") and word(out[j - 1]) not in ("SET", ",")):
                    j -= 1
                col = out[j:]
                if len(w) == 2 or not col:
                    return toks
                out += [toks[i + 1], *col, toks[i]]
                i += 2
                continue
            out.append(toks[i])
            i += 1
        return out if len(out) != len(toks) else toks
    if head != "CREATE":
        return toks
    i = 1
    while i < len(words) and words[i] not in ("TABLE", "VIEW"):
        i += 1
    front = [t for t, w in zip(toks[:i], words) if w not in ("MATERIALIZED", "LAKE")]
    i += 1
    start = i
    while i < len(words) and words[i] in ("IF", "NOT", "EXISTS"):
        i += 1
    while i + 1 < len(toks) and (toks[i + 1].text == "." or toks[i].text == "."):
        i += 1
    i += 1
    name, inner = toks[start:i], []
    if i < len(toks) and toks[i].text == "(":
        end = _close(toks, i)
        inner = _plain_columns(toks[i + 1:end - 1])
        if inner:
            inner = [toks[i], *inner, toks[end - 1]]
        i = end
    while i < len(toks) and words[i] != "AS":
        i = _close(toks, i) if toks[i].text == "(" else i + 1
    if i >= len(toks) and not inner:
        return toks
    return [*front, toks[len(front) + (len(toks[:start - 1]) - len(front))], *name, *inner, *toks[i:]]


def _plain_columns(toks: list) -> list:
    """A table definition's columns, each with its name and type or its formula, without keys, indexes and constraints."""
    parts, depth = [[]], 0
    for t in toks:
        depth += {"(": 1, ")": -1}.get(t.text, 0)
        if t.text == "," and not depth:
            parts.append([])
        else:
            parts[-1].append(t)
    out = []
    comma = next((t for t in toks if t.text == ","), None)
    for p in parts:
        if not p or word(p[0]) in ("CONSTRAINT", "PRIMARY", "FOREIGN", "UNIQUE", "CHECK", "INDEX", "PERIOD", "KEY") and (len(p) < 3 or word(p[1]) not in ("INT", "BIGINT", "NVARCHAR", "VARCHAR", "STRING", "DATE")):
            continue
        if len(p) > 1 and word(p[1]) == "AS":
            keep = p[:_close(p, 2)] if len(p) > 2 and p[2].text == "(" else p
        else:
            n = 2
            while n + 1 < len(p) and p[n].text == ".":
                n += 2
            keep = p[:_close(p, n)] if n < len(p) and p[n].text == "(" else p[:n]
        out += [comma, *keep] if out else keep
    return out


def _target(tree):
    from sqlglot import exp
    if isinstance(tree, exp.Delete) and tree.args.get("tables"):
        first, inner = tree.args["tables"][0], tree.this
        if not isinstance(inner, exp.Table) or norm(first.name) == "top":
            return inner if isinstance(inner, exp.Table) else first
        for t in [inner, *(j.this for j in inner.args.get("joins") or [])]:
            if isinstance(t, exp.Table) and norm(t.alias or t.name) == norm(first.name):
                return t                                     # DELETE a FROM dbo.t AS a
        return first
    return tree.this if tree.args.get("this") is not None else tree.args.get("tables", [None])[0]


def _names_of(v: Version):
    while v is not None:
        if v.names is not None:
            return v.names, v.filled
        v = v.before if not v.full else None
    return None, set()


def _star_broken(why: str) -> Star:
    return Star([], broken=why)


def _broken(st, why: str) -> Branch:
    b = Branch(st, st.line)
    b.items.append(_star_broken(why))
    return b


def _renamed(rel, cols: list[str], st, label: str) -> Local:
    out = Local(label, st, cols)
    b = Branch(st, st.line)
    b.items.append(Star([rel]))
    out.branches.append(b)
    return out


def _too_deep(tokens) -> str:
    """The parser goes one call deeper for each bracket and each CASE, and a browser's stack is small."""
    depth = case = most = chain = longest = unions = 0
    for t in tokens:
        w = word(t)
        depth += {"(": 1, ")": -1}.get(w, 0)
        case = case + 1 if w == "CASE" else max(0, case - 1) if w == "END" else case
        chain = 0 if w in (",", "(", ")", "SELECT", "WHERE", "ON") else chain + (w in ("+", "-", "*", "/", "AND", "OR", "||", "THEN"))
        unions += w in ("UNION", "EXCEPT", "INTERSECT")
        most, longest = max(most, depth + case), max(longest, chain)
    return f"it has more than {DEPTH} brackets or CASE inside each other" if most > DEPTH else f"it has more than {CHAIN} terms in one chain" if max(longest, unions) > CHAIN else ""


# ------------------------------------------------------------------------------------------------ following a column

def _through(outs: list) -> list:
    """The columns with a DataFrame's unchanged ones replaced by what they were."""
    done, todo, seen = [], list(reversed(outs)), set()
    while todo:
        o = todo.pop()
        if o.through and isinstance(o.srcs[0].rel, Local) and id(o) not in seen:
            seen.add(id(o))
            todo += reversed(o.srcs[0].rel.get(norm(o.srcs[0].col)))
        else:
            done.append(o)
    return done


def _behind(s: Src) -> Src:
    for _ in range(1000):
        if not isinstance(s.rel, Local):
            break
        got = s.rel.get(norm(s.col))
        if len(got) != 1 or not got[0].through:
            break
        s = Src(got[0].srcs[0].rel, got[0].srcs[0].col, s.role)
    return s


def rows_of(name: str, outs: list, label: str):
    """The steps straight into one column: [row without a level, the relation to go on with or None, its column]."""
    for o in _through(outs):
        base = {"object": label, "column": name, "kind": o.kind, "code": o.text, "st": o.st, "line": o.line, "note": "; ".join(o.notes)}
        for s in (_behind(s) for s in o.srcs):
            kind = o.kind if o.kind != "column" else "copied" if norm(s.col) == norm(name) else "renamed"
            yield {**base, "kind": kind, "source": s.rel.label, "source_column": s.col, "role": s.role}, s.rel, s.col
        for p in o.probs:
            yield {**base, "kind": o.kind if o.kind != "column" else "not certain", "source": "?", "source_column": "?", "role": "", "note": "; ".join([*o.notes, p])}, None, ""
        if not o.srcs and not o.probs:
            yield {**base, "source": "", "source_column": "", "role": "", "note": base["note"] or ("" if o.kind == "constant" else "no column feeds it")}, None, ""


def follow(label: str, name: str, outs: list, limit: int = 4000):
    """Every step behind one column, nearest first; each step once, at the level where it is first met."""
    rows, seen, edges = [], {}, {}
    queue = deque([(1, ("top",), label, name, outs)])
    while queue:
        level, me, lab, col, os_ = queue.popleft()
        for row, rel, c in rows_of(col, os_, lab):
            row["level"], row["origin"] = level, False
            rows.append(row)
            if len(rows) >= limit:
                rows[-1]["note"] = "; ".join(x for x in (rows[-1]["note"], f"the trace is cut at {limit} steps") if x)
                rows[-1]["source"] = rows[-1]["source_column"] = "?"
                return rows
            if rel is None:
                continue
            n = norm(c)
            if isinstance(rel, Read):
                vs = rel.versions()[0]
                node = ("read", tuple(id(v) for v in vs) or rel.obj.key, n)
            else:
                node = ("local", id(rel), n)
            edges.setdefault(me, []).append((node, row, rel))
            if node in seen:
                if seen[node]:
                    row["origin"], row["note"] = True, "; ".join(x for x in (row["note"], seen[node]) if x and x != "origin")
                continue
            got, note = rel.get(n) if isinstance(rel, Read) else (rel.get(n), "")
            seen[node] = "" if got is not None else note or "origin"
            if got is None:
                row["origin"] = True
                row["note"] = "; ".join(x for x in (row["note"], note) if x)
            else:
                queue.append((level + 1, node, rel.label, c, got))
    # a step back to a column on the way here: a recursive CTE, or a loop between objects
    state: dict = {}
    stack = [(("top",), iter(edges.get(("top",), [])))]
    state[("top",)] = 1
    while stack:
        me, it = stack[-1]
        nxt = next(it, None)
        if nxt is None:
            state[me] = 2
            stack.pop()
            continue
        node, row, rel = nxt
        if state.get(node) == 1:
            if isinstance(rel, Local) and rel.recursive:
                row["note"] = "; ".join(x for x in (row["note"], "the CTE reads its own rows") if x)
            else:
                row["note"], row["loop"] = "; ".join(x for x in (row["note"], "a loop: the objects read each other, and the trace stops here") if x), True
                row["st"].engine.files.problem(row["st"].where, row["line"], f"Column {row['source_column']} of {row['source']}", "a loop: the objects read each other, so there is no first source in the files", "")
        elif node not in state:
            state[node] = 1
            stack.append((node, iter(edges.get(node, []))))
    return rows
