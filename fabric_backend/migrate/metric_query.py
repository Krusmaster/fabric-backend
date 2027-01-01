"""OSSMIG2 (1 January 2027): the two queries that compare a translated metric, before and after. Behind
KRUSGRAPH_MIGRATION_METRICS (metrics.py).

`sql` writes the metric's resolved tree (metric_dax.py) as SQL again, on the source's tables in the source's dialect or on
the landed tables in T-SQL, in total and per value of one column. `dax` writes one DAX query over the model's measures.
Every one returns two columns, metric and value, so a person saves one CSV, as with compare.counting_sql. A division is
written with NULLIF, so a group with a zero divisor gives an empty value instead of stopping the query."""
from __future__ import annotations

from . import compare
from .metric_dax import Agg, Measure, Scope, aggregates, column_ref
from .metric_sql import Held

EMPTY = "(empty)"                 # the group of rows with no value in the chosen column
MAX_GROUPS = 200
_BOOL = {"tsql": ("1", "0"), "sqlserver": ("1", "0"), "sqlite": ("1", "0")}
_DOUBLE = {"databricks": "DOUBLE", "duckdb": "DOUBLE", "sqlite": "REAL", "postgres": "DOUBLE PRECISION"}


class Side:
    """One side's spelling: the dialect, a dataset's table and a column's name there."""

    def __init__(self, dialect: str, table, column):
        self.d, self.table, self._column = dialect, table, column
        base = compare.DIALECTS["snowflake" if dialect == "duckdb" else dialect]
        self.q = base["q"]
        self.lit = compare._doubled if dialect == "duckdb" else base["lit"]
        self.text = {"tsql": "VARCHAR(4000)", "sqlserver": "VARCHAR(4000)", "duckdb": "VARCHAR"}.get(dialect, base["text"])

    def column(self, c) -> str:
        return self.q(self._column(c))

    def string(self, s: str) -> str:
        return ("N" if self.d in ("tsql", "sqlserver") and not s.isascii() else "") + "'" + self.lit(s) + "'"

    def real(self, x: str) -> str:
        return f"CAST({x} AS {_DOUBLE.get(self.d, 'FLOAT')})"

    def shown(self, x: str, kind: str) -> str:
        """The value as text, the same digits on both sides: ten decimals, or the date."""
        if kind in ("date", "time"):
            return {"tsql": f"CONVERT(VARCHAR(10), {x}, 23)", "sqlserver": f"CONVERT(VARCHAR(10), {x}, 23)", "sqlite": f"substr({x}, 1, 10)",
                    "snowflake": f"TO_VARCHAR({x}, 'YYYY-MM-DD')"}.get(self.d, f"CAST(CAST({x} AS DATE) AS {self.text})")
        return f"CAST({x} AS TEXT)" if self.d == "sqlite" else f"CAST(CAST({x} AS DECIMAL(38, 10)) AS {self.text})"

    # ---- a tree as SQL; leaf(node) writes a column or an aggregation

    def expr(self, e, leaf) -> str:
        k = e[0]
        go = lambda x: self.expr(x, leaf)   # noqa: E731
        if k in ("col", "agg"):
            return leaf(e[1])
        if k == "num":
            return f"({e[1]})" if e[1].startswith("-") else e[1]
        if k == "str":
            return self.string(e[1])
        if k == "date":
            return {"tsql": f"CAST('{e[1]}' AS DATE)", "sqlserver": f"CAST('{e[1]}' AS DATE)", "sqlite": f"'{e[1]}'"}.get(self.d, f"DATE '{e[1]}'")
        if k == "null":
            return "NULL"
        if k == "bool":
            return _BOOL.get(self.d, ("TRUE", "FALSE"))[0 if e[1] else 1]
        if k == "op" and e[1] == "/":
            return self.divide(go(e[2]), go(e[3]))
        if k == "op":
            return f"({go(e[2])} {e[1]} {go(e[3])})"
        if k == "double":
            return self.real(go(e[1]))
        if k == "coalesce":
            return f"COALESCE({go(e[1])}, {go(e[2])})"
        if k == "nullif":
            return f"NULLIF({go(e[1])}, {go(e[2])})"
        if k in ("div0", "div0null"):
            a, b = go(e[1]), go(e[2])
            zero = f"CASE WHEN {a} IS NULL THEN NULL ELSE 0 END"
            return f"CASE WHEN {b} = 0{f' OR {b} IS NULL' if k == 'div0null' else ''} THEN {zero} ELSE {self.divide(a, b)} END"
        if k == "case":
            arms = " ".join(f"WHEN {self.cond(c, leaf)} THEN {go(v)}" for c, v in e[1])
            return f"CASE {arms} ELSE {go(e[2])} END"
        raise Held("it uses a condition as a value")

    def divide(self, a: str, b: str) -> str:
        if self.d in ("tsql", "sqlserver", "sqlite", "postgres", "duckdb"):
            a, b = self.real(a), self.real(b)
        return f"({a} / NULLIF({b}, 0))"

    def cond(self, e, leaf) -> str:
        k = e[0]
        go = lambda x: self.cond(x, leaf)   # noqa: E731
        if k in ("and", "or"):
            return f"({go(e[1])} {k.upper()} {go(e[2])})"
        if k == "not":
            return f"(NOT {go(e[1])})"
        if k == "isnull":
            return f"({self.expr(e[1], leaf)} IS NULL)"
        if k == "cmp":
            if e[3][0] == "bool" and e[2][0] in ("cmp", "and", "or", "not", "isnull", "in", "between"):
                return go(e[2]) if e[3][1] == (e[1] == "=") else f"(NOT {go(e[2])})"
            return f"({self.expr(e[2], leaf)} {e[1]} {self.expr(e[3], leaf)})"
        if k == "in":
            return f"({self.expr(e[1], leaf)} IN ({', '.join(self.expr(x, leaf) for x in e[2])}))"
        if k == "between":
            return f"({self.expr(e[1], leaf)} BETWEEN {self.expr(e[2], leaf)} AND {self.expr(e[3], leaf)})"
        if k == "bool":
            return "(1 = 1)" if e[1] else "(1 = 0)"
        if k == "col":
            return f"({leaf(e[1])} = {_BOOL.get(self.d, ('TRUE', 'FALSE'))[0]})"
        raise Held("it uses a value as a condition")

    def agg(self, a: Agg, leaf, empty_count_if: bool = False) -> str:
        c = self.cond(a.cond, leaf) if a.cond is not None else None
        when = lambda x: f"CASE WHEN {c} THEN {x} END" if c else x   # noqa: E731
        if a.value is None:
            n = f"COUNT({when('1')})" if c else "COUNT(*)"
            return f"NULLIF({n}, 0)" if a.fn == "COUNT_IF" and empty_count_if else n
        x = self.expr(a.value, leaf)
        from .metric_dax import type_of
        kind = type_of(a.value, True)
        if self.d in ("tsql", "sqlserver") and a.fn in ("SUM", "AVG"):
            x = self.real(x) if a.fn == "AVG" or kind == "real" else f"CAST({x} AS BIGINT)" if kind == "int" else x
        return f"{a.fn}({'DISTINCT ' if a.distinct else ''}{when(x)})"


