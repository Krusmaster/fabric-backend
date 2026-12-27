"""Round DBPATH1 (27 December 2026): count the declared keys and links in the customer's own database, before the move.
Behind KRUSGRAPH_DB_EXPORT, like dbexport.py (off by default; off, every plan, answer, listing and command is as before).

The plan of a SQL Server or PostgreSQL export gives a counting script, in small parts the customer can run one by one:

    h        which database this is, and whether its columns are still those of the export (catalog views, no table read)
    t1, t2   one table: its rows and, when it has a key, the key's NULLs and distinct values, in one pass
    k1, k2   another declared key of a table (a second UNIQUE)
    l1, l2   one link: the rows with a value, and how many of them find no parent

Each part prints one line of text that holds a part number and whole numbers, never a name and never a value from a row:

    krusgraph-count-2|<database>-<plan>|t1|db=1|at=1766829600|shape=1|rows=120|nulls=0|distinct=118|end=1

The line ends with end=1, so a line cut inside its last number is seen as cut. SQL Server's lines
also hold kept, the rows SQL Server itself keeps count of (sys.partitions), and part h whether the login may see the
row-level security policies: SQL Server hides rows without an error, and then fewer rows are counted than kept.

The customer pastes or saves those lines; read() takes them strictly and status() says for each key and link: counted
and holds, counted and broken (by how many rows), or not counted (and why). The engine's own row estimates stay
estimates: they decide which parts are called large, and are never written as a count.

A result is bound to its plan by the line's second field, two short hashes: one of the engine, database and schema, one
of the export's columns and of what each part counts. So a result from another database, from before the schema changed,
or with parts missing is recognised, and what it cannot answer stays "not counted".

Nothing here connects to a database. docs/DB-EXPORT.md section 10; tests/test_dbpath1_count.py, tests/test_dbrun3_count.py.
The PostgreSQL script was run on PostgreSQL 16 (rounds DBPATH1, DBRUN3), the SQL Server script on SQL Server 2022 (round
DBRUN3), both on throwaway local servers with invented rows.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from . import dbexport as dbx
from . import metadata as md

MARK = "krusgraph-count-2"                # 2 (round DBRUN3): each line ends with end=1, and SQL Server adds kept= and sees=
OLD_MARK = "krusgraph-count-1"
MAX_BYTES = 512 * 1024                    # the result: one short line per part (migration_tools.MAX_BEFORE_BYTES)
LARGE = 10_000_000                        # estimated rows from which a part is written apart, not in the whole script
STATEMENT_MINUTES = 5                     # PostgreSQL's statement_timeout per part; sqlcmd's -t for SQL Server
GRANT_PERCENT = 10                        # SQL Server: the most of the workload group's memory grant one part may ask for
STATUSES = ("holds", "broken", "not_counted")
FILE_NAMES = {"sqlserver": "krusgraph-count-sqlserver.sql", "postgres": "krusgraph-count-postgres.sql"}
RESULT_NAME = "krusgraph-counts.txt"
RUN = {
    "sqlserver": f"sqlcmd -S <server> -d <database> -E -x -h -1 -W -w 1000 -t {STATEMENT_MINUTES * 60} -i {FILE_NAMES['sqlserver']} -o {RESULT_NAME}",
    "postgres": f"psql -X -q -A -t -h <server> -U <role> -d <database> -f {FILE_NAMES['postgres']} -o {RESULT_NAME}",
}
_LINE = re.compile(r"^krusgraph-count-2\|([0-9a-f]{8})-([0-9a-f]{12})\|(h|[tkl][1-9]\d{0,5})((?:\|[a-z]+=\d{1,19})+)$", re.ASCII)
# What a client prints around the lines (a column header, its rule, a row count, a transaction's tag, SSMS's last line).
_AROUND = re.compile(r"^(krusgraph_count|-+|\(\d+ \w+( \w+)?\)|BEGIN|SET|COMMIT|ROLLBACK|Completion time: [\d:.T+-]+)$")
# sqlcmd's own messages. The word for Msg, Level and State follows the client's language; the numbers and commas do not.
_SQLCMD_ERROR = re.compile(r"^(\w+\.? \d+, \w+\.? \d+, \w+\.? \d+, .*|Timeout expired\.?|(?:Sqlcmd|mssql): .*)$")
METRICS = {"h": ("db", "at", "version", "tables", "layout", "rls", "end"), "rows": ("db", "at", "shape", "rows", "end"),
           "key": ("db", "at", "shape", "rows", "nulls", "distinct", "end"), "link": ("db", "at", "shape", "filled", "orphans", "end")}
_MS = {"h": METRICS["h"][:-1] + ("sees", "end"), "link": METRICS["link"],                          # SQL Server's lines
       **{k: METRICS[k][:3] + ("kept",) + METRICS[k][3:] for k in ("rows", "key")}}
_FLAGS = ("db", "shape", "layout", "sees")          # 1 yes, 0 no, 2 not known
COLLATION = {
    "says": "the source compares text by its own collation; a Fabric warehouse and SQL analytics endpoint are case-sensitive by "
            "default (Latin1_General_100_BIN2_UTF8), so values that differ by case only are one value here and two there. SQL "
            "Server also ignores spaces at the end of a text when it compares: a client that compares byte by byte does not. "
            "Count again after landing",
    "url": "https://learn.microsoft.com/en-us/fabric/data-warehouse/collation", "page_date": "2025-08-14 (updated 2026-02-17)",
    "read": "2026-12-27"}
_TEXT = ("CHAR", "VARCHAR", "NCHAR", "NVARCHAR")


class CountError(dbx.ExportError):
    """The counting result is not one, holds something the script does not print, or contradicts itself."""


# ------------------------------------------------------------------------------------------------------ the parts

@dataclass
class Part:
    id: str
    kind: str                             # rows, key or link
    table: str                            # the table counted, or the link's source
    columns: list[str]
    declared: str | None = None           # PRIMARY KEY, UNIQUE, FOREIGN KEY; None: a candidate of Krusgraph's own rules
    rule: str | None = None
    state: str | None = None              # what the engine says of the constraint (enforced, not trusted, NOT VALID ...)
    target: str | None = None
    target_columns: list[str] = field(default_factory=list)
    target_unique: bool = False           # the engine enforces the target's key: no need to group it first
    sure: bool = False                    # the engine enforces it for every row the count reads, and no key column may be NULL
    estimate: int | None = None           # the engine's estimate for the larger table the part reads
    left_out: str | None = None           # why the part is in no script

    @property
    def name(self) -> str:
        if self.kind == "link":
            return f"{self.table}({', '.join(self.columns)}) -> {self.target}"
        return f"{self.table}({', '.join(self.columns)})" if self.columns else self.table

    @property
    def tables(self) -> list[str]:
        return [self.table] + ([self.target] if self.target and self.target != self.table else [])


def _bad_name(*names) -> str | None:
    for n in names:
        if any(ord(ch) < 32 or ord(ch) in (127, 0x85, 0x2028, 0x2029) for ch in n):
            return "a name in it holds a line break or another control character: count it by hand"
        if "$(" in n:
            return "a name in it holds $(, which sqlcmd reads as a variable: count it by hand"
    return None


def parts(m: dbx.ExportModel, p) -> list[Part]:
    """What can be counted: each table's rows with the plan's key, each other declared key, each link of the plan, with
    part numbers that depend on the export and the plan only. `p`: the plan on the source's own names."""
    said = {}
    for c in m.constraints:
        said.setdefault((c["table"].lower(), c["type"] == "FOREIGN KEY", tuple(sorted(x.lower() for x in c["columns"]))), []).append(c)

    def constraint(table, cols, fk=False):
        hits = said.get((table.lower(), fk, tuple(sorted(c.lower() for c in cols))), [])
        return next((c for c in hits if c.get("enforced")), hits[0] if hits else None)

    tables = sorted((t for t in m.tables.values() if t.kind != "view" and t.columns), key=lambda t: (t.name.lower(), t.name))
    out, more, links = [], [], []
    planned: dict = {}
    for x in p.keys:
        planned.setdefault(x.lower(), x)
    for t in tables:
        plan_name = planned.get(t.name.lower())
        cols, rule = p.keys[plan_name] if plan_name else ([], None)
        c = constraint(t.name, cols) if cols else None
        used = c is not None and not str(c.get("used", "")).startswith("no: ")
        out.append(Part("", "key" if cols else "rows", t.name, list(cols), c["type"] if used else None, rule,
                        c["state"] if c else None, estimate=t.row_count))
        for how, k in ([("PRIMARY KEY", t.primary_key)] if t.primary_key else []) + [("UNIQUE", u) for u in t.uniques]:
            if [x.lower() for x in k] != [x.lower() for x in cols]:
                c = constraint(t.name, k)
                more.append(Part("", "key", t.name, list(k), c["type"] if c else how, md.rule(m.source), c["state"] if c else None,
                                 estimate=t.row_count))
    for r in p.relationships:
        s, t = m.table(r.source), m.table(r.target)
        if s is None or t is None:
            continue
        c = constraint(r.source, r.source_cols, fk=True)
        if c is not None and str(c.get("ref_table") or "").lower() != t.name.lower():
            c = None
        k = constraint(t.name, r.target_cols)
        sizes = [s.row_count, t.row_count]
        links.append(Part("", "link", s.name, list(r.source_cols), "FOREIGN KEY" if c else None, r.rule, c["state"] if c else None,
                          t.name, list(r.target_cols), bool(k and k.get("enforced") and "inheritance parent" not in t.flags),
                          estimate=None if None in sizes else max(sizes)))
    may_be_null = {t.name: {c.name.lower() for c in t.columns if c.nullable is not False} for t in m.tables.values()}
    for x in out + more + links:                   # an enforced UNIQUE lets rows without a value in; a parent's key does not bind its children
        t = m.table(x.table)
        filled = x.kind != "key" or may_be_null[t.name].isdisjoint(k.lower() for k in x.columns)
        x.sure = x.state == "enforced" and "inheritance parent" not in t.flags and (filled or x.declared == "PRIMARY KEY")
    links.sort(key=lambda x: (x.table.lower(), [c.lower() for c in x.columns], x.target.lower()))
    for letter, group in (("t", out), ("k", more), ("l", links)):
        for n, x in enumerate(group, 1):
            x.id = f"{letter}{n}"
            x.left_out = _bad_name(m.schema, m.database or "", x.table, *x.columns, x.target or "", *x.target_columns)
            if x.left_out is None and any(m.table(n_).kind == "foreign" for n_ in x.tables):
                x.left_out = "a foreign table: its rows are in another server; count it there"
    return out + more + links


