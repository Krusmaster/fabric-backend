"""OSSMIG2 (1 January 2027): one metric's SQL as a DAX measure, by fixed rules, or held back with the reason. Behind
KRUSGRAPH_MIGRATION_METRICS (metrics.py); metric_sql.py reads the SQL.

A metric is translated only when SQL and DAX give the same answer on the same rows. Where they differ by default, the DAX is
written so that they do not; where that is not possible the metric is held back. Per case, with the page each rule is from
(DAX and Power BI: learn.microsoft.com; all pages read 1 January 2027):

NULL in arithmetic. SQL: NULL + 5 is NULL. DAX: BLANK + 5 is 5, BLANK * 5 is BLANK (power-bi/connect-data/desktop-data-types,
  the table under "Handling blanks"). So + and - are written inside IF(NOT ISBLANK(a) && NOT ISBLANK(b), a + b); * is not.
NULL in a comparison. SQL: NULL < 5 is not true. DAX: every comparison but == reads BLANK as 0, "" or FALSE
  (dax/dax-operator-reference). So NOT ISBLANK is added wherever 0 would pass, and TRUE/FALSE is compared with ==.
Nothing to add up. SQL: SUM is NULL and COUNT is 0. DAX: BLANK for both (dax/countrows-function-dax). Inside arithmetic
  a count is COALESCE(count, 0); a count that is the whole measure stays empty where SQL says 0, and the comparison
  (reconcile.py) reads the two as equal. Snowflake's own page says COUNT_IF gives NULL when no row matches
  (docs.snowflake.com/en/sql-reference/functions/count_if), so there it stays empty.
Division by zero. Snowflake stops with an error (docs.snowflake.com/en/sql-reference/operators-arithmetic), and so does
  Databricks with ANSI mode on (docs.databricks.com/aws/en/sql/language-manual/functions/slashsign). DIVIDE gives BLANK when
  the denominator is zero or blank (dax/best-practices/dax-divide-function-operator). Written as DIVIDE, with a note on a
  plain / that the source stops where the measure is empty. NULLIF(x, 0) needs no note: both are empty.
Whole number divided by whole number. Snowflake and Databricks keep the decimals (the same two pages); T-SQL cuts them
  (sql/t-sql/language-elements/divide-transact-sql). Apache Ossie says / keeps them from version 0.3.0.dev0 and said
  nothing before that, so there, and where the SQL's own platform is not known, such a division is held back.
Decimals. A decimal column is a fixed decimal number in the model: four decimals (desktop-data-types). A column whose
  rows have more is held back (needs_count). Fixed * a number with decimals gives four decimals again
  (dax/dax-operator-reference, desktop-data-types, "Implicit data type conversions"), so the fixed side is first CONVERTed to DOUBLE.
Text. = in DAX does not see upper and lower case apart, and the engine keeps one spelling of texts that differ only so, and
  drops spaces at the end (desktop-data-types, "Text type"). Snowflake and Databricks see both apart by default. So the text is
  compared with EXACT (dax/exact-function-dax), and only when the landed rows have no such pair (needs_count).
Floating-point numbers. A sum depends on the order of the rows in its last digits, on every platform, so two such sums are compared
  with a tolerance, and a division by one that should be zero is noted (FLOAT_NOTE): a run of these tests in DuckDB found
  2.5 / SUM(rate) at 9E16 on one side and -9E16 on the other.
TRUE/FALSE. COUNT, MIN and MAX do not take such a column (dax/count-function-dax); COUNT becomes COUNTA.
A filter. CALCULATE(..., KEEPFILTERS(...)): a plain filter in CALCULATE replaces a filter the report already has on the same
  column, and SQL's does not (dax/keepfilters-function-dax).
An average. DIVIDE(SUM, COUNT): AVERAGE gives 0 when there are rows and none has a value (dax/average-function-dax).
A column of another table. RELATED, along a counted relationship that holds, from the many side (dax/related-function-dax).

Not stated on those pages, taken as so, and steps of docs/LIVE-TEST.md: SUM over rows that are all blank is BLANK, and DIVIDE
with a BLANK numerator is BLANK. Krusgraph runs no DAX engine; tests/dax_reference.py works the rules above out on rows."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .metric_sql import Held, parse

MAX_LEVELS = 120           # of one metric's tree with the metrics it uses written in
MAX_STEPS = 3000
NUMBERS = ("int", "fixed", "real")
_RANK = {"int": 0, "fixed": 1, "real": 2}
_WORD = {"text": "text", "bool": "TRUE/FALSE", "date": "a date", "time": "a date with time", "other": "of a type a model does not hold"}
ZERO_NOTE = "a plain / stops with an error in the source when the divisor is zero; the measure is empty there"
FLOAT_NOTE = ("it divides by a sum of floating-point numbers: where that sum should be zero, rounding can leave a very small number on one "
              "side and not on the other, and the two answers are then far apart")
COUNT_IF_NOTE = "where no row matches, the source's COUNT_IF is empty (its own page), and so is the measure"
TIME_NOTE = "a model keeps a time with less precision than the source"


def kind_of(sql_type: str | None) -> str:
    from ..semantic_model import data_type
    base = str(sql_type or "").lower().split("(")[0].strip()
    if base in ("", "unknown"):
        return "other"
    return {"int64": "int", "decimal": "fixed", "double": "real", "string": "text", "boolean": "bool",
            "dateTime": "date" if base == "date" else "time"}.get(data_type(base), "other")


def table_ref(name: str) -> str:
    return "'" + name.replace("'", "''") + "'"


def column_ref(table: str, name: str) -> str:
    return f"{table_ref(table)}[{name.replace(']', ']]')}]"


@dataclass(frozen=True)
class Col:
    """One column of a landed table, as one dataset of the file."""
    dataset: str
    table: str
    name: str
    kind: str


@dataclass(frozen=True)
class Link:
    """A declared relationship, many side to one side, in the landed tables' names. ok: counted, holds and fits a model."""
    name: str
    child: str
    parent: str
    child_cols: tuple
    parent_cols: tuple
    ok: bool
    why: str = ""

    def said(self) -> str:
        return f"the relationship {self.name} ({self.child} to {self.parent})"


