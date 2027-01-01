"""OSSMIG2: a small reference for the DAX metric_dax.py writes, worked out on rows in plain Python. It is not a DAX engine: it
knows the functions below and nothing else, and each rule is from a page on learn.microsoft.com (read 1 January 2027), not from
running DAX. It shares no code with fabric_backend.

    BLANK            + and - read it as 0 unless both are blank; * gives BLANK; 5/BLANK and 0/BLANK are no number
                     (power-bi/connect-data/desktop-data-types, "Handling blanks")
    comparisons      BLANK is 0, "" , FALSE or 1899-12-30, but not for == (dax/dax-operator-reference)
    text             no upper and lower case in =, one spelling kept, spaces at the end dropped (desktop-data-types, "Text type");
                     EXACT sees upper and lower case (dax/exact-function-dax)
    fixed decimals   four decimals; what each operation gives is the page's table (desktop-data-types, implicit conversions)
    SUM, MIN, MAX    skip blanks; COUNT, COUNTA count what is not blank; COUNTROWS of no rows is BLANK (their own pages)
    SUM of blanks    BLANK; no page says it: taken as so, a step of docs/LIVE-TEST.md
    DIVIDE           the third argument, or BLANK, when the divisor is zero or blank (dax/divide-function-dax, the best practice)
    KEEPFILTERS      the filter is added to the ones already there (dax/keepfilters-function-dax)
    RELATED          the one row the foreign key finds, else BLANK (dax/related-function-dax)"""
from __future__ import annotations

import datetime
import re
from decimal import ROUND_HALF_UP, Decimal

ZERO_DAY = datetime.date(1899, 12, 30)
_TOKEN = re.compile(r"""\s+|(?P<num>\d+(?:\.\d+)?)|(?P<str>"(?:[^"]|"")*")|(?P<table>'(?:[^']|'')+')|(?P<col>\[(?:[^\]]|\]\])+\])
    |(?P<word>[A-Za-z_]\w*)|(?P<sign>==|<>|<=|>=|&&|\|\||[-+*/(),=<>])""", re.X)


class Fixed(Decimal):
    """A fixed decimal number: four decimals."""


def fixed(x) -> Fixed:
    return Fixed(Decimal(str(x)).quantize(Decimal("0.0001"), ROUND_HALF_UP))


def _tokens(text: str) -> list:
    out, at = [], 0
    while at < len(text):
        m = _TOKEN.match(text, at)
        assert m, f"not DAX this reference reads: {text[at:at + 30]!r}"
        at = m.end()
        if m.lastgroup:
            out.append((m.lastgroup, m.group()))
    return out


class _Parser:
    LEVELS = (("||",), ("&&",), ("=", "==", "<>", "<", ">", "<=", ">="), ("+", "-"), ("*", "/"))

    def __init__(self, text):
        self.t, self.i = _tokens(text), 0

    def sign(self, *s):
        if self.i < len(self.t) and self.t[self.i][0] == "sign" and self.t[self.i][1] in s:
            self.i += 1
            return self.t[self.i - 1][1]
        return None

    def word(self, w):
        if self.i < len(self.t) and self.t[self.i] == ("word", w):
            self.i += 1
            return True
        return False

    def whole(self):
        e = self.block()
        assert self.i == len(self.t), f"left over: {self.t[self.i:]}"
        return e

    def block(self):
        names = []
        while self.word("VAR"):
            name = self.t[self.i][1]
            assert re.fullmatch(r"(__)?[A-Za-z][A-Za-z0-9]*", name), name
            self.i += 1
            assert self.sign("=")
            names.append((name, self.level(0)))
        if names:
            assert self.word("RETURN")
            return ("let", names, self.level(0))
        return self.level(0)

    def level(self, n):
        if n == 2 and self.word("NOT"):
            return ("not", self.level(2))
        if n == len(self.LEVELS):
            return self.one()
        e = self.level(n + 1)
        while (s := self.sign(*self.LEVELS[n])):
            e = ("bin", s, e, self.level(n + 1))
        return e

    def one(self):
        if self.sign("-"):
            return ("bin", "-", ("lit", 0), self.one())
        if self.sign("("):
            e = self.level(0)
            assert self.sign(")")
            return e
        kind, text = self.t[self.i]
        self.i += 1
        if kind == "num":
            return ("lit", int(text) if "." not in text else float(text))
        if kind == "str":
            return ("lit", text[1:-1].replace('""', '"'))
        if kind == "table":
            name = text[1:-1].replace("''", "'")
            if self.i < len(self.t) and self.t[self.i][0] == "col":
                self.i += 1
                return ("col", name, self.t[self.i - 1][1][1:-1].replace("]]", "]"))
            return ("table", name)
        assert kind == "word", text
        if self.sign("("):
            args = []
            while not self.sign(")"):
                args.append(self.level(0))
                self.sign(",")
            return ("call", text, args)
        return ("var", text)


