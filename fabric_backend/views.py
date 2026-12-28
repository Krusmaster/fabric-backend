"""T-SQL views over the plan, in a schema of their own: one wide view per fact table (the table with its dimensions
joined in through the plan's relationships), one per header table (orders with its customer and ship-to address, the
table order_items holds the lines of) and one view per relationship that is hard to read. Only
CREATE SCHEMA (when missing) and CREATE OR ALTER VIEW inside that schema; never DROP, never anything outside it.
Identifiers come from the source's metadata and are quoted as in evidence.qi.

Where this may run (MicrosoftDocs/fabric-docs [6b1f955], read 25 October 2026):
- docs/data-engineering/lakehouse-sql-analytics-endpoint.md: the SQL analytics endpoint is read-only over the Delta
  tables, and within that boundary you can "Create views, functions, and stored procedures — … T-SQL objects that
  persist in the SQL analytics endpoint"; "the experience and limitations are the same" for the endpoints of
  warehouses, mirrored databases and SQL databases. The same page: "Schema and table names can't contain / or \\".
- docs/data-warehouse/ingest-data-warehouse-tables-tsql.md shows CREATE SCHEMA in a warehouse.
So views are possible on a lakehouse's SQL analytics endpoint; if an endpoint still refuses the DDL (permissions,
or an endpoint type that does not allow it), the tool says so and suggests a warehouse.
"""
from __future__ import annotations

import re

from .dialects import TSQL, Dialect
from .evidence import qi
from .infer import Plan, PlanInputError, Relationship, _line_like, _norm, _singulars, _words
from .prefixed_names import in_schema

_LINE_WORDS = {"detail", "details", "line", "lines", "item", "items", "row", "rows", "position", "positions"}
_HEADER_WORDS = {"header", "headers", "hdr", "head"}

DEFAULT_SCHEMA = "krusgraph"
_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,119}\Z")


def schema_sql(target: str, dialect: Dialect = TSQL) -> str:
    """Create the views' schema when it does not exist; the name is validated, and the literal is escaped."""
    if not _NAME.match(target):
        raise PlanInputError("views_schema: the schema name must be letters, digits and underscores")
    if dialect is not TSQL:
        return f"CREATE SCHEMA IF NOT EXISTS {dialect.schema(target)}"
    lit = target.replace("'", "''")
    return f"IF NOT EXISTS (SELECT 1 FROM sys.schemas WHERE name = '{lit}') EXEC('CREATE SCHEMA {qi(target)}')"


def fact_tables(plan: Plan) -> list[str]:
    """Tables with two or more references out and none in: order lines, transactions, events."""
    out_deg: dict[str, int] = {}
    in_deg: dict[str, int] = {}
    for r in plan.relationships:
        out_deg[r.source] = out_deg.get(r.source, 0) + 1
        in_deg[r.target] = in_deg.get(r.target, 0) + 1
    return [t.name for t in plan.schema if out_deg.get(t.name, 0) >= 2 and in_deg.get(t.name, 0) == 0]


def _base(name: str, drop: set[str]) -> set[str]:
    """The name without a trailing line or header word, singular and plural: order_items -> order(s),
    SalesOrderHeader -> salesorder(s)."""
    words = _words(name)
    while len(words) > 1 and words[-1] in drop:
        words = words[:-1]
    return {_norm(x) for x in _singulars("_".join(words))}