def _sha(x, n: int) -> str:
    return hashlib.sha256(json.dumps(x, ensure_ascii=False, separators=(",", ":"), default=str).encode("utf-8")).hexdigest()[:n]


def fingerprint(m: dbx.ExportModel, ps: list[Part]) -> tuple[str, str]:
    """(database, plan): the engine, database and schema; and the export's columns with what each part counts. Row
    estimates are not in it, so a new export of an unchanged schema still takes an earlier result."""
    layout = sorted([str(r.get("table_name")), r.get("ordinal_position"), str(r.get("column_name")), str(r.get("data_type")),
                     r.get("max_length"), r.get("precision"), r.get("scale")] for r in m.layout)
    return (_sha([m.source, m.database, m.schema], 8),
            _sha([layout, [[x.id, x.kind, x.table, x.columns, x.target, x.target_columns] for x in ps]], 12))


# ------------------------------------------------------------------------------------------------------ the script

_Q = {"sqlserver": lambda n: "[" + n.replace("]", "]]") + "]", "postgres": lambda n: '"' + n.replace('"', '""') + '"'}


def _lit(engine: str, s: str) -> str:
    x = "'" + s.replace("'", "''") + "'"
    return "N" + x if engine == "sqlserver" else (" E" + x.replace("\\", "\\\\") if "\\" in s else x)