class Model:
    """tables: {name: [row dicts]}, kinds: {(table, column): int fixed real text bool date}, links: [(child, fk, parent, key)]."""

    def __init__(self, tables, kinds, links=()):
        self.kinds, self.links = kinds, list(links)
        self.rows = {t: [dict(r) for r in rows] for t, rows in tables.items()}
        for (t, c), k in kinds.items():
            first = {}
            for r in self.rows[t]:
                v = r[c]
                if v is None:
                    continue
                if k == "text":
                    v = v.rstrip(" ")
                    v = first.setdefault(v.lower(), v)
                r[c] = fixed(v) if k == "fixed" else float(v) if k == "real" else bool(v) if k == "bool" else v
        self.up = {}
        for child, fk, parent, key in self.links:
            found = {r[key]: r for r in self.rows[parent]}
            self.up[(child, parent)] = {id(r): found.get(r[fk]) for r in self.rows[child]}

    # filters: {table: (the ids of the rows that pass, whether a row of another table that finds none here passes)}
    def group(self, table, column, value) -> dict:
        return {table: ({id(r) for r in self.rows[table] if r[column] == value}, value is None)}

    def passes(self, table, row, filters) -> bool:
        if table in filters and id(row) not in filters[table][0]:
            return False
        for child, _fk, parent, _key in self.links:
            if child == table:
                p = self.up[(child, parent)][id(row)]
                if p is None:
                    if not self._none(parent, filters):
                        return False
                elif not self.passes(parent, p, filters):
                    return False
        return True

    def _none(self, table, filters) -> bool:
        return (table not in filters or filters[table][1]) and all(self._none(p, filters) for c, _f, p, _k in self.links if c == table)

    def value(self, dax: str, filters: dict | None = None):
        return self.ev(_Parser(dax).whole(), filters or {}, None, {})

    # ---- evaluation: f the filters, r the row (table, row) or None, v the variables

    def ev(self, e, f, r, v):
        k = e[0]
        if k == "lit":
            return e[1]
        if k == "let":
            for name, x in e[1]:
                v = {**v, name: self.ev(x, f, r, v)}
            return self.ev(e[2], f, r, v)
        if k == "var":
            return v[e[1]]
        if k == "not":
            return not self.truth(self.ev(e[1], f, r, v))
        if k == "col":
            assert r is not None and r[0] == e[1], f"{e[1]}[{e[2]}] has no row here"
            return r[1][e[2]]
        if k == "bin":
            return self.binary(e, f, r, v)
        assert k == "call", e
        return getattr(self, "f_" + e[1])(e[2], f, r, v)

    @staticmethod
    def truth(x) -> bool:
        assert x is None or isinstance(x, bool), x
        return bool(x)

    def binary(self, e, f, r, v):
        op = e[1]
        if op in ("&&", "||"):
            a = self.truth(self.ev(e[2], f, r, v))
            return (a and self.truth(self.ev(e[3], f, r, v))) if op == "&&" else (a or self.truth(self.ev(e[3], f, r, v)))
        a, b = self.ev(e[2], f, r, v), self.ev(e[3], f, r, v)
        if op in ("+", "-", "*", "/"):
            return arithmetic(op, a, b)
        if op == "==":
            return (a is None) == (b is None) and (a is None or self.same(a, b))
        like = a if a is not None else b
        zero = "" if isinstance(like, str) else False if isinstance(like, bool) else ZERO_DAY if isinstance(like, datetime.date) else 0
        a, b = zero if a is None else a, zero if b is None else b
        if isinstance(a, str) or isinstance(b, str):
            a, b = a.rstrip(" ").lower(), b.rstrip(" ").lower()
        elif not isinstance(a, datetime.date):
            assert isinstance(a, bool) == isinstance(b, bool), "TRUE/FALSE is compared with a number"
            a, b = float(a), float(b)
        return {"=": a == b, "<>": a != b, "<": a < b, ">": a > b, "<=": a <= b, ">=": a >= b}[op]

    @staticmethod
    def same(a, b) -> bool:
        return a.lower() == b.lower() if isinstance(a, str) else float(a) == float(b) if not isinstance(a, datetime.date) else a == b

    # ---- tables

    def table(self, e, f, r, v):
        """(table name, rows)"""
        if e[0] == "table":
            return e[1], [x for x in self.rows[e[1]] if self.passes(e[1], x, f)]
        assert e[0] == "call" and e[1] == "FILTER", e
        name, rows = self.table(e[2][0], f, r, v)
        return name, [x for x in rows if self.truth(self.ev(e[2][1], f, (name, x), v))]

    def cells(self, e, f):
        assert e[0] == "col", e
        return [x[e[2]] for x in self.table(("table", e[1]), f, None, {})[1] if x[e[2]] is not None], self.kinds[(e[1], e[2])]

    def f_COUNTROWS(self, a, f, r, v):
        return len(self.table(a[0], f, r, v)[1]) or None

    def f_COUNT(self, a, f, r, v):
        cells, kind = self.cells(a[0], f)
        assert kind != "bool", "COUNT does not take TRUE/FALSE"
        return len(cells) or None

    def f_COUNTA(self, a, f, r, v):
        return len(self.cells(a[0], f)[0]) or None

    def f_DISTINCTCOUNTNOBLANK(self, a, f, r, v):
        return len(set(self.cells(a[0], f)[0])) or None

    def f_SUM(self, a, f, r, v):
        cells, kind = self.cells(a[0], f)
        assert kind in ("int", "fixed", "real")
        return total(cells)

    def _most(self, pick, cells, kind):
        assert kind not in ("bool", "text")
        return pick(cells) if cells else None

    def f_MIN(self, a, f, r, v):
        return self._most(min, *self.cells(a[0], f))

    def f_MAX(self, a, f, r, v):
        return self._most(max, *self.cells(a[0], f))

    def _each(self, a, f, r, v):
        name, rows = self.table(a[0], f, r, v)
        return [y for x in rows if (y := self.ev(a[1], f, (name, x), v)) is not None]

    def f_SUMX(self, a, f, r, v):
        return total(self._each(a, f, r, v))

    def f_MINX(self, a, f, r, v):
        return min(self._each(a, f, r, v), default=None)

    def f_MAXX(self, a, f, r, v):
        return max(self._each(a, f, r, v), default=None)

    def f_CALCULATE(self, a, f, r, v):
        assert r is None and len(a) == 2 and a[1][0] == "call" and a[1][1] == "KEEPFILTERS", a
        cond = a[1][2][0]
        tables = set(re.findall(r"\('col', '((?:[^'\\]|\\.)*)'", repr(cond)))
        assert len(tables) == 1, "a filter in CALCULATE reads the columns of one table"
        t = tables.pop()
        now = f.get(t, ({id(x) for x in self.rows[t]}, True))
        mine = {id(x) for x in self.rows[t] if self.truth(self.ev(cond, {}, (t, x), v))}
        return self.ev(a[0], {**f, t: (now[0] & mine, False)}, r, v)

    # ---- values

    def f_RELATED(self, a, f, r, v):
        _, table, column = a[0]
        t, row = r
        ways = [[]]
        while ways:                                                # the one chain of relationships up to that table
            way = ways.pop(0)
            at, x = (way[-1] if way else (t, row))
            if at == table:
                return None if x is None else x[column]
            for child, _fk, parent, _key in self.links:
                if child == at:
                    ways.append(way + [(parent, None if x is None else self.up[(child, parent)][id(x)])])
        raise AssertionError(f"no relationship from {t} to {table}")

    def f_BLANK(self, a, f, r, v):
        return None

    def f_TRUE(self, a, f, r, v):
        return True

    def f_FALSE(self, a, f, r, v):
        return False

    def f_ISBLANK(self, a, f, r, v):
        return self.ev(a[0], f, r, v) is None

    def f_IF(self, a, f, r, v):
        if self.truth(self.ev(a[0], f, r, v)):
            return self.ev(a[1], f, r, v)
        return self.ev(a[2], f, r, v) if len(a) > 2 else None

    def f_COALESCE(self, a, f, r, v):
        return next((y for x in a if (y := self.ev(x, f, r, v)) is not None), None)

    def f_EXACT(self, a, f, r, v):
        x, y = (self.ev(z, f, r, v) for z in a)
        return (x or "") == (y or "")

    def f_DATE(self, a, f, r, v):
        return datetime.date(*(x[1] for x in a))

    def f_DIVIDE(self, a, f, r, v):
        x, y = self.ev(a[0], f, r, v), self.ev(a[1], f, r, v)
        if y is None or y == 0:
            assert len(a) < 3 or a[2][0] == "lit", "the third argument of DIVIDE is a constant"
            return self.ev(a[2], f, r, v) if len(a) > 2 else None
        return None if x is None else arithmetic("/", x, y)

    def f_CONVERT(self, a, f, r, v):
        assert a[1] == ("var", "DOUBLE")
        x = self.ev(a[0], f, r, v)
        return None if x is None else float(x)