def header_tables(plan: Plan) -> list[tuple[str, str]]:
    """(header, fact holding its lines) for each table a fact table points at that is itself a fact with at least one
    dimension: it refers on to a keyed table, and it is the fact's header, because the fact's key is the reference to it
    plus a line number (order_items: order_id + line_no) or the fact is named after it with a line word
    (SalesOrderDetail -> SalesOrderHeader). A dimension with a snowflake behind it (products -> categories) is neither."""
    facts = fact_tables(plan)
    out: list[tuple[str, str]] = []
    for fact in facts:
        key = [c.lower() for c in plan.keys.get(fact, ([], ""))[0]]
        for r in sorted((x for x in plan.relationships if x.source == fact), key=lambda x: (x.target, x.source_cols)):
            h = r.target
            if h in facts or h not in plan.keys or any(h == done for done, _ in out):
                continue
            if not any(x.source == h and x.target in plan.keys and x.target not in (h, fact) for x in plan.relationships):
                continue                                                              # no dimension of its own
            in_key = all(c.lower() in key for c in r.source_cols) and any(_line_like(c) for c in key if c not in {s.lower() for s in r.source_cols})
            named = _words(fact)[-1:] != [] and _words(fact)[-1] in _LINE_WORDS and bool(_base(fact, _LINE_WORDS) & _base(h, _HEADER_WORDS))
            if in_key or named:
                out.append((h, fact))
    return out


def dimension_chain(plan: Plan, fact: str) -> list[tuple[str, Relationship, str]]:
    """(alias of the table holding the reference, relationship, alias of the target) for every table reachable from the
    fact by following references many-to-one, breadth first, each table once (the first path wins)."""
    by_source: dict[str, list[Relationship]] = {}
    for r in plan.relationships:
        by_source.setdefault(r.source, []).append(r)
    alias = {fact: "f"}
    order = [fact]
    chain: list[tuple[str, Relationship, str]] = []
    i = 0
    while i < len(order):
        t = order[i]
        i += 1
        for r in sorted(by_source.get(t, []), key=lambda x: (x.target, x.source_cols)):
            if r.target in alias or r.target not in plan.keys:
                continue
            alias[r.target] = f"d{len(alias)}"
            order.append(r.target)
            chain.append((alias[t], r, alias[r.target]))
    return chain


def _unique(names: list[str]) -> list[str]:
    seen: dict[str, int] = {}
    out = []
    for n in names:
        k = n.lower()
        seen[k] = seen.get(k, 0) + 1
        out.append(n if seen[k] == 1 else f"{n}_{seen[k]}")
    return out


def wide_view_sql(plan: Plan, fact: str, target: str, dialect: Dialect = TSQL, why: str = "",
                  hidden: set[tuple[str, str]] = frozenset()) -> tuple[str, list[str]]:
    """`hidden`: (table, column) left out of the view, the columns privacy.py flags (n87)."""
    schema = plan.schema.schema
    qi = dialect.quote
    chain = dimension_chain(plan, fact)
    safe = lambda t, c: in_schema(plan.schema, t, c)            # noqa: E731
    cast = _guid_cast(plan, dialect)                             # GUID1: uniqueidentifier as text, with the switch on
    cols = [cast(fact, c, f"f.{qi(c)}") for c in plan.schema[fact].column_names if (fact, c) not in hidden]
    aliases = [safe(fact, c) for c in plan.schema[fact].column_names if (fact, c) not in hidden]   # TB3: VBAK~VBELN AS VBELN
    frm, note, signed = _rows(plan, fact, dialect, hidden)       # DRAFTSUM1: the table itself with KRUSGRAPH_TRUE_TOTALS off
    cols += [f"f.{qi(n)}" for n in signed]
    aliases += [in_schema(plan.schema, fact, n) for n in signed]
    joins = []
    tables = [fact]
    for src_alias, r, tgt_alias in chain:
        on = " AND ".join(f"{src_alias}.{qi(a)} = {tgt_alias}.{qi(b)}" for a, b in zip(r.source_cols, r.target_cols))
        joins.append(f"    LEFT JOIN {dialect.table(schema, r.target)} AS {tgt_alias} ON {on}")
        tables.append(r.target)
        for c in plan.schema[r.target].column_names:
            if (r.target, c) in hidden:
                continue
            cols.append(cast(r.target, c, f"{tgt_alias}.{qi(c)}"))
            aliases.append(f"{r.target}_{safe(r.target, c)}")
    aliases = _unique(aliases)
    select = ",\n    ".join(f"{expr} AS {qi(a)}" for expr, a in zip(cols, aliases))
    sql = (f"{dialect.create_view} {dialect.table(target, 'vw_' + fact)}{dialect.view_comment(why)} AS\n{note}SELECT\n    {select}\n"
           f"FROM {frm} AS f\n" + "\n".join(joins))
    return sql.rstrip(), tables


