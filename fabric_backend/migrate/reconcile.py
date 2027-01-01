"""OSSMIG2 (1 January 2027): does a translated metric give the number it gave before? Behind KRUSGRAPH_MIGRATION_METRICS
(metrics.py), as `semantic_layer.reconcile` in migration_compare's answer.

Three numbers per measure, in total and, with `by`, per value of one column a person chooses:

    source    the person runs `source_sql` in the old platform and adds the rows to the CSV they already give as `before`
    landed    Krusgraph runs the same calculation in T-SQL on the landed rows, here
    model     when the model is there, the person runs `dax` on it (DAX query view) and adds those rows to the same CSV

source against landed says whether the rows and the calculation are the same after the move; landed against model says whether
the DAX gives what the calculation gives. Both queries are written from the tree the DAX is written from (metric_query.py).

When two numbers are equal (RULE): counts and sums of whole numbers and decimals exactly; an average, a ratio, a product of two
decimals and everything with floating-point numbers within 0.0001, or within one part in a thousand million of a large number, because
platforms round a quotient at different decimals. Two such numbers under 0.01 that are not equal are "too small to tell".
Nothing to add up is an empty value, and a count of nothing is 0 in SQL and empty in a model: read as equal."""
from __future__ import annotations

from decimal import Decimal

from . import compare, metric_dax as md, metric_query as mq
from .metric_sql import Held

MAX_MEASURES = 60
MAX_LISTED = 200
RULE = ("Counts and sums of whole numbers and decimals have to be equal. An average, a ratio, a product of two decimals and everything with "
        "floating-point numbers may differ by 0.0001, or by one part in a thousand million when the number is large, because platforms round a "
        "quotient at different decimals. Two such numbers under 0.01 that are not equal are too small to tell.")
HOW = ("Run source_sql in the source and add its rows (metric,value) to the CSV you give as `before`. When the model is there, run dax on it in the "
       "DAX query view and add those rows to the same CSV. Then call migration_compare again with it.")
EXACT = ("count", "int", "fixed")


class ByError(ValueError):
    """The column asked for with `by` cannot be used; str() says why."""


def column(by: str, schema, execute, fabric: dict) -> md.Col:
    """The column of `by` ("table.column"), when the metrics may be split by it; its values are then read into the answer."""
    from .. import privacy
    from .metrics import count_sql
    table, _, name = str(by).strip().rpartition(".")
    t = next((t for t in schema if t.name.lower() == table.strip("[]\"` ").split(".")[-1].lower()), None)
    c = next((c for c in t.columns if c.name.lower() == name.strip("[]\"` ").lower()), None) if t is not None else None
    if c is None:
        raise ByError(f"by: {str(by)[:120]!r} is not table.column of a landed table")
    if (t.name, c.name) in privacy.personal_columns(schema):
        raise ByError(f"by: {t.name}.{c.name} looks like personal data by its name, and its values would stand in the answer; choose another column")
    kind = md.kind_of(c.data_type)
    if kind not in ("text", "int", "date"):
        raise ByError(f"by: {t.name}.{c.name} is {c.data_type}; choose a column with text, whole numbers or dates")
    q = compare.DIALECTS[fabric["dialect"]]["q"]
    n = int(list(dict(execute(f"SELECT COUNT(DISTINCT {q(c.name)}) AS n FROM {q(fabric['schema'])}.{q(t.name)}")[0]).values())[0] or 0)
    if n > mq.MAX_GROUPS:
        raise ByError(f"by: {t.name}.{c.name} has {n} different values; at most {mq.MAX_GROUPS} are compared")
    if kind == "text":
        twins = execute(count_sql(fabric["schema"], [("text", t.name, c.name)], fabric["dialect"]))[0]
        if int(dict(twins)["n"] or 0):
            raise ByError(f"by: {t.name}.{c.name} has texts that differ only in upper and lower case or end with a space, which a model puts together")
    return md.Col("", t.name, c.name, kind)