@dataclass(frozen=True)
class Agg:
    """One aggregation: over the rows of `base`, with `path` links up to the other tables it reads."""
    fn: str                     # SUM AVG MIN MAX COUNT COUNT_IF
    distinct: bool
    value: tuple | None         # a tree whose leaves are ("col", Col); None: the rows
    cond: tuple | None
    base: str                   # a dataset
    links: tuple = ()


@dataclass
class Scope:
    """What the names of one file mean on the landed tables."""
    fmt: str                                                     # snowflake, databricks, ossie, dbt
    true_division: bool                                          # whole / whole keeps its decimals in the source
    datasets: dict                                               # name -> {"table": landed Table or None, "why", "names": {lower: sql}, "only_fields"}
    metrics: dict                                                # (dataset lower or "", name lower) -> {"name", "dataset", "sql", "why"}
    links: list = field(default_factory=list)
    personal: dict = field(default_factory=dict)                 # (table, column) -> reason
    filter: str | None = None                                    # a metric view's own row filter

    def dataset(self, name: str) -> str | None:
        return next((d for d in self.datasets if d.lower() == str(name).lower()), None)


# ------------------------------------------------------------------ names become columns ---------------------------

class Resolver:
    def __init__(self, scope: Scope):
        self.s, self.steps = scope, 0
        self.notes: list[str] = []

    def _step(self, level: int) -> None:
        self.steps += 1
        if level > MAX_LEVELS or self.steps > MAX_STEPS:
            raise Held("it is too long with the metrics and fields it uses written in")

    def metric(self, home: str | None, name: str, asked: str | None, stack: tuple, level: int):
        """The tree of another metric, by its name."""
        found = None
        if asked:
            found = self.s.metrics.get((asked.lower(), name.lower()))
        else:
            hits = [m for (d, n), m in self.s.metrics.items() if n == name.lower()]
            found = self.s.metrics.get((str(home or "").lower(), name.lower())) or (hits[0] if len(hits) == 1 else None)
            if found is None and len(hits) > 1:
                raise Held(f"several metrics are named {name}")
        if found is None:
            return None
        if found["name"] in stack:
            raise Held(f"it uses {found['name']}, which uses itself")
        if found.get("why"):
            raise Held(f"it uses {found['name']}, which is held back: {found['why']}")
        try:
            return self.scalar(parse(found["sql"]), found["dataset"], stack + (found["name"],), level + 1)
        except Held as e:
            raise Held(str(e) if str(e).startswith("it uses ") else f"it uses {found['name']}, which is held back: {e}") from None

    def scalar(self, e, home, stack: tuple, level: int = 0):
        """A tree over aggregations."""
        self._step(level)
        k = e[0]
        if k == "agg":
            return ("agg", self.aggregate(e, home, level))
        if k in ("name", "metric"):
            *path, name = e[1]
            if len(path) > 1:
                raise Held(f"{'.'.join(e[1])} is not a metric this reader finds")
            got = self.metric(home, name, path[0] if path else None, stack, level)
            if got is None:
                raise Held(f"{'.'.join(e[1])} is outside an aggregation and is not a metric of the file" if k == "name"
                           else f"no metric {'.'.join(e[1])} in the file")
            return got
        if k in ("str", "date", "star"):
            raise Held("it has text, a date or * outside an aggregation")
        return self._inside(e, lambda x: self.scalar(x, home, stack, level + 1))

    @staticmethod
    def _inside(e, go):
        k = e[0]
        if k in ("num", "bool", "null", "str", "date"):
            return e
        if k in ("op", "cmp"):
            return (k, e[1], go(e[2]), go(e[3]))
        if k == "case":
            return (k, tuple((go(c), go(v)) for c, v in e[1]), go(e[2]))
        if k == "in":
            return (k, go(e[1]), tuple(go(x) for x in e[2]))
        return (k, *(go(x) for x in e[1:]))

    def row(self, e, home, stack: tuple = (), level: int = 0):
        """A tree over the columns of one row."""
        self._step(level)
        if e[0] in ("agg", "metric"):
            raise Held("it has an aggregation inside an aggregation")
        if e[0] == "star":
            raise Held("* is not read there")
        if e[0] == "name":
            return self.column(e[1], home, stack, level)
        return self._inside(e, lambda x: self.row(x, home, stack, level + 1))

    def column(self, parts: tuple, home, stack: tuple, level: int):
        *path, name = parts
        s = self.s
        if s.fmt == "databricks":
            bare = not path
            if path and path[0].lower() == "source" and len(path) > 1:
                path = path[1:]
            ds = s.dataset(path[-1]) if path else s.dataset("source")
            if ds is None or any(s.dataset(p) is None for p in path):
                raise Held(f"{'.'.join(parts)} names no table of the metric view")
            use_fields = bare
        else:
            if len(path) > 1:
                raise Held(f"{'.'.join(parts)} has more than a dataset and a column in its name")
            if not path and not home:
                hits = [d for d in s.datasets if name.lower() in s.datasets[d]["names"]]
                if len(hits) != 1:
                    raise Held(f"{name} does not say which dataset it is of")
                path = [hits[0]]
            ds, use_fields = s.dataset(path[0] if path else home), True
            if ds is None:
                raise Held(f"no dataset {path[0] if path else home} in the file")
        d = s.datasets[ds]
        t = d["table"]
        if t is None:
            raise Held(f"dataset {ds}: {d['why']}")
        real = next((c for c in t.columns if c.name.lower() == name.lower()), None)
        said = d["names"].get(name.lower()) if use_fields else None
        mark = (ds.lower(), name.lower())
        if said is not None and mark not in stack:                # a field that names itself is the column
            tree = parse(said)
            itself = tree[0] == "name" and tree[1][-1].lower() == name.lower() and (len(tree[1]) == 1 or tree[1][-2].lower() in (ds.lower(), "source"))
            if not itself:
                if real is not None and s.fmt != "snowflake":    # Snowflake's page says the field wins; the others do not say
                    raise Held(f"{name} is both a field and another column of {t.name}, so which one it means is not read")
                return self.row(tree, ds, stack + (mark,), level + 1)
        elif said is None and use_fields and d.get("only_fields"):
            raise Held(f"{name} is not a field of {ds}")
        if real is None:
            hit = self.s.metrics.get((ds.lower(), name.lower())) or self.s.metrics.get(("", name.lower()))
            raise Held("it has a metric inside an aggregation" if hit else f"its column {name} is not in {t.name}")
        if (t.name, real.name) in s.personal:
            raise Held(f"{t.name}.{real.name} looks like personal data by its name ({s.personal[(t.name, real.name)]}); no measure is written "
                       "on such a column, and a person can add this one")
        kind = kind_of(real.data_type)
        if kind == "other":
            raise Held(f"{t.name}.{real.name} has the type {real.data_type or 'unknown'}, which is not translated")
        return ("col", Col(ds, t.name, real.name, kind))

    # ---- one aggregation: its rows, its filter, its tables

    def aggregate(self, e, home, level: int):
        _, fn, distinct, value, cond = e
        star = None
        if value[0] == "star":
            star, value = (value[1] if len(value) > 1 else ()), None
        conds = [cond] if cond is not None else []
        while value is not None and value[0] == "case" and len(value[1]) == 1 and value[2] == ("null",):
            conds.append(value[1][0][0])                         # SUM(CASE WHEN c THEN x END): the rows where c is true
            value = value[1][0][1]
        value = self.row(value, home, level=level + 1) if value is not None else None
        if fn == "COUNT" and not distinct and value is not None and value[0] in ("num", "str", "bool", "date"):
            value = None                                         # COUNT(1), COUNT(CASE WHEN c THEN 1 END): the rows
        tree = None
        for c in conds:
            c = self.row(c, home, level=level + 1)
            tree = c if tree is None else ("and", tree, c)
        mine, theirs = {c.dataset for c in columns(value)}, {c.dataset for c in columns(tree)}
        if star:
            home = self.s.dataset(star[-1]) or home
        base, links, extra = self.base(home, mine, mine | theirs)
        if extra is not None:
            tree = extra if tree is None else ("and", tree, extra)
        if self.s.filter and self.s.fmt == "databricks":
            f = self.row(parse(self.s.filter), "source", level=level + 1)
            more = {c.dataset for c in columns(f)} - {"source"}
            if base != "source" or more - set(self._up("source", links)):
                if base != "source":
                    raise Held("the metric view filters its own rows and this metric adds up a joined table")
                links = self.reach("source", mine | theirs | more)
            tree = f if tree is None else ("and", tree, f)
        return Agg(fn, distinct, value, tree, base, tuple(links))

    def _up(self, base: str, links) -> list[str]:
        return [base] + [x.parent for x in links]

    def base(self, home, mine: set, every: set):
        """(the dataset whose rows are added up, the links it reads other tables through, one more condition)."""
        s = self.s
        if s.fmt == "databricks":
            if len(every) == 1 and "source" not in every:
                ds = next(iter(every))
                down = [x for x in s.links if x.child == ds and x.parent == "source"]
                if down:                                          # one_to_many: that table is added up on its own rows
                    self._must_hold(down[0])
                    t = s.datasets[ds]["table"]
                    c = next(c for c in t.columns if c.name.lower() == down[0].child_cols[0].lower())
                    return ds, [], ("not", ("isnull", ("col", Col(ds, t.name, c.name, kind_of(c.data_type)))))
            b = "source"
        elif home:
            b = s.dataset(home)
            if b is None:
                raise Held(f"no dataset {home} in the file")
        elif not every:
            raise Held("COUNT(*) does not say which dataset's rows it counts")
        else:
            lows = [d for d in every if all(d == o or self._ways(d, o) for o in every)]
            if len(lows) != 1:
                raise Held(f"no relationship of the file leads from one of {', '.join(sorted(every))} to the others")
            b = lows[0]
        if s.datasets[b]["table"] is None:
            raise Held(f"dataset {b}: {s.datasets[b]['why']}")
        links = self.reach(b, every)
        if mine and b not in mine:
            link = links[-1]
            raise Held(f"it adds up {', '.join(sorted(mine))} once per row of {b}: through {link.said()} each of its rows comes back once for "
                       f"every {link.child} row that points at it, and a model adds it up once")
        return b, links, None

    def _ways(self, a: str, b: str, seen: tuple = ()) -> list[list[Link]]:
        """Every chain of links from a up to b (many side to one side)."""
        if a == b:
            return [[]]
        out = []
        for x in self.s.links:
            if x.child == a and x.parent not in seen and len(seen) < 8:
                out += [[x] + w for w in self._ways(x.parent, b, seen + (a,))]
                if len(out) > 4:
                    break
        return out

    def _must_hold(self, x: Link) -> None:
        if not x.ok:
            raise Held(f"it needs {x.said()}, and {x.why}")

    def reach(self, base: str, every: set) -> list[Link]:
        links: list[Link] = []
        for d in sorted(every - {base}):
            ways = self._ways(base, d)
            if not ways:
                down = self._ways(d, base)
                if down:
                    raise Held(f"it reads {d} from {base}: through {down[0][-1].said()} one row of {base} has several rows of {d}")
                raise Held(f"no relationship of the file leads from {base} to {d}")
            if len(ways) > 1:
                raise Held(f"more than one chain of relationships leads from {base} to {d} ({', '.join(w[0].name for w in ways[:3])})")
            for x in ways[0]:
                self._must_hold(x)
                if x not in links:
                    links.append(x)
            t = self.s.datasets[d]["table"]
            if t is None:
                raise Held(f"dataset {d}: {self.s.datasets[d]['why']}")
            if sum(1 for o in self.s.datasets.values() if o["table"] is not None and o["table"].name == t.name) > 1:
                raise Held(f"{t.name} is several datasets in the file, and a model has the table once")
        return links