def _rows(plan: Plan, table: str, dialect: Dialect, hidden=frozenset()) -> tuple[str, str, list[str]]:
    """DRAFTSUM1: (what a view reads for `table`, comment lines, signed columns): the rows that count toward a total and the
    amounts with SAP's sign, with KRUSGRAPH_TRUE_TOTALS on; the table itself, nothing and nothing with it off."""
    from . import draft_totals as _draft
    from .codegen import one_line
    at = lambda t: dialect.table(plan.schema.schema, t)          # noqa: E731
    got = _draft.source_sql(plan, table, at, dialect.quote, tsql=dialect is TSQL, indent="    ")
    if not got:
        return at(table), "", []
    return (f"(\n    {got['sql']}\n)", "".join(f"-- {one_line(x)}\n" for x in _draft.comments(got, table)),
            [n for c, n in got["signed"].items() if (table, c) not in hidden])


def _guid_cast(plan: Plan, dialect: Dialect):
    """GUID1 (KRUSGRAPH_GUID1, off by default): (table, column, expression) -> the select expression, CAST(... AS
    varchar(36)) for a uniqueidentifier column in T-SQL, so a Direct Lake model on the view reads text; off, or in
    another dialect, the expression as it is."""
    from . import guid_columns as _guids
    if dialect is not TSQL or not _guids.on():
        return lambda t, c, expr: expr
    types = {(t.name, c.name): c.data_type for t in plan.schema for c in t.columns}
    return lambda t, c, expr: _guids.view_expr(expr, types.get((t, c)), True)


def hard_relationships(plan: Plan) -> list[Relationship]:
    """Links a reader would not guess from the names: weaker rules (R2, R3, R4), confirmed ones, and references whose
    column names a role rather than the table (ship_to_id -> addresses)."""
    out = []
    for r in plan.relationships:
        bases = {b.lower() for b in _singulars(r.target)} | {r.target.lower()}
        role = r.field_name.lower() not in {b.replace("_", "") for b in bases} and r.field_name.lower() not in bases
        if r.rule in ("R2", "R3", "R4", "confirmed") or role:
            out.append(r)
    return out


def relationship_view_sql(plan: Plan, r: Relationship, target: str, dialect: Dialect = TSQL, why: str = "",
                          hidden: set[tuple[str, str]] = frozenset()) -> str:
    schema = plan.schema.schema
    qi = dialect.quote
    on = " AND ".join(f"s.{qi(a)} = t.{qi(b)}" for a, b in zip(r.source_cols, r.target_cols))
    # (expression, alias) pairs, as wide_view_sql keeps them: the aliases are made unique as names, never re-read from
    # the SQL, so a column with ] or " AS " in its name keeps it (review L7)
    safe = lambda t, c: in_schema(plan.schema, t, c)            # noqa: E731  TB3: VBAK~VBELN AS VBELN
    cast = _guid_cast(plan, dialect)                             # GUID1
    cols = [(cast(r.source, c, f"s.{qi(c)}"), safe(r.source, c)) for c in plan.schema[r.source].column_names if (r.source, c) not in hidden]
    cols += [(cast(r.target, c, f"t.{qi(c)}"), f"{r.target}_{safe(r.target, c)}") for c in plan.schema[r.target].column_names if (r.target, c) not in hidden]
    frm, note, signed = _rows(plan, r.source, dialect, hidden)   # DRAFTSUM1
    cols += [(f"s.{qi(n)}", safe(r.source, n)) for n in signed]
    aliases = _unique([a for _, a in cols])
    name = f"vw_{r.source}_{r.field_name}"
    return (f"{dialect.create_view} {dialect.table(target, name)}{dialect.view_comment(why)} AS\n{note}SELECT\n    "
            + ",\n    ".join(f"{expr} AS {qi(a)}" for (expr, _), a in zip(cols, aliases))
            + f"\nFROM {frm} AS s\n    LEFT JOIN {dialect.table(schema, r.target)} AS t ON {on}")


