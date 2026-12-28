"""Round VL3: preview answers. Before anything is built in Fabric, what each proposed measure would return on the rows.

create_semantic_model's dry run takes `preview=true`. For every measure the draft proposes (semantic_model.draft's
`summary.measures`) this module writes one or two read-only queries on the source tables, runs them through the
connection the dry run already has, and answers with the number, the SQL that produced it, the relationship path it
used with the plan's rule for each step (R1, SAP pack, ...), and a fan-out check of every join in that SQL.

A preview answer is a count or a sum on the rows as they are at the time of the call. It is not a forecast and not the
model's answer after a refresh: the model may read silver or gold tables that do not exist yet, and the rows change.

Strict mode (the default, and the only mode here):
- only COUNT and SUM leave the endpoint, never a row's value: no MIN, MAX, sample or list of rows;
- at most one grouping dimension, the top TOP_N groups by the answer; a group with fewer than MIN_ROWS rows is never
  shown on its own (its sum would come close to one row's value), it is counted in "the rest";
- a column the privacy rules flag (privacy.personal_columns: P1-P6, catalog tags, a pack's list) is never summed and
  never grouped by, and no column of a table that holds people or addresses is grouped by. What was left out, and by
  which rule, is in the answer;
- with KRUSGRAPH_NO_ROW_VALUES on, group labels (a category name, a currency code) are replaced by "group 1", ...

How a measure is read: its DAX must be one of the forms semantic_model.draft writes (FORMS). Any other measure, a
measure on a table that is not in the plan, or a column that is not found is "not previewed", with the reason; nothing
is guessed. With KRUSGRAPH_TRUE_TOTALS the draft writes weights into the same forms (a deleted row counts 0, SAP's credit
postings are minus); the query then leaves the same rows out and gives the amount the same sign.

The fan-out check (a local equivalent of a query check, from the plan's cardinalities): every join in a preview query
goes from the many side to the one side of a plan relationship, onto the whole key of the target table, so it adds no
row. A join whose target key the rows showed not unique (validate_plan's counts, when the caller passes them) is
flagged and its query is not run. A measure that sums a header amount (amounts.header_amounts: orders.order_amount over
order_lines) gets the trap written out: the same SUM over the joined line rows, and how many rows that join makes of the
header rows.

Budget: at most MAX_MEASURES measures per call and the call's time budget (budget.py); what was not reached says so.
Deterministic: the same plan and measures give the same SQL, in the same order.
"""
from __future__ import annotations

import re

from .dialects import TSQL, Dialect
from .prefixed_names import plain

TOP_N = 5
MIN_ROWS = 3
MAX_MEASURES = 12
MODE = "strict"

SAID = ("Preview answers are counts and sums on the rows as they are now, read with your own sign-in before anything is "
        "built. They are not a forecast, and not what the model will answer after a refresh: the rows change, and the "
        "model may read silver or gold tables that do not exist yet.")
RULES = [
    "Strict mode: only COUNT and SUM are read, never a row's value.",
    f"At most one grouping dimension, top {TOP_N} groups; a group of fewer than {MIN_ROWS} rows is only counted in the rest.",
    "A column flagged as personal data is never summed or grouped by; no column of a table of people or addresses is grouped by.",
    "Every join goes from the many side onto the whole key of the one side (no fan-out); a header amount gets its trap written out.",
]
LABEL_WORDS = ("name", "title", "label", "description", "category", "type", "group", "segment", "region", "country",
               "status", "class", "kind", "namn", "benamning", "beskrivning", "kategori", "typ")
TEXT_TYPES = ("char", "varchar", "nchar", "nvarchar", "string", "text", "ntext")

