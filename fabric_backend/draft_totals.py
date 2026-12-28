"""DRAFTSUM1 (28 December 2026): GOLDSUM1's rules for a true total (gold_totals.py) in the drafts that are not Fabric's gold
views, behind the same operator switch, KRUSGRAPH_TRUE_TOTALS (off by default: every draft stays byte for byte as before).

| Rule, as gold_totals has it | Here |
|---|---|
| A row whose reference finds nothing is kept | The Databricks silver step keeps it, a drafted query joins with LEFT JOIN, and dbt already did |
| A line whose own document is missing is left out | `rules`, kind `document` |
| A row marked deleted, or whose document is, is left out | `rules`, kinds `deleted` and `document` |
| A SAP client with no company code is left out | `rules`, kind `client` |
| SAP's credit postings count as minus | `source_sql` adds `<amount>_signed` |

`source_sql` is a fact table as a SELECT with those rows left out and those columns added. It is what a Databricks metric
view and a Snowflake semantic view read (both take a query as their source), what a dbt mart and a T-SQL view select from,
and what the shared customer's facts are copied from. None when a table has nothing to leave out or sign, and then the
draft is the one from before.

Sources, read 28 December 2026: docs.databricks.com/aws/en/metric-views/yaml-ref (a source can be a SQL query),
docs.databricks.com/aws/en/ldp/expectations (an expectation without ON VIOLATION keeps the row and counts it),
docs.snowflake.com/en/user-guide/views-semantic/semantic-view-yaml-spec (base_table.definition is a SQL query). SAP's sign:
gold_totals.SOURCES.

By name only: no row is read and no query is run."""
from __future__ import annotations

from . import gold_totals as _g
from .row_checks import deleted_column

on = _g.on


def rules(plan, table: str, docs: list[tuple[str, list[tuple[str, str]]]] | None = None) -> list[dict]:
    """What takes a row of `table` out of a total: its own deletion mark, its document (missing, or marked deleted) and
    its SAP client. `docs` ([(document, [(column, its column)])]) replaces the plan's own answer where there is no plan."""
    out = []
    own = deleted_column(plan.schema[table])
    if own:
        out.append({"kind": "deleted", "column": own, "type": _g._type(plan, table, own),
                    "why": f"rows that {table}.{own} marks as deleted in the source"})
    if docs is None:
        docs = []
        for t in _g.documents(plan, table):
            r = next((r for r in plan.relationships if r.source == table and r.target == t), None)
            if r is not None and t in plan.schema:
                docs.append((t, list(zip(r.source_cols, r.target_cols))))
    for t, on_ in docs:
        c = deleted_column(plan.schema[t])
        out.append({"kind": "document", "table": t, "on": on_, "column": c, "type": _g._type(plan, t, c) if c else None,
                    "why": f"{table} rows whose {t} is missing (each belongs to one)" + (f", or marked deleted by {t}.{c}" if c else "")})
    cl = _g.client(plan, table)
    if cl:
        out.append({"kind": "client", "column": cl["column"], "table": cl["organisation"], "organisation_column": cl["organisation_column"],
                    "why": f"rows of a SAP client with no company code in {cl['organisation']} (a test client, say)"})
    return out


def _is_set(x: str, kind: str, tsql: bool) -> str:
    """gold_totals' predicate; T-SQL has no STRING type for a column whose type is not known."""
    return _g._set_sql(x, kind).replace(" AS STRING)", " AS NVARCHAR(40))") if tsql else _g._set_sql(x, kind)