def _head(engine: str, tag: str, part: str, metrics: list[tuple[str, str]]) -> str:
    """The one text column: the fixed start, then name=number pairs."""
    start = f"'{MARK}|{tag}|{part}'"
    if engine == "sqlserver":
        return "CONCAT(" + ", ".join([start] + [f"'|{n}=', {x}" for n, x in metrics]) + ") AS krusgraph_count"
    return " || ".join([start] + [f"'|{n}=' || {x}" for n, x in metrics]) + " AS krusgraph_count"


def _db(m: dbx.ExportModel) -> str:
    if not m.database:
        return "2"
    here = "DB_NAME()" if m.source == "sqlserver" else "current_database()"
    return f"CASE WHEN {here} = {_lit(m.source, m.database)} THEN 1 ELSE 0 END"


def _at(engine: str) -> str:
    return ("DATEDIFF_BIG(second, '19700101', SYSUTCDATETIME())" if engine == "sqlserver"
            else "CAST(floor(extract(epoch FROM clock_timestamp())) AS bigint)")


def _u16(s: str) -> int:
    return len(s.encode("utf-16-le"))


def _layouts(m: dbx.ExportModel) -> dict[str, list[dict]]:
    out: dict = {}
    for r in m.layout:
        out.setdefault(r["table_name"], []).append(r)
    return out


def _shape(m: dbx.ExportModel, names: list[str], layouts: dict[str, list[dict]], done: dict[str, str]) -> str:
    """1 when each table a part reads still has the export's columns, else 0: PostgreSQL compares a hash of the column
    names in order, SQL Server the number of columns and the length of their names. done: the check of each table already
    written, kept because a table can be in many parts."""
    out = []
    for n in names:
        if n in done:
            out.append(done[n])
            continue
        cols = [str(r["column_name"]) for r in sorted(layouts.get(n, []), key=lambda r: int(r.get("ordinal_position") or 0))]
        if m.source == "sqlserver":
            obj = _lit("sqlserver", f"{_Q['sqlserver'](m.schema)}.{_Q['sqlserver'](n)}")
            out.append(f"(SELECT CASE WHEN COUNT(*) = {len(cols)} AND SUM(DATALENGTH(c.name)) = {sum(map(_u16, cols))} THEN 1 ELSE 0 END "
                       f"FROM sys.columns c WHERE c.object_id = OBJECT_ID({obj}))")
        else:
            want = hashlib.sha256("\x1f".join(cols).encode("utf-8")).hexdigest()[:16]
            obj = _lit("postgres", f"{_Q['postgres'](m.schema)}.{_Q['postgres'](n)}")
            out.append(f"(SELECT CASE WHEN left(encode(sha256(convert_to(string_agg(attname, chr(31) ORDER BY attnum), 'UTF8')), 'hex'), 16) = "
                       f"'{want}' THEN 1 ELSE 0 END FROM pg_catalog.pg_attribute WHERE attrelid = to_regclass({obj}) AND attnum > 0 "
                       "AND NOT attisdropped)")
        done[n] = out[-1]
    return " * ".join(out)


def _kept(m: dbx.ExportModel, name: str) -> str:
    """The rows SQL Server keeps count of for a table, whatever a policy hides; one more than counted when it does not say."""
    obj = _lit("sqlserver", _Q["sqlserver"](m.schema) + "." + _Q["sqlserver"](name))
    return f"COALESCE((SELECT SUM(pa.rows) FROM sys.partitions pa WHERE pa.object_id = OBJECT_ID({obj}) AND pa.index_id IN (0, 1)), c.n + 1)"