def statements(plan: Plan, target: str = DEFAULT_SCHEMA, dialect: Dialect = TSQL, show_personal_data: bool = False) -> dict:
    """{"schema": <sql>, "views": [{"name", "sql", "why", "tables"}], "personal_left_out": [...]} — the fact views first,
    then one per hard link. T-SQL by default; another dialect (dialects.py) gives that platform's CREATE VIEW, with the
    reason as its comment where the dialect has view comments. The columns privacy.py flags are left out of every view
    (n87: the same rule as sample_rows, the drafted queries and the gold views) unless show_personal_data."""
    from . import privacy
    if (plan.schema.schema or "").lower() == (target or "").lower():
        # as silver.spec and gold.spec refuse theirs: CREATE OR ALTER VIEW in the source schema would replace a view of
        # the same name there (vw_orders), against "in a schema of their own" (review of 8 November 2026, M1)
        raise PlanInputError(f"views_schema {target!r} is the source schema; the views need a schema of their own")
    flagged = {} if show_personal_data else privacy.personal_columns(plan.schema)
    hidden = set(flagged)
    views = []
    for fact in fact_tables(plan):
        sql, tables = wide_view_sql(plan, fact, target, hidden=hidden)
        why = f"{fact} is a fact table ({len(tables) - 1} dimensions joined in through the plan's relationships)"
        if dialect is not TSQL:
            sql, _ = wide_view_sql(plan, fact, target, dialect, why, hidden=hidden)
        views.append({"name": f"vw_{fact}", "sql": sql, "tables": tables, "why": why})
    for header, lines in header_tables(plan):
        sql, tables = wide_view_sql(plan, header, target, hidden=hidden)
        why = (f"{header} is a header table: {lines} holds its lines; one row per {header} row, with its "
               f"{len(tables) - 1} dimension(s) joined in")
        if dialect is not TSQL:
            sql, _ = wide_view_sql(plan, header, target, dialect, why, hidden=hidden)
        views.append({"name": f"vw_{header}", "sql": sql, "tables": tables, "why": why})
    for r in hard_relationships(plan):
        reason = {"R2": "the column has the target key's name, not the target's name", "R3": "the link spans several columns",
                  "R4": "the column abbreviates or role-prefixes the target", "confirmed": "the link was given by hand, the names do not show it"
                  }.get(r.rule, f"the column names a role ({r.field_name}), not the table")
        why = f"{r.source}.{'+'.join(r.source_cols)} -> {r.target} ({r.rule}): {reason}"
        views.append({"name": f"vw_{r.source}_{r.field_name}", "sql": relationship_view_sql(plan, r, target, dialect, why, hidden),
                      "tables": [r.source, r.target], "why": why})
    in_views = {t for v in views for t in v["tables"]}
    left_out = [f for f in privacy.findings(flagged) if f["table"] in in_views]
    from . import draft_totals as _draft
    live = {t: _draft.source_sql(plan, t, str, str) for t in dict.fromkeys(v["tables"][0] for v in views)} if _draft.on() else {}
    return {"schema": target, "schema_sql": schema_sql(target, dialect), "views": views, "personal_left_out": left_out,
            **({"true_totals": x} if (x := _draft.said(plan, live)) else {})}


def apply(stmts: dict, run, log: list[dict] | None = None) -> list[dict]:
    """Run the schema statement and each view through `run(sql)` (a DB-API statement runner), stopping at the first
    failure; returns one line per statement. Pass `log` to keep the lines written before a failure."""
    log = log if log is not None else []
    log.append({"statement": "schema", "name": stmts["schema"]})
    run(stmts["schema_sql"])
    log[0]["status"] = "ok"
    for v in stmts["views"]:
        entry = {"statement": "view", "name": v["name"]}
        log.append(entry)
        run(v["sql"])
        entry["status"] = "ok"
    return log