def predicates(rs: list[dict], alias: str, at, q, name=None, tsql: bool = False, table: str = "") -> tuple[list[str], list[str]]:
    """(joins, predicates) of the rules: a row counts when every predicate is true. A document is looked up through a LEFT
    JOIN on its distinct keys, so no row repeats and no engine needs a correlated subquery. `at(table)` is a table as the
    draft writes it, `q` quotes a name and `name(table, column)` gives a column's name there (dbt's staging models rename)."""
    name = name or (lambda _t, c: c)
    joins, out = [], []
    for i, r in enumerate(rs, 1):
        mine = lambda c: f"{alias}.{q(name(table, c))}"                                       # noqa: E731
        if r["kind"] == "deleted":
            out.append(f"({mine(r['column'])} IS NULL OR NOT ({_is_set(mine(r['column']), r['type'], tsql)}))")
        elif r["kind"] == "document":
            h, live = f"doc{i}", ""
            if r["column"]:
                x = f"d.{q(name(r['table'], r['column']))}"
                live = f" WHERE {x} IS NULL OR NOT ({_is_set(x, r['type'], tsql)})"
            keys = ", ".join(f"d.{q(name(r['table'], b))} AS k{n}" for n, (_, b) in enumerate(r["on"], 1))
            joins.append(f"LEFT JOIN (SELECT DISTINCT {keys} FROM {at(r['table'])} AS d{live}) AS {h} ON "
                         + " AND ".join(f"{h}.k{n} = {mine(a)}" for n, (a, _) in enumerate(r["on"], 1)))
            out.append("(" + " OR ".join(f"{mine(a)} IS NULL" for a, _ in r["on"]) + f" OR {h}.k1 IS NOT NULL)")
        else:
            out.append(f"{mine(r['column'])} IN (SELECT org.{q(name(r['table'], r['organisation_column']))} FROM {at(r['table'])} AS org)")
    return joins, out


def signs(plan, table: str) -> dict | None:
    """{amounts: [columns], sign: (table, column), on: the join to the document that has it or None, codes}; None when the
    table is no SAP billing or sales document, or has no category to read."""
    s = _g.sign_of(plan, table)
    amounts = _g.signed_amounts(plan, table) if s else []
    if not amounts:
        return None
    on_ = None
    if s[0] != table:
        r = next((r for r in plan.relationships if r.source == table and r.target == s[0]), None)
        if r is None:
            return None
        on_ = list(zip(r.source_cols, r.target_cols))
    return {"amounts": amounts, "sign": s, "on": on_, "codes": _g.codes(plan, table)}


def signed_name(plan, table: str, column: str) -> str:
    taken = {c.lower() for c in plan.schema[table].column_names}
    return _g._free(f"{column}{_g.SIGNED}", taken)


def signed_as(written: str, column: str, signed: str) -> str:
    """The signed column's name where the draft writes the amount as `written`: the same ending. SWALL3: the amount can be
    VBRP~NETWR while its signed column is NETWR_signed."""
    return _g._field(written) + signed[len(_g._field(column)):]


def source_sql(plan, table: str, at, q, name=None, tsql: bool = False, docs=None, indent: str = "") -> dict | None:
    """{sql, rules, signed: {amount: its signed column}} of a fact table as a SELECT; None when nothing is left out or
    signed (or the switch is off)."""
    if not on() or table not in plan.schema:
        return None
    rs, sg = rules(plan, table, docs), signs(plan, table)
    if not rs and not sg:
        return None
    name = name or (lambda _t, c: c)
    joins, where = predicates(rs, "s", at, q, name, tsql, table)
    cols, signed = ["s.*"], {}
    if sg:
        a = "s"
        if sg["on"]:
            a, head, keys = "head", sg["sign"][0], [b for _, b in sg["on"]]
            group = ", ".join("h." + q(name(head, b)) for b in keys)
            joins.append(f"LEFT JOIN (SELECT {group}, MIN(h.{q(name(*sg['sign']))}) AS {q(name(*sg['sign']))} FROM {at(head)} AS h GROUP BY {group}) AS head ON "
                         + " AND ".join(f"head.{q(name(head, b))} = s.{q(name(table, x))}" for x, b in sg["on"]))
        kind = f"{a}.{q(name(*sg['sign']))}"
        for c in sg["amounts"]:
            signed[c] = signed_name(plan, table, c)
            cols.append(f"s.{q(name(table, c))} * {_g.sign_sql(kind, *sg['codes'])} AS {q(signed_as(name(table, c), c, signed[c]))}")
    sql = (f"SELECT {', '.join(cols)}\n{indent}FROM {at(table)} AS s" + "".join(f"\n{indent}{j}" for j in joins)
           + (f"\n{indent}WHERE " + f"\n{indent}  AND ".join(where) if where else ""))
    return {"sql": sql, "rules": rs, "signed": signed}