def _header_sql(m: dbx.ExportModel, tag: str) -> str:
    e, schema = m.source, _lit(m.source, m.schema)
    n = lambda r, k: dbx._int(r.get(k), k) or 0
    if e == "sqlserver":
        known = bool(m.layout) and all(r.get("max_length") is not None for r in m.layout)
        sums = [len(m.layout), sum(_u16(str(r["column_name"])) for r in m.layout)] + [sum(n(r, k) for r in m.layout) for k in
                                                                                      ("max_length", "precision", "scale")]
        same = (f"(SELECT CASE WHEN COUNT(*) = {sums[0]} AND SUM(DATALENGTH(c.name)) = {sums[1]} AND SUM(CAST(c.max_length AS bigint)) = {sums[2]} "
                f"AND SUM(CAST(c.[precision] AS bigint)) = {sums[3]} AND SUM(CAST(c.scale AS bigint)) = {sums[4]} THEN 1 ELSE 0 END "
                "FROM sys.columns c JOIN sys.objects o ON o.object_id = c.object_id JOIN sys.schemas s ON s.schema_id = o.schema_id "
                f"WHERE s.name = {schema} AND o.type IN ('U', 'V') AND o.is_ms_shipped = 0)") if known else "2"
        return "SELECT " + _head(e, tag, "h", [
            ("db", _db(m)), ("at", _at(e)), ("version", "CAST(SERVERPROPERTY('ProductMajorVersion') AS int)"),
            ("tables", "(SELECT COUNT(*) FROM sys.objects o JOIN sys.schemas s ON s.schema_id = o.schema_id "
                       f"WHERE s.name = {schema} AND o.type IN ('U', 'V') AND o.is_ms_shipped = 0)"),
            ("layout", same),
            ("rls", "(SELECT COUNT(DISTINCT sp.target_object_id) FROM sys.security_predicates sp JOIN sys.security_policies po ON "
                    "po.object_id = sp.object_id JOIN sys.objects o ON o.object_id = sp.target_object_id JOIN sys.schemas s ON "
                    f"s.schema_id = o.schema_id WHERE po.is_enabled = 1 AND sp.predicate_type = 0 AND s.name = {schema})"),
            ("sees", "COALESCE(HAS_PERMS_BY_NAME(QUOTENAME(DB_NAME()), 'DATABASE', 'VIEW DEFINITION'), 0)"), ("end", "1")])
    rows = sorted(m.layout, key=lambda r: (str(r["table_name"]), n(r, "ordinal_position")))
    want = hashlib.sha256("\x1e".join("\x1f".join((str(r["table_name"]), str(r["column_name"]), str(r["data_type"]))) for r in rows)
                          .encode("utf-8")).hexdigest()
    return (
        "WITH RECURSIVE rels AS (\n"
        "    SELECT c.oid, c.relname, c.relrowsecurity FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace\n"
        f"     WHERE n.nspname = {schema} AND c.relkind IN ('r', 'p', 'v', 'm', 'f') AND NOT c.relispartition\n"
        "), typed AS (\n"
        "    SELECT a.attrelid, a.attnum, a.atttypid AS typid, a.atttypmod AS typmod FROM pg_catalog.pg_attribute a JOIN rels r ON r.oid = a.attrelid\n"
        "     WHERE a.attnum > 0 AND NOT a.attisdropped\n"
        "    UNION ALL\n"
        "    SELECT d.attrelid, d.attnum, ty.typbasetype, ty.typtypmod FROM typed d JOIN pg_catalog.pg_type ty ON ty.oid = d.typid WHERE ty.typtype = 'd'\n"
        "), col AS (\n"
        "    SELECT r.relname, a.attname, a.attnum, CASE WHEN tn.nspname = 'pg_catalog' THEN format_type(d.typid, d.typmod)\n"
        "                WHEN el.oid IS NOT NULL THEN el.typname || '[]' ELSE CAST(ty.typname AS text) END AS data_type\n"
        "      FROM typed d JOIN rels r ON r.oid = d.attrelid JOIN pg_catalog.pg_attribute a ON a.attrelid = d.attrelid AND a.attnum = d.attnum\n"
        "      JOIN pg_catalog.pg_type ty ON ty.oid = d.typid AND ty.typtype <> 'd' JOIN pg_catalog.pg_namespace tn ON tn.oid = ty.typnamespace\n"
        "      LEFT JOIN pg_catalog.pg_type el ON el.oid = ty.typelem AND ty.typlen = -1 AND ty.typcategory = 'A'\n"
        ")\nSELECT " + _head(e, tag, "h", [
            ("db", _db(m)), ("at", _at(e)), ("version", "current_setting('server_version_num')"),
            ("tables", "(SELECT COUNT(*) FROM rels)"),
            ("layout", "(SELECT CASE WHEN encode(sha256(convert_to(string_agg(relname || chr(31) || attname || chr(31) || data_type, chr(30) "
                       f"ORDER BY relname COLLATE \"C\", attnum), 'UTF8')), 'hex') = '{want}' THEN 1 ELSE 0 END FROM col)"),
            ("rls", "(SELECT COUNT(*) FROM rels WHERE relrowsecurity)"), ("end", "1")]))


def _part_sql(m: dbx.ExportModel, tag: str, x: Part, layouts: dict[str, list[dict]], done: dict[str, str]) -> str:
    e, q = m.source, _Q[m.source]
    tab = lambda n: f"{q(m.schema)}.{q(n)}"
    count = "COUNT_BIG(*)" if e == "sqlserver" else "COUNT(*)"
    big = lambda s: f"COALESCE(SUM(CAST({s} AS bigint)), 0)"
    if x.kind == "rows":
        inner, metrics = f"SELECT {count} AS n FROM {tab(x.table)} t", [("rows", "c.n")]
    elif x.kind == "key":
        keys = [f"k{i}" for i in range(1, len(x.columns) + 1)]
        pick = ", ".join(f"t.{q(c)} AS {k}" for c, k in zip(x.columns, keys))
        null = " OR ".join(f"g.{k} IS NULL" for k in keys)
        nulls = f"SELECT COALESCE(SUM(g.n), 0) AS n, COALESCE(SUM(g.n) FILTER (WHERE {null}), 0) AS nn, COUNT(*) FILTER (WHERE NOT ({null})) AS d\n"
        inner = ((nulls if e == "postgres" else f"SELECT {big('g.n')} AS n, {big(f'CASE WHEN {null} THEN g.n ELSE 0 END')} AS nn, {big(f'CASE WHEN {null} THEN 0 ELSE 1 END')} AS d\n") +
                 f"  FROM (SELECT {pick}, {count} AS n FROM {tab(x.table)} t GROUP BY {', '.join('t.' + q(c) for c in x.columns)}) g")
        metrics = [("rows", "c.n"), ("nulls", "c.nn"), ("distinct", "c.d")]
    else:
        keys = [f"k{i}" for i in range(1, len(x.columns) + 1)]
        pick = ", ".join(f"r.{q(c)} AS {k}" for c, k in zip(x.target_columns, keys))
        group = "" if x.target_unique else " GROUP BY " + ", ".join("r." + q(c) for c in x.target_columns)
        orphans = "COUNT(*) FILTER (WHERE p.k1 IS NULL)" if e == "postgres" else big("CASE WHEN p.k1 IS NULL THEN 1 ELSE 0 END")
        inner = (f"SELECT {count} AS n, {orphans} AS o\n"
                 f"  FROM {tab(x.table)} s LEFT JOIN (SELECT {pick} FROM {tab(x.target)} r{group}) p\n"
                 f"    ON {' AND '.join(f's.{q(c)} = p.{k}' for c, k in zip(x.columns, keys))}\n"
                 f" WHERE {' AND '.join(f's.{q(c)} IS NOT NULL' for c in x.columns)}")
        metrics = [("filled", "c.n"), ("orphans", "c.o")]
    kept = [("kept", _kept(m, x.table))] if e == "sqlserver" and x.kind != "link" else []
    head = _head(e, tag, x.id, [("db", _db(m)), ("at", _at(e)), ("shape", _shape(m, x.tables, layouts, done))] + kept + metrics + [("end", "1")])
    return f"SELECT {head}\nFROM (\n{inner}\n) c" + (f"\nOPTION (MAXDOP 1, MAX_GRANT_PERCENT = {GRANT_PERCENT})" if e == "sqlserver" else "")