def _from(side: Side, s: Scope, base: str, links) -> tuple[str, dict]:
    alias, text = {base: "b"}, f"{side.table(base)} b"
    for x in links:
        if x.parent in alias:
            continue
        alias[x.parent] = f"p{len(alias)}"
        on = " AND ".join(f"{alias[x.child]}.{side.q(side._column((x.child, a)))} = {alias[x.parent]}.{side.q(side._column((x.parent, b)))}"
                          for a, b in zip(x.child_cols, x.parent_cols))
        text += f" LEFT JOIN {side.table(x.parent)} {alias[x.parent]} ON {on}"
    return text, alias


def sql(side: Side, s: Scope, m: Measure, label: str, by=None, ways=None) -> str:
    """SELECT metric, value for one measure: its total, or (by: a Col, ways: {base: links up to it}) one row per value."""
    aggs = list(dict.fromkeys(aggregates(m.tree)))
    bases = list(dict.fromkeys(a.base for a in aggs))
    none = s.fmt == "snowflake"                   # its COUNT_IF is empty when no row matches; the same on both sides of the comparison
    count = lambda a: a.fn in ("COUNT", "COUNT_IF") and not (a.fn == "COUNT_IF" and none)   # noqa: E731
    parts = []
    for b in bases:
        links = list(dict.fromkeys([x for a in aggs if a.base == b for x in a.links] + list((ways or {}).get(b) or [])))
        frm, alias = _from(side, s, b, links)
        leaf = lambda c, alias=alias: f"{alias[c.dataset]}.{side.column(c)}"   # noqa: E731
        cells = [f"{side.agg(a, leaf, none) if a.base == b else 'NULL'} AS a{n}" for n, a in enumerate(aggs)]
        if by is None:
            parts.append(f"SELECT {', '.join(c for c, a in zip(cells, aggs) if a.base == b)} FROM {frm}")
        else:
            parts.append(f"SELECT {leaf(by)} AS g, {', '.join(cells)} FROM {frm} GROUP BY {leaf(by)}")
    name = side.string(f"measure|{label}")
    if by is None:
        got = lambda a: f"a{aggs.index(a)}"   # noqa: E731
        frm = " CROSS JOIN ".join(f"({p}) t{n}" for n, p in enumerate(parts))
        return f"SELECT {name} AS metric, {side.shown(side.expr(m.tree, got), m.kind)} AS value FROM {frm}"
    got = lambda a: f"COALESCE(MAX(a{aggs.index(a)}), 0)" if count(a) else f"MAX(a{aggs.index(a)})"   # noqa: E731
    first = side.string(f"measure|{label}|")
    group = f"COALESCE(CAST(g AS {side.text}), {side.string(EMPTY)})"
    metric = f"CONCAT({first}, {group})" if side.d != "sqlite" else f"{first} || {group}"
    return f"SELECT {metric} AS metric, {side.shown(side.expr(m.tree, got), m.kind)} AS value FROM ({' UNION ALL '.join(parts)}) t GROUP BY g"