def _walk(e):
    """Every node of a resolved tree, those inside its aggregations too."""
    stack = [e]
    while stack:
        x = stack.pop()
        if isinstance(x, Agg):
            stack += [x.value, x.cond]
        elif isinstance(x, (tuple, list)):
            if isinstance(x, tuple) and x and isinstance(x[0], str):
                yield x
            stack.extend(x)


def columns(e) -> list[Col]:
    out: list[Col] = []
    stack = [e]
    while stack:
        x = stack.pop()
        if isinstance(x, Agg):
            stack += [x.value, x.cond]
        elif isinstance(x, tuple) and x and x[0] == "col":
            out.append(x[1])
        elif isinstance(x, (tuple, list)):
            stack.extend(x)
    return out


def aggregates(e) -> list[Agg]:
    out, stack = [], [e]
    while stack:
        x = stack.pop()
        if isinstance(x, Agg):
            out.append(x)
        elif isinstance(x, (tuple, list)):
            stack.extend(reversed(x))
    return out


# ------------------------------------------------------------------ types -----------------------------------------

def _top(*kinds: str) -> str:
    return max(kinds, key=_RANK.get)


def type_of(e, true_division: bool) -> str:
    """int, fixed or real, as the source's SQL has it; raises Held for a whole division nobody says the result of."""
    k = e[0]
    if k == "num":
        return "int" if "." not in e[1] else "fixed"
    if k == "col":
        return e[1].kind
    if k == "agg":
        a = e[1]
        if a.fn in ("COUNT", "COUNT_IF"):
            return "int"
        t = type_of(a.value, true_division)
        return "fixed" if a.fn == "AVG" and t == "int" else t
    if k == "op":
        a, b = type_of(e[2], true_division), type_of(e[3], true_division)
        if e[1] == "/" and a == b == "int":
            if not true_division:
                raise Held("it divides a whole number by a whole number, and the file does not say whether the decimals are kept "
                           "(some platforms cut them); write 1.0 * in front of it if they are")
            return "fixed"
        return _top(a, b) if a in _RANK and b in _RANK else "other"
    if k == "double":
        return "real"
    if k in ("coalesce", "nullif", "div0", "div0null"):
        a, b = type_of(e[1], true_division), type_of(e[2], true_division)
        if k.startswith("div0"):
            return "fixed" if a == b == "int" else (_top(a, b) if a in _RANK and b in _RANK else "other")
        return a if k == "nullif" or b == "null" else _top(a, b) if a in _RANK and b in _RANK else (a if a == b else "other")
    if k == "case":
        kinds = {type_of(v, true_division) for _, v in e[1]} | {type_of(e[2], true_division)}
        kinds.discard("null")
        return _top(*kinds) if kinds and kinds <= set(_RANK) else (next(iter(kinds)) if len(kinds) == 1 else "other")
    return {"str": "text", "date": "date", "bool": "bool", "null": "null"}.get(k, "bool")