def total(cells):
    if not cells:
        return None
    if any(isinstance(x, float) for x in cells):
        return sum(float(x) for x in cells)
    return fixed(sum(Decimal(x) for x in cells)) if any(isinstance(x, Fixed) for x in cells) else sum(cells)


def arithmetic(op, a, b):
    if a is None and b is None:
        return None
    if op == "*" and (a is None or b is None):
        return None
    if op == "/":
        assert a is not None and b is not None and b != 0, "a / in DAX with a blank or a zero"
    a, b = 0 if a is None else a, 0 if b is None else b
    for x in (a, b):
        assert isinstance(x, (int, float, Decimal)) and not isinstance(x, bool), x
    fa, fb = isinstance(a, Fixed), isinstance(b, Fixed)
    real = isinstance(a, float) or isinstance(b, float)
    x, y = Decimal(str(a)), Decimal(str(b))
    out = x + y if op == "+" else x - y if op == "-" else x * y if op == "*" else x / y
    if op in ("+", "-"):
        gives_fixed = (fa or fb) and not real
    elif op == "*":
        gives_fixed = fa != fb                                     # the table: fixed * fixed is real, fixed * anything else fixed
    else:
        gives_fixed = fa != fb and not isinstance(a, float)        # fixed / other and whole / fixed are fixed; real / any is real
    if gives_fixed:
        return fixed(out)
    return int(out) if op != "/" and isinstance(a, int) and isinstance(b, int) else float(out)