def _dax_text(s: str) -> str:
    return '"' + s.replace('"', '""') + '"'


def dax(measures: list[tuple[str, str]], by=None, split=None) -> str:
    """One DAX query: a row per measure (name, kind), and per value of one column. FORMAT names a locale, so the decimal
    sign is a point whatever the model's language is (learn.microsoft.com/dax/format-function-dax)."""
    def shown(name: str, kind: str) -> str:
        ref = "[" + name.replace("]", "]]") + "]"
        pattern = "yyyy-mm-dd" if kind in ("date", "time") else "0.##########"
        return f'IF(ISBLANK({ref}), BLANK(), FORMAT({ref}, "{pattern}", "en-US"))'
    rows = [f'ROW("metric", {_dax_text("model|" + n)}, "value", {shown(n, k)})' for n, k in measures]
    if by is not None:
        col = column_ref(by.table, by.name)
        for n, k in measures:
            if split is not None and n not in split:
                continue
            group = f'IF(ISBLANK({col}), {_dax_text(EMPTY)}, {"FORMAT(" + col + ", " + _dax_text("yyyy-mm-dd" if by.kind == "date" else "0") + ", " + _dax_text("en-US") + ")" if by.kind != "text" else col})'
            rows.append(f'SELECTCOLUMNS(SUMMARIZECOLUMNS({col}, "x", {shown(n, k)}), "metric", {_dax_text("model|" + n + "|")} & {group}, "value", [x])')
    return "EVALUATE\n" + (rows[0] if len(rows) == 1 else "UNION(\n    " + ",\n    ".join(rows) + "\n)")
