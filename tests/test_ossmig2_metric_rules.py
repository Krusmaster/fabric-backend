"""OSSMIG2: a metric's SQL and the DAX written for it give the same answer on the same rows, or the metric is held back.

The SQL side runs in SQLite, and in DuckDB and a local Spark when they are installed; the DAX side is worked out by
tests/dax_reference.py from the cited pages. No DAX engine is used. Random tables (with NULLs, zeros, negative numbers, repeated
rows and rows whose foreign key is empty) and random metrics, each from a fixed seed."""
from __future__ import annotations

import datetime
import math
import os
import random
import sqlite3
from types import SimpleNamespace

import pytest

from fabric_backend.migrate import metric_dax as md, metric_query as mq
from fabric_backend.migrate.metric_sql import Held, parse
from fabric_backend.schema import Column, Schema, Table
from tests.dax_reference import Model

KINDS = {"sales": {"id": "int", "customer_id": "int", "qty": "int", "amount": "fixed", "cost": "fixed", "rate": "real", "paid": "bool", "status": "text", "day": "date"},
         "customers": {"id": "int", "region": "text", "credit": "fixed", "active": "bool"}}
SQLTYPE = {"int": "bigint", "fixed": "decimal", "real": "float", "bool": "bit", "text": "varchar", "date": "date"}
LINK = md.Link("sales_to_customers", "sales", "customers", ("customer_id",), ("id",), True)


def schema() -> Schema:
    return Schema({t: Table(t, [Column(c, SQLTYPE[k]) for c, k in cols.items()], [], []) for t, cols in KINDS.items()}, "dbo")


def scope(fmt="databricks_like", true_division=True, links=(LINK,), **kw) -> md.Scope:
    s = schema()
    return md.Scope(fmt, true_division, {t: {"table": s[t], "why": "", "names": {}} for t in KINDS}, {}, list(links), **kw)