def from_sql(plan, table: str, d) -> str:
    """A source table of a combined plan (`sap.KNA1`) in a FROM: its rows that count, or the table itself."""
    from .dialects import TSQL
    at = lambda t: d.table("+", t)                                                            # noqa: E731
    got = source_sql(plan, table, at, d.quote, tsql=d is TSQL)
    return f"({got['sql']})" if got else at(table)


def live_columns(plan, table: str) -> list[tuple[str, str]]:
    """[(signed column, its amount's type)] that source_sql adds to a table's columns."""
    if not on() or table not in plan.schema or not (sg := signs(plan, table)):
        return []
    types = {c.name: c.data_type for c in plan.schema[table].columns}
    return [(signed_name(plan, table, c), types[c]) for c in sg["amounts"]]


def side_tables(schema, side: dict) -> dict:
    """What cross_match reads for a shared customer's system, where it has no plan: {table: {dialect: the FROM}} for the
    master, its parent, its order headers and lines. A SAP table is known by its name beside its client column."""
    from types import SimpleNamespace
    from .dialects import DATABRICKS, TSQL
    known = {"T001", *_g._BILLING, *_g._SALES, "KNA1", "LFA1", "MARA"}
    packed = {t.name: x for t in schema if (x := t.name.split(".")[-1].upper()) in known and _g._col(t, "MANDT")}
    plan = SimpleNamespace(schema=schema, keys={}, relationships=[], pack={"tables": packed})
    lines = {x["table"]: [(x["header"], list(zip(x["cols"], x["header_cols"])))] for x in side.get("lines") or []}
    names = [side["table"], *([side["parent"]["table"]] if side.get("parent") else []), *(f["table"] for f in side.get("facts") or []), *lines]
    out = {}
    for t in dict.fromkeys(names):
        got = {}
        for d in (DATABRICKS, TSQL):
            x = source_sql(plan, t, lambda n, d=d: d.table("+", n), d.quote, tsql=d is TSQL, docs=lines.get(t, []))
            if x:
                got[d.name] = f"({x['sql']})"
        if got:
            out[t] = {**got, "signed": live_columns(plan, t), "said": comments(x, t)}
    return out


def notes(plan, tables) -> list[str]:
    """What a total over these tables still does not know, in words."""
    from .amounts import label_columns
    out = _g.sign_notes(plan, tables)
    for t in tables:
        if t not in plan.schema:
            continue
        a = next((c for c in plan.schema[t].column_names if _g._is_amount(plan, t, c)), None)
        if a:
            got = label_columns(plan, t, a, "currency")
            if got["where"] == "none":
                out.append(f"{t}: no currency was found for {a}; a sum adds the amounts as stored")
            else:
                x = got.get("code") or got["columns"][0]
                out.append(f"{t}.{a} is in the currency {x[0]}.{x[1]}: a sum that is not grouped by it adds currencies")
    return list(dict.fromkeys(out))


def kept_joins(plan, root: str, steps: list[dict], aggregate: str | None) -> set[int]:
    """The steps of a drafted total (answers.py) that join with LEFT JOIN, by position: every many-to-one step but the
    one from a line to its own document, so a row whose reference finds nothing stays in the total."""
    if not on() or not aggregate or not all(s["forward"] for s in steps):
        return set()
    inner, out = {root}, set()
    for i, s in enumerate(steps):
        if s["from"] in inner and s["to"] in _g.documents(plan, s["from"]):
            inner.add(s["to"])
        else:
            out.add(i)
    return out