# ------------------------------------------------------------------ DAX -------------------------------------------

@dataclass
class Val:
    """A number in DAX. tests: what must hold for the SQL value not to be NULL; exact: the DAX is BLANK just then."""
    dax: str
    kind: str
    tests: tuple = ()
    exact: bool = True
    op: bool = False             # needs brackets inside another operation
    raw: str = ""                # a count before COALESCE: a divisor needs no 0 in the place of nothing
    sure: bool = True            # False: some rows give a whole number and some a fixed decimal (IF, COALESCE)

    def filled(self) -> str:
        """The DAX that is BLANK exactly where the SQL is NULL."""
        return self.dax if self.exact or not self.tests else f"IF({' && '.join(self.tests)}, {self.dax})"

    def b(self) -> str:
        return f"({self.dax})" if self.op else self.dax


_NOT = {"=": "<>", "<>": "=", "<": ">=", ">=": "<", ">": "<=", "<=": ">"}


def _passes_zero(op: str, number: float) -> bool:
    return {"=": 0 == number, "<>": 0 != number, "<": 0 < number, ">": 0 > number, "<=": 0 <= number, ">=": 0 >= number}[op]


class Writer:
    """DAX for a resolved tree. One Writer per measure."""

    def __init__(self, scope: Scope):
        self.s = scope
        self.parts: list[tuple[str, bool]] = []      # expressions that can be used more than once, in order
        self.notes: list[str] = []
        self.counts: list[tuple[str, str, str]] = []  # (what to count, table, column): "text" or "decimals"
        self.base: str | None = None                  # inside an aggregation: its dataset

    # ---- shared pieces

    def note(self, text: str) -> None:
        if text not in self.notes:
            self.notes.append(text)

    def keep(self, dax: str, op: bool = False) -> str:
        """A stand-in for an expression; a VAR when it ends up used more than once."""
        if (dax, op) in self.parts:
            return f"\x01{self.parts.index((dax, op))}\x02"
        self.parts.append((dax, op))
        return f"\x01{len(self.parts) - 1}\x02"

    def finish(self, dax: str) -> str:
        names = []
        for n in range(len(self.parts) - 1, -1, -1):
            mark, (body, op) = f"\x01{n}\x02", self.parts[n]
            uses = dax.count(mark) + sum(b.count(mark) for _, b in names)
            if uses > 1:
                name = f"__v{n + 1}"
                names = [(a, b.replace(mark, name)) for a, b in names] + [(name, body)]
                dax = dax.replace(mark, name)
            elif uses:
                body = f"({body})" if op else body
                dax = dax.replace(mark, body)
                names = [(a, b.replace(mark, body)) for a, b in names]
        return "".join(f"VAR {a} = {b} " for a, b in reversed(names)) + ("RETURN " if names else "") + dax

    def need(self, what: str, c: Col) -> None:
        if (what, c.table, c.name) not in self.counts:
            self.counts.append((what, c.table, c.name))

    def ref(self, c: Col) -> str:
        if c.kind == "fixed":
            self.need("decimals", c)
        r = column_ref(c.table, c.name)
        return r if c.dataset == self.base else f"RELATED({r})"

    def double(self, v: Val) -> Val:
        if v.kind != "fixed":
            return v
        return Val(f"CONVERT({v.dax}, DOUBLE)", "real", v.tests, not v.tests, False)

    # ---- numbers, in a row or over aggregations

    def number(self, e) -> Val:
        k = e[0]
        if k == "num":
            return Val(e[1], "int" if "." not in e[1] else "real", op=e[1].startswith("-"))
        if k == "col":
            c = e[1]
            if c.kind not in NUMBERS:
                raise Held(f"{c.table}.{c.name} is {_WORD[c.kind]} and a number is needed")
            r = self.ref(c)
            return Val(r, c.kind, (f"NOT ISBLANK({r})",))
        if k == "agg":
            return self.aggregated(e[1])
        if k == "null":
            return Val("BLANK()", "int", ("FALSE()",))
        if k == "double":
            v = self.number(e[1])
            return self.double(v) if v.kind == "fixed" else Val(v.dax, v.kind, v.tests, v.exact, v.op, sure=v.sure)
        if k == "op":
            return self.operation(*e[1:])
        if k == "coalesce":
            a, b = self.number(e[1]), self.number(e[2])
            if not a.tests:
                return a
            x = f"COALESCE({a.filled()}, {b.filled()})"
            return Val(x, _top(a.kind, b.kind), self._blank_test(x) if b.tests else (), sure=a.sure and b.sure and a.kind == b.kind)
        if k == "nullif":
            a = self.number(e[1])
            if e[2][0] != "num":
                raise Held("it uses NULLIF with something other than a number")
            x = self.again(a)
            return self.filled_part(f"IF({' && '.join((*x.tests, f'{x.b()} <> {e[2][1]}'))}, {x.dax})", a.kind, a.sure)
        if k in ("div0", "div0null"):
            a, b = self.divisible(self.number(e[1]), self.number(e[2]))
            a, b = self.again(a), self.again(b)
            tests = a.tests + (b.tests if k == "div0" else ())
            q = f"DIVIDE({a.dax}, {b.filled()}, 0)"
            return self.filled_part(f"IF({' && '.join(tests)}, {q})", "real") if tests else Val(q, "real")
        if k == "case":
            return self.case(e)
        if k in ("str", "date", "bool"):
            raise Held("it has text, a date or TRUE/FALSE where a number is needed")
        raise Held("it uses a comparison as a number")

    def again(self, v: Val) -> Val:
        """The value as something that can be written twice."""
        if self.base is not None or not v.op and "\x01" not in v.dax and "(" not in v.dax:
            return v
        if re.fullmatch(r"\x01\d+\x02", v.dax):
            return v
        part = self.keep(v.filled(), v.op and (v.exact or not v.tests))
        return Val(part, v.kind, (f"NOT ISBLANK({part})",) if v.tests else (), sure=v.sure)

    def _blank_test(self, dax: str) -> tuple:
        return (f"NOT ISBLANK({dax})",)

    def filled_part(self, dax: str, kind: str, sure: bool = True) -> Val:
        """An expression that is BLANK just where the SQL is NULL, used once or more."""
        x = dax if self.base is not None else self.keep(dax)
        return Val(x, kind, self._blank_test(x), sure=sure)

    def divisible(self, a: Val, b: Val) -> tuple[Val, Val]:
        """DIVIDE of a fixed decimal by another kind of number gives four decimals: the fixed one becomes a double first."""
        if (a.kind == "fixed") != (b.kind == "fixed") or not (a.sure and b.sure):
            return self.double(a), self.double(b)
        return a, b

    def operation(self, op: str, x, y) -> Val:
        if op == "/":
            return self.division(x, y)
        a, b = self.number(x), self.number(y)
        if op == "*":
            if "fixed" in (a.kind, b.kind) and "real" in (a.kind, b.kind):
                a, b = self.double(a), self.double(b)
            kind = "real" if a.kind == b.kind == "fixed" else _top(a.kind, b.kind)
            return Val(f"{a.b()} * {b.b()}", kind, tuple(dict.fromkeys(a.tests + b.tests)), (a.exact or not a.tests) and (b.exact or not b.tests), True,
                       sure=a.sure and b.sure)
        if a.tests or b.tests:
            a, b = self.again(a), self.again(b)
        tests = tuple(dict.fromkeys(a.tests + b.tests))
        return Val(f"{a.b()} {op} {b.b()}", _top(a.kind, b.kind), tests, not tests, True, sure=a.sure and b.sure)

    def division(self, x, y) -> Val:
        if self.base is not None:                                 # row by row: only a power of ten, which is exact
            if y[0] != "num" or not re.fullmatch(r"10{1,6}(\.0*)?", y[1]):
                raise Held("it divides row by row before it adds up; only a division by 10, 100 and so on up to 1000000 is translated there")
            a = self.double(self.number(x))
            return Val(f"{a.b()} / {y[1]}", "real", a.tests, not a.tests, True)
        bare = not (y[0] == "nullif" and y[2][0] == "num" and float(y[2][1]) == 0)
        n, d = self.number(x), self.number(y if bare else y[1])
        if y[0] == "num":
            if float(y[1]) == 0:
                raise Held("it divides by zero")
        elif bare and y[0] != "double" or (y[0] == "double" and y[1][0] != "nullif"):
            self.note(ZERO_NOTE)
        if d.kind == "real" and any(c.kind == "real" for c in columns(y)):
            self.note(FLOAT_NOTE)
        n, d = self.divisible(n, d)
        return self.filled_part(f"DIVIDE({n.filled()}, {d.raw or d.filled()})", "real")

    def case(self, e) -> Val:
        arms = [(self.true(c), self.number(v)) for c, v in e[1]]
        last = self.number(e[2])
        kinds = {v.kind for _, v in arms} | {last.kind}
        if "fixed" in kinds and "real" in kinds:                  # one kind on every arm
            arms, last = [(c, self.double(v)) for c, v in arms], self.double(last)
        null = e[2] == ("null",)
        dax = "" if null else last.filled()
        for c, v in reversed(arms):
            dax = f"IF({c}, {v.filled()}{', ' + dax if dax else ''})"
        nullable = null or last.tests or any(v.tests for _, v in arms)
        kind = _top(*[v.kind for _, v in arms], *([] if null else [last.kind]))
        sure = len({v.kind for _, v in arms} | (set() if null else {last.kind})) == 1 and last.sure and all(v.sure for _, v in arms)
        return self.filled_part(dax, kind, sure) if nullable else Val(dax, kind, sure=sure)

    # ---- conditions: DAX that is TRUE just where the SQL condition is TRUE (or FALSE, want=False), never on NULL

    def true(self, e, want: bool = True, inner: bool = False) -> str:
        k = e[0]
        if k == "not":
            return self.true(e[1], not want, inner)
        if k in ("and", "or"):
            both = (k == "and") == want                          # NOT (a AND b) is NOT a OR NOT b, with NULL too
            x = f"{self.true(e[1], want, both)}{' && ' if both else ' || '}{self.true(e[2], want, both)}"
            return f"({x})" if inner and not both else x
        if k == "isnull":
            return self.is_null(e[1], want)
        if k == "between":
            return self.true(("and", ("cmp", ">=", e[1], e[2]), ("cmp", "<=", e[1], e[3])), want, inner)
        if k == "in":
            tree = None
            for x in e[2]:
                one = ("cmp", "=", e[1], x)
                tree = one if tree is None else ("or", tree, one)
            return self.true(tree, want, inner)
        if k == "cmp":
            return self.compare(e[1] if want else _NOT[e[1]], e[2], e[3])
        if k == "bool":
            return "TRUE()" if e[1] == want else "FALSE()"
        if k == "col" and e[1].kind == "bool":
            return f"{self.ref(e[1])} == {'TRUE()' if want else 'FALSE()'}"
        raise Held("it uses a value as a condition")

    def is_null(self, e, want: bool) -> str:
        if e[0] == "col":
            r = self.ref(e[1])
            return f"ISBLANK({r})" if want else f"NOT ISBLANK({r})"
        v = self.number(e)
        if not v.tests:
            return "FALSE()" if want else "TRUE()"
        v = self.again(v)
        return f"{'' if want else 'NOT '}ISBLANK({v.filled()})"

    def compare(self, op: str, a, b) -> str:
        if a[0] in ("num", "str", "date", "bool", "null") and b[0] not in ("num", "str", "date", "bool", "null"):
            return self.compare({"<": ">", ">": "<", "<=": ">=", ">=": "<="}.get(op, op), b, a)
        if "null" in (a[0], b[0]):
            raise Held("it compares with NULL, which is never true; IS NULL is the way to ask")
        kind = a[1].kind if a[0] == "col" else None
        if b[0] == "bool" and a[0] in ("cmp", "and", "or", "not", "isnull", "in", "between") and op in ("=", "<>"):
            return f"({self.true(a, b[1] == (op == '='))})"       # a TRUE/FALSE field that is itself a condition
        if b[0] == "bool" and kind == "bool":
            if op not in ("=", "<>"):
                raise Held("it compares TRUE/FALSE by size")
            return f"{self.ref(a[1])} == {'TRUE()' if b[1] == (op == '=') else 'FALSE()'}"
        if kind == "text":
            if b[0] != "str":
                raise Held("it compares a text column with something other than fixed text")
            if op not in ("=", "<>"):
                raise Held("it compares text by order, which depends on the platform's sorting")
            if not b[1] or b[1] != b[1].strip() or not b[1].isprintable():
                raise Held("it compares with an empty text or one with spaces at its ends, which a model reads in another way")
            self.need("text", a[1])
            r, lit = self.ref(a[1]), '"' + b[1].replace('"', '""') + '"'
            return f"EXACT({r}, {lit})" if op == "=" else f"NOT ISBLANK({r}) && NOT EXACT({r}, {lit})"
        if kind == "date" and b[0] in ("date", "str"):
            from .metric_sql import is_date
            if not is_date(b[1]):
                raise Held(f"the date {b[1]!r} is not read (year-month-day, from 1900-03-01)")
            y, m, d = (int(x) for x in b[1].split("-"))
            r = self.ref(a[1])
            return f"{'' if op in ('=', '>', '>=') else f'NOT ISBLANK({r}) && '}{r} {op} DATE({y}, {m}, {d})"
        if kind in ("date", "time", "bool"):
            raise Held("it compares a date with a time, which depends on the time zone and the precision" if kind == "time"
                       else f"it compares {_WORD[kind]} with something that is not one")
        if b[0] in ("str", "date"):
            raise Held("it compares a number, or something computed, with text or a date")
        x, y = self.number(a), self.number(b)
        if b[0] == "num" and (x.exact or not x.tests):
            skip = not x.tests or not _passes_zero(op, float(b[1]))
            if skip:
                return f"{x.b()} {op} {b[1]}"
        if self.base is None:
            x, y = self.again(x), self.again(y)
        return " && ".join([*dict.fromkeys(x.tests + y.tests), f"{x.b()} {op} {y.b()}"])

    # ---- aggregations

    def aggregated(self, a: Agg) -> Val:
        if self.base is not None:
            raise Held("it has an aggregation inside an aggregation")
        self.base = a.base
        try:
            return self._aggregated(a)
        finally:
            self.base = None

    def _count(self, core: str) -> Val:
        part = self.keep(core)
        return Val(f"COALESCE({part}, 0)", "int", raw=part)

    def _aggregated(self, a: Agg) -> Val:
        table = table_ref(self.s.datasets[a.base]["table"].name)
        cond = self.true(a.cond) if a.cond is not None else None
        plain = a.value is not None and a.value[0] == "col" and a.value[1].dataset == a.base
        own = all(c.dataset == a.base for c in columns(a.cond))

        def over(core: str) -> str:
            return f"CALCULATE({core}, KEEPFILTERS({cond}))" if cond else core

        def rows(*more: str) -> str:
            tests = [x for x in ((f"({cond})" if more and " || " in cond else cond) if cond else None, *more) if x]
            return f"FILTER({table}, {' && '.join(tests)})" if tests else table

        if a.value is None:                                       # the rows
            n = over(f"COUNTROWS({table})") if own else f"COUNTROWS({rows()})"
            if a.fn == "COUNT_IF" and self.s.fmt == "snowflake":
                self.note(COUNT_IF_NOTE)
                part = self.keep(n)
                return Val(part, "int", self._blank_test(part))
            return self._count(n)
        if a.fn in ("COUNT", "MIN", "MAX") and a.value[0] == "col":
            c = a.value[1]
            if a.fn == "COUNT":
                if a.distinct:
                    if c.kind == "time":
                        raise Held(f"it counts different times, and {TIME_NOTE}")
                    if c.kind == "text":
                        self.need("text", c)
                if plain and own:
                    r = self.ref(c)
                    return self._count(over(f"DISTINCTCOUNTNOBLANK({r})" if a.distinct else f"COUNTA({r})" if c.kind == "bool" else f"COUNT({r})"))
                if a.distinct:
                    raise Held("it counts the different values of a column with a condition on another table, which is not translated")
                return self._count(f"COUNTROWS({rows(f'NOT ISBLANK({self.ref(c)})')})")
            if c.kind in ("text", "bool"):
                raise Held(f"it takes {a.fn} of a {'text' if c.kind == 'text' else 'TRUE/FALSE'} column, which "
                           + ("depends on the platform's sorting" if c.kind == "text" else "DAX does not take"))
            if c.kind == "time":
                self.note(TIME_NOTE)
            r = self.ref(c)
            part = self.keep(over(f"{a.fn}({r})") if plain and own else f"{a.fn}X({rows()}, {r})")
            return Val(part, c.kind, self._blank_test(part))
        if a.distinct:
            raise Held(f"{a.fn}(DISTINCT ...) is translated only for the count of one column")
        v = self.number(a.value)
        if a.fn == "COUNT":
            n = rows(*v.tests) if v.tests else rows()
            return self._count(f"COUNTROWS({n})")
        if a.fn in ("MIN", "MAX"):
            part = self.keep(f"{a.fn}X({rows()}, {v.filled()})")
            return Val(part, v.kind, self._blank_test(part), sure=v.sure)
        total = over(f"SUM({v.dax})") if plain and own else f"SUMX({rows()}, {v.filled()})"
        if a.fn == "AVG":
            n = over(f"COUNT({v.dax})") if plain and own else f"COUNTROWS({rows(*v.tests)})"
            if v.kind == "fixed":
                total = f"CONVERT({total}, DOUBLE)"
            part = self.keep(f"DIVIDE({total}, {n})")
            return Val(part, "real", self._blank_test(part))
        part = self.keep(total)
        return Val(part, v.kind, self._blank_test(part), sure=v.sure)