def _wrap(engine: str, tag: str, part: str, sql: str) -> str:
    """One part as it is run: SQL Server one batch, an error becoming a line of its own; PostgreSQL one READ ONLY
    transaction with a statement and a lock timeout. The SELECT is given to sp_executesql as fixed text because CATCH does
    not see an error of its own level that stops the SELECT from being compiled (a table or column that is gone, two
    collations): https://learn.microsoft.com/en-us/sql/t-sql/language-elements/try-catch-transact-sql"""
    if engine == "sqlserver":
        text = sql.replace("'", "''")
        return (f"SET NOCOUNT ON; SET LOCK_TIMEOUT 5000; SET DEADLOCK_PRIORITY LOW;\nBEGIN TRY\nEXEC sys.sp_executesql N'{text};';\nEND TRY\nBEGIN CATCH\n"
                f"SELECT CONCAT('{MARK}|{tag}|{part}|error=', ERROR_NUMBER()) AS krusgraph_count;\nEND CATCH;\nGO")
    return (f"BEGIN TRANSACTION READ ONLY;\nSET LOCAL statement_timeout = '{STATEMENT_MINUTES}min'; SET LOCAL lock_timeout = '5s';\n"
            f"SET LOCAL max_parallel_workers_per_gather = 0; SET LOCAL row_security = off;\n{sql};\nCOMMIT;")


def _n(x: int | None) -> str:
    return "size not known" if x is None else "about " + f"{x:,}".replace(",", " ") + " rows by the engine's estimate, not a count"


def cost(m: dbx.ExportModel, x: Part) -> str:
    size = lambda n: f"{n} ({_n(m.table(n).row_count)})"
    if x.kind == "rows":
        return f"reads {size(x.table)} once"
    if x.kind == "key":
        return (f"reads {size(x.table)} once" + ("" if m.source == "sqlserver" and x.sure else " and groups it by the key; an index on the key makes it lighter"))
    if x.target == x.table:
        return f"reads {size(x.table)} twice and joins it to itself"
    return f"reads {size(x.table)} and {size(x.target)} once each and joins them"


def _intro(m: dbx.ExportModel, n: int) -> list[str]:
    e = m.source
    out = [
        f"-- Krusgraph counting script for {dbx.LABEL[e]} (round DBPATH1; result format {MARK}), {n} part(s).",
        "-- Read-only: each part is one SELECT. It returns one line per part with a part number and whole numbers (rows, NULLs,",
        "-- distinct keys, rows that find no parent, and yes/no as 1/0). It returns no name and no value from any row.",
        "-- Unlike the export script it READS THE TABLES: a part reads its table(s) from end to end. Each part says what it reads.",
        "-- Run it at a quiet hour or on a readable copy of the same database (the same database name).",
        "-- Leave a part out by deleting it, or run the parts one by one: a part without a result is reported as not counted.",
    ]
    if e == "sqlserver":
        out += [
            "-- For SQL Server 2016 or later; run by Krusgraph on SQL Server 2022 only, on a test server (docs/DB-EXPORT.md section 10).",
            "-- The login needs SELECT on the tables, and VIEW DEFINITION on the database so that the script can see whether row-level",
            "-- security hides rows. Each SELECT stands in EXEC sys.sp_executesql N'...' as fixed text (quotes doubled), so that every",
            "-- error, also a missing table, becomes a line with its number. A part gives up after five seconds behind a lock and is",
            f"-- chosen first in a deadlock; MAXDOP 1 keeps it on one processor and MAX_GRANT_PERCENT = {GRANT_PERCENT} limits its memory; what does not",
            f"-- fit goes to tempdb. sqlcmd's -t stops a part after {STATEMENT_MINUTES} minutes (Management Studio does not stop it).",
            "-- It reads at the database's own isolation level: without row versioning it takes shared locks page by page, and a writer",
            "-- may wait for a moment. An ALTER TABLE on a table waits until the part that reads it is done.",
            "-- SQL Server may make statistics of its own (_WA_Sys_...) on the counted columns, as for any query, when the database",
            "-- has AUTO_CREATE_STATISTICS on. The script itself writes nothing.",
            f"--   {RUN[e]}"]
    else:
        out += [
            "-- The role needs USAGE on the schema and SELECT on the tables. PostgreSQL 11 or later (run on 16).",
            f"-- Each part is its own READ ONLY transaction, stops after {STATEMENT_MINUTES} minutes, waits at most five seconds for a lock, uses no",
            "-- parallel workers, and fails instead of counting too little when row-level security would hide rows from the role.",
            "-- It takes no lock that stops readers or writers; an ALTER TABLE waits until the part is done. A long part holds back VACUUM's clean-up while it runs.",
            f"--   {RUN[e]}"]
    return out


