"""OSSMIG2 (1 January 2027): the SQL of one metric, read as a small tree. Behind KRUSGRAPH_MIGRATION_METRICS (metrics.py).

This reads the expressions semantic layers use in a metric and nothing more: numbers, text, dates, columns, + - * /,
comparisons, AND, OR, NOT, IN, BETWEEN, IS NULL, CASE, CAST, FILTER (WHERE ...) and a fixed list of functions. Everything
else raises Held with a reason in plain words, so a metric is either read in full or held back. Nothing is executed.

The tree is tuples:
    ("num", "1.5") ("str", "paid") ("date", "2026-01-31") ("bool", True) ("null",) ("star",)
    ("name", ("orders", "amount"))                       a column, a field or another metric, resolved in metric_dax.py
    ("op", "+", a, b) ("cmp", "=", a, b) ("and", a, b) ("or", a, b) ("not", a) ("isnull", a)
    ("in", a, (items)) ("between", a, low, high)
    ("case", ((condition, value), ...), otherwise)       IFF and IF are read as CASE
    ("coalesce", a, b) ("nullif", a, b) ("div0", a, b) ("div0null", a, b) ("double", a)
    ("agg", "SUM", distinct, value, condition) ("metric", ("orders", "revenue"))"""
from __future__ import annotations

import re

MAX_TEXT = 4000            # characters of one expression
MAX_TOKENS = 400
MAX_DEPTH = 40

AGGREGATES = {"SUM": "SUM", "AVG": "AVG", "MEAN": "AVG", "MIN": "MIN", "MAX": "MAX", "COUNT": "COUNT"}
_REFERENCES = ("MEASURE", "AGG")
_DOUBLE = ("DOUBLE", "FLOAT", "FLOAT8", "DOUBLE PRECISION")
_TOKEN = re.compile(r"""\s+|--[^\n]*|/\*.*?\*/
    |(?P<num>\d+(?:\.\d*)?(?![\w.])|\.\d+(?![\w.]))
    |(?P<str>'(?:[^']|'')*')
    |(?P<quoted>"(?:[^"]|"")+"|`(?:[^`]|``)+`)
    |(?P<word>[A-Za-z_][\w$]*)
    |(?P<sign><=|>=|<>|!=|::|[-+*/(),.=<>])""", re.X | re.S)
_DATE = re.compile(r"(\d{4})-(\d{2})-(\d{2})\Z")


class Held(ValueError):
    """The metric is not translated; str() is the reason, in plain words."""


def is_date(text: str) -> bool:
    import datetime
    if not _DATE.match(text):
        return False
    try:
        return datetime.date.fromisoformat(text) >= datetime.date(1900, 3, 1)     # DAX's DATE starts at 1900-03-01
    except ValueError:
        return False