_T = r"'((?:[^']|'')+)'"
_C = r"\[((?:[^\]]|\]\])+)\]"
FORMS = {
    "unit": re.compile(rf"^IF\(HASONEVALUE\({_T}{_C}\), (.*)\)$", re.S),
    "count": re.compile(rf"^COUNTROWS\({_T}\)$"),
    "sum": re.compile(rf"^SUM\({_T}{_C}\)$"),
    "header_sum": re.compile(rf"^CALCULATE\(SUM\({_T}{_C}\), TREATAS\(VALUES\({_T}{_C}\), {_T}{_C}\)\)$"),
    "quantity_price": re.compile(rf"^SUMX\({_T}, {_T}{_C} \* RELATED\({_T}{_C}\)\)$"),
    "once_per": re.compile(rf"^SUMX\(VALUES\({_T}{_C}\), CALCULATE\(MAX\({_T}{_C}\)\)\)$"),
    "count_where": re.compile(rf"^CALCULATE\(COUNTROWS\({_T}\)((?:, {_T}{_C} = \d+)+)\)$"),
}
# LEFT1: the weights KRUSGRAPH_TRUE_TOTALS writes into those forms (gold_totals.measures): a deleted row 0, SAP's sign
_REF = rf"(?:RELATED\({_T}{_C}\)|{_T}{_C})"
_SET = rf"(?:UPPER\(TRIM\({_REF}\)\) IN \{{[^{{}}]*\}}|{_REF} = (?:TRUE\(\)|1))"
_GONE = re.compile(rf" \* IF\({_SET}, 0, 1\)")
_SIGN = re.compile(rf" \* SWITCH\({_REF}((?:, \"[^\"]*\", (?:-1|0))+), 1\)")
_LIVE_ROWS = re.compile(rf"COUNTROWS\(FILTER\({_T}, (NOT\({_SET}\)(?: && NOT\({_SET}\))*)\)\)")
_ONE_REF = re.compile(_REF)
_CODE = re.compile(r', "([^"]*)", (-1|0)')
_WHERE = re.compile(rf", {_T}{_C} = (\d+)")


def _t(s: str) -> str:
    return s.replace("''", "'")


def _c(s: str) -> str:
    return s.replace("]]", "]")


def parse(expression: str) -> dict | None:
    """The measure's form and the tables and columns it names, or None for a form the preview does not read."""
    e = " ".join(str(expression or "").split())
    unit = None
    e, weights = _weights(e)
    m = FORMS["unit"].match(e)
    if m:
        unit, e = (_t(m.group(1)), _c(m.group(2))), m.group(3)
    if (m := FORMS["count"].match(e)):
        out = {"form": "count", "table": _t(m.group(1))}
    elif (m := FORMS["sum"].match(e)):
        out = {"form": "sum", "table": _t(m.group(1)), "column": _c(m.group(2))}
    elif (m := FORMS["header_sum"].match(e)):
        if _t(m.group(1)) != _t(m.group(5)):
            return None
        out = {"form": "header_sum", "table": _t(m.group(1)), "column": _c(m.group(2)), "line": _t(m.group(3)),
               "line_column": _c(m.group(4)), "header_column": _c(m.group(6))}
    elif (m := FORMS["quantity_price"].match(e)):
        if not _t(m.group(1)) == _t(m.group(2)):
            return None
        out = {"form": "quantity_price", "table": _t(m.group(1)), "column": _c(m.group(3)), "dimension": _t(m.group(4)),
               "price": _c(m.group(5))}
    elif (m := FORMS["once_per"].match(e)):
        if _t(m.group(1)) != _t(m.group(3)):
            return None
        out = {"form": "once_per", "table": _t(m.group(1)), "per": _c(m.group(2)), "column": _c(m.group(4))}
    elif (m := FORMS["count_where"].match(e)):
        table = _t(m.group(1))
        where = [(_t(t), _c(c), int(v)) for t, c, v in _WHERE.findall(m.group(2))]
        if any(t != table for t, _, _ in where):
            return None
        out = {"form": "count_where", "table": table, "where": [(c, v) for _, c, v in where]}
    else:
        return None
    if unit:
        out["unit"] = unit
    return {**out, **weights}


def _refs(text: str) -> list[tuple[str, str]]:
    return [(_t(a or b), _c(x or y)) for a, x, b, y in _ONE_REF.findall(text)]