def join_note(plan, root: str, steps: list[dict], aggregate: str | None) -> list[str]:
    """What the joins of a drafted total do with a row that finds nothing. [] with the switch off."""
    if not on() or not aggregate or not steps:
        return []
    kept = kept_joins(plan, root, steps, aggregate)
    out = []
    if kept:
        out.append("a row whose reference finds nothing is kept (LEFT JOIN: " + ", ".join(f"{steps[i]['from']} -> {steps[i]['to']}" for i in sorted(kept))
                   + "), so the total does not shrink; it is grouped under NULL")
    gone = [s for i, s in enumerate(steps) if i not in kept]
    if gone:
        out.append("not in the total: " + "; ".join(
            f"a {s['from']} row whose {s['to']} is missing" if s["forward"] else f"a {s['from']} row that no {s['to']} row points at" for s in gone))
    return out


def rule_lines(plan) -> list[str]:
    """The rules for a total as lines for a data agent's instructions (T-SQL). [] with the switch off."""
    if not on():
        return []
    from .answers import qi
    out, clients, parts = [], {}, []
    for t in plan.schema.tables:
        for r in rules(plan, t):
            if r["kind"] == "deleted":
                out.append(f"- A total or count of {t} rows leaves out those where {_is_set(qi(r['column']), r['type'], True)} (deleted in the source).")
            elif r["kind"] == "client":
                clients.setdefault((r["column"], r["table"], r["organisation_column"]), []).append(t)
            else:
                parts.append(f"{t} -> {r['table']}")
        sg = signs(plan, t)
        if sg:
            kind = f"{sg['sign'][0]}.{sg['sign'][1]}"
            out.append(f"- {t}.{', '.join(sg['amounts'])}: SAP stores a credit posting without a sign; sum the amount times {_g.sign_sql(kind, *sg['codes'])}.")
    for (c, t, o), ts in clients.items():
        out.append(f"- {', '.join(ts)}: only the rows whose {c} is in {t}.{o}; another SAP client is not in this organisation.")
    if parts:
        out.append(f"- A row belongs to its document ({', '.join(parts)}): leave it out when the document is missing or left out.")
    if plan.relationships:
        out.append("- For a total, join the other tables with LEFT JOIN: a row whose reference finds nothing still counts.")
    return out + [f"- {x}." for x in _g.sign_notes(plan, list(plan.schema.tables))]


def said(plan, found: dict[str, dict | None], tables=None) -> dict | None:
    """The answer's `true_totals`: per table what is left out and which columns are signed, and what is not known."""
    if not on():
        return None
    ns = notes(plan, list(tables if tables is not None else found))
    rows = [{"table": t, "left_out": [r["why"] for r in f["rules"]], **({"signed": list(f["signed"].values())} if f["signed"] else {})}
            for t, f in found.items() if f]
    if not rows and not ns:
        return None
    signed = any(r.get("signed") for r in rows)
    return {"tables": rows, **({"notes": ns} if ns else {}),
            "said": ("Left out of the totals: the rows listed per table; a row whose other reference finds nothing is kept. " if rows else
                     "No table here has a deletion mark, a missing document or a sign to read. ")
                    + (f"A column ending in {_g.SIGNED} counts SAP's credit postings as minus; sum that one. " if signed else "")
                    + "Nothing was counted here."}


def comments(found: dict | None, table: str) -> list[str]:
    """The same for one table, as lines for the draft itself."""
    if not found:
        return []
    out = [f"Not counted in {table}: {r['why']}." for r in found["rules"]]
    if found["signed"]:
        out.append(f"SAP stores a credit posting without a sign; {', '.join(found['signed'].values())} has it as minus.")
    return out