@dataclass
class Measure:
    dax: str
    kind: str                    # count, int, fixed, real, date, time
    base: str                    # the dataset the measure belongs to
    tree: tuple
    links: list
    columns: list
    notes: list
    needs_count: list            # [("text" or "decimals", table, column)]


def translate(scope: Scope, name: str, dataset: str | None, sql: str) -> Measure:
    """The measure of one metric, or Held with the reason."""
    r = Resolver(scope)
    tree = r.scalar(parse(sql), dataset, (name,))
    aggs = aggregates(tree)
    if not aggs:
        raise Held("it adds nothing up")
    bases = list(dict.fromkeys(a.base for a in aggs))
    _connected(scope, bases)
    for x in _walk(tree):
        if x[0] == "op" and x[1] == "/":
            type_of(x, scope.true_division)
    if tree[0] != "agg" and type_of(tree, scope.true_division) not in NUMBERS:
        raise Held("its answer is not a number")
    w = Writer(scope)
    v = w.number(tree)
    if tree[0] == "agg" and tree[1].fn in ("COUNT", "COUNT_IF"):
        dax, kind = w.finish("\x010\x02"), "count"               # a count on its own stays empty where there is nothing
    else:
        dax, kind = w.finish(v.filled()), v.kind
    links = list(dict.fromkeys(x for a in aggs for x in a.links))
    return Measure(dax, kind, bases[0], tree, links, list(dict.fromkeys(columns(tree))), r.notes + w.notes, w.counts)


def _connected(s: Scope, bases: list[str]) -> None:
    """Tables whose sums meet in one metric are related in the model too, or a report would repeat one side's total."""
    seen, todo = {bases[0]}, [bases[0]]
    while todo:
        d = todo.pop()
        for x in s.links:
            if x.ok and d in (x.child, x.parent):
                other = x.parent if d == x.child else x.child
                if other not in seen:
                    seen.add(other)
                    todo.append(other)
    for b in bases[1:]:
        if b not in seen:
            bad = next((x for x in s.links if not x.ok and {x.child, x.parent} & {b} and {x.child, x.parent} & (seen | {bases[0]})), None)
            raise Held(f"it puts {bases[0]} and {b} together: it needs {bad.said()}, and {bad.why}" if bad else
                       f"it puts {bases[0]} and {b} together, and no relationship that holds leads between them")