def script(m: dbx.ExportModel, p, *, skip=(), max_rows: int | None = LARGE, skip_enforced: bool = False) -> dict:
    """{file, sql, run, parts, apart, left_out, ...}. sql: the header and every part up to max_rows estimated rows (None:
    all), small tables first. apart: the larger parts, each with its own sql. skip: table names. skip_enforced: only
    what the engine does not enforce itself."""
    ps = parts(m, p)
    tag = "-".join(fingerprint(m, ps))
    names = {t.name.lower() for t in m.tables.values()}
    skip = {str(s).strip().lower() for s in skip or () if str(s).strip()}
    if skip - names:
        raise CountError(f"tables to skip that the export does not have: {', '.join(sorted(skip - names))}")
    inside, apart, out = [], [], []
    layouts, done = _layouts(m), {}
    for x in ps:
        why = x.left_out
        if why is None and skip & {t.lower() for t in x.tables}:
            why = "left out on request"
        if why is None and skip_enforced and x.sure:
            why = "left out on request: the engine enforces it"
        e = {"part": x.id, "counts": {"rows": "rows", "key": "key", "link": "link"}[x.kind], "of": x.name, "cost": cost(m, x),
             **({"engine_says": x.state} if x.state else {})}
        if why is not None:
            out.append({**e, "why": why})
            continue
        sql = f"-- part {x.id}: {e['counts']} of {x.name}\n--   {e['cost']}\n" + _wrap(m.source, tag, x.id, _part_sql(m, tag, x, layouts, done))
        if max_rows is not None and x.estimate is not None and x.estimate > max_rows:
            apart.append({**e, "sql": sql, "file": FILE_NAMES[m.source].replace(".sql", f"-{x.id}.sql"),
                          "run": RUN[m.source].replace(".sql", f"-{x.id}.sql").replace(".txt", f"-{x.id}.txt")})
        else:
            inside.append((x.estimate is None, x.estimate or 0, e, sql))
    inside.sort(key=lambda t: t[:2])
    head = f"-- part h: which database this is, and whether its columns are the export's (catalog views only)\n" + _wrap(
        m.source, tag, "h", _header_sql(m, tag))
    bad = _bad_name(m.schema, m.database or "")
    text = "\n".join(_intro(m, len(inside) + 1)) + "\n\n" + "\n\n".join([head] + [s for *_, s in inside]) + "\n"
    return {"file": FILE_NAMES[m.source], "sql": None if bad else text, "run": RUN[m.source], "result_file": RESULT_NAME,
            "parts": [e for _, _, e, _ in inside], "apart": apart, "left_out": out, "max_rows": max_rows,
            "run_by_krusgraph": ("on PostgreSQL 16 (rounds DBPATH1, DBRUN3)" if m.source == "postgres" else "on SQL Server 2022 (round DBRUN3)")}


# ------------------------------------------------------------------------------------------------------ the result

def is_result(x) -> bool:
    return isinstance(x, str) and any(k + "|" in x[:MAX_BYTES + 1] for k in (MARK, OLD_MARK))


def split(export) -> tuple[object, str | None]:
    """(the export without them, the text of the counting result files in it). A file is a counting result when it holds
    a result line, or when its name says counts and it is not JSON."""
    if not isinstance(export, dict) or len(export) < 2 or export.get("format") == dbx.FORMAT:
        return export, None
    mine = {k: v for k, v in export.items() if isinstance(v, str) and (
        is_result(v) or ("count" in str(k).lower() and v.lstrip("\ufeff").lstrip()[:1] not in ("{", "[")))}
    if not mine or len(mine) == len(export):
        return export, None
    return {k: v for k, v in export.items() if k not in mine}, "\n".join(mine.values())


@dataclass
class Result:
    lines: dict = field(default_factory=dict)      # (database, plan, part) -> {metric: number}
    errors: int = 0                                # messages of the client itself (sqlcmd), without a part number


def _keep(lines: dict, key: tuple, got: dict, where: str) -> None:
    """One part's numbers, once: a run that worked goes before an error, the later of two equal runs before the earlier."""
    old = lines.get(key)
    if old is not None and list(old) != ["error"] and list(got) != ["error"] and \
            {k: v for k, v in old.items() if k != "at"} != {k: v for k, v in got.items() if k != "at"}:
        raise CountError(f"{where}: part {key[2]} is there twice with different numbers; keep the run you mean")
    if old is None or list(old) == ["error"] or (list(got) != ["error"] and got["at"] >= old["at"]):
        lines[key] = got


def read(source) -> Result:
    """The pasted text (str), the saved file (Path) or several of them (a list: large parts are run apart), strictly: result lines and what a client prints around them, nothing
    else. A line that is neither is refused by its number and never quoted, because it could be a value from a row. Text is
    never taken as a file's name: on the hosted server it comes from the caller."""
    if isinstance(source, (list, tuple)):
        if len(source) == 1:
            return read(source[0])
        out = Result()
        for x in source:                           # each file by itself, so that a line number is the file's own
            r = read(x)
            for k, v in r.lines.items():
                _keep(out.lines, k, v, str(x) if isinstance(x, Path) else "counts")
            out.errors += r.errors
        return out
    if isinstance(source, Path):
        if not source.is_file():
            raise CountError(f"{source}: no such file (the counting script's result)")
        if source.stat().st_size > MAX_BYTES:
            raise CountError(f"{source}: over {MAX_BYTES} bytes; it holds one short line per part")
        text = dbx._decode(source.read_bytes(), str(source))
    elif isinstance(source, str):
        text = source
    else:
        raise CountError("counts: give the counting script's result as text")
    if len(text.encode("utf-8", "replace")) > MAX_BYTES:
        raise CountError(f"counts: over {MAX_BYTES} bytes; it holds one short line per part")
    out, after_error = Result(), False
    for i, raw in enumerate(text.lstrip("\ufeff").splitlines(), 1):
        line = raw.strip("\ufeff").strip().strip("|").strip()
        if len(line) > 1 and line[0] == line[-1] == '"':
            line = line[1:-1]
        if not line or _AROUND.match(line):
            after_error = False
            continue
        if _SQLCMD_ERROR.match(line):
            out.errors, after_error = out.errors + 1, not line.startswith(("Timeout", "Sqlcmd", "mssql"))
            continue
        g = _LINE.match(line)
        if g is None:
            if after_error:                        # the text of sqlcmd's own message, on the line after "Msg ..."
                after_error = False
                continue
            if line.startswith(OLD_MARK + "|"):
                raise CountError(f"counts, line {i}: made by an earlier version of the counting script. Write the script again and run that")
            raise CountError(f"counts, line {i}: not a line the counting script prints. Give its result unchanged (the lines that "
                             f"start with {MARK})" + ("; this one is cut or changed" if line.startswith("krusgraph-count") else ""))
        after_error = False
        pairs = [x.split("=") for x in g.group(4)[1:].split("|")]
        got, part = {k: int(v) for k, v in pairs}, g.group(3)
        sets = {"h": ("h",), "t": ("rows", "key"), "k": ("key",), "l": ("link",)}[part[0]]
        if list(got) != ["error"] and got.get("end") != 1:
            raise CountError(f"counts, line {i}: part {part} is cut before its end (end=1). Give the whole result")
        if len(got) != len(pairs) or (list(got) != ["error"] and tuple(got) not in [x[s] for s in sets for x in (METRICS, _MS)]):
            raise CountError(f"counts, line {i}: part {part} does not have the numbers the script prints for it")
        if any(got.get(f, 0) > 2 for f in _FLAGS):
            raise CountError(f"counts, line {i}: part {part} has a yes/no that is not 1, 0 or 2")
        if got.get("nulls", 0) + got.get("distinct", 0) > got.get("rows", 0) and "distinct" in got:
            raise CountError(f"counts, line {i}: part {part} has more NULLs and distinct values than rows")
        if got.get("orphans", 0) > got.get("filled", 0):
            raise CountError(f"counts, line {i}: part {part} has more rows without a parent than rows with a value")
        _keep(out.lines, (g.group(1), g.group(2), part), got, f"counts, line {i}")
    if not out.lines:
        raise CountError("counts: no result line in it (each starts with " + MARK + ")" +
                         (": the client reported errors only" if out.errors else ""))
    return out