def _weights(e: str) -> tuple[str, dict]:
    """(the expression as it reads without the weights, {live: the deletion marks whose rows are out, sign: (table,
    column, {code: -1 | 0})}). ({} without weights: the expression as it is.)"""
    live: list[tuple[str, str]] = []
    if (m := _LIVE_ROWS.search(e)):
        live += _refs(m.group(2))
        e = f"{e[:m.start()]}COUNTROWS('{m.group(1)}'){e[m.end():]}"
    out: dict = {}
    if (m := _SIGN.search(e)):
        out["sign"] = (*_refs(m.group(0))[0], {k: int(v) for k, v in _CODE.findall(m.group(5))})
        e = e[:m.start()] + e[m.end():]
    while (m := _GONE.search(e)):
        live += _refs(m.group(0))
        e = e[:m.start()] + e[m.end():]
    if live:
        out["live"] = list(dict.fromkeys(live))
    if out:                                                      # SUMX('T', 'T'[c]) is SUM('T'[c]) again
        e = re.sub(rf"SUMX\({_T}, ({_T}{_C})\)", lambda m: f"SUM({m.group(2)})" if m.group(1) == m.group(3) else m.group(0), e)
    return e, out


# ------------------------------------------------------------------ the plan ------------------------------------------

def _col(plan, table: str, column: str) -> str | None:
    """The plan's spelling of a column, or None."""
    t = plan.schema.tables.get(table)
    if t is None:
        return None
    # LEFT1: a model writes NETWR for VBRK~NETWR (prefixed_names.safe_plan)
    return next((c for c in t.column_names if c.lower() == column.lower()), None) \
        or next((c for c in t.column_names if plain(table, c).lower() == column.lower()), None)


def _type(plan, table: str, column: str) -> str:
    t = plan.schema.tables.get(table)
    c = next((x for x in t.columns if x.name == column), None) if t is not None else None
    return (c.data_type if c is not None else "").lower()


def _key_cols(plan, table: str) -> list[str]:
    return list(plan.keys.get(table, ([], ""))[0])


def _many_to_one(plan, source: str, target: str, column: str | None = None):
    """The plan relationship source -> target (the column, or its combined `<cols>_key` name, when given)."""
    for r in plan.relationships:
        if r.source != source or r.target != target or r.source == r.target:
            continue
        names = [plain(source, c).lower() for c in r.source_cols]
        if column is None or [column.lower()] in (names, [c.lower() for c in r.source_cols]) \
                or column.lower() == "_".join(names) + "_key":
            return r
    return None


def _not_unique(validation: dict | None) -> dict[str, dict]:
    out = {}
    for k in (validation or {}).get("keys", []) or []:
        if k.get("table") and not str(k.get("verdict", "")).startswith("unique"):
            out[k["table"]] = k
    return out


def _step(r, from_alias: str, to_alias: str) -> dict:
    return {"from": r.source, "to": r.target, "on": [f"{r.source}.{x} = {r.target}.{y}" for x, y in zip(r.source_cols, r.target_cols)],
            "rule": r.rule, "direction": "many-to-one", "_rel": r, "_from": from_alias, "_to": to_alias}


class _Query:
    """FROM base AS b plus LEFT JOINs many-to-one; one alias per (from alias, relationship)."""

    def __init__(self, plan, d: Dialect, base_sql: str, base_table: str):
        self.plan, self.d, self.base_sql, self.base = plan, d, base_sql, base_table
        self.steps: list[dict] = []

    def ref(self, table: str) -> str:
        return self.d.table(self.plan.schema.schema, table)

    def join(self, r, from_alias: str) -> str:
        for s in self.steps:
            if s["_rel"] is r and s["_from"] == from_alias:
                return s["_to"]
        alias = f"j{len(self.steps) + 1}"
        self.steps.append(_step(r, from_alias, alias))
        return alias

    def from_sql(self, upto: int | None = None) -> str:
        q = self.d.quote
        out = [f"FROM {self.base_sql} AS b"]
        for s in self.steps[:upto]:
            r = s["_rel"]
            on = " AND ".join(f"{s['_to']}.{q(tc)} = {s['_from']}.{q(sc)}" for sc, tc in zip(r.source_cols, r.target_cols))
            out.append(f"LEFT JOIN {self.ref(r.target)} AS {s['_to']} ON {on}")
        return "\n".join(out)


