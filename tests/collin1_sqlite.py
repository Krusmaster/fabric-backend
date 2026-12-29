"""COLLIN1: random SELECTs run in SQLite. One source column at a time gets other values; an output column that changes must
have that source in its mapping. Used by test_collin1_column_trace.py; the seeds make every run the same."""
from __future__ import annotations

import random
import sqlite3

TABLES = {"s.a": ["k", "a1", "a2", "n"], "s.b": ["k", "b1", "b2", "n"], "s.c": ["k", "c1", "n", "a1"]}     # k only joins


def script(r: random.Random) -> tuple[list[str], list[tuple[str, list[str]]]]:
    """(statements, [(view, its columns)]): views on views, with CTEs, joins, subqueries, unions, aggregates, windows."""
    known, statements, views = {t: list(c) for t, c in TABLES.items()}, [], []

    def column(sources):
        alias, cols = r.choice(sources)
        c = r.choice([c for c in cols if c != "k"])
        return c if sum(c in cs for _a, cs in sources) == 1 and r.random() < .6 else f"{alias}.{c}"

    def value(sources, depth=0, total=False):
        k = r.randrange(9)
        again = lambda: value(sources, depth + 1)                                       # noqa: E731
        if total:
            return f"{r.choice(['SUM', 'MAX', 'MIN'])}({value(sources, 2)})" + (" + COUNT(*)" if r.random() < .2 else "")
        if depth > 1 or k < 3:
            return column(sources)
        if k == 3:
            return f"({again()} * 3 + {again()})"
        if k == 4:
            return f"CASE WHEN {again()} > 50 THEN {again()} ELSE {again()} END"
        if k == 5:
            return f"COALESCE({again()}, {again()})"
        if k == 6:
            return f"CAST({column(sources)} AS int)"
        if k == 7:
            return f"SUM({column(sources)}) OVER (PARTITION BY {sources[0][0]}.k ORDER BY {column(sources)})"
        return str(r.randrange(100))

    def query(ctes, depth=0):
        pool, sources, text, names = [*known.items(), *ctes], [], "", ["x", "y", "z"]
        r.shuffle(names)
        n = r.choice([1, 1, 2, 2, 3])
        for i, alias in enumerate(names[:n]):
            if depth < 2 and r.random() < .25:
                q, cols = query(ctes, depth + 1)
                what = f"({q}) {alias}"
            else:
                name, cols = r.choice(pool)
                what = f"{name} {alias}"
            sources.append((alias, cols))
            text += f"FROM {what}" if i == 0 else f" {r.choice(['JOIN', 'LEFT JOIN'])} {what} ON {alias}.k = {sources[0][0]}.k"
        total, first = r.random() < .3, sources[0][0]
        if not total and n == 1 and r.random() < .2:
            return f"SELECT * {text}", list(sources[0][1])
        cols = ["k", *r.sample(["a1", "b1", "p", "q", "r", "t", "n"], r.randrange(1, 4))]
        q = f"SELECT {', '.join([f'{first}.k AS k', *(f'{value(sources, 0, total)} AS {c}' for c in cols[1:])])} {text}"
        q += f" GROUP BY {first}.k" if total else ""
        if not total and depth == 0 and r.random() < .2:
            other, others = query(ctes, 1)
            q += f" UNION ALL {other}" if len(others) == len(cols) else ""
        return q, cols

    for i in range(r.randrange(2, 6)):
        ctes: list = []
        head = ""
        for _ in range(r.randrange(0, 3)):
            q, cols = query(ctes)
            name = r.choice(["m1", "m2", "m3", "x"])
            if name not in [c for c, _cols in ctes]:
                ctes.append((name, cols))
                head += (", " if head else "WITH ") + f"{name} AS ({q})"
        q, cols = query(ctes)
        name = f"g.v{i}"
        known[name] = cols
        views.append((name, cols))
        statements.append(f"CREATE {r.choice(['VIEW', 'TABLE'])} {name} AS {head} {q};")
    return statements, views


def rows_of(statements, views, data):
    """Every output column's values, or None when SQLite refuses the SELECT or it grows too large."""
    con, ticks = sqlite3.connect(":memory:"), [0]
    con.set_progress_handler(lambda: ticks.__setitem__(0, ticks[0] + 1) or ticks[0] > 400, 1000)
    flat = lambda x: x.replace("s.", "s_").replace("g.", "g_")                          # noqa: E731
    try:
        for t, rows in data.items():
            con.execute(f"CREATE TABLE {flat(t)} ({','.join(TABLES[t])})")
            con.executemany(f"INSERT INTO {flat(t)} VALUES ({','.join('?' * len(TABLES[t]))})", rows)
        for s in statements:
            con.execute(flat(s))
        out = {}
        for name, cols in views:
            rows = con.execute(f"SELECT * FROM {flat(name)} LIMIT 3000").fetchall()
            if len(rows) >= 3000:
                return None
            out.update({f"{name}.{c}": sorted(str(row[i]) for row in rows) for i, c in enumerate(cols)})
        return out
    except sqlite3.Error:
        return None
    finally:
        con.close()


def one(seed: int) -> tuple[str, dict[str, set[str]]] | None:
    """(the script, {output column: the source columns that changed it}), or None when the SELECT could not be run."""
    r = random.Random(seed)
    statements, views = script(r)
    new = lambda: r.randrange(100) if r.random() < .9 else None                         # noqa: E731
    data = {t: [(i % 4, *(new() for _ in c[1:])) for i in range(5)] for t, c in TABLES.items()}
    base = rows_of(statements, views, data)
    if base is None:
        return None
    changed: dict[str, set[str]] = {k: set() for k in base if not k.endswith(".k")}
    for _ in range(3):
        for t, cols in TABLES.items():
            for i, c in enumerate(cols[1:], 1):
                got = rows_of(statements, views, {**data, t: [(*row[:i], new(), *row[i + 1:]) for row in data[t]]})
                for k in changed:
                    if got and got[k] != base[k]:
                        changed[k].add(f"{t}.{c}")
    return "\n".join(statements), changed