def _when(at: int) -> str | None:
    try:
        return datetime.fromtimestamp(at, timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    except (ValueError, OverflowError, OSError):
        return None


def _rows(n: int) -> str:
    return f"{n:,} row".replace(",", " ") + ("" if n == 1 else "s")


def status(m: dbx.ExportModel, p, result=None) -> dict:
    """The plan's `count_before_move`: per key and link holds, broken or not_counted, with the numbers; per table the
    counted rows and, apart from them, the engine's estimate."""
    ps = parts(m, p)
    db, plan = fingerprint(m, ps)
    res = result if isinstance(result, Result) or result is None else read(result)
    label, findings, whole = dbx.LABEL[m.source], [], None
    lines: dict = {}
    if res is None:
        state, whole = "none", "not counted yet: run the counting script in your own database and give its result"
    else:
        lines = {k[2]: v for k, v in res.lines.items() if k[:2] == (db, plan)}
        other = [k for k in res.lines if k[0] != db]
        old = [k for k in res.lines if k[0] == db and k[1] != plan]
        state = "read" if lines else ("other_database" if other else "stale")
        if state == "other_database":
            whole = "not counted: the result was made for another database or schema than this export"
        elif state == "stale":
            whole = ("not counted: the result was made from another export of this schema; its tables, columns or keys have changed "
                     "since (or another version of Krusgraph wrote the script). Write the script again from this export and run that")
        if lines and other:
            findings.append(f"{len(other)} line(s) belong to another database or schema and were left out")
        if lines and old:
            findings.append(f"{len(old)} line(s) were made from an earlier export of this schema and were left out")
        if res.errors:
            findings.append(f"the client reported {res.errors} error(s) without saying which part; those parts have no result")
        if whole:
            findings.insert(0, whole[0].upper() + whole[1:])
    here = [v for v in lines.values() if "db" in v]
    if here and all(v["db"] == 0 for v in here):
        state, whole = "other_database", (f"not counted: the script was run in another database than {m.database}, the one in the export")
        findings.insert(0, whole[0].upper() + whole[1:])
    h = lines.get("h")
    if state == "read":
        if h is None or "db" not in h:
            findings.append("part h (which database, which columns) has no result: whether the rest of the schema has changed since the export is not checked")
        elif h["db"] != 0:
            major = lambda v: v if m.source == "sqlserver" or v is None else v // 10000
            if m.server_version is not None and major(h["version"]) != major(m.server_version):
                findings.append(f"the server is another version ({major(h['version'])}) than in the export ({major(m.server_version)}): "
                                "check that it is the same database, or export again after the upgrade")
            if h["tables"] != m.n_objects:
                findings.append(f"the schema now has {h['tables']} tables and views, and the export {m.n_objects}: export again, or the "
                                "plan misses what was added or removed (a login that sees fewer tables gives the same sign)")
            elif h["layout"] == 0:
                findings.append("a column in the schema has been added, removed, renamed or given another type since the export: export "
                                "again before you land the tables. The parts below whose own columns are unchanged still count")
            if h["rls"] and m.source == "sqlserver":
                findings.append(f"row-level security filters {h['rls']} table(s) in the schema: SQL Server hides rows from a login without an "
                                "error. A table of which fewer rows were counted than SQL Server keeps is not counted: run it as a login the policies let through")

    no_policy = h is not None and h.get("rls") == 0 and h.get("sees") == 1
    seen_whole = {x.table for x in ps if x.kind != "link" and "kept" in (v := lines.get(x.id, {})) and v["rows"] >= v["kept"]}

    def hidden(x: Part) -> str | None:
        """SQL Server: why the part's numbers may be of fewer rows than the table has."""
        if m.source != "sqlserver" or no_policy or seen_whole.issuperset(x.tables):
            return None
        names = " or ".join(n for n in x.tables if n not in seen_whole)
        if h is not None and h.get("rls"):
            return (f"not counted: the schema has row-level security, and the login may not have been shown every row of {names}: SQL Server "
                    "hides rows without an error. Count it as a login the policies let through")
        return (f"not counted: it cannot be told whether the login was shown every row of {names}. Give it VIEW DEFINITION on the database, or it "
                "does not see whether row-level security hides rows, and run part h and this part again")

    def fate(x: Part) -> tuple[str | None, dict]:
        """(why it is not counted, or None; its numbers)"""
        if whole:
            return whole, {}
        v = lines.get(x.id)
        if v is None:
            return "not counted: " + (x.left_out or f"part {x.id} has no line in the result (left out, stopped by the time limit, or the "
                                                    "login may not read the table)"), {}
        if "error" in v:
            why = {1222: "the table was locked for more than five seconds", 229: "the login may not read the table",
                   230: "the login may not read a column of it",
                   207: "a column is not there any more", 208: "the table is not there any more, or the login may not see it",
                   468: "the two columns have different collations, and SQL Server does not compare them; count again after landing",
                   245: "the two columns have different types, and a value does not convert",
                   1205: "it gave way in a deadlock; run the part again", 1105: "tempdb is full", 701: "not enough memory",
                   8645: "it waited too long for memory; run it at a quieter hour"}.get(v["error"])
            return f"not counted: SQL Server answered error {v['error']}" + (f" ({why})" if why else ""), {}
        if v["db"] == 0:
            return f"not counted: this part was run in another database than {m.database}", {}
        if v["shape"] == 0:
            return "not counted: the columns of " + " or ".join(x.tables) + " have changed since the export; export again", {}
        if (why := hidden(x)) is not None:
            return why, {}
        return None, v

    types_of: dict = {}

    def entry(x: Part) -> dict:
        e = {"part": x.id, **({"table": x.table, "columns": x.columns} if x.kind == "key" else
                              {"source": x.table, "source_cols": x.columns, "target": x.target, "target_cols": x.target_columns}),
             "declared": x.declared, "rule": x.rule, **({"engine_says": x.state} if x.state else {})}
        why, v = fate(x)
        if why:
            e.update(status="not_counted", says=why)
            if x.sure and not whole:
                e["says"] += f". {label} enforces it, so it is expected to hold"
            return e
        when = _when(v["at"])
        if x.kind == "key":
            extra = v["rows"] - v["nulls"] - v["distinct"]
            e["counted"] = {"rows": v["rows"], "nulls": v["nulls"], "distinct": v["distinct"], "duplicates": extra}
            if v["rows"] == 0:
                e.update(status="not_counted", says="counted, and the table is empty: nothing shows whether the key holds")
            elif extra or v["nulls"]:
                bits = ([f"{_rows(extra)} that repeat a key another row already has"] if extra else []) + (
                    [f"{_rows(v['nulls'])} without a value in the key"] if v["nulls"] else [])
                e.update(status="broken", rows_broken=extra + v["nulls"],
                         says=f"counted and broken: {' and '.join(bits)}, of {_rows(v['rows'])}")
            else:
                e.update(status="holds", says=f"counted and holds: unique and filled in all {_rows(v['rows'])}")
        else:
            e["counted"] = {"rows_with_value": v["filled"], "orphans": v["orphans"]}
            if v["filled"] == 0:
                e.update(status="not_counted", says="counted, and no row has a value in it: nothing shows whether the link holds")
            elif v["orphans"]:
                e.update(status="broken", rows_broken=v["orphans"], says=f"counted and broken: {_rows(v['orphans'])} of {v['filled']:,} with a value "
                         .replace(",", " ") + f"find no row in {x.target}")
            else:
                e.update(status="holds", says=f"counted and holds: all {_rows(v['filled'])} with a value find a row in {x.target}")
        if when:
            e["counted_at"] = when
        if x.table not in types_of:
            types_of[x.table] = {c.name.lower(): dbx._base(c.data_type) for c in m.table(x.table).columns}
        types = types_of[x.table]
        if m.source == "sqlserver" and e["status"] != "not_counted" and any(types.get(c.lower()) in _TEXT for c in x.columns):
            e["after_landing"] = COLLATION["says"]
        return e

    keys = [entry(x) for x in ps if x.kind == "key"]
    links = [entry(x) for x in ps if x.kind == "link"]
    tables = []
    for x in ps:
        if not x.id.startswith("t"):
            continue
        why, v = fate(x)
        t = {"table": x.table, "counted_rows": v.get("rows"), "estimated_rows": x.estimate}
        if why:
            t["not_counted"] = why
        tables.append(t)
    tally = {s: sum(1 for e in keys + links if e["status"] == s) for s in STATUSES}
    broken = [f"{e['table']}({', '.join(e['columns'])})" if "table" in e else f"{e['source']}({', '.join(e['source_cols'])}) -> {e['target']}"
              for e in keys + links if e["status"] == "broken"]
    says = ("Nothing is counted yet: the keys and links below are what the database declares or Krusgraph's rules found." if state == "none" else
            f"Counted in the source: {tally['holds']} of {len(keys) + len(links)} keys and links hold, {tally['broken']} are broken, "
            f"{tally['not_counted']} are not counted.")
    return {
        "result": state, "says": says, "counts": tally, "keys": keys, "links": links, "tables": tables, "findings": findings,
        "broken": [f"{b}: {e['says']}. Repair it in the source, or decide to land it as it is and leave the key or link out"
                   for b, e in zip(broken, [e for e in keys + links if e["status"] == "broken"])],
        "estimates": "estimated_rows is the engine's own estimate and not a count; counted_rows is a count, or none",
        "read": "whole numbers only: the result holds no name and no value from a row",
        "collation": COLLATION if any("after_landing" in e for e in keys + links) else None,
        "docs": "docs/DB-EXPORT.md section 10",
    }


def as_before(st: dict) -> dict[str, str]:
    """The counted keys and links as the metrics of compare.counting_sql (without totals), for declared_status'
    `source_counted`. Not a before-result for the comparison after landing: that one needs the totals too."""
    out = {}
    for e in st["keys"]:
        if "counted" in e and e["part"].startswith("t"):
            t = e["table"].lower()
            out.update({f"rows|{t}": str(e["counted"]["rows"]), f"key_null|{t}": str(e["counted"]["nulls"]),
                        f"key_distinct|{t}": str(e["counted"]["distinct"])})
    for e in st["links"]:
        if "counted" in e:
            out[f"orphans|{e['source'].lower()}({','.join(c.lower() for c in e['source_cols'])})->{e['target'].lower()}"] = str(e["counted"]["orphans"])
    return out