# ------------------------------------------------------------------ fan-out -------------------------------------------

def fan_out(plan, steps: list[dict], validation: dict | None = None) -> dict:
    """Each join of a query judged from the plan's cardinalities: many-to-one onto the whole key of the target adds no
    row; a target key the rows showed not unique (validation) fans out."""
    dup = _not_unique(validation)
    joins, fans = [], False
    for s in steps:
        r = s["_rel"]
        key = {c.lower() for c in _key_cols(plan, r.target)}
        onto_key = bool(key) and key <= {c.lower() for c in r.target_cols}
        if r.target in dup:
            k = dup[r.target]
            verdict = (f"fans out: the key of {r.target} is not unique on the rows ({k.get('rows')} rows, {k.get('distinct')} "
                       "distinct, counted by validate_plan), so a row can meet more than one")
            fans = True
        elif onto_key:
            rule = plan.keys.get(r.target, ([], ""))[1]
            verdict = f"no fan-out: many-to-one onto the key of {r.target} ({'+'.join(_key_cols(plan, r.target))}, rule {rule}), at most one {r.target} row per row"
        else:
            verdict = f"fans out: the join is not onto the whole key of {r.target}, so a row can meet more than one"
            fans = True
        joins.append({"join": f"{r.source} -> {r.target}", "rule": r.rule, "verdict": verdict})
    return {"verdict": "fans out" if fans else "no fan-out", "joins": joins,
            "basis": "the plan's keys and relationships" + (" and validate_plan's key counts" if validation else
                                                             "; validate_plan counts whether each key is unique on the rows")}


# ------------------------------------------------------------------ strict mode ---------------------------------------

def _personal(plan) -> dict[tuple[str, str], dict]:
    from . import privacy
    return {(t.lower(), c.lower()): f for (t, c), f in privacy.personal_columns(plan.schema).items()}


def _people_table(table: str) -> bool:
    from . import privacy
    return privacy.holds_people(table) or privacy.holds_addresses(table)


def _label_column(plan, table: str, personal: dict, excluded: list[dict]) -> str | None:
    """A column to group by on `table`: text, not a key or a reference, named like a label or a category, and allowed by
    strict mode. What strict mode keeps out is added to `excluded`."""
    t = plan.schema.tables.get(table)
    if t is None:
        return None
    key = {c.lower() for c in _key_cols(plan, table)}
    refs = {c.lower() for r in plan.relationships if r.source == table for c in r.source_cols}
    for c in t.columns:
        if c.name not in t.column_names or c.name.lower() in key | refs or not any(x in c.data_type.lower() for x in TEXT_TYPES):
            continue
        words = re.findall(r"[a-z]+", re.sub(r"([a-z])([A-Z])", r"\1_\2", c.name).lower())
        if not words or words[-1] not in LABEL_WORDS:
            continue
        f = personal.get((table.lower(), c.name.lower()))
        if f:
            excluded.append({"column": f"{table}.{c.name}", "rule": f.get("rule"), "why": f.get("why")})
            continue
        if _people_table(table):
            excluded.append({"column": f"{table}.{c.name}", "rule": "strict",
                             "why": f"{table} holds people or addresses: strict mode groups by none of its columns"})
            continue
        return c.name
    return None


def _dimension(plan, base: str, personal: dict, excluded: list[dict]) -> tuple[list, str, str] | None:
    """(relationships from base, table, label column) of the grouping dimension: the coarsest one within two many-to-one
    steps (fewer groups, each with more rows), then the plan's order."""
    one = [r for r in plan.relationships if r.source == base and r.target != base]
    two = [[r, r2] for r in one for r2 in plan.relationships if r2.source == r.target and r2.target not in (base, r.target)]
    seen: set[str] = set()
    for path in two + [[r] for r in one]:
        end = path[-1].target
        if end in seen:
            continue
        seen.add(end)
        col = _label_column(plan, end, personal, excluded)
        if col:
            return path, end, col
    return None


# ------------------------------------------------------------------ one measure ---------------------------------------