def _sides(m: dict, source: dict, fabric: dict) -> tuple[mq.Side, mq.Side]:
    table = lambda ds: m["scope"].datasets[ds]["table"].name   # noqa: E731
    back = {v.lower(): k for k, v in source["landed"].items() if "." not in k}         # landed table -> the source's, lower case

    def names(c) -> tuple[str, str]:
        return (table(c[0]), c[1]) if isinstance(c, tuple) else (c.table, c.name)

    def before(c) -> str:
        t, col = names(c)
        s = back.get(t.lower(), t.lower())
        key = next((k for k, v in source["landed"].items() if k.startswith(s + ".") and v.lower() == col.lower()), f"{s}.{col.lower()}")
        return source["names"].get(key, col)

    def at(dialect: str, schema: str, name) -> mq.Side:
        q = compare.DIALECTS[dialect]["q"]
        return mq.Side(dialect, lambda ds: f"{q(schema)}.{q(name(table(ds)))}" if schema else q(name(table(ds))), None)

    a = at(source["dialect"], source["schema"], lambda t: source["names"].get(back.get(t.lower(), t.lower()), t))
    b = at(fabric["dialect"], fabric["schema"], lambda t: t)
    a._column, b._column = before, lambda c: names(c)[1]
    return a, b


def _same(kind: str, a, b) -> str:
    """equal, too small to tell, or what the difference is; a and b as written by the queries."""
    if kind in ("date", "time"):
        a, b = (str(x)[:10] if x not in (None, "") else None for x in (a, b))
        return "equal" if a == b else "different"
    x, y = compare._num(a), compare._num(b)
    if (x is None and a not in (None, "")) or (y is None and b not in (None, "")):
        return "not a number"
    if kind == "count":
        x, y = x or Decimal(0), y or Decimal(0)
    if x is None or y is None:
        return "equal" if x is y else "one side is empty"
    if x == y:
        return "equal"
    if kind in EXACT:
        return f"differs by {(y - x).normalize():f}"
    big = max(abs(x), abs(y))
    if abs(x - y) > max(Decimal("0.0001"), big * Decimal("1e-9")):
        return f"differs by {(y - x).normalize():.6g}"
    return "too small to tell" if big < Decimal("0.01") and abs(x - y) > big * Decimal("1e-6") else "equal"


def _run(execute, queries: list[str]) -> tuple[dict, list[str]]:
    """The queries together, or one by one when that fails."""
    if not queries:
        return {}, []
    try:
        return compare.run(execute, "\nUNION ALL\n".join(queries)), []
    except Exception:                                             # noqa: BLE001 - one of them; find which
        out, failed = {}, []
        for q in queries:
            try:
                out.update(compare.run(execute, q))
            except Exception as e:                                # noqa: BLE001
                failed.append(f"a query on the landed rows failed ({type(e).__name__}): {q[:120]}")
        return out, failed