# the floating-point values have no rounding of their own: a sum that should be zero is zero in every order (FLOAT_NOTE otherwise)
def rows(rnd: random.Random) -> dict:
    some = lambda *v: rnd.choice(v)   # noqa: E731
    customers = [{"id": n, "region": some("north", "south", None), "credit": some(None, 0, 10.5, -3.25, 100), "active": some(True, False, None)}
                 for n in range(1, rnd.randint(1, 4) + 1)]
    sales = [{"id": n, "customer_id": some(None, *[c["id"] for c in customers]), "qty": some(None, 0, 1, 2, 3, -2, 7),
              "amount": some(None, 0, 1.5, 20, -4.25, 99.99), "cost": some(None, 0, 1, 2.5, -1), "rate": some(None, 0.0, 0.25, 0.125, -0.5, 1.75),
              "paid": some(True, False, None), "status": some("paid", "open", "void", None),
              "day": some(None, datetime.date(2026, 1, 31), datetime.date(2026, 6, 1), datetime.date(2025, 12, 24))}
             for n in range(rnd.choice((0, 1, 2, 5, 12)))]
    if sales and rnd.random() < 0.5:
        sales += [dict(x) for x in rnd.sample(sales, max(1, len(sales) // 2))]      # the same row twice
    return {"sales": sales, "customers": customers}


# ------------------------------------------------------------------ random metrics: (the source's text, SQLite's text) ----

class Make:
    def __init__(self, rnd):
        self.r = rnd

    def num(self, parent=True):
        return self.r.choice(["sales.qty", "sales.amount", "sales.cost", "sales.rate"] + (["customers.credit"] if parent else []))

    def atom(self):
        r = self.r
        pick = r.randrange(10)
        if pick < 3:
            x = f"{self.num()} {r.choice(['=', '<>', '<', '>', '<=', '>='])} {r.choice(['0', '1', '2.5', '-1'])}"
        elif pick < 5:
            x = f"{r.choice(['sales.status', 'customers.region'])} {r.choice(['=', '<>'])} '{r.choice(['paid', 'north', 'open'])}'"
        elif pick == 5:
            x = f"sales.status {r.choice(['IN', 'NOT IN'])} ('paid', 'void')"
        elif pick == 6:
            x = f"{self.num()} {r.choice(['BETWEEN', 'NOT BETWEEN'])} -1 AND 2"
        elif pick == 7:
            x = f"{r.choice(['sales.status', 'sales.qty', 'sales.day', 'customers.credit'])} IS {r.choice(['', 'NOT '])}NULL"
        elif pick == 8:
            x = f"sales.paid = {r.choice(['TRUE', 'FALSE'])}"
        else:
            x = f"sales.day {r.choice(['<', '>=', '=', '<>'])} DATE '{r.choice(['2026-01-31', '2026-03-01'])}'"
        return x, x.replace("DATE '", "'")

    def cond(self, depth=2):
        r = self.r
        if depth == 0 or r.random() < 0.5:
            return self.atom()
        if r.random() < 0.25:
            a = self.cond(depth - 1)
            return tuple(f"NOT ({x})" for x in a)
        a, b, w = self.cond(depth - 1), self.cond(depth - 1), r.choice(["AND", "OR"])
        return tuple(f"({x} {w} {y})" for x, y in zip(a, b))

    def row(self, depth=2):
        r = self.r
        pick = r.random()
        if depth == 0 or pick < 0.35:
            x = self.num() if r.random() < 0.9 else r.choice(["1", "2", "0.5"])
            return x, x
        if pick < 0.75:
            a, b, op = self.row(depth - 1), self.row(depth - 1), r.choice("+-*")
            return tuple(f"({x} {op} {y})" for x, y in zip(a, b))
        if pick < 0.82:
            a = self.row(depth - 1)
            return f"({a[0]} / 100)", f"({a[1]} / 100.0)"
        if pick < 0.9:
            a = self.row(depth - 1)
            return tuple(f"COALESCE({x}, 0)" for x in a)
        c, a, b = self.cond(1), self.row(depth - 1), self.row(depth - 1)
        last = r.random() < 0.6
        return tuple(f"CASE WHEN {x} THEN {y}{f' ELSE {z}' if last else ''} END" for x, y, z in zip(c, a, b))

    def agg(self):
        r = self.r
        fn = r.choice(["SUM", "SUM", "SUM", "AVG", "MIN", "MAX", "COUNT", "ROWS", "DISTINCT"])
        if fn == "ROWS":
            x = ("COUNT(*)",) * 2
        elif fn == "DISTINCT":
            x = (f"COUNT(DISTINCT {r.choice(['sales.customer_id', 'sales.status', 'sales.qty', 'sales.day'])})",) * 2
        else:
            x = tuple(f"{fn}({y})" for y in self.row(r.choice((0, 0, 1, 2))))
        if r.random() < 0.35:
            x = tuple(f"{a} FILTER (WHERE {c})" for a, c in zip(x, self.cond()))
        return x

    def scalar(self, depth=2):
        r = self.r
        if depth == 0 or r.random() < 0.3:
            return self.agg() if r.random() < 0.85 else (("2.5",) * 2)
        pick = r.random()
        a, b = self.scalar(depth - 1), self.scalar(depth - 1)
        if pick < 0.45:
            op = r.choice("+-*")
            return tuple(f"({x} {op} {y})" for x, y in zip(a, b))
        if pick < 0.8:
            return f"({a[0]} / NULLIF({b[0]}, 0))", f"(1.0 * {a[1]} / NULLIF({b[1]}, 0))"
        if pick < 0.9:
            return tuple(f"COALESCE({x}, 0)" for x in a)
        return (f"CASE WHEN {b[0]} > 0 THEN {a[0]} / NULLIF({b[0]}, 0) ELSE 0 END", f"CASE WHEN {b[1]} > 0 THEN 1.0 * {a[1]} / NULLIF({b[1]}, 0) ELSE 0 END")


# ------------------------------------------------------------------ the engines -------------------------------------------

FROM = "sales LEFT JOIN customers ON sales.customer_id = customers.id"
GROUPS = {None: None, "customers.region": ("customers", "region"), "sales.status": ("sales", "status")}


def sqlite(data) -> sqlite3.Connection:
    db = sqlite3.connect(":memory:")
    for t, cols in KINDS.items():
        db.execute(f"CREATE TABLE {t} ({', '.join(c for c in cols)})")
        db.executemany(f"INSERT INTO {t} VALUES ({', '.join('?' * len(cols))})",
                       [[x.isoformat() if isinstance(x, datetime.date) else x for x in r.values()] for r in data[t]])
    return db


def plain(x):
    if x is None or isinstance(x, (str, bool)):
        return x
    if isinstance(x, datetime.date):
        return x.isoformat()
    return float(x)


def same(a, b, tolerance=2e-4) -> bool:
    a, b = plain(a), plain(b)
    if isinstance(a, float) and isinstance(b, float):
        return math.isclose(a, b, rel_tol=1e-9, abs_tol=tolerance)
    return a == b


def check(run, text: str, m: md.Measure, model: Model, said: str) -> int:
    """The SQL of `text` on `run` against the measure: in total, per customer region and per sale status."""
    n = 0
    zero = (lambda v: 0 if v is None else v) if m.kind == "count" else (lambda v: v)
    for by, at in GROUPS.items():
        got = run(f"SELECT {by or 'NULL'}, {text} FROM {FROM}" + (f" GROUP BY {by}" if by else ""))
        for g, want in got:
            have = model.value(m.dax, model.group(*at, g) if at else {})
            assert same(zero(want), zero(have)), f"{said}\n{text}\n{m.dax}\n{by}={g}: SQL {want!r}, DAX {have!r}"
            n += 1
    return n


def random_metrics(seed: int, count: int):
    """(data, source text, SQLite text, the measure or the reason it is held back)."""
    for n in range(count):
        rnd = random.Random(seed * 100_000 + n)
        data, (text, lite) = rows(rnd), Make(rnd).scalar(rnd.choice((0, 1, 2)))
        try:
            m = md.translate(scope(), "m", "sales", text)
        except Held as e:
            m = str(e)
        yield data, text, lite, m


def model_of(data) -> Model:
    return Model(data, {(t, c): k for t, cols in KINDS.items() for c, k in cols.items()}, [("sales", "customer_id", "customers", "id")])


@pytest.mark.parametrize("seed", range(6))
def test_random_metrics_agree_with_sqlite_or_are_held_back(seed):
    done = held = compared = 0
    for data, _text, lite, m in random_metrics(seed, 250):
        if isinstance(m, str):
            held += 1
            continue
        db = sqlite(data)
        model = model_of(data)
        compared += check(lambda q, db=db: db.execute(q).fetchall(), lite, m, model, "the metric's own SQL")
        side = mq.Side("sqlite", lambda t: t, lambda c: c[1] if isinstance(c, tuple) else c.name)
        for by in (None, md.Col("sales", "sales", "status", "text")):      # the comparison's own SQL says the same
            for name, value in db.execute(mq.sql(side, scope(), m, "m", by, {"sales": [], "customers": None} if by else None)).fetchall():
                g = name.split("|")[2] if by else None
                have = model.value(m.dax, model.group("sales", "status", None if g == mq.EMPTY else g) if by else {})
                if m.kind == "count":
                    value, have = value or 0, have or 0
                want = float(value) if value is not None and m.kind != "date" else value
                assert by and m.base != "sales" or same(want, have), (m.dax, name, value, have)
        done += 1
    assert done > 120 and compared > 500, (done, held, compared)


def test_the_comparison_sees_a_wrong_rule(monkeypatch):
    """The same run with one rule taken away fails: the rows hold what each rule is for."""
    guard = md.Writer.compare

    def count(seeds=range(3)):
        wrong = 0
        for seed in seeds:
            for data, _t, lite, m in random_metrics(seed, 150):
                if isinstance(m, str):
                    continue
                db = sqlite(data)
                try:
                    check(lambda q, db=db: db.execute(q).fetchall(), lite, m, model_of(data), "")
                except AssertionError:
                    wrong += 1
        return wrong

    assert count() == 0
    with monkeypatch.context() as mp:                              # NULL < 5 read as 0 < 5
        mp.setattr(md, "_passes_zero", lambda op, number: False)
        assert count() > 3
    with monkeypatch.context() as mp:                              # a count of nothing left empty inside arithmetic
        mp.setattr(md.Writer, "_count", lambda self, core: md.Val(self.keep(core), "int"))
        assert count() > 3
    with monkeypatch.context() as mp:                              # = where the text is compared with EXACT is the same here,
        mp.setattr(md.Writer, "compare", lambda self, op, a, b: guard(self, op, a, b).split(" && ")[-1])      # the guards are not
        assert count() > 3


# ------------------------------------------------------------------ DuckDB and Spark, when they are installed -------------

def _wide(metrics) -> str:
    return ", ".join(f"{text} AS m{n}" for n, (text, _m) in enumerate(metrics))


def _agree_in_one_query(run, seed: int, count: int) -> tuple[int, int]:
    """One set of rows, many metrics in one SELECT, in the source's own text: (metrics, values compared)."""
    data = next(d for n in range(50) if len((d := rows(random.Random(seed * 1000 + n)))["sales"]) > 5)
    metrics = []
    for n in range(count):
        text, _lite = Make(random.Random(seed * 7919 + n)).scalar(2)
        try:
            metrics.append((text, md.translate(scope(), "m", "sales", text)))
        except Held:
            pass
    run, n, model = run(data), 0, model_of(data)
    for by, at in GROUPS.items():
        for g, *values in run(f"SELECT {by or 'NULL'}, {_wide(metrics)} FROM {FROM}" + (f" GROUP BY {by}" if by else "")):
            for (text, m), want in zip(metrics, values):
                have = model.value(m.dax, model.group(*at, g) if at else {})
                if m.kind == "count":
                    want, have = want or 0, have or 0
                # a platform rounds the quotient of two decimals to 6 decimals or more; what is built on it can be off by more
                assert same(want, have, 2e-2), f"{text}\n{m.dax}\n{by}={g}: SQL {want!r}, DAX {have!r}"
                n += 1
    return len(metrics), n


def _installed(name: str) -> bool:
    import importlib.util
    return importlib.util.find_spec(name) is not None


def _duckdb(data):
    import duckdb
    kinds = {"int": "BIGINT", "fixed": "DECIMAL(12, 2)", "real": "DOUBLE", "bool": "BOOLEAN", "text": "VARCHAR", "date": "DATE"}
    db = duckdb.connect()
    for t, cols in KINDS.items():
        db.execute(f"CREATE TABLE {t} ({', '.join(f'{c} {kinds[k]}' for c, k in cols.items())})")
        for r in data[t]:
            db.execute(f"INSERT INTO {t} VALUES ({', '.join('?' * len(cols))})", list(r.values()))
    return lambda q: db.execute(q).fetchall()


def _spark(data):
    from decimal import Decimal

    from pyspark.sql import SparkSession
    spark = (SparkSession.builder.master("local[1]").config("spark.ui.enabled", "false").config("spark.sql.shuffle.partitions", "1")
             .config("spark.driver.memory", "1g").getOrCreate())
    kinds = {"int": "bigint", "fixed": "decimal(12,2)", "real": "double", "bool": "boolean", "text": "string", "date": "date"}
    for t, cols in KINDS.items():
        cells = [tuple(None if r[c] is None else Decimal(str(r[c])) if k == "fixed" else float(r[c]) if k == "real" else r[c] for c, k in cols.items())
                 for r in data[t]]
        spark.createDataFrame(cells, ", ".join(f"{c} {kinds[k]}" for c, k in cols.items())).createOrReplaceTempView(t)
    return lambda q: [tuple(x) for x in spark.sql(q).collect()]


# Neither is a dependency of the tests: a run that has them adds these, and Spark (slow to start) only when it is asked for
OTHERS = ([("duckdb", s) for s in range(12)] if _installed("duckdb") else []) + (
    [("spark", s) for s in range(4)] if _installed("pyspark") and os.environ.get("KRUSGRAPH_TEST_SPARK") == "1" else [])


@pytest.mark.parametrize("engine, seed", [("sqlite", 0), *OTHERS])
def test_the_sources_own_text_agrees_on_other_engines(engine, seed):
    if engine == "sqlite":                                        # SQLite cuts whole / whole, so it gets the text written for it above
        assert sqlite(rows(random.Random(1))).execute("SELECT 1/2").fetchone() == (0,)
        return
    metrics, values = _agree_in_one_query(_duckdb if engine == "duckdb" else _spark, seed, 60)
    assert metrics > 25 and values > 100