def _num(v):
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return int(f) if f == int(f) and abs(f) < 1e15 else round(f, 2)


def _clean(steps: list[dict]) -> list[dict]:
    return [{k: v for k, v in s.items() if not k.startswith("_")} for s in steps]


def build(plan, measure: dict, d: Dialect = TSQL, derived: dict[str, dict] | None = None, validation: dict | None = None,
          personal: dict | None = None, top_n: int = TOP_N) -> dict:
    """The queries of one measure, without running them: {"sql": {"total", "by_group", "trap"?}, "path", "fan_out",
    "excluded", ...} or {"not_previewed": why}."""
    personal = _personal(plan) if personal is None else personal
    derived = derived or {}
    f = parse(measure.get("expression", ""))
    if f is None:
        return {"not_previewed": "its DAX is not one of the forms the preview reads (a count, a sum, a header-level sum, "
                                 "quantity × price, a value once per key, a filtered count); it is not guessed"}
    q = d.quote
    table = f["table"]
    excluded: list[dict] = []
    path_rule = None
    if table in derived:                                          # SR3's flow view: computed from its definition
        base_sql, path_rule = f"({derived[table]['select']})", derived[table]
    elif table in plan.schema.tables:
        base_sql = d.table(plan.schema.schema, table)
    else:
        return {"not_previewed": f"{table} is not a table of the plan (the build creates it); nothing to count yet"}

    def col(t: str, c: str) -> str | None:
        if t in derived:
            return c if any(x["name"].lower() == c.lower() for x in derived[t]["columns"]) else None
        return _col(plan, t, c)

    def flagged(t: str, c: str) -> dict | None:
        return personal.get((t.lower(), c.lower()))
    query = _Query(plan, d, base_sql, table)
    where, trap = [], None
    form = f["form"]
    # LEFT1: the measure's weights, as a WHERE (a deleted row) and a factor (SAP's sign)
    weight, said = "", []
    if f.get("live") or f.get("sign"):
        from . import draft_totals, gold_totals

        def at(t: str, c: str) -> str | None:
            cc = col(t, c)
            if cc is None or t == table:
                return cc and f"b.{q(cc)}"
            r = _many_to_one(plan, table, t)
            return r and f"{query.join(r, 'b')}.{q(cc)}"
        for t, c in f.get("live") or []:
            x = at(t, c)
            if x is None:
                return {"not_previewed": f"{t}.{c}, which marks a deleted row, is not reached from {table} by a plan relationship"}
            where.append(f"({x} IS NULL OR NOT ({draft_totals._is_set(x, gold_totals._type(plan, t, col(t, c)), d is TSQL)}))")
            said.append(f"rows with {t}.{col(t, c)} set are left out, as in the measure")
        if f.get("sign"):
            t, c, by_code = f["sign"]
            x = at(t, c)
            if x is None:
                return {"not_previewed": f"{t}.{c}, which signs the amount, is not reached from {table} by a plan relationship"}
            codes = [tuple(k for k, v in by_code.items() if v == n) for n in (-1, 0)]
            weight = f" * {gold_totals.sign_sql(x, *codes)}"
            said.append(f"the amount counts by {t}.{col(t, c)}, as in the measure: {', '.join(codes[0])} minus"
                        + (f", {', '.join(codes[1])} nothing" if codes[1] else ""))
    live = list(where)
    if form == "count":
        value = f"{d.count}(*)"
    elif form == "count_where":
        conds = []
        for c, v in f["where"]:
            cc = col(table, c)
            if cc is None:
                return {"not_previewed": f"{table}.{c} is not found"}
            conds.append(f"b.{q(cc)} = {int(v)}")
        where.append(" AND ".join(conds))
        value = f"{d.count}(*)"
    elif form in ("sum", "header_sum", "once_per", "quantity_price"):
        c = col(table, f["column"])
        if c is None:
            return {"not_previewed": f"{table}.{f['column']} is not found in the plan"}
        if (p := flagged(table, c)):
            return {"not_previewed": f"strict mode: {table}.{c} is flagged as personal data ({p.get('rule')}: {p.get('why')}); it is not summed"}
        if form == "sum":
            value = f"SUM(b.{q(c)}{weight})"
        elif form == "once_per":
            per = col(table, f["per"])
            if per is None:
                return {"not_previewed": f"{table}.{f['per']} is not found in the plan"}
            query.base_sql = (f"(SELECT {q(per)} AS per_key, MAX({q(c)}) AS once FROM {base_sql} GROUP BY {q(per)})")
            value = "SUM(b.once)"
        elif form == "header_sum":
            r = _many_to_one(plan, f["line"], table, f["line_column"])
            if r is None:
                return {"not_previewed": f"no relationship {f['line']} -> {table} in the plan matches the measure's TREATAS"}
            on = " AND ".join(f"l.{q(sc)} = b.{q(tc)}" for sc, tc in zip(r.source_cols, r.target_cols))
            where.append(f"EXISTS (SELECT 1 FROM {d.table(plan.schema.schema, r.source)} AS l WHERE {on})")
            value = f"SUM(b.{q(c)}{weight})"
            path_rule = {"line": r}
        else:                                                     # quantity × price over a many-to-one step
            price = col(f["dimension"], f["price"])
            r = _many_to_one(plan, table, f["dimension"])
            if price is None or r is None:
                return {"not_previewed": f"{f['dimension']}.{f['price']} is not reached from {table} by a plan relationship"}
            a = query.join(r, "b")
            value = f"SUM(b.{q(c)} * {a}.{q(price)}{weight})"
    else:                                                          # pragma: no cover - parse() returns only the forms above
        return {"not_previewed": "unknown form"}

    # the trap: a header amount summed over the joined line rows
    header = None
    if form in ("sum", "header_sum") and table not in derived:
        from .amounts import header_amounts
        header = next((h for h in header_amounts(plan) if h["header"] == table and col(table, f["column"]) in
                       h["amount_columns"] and (form == "sum" or h["line"] == f["line"])), None)
    if header:
        c = col(table, f["column"])
        on = " AND ".join(f"l.{q(sc)} = b.{q(tc)}" for sc, tc in zip(header["line_columns"], header["header_columns"]))
        trap = {"line": header["line"], "rule": header["rule"],
                "sql": (f"SELECT {d.count}(*) AS joined_rows, SUM(b.{q(c)}{weight}) AS joined_sum\n{query.from_sql(len(query.steps))}\n"
                        f"JOIN {d.table(plan.schema.schema, header['line'])} AS l ON {on}" + (f"\nWHERE {' AND '.join(live)}" if live else "")),
                "header_sql": f"SELECT {d.count}(*) AS header_rows\n{query.from_sql(len(query.steps))}"
                              + (f"\nWHERE {' AND '.join(where)}" if where else "")}

    needed = len(query.steps)                                     # the joins the value needs; the rest only group
    # the grouping: the measure's own unit (a currency), else one dimension within two many-to-one steps
    group, by = None, None
    if form == "once_per" or table in derived:
        group = None
    elif f.get("unit"):
        ut, uc = f["unit"]
        ucol = col(ut, uc)
        if ucol is None:
            return {"not_previewed": f"its unit column {ut}.{uc} is not found"}
        if ut == table:
            group = f"b.{q(ucol)}"
        else:
            r = _many_to_one(plan, table, ut)
            if r is None:
                return {"not_previewed": f"its unit column {ut}.{uc} is not reached from {table} by a plan relationship"}
            group = f"{query.join(r, 'b')}.{q(ucol)}"
        by = {"column": f"{ut}.{ucol}", "why": "the measure answers only for one unit (HASONEVALUE), so it is counted per unit"}
    else:
        found = _dimension(plan, table, personal, excluded)
        if found:
            path, end, label = found
            alias = "b"
            for r in path:
                alias = query.join(r, alias)
            group = f"{alias}.{q(label)}"
            by = {"column": f"{end}.{label}", "why": "the coarsest label within two many-to-one steps that strict mode allows"}

    fo = fan_out(plan, query.steps, validation)
    w = f"\nWHERE {' AND '.join(where)}" if where else ""
    sql = {}
    if not f.get("unit"):
        sql["total"] = f"SELECT {d.count}(*) AS row_count, {value} AS answer\n{query.from_sql(needed)}{w}"
    if group:
        sql["by_group"] = d.select(f"{group} AS group_label, {d.count}(*) AS row_count, {value} AS answer",
                                   f"\n{query.from_sql()}{w}\nGROUP BY {group}\nHAVING {d.count}(*) >= {MIN_ROWS}\n"
                                   f"ORDER BY answer DESC, group_label ASC", n=top_n)
    if f.get("unit") and not group:
        return {"not_previewed": "its unit could not be grouped by"}
    path = _clean(query.steps)
    if isinstance(path_rule, dict) and path_rule.get("line"):
        r = path_rule["line"]
        path = [{**_clean([_step(r, "l", "b")])[0], "used_as": f"a filter: {table} rows that have {r.source} rows (TREATAS)"}] + path
    elif isinstance(path_rule, dict) and path_rule.get("rule"):
        path = [{"view": table, "tables": list(path_rule.get("tables", [])), "rule": path_rule["rule"],
                 "used_as": f"the gold view {table} is not built yet: its definition is counted over the source tables"}] + path
    out = {"form": form, "sql": sql, "path": path, "fan_out": fo, "excluded": excluded}
    if said:
        out["counts"] = said
    if by:
        out["grouped_by"] = by
    if trap:
        out["trap"] = trap
    return out