def build(good: list[dict], schema, source: dict, fabric: dict, before: dict | None, by: str | None = None) -> dict:
    """The queries, and the comparison of what has been given so far."""
    ready = [m for m in good if m.get("tree") is not None]
    skipped = [{"measure": m["name"], "why": "its DAX is the file's own; there is no SQL beside it to compare with"} for m in good if m.get("tree") is None]
    skipped += [{"measure": m["name"], "why": f"only {MAX_MEASURES} measures are compared in one call"} for m in ready[MAX_MEASURES:]]
    ready = ready[:MAX_MEASURES]
    timed = [m for m in ready if m["tree"].kind == "time"]
    skipped += [{"measure": m["name"], "why": "a time is kept with less precision in a model; compare it by eye"} for m in timed]
    ready = [m for m in ready if m not in timed]
    if not ready:
        return {"says": "No translated measure to compare.", "not_compared": skipped}
    col = column(by, schema, fabric["execute"], fabric) if by else None
    src, fab, split = [], [], []
    for m in ready:
        a, b = _sides(m, source, fabric)
        src.append(mq.sql(a, m["scope"], m["tree"], m["name"]))
        fab.append(mq.sql(b, m["scope"], m["tree"], m["name"]))
        if col is None:
            continue
        try:
            s = m["scope"]
            at = [d for d, x in s.datasets.items() if x["table"] is not None and x["table"].name == col.table]
            if len(at) != 1:
                raise Held(f"{col.table} is {'not in its file' if not at else 'several datasets in its file'}")
            here = md.Col(at[0], col.table, col.name, col.kind)
            bases = list(dict.fromkeys(x.base for x in md.aggregates(m["tree"].tree)))
            ways = {d: md.Resolver(s).reach(d, {d, at[0]}) for d in bases}
            src.append(mq.sql(a, s, m["tree"], m["name"], here, ways))
            fab.append(mq.sql(b, s, m["tree"], m["name"], here, ways))
            split.append(m)
        except Held as e:
            skipped.append({"measure": m["name"], "by": f"{col.table}.{col.name}", "why": str(e)})
    after, failed = _run(fabric["execute"], fab)
    given = before or {}
    rows, counts = [], {}
    for m in ready:
        keys = [""] + sorted({k.split("|", 2)[2] for side in (after, given) for k in side for p in ("measure", "model") if k.startswith(f"{p}|{m['name']}|")}) \
            if m in split else [""]
        for g in keys:
            tail = f"{m['name']}|{g}" if g else m["name"]
            has_source = f"measure|{m['name']}" in given and (not g or any(k.startswith(f"measure|{m['name']}|") for k in given))
            has_model = f"model|{m['name']}" in given and (not g or any(k.startswith(f"model|{m['name']}|") for k in given))
            landed = after.get(f"measure|{tail}")
            row = {"measure": m["name"], **({"group": g} if g else {}), "landed": landed}
            if f"measure|{m['name']}" not in after:
                row["says"] = "not counted on the landed rows"
            else:
                for has, side, key in ((has_source, "source", f"measure|{tail}"), (has_model, "model", f"model|{tail}")):
                    if has:
                        row[side] = given.get(key)
                        row[f"{side}_against_landed"] = _same(m["tree"].kind, given.get(key), landed)
            states = [v for k, v in row.items() if k.endswith("_against_landed")]
            row["verdict"] = row.pop("says", None) or ("waiting for the source's numbers" if not states else
                                                       "different" if any(v not in ("equal", "too small to tell") for v in states) else
                                                       "too small to tell" if "too small to tell" in states else "equal")
            counts[row["verdict"]] = counts.get(row["verdict"], 0) + 1
            rows.append(row)
    rows.sort(key=lambda r: {"different": 0, "too small to tell": 1}.get(r["verdict"], 2))
    return {"says": f"{len(ready)} translated measure(s), {len(rows)} number(s)" + (f", also per {col.table}.{col.name}" if col else "") + ": "
            + ", ".join(f"{n} {k}" for k, n in counts.items()) + ".",
            "counts": counts, "rows": rows[:MAX_LISTED], **({"rows_not_listed": len(rows) - MAX_LISTED} if len(rows) > MAX_LISTED else {}),
            "rule": RULE, "how": HOW, "source_sql": "\nUNION ALL\n".join(src),
            "dax": mq.dax([(m["name"], m["tree"].kind) for m in ready], col, {m["name"] for m in split}),
            **({"by": f"{col.table}.{col.name}"} if col else {"by_how": "by=\"table.column\" also compares every measure per value of that column"}),
            **({"not_compared": skipped} if skipped else {}), **({"failed": failed} if failed else {})}


def fit(r: dict, fits) -> dict:
    """The comparison within the answer's size: the equal numbers go first, then a query that would be cut in the middle is
    left out whole, and each is said. fits(r) -> bool."""
    if fits(r):
        return r
    told = {k: n for k, n in r["counts"].items() if k == "equal"} if "counts" in r else {}
    r = {**r, "rows": [x for x in r.get("rows") or [] if x["verdict"] != "equal"], **({"equal_not_listed": told["equal"]} if told else {})}
    for k in ("source_sql", "dax"):
        if not fits(r) and r.get(k):
            r = {**r, k: None, "too_long": "a query did not fit this answer and is left out whole: leave out by, or give a file with fewer metrics"}
    if not fits(r) and r["rows"]:
        n = len(r["rows"])
        while r["rows"] and not fits(r):
            r = {**r, "rows": r["rows"][:len(r["rows"]) // 2]}
        r["rows_not_listed"] = r.get("rows_not_listed", 0) + n - len(r["rows"])
    return r