class _Reader:
    def __init__(self, text: str):
        self.tokens: list[tuple[str, str]] = []
        at = 0
        while at < len(text):
            m = _TOKEN.match(text, at)
            if m is None:
                raise Held(f"its SQL has a sign that is not read ({text[at]!r})")
            at = m.end()
            if m.lastgroup:
                self.tokens.append((m.lastgroup, m.group()))
            if len(self.tokens) > MAX_TOKENS:
                raise Held("its SQL is too long to read")
        self.at = self.depth = 0

    # ---- tokens

    def word(self, ahead: int = 0) -> str:
        t = self.tokens[self.at + ahead] if self.at + ahead < len(self.tokens) else ("", "")
        return t[1].upper() if t[0] == "word" else ""

    def sign(self, ahead: int = 0) -> str:
        t = self.tokens[self.at + ahead] if self.at + ahead < len(self.tokens) else ("", "")
        return t[1] if t[0] == "sign" else ""

    def take_word(self, *words: str) -> bool:
        if all(self.word(n) == w for n, w in enumerate(words)):
            self.at += len(words)
            return True
        return False

    def take(self, sign: str) -> bool:
        if self.sign() == sign:
            self.at += 1
            return True
        return False

    def need(self, sign: str) -> None:
        if not self.take(sign):
            raise Held(f"its SQL is not read: {sign} was expected" + (f" at {self.tokens[self.at][1]!r}" if self.at < len(self.tokens) else " at the end"))

    def need_word(self, word: str) -> None:
        if not self.take_word(word):
            raise Held(f"its SQL is not read: {word} was expected")

    # ---- expressions, loosest first

    def expression(self):
        self.depth += 1
        if self.depth > MAX_DEPTH:
            raise Held("its SQL is nested too deeply to read")
        e = self._and()
        while self.take_word("OR"):
            e = ("or", e, self._and())
        self.depth -= 1
        return e

    def _and(self):
        e = self._not()
        while self.take_word("AND"):
            e = ("and", e, self._not())
        return e

    def _not(self):
        n = 0
        while self.take_word("NOT"):
            n += 1
        e = self._compare()
        return ("not", e) if n % 2 else e

    def _compare(self):
        e = self._add()
        if self.sign() in ("=", "<>", "!=", "<", ">", "<=", ">="):
            op = self.sign()
            self.at += 1
            return ("cmp", "<>" if op == "!=" else op, e, self._add())
        if self.take_word("IS"):
            no = self.take_word("NOT")
            if self.take_word("NULL"):
                x = ("isnull", e)
            elif self.word() in ("TRUE", "FALSE"):
                raise Held("it compares with IS TRUE or IS FALSE, which is not translated")
            else:
                raise Held("its SQL is not read: NULL was expected after IS")
            return ("not", x) if no else x
        no = self.take_word("NOT")
        if self.take_word("IN"):
            self.need("(")
            if self.word() in ("SELECT", "WITH"):
                raise Held("it reads another query inside it")
            items = [self._add()]
            while self.take(","):
                items.append(self._add())
            self.need(")")
            x = ("in", e, tuple(items))
        elif self.take_word("BETWEEN"):
            low = self._add()
            self.need_word("AND")
            x = ("between", e, low, self._add())
        elif self.word() in ("LIKE", "ILIKE", "RLIKE", "REGEXP"):
            raise Held(f"it compares text with {self.word()}, which is not translated")
        elif no:
            raise Held("its SQL is not read: IN or BETWEEN was expected after NOT")
        else:
            return e
        return ("not", x) if no else x

    def _add(self):
        e = self._times()
        while self.sign() in ("+", "-"):
            op = self.sign()
            self.at += 1
            e = ("op", op, e, self._times())
        return e

    def _times(self):
        e = self._sign()
        while self.sign() in ("*", "/"):
            op = self.sign()
            self.at += 1
            e = ("op", op, e, self._sign())
        return e

    def _sign(self):
        if self.take("-"):
            self.depth += 1
            if self.depth > MAX_DEPTH:
                raise Held("its SQL is nested too deeply to read")
            e = self._sign()
            self.depth -= 1
            return ("num", "-" + e[1]) if e[0] == "num" and not e[1].startswith("-") else ("op", "*", ("num", "-1"), e)
        if self.take("+"):
            return self._sign()
        e = self._one()
        while self.take("::"):
            e = self._cast(e)
        return e

    def _cast(self, e):
        name = self.word()
        if not name:
            raise Held("its SQL is not read: a type was expected")
        self.at += 1
        if name == "DOUBLE" and self.take_word("PRECISION"):
            name = "DOUBLE PRECISION"
        if name == "DATE" and e[0] == "str" and is_date(e[1]):
            return ("date", e[1])
        if name not in _DOUBLE or self.sign() == "(":
            raise Held(f"it changes a value to the type {name}, which can round it")
        return ("double", e)

    def _one(self):
        if self.at >= len(self.tokens):
            raise Held("its SQL ends too early")
        kind, text = self.tokens[self.at]
        if kind == "num":
            self.at += 1
            return ("num", text if not text.startswith(".") else "0" + text)
        if kind == "str":
            self.at += 1
            return ("str", text[1:-1].replace("''", "'"))
        if self.take("("):
            if self.word() in ("SELECT", "WITH"):
                raise Held("it reads another query inside it")
            e = self.expression()
            self.need(")")
            return e
        if self.take("*"):
            return ("star",)
        if kind == "word":
            w = text.upper()
            if self.sign(1) == "(":
                self.at += 2
                return self._call(w)
            if w == "CASE":
                self.at += 1
                return self._case()
            if w == "DATE" and self.at + 1 < len(self.tokens) and self.tokens[self.at + 1][0] == "str":
                day = self.tokens[self.at + 1][1][1:-1]
                if not is_date(day):
                    raise Held(f"the date {day!r} is not read (year-month-day, from 1900-03-01)")
                self.at += 2
                return ("date", day)
            if w in ("TIMESTAMP", "INTERVAL") and self.at + 1 < len(self.tokens) and self.tokens[self.at + 1][0] == "str":
                raise Held(f"it uses {w}, which is not translated")
            if w in ("TRUE", "FALSE", "NULL") and self.sign(1) != ".":
                self.at += 1
                return ("null",) if w == "NULL" else ("bool", w == "TRUE")
            if w in ("CURRENT_DATE", "CURRENT_TIMESTAMP"):
                raise Held("its value depends on today's date")
        if kind in ("word", "quoted"):
            return self._name()
        raise Held(f"its SQL is not read at {text!r}")

    def _name(self):
        parts = []
        while True:
            kind, text = self.tokens[self.at] if self.at < len(self.tokens) else ("", "")
            if kind == "quoted":
                q = text[0]
                parts.append(text[1:-1].replace(q + q, q))
            elif kind == "word":
                parts.append(text)
            elif self.sign() == "*" and parts:
                self.at += 1
                return ("star", tuple(parts))
            else:
                raise Held("its SQL is not read: a name was expected")
            self.at += 1
            if not self.take("."):
                return ("name", tuple(parts))

    def _case(self):
        base = None if self.word() == "WHEN" else self._add()
        arms, last = [], ("null",)
        while self.take_word("WHEN"):
            c = self.expression()
            if base is not None:
                c = ("cmp", "=", base, c)
            self.need_word("THEN")
            arms.append((c, self.expression()))
        if not arms:
            raise Held("its SQL is not read: WHEN was expected")
        if self.take_word("ELSE"):
            last = self.expression()
        self.need_word("END")
        return ("case", tuple(arms), last)

    def _args(self) -> list:
        args = [] if self.sign() == ")" else [self.expression()]
        while self.take(","):
            args.append(self.expression())
        self.need(")")
        return args

    def _call(self, fn: str):
        if fn in ("CAST", "TRY_CAST"):
            e = self.expression()
            self.need_word("AS")
            e = self._cast(e)
            self.need(")")
            return e
        if fn in _REFERENCES:
            args = self._args()
            if len(args) != 1 or args[0][0] != "name" or self.word() in ("FILTER", "OVER"):
                raise Held(f"{fn} is not read with anything but one metric's name")
            return ("metric", args[0][1])
        if fn in AGGREGATES or fn in ("COUNT_IF", "COUNTIF"):
            distinct = self.take_word("DISTINCT")
            args = self._args()
            if len(args) != 1:
                raise Held(f"{fn} is not read with {len(args)} arguments")
            e, cond = args[0], None
            if fn in ("COUNT_IF", "COUNTIF"):
                if distinct:
                    raise Held(f"{fn}(DISTINCT ...) is not translated")
                out = ("agg", "COUNT_IF", False, ("star",), e)
            else:
                if e[0] == "star" and (fn != "COUNT" or distinct):
                    raise Held(f"{fn}(*) is not read")
                out = ("agg", AGGREGATES[fn], distinct, e, None)
            if self.take_word("FILTER"):
                self.need("(")
                self.need_word("WHERE")
                cond = self.expression()
                self.need(")")
                out = (*out[:4], cond if out[4] is None else ("and", out[4], cond))
            if self.word() in ("OVER", "WITHIN"):
                raise Held("it is computed over a window of rows")
            return out
        args = self._args()
        if self.word() in ("OVER", "WITHIN", "FILTER"):
            raise Held("it is computed over a window of rows" if self.word() != "FILTER" else f"it uses the function {fn}, which is not translated")
        if fn in ("IFF", "IF") and len(args) in (2, 3):
            return ("case", ((args[0], args[1]),), args[2] if len(args) == 3 else ("null",))
        if fn in ("COALESCE", "NVL", "IFNULL") and len(args) >= 2:
            e = args[-1]
            for a in reversed(args[:-1]):
                e = ("coalesce", a, e)
            return e
        if fn == "ZEROIFNULL" and len(args) == 1:
            return ("coalesce", args[0], ("num", "0"))
        if fn == "NULLIFZERO" and len(args) == 1:
            return ("nullif", args[0], ("num", "0"))
        if fn == "NULLIF" and len(args) == 2:
            return ("nullif", args[0], args[1])
        if fn in ("DIV0", "DIV0NULL") and len(args) == 2:
            return (fn.lower(), args[0], args[1])
        if fn in ("TRY_DIVIDE", "SAFE_DIVIDE") and len(args) == 2:
            return ("op", "/", args[0], ("nullif", args[1], ("num", "0")))
        raise Held(f"it uses the function {fn}, which is not translated")


def parse(text: str):
    """The tree of one expression, or Held with the reason."""
    text = str(text or "").strip().rstrip(";")
    if not text:
        raise Held("it has no expression")
    if len(text) > MAX_TEXT:
        raise Held("its SQL is too long to read")
    r = _Reader(text)
    e = r.expression()
    if r.at != len(r.tokens):
        raise Held(f"its SQL is not read after {r.tokens[r.at - 1][1]!r}")
    return e