def _run(execute, sql: str) -> list[dict]:
    return list(execute(sql) or [])


def _answer(plan, m: dict, built: dict, execute, no_labels: bool) -> tuple[dict, int]:
    """Runs the built queries; (the answer, the number of queries run)."""
    from . import budget as _budget
    n = 0
    out = {"measure": m.get("name"), "table": m.get("table"), "expression": m.get("expression"), "form": built["form"]}
    if built.get("counts"):
        out["counts"] = built["counts"]
    if built.get("grouped_by"):
        out["grouped_by"] = built["grouped_by"]
    if built["fan_out"]["verdict"] == "fans out":
        out |= {"answer": None, "said": "not run: a join of it fans out (see fan_out)", "sql": built["sql"], "path": built["path"],
                "fan_out": built["fan_out"]}
        return out, n
    answer: dict = {}
    try:
        if "total" in built["sql"]:
            _budget.check("a preview query")
            row = (_run(execute, built["sql"]["total"]) or [{}])[0]
            n += 1
            answer["rows"], answer["value"] = _num(row.get("row_count")), _num(row.get("answer"))
            if answer["rows"] is not None and 0 < answer["rows"] < MIN_ROWS and built["form"] not in ("count", "count_where"):
                answer["value"] = None
                answer["said"] = f"fewer than {MIN_ROWS} rows: strict mode does not show the value"
        if "by_group" in built["sql"]:
            _budget.check("a preview query")
            rows = _run(execute, built["sql"]["by_group"])
            n += 1
            top = []
            for i, r in enumerate(rows, 1):
                label = r.get("group_label")
                top.append({"group": f"group {i}" if no_labels else ("(empty)" if label is None else str(label)),
                            "rows": _num(r.get("row_count")), "value": _num(r.get("answer"))})
            answer["top"] = top
            if not top:
                answer["said"] = f"no group of {MIN_ROWS} rows or more"
            if no_labels:
                answer["labels"] = "left out: no-row-values mode"
            if answer.get("value") is not None and answer.get("rows") is not None:
                shown_v = sum(x["value"] or 0 for x in top)
                shown_n = sum(x["rows"] or 0 for x in top)
                answer["rest"] = {"rows": answer["rows"] - shown_n, "value": _num(answer["value"] - shown_v),
                                  "said": f"the other groups, and groups of fewer than {MIN_ROWS} rows"}
        if built.get("trap"):
            t = built["trap"]
            _budget.check("a preview query")
            j = (_run(execute, t["sql"]) or [{}])[0]
            h = (_run(execute, t["header_sql"]) or [{}])[0]
            n += 2
            hr, jr = _num(h.get("header_rows")), _num(j.get("joined_rows"))
            trap = {"line": t["line"], "rule": t["rule"], "sql": t["sql"], "header_rows": hr, "joined_rows": jr,
                    "joined_sum": _num(j.get("joined_sum")) if not built.get("grouped_by", {}).get("why", "").startswith("the measure answers only") else None}
            if hr and jr:
                trap["factor"] = round(jr / hr, 2)
            trap["said"] = (f"Summed over the joined {t['line']} rows, each {m.get('table')} row counts once per line"
                            + (f": {jr} rows instead of {hr} (factor {trap['factor']})" if trap.get("factor") else "")
                            + ". The measure sums it once per row; a flat table or view of the joined rows would not.")
            if trap.get("joined_sum") is None:
                trap.pop("joined_sum")
                trap["said"] += " The joined sum is not shown: the amount has several units."
            built = {**built, "fan_out": {**built["fan_out"], "flagged": "trap", "trap": trap}}
    except Exception as e:                                                 # noqa: BLE001 - said, never guessed
        from . import budget as _b
        reason = _b.NOT_CHECKED if (isinstance(e, _b.TimeUp) or _b.expired()) else f"not counted ({type(e).__name__})"
        answer["said"] = reason
    out |= {"answer": answer, "sql": built["sql"], "path": built["path"], "fan_out": built["fan_out"]}
    return out, n


# ------------------------------------------------------------------ the call ------------------------------------------

def sap_flow_measures(plan, d: Dialect = TSQL) -> tuple[list[dict], dict[str, dict]]:
    """SR3's counting measures on the flow view, and the view's definition over the source tables, when the flow
    applies to the plan; else ([], {})."""
    from . import sap_flow
    v = sap_flow.view(plan, lambda t: d.table(plan.schema.schema, t), d.quote)
    if not v:
        return [], {}
    return sap_flow.measures(v["name"], [f["column"] for f in v["flags"]]), \
        {v["name"]: {"select": v["select"], "columns": v["columns"], "rule": f"{v['rule']}, {sap_flow.RULE_VERSION}",
                     "tables": v["tables"]}}


def preview(plan, measures: list[dict], execute, validation: dict | None = None, top_n: int = TOP_N,
            max_measures: int = MAX_MEASURES, with_sap_flow: bool = True) -> dict:
    """Preview answers for `measures` (semantic_model.draft's summary.measures: table, name, expression) on the rows
    `execute` reads. Read-only; strict mode."""
    from . import budget as _budget, dialects, switches
    d = dialects.of(execute)
    measures = list(measures)
    derived: dict[str, dict] = {}
    if with_sap_flow:
        flow, derived = sap_flow_measures(plan, d)
        have = {m.get("name") for m in measures}
        measures = [m for m in flow if m["name"] not in have] + measures     # SR3's counts first: the flow's questions
    personal = _personal(plan)
    no_labels = switches.no_row_values()
    answers, not_previewed, queries = [], [], 0
    excluded: dict[str, dict] = {}
    for i, m in enumerate(measures):
        if i >= max_measures:
            not_previewed.append({"measure": m.get("name"), "why": f"the limit of {max_measures} measures per call; pass tables= to preview others"})
            continue
        if _budget.expired():
            not_previewed.append({"measure": m.get("name"), "why": _budget.NOT_CHECKED})
            continue
        built = build(plan, m, d, derived, validation, personal, top_n)
        if "not_previewed" in built:
            not_previewed.append({"measure": m.get("name"), "why": built["not_previewed"]})
            continue
        a, n = _answer(plan, m, built, execute, no_labels)
        queries += n
        for x in built["excluded"]:
            excluded.setdefault(x["column"], x)
        answers.append(a)
    out = {"mode": MODE, "said": SAID, "rules": RULES, "answers": answers, "queries": queries}
    if not_previewed:
        out["not_previewed"] = not_previewed
    if excluded:
        out["excluded_columns"] = [excluded[k] for k in sorted(excluded)]
    if no_labels:
        out["no_row_values"] = "group labels are left out (KRUSGRAPH_NO_ROW_VALUES)"
    return out
