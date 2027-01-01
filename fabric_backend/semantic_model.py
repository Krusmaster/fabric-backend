"""A Power BI semantic model in TMDL from a plan: one Direct Lake table per source table, relationships with
cardinality and filter direction, nothing created.

Format followed — the files read on 25 October 2026 (commit in brackets):
- microsoft/fabric-samples [18b94bc] docs-samples/data-science/enrich-powerbi-report-with-machine-learning/
  "Bank Customer Churn Analysis.SemanticModel"/definition/{database,model,expressions,tables/churn}.tmdl and
  definition.pbism: a Direct Lake model as Fabric writes it — `compatibilityLevel: 1604`, a shared expression with
  `annotation PBI_IncludeFutureArtifacts = False`, tables with `sourceLineageTag: [schema].[table]`, columns with
  `dataType`, `sourceLineageTag`, `summarizeBy`, `sourceColumn`, and `partition <table> = entity` / `mode: directLake`
  / `source` / `entityName`, `expressionSource`.
- MicrosoftDocs/fabric-docs [6b1f955] docs/fundamentals/direct-lake-develop.md ("The mode property of Direct Lake
  partitions is set to directLake", "Direct Lake on SQL — the expression points to the SQL analytics endpoint"),
  docs/fundamentals/understand-best-practices-fabric-cicd.md (expressions.tmdl for Direct Lake on SQL calls
  `Sql.Database(<SQL analytics endpoint connect string>, "<lakehouse name>")`),
  docs/fundamentals/direct-lake-power-bi-desktop.md (`schemaName` only for sources with schemas).
- microsoft/Analysis-Services [d3ccb50] pbidevmode/fabricps-pbip/SamplePBIP/Sales.SemanticModel/definition/
  relationships.tmdl and tables/Customer.tmdl: `relationship <name>` with `fromColumn: Table.Column`,
  `toColumn`, `isActive: false`; `isKey` on key columns; names with spaces quoted as 'Order Date'.
- microsoft/fabric-cicd [a9be0e9] sample/workspace/ABC.SemanticModel: `crossFilteringBehavior`, `fromCardinality`,
  `ref table` lines in model.tmdl, definition.pbism.
- microsoft/fabric-rest-api-specs [a96c37a] semanticModel/examples/GetSemanticModelDefinitionDefault.json and
  swagger.json: part paths `definition/database.tmdl`, `definition/model.tmdl`, `definition/tables/*.tmdl`,
  `definition.pbism`; the definition `format` defaults to TMDL.
The syntax here is what those files use and nothing beyond it (the TMDL language reference on learn.microsoft.com,
analysis-services/tmdl/*, was not read for it). Open points are written to
README.generated.md rather than guessed.

Every document written here starts with an object. On 30 October 2026 Power BI Desktop (2.151) opened the shop project
from /check but refused the SAP one: its relationships.tmdl held one comment line and nothing else, and the TMDL parser
stopped with "InvalidLineType, unexpected line type: Other!, Document: ./relationships, line 1". A document that would
hold only comments is therefore not written (relationships.tmdl is left out when nothing is expressible), and the
explanation goes to README.generated.md. `has_object` is the rule; the draft applies it to every part before returning.

Why Direct Lake on SQL and not Import: the plan comes from the source's SQL analytics endpoint, and Direct Lake
reads the same Delta tables without a refresh or a copy; the endpoint supplies schema and security. Import would
need a refresh schedule and a copy of the data for no gain here. Direct Lake on OneLake (recommended by the docs
for new models) needs the OneLake storage URL of the item rather than the endpoint; that variant is noted in the
README and is a one-line change in expressions.tmdl.
"""
from __future__ import annotations

import re
import uuid

from . import multi_schema as _multi
from . import rule_ids as _rule_ids
from . import sap_terms as _sap_terms
from .infer import Plan, Relationship, _words
from .refused_names import one_line, usable

COMPATIBILITY_LEVEL = 1604          # Direct Lake needs 1604 or higher (direct-lake-develop.md)
EXPRESSION = "DatabaseQuery"        # the shared expression every partition points at

# SQL analytics endpoint types -> TMDL dataType (Tabular: string, int64, double, dateTime, decimal, boolean, binary)
_TYPES = [
    (re.compile(r"^(bigint|int|integer|smallint|tinyint)"), "int64"),
    (re.compile(r"^(bit|boolean)"), "boolean"),
    (re.compile(r"^(float|real|double)"), "double"),
    (re.compile(r"^(decimal|numeric|money|smallmoney|number)"), "decimal"),
    (re.compile(r"^(date|datetime|datetime2|smalldatetime|timestamp|time)"), "dateTime"),
    (re.compile(r"^(binary|varbinary|image)"), "binary"),
]

_PLAIN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*\Z")
_OBJECT = re.compile(r"^(database|model|table|expression|relationship|role|perspective|culture|function|namespace|entity)\b")


# n151: the format of a count and of a sum of whole numbers. On 7 November 2026 Power BI showed such a measure of a live
# model as "59,00"; "#,0" is a whole number with a thousands separator, in the culture of the report.
WHOLE = "#,0"
DECIMAL = "#,##0.00"


def number_format(data_type: str) -> str:
    """The formatString of a SUM measure: whole numbers for an int64 column, two decimals otherwise."""
    return WHOLE if data_type == "int64" else DECIMAL


# The last word of a column that identifies, codes or labels something rather than measuring it: never summed.
_NOT_ADDITIVE = {"id", "key", "code", "no", "nr", "num", "number", "status", "type", "year", "month"}


def _looks_like_id(column: str) -> bool:
    """An identifier, a code or a label number is never summed, whether or not the plan links it: ship_to_id, line_no,
    sku_code, id, CustomerId, PersonID, SalesPersonID, RevisionNumber, Status, TaxType, ExpYear. Judged by the last word
    (snake_case or CamelCase), so `PAID` or `unit_price` stay measures."""
    c = column.lower()
    if c in ("id", "key", "code") or c.endswith(("_id", "_key", "_code", "_no", "_nr", "number", "code")):    # E2E2: versionnumber, statecode
        return True
    words = _words(column)
    if len(words) > 1 and words[0] in ("is", "has"):                   # E2E2: a yes or no stored as a number (IsDelete)
        return True
    return bool(words) and words[-1] in _NOT_ADDITIVE


def summarize_by(column: str, sql_type: str, is_ref: bool) -> str:
    """summarizeBy for a column: `sum` for a number that is neither a key, a reference nor an id-like column, else
    `none`. The suggested sum measures use the same rule, so a column is summed in a measure exactly when it is summed
    by default."""
    return "sum" if data_type(sql_type) in ("int64", "double", "decimal") and not is_ref and not _looks_like_id(column) else "none"


# The calendar a model gets when a fact table has date columns: a calculated table that references no Direct Lake table,
# which Direct Lake on SQL allows ("calculated tables that don't reference Direct Lake columns or tables are supported in
# all scenarios", MicrosoftDocs/fabric-docs a2de7f9 docs/fundamentals/direct-lake-overview.md, ms.date 09/02/2026), marked
# as the date table with `dataCategory: Time` and `isKey` on its Date column, as Calendar.tmdl in microsoft/Analysis-Services
# d3ccb50 pbidevmode/fabricps-pbip/SamplePBIP does. The draft reads no rows, so without `date_range` the range is a
# placeholder written in the README. n151: create_semantic_model reads the first and last value of the related date
# columns (MIN and MAX, read-only) and passes them as `date_range`; the calendar then spans the whole years from the first
# to the last date. It also has "Year Month" ("2026-10", text that sorts in time order), so a chart by month does not add
# up the same month of different years.
CALENDAR_FIRST_YEAR, CALENDAR_LAST_YEAR = 2020, 2030
_DATE_TABLE_NAMES = {"date", "dates", "calendar", "kalender", "datum", "dimdate", "datedim", "calendardim", "time", "tid"}


def _norm_name(name: str) -> str:
    return "".join(_words(name))


def _sql_base(sql_type: str) -> str:
    return (sql_type or "").lower().split("(")[0].strip()


def suggested_measures(plan: Plan, chosen, role_of: dict[str, str], ref_cols: set[tuple[str, str]],
                       whole: set[tuple[str, str]] = frozenset()) -> list[dict]:
    """Measures worth having from the start, each with the reason: the row count of every fact table, and a sum of each
    of its columns that summarizeBy sums (never an id, code, year or reference). Dimensions get none: their numbers
    (a list price, a weight) are attributes of one row, and adding them up is a decision for whoever builds the report."""
    out: list[dict] = []
    taken = {c.name.lower() for t in chosen for c in t.columns} | {t.name.lower() for t in chosen}

    def unique(name: str, table: str) -> str:
        n = name if name.lower() not in taken else f"{name} ({table})"
        taken.add(n.lower())
        return n
    for t in chosen:
        if role_of.get(t.name) != "fact":
            continue
        key = plan.keys.get(t.name, ([], ""))[0]
        out.append({"table": t.name, "column": None, "name": unique(f"Rows in {t.name}", t.name), "expression": f"COUNTROWS({_dax_table(t.name)})",
                    "format": WHOLE, "why": f"{t.name} is a fact table (role from the plan's graph): its row count is the first number a report asks for"})
        for c in t.columns:
            if c.name not in t.column_names:
                continue
            is_ref = (t.name, c.name.lower()) in ref_cols or c.name in key
            if summarize_by(c.name, c.data_type, is_ref) != "sum":
                continue
            dt = data_type(c.data_type)
            out.append({"table": t.name, "column": c.name, "name": unique(f"Total {c.name}", t.name),
                        "expression": f"SUM({_dax_table(t.name)}[{_dax_column(c.name)}])",
                        "format": WHOLE if (t.name, c.name) in whole else number_format(dt),
                        "why": f"{t.name}.{c.name} is a number in a fact table and neither a key, a reference nor an id, code or year, "
                               "so its default summarization is sum (summarizeBy: sum); the measure makes that sum explicit"})
    return out


def header_amount_columns(plan: Plan, names: set[str]) -> dict[tuple[str, str], list[str]]:
    """(header, column) -> the line tables in the model that have several rows per header row (amounts.py)."""
    from . import amounts
    out: dict[tuple[str, str], list[str]] = {}
    for f in amounts.header_amounts(plan):
        if f["header"] in names and f["line"] in names:
            for c in f["amount_columns"]:
                out.setdefault((f["header"], c), [])
                if f["line"] not in out[(f["header"], c)]:
                    out[(f["header"], c)].append(f["line"])
    return out


def _dax_table(name: str) -> str:
    return "'" + name.replace("'", "''") + "'"


def _dax_column(name: str) -> str:
    return name.replace("]", "]]")


def date_columns(plan: Plan, chosen, role_of: dict[str, str]) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """(fact, column) pairs with a date type: those of SQL type `date` relate to the calendar; datetime and timestamp
    columns carry a time of day, and Direct Lake on SQL does not relate on the date part of a datetime
    (direct-lake-overview.md), so they are listed instead."""
    dates, timed = [], []
    for t in chosen:
        if role_of.get(t.name) != "fact":
            continue
        for c in t.columns:
            if c.name not in t.column_names or data_type(c.data_type) != "dateTime":
                continue
            (dates if _sql_base(c.data_type) == "date" else timed).append((t.name, c.name))
    return dates, timed


def quantity_columns(plan: Plan, tables: list[str] | None = None) -> list[tuple[str, str]]:
    """(fact table, column) of the quantity columns of a decimal type the draft would sum: create_semantic_model counts
    whether their rows hold whole numbers only (n151; the shop's order_items.quantity is DOUBLE and holds 1, 2, 3)."""
    from . import amounts, graphs
    role_of = {t: r["role"] for t, r in graphs.analyze(plan, None)["roles"].items()}
    wanted = {t.lower() for t in tables} if tables else None
    out = []
    for t in plan.schema:
        if role_of.get(t.name) != "fact" or (wanted and t.name.lower() not in wanted):
            continue
        for c in t.columns:
            if c.name in t.column_names and data_type(c.data_type) in ("double", "decimal") and amounts.is_quantity(c.name, c.data_type):
                out.append((t.name, c.name))
    return out


def related_date_columns(plan: Plan, tables: list[str] | None = None) -> list[tuple[str, str]]:
    """(fact table, column) of the `date` columns the calendar relates to: create_semantic_model reads their first and
    last value for the calendar's range (n151)."""
    from . import graphs
    role_of = {t: r["role"] for t, r in graphs.analyze(plan, None)["roles"].items()}
    wanted = {t.lower() for t in tables} if tables else None
    chosen = [t for t in plan.schema if not wanted or t.name.lower() in wanted]
    return date_columns(plan, chosen, role_of)[0]


def range_sql(schema: str, table: str, column: str) -> str:
    """The first and last value of a date column (the caller keeps the first ten characters, YYYY-MM-DD). Read-only."""
    from .dialects import TSQL
    q = TSQL.quote(column)
    return f"SELECT MIN({q}) AS first_date, MAX({q}) AS last_date FROM {TSQL.table(schema, table)}"


def whole_sql(schema: str, table: str, column: str) -> str:
    """How many rows of a decimal column hold a number with a fraction. Read-only."""
    from .dialects import TSQL
    q = TSQL.quote(column)
    return f"SELECT COUNT(*) AS fractions FROM {TSQL.table(schema, table)} WHERE {q} <> CAST({q} AS BIGINT)"


def calendar_years(date_range: tuple[str, str] | None) -> tuple[int, int, bool]:
    """(first year, last year, from the data?): the years of `date_range` ("YYYY-MM-DD" first and last date), else the
    placeholder."""
    if date_range:
        try:
            first, last = int(str(date_range[0])[:4]), int(str(date_range[1])[:4])
            if 1900 <= first <= last <= 2200:
                return first, last, True
        except (TypeError, ValueError, IndexError):
            pass
    return CALENDAR_FIRST_YEAR, CALENDAR_LAST_YEAR, False


def calendar_tmdl(name: str, model: str, date_range: tuple[str, str] | None = None) -> str:
    first, last, _ = calendar_years(date_range)
    source = (f'ADDCOLUMNS(CALENDAR(DATE({first}, 1, 1), DATE({last}, 12, 31)), '
              '"Year", YEAR([Date]), "Month", MONTH([Date]), "Year Month", FORMAT([Date], "yyyy-mm"))')
    lines = [f"/// The model's date table, generated because fact tables have date columns; marked as the date table (dataCategory: Time).",
             f"table {tmdl_name(name)}", f"\tlineageTag: {_tag(model, 'table', name)}", "\tdataCategory: Time", ""]
    for col, dt, extra in (("Date", "dateTime", ["\t\tisKey", "\t\tformatString: yyyy-mm-dd"]), ("Year", "int64", ["\t\tformatString: 0"]),
                           ("Month", "int64", ["\t\tformatString: 0"]), ("Year Month", "string", [])):
        lines += [f"\tcolumn {tmdl_name(col)}", f"\t\tdataType: {dt}", *extra, f"\t\tlineageTag: {_tag(model, 'column', name, col)}",
                  "\t\tsummarizeBy: none", "\t\tisDataTypeInferred", f"\t\tsourceColumn: [{col}]", "", "\t\tannotation SummarizationSetBy = Automatic", ""]
    lines += [f"\tpartition {tmdl_name(name)} = calculated", "\t\tmode: import", f"\t\tsource = {source}", ""]
    return "\n".join(lines)


def has_object(text: str) -> bool:
    """Whether a TMDL document holds an object: its first line that is neither blank nor a comment (`//`, or a `///`
    description) starts an object such as `database`, `model`, `table`, `expression` or `relationship`. The parser in
    Power BI Desktop refuses a document without one (InvalidLineType, 30 October 2026)."""
    for line in text.splitlines():
        body = line.strip()
        if body and not body.startswith("//"):
            return _OBJECT.match(body) is not None
    return False


def _m_text(value) -> str:
    """A Power Query M text literal: a double quote doubled, a line break as #(lf)/#(cr), so a lakehouse named
    `my "lh"` stays one string (review L8)."""
    s = str(value).replace("#(", "#(#)(").replace('"', '""').replace("\r", "#(cr)").replace("\n", "#(lf)")
    return '"' + s + '"'


def tmdl_name(name: str) -> str:
    """Object names in TMDL: bare when they are identifier-like, otherwise in single quotes."""
    name = usable(name)
    return name if _PLAIN.match(name) else "'" + name.replace("'", "''") + "'"


def data_type(sql_type: str) -> str:
    t = (sql_type or "").lower().split("(")[0].strip()
    for rx, out in _TYPES:
        if rx.match(t):
            return out
    return "string"


def _tag(*parts: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "krusgraph-semantic-model|" + "|".join(parts)))


def not_expressible_why(plan: Plan, r: Relationship) -> str:
    """Why a relationship of the plan cannot be a tabular relationship as the tables stand: either it uses several
    columns per side (a composite key, SAP's MANDT+VBELN), or its one column points at a table whose key has several
    columns, so the one side is not unique on that column. Direct Lake allows no calculated columns, so the combined key
    has to be a column of the Delta table: a gold view (gold_views_draft, create_gold_views) or the silver step."""
    key = plan.keys.get(r.target, ([], ""))[0]
    combined = " + '|' + ".join(r.target_cols if len(r.target_cols) > 1 else key)
    if len(r.source_cols) > 1 or len(r.target_cols) > 1:
        return (f"a tabular relationship uses one column per side, and this one needs {len(r.source_cols)}; Direct Lake allows no "
                f"calculated column to combine them. Add a combined key column ({combined}) to `{r.target}` and the matching column "
                f"to `{r.source}` in the lakehouse, for example in a gold view (gold_views_draft / create_gold_views), and relate on it")
    if not key:
        return (f"`{r.target}` has no key, so `{r.target_cols[0]}` is not known to be unique on the one side. Give `keys` for `{r.target}` "
                "(or add a key column to it in the lakehouse) and relate on it")
    return (f"`{r.target}`'s key has {len(key)} columns ({'+'.join(key)}), so `{r.target_cols[0]}` alone is not unique on the one side; "
            f"Direct Lake allows no calculated column to combine them. Add a combined key column ({combined}) to `{r.target}` and the "
            f"matching column to `{r.source}` in the lakehouse, for example in a gold view (gold_views_draft / create_gold_views), and relate on it")


def keys_not_unique(plan: Plan, validation: dict | None) -> dict[str, dict]:
    """n150: table -> validate_plan's count of its key, for every key of the plan that the rows show is not unique or has
    NULLs. Such a column is no `isKey`, and nothing is related onto it: Power BI refuses a one side with duplicates, and a
    join onto it repeats the many side's rows (4 customers rows with 3 distinct customer_id: an order of the duplicated
    customer counts twice)."""
    out = {}
    for k in (validation or {}).get("keys", []):
        key = plan.keys.get(k.get("table"), ([], ""))[0]
        if key and [c.lower() for c in k.get("columns", [])] == [c.lower() for c in key] and not str(k.get("verdict", "")).startswith("unique"):
            out[k["table"]] = k
    return out


def not_unique_why(table: str, k: dict) -> str:
    cols = "+".join(k["columns"])
    return (f"`{table}.{cols}` is not unique in the rows ({k['rows']} rows, {k['distinct']} distinct values, {k['nulls']} NULLs), so it "
            f"cannot be the one side: a relationship onto it would count each duplicated {table} row's matches more than once. Give the "
            f"real key of `{table}` (or keep one row per value in silver) and relate on it")


def active_relationships(plan: Plan, rels: list[Relationship], validation: dict | None = None) -> tuple[list[Relationship], list[tuple[Relationship, str]]]:
    """Which relationships can be active at once: the maximum spanning forest by certainty from graphs.py (a tabular
    model allows one active path between two tables). The rest are inactive with the reason. BL51: when `validation`
    counted at least one of these links, the counted rules of graphs.counted_forest choose instead."""
    active, inactive, _ = active_set(plan, rels, validation)
    return active, inactive


from .graphs import COUNTED_RULE as COUNTED_SAID      # noqa: E402  (BL63: one text for the model and analyze_schema)


def _agreement(validation: dict | None, r: Relationship) -> dict | None:
    """GRAPH2b: the path agreement of an inactive link, for summary.inactive; None without one (the switch off)."""
    if not (validation or {}).get("path_agreement"):
        return None
    from . import path_agreement
    return path_agreement.agreement_of(validation, r.source, r.source_cols, r.target)


def _with_agreement(inactive: list[dict], validation: dict | None) -> list[dict]:
    """GRAPH2b: validate_plan's path agreement words on each inactive link it counted; the list as it was without them
    (the switch KRUSGRAPH_PATH_AGREEMENT off). Never changes which link is active."""
    if not (validation or {}).get("path_agreement"):
        return inactive
    from . import path_agreement
    return path_agreement.annotate(inactive, validation)


def active_set(plan: Plan, rels: list[Relationship], validation: dict | None = None, basis_plan: Plan | None = None,
               counted: bool = True, basis: dict | None = None):
    """(active, inactive with the reason, evidence): `evidence` is None when nothing was counted (the forest by
    certainty, exactly as before), else BL51's account of every relationship, in the order of `rels`: source, columns,
    target, rule, active, the counted state and numbers (rows with a value, orphans, matched; counts only, never a row
    value) and why, and `warning` for a declared or confirmed link counted with no match (BL63). `basis_plan`: the plan
    validate_plan ran on, when `plan` is the silver layer's carried copy or the gold views' plan; `basis`: id(relationship
    of `plan`) -> the relationship of `basis_plan` it was made from (the gold views, BL63). `counted=False` keeps the
    forest by certainty even with counts."""
    from . import graphs
    es = [e for e in graphs.edges(plan, validation) if e["rel"] in rels]
    counted = graphs.counted_active_set(plan, es, validation, basis_plan, basis) if counted else None
    if counted is None:
        active, inactive = graphs.spanning_forest(plan, es)
        inactive = _with_agreement(inactive, validation)
        return [e["rel"] for e in active], [(e["rel"], e["why"]) for e in inactive], None
    active, inactive = counted
    inactive = _with_agreement(inactive, validation)
    # The files list the relationships in the forest's order where the counts agree with it, so a model whose active
    # set the counts leave as it was is written byte for byte as before; the rest follow in the counted order.
    old_active, old_inactive = graphs.spanning_forest(plan, es)
    place = {id(e["rel"]): i for i, e in enumerate(old_active + old_inactive)}
    active = sorted(active, key=lambda e: place[id(e["rel"])] if any(x["rel"] is e["rel"] for x in old_active) else len(place))
    inactive = sorted(inactive, key=lambda e: place[id(e["rel"])] if any(x["rel"] is e["rel"] for x in old_inactive) else len(place))
    seen ={id(e["rel"]): (True, e) for e in active} | {id(e["rel"]): (False, e) for e in inactive}
    orig = dict(basis) if basis else (
        {id(a): b for a, b in zip(plan.relationships, basis_plan.relationships)}
        if basis_plan is not None and basis_plan is not plan and len(basis_plan.relationships) == len(plan.relationships) else {})
    evidence = []
    for r in rels:
        if id(r) not in seen:
            continue
        on, e = seen[id(r)]
        c = e.get("counted") or {}
        counted_on = orig.get(id(r), r)
        evidence.append({"source": r.source, "columns": list(r.source_cols), "target": r.target, "rule": r.rule, "active": on,
                         **({"counted_columns": list(counted_on.source_cols)} if counted_on.source_cols != r.source_cols else {}),
                         **({"counted_link": f"{counted_on.source}.{'+'.join(counted_on.source_cols)} -> {counted_on.target}"}
                            if (counted_on.source, counted_on.target) != (r.source, r.target) else {}),
                         "state": c.get("state", "not_counted"), "rows_with_value": c.get("rows_with_value"),
                         "orphans": c.get("orphans"), "matched": c.get("matched"), "why": e["why"],
                         **({"warning": e["warning"]} if e.get("warning") else {})})
    return [e["rel"] for e in active], [(e["rel"], e["why"]) for e in inactive], evidence


# ------------------------------------------------------------------ DPM1: the model on gold, by data product -------
# The founder, 21 November 2026, on the shop sample's data flow: "ska vi inte använda dataprodukterna för den semantiska
# modellen?" When a build has gold views, the model reads them: the fact views (one wide view per fact table) and the
# dimension views (gold.spec(dimensions=True)), a star schema in gold. It is one model, not one per data product: the
# interface between two data products is a relationship, and a relationship holds only inside one model. Each data
# product (domains.data_products, ED2's one grouping) is a perspective of the model (TMDL `perspective` /
# `perspectiveTable` / `perspectiveMeasure`, learn.microsoft.com analysis-services/tmdl/tmdl-overview, ms.date
# 2023-12-27, read 22 November 2026), its tables carry the annotation Krusgraph_DataProduct and its measures the display
# folder of its name. A table outside every data product stays out of the model.
ADVANCED_ANALYTICS = "Advanced analytics"      # the display folder round AA1 fills with prediction tables


def _tmdl_text(value: str) -> str:
    """A TMDL text property: in double quotes (doubled inside) when it has leading or trailing space or a quote."""
    v = str(value)
    return '"' + v.replace('"', '""') + '"' if v != v.strip() or '"' in v else v


def perspective_tmdl(group: dict, chosen, by_table: dict, calendar: str | None, on_gold: dict) -> str:
    """One data product as a perspective: its tables, the tables its interfaces point at, and the calendar, each with
    its columns and measures."""
    names = list(group["tables"]) + [t for t in group.get("reaches", []) if t not in group["tables"]]
    lines = [f"/// The data product {group['name']}: {', '.join(group['tables'])}"
             + (f"; with {', '.join(group['reaches'])} through its interface(s)" if group.get("reaches") else "") + ".",
             f"perspective {tmdl_name(group['name'])}", ""]
    tables = {t.name: t for t in chosen}
    for n in names + ([calendar] if calendar else []):
        lines.append(f"\tperspectiveTable {tmdl_name(n)}")
        cols = [c.name for c in tables[n].columns] if n in tables else ["Date", "Year", "Month", "Year Month"]
        lines += [f"\t\tperspectiveColumn {tmdl_name(c)}" for c in cols]
        lines += [f"\t\tperspectiveMeasure {tmdl_name(m['name'])}" for m in by_table.get(n, [])]
        lines.append("")
    return "\n".join(lines)


def gold_model(plan: Plan, gspec: dict, validation: dict | None = None, products: dict | None = None,
               predictions: list[dict] | None = None) -> dict:
    """The star schema over the gold views of `gspec` (gold.spec(..., dimensions=True)), shaped by the data products:
    {"plan": the plan of the gold views, "kinds", "product_of", "products", "interfaces", ...} for draft(on_gold=...).
    Relationships: from a fact view to a dimension view over a column the view carries (its own reference, or the
    reference of a fact it joins, such as order_items' orders_customer_id), and between two dimension views as the plan
    links them; never from one fact to another (the line view already carries the header's columns, and a header amount
    is left out of it: gold.spec's header_amounts_left_out). Only onto a key the row check counted unique when the
    check ran (`validation`); without it the keys are the plan's and the summary says they were not checked."""
    from . import domains as _domains, gold as _gold
    from .schema import Column, Schema, Table
    products = products if products is not None else _domains.data_products(plan)
    product_of = {t: d["name"] for d in products["domains"] for t in d["tables"]}
    gschema = gspec["gold_schema"]
    shared = gspec.get("shared_customer") or {}                 # MLC2: the conformed customer replaces these views
    views = {v["fact"]: v for v in _gold.all_views(gspec) if v["fact"] in product_of and v["fact"] not in shared.get("replaces", {})}
    kinds = {t: ("dimension" if v.get("kind") in ("dimension", "entity") else "fact") for t, v in views.items()}   # GOLD2: an entity view is no fact
    checked = {k["table"]: k for k in (validation or {}).get("keys", [])}
    from . import graphs
    role0 = {t: r["role"] for t, r in graphs.analyze(plan, None)["roles"].items()}

    def key_ok(t: str) -> str:
        """'' when t's key may be a one side, else why not."""
        if validation is None:
            return ""
        k, key = checked.get(t), plan.keys.get(t, ([], ""))[0]
        if not k or [c.lower() for c in k.get("columns", [])] != [c.lower() for c in key]:
            return f"the key {'+'.join(key)} of {t} was not counted by the row check"
        if not str(k.get("verdict", "")).startswith("unique"):
            return f"the key {'+'.join(key)} of {t} is not unique in the rows ({k.get('verdict')})"
        return ""
    tables, outname = {}, {}
    for t, v in views.items():
        cols = []
        for c in v["columns"]:
            dt = next((x.data_type for x in plan.schema[c["table"]].columns if x.name == c["column"]), "string")
            cols.append(Column(c["as"], dt))
        cols += [Column(i["as"], "string") for i in v.get("images") or []]     # BIN2: only with the switch on
        tables[t] = Table(t, cols, schema=gschema)
        outname[t] = {(c["table"], c["column"].lower()): c["as"] for c in v["columns"]}
        outname[t].update({(k["table"], k["column"].lower()): k["same_as"] for k in v.get("keys_once", [])})
    from . import combined_keys as _combined
    comb = _combined.columns(plan)                               # n226: a composite key relates on its combined column

    def one_key(t: str) -> list[str] | None:
        key = plan.keys.get(t, ([], ""))[0]
        if len(key) > 1:
            k = _combined.key_column(plan, t, comb)
            return [k] if k and (t, k.lower()) in outname[t] else None
        return list(key) if key and all((t, c.lower()) in outname[t] for c in key) else None

    def ref_column(r: Relationship) -> str | None:
        """The one column of r's source that holds the reference: its own, or the combined column silver wrote."""
        return r.source_cols[0] if len(r.source_cols) == 1 else _combined.source_column(plan, r, comb)
    keys = {t: (one_key(t), plan.keys[t][1]) for t in views if t in plan.keys and one_key(t)}
    rels, not_related, f2f = [], [], []
    seen = set()
    made_from: dict[int, Relationship] = {}

    def add(source: str, column: str, target: str, r: Relationship):
        if target not in keys:
            return
        why = key_ok(target)
        if why:
            not_related.append({"source": source, "column": column, "target": target, "why": why})
            return
        if (source, column.lower(), target) in seen:
            return
        seen.add((source, column.lower(), target))
        rels.append(Relationship(source, [column], target, list(keys[target][0]), r.rule, note=r.note))
        made_from[id(rels[-1])] = r                               # BL63: the counts of r are this link's counts
    for t, v in views.items():
        if kinds[t] != "fact":
            continue
        rel_of = {(r.source, tuple(c.lower() for c in r.source_cols), r.target): r for r in plan.relationships}
        for j in v["joins"]:
            r = rel_of.get((j["from"], tuple(c.lower() for c in j["source_cols"]), j["to"]))
            if r is None or ref_column(r) is None:
                continue
            if role0[j["to"]] == "fact":
                f2f.append({"source": t, "target": j["to"], "why": f"both are fact tables; {t} carries the columns of {j['to']} it "
                            f"joins ({', '.join(c for (tb, _), c in outname[t].items() if tb == j['to'])}), and a header amount of "
                            f"{j['to']} is left out of it"})
                continue
            if role0[j["from"]] != "fact" or j["to"] not in views:
                continue                                          # a dimension's own link is related between the dimension views
            col = outname[t].get((j["from"], ref_column(r).lower()))
            if col:
                add(t, col, j["to"], r)
    for r in plan.relationships:                                  # dimension to dimension, as the plan links them
        col = ref_column(r) if kinds.get(r.source) == "dimension" and kinds.get(r.target) == "dimension" else None
        if col and (r.source, col.lower()) in outname[r.source]:
            add(r.source, outname[r.source][(r.source, col.lower())], r.target, r)
    conformed = _shared_tables(shared, plan, tables, kinds, keys, rels, gschema) if shared else None   # MLC2
    bridges = _bridge_tables(gspec.get("document_links"), plan, tables, kinds, keys, key_ok, gschema)   # DL2
    if conformed:
        product_of = {**product_of, **{t: conformed["product"] for t in conformed["tables"]}}
    xp = None
    if conformed and gspec.get("cross_products"):                # XDP1: only with KRUSGRAPH_CROSS_PRODUCTS
        from . import code_lists as _code_lists, cross_products as _xp
        c1 = _code_lists.currencies((validation or {}).get("code_lists")) if _code_lists.on() else None
        xp = _xp.model_tables(gspec["cross_products"], tables, kinds, keys, rels, gschema, c1)
        if xp:
            product_of = {**product_of, **xp["product_of"]}
    advanced = _prediction_tables(predictions, tables, kinds, keys, rels, gschema)    # AA1
    flow = _flow_table(plan, gspec, tables, kinds, views, product_of, gschema)        # SR3: the SAP process flow view
    gp = Plan(Schema(tables, schema=gschema), keys=keys, relationships=rels, pack=getattr(plan, "pack", None))
    interfaces, iface_list = {}, []
    for r in rels:
        if r.source not in product_of or r.target not in product_of:   # AA1: a prediction table is in no data product
            continue
        a, b = product_of[r.source], product_of[r.target]
        if a != b:
            interfaces[r.key] = f"{a} -> {b}"
            iface_list.append({"source": r.source, "column": r.source_cols[0], "target": r.target, "from_product": a, "to_product": b})
    groups = []
    for d in products["domains"]:
        mine = [t for t in d["tables"] if t in views]
        if flow and flow["product"] == d["name"]:
            mine.append(flow["table"])
        reaches = sorted({i["target"] for i in iface_list if i["source"] in mine and i["target"] not in mine})
        if mine or not conformed:                                 # MLC2: a data product the shared customer emptied goes
            groups.append({"name": d["name"], "tables": mine, "reaches": reaches})
    if conformed:                                                 # MLC2: one data product, the customer across the systems
        groups.append({"name": conformed["product"], "tables": list(conformed["tables"]), "reaches": []})
    for g in (xp or {}).get("products", []):                      # XDP1: Customer 360 and Quote to cash
        groups.append({"name": g["name"], "tables": list(g["tables"]), "reaches": ["dim_customer"]})
    left_out = [{"table": u["table"], "why": "it is in no data product (" + u.get("reason", "") + "), so the model leaves it out; "
                 "place it in a data product to have it in the model"} for u in products.get("unassigned", [])]
    carried_in = {}                                               # a table of a data product with no gold view of its own
    for v in views.values():
        for t in v["tables"][1:]:
            carried_in.setdefault(t, []).append(v["fact"])
    if conformed:
        for t in conformed["tables"] + (xp or {}).get("tables", []):
            views.setdefault(t, {"fact": t, "tables": [t]})
    not_in_gold = [{"table": t, "data_product": product_of[t],
                    "why": (f"its role is {role0.get(t, 'other')}: gold has a view per fact table and per dimension table with a key, "
                            + (f"and its columns are in the view(s) of {', '.join(sorted(set(carried_in[t])))}, which join it" if t in carried_in
                               else "and no view joins it"))}
                   for d in products["domains"] for t in d["tables"] if t not in views and t not in shared.get("replaces", {})]
    n_f = sum(1 for k in kinds.values() if k == "fact")
    n_d = sum(1 for k in kinds.values() if k == "dimension")
    said = (f"Built on gold: reads the gold views in schema {gschema} ({n_f} fact view(s), {n_d} dimension view(s), "
            + (f"{len(bridges['tables'])} bridge table(s), " if bridges else "")
            + f"a star schema), grouped into {len(groups)} data product(s): " + ", ".join(g["name"] for g in groups) + ".")
    return {"images": {t: {i["as"]: i["from"] for i in v.get("images") or []} for t, v in views.items() if v.get("images")},
            "plan": gp, "schema": gschema, "kinds": kinds, "product_of": {t: product_of[t] for t in views if t in product_of},
            "products": groups, "interfaces": interfaces, "said": said,
            "data_products": [{"name": g["name"], "perspective": g["name"], "tables": g["tables"], "display_folder": g["name"]} for g in groups],
            "interfaces_list": iface_list, "left_out": left_out, "fact_to_fact_left_out": f2f, "not_related": not_related,
            "not_in_gold": not_in_gold,
            "header_amounts_left_out": [{"view": x["view"], "table": x["table"], "column": x["column"]} for x in gspec.get("header_amounts_left_out", [])],
            "keys_checked": validation is not None,
            "advanced_analytics": advanced, "source_plan": plan, "made_from": made_from,
            **({"sap_flow": flow} if flow else {}),
            **({"bridges": bridges} if bridges else {}),
            **({"shared_customer": {"tables": list(conformed["tables"]), "replaces": dict(shared["replaces"]),
                                    "said": conformed["said"]}} if conformed else {}),
            **({"cross_products": {"tables": list(xp["tables"]), "measures": list(xp["measures"]),
                                   "relationships": list(xp["relationships"]), "said": xp["said"]}} if xp else {})}


SHARED_PRODUCT = "Customers across systems"


def _shared_tables(shared: dict, plan: Plan, tables: dict, kinds: dict, keys: dict, rels: list, gschema: str) -> dict | None:
    """MLC2: the conformed customer in the model on gold: dim_customer (a dimension keyed on customer_key) and each
    re-keyed order table (headers and lines, facts), each related to dim_customer on customer_key only, never to another
    order table, so an order total is summed once. The systems' customer masters and order tables they replace are out
    of the model (gold_model left their views out)."""
    from . import cross_match as _X
    from .schema import Column, Table
    s = _X.dotted(plan.schema)
    acc = [{"from": {"schema": x}, "to": {"schema": x}} for x in shared.get("systems", [])]
    try:
        made = _X.conformed_tables(acc, s)
    except KeyError:
        return None
    names = []
    for t, (cols, key) in made.items():
        if t in tables:
            continue
        tables[t] = Table(t, [Column(c, ty) for c, ty in cols], schema=gschema)
        kinds[t] = "dimension" if key else "fact"
        if key:
            keys[t] = (list(key), "MLC2")
        names.append(t)
    for t in names:
        if kinds[t] == "fact":
            rels.append(Relationship(t, ["customer_key"], "dim_customer", ["customer_key"], "MLC2",
                                     note="the shared customer key, from the links the person accepted"))
    names_of = shared.get("names") or {}
    return {"tables": names, "product": SHARED_PRODUCT,
            "said": (f"The customer is shared across {_X.and_list([names_of.get(x, x) for x in shared.get('systems', [])])}: "
                     f"dim_customer and {len(names) - 1} re-keyed order tables, each related to dim_customer only.")}


BRIDGE = "bridge"


def _bridge_tables(dl: dict | None, plan: Plan, tables: dict, kinds: dict, keys: dict, key_ok, gschema: str) -> dict | None:
    """DL2: each accepted document link's bridge (document_links.build_spec, gold.link_cells) as a table of the model on
    gold, kind "bridge": its columns as the gold notebook writes them, no measure, nothing summed. It relates many to one
    to each document view it links, on the document's key: a one-column key on from_<key>/to_<key>, a composite key
    (M3's CONO + ORNO) on from_key/to_key, which hold the key in combined_keys' form, onto the combined key column the
    document view carries. The filter goes one way only, from the document into the bridge (draft writes
    crossFilteringBehavior: oneDirection), so a filter on one document never reaches the other and no amount is summed
    through the bridge. A side whose document is not in the model, or has no key the bridge can relate to, is said
    under not_related. Never a relationship between the two documents. None without a bridge."""
    if not dl or not dl.get("tables"):
        return None
    from . import document_links as _DL
    from .multi_schema import flat
    from .schema import Column, Table
    types = {}
    for m in dl.get("accepted") or []:
        for side in ("from", "to"):
            t = flat(m[side]["table"])
            for k in m[side]["key"]:
                dt = next((c.data_type for c in plan.schema[t].columns if c.name.lower() == k.lower()), "string") if t in plan.schema else "string"
                types[(m["id"], f"{side}_{k}")] = dt
    out = {"tables": [], "relationships": [], "not_related": [], "schema": gschema}
    by_name = dict(zip(dl["tables"], dl.get("accepted") or []))
    for name in dl["tables"]:
        if name in tables:
            out["not_related"].append({"bridge": name, "why": f"the model already has a table named {name}, so the bridge is left out"})
            continue
        link = by_name.get(name, {})
        cols = [Column(c, types.get((link.get("id"), c), "string")) for c in dl["columns"][name]]
        tables[name] = Table(name, cols, schema=gschema)
        kinds[name] = BRIDGE
        out["tables"].append(name)
    for r in _DL.model_relations(dl):
        if r["bridge"] not in out["tables"]:
            continue
        doc = flat(r["table"])
        why = ""
        if doc not in tables or kinds.get(doc) == BRIDGE:
            why = f"{doc} is not a view of this model (it is in no data product, or has no gold view)"
        elif doc not in keys:
            why = f"{doc} has no key in the model (the plan has no key {'+'.join(r['key'])} for it)"
        elif [c.lower() for c in plan.keys.get(doc, ([], ""))[0]] != [c.lower() for c in r["key"]]:
            why = f"the plan's key of {doc} is {'+'.join(plan.keys.get(doc, ([], ''))[0])}, not the document's key {'+'.join(r['key'])}"
        else:
            why = key_ok(doc)
        if why:
            out["not_related"].append({"bridge": r["bridge"], "side": r["side"], "table": doc, "why": why})
            continue
        col = r["single"] if r["single"] else r["combined"]
        target = keys[doc][0][0]
        out["relationships"].append(Relationship(r["bridge"], [col], doc, [target], "DL2",
                                                 note=f"the {r['side']} document of the bridge; the filter goes from {doc} into the bridge only"))
    names = ", ".join(out["tables"])
    out["said"] = (f"{len(out['tables'])} bridge table(s) ({names}) from the accepted document links: no measure, each related "
                   f"many to one to its documents ({len(out['relationships'])} relationship(s)), the filter one way only, from the "
                   "document into the bridge, so no amount is summed through it.") if out["tables"] else ""
    return out


def _flow_table(plan: Plan, gspec: dict, tables: dict, kinds: dict, views: dict, product_of: dict, gschema: str) -> dict | None:
    """Round SR3: the gold view of the SAP process flow (gold.spec's sap_flow) as a fact table of the model, with its
    counting measures (sap_flow.measures), in the data product of the order items. It relates to nothing: its client,
    order and item columns carry the order item, and a relationship would need a combined key. None without it."""
    v = gspec.get("sap_flow")
    if not v:
        return None
    from . import sap_flow
    from .schema import Column, Table
    name = v["name"].split(".", 1)[1]
    if name in tables:
        return None
    tables[name] = Table(name, [Column(c["name"], c["type"]) for c in v["columns"]], schema=gschema)
    kinds[name] = "fact"
    vbap = sap_flow._T(plan).name.get("VBAP")
    views[name] = {"fact": name, "tables": [name]}
    if vbap in product_of:
        product_of[name] = product_of[vbap]
    return {"table": name, "product": product_of.get(vbap), "measures": sap_flow.measures(name, [f["column"] for f in v["flags"]]),
            "said": f"{name}: one row per order item with the SAP flow's flags (rule {sap_flow.RULE}), counted by its measures"}


def _prediction_tables(predictions, tables, kinds, keys, rels, gschema) -> dict:
    """AA1: the gold tables the predictions notebooks wrote (advanced_stages.py), added to the model only when they exist
    (`predictions`: [{"table", "columns": [{"name", "type"}]}] as create_semantic_model read them from the gold schema).
    A segment table relates on its customer column to the dimension view whose one-column key has that name (the key
    the row check proved); a forecast table relates on week_start to the calendar, as every date column of a fact does.
    Each gets one measure in the display folder Advanced analytics. Nothing is added for a table that is not there."""
    from . import advanced_stages as _aa
    from .schema import Column, Table
    if not predictions:                                           # DPM1's answer, as it was
        return {"display_folder": ADVANCED_ANALYTICS, "tables": [],
                "note": "reserved for prediction tables (round AA1); TMDL has no empty display folder, so it appears "
                        "once something is placed in it"}
    out = {"display_folder": ADVANCED_ANALYTICS, "tables": [], "not_added": [], "measures": {}}
    for p in predictions:
        name, cols = p["table"], [c["name"] for c in p.get("columns", [])]
        kind = _aa.prediction_kind(cols)
        if not kind:
            continue
        if name in tables:
            out["not_added"].append({"table": name, "why": f"the model already has a table named {name}"})
            continue
        related = None
        if kind == "segments":
            dims = {keys[t][0][0].lower(): t for t, k in kinds.items() if k == "dimension" and t in keys and len(keys[t][0]) == 1}
            col = next((c for c in cols if c.lower() in dims), None)
            if not col:
                out["not_added"].append({"table": name, "why": "none of its columns is the one-column key of a dimension view "
                                                              "in the model, so it could not relate on a proven key"})
                continue
            target = dims[col.lower()]
            rels.append(Relationship(name, [col], target, list(keys[target][0]), "aa1-prediction",
                                     note="a prediction table, related on the key the row check proved"))
            related = f"{name}.{col} -> {target}.{keys[target][0][0]}"
        tables[name] = Table(name, [Column(c["name"], c.get("type") or "string") for c in p["columns"]], schema=gschema)
        kinds[name] = "fact"
        mname, expr, fmt = _aa.MEASURES[kind]
        out["measures"][name] = {"name": mname, "expression": expr.format(table=_dax_table(name)), "format": fmt,
                                 "why": f"one measure for the {kind} written by the Advanced analytics predictions notebook"}
        out["tables"].append({"table": name, "kind": kind, "related": related or (f"{name}.week_start -> the calendar" if kind == "forecast" else None),
                              "measure": mname})
    if out["tables"]:
        out["said"] = ("Adds " + ", ".join(f"{t['table']} ({t['kind']}, measure {t['measure']})" for t in out["tables"])
                       + f" in the display folder {ADVANCED_ANALYTICS}.")
    return out


def pipeline_layer(info: dict) -> dict | None:
    """LFD9b: the silver layer a model over a Krusgraph pipeline reads, in combined_keys.layer's form with no combined
    column; None for a source the silver step does not write into (not a lakehouse)."""
    from . import combined_keys as _combined
    kind = info.get("item_kind") or "Lakehouse"
    if kind != "Lakehouse":
        return None
    silver = info.get("silver_schema") or _combined.DEFAULT_LAYER
    enabled = info.get("schemas_enabled")
    enabled = bool(enabled) if enabled is not None else not (kind == "Lakehouse" and (info.get("schema") or "dbo").lower() == "dbo")
    where = f"{silver}.<table>" if enabled else f"{silver}_<table>"
    return {"layer": "silver", "schema": silver if enabled else None, "prefix": "" if enabled else f"{silver}_",
            "schemas_enabled": enabled, "combined_columns": 0,
            "said": (f"Reads the silver tables the pipeline writes ({where}), not the source tables, so a change to the rows "
                     "(filter_rows) reaches the model after the pipeline has run and the model is refreshed. Run the pipeline "
                     "first; the source tables are not changed.")}


def draft_on_gold(plan: Plan, info: dict, gspec: dict, name: str = "semantic_model", validation: dict | None = None,
                  date_range: tuple[str, str] | None = None, whole_quantities=frozenset(), products: dict | None = None,
                  predictions: list[dict] | None = None, changes: dict | None = None) -> dict:
    """DPM1: the model over the gold views of `gspec`, grouped by data product. `info` is the source's (or the
    lakehouse the gold views are in); its schema becomes the gold schema. LFD3: `changes` as in draft()."""
    g = gold_model(plan, gspec, validation, products, predictions)
    ginfo = {**info, "schema": g["schema"], "schemas_enabled": True}
    return draft(g["plan"], ginfo, name, validation=validation, date_range=date_range, whole_quantities=whole_quantities,
                 combined=False, on_gold=g, **({"changes": changes} if changes else {}))


def _bridge_relationships(on_gold: dict | None, name: str, active: list, date_rels: list, calendar: str | None,
                          rel_lines: list[str]) -> list[dict]:
    """DL2: the bridges' relationships (gold_model's bridges), appended to rel_lines. Each is many (the bridge) to one
    (the document), with crossFilteringBehavior: oneDirection written out, so a filter goes from the document into the
    bridge and never back. Under the same rule as the rest (graphs.FilterPaths): a relationship that would open a
    second route between two tables (a calendar that reaches both documents reaches the bridge twice) stays inactive,
    with the reason. Returns one entry per relationship: {source, column, target, target_column, active, why?}."""
    b = (on_gold or {}).get("bridges")
    if not b or not b.get("relationships"):
        return []
    from . import graphs
    paths = graphs.FilterPaths()
    for r in active:
        paths.add(r.source, r.target)
    for d in date_rels:
        if d["active"] and calendar:
            paths.add(d["fact"], calendar)
    out = []
    for r in b["relationships"]:
        clash = paths.clash(r.source, r.target)
        if not clash:
            paths.add(r.source, r.target)
        e = {"source": r.source, "column": r.source_cols[0], "target": r.target, "target_column": r.target_cols[0],
             "active": not clash, "cross_filter": "oneDirection", "rule": r.rule}
        if clash:
            e["why"] = clash + " (one active path between two tables)"
        out.append(e)
        rel_lines.append(f"relationship {_tag(name, 'relationship', r.source, r.source_cols[0], r.target)}")
        if clash:
            rel_lines.append("\tisActive: false")
        rel_lines += [f"\tfromColumn: {tmdl_name(r.source)}.{tmdl_name(r.source_cols[0])}",
                      f"\ttoColumn: {tmdl_name(r.target)}.{tmdl_name(r.target_cols[0])}",
                      "\tcrossFilteringBehavior: oneDirection", "", "\tannotation Krusgraph_Bridge = document link", ""]
    return out


def _product_relationships(on_gold: dict | None, name: str, active: list, date_rels: list, calendar: str | None,
                           bridge_rels: list[dict], rel_lines: list[str]) -> list[dict]:
    """XDP1: the two data products' relationships (cross_products.model_tables), appended to rel_lines: each fact many
    to one onto dim_customer and q2c_period, single direction. Under Power BI's rule (graphs.FilterPaths), as the bridges
    are: facts sharing two dimensions are no ambiguity; a relationship that would open a second route stays inactive,
    with the reason. One entry per relationship: {source, column, target, active, why?}."""
    xp = (on_gold or {}).get("cross_products")
    if not xp or not xp.get("relationships"):
        return []
    from . import graphs
    paths = graphs.FilterPaths()
    for r in active:
        paths.add(r.source, r.target)
    for d in date_rels:
        if d["active"] and calendar:
            paths.add(d["fact"], calendar)
    for b in bridge_rels:
        if b["active"]:
            paths.add(b["source"], b["target"])
    out = []
    for r in xp["relationships"]:
        clash = paths.clash(r.source, r.target)
        if not clash:
            paths.add(r.source, r.target)
        e = {"source": r.source, "column": r.source_cols[0], "target": r.target, "active": not clash, "rule": r.rule}
        if clash:
            e["why"] = clash + " (one active path between two tables)"
        out.append(e)
        rel_lines.append(f"relationship {_tag(name, 'relationship', r.source, r.source_cols[0], r.target)}")
        if clash:
            rel_lines.append("\tisActive: false")
        rel_lines += [f"\tfromColumn: {tmdl_name(r.source)}.{tmdl_name(r.source_cols[0])}",
                      f"\ttoColumn: {tmdl_name(r.target)}.{tmdl_name(r.target_cols[0])}", "",
                      "\tannotation Krusgraph_DataProductAcrossSystems = XDP1", ""]
    return out


def envelope(parts: dict[str, str], name: str, description: str = "") -> dict:
    """The body for POST /workspaces/{id}/semanticModels and the `definition` for updateDefinition: every
    definition/*.tmdl part and definition.pbism as InlineBase64, plus the .platform part (type SemanticModel), the
    layout of GetSemanticModelDefinitionDefault.json / CreateSemanticModel.json in fabric-rest-api-specs. The
    README is not a definition part and is left out."""
    import base64
    import json

    def b64(text: str) -> str:
        return base64.b64encode(text.encode("utf-8")).decode()
    platform = {"$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
                "metadata": {"type": "SemanticModel", "displayName": name},
                "config": {"version": "2.0", "logicalId": str(uuid.uuid5(uuid.NAMESPACE_URL, "semanticmodel|" + name))}}
    rest = [{"path": p, "payload": b64(c), "payloadType": "InlineBase64"} for p, c in sorted(parts.items()) if p != "README.generated.md"]
    rest.append({"path": ".platform", "payload": b64(json.dumps(platform, indent=2)), "payloadType": "InlineBase64"})
    body = {"displayName": name, "definition": {"format": "TMDL", "parts": rest}}
    if description:
        body["description"] = description
    return body


def draft(plan: Plan, info: dict, name: str = "semantic_model", tables: list[str] | None = None, validation: dict | None = None,
          date_range: tuple[str, str] | None = None, whole_quantities: set[tuple[str, str]] = frozenset(),
          combined: bool | None = None, on_gold: dict | None = None, roles: list[str] | None = None,
          changes: dict | None = None, on_silver: bool = False, declared_measures: list[dict] | None = None,
          added_measures: list[dict] | None = None) -> dict:
    """info: item_name, item_kind, schema, sql_endpoint, sql_db, schemas_enabled (from server._source_inputs); returns
    {"parts": {path: content}, "summary": {...}}. `validation` (evidence.validate's answer): when it counted any of the
    model's links, the counts choose the active set (BL51, graphs.counted_active_set) and the summary's
    `active_by_counts` says why per relationship; otherwise it only raises the certainty of the links it confirmed. `date_range` (first, last date of the related date columns, read
    by create_semantic_model) sets the calendar's range; without it the range is a placeholder (n151).
    `whole_quantities`: (table, column) of quantity columns of a decimal type whose rows hold whole numbers only (counted
    by create_semantic_model, `quantity_columns` and `whole_sql`); their sum is formatted as a whole number (n151).
    n226: when a relationship among the tables needs a composite key (combined_keys.py), the model reads the silver layer,
    where the silver step writes one combined key column per composite key and link, and relates on those columns; the
    summary's `reads` says so. `combined=False` keeps the source tables and leaves such relationships not expressible.
    A plan without one is drafted exactly as before.
    DPM1: `on_gold` (gold_model's answer, with `plan` its gold plan) makes the model the star schema over the gold views:
    each table's role is its view's kind, each data product a perspective with its measures in a display folder of its
    name, the relationships between data products marked as interfaces, and the summary's `reads` says gold.
    BL43: `roles` (off by default): columns security_roles.candidates proposed, such as ["BUKRS"]. Each adds BL17's row-
    level role and the security_user_map table with its "fill this in" note; a role whose tables are not all in the model
    is not added and the summary says why. Without `roles` the output is exactly as before.
    LFD3: `changes` (changes.apply's ok answer) adds each add_measure change as a measure whose DAX is built from the
    contract's form (change_dax), never from text, and the summary's `changes` says what each change of the list does
    here. Without it, or with an empty list, the output is exactly as before.
    LFD9b: `on_silver` (the source has a Krusgraph pipeline: server.create_semantic_model and apply_change pass it) makes
    the model read the silver tables the pipeline writes (info["silver_schema"], else silver; on a lakehouse without
    schemas the prefixed tables), so a filter_rows reaches it after a run. Off, the output is exactly as before.
    OSSMIG1: `declared_measures` (migrate/to_model.py: another platform's metrics, already in DAX) are the model's measures
    and nothing is suggested. None: the output is exactly as before.
    OSSMIG2: `added_measures` (migrate/create_metrics.py), the same kind, beside the suggested ones: a suggested measure with the name
    or the DAX of one of them gives way, and the summary's `suggested_left_out` lists it. None: exactly as before."""
    from . import combined_keys as _combined, graphs
    from .prefixed_names import safe_plan, safe_validation
    # TB3: a source column VBAK~VBELN is the model column VBELN; its sourceColumn stays VBAK~VBELN (source_of)
    plan, source_of = safe_plan(plan)
    validation = safe_validation(validation, source_of)            # LEFT1: the counts under the names the model uses
    if source_of:
        whole_quantities = {(t, next((s for (tt, s), o in source_of.items() if tt == t and o == c), c)) for t, c in whole_quantities}
    # BIN1: Direct Lake refuses a binary column on any table; without one the plan is the same object, untouched
    from . import direct_lake_columns as _dl_columns, image_columns as _images
    images = _images.found(plan) if _images.on() else {}            # BIN2: text columns with a picture, next to a binary one
    images_not_marked = []
    from . import hardening_c as _hardening
    if images and _hardening.bin2_own():                             # SEC4c: only the gold spec's own image columns
        images, images_not_marked = _hardening.own_images(images, on_gold)
    plan, binary_left_out = _dl_columns.drop(plan)
    # GUID1: a uniqueidentifier column is a GUID to Direct Lake, and a warehouse stores it as binary in Delta; it stays only
    # when KRUSGRAPH_GUID1 is on and the model reads the silver tables or gold views, where the silver notebook wrote text
    from . import guid_columns as _guids
    guid_kept = guid_left_out = None
    if _guids.found(plan):
        on_layer = bool(on_gold) or bool(on_silver and pipeline_layer(info))
        if not on_layer and combined is not False and _guids.on():
            on_layer = bool(_combined.layer(info, _combined.carry(plan, tables)[1]))
        guid_kept = _guids.keeps(plan, on_layer)
        if not guid_kept:
            plan, guid_left_out = _guids.drop(plan)
    original = plan
    plan, carried = _combined.carry(original, tables) if combined is not False else (original, {})
    layer = _combined.layer(info, carried)
    if not layer:                                                # nothing combined, or no silver step for this source
        plan, carried = original, {}
        layer = pipeline_layer(info) if on_silver and not on_gold else None   # LFD9b: the pipeline's silver tables
    analysis = graphs.analyze(original, validation)
    if on_gold:                                                  # DPM1: the view's kind is the role (star schema)
        for t, kind in on_gold["kinds"].items():
            analysis["roles"][t] = {"role": kind, "why": (f"a bridge table of an accepted document link ({on_gold['schema']}.{t}): no measure"
                                                          if kind == BRIDGE else
                                                          f"a gold {'fact' if kind == 'fact' else 'dimension'} view ({on_gold['schema']}.{t})")}
    role_of = {t: r["role"] for t, r in analysis["roles"].items()}
    wanted = {t.lower() for t in tables} if tables else None
    chosen = [t for t in plan.schema if not wanted or t.name.lower() in wanted]
    names = {t.name for t in chosen}
    schema = info.get("schema") or plan.schema.schema or "dbo"
    kind = info.get("item_kind") or "Lakehouse"
    endpoint = info.get("sql_endpoint") or "<sql analytics endpoint host>"
    database = info.get("sql_db") or info.get("item_name") or "<source item name>"
    # schemaName: a lakehouse created without schemas exposes its tables as dbo and has no schemaName in TMDL
    # (direct-lake-power-bi-desktop.md); one created with schemas (REST: properties.defaultSchema present) has it,
    # dbo included. Without that flag, a lakehouse's dbo is taken as "no schemas" and any other schema as schema-enabled.
    schemas_enabled = info.get("schemas_enabled")
    with_schema = bool(schemas_enabled) if schemas_enabled is not None else not (kind == "Lakehouse" and schema.lower() == "dbo")
    prefix = ""
    if layer:                                                    # n226: the silver tables, which hold the combined columns
        schema, with_schema, prefix = layer["schema"] or schema, layer["schemas_enabled"], layer["prefix"]

    dup = keys_not_unique(original, validation)                     # n150: a key the rows show is not unique is no one side
    single = [r for r in plan.relationships if r.source in names and r.target in names and r.target not in dup
              and len(r.source_cols) == 1 and len(r.target_cols) == 1 and len(plan.keys.get(r.target, ([], ""))[0]) == 1]
    composite = [r for r in plan.relationships if r.source in names and r.target in names and r not in single]
    why_not = lambda r: not_unique_why(r.target, dup[r.target]) if r.target in dup else not_expressible_why(original, r)
    # BL51: the counts decide the active set on the tables they were taken on. BL63: a model on the gold views (DPM1)
    # follows the same counts, each gold relationship counted as the source link it was made from (gold_model's
    # made_from: a fact view's reference is the reference of the table it carries it from).
    if on_gold and "made_from" in on_gold:
        active, inactive, counted = active_set(plan, single, validation, on_gold["source_plan"], basis=on_gold["made_from"])
    else:
        active, inactive, counted = active_set(plan, single, validation, original, counted=not on_gold)
    # BL63: a declared or confirmed link between the model's tables that the counts found no match for, warned about
    # whether or not it could be a relationship of the model (a key the rows show is not unique, or several columns).
    warned = [w for w in graphs.confirmed_without_match(on_gold["source_plan"] if on_gold and "source_plan" in on_gold else original,
                                                        validation) if w["source"] in names and w["target"] in names]
    # E5 (XB1): the same columns pointing at several tables by R3, and what the counts decided between them (the active
    # set above applies the same rule 2); only on the tables the counts were taken on, and only with counts.
    r3 = graphs.r3_targets(original, validation, set(names)) if counted is not None and not on_gold else []
    ref_cols = {(r.source, r.source_cols[0].lower()) for r in single}

    measures = suggested_measures(plan, chosen, role_of, ref_cols, set(whole_quantities))
    header_level = header_amount_columns(plan, names)
    for (t, c), lines_of in header_level.items():                 # the total that doubles (amounts.py): a measure on the header
        why = (f"{t}.{c} is an amount at the level of {t}, and {', '.join(lines_of)} has several rows per {t} row: the measure sums it "
               f"once per {t} row, while summing it over {lines_of[0]} rows (a flat table, a view or an export of the joined rows) "
               f"would count each {t} once per line, so the column itself is not summed by default (summarizeBy: none). "
               "Order amount and line amount are different levels")
        m = next((x for x in measures if x["table"] == t and x["column"] == c), None)
        if m:
            m["why"] = why
            continue
        taken = {x["name"].lower() for x in measures} | {x.name.lower() for x in chosen} | {col.name.lower() for x in chosen for col in x.columns}
        mname = f"Total {c}" if f"total {c}".lower() not in taken else f"Total {c} ({t})"
        dt = data_type(next(col.data_type for col in plan.schema[t].columns if col.name == c))
        measures.append({"table": t, "column": c, "name": mname, "expression": f"SUM({_dax_table(t)}[{_dax_column(c)}])",
                         "format": number_format(dt), "why": why})
    # the amount that is not there (amounts.py): a line with a quantity and no amount, the price on the table it points at
    from . import amounts as _amounts
    order_amount = _amounts.order_amount_measures(plan, active, names)
    consumed = {(m["dimension"], m["price"]) for m in order_amount["measures"]}
    measures = [m for m in measures if (m["table"], m["column"]) not in consumed]   # no sum of a price that feeds the order amount
    taken = {x["name"].lower() for x in measures} | {x.name.lower() for x in chosen} | {col.name.lower() for x in chosen for col in x.columns}
    for m in order_amount["measures"]:
        if m["name"].lower() in taken:
            m["name"] = f"{m['name']} ({m['table']})"
        taken.add(m["name"].lower())
        measures.append(m)
    feeds = {(d, c): next(m["name"] for m in order_amount["measures"] if (m["dimension"], m["price"]) == (d, c)) for d, c in consumed}
    from . import level_measures as _levels                       # n133: sums at the right level (an amount's own table, the header)
    flat = _levels.flat_amounts(validation, names)
    measures = [m for m in measures if (m["table"], m.get("column")) not in flat]   # a flat header amount: no plain sum
    more, flat = _levels.suggest(plan, chosen, measures, header_level, consumed, ref_cols, taken, validation, summarize_by, data_type, role_of)
    measures += more
    from .peppol import signed_measures                          # E2E1: a credit note credits; only with KRUSGRAPH_PEPPOL
    measures = signed_measures(chosen, measures)
    from .source_cards3 import card_measures                     # SYS5: credit notes, drafts, smallest units; only with its switch
    measures = card_measures(plan, chosen, measures, active)
    measures = _levels.pack_rules(chosen, measures)              # REPAMT1: bank files and SIE 4, only with their switches
    from . import gold_totals as _totals                         # GOLDSUM1: only with KRUSGRAPH_TRUE_TOTALS
    measures, true_totals = _totals.measures(plan, measures, active, (on_gold or {}).get("kinds"))
    if _totals.on():
        true_totals = _totals.summary(plan, measures, true_totals, bool(on_gold))
    flow = (on_gold or {}).get("sap_flow")                       # SR3: the flow view's counting measures, nothing else on it
    if flow:
        measures = [m for m in measures if m["table"] != flow["table"]] + [dict(m) for m in flow["measures"]]
    xp_tables = set((on_gold or {}).get("cross_products", {}).get("tables", []))   # XDP1: its own measures only, per system
    if xp_tables:
        measures = ([m for m in measures if m["table"] not in xp_tables]
                    + [dict(m) for m in on_gold["cross_products"]["measures"]])
    adv = (on_gold or {}).get("advanced_analytics", {}).get("measures") or {}
    if adv:                                                       # AA1: one measure per prediction table, nothing suggested
        measures = [m for m in measures if m["table"] not in adv] + [{"table": t, **m} for t, m in adv.items()]
    changed = None
    if changes and changes.get("changes"):                         # LFD3: the change list's measures, after every suggested one
        changed = _change_measures(changes, chosen, measures, "gold" if on_gold else "silver" if layer else "source")
        measures += changed["measures"]
    if getattr(plan, "declared_rules", None):                     # SR5: KPIs from a declared rules file that passed their check
        from . import declared_rules as _declared
        measures += _declared.measures(plan.declared_rules, {t.name for t in chosen},
                                       {x["name"].lower() for x in measures} | {x.name.lower() for x in chosen})
    if declared_measures is not None:                              # OSSMIG1: these measures and no suggested ones
        measures = [dict(m) for m in declared_measures]
    gave_way = None
    if added_measures is not None:                                 # OSSMIG2: these beside the suggested ones
        theirs = {m["name"].lower() for m in added_measures} | {m["expression"] for m in added_measures}
        gave_way = [{"table": m["table"], "name": m["name"], "expression": m["expression"]} for m in measures
                    if m["name"].lower() in theirs or m["expression"] in theirs]
        measures = [m for m in measures if m["name"].lower() not in theirs and m["expression"] not in theirs] + [dict(m) for m in added_measures]
    from . import unused_objects as _unused                      # MK2: measures the person confirmed leaving out
    measures, left_out_measures = _unused.drop_measures(measures, getattr(original, "left_out_measures", None)
                                                        or getattr((on_gold or {}).get("source_plan"), "left_out_measures", None) or set(),
                                                        on_gold=bool(on_gold))
    bridge_of = set((on_gold or {}).get("bridges", {}).get("tables", []))   # DL2: a bridge has no measure, ever
    if bridge_of:
        measures = [m for m in measures if m["table"] not in bridge_of]
    by_table: dict[str, list[dict]] = {}
    for m in measures:
        by_table.setdefault(m["table"], []).append(m)
    dates, timed = date_columns(plan, chosen, role_of)
    cal_first, cal_last, cal_from_data = calendar_years(date_range)
    lookalike = [t.name for t in chosen if _norm_name(t.name) in _DATE_TABLE_NAMES]
    calendar = None
    if (dates or timed) and not lookalike:
        calendar = "Calendar" if "calendar" not in {t.name.lower() for t in chosen} else "Krusgraph Calendar"

    parts: dict[str, str] = {}
    parts["definition/database.tmdl"] = f"database\n\tcompatibilityLevel: {COMPATIBILITY_LEVEL}\n"
    model = ["model Model", "\tculture: en-US", "\tdefaultPowerBIDataSourceVersion: powerBI_V3", "\tsourceQueryCulture: en-US",
             "\tdataAccessOptions", "\t\tlegacyRedirects", "\t\treturnErrorValuesAsNull", "",
             f'annotation PBI_QueryOrder = ["{EXPRESSION}"]', "", "annotation __PBI_TimeIntelligenceEnabled = 0", ""]
    model += [f"ref table {tmdl_name(t.name)}" for t in chosen]
    if calendar:
        model.append(f"ref table {tmdl_name(calendar)}")
    if on_gold:                                                  # DPM1: one perspective per data product
        model += [""] + [f"ref perspective {tmdl_name(g['name'])}" for g in on_gold["products"]]
        model += ["", f"annotation Krusgraph_AdvancedAnalyticsFolder = {ADVANCED_ANALYTICS}"]
    parts["definition/model.tmdl"] = "\n".join(model) + "\n"
    parts["definition/expressions.tmdl"] = "\n".join([
        f"expression {EXPRESSION} =", "\t\tlet", f'\t\t    database = Sql.Database({_m_text(endpoint)}, {_m_text(database)})',
        "\t\tin", "\t\t    database", f"\tlineageTag: {_tag(name, 'expression')}", "",
        "\tannotation PBI_IncludeFutureArtifacts = False", ""])

    for t in chosen:
        key = plan.keys.get(t.name, ([], ""))[0]
        lines = [f"table {tmdl_name(t.name)}", f"\tlineageTag: {_tag(name, 'table', t.name)}",
                 f"\tsourceLineageTag: {_multi.qt(schema, t.name) if _multi.is_multi(schema) else f'[{schema}].[{prefix}{t.name}]'}", ""]
        for m in by_table.get(t.name, []):
            lines += [f"\t/// {one_line(m['said'])}." if m.get("said") else f"\t/// Suggested by Krusgraph: {one_line(m['why'])}.",
                      f"\tmeasure {tmdl_name(m['name'])} = {m['expression']}",
                      f"\t\tformatString: {m['format']}"]
            if on_gold and t.name in on_gold["product_of"]:      # DPM1: the measure sits with its data product
                lines.append(f"\t\tdisplayFolder: {_tmdl_text(on_gold['product_of'][t.name])}")
            elif t.name in adv:                                  # AA1
                lines.append(f"\t\tdisplayFolder: {_tmdl_text(ADVANCED_ANALYTICS)}")
            lines += [f"\t\tlineageTag: {_tag(name, 'measure', t.name, m['name'])}", ""]
        for c in t.columns:
            dt = data_type(c.data_type)
            is_key = len(key) == 1 and c.name == key[0] and t.name not in dup
            summarize = summarize_by(c.name, c.data_type, (t.name, c.name.lower()) in ref_cols or c.name in key)
            if t.name in bridge_of or t.name in xp_tables:              # DL2: keys and names; XDP1: only its measures sum
                summarize = "none"
            elif (t.name, c.name) in feeds:
                summarize = "none"
                lines.append(f"\t/// A price at the level of {t.name}, read by the measure {tmdl_name(feeds[(t.name, c.name)])} through RELATED. "
                             f"Not summed by default: a sum of prices over the line rows would count each price once per line.")
            elif (t.name, c.name) in flat:
                summarize = "none"
                lines.append(f"\t/// An amount at the level of {flat[(t.name, c.name)]}, repeated on every {t.name} row of it (amount_levels). "
                             "Not summed by default: use the measure, which takes it once per value.")
            elif (t.name, c.name) in header_level:
                summarize = "none"
                lines.append(f"\t/// An amount at the level of {t.name}; {', '.join(header_level[(t.name, c.name)])} has several rows per "
                             f"{t.name} row. Not summed by default: use the measure, never a sum over the line rows.")
            elif (said := _sap_terms.describe(plan, t.name, c.name)):   # SR4/SR5: declared, D4/C1/C2/D5 and a rules file
                lines.append(f"\t/// {one_line(said)}.")
            lines.append(f"\tcolumn {tmdl_name(c.name)}")
            lines.append(f"\t\tdataType: {dt}")
            if c.name in images.get(t.name, {}):                         # BIN2: shown as a picture in tables, matrices and cards
                lines.append(f"\t\tdataCategory: {_images.CATEGORY}")
            if is_key:
                lines.append("\t\tisKey")
            if dt == "int64":
                lines.append("\t\tformatString: 0")
            src = source_of.get((t.name, c.name), c.name)
            lines += [f"\t\tlineageTag: {_tag(name, 'column', t.name, c.name)}", f"\t\tsourceLineageTag: {src}",
                      f"\t\tsummarizeBy: {summarize}", f"\t\tsourceColumn: {src}", "",
                      "\t\tannotation SummarizationSetBy = Automatic", ""]
        # MLA: a combined plan's source table sits in its own schema (sap_KNA1 is KNA1 in sap)
        in_schema, entity = _multi.unflat(schema, t.name) if _multi.is_multi(schema) else (schema, f"{prefix}{t.name}")
        lines += [f"\tpartition {tmdl_name(t.name)} = entity", "\t\tmode: directLake", "\t\tsource", f"\t\t\tentityName: {entity}"]
        if with_schema:
            lines.append(f"\t\t\tschemaName: {in_schema}")
        lines += [f"\t\t\texpressionSource: {EXPRESSION}", "", "\tannotation PBI_ResultType = Table", "",
                  f"\tannotation Krusgraph_Role = {role_of.get(t.name, 'other')}", ""]
        if on_gold and t.name in on_gold["product_of"]:          # DPM1
            lines += [f"\tannotation Krusgraph_DataProduct = {on_gold['product_of'][t.name]}", ""]
        elif t.name in adv:                                      # AA1
            lines += [f"\tannotation Krusgraph_AdvancedAnalytics = {ADVANCED_ANALYTICS}", ""]
        parts[f"definition/tables/{t.name}.tmdl"] = "\n".join(lines)
    if calendar:
        parts[f"definition/tables/{calendar}.tmdl"] = calendar_tmdl(calendar, name, date_range)
    if on_gold:
        for g in on_gold["products"]:
            parts[f"definition/perspectives/{g['name']}.tmdl"] = perspective_tmdl(g, chosen, by_table, calendar, on_gold)

    rel_lines: list[str] = []
    for r in active + [x for x, _ in inactive]:
        why = next((w for x, w in inactive if x is r), "")
        rel_lines.append(f"relationship {_tag(name, 'relationship', r.source, r.source_cols[0], r.target)}")
        if why:
            rel_lines.append("\tisActive: false")
        rel_lines.append(f"\tfromColumn: {tmdl_name(r.source)}.{tmdl_name(r.source_cols[0])}")
        rel_lines.append(f"\ttoColumn: {tmdl_name(r.target)}.{tmdl_name(r.target_cols[0])}")
        if on_gold and r.key in on_gold["interfaces"]:           # DPM1: between two data products, said on the relationship
            rel_lines += ["", f"\tannotation Krusgraph_Interface = {on_gold['interfaces'][r.key]}"]
        rel_lines.append("")
    # The calendar joins the active relationships under the same rule: one active path between any two tables. A date
    # relationship whose fact is already connected to the calendar through active links (a second date column of the same
    # fact, or a line table whose header already relates to the calendar) stays inactive.
    parent: dict[str, str] = {}

    def find(x: str) -> str:
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for r in active:
        parent[find(r.source)] = find(r.target)
    filters = None
    if counted is not None:                                      # BL51: the calendar under the same filter-path rule as the rest
        filters = graphs.FilterPaths()
        for r in active:
            filters.add(r.source, r.target)
    date_rels = []
    for fact, col in dates if calendar else []:
        if filters is not None:
            clash = "" if any(d["fact"] == fact and d["active"] for d in date_rels) else filters.clash(fact, "\x00calendar")
            joined = bool(clash) or any(d["fact"] == fact and d["active"] for d in date_rels)
            if not joined:
                filters.add(fact, "\x00calendar")
        else:
            clash = ""
            joined = find(fact) == find("\x00calendar")
            if not joined:
                parent[find(fact)] = find("\x00calendar")
        why = "" if not joined else (
            f"{fact} already relates to {calendar} through another date column" if any(d["fact"] == fact and d["active"] for d in date_rels) else
            clash.replace("\x00calendar", calendar) + " (one active path between two tables)" if clash else
            f"{fact} already reaches {calendar} through active relationships (one active path between two tables)")
        date_rels.append({"fact": fact, "column": col, "active": not joined, **({"why": why} if why else {})})
        rel_lines.append(f"relationship {_tag(name, 'relationship', fact, col, calendar)}")
        if joined:
            rel_lines.append("\tisActive: false")
        rel_lines += [f"\tfromColumn: {tmdl_name(fact)}.{tmdl_name(col)}", f"\ttoColumn: {tmdl_name(calendar)}.Date", ""]
    bridge_rels = _bridge_relationships(on_gold, name, active, date_rels, calendar, rel_lines)   # DL2
    product_rels = _product_relationships(on_gold, name, active, date_rels, calendar, bridge_rels, rel_lines)   # XDP1
    if rel_lines:                       # with nothing to relate the document is left out: a TMDL document must hold an object,
        parts["definition/relationships.tmdl"] = "\n".join(rel_lines)      # and a comment-only one stops Power BI Desktop (see the module docstring)
    parts["definition.pbism"] = ('{\n  "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/semanticModel/'
                                 'definitionProperties/1.0.0/schema.json",\n  "version": "4.2",\n  "settings": {}\n}\n')

    keyless = [t.name for t in chosen if t.name not in plan.keys and t.name not in bridge_of]
    multi_key = [t.name for t in chosen if len(plan.keys.get(t.name, ([], ""))[0]) > 1]
    readme = [f"# {name}: generated semantic model (TMDL)", "",
              f"Source: {kind} `{info.get('item_name') or database}`, schema `{schema}`, SQL analytics endpoint `{endpoint}`.",
              f"Storage mode: Direct Lake on the SQL analytics endpoint (`mode: directLake`, shared expression `{EXPRESSION}` = "
              f"`Sql.Database(endpoint, \"{database}\")`), compatibility level {COMPATIBILITY_LEVEL}. Chosen because the plan comes from "
              "that endpoint and Direct Lake reads the Delta tables in place; Import would add a refresh and a copy for nothing. "
              "For Direct Lake on OneLake replace the expression with `AzureStorage.DataLake(\"https://onelake.dfs.fabric.microsoft.com/"
              "<workspace id>/<item id>\", [HierarchicalNavigation=true])` as in Microsoft's fabric-samples model.", "",
              f"Tables: {len(chosen)}. Relationships: {len(active)} active, {len(inactive)} inactive, {len(composite)} not expressible. "
              + ("The active set keeps one path between any two tables and prefers the higher-confidence rule (declared/confirmed, "
                 "then R1, R2, R4, R3); a relationship made inactive lost to one of a higher or equal rule." if counted is None else
                 COUNTED_SAID), "",
              "## Table roles (from the plan's graph, see analyze_schema)", "", "| Table | Role | Why |", "| --- | --- | --- |"]
    readme += [f"| `{t.name}` | {analysis['roles'][t.name]['role']} | {analysis['roles'][t.name]['why']} |" for t in chosen]
    readme += ["", "Fact tables are the many side of the model; dimensions are what they point at. A fact table's numeric columns "
               "are the ones to turn into measures.", "",
               "## Relationships", ""]
    if active or inactive:
        readme += ["| From | To | Rule | Active |", "| --- | --- | --- | --- |"]
        for r in active:
            readme.append(f"| `{r.source}.{r.source_cols[0]}` | `{r.target}.{r.target_cols[0]}` | {plan.label(r.rule, r.source)} | yes |")
        for r, why in inactive:
            readme.append(f"| `{r.source}.{r.source_cols[0]}` | `{r.target}.{r.target_cols[0]}` | {plan.label(r.rule, r.source)} | no: {why} |")
    if counted:                                                  # BL51: what the counts decided, per relationship
        readme += ["", "### What the counts decided", "",
                   "validate_plan counted these links against the rows; the active set follows the counts (counts only, no row "
                   "values).", "", "| From | To | Counted | Active | Why |", "| --- | --- | --- | --- | --- |"]
        for x in counted:
            n = (f"{x['matched']} of {x['rows_with_value']} rows match" if x["state"] in ("holds", "fails")
                 else "no rows to check" if x["state"] == "no_rows" else "not counted")
            readme.append(f"| `{x['source']}.{'+'.join(x['columns'])}` | `{x['target']}` | {x['state']}: {n} | "
                          f"{'yes' if x['active'] else 'no'} | {x['why']} |")
        if r3:                                                   # E5 (XB1): several R3 targets, what the counts chose
            readme += ["", "Columns that R3 links to several tables (the counts decide, BL51 rule 2):", ""]
            readme += [f"- {x['why']}." for x in r3]
    if warned:                                                 # BL63: a confirmed link with no match, said loudly
        readme += (["", "### What the counts decided"] if not counted else []) + [
            "", f"**Warning: {len(warned)} declared or confirmed relationship(s) counted with no match, not made active.**", ""]
        readme += [f"- {x['warning']}." for x in warned]
    if not rel_lines:
        readme += [f"None in the model, so there is no `definition/relationships.tmdl`: a TMDL document must hold an object, and Power BI "
                   "Desktop (2.151, 30 October 2026) refuses one that holds only a comment (`InvalidLineType`, document `./relationships`, "
                   "line 1). " + (f"The plan found {len(composite)} relationship(s) that the tables cannot express yet; each is under "
                                  "Decisions to check with what the lakehouse needs." if composite else "The plan found no relationship between these tables.")]
    elif composite:
        readme += ["", f"{len(composite)} relationship(s) of the plan are not in the file: see Decisions to check."]
    if layer and not carried:                                    # LFD9b: the pipeline's silver tables, nothing combined
        readme += ["", "## Silver tables", "", layer["said"]]
    elif layer:                                                  # n226
        readme += ["", "## Combined key columns", "", layer["said"], "",
                   "| Table | Column | Combines | For |", "| --- | --- | --- | --- |"]
        readme += [f"| `{c['table']}` | `{c['column']}` | {' + '.join(c['combines'])} | {'; '.join(c['for'])} |"
                   for c in _combined.describe(carried)]
        readme += ["", "Each is the parts as text joined by the character U+001F, and empty (NULL) when a part is NULL, on both sides "
                   "of a relationship, so a row relates exactly when every part matches. A key taken from names or a pack is not "
                   "counted here: validate_plan counts whether it is unique, and Power BI refuses a one side with duplicates."]
    readme += ["", "## Decisions to check", ""]
    if binary_left_out:                                            # BIN1
        readme += _dl_columns.readme(binary_left_out)
    if guid_left_out:                                              # GUID1
        readme += _guids.readme(guid_left_out)
    if guid_kept:
        readme += [f"- {guid_kept['said']}"]
    images = {t: v for t, v in images.items() if f"definition/tables/{t}.tmdl" in parts}   # BIN2: the tables in the model
    if images:
        readme += _images.readme(images)
    for r, why in inactive:
        readme.append(f"- `{r.source}.{r.source_cols[0]} -> {r.target}` is inactive: {why}. Use USERELATIONSHIP in DAX or pick another active one.")
    if (validation or {}).get("path_agreement"):                  # GRAPH2b: what the two paths' count means for it
        from . import path_agreement as _pa
        readme += _pa.readme_lines(inactive, validation, measures)
    for r in composite:
        readme.append(f"- `{r.source}.{'+'.join(r.source_cols)} -> {r.target}.{'+'.join(r.target_cols)}` ({plan.label(r.rule, r.source)}) is not in the model: "
                      f"{why_not(r)}.")
    for t, k in dup.items():
        if t in names:
            readme.append(f"- `{t}.{'+'.join(k['columns'])}` is the plan's key of `{t}` but not unique in the rows ({k['verdict']}): no `isKey`, "
                          "and no relationship is built onto it.")
    for t in keyless:
        readme.append(f"- `{t}` has no key: it is in the model but nothing relates to it (rule K3). Give `keys` to change that.")
    for t in multi_key:
        readme.append(f"- `{t}` has a composite key ({'+'.join(plan.keys[t][0])}): no `isKey` column and nothing can relate to it one-to-many "
                      "until the lakehouse has a combined key column (a gold view); Direct Lake allows no calculated column for it.")
    readme += ["", "## Uncertain, written down rather than guessed", "",
               f"- Key uniqueness: `isKey` is set from the plan's inferred keys (rules {_rule_ids.span('K')}). Power BI refuses a one-side column with "
               "duplicates when the model is framed; `validate_plan` counts duplicates before that.",
               f"- `schemaName`: {'written for every partition' if with_schema else 'omitted because a lakehouse without schemas exposes dbo without one'} "
               "(docs: direct-lake-power-bi-desktop.md; the REST property `defaultSchema` tells the two kinds of lakehouse apart). "
               "If this is wrong for your lakehouse, add or remove the `schemaName` lines.",
               "- Filter direction is single (dimension to fact), the TMDL default; nothing is set to both directions.",
               "- Dates are `dateTime` (TMDL has no date type).",
               "- The syntax follows Microsoft's published sample definitions (microsoft/fabric-rest-api-specs and the PBIP "
               "samples listed in fabric_backend/semantic_model.py), and nothing beyond what they use.",
               ""]
    readme += ["## Suggested measures", ""] + ([f"- `{m['name']}` = `{m['expression']}` on `{m['table']}`: {m['why']}." for m in measures]
                                              or ["- None: the plan has no fact table (a table that points at others and that nothing points at)."])
    readme += ["", "## Amounts at header level", ""] + ([(f"- `{t}.{c}`: a price on `{t}`, read by the measure `{feeds[(t, c)]}` through RELATED; "
                                                             f"`summarizeBy: none` and no sum of its own (a sum of prices over the line rows would count "
                                                             "each price once per line)." if (t, c) in feeds else
                                                             f"- `{t}.{c}`: an amount on `{t}`, which {', '.join(f'`{x}`' for x in ls)} has "
                                                             f"several rows for; `summarizeBy: none` and a measure on `{t}` instead. Order amount and "
                                                             "line amount are different levels: summed over the line rows it would count each "
                                                             f"`{t}` row once per line.") for (t, c), ls in header_level.items()]
                                                           or ["- None: no table that another one has several rows for carries an amount column."])
    readme += ["", "## Order amount (quantity × price)", ""]
    readme += [f"- `{m['name']}` = `{m['expression']}` on `{m['table']}`: {m['why']}" for m in order_amount["measures"]]
    readme += [f"- `{x['line']}` keeps its own amount: {x['why']}." for x in order_amount["own_amounts"]]
    readme += [f"- `{x['line']}.{x['quantity']}` × a price ({', '.join(x['prices'])}): not created, {x['why']}." for x in order_amount["not_created"]]
    if not any(order_amount.values()):
        readme.append("- None: no table has a quantity column with a price on a table it points at (names: quantity, qty, menge; price, "
                      "list_price, unit_price, netpr), or the line carries an amount of its own.")
    readme += ["", "No measure sums an id, a code, a year or a reference: they use the same rule as `summarizeBy`. Dimension tables get "
               "no sums; their numbers describe one row.", "", "## Date table", ""]
    if calendar:
        readme += [f"`{calendar}` is a calculated table (`CALENDAR` with `Year`, `Month` and `Year Month`) marked as the date table (`dataCategory: Time`, "
                   "`isKey` on `Date`); a calculated table that references no Direct Lake table is allowed in Direct Lake on SQL "
                   "(direct-lake-overview.md). `Year Month` is text such as 2026-10, so a chart by month keeps the years apart."]
        if cal_from_data:
            readme.append(f"- The range {cal_first}-01-01 to {cal_last}-12-31: the whole years from the first to the last date in the related "
                          f"date columns ({date_range[0]} to {date_range[1]}, read when the model was made). Rows added later outside it "
                          "have no date to filter by until the range is widened in the partition's `source`.")
        else:
            readme.append(f"- The range {CALENDAR_FIRST_YEAR}-01-01 to {CALENDAR_LAST_YEAR}-12-31 is a placeholder: this draft reads no rows. Set it to "
                          "your data's first and last year in the partition's `source`, or rows outside it have no date to filter by.")
        readme += [f"- `{d['fact']}.{d['column']} -> {calendar}.Date`" + (" (active)" if d["active"] else f" (inactive: {d['why']}; use USERELATIONSHIP)")
                   for d in date_rels]
        readme += [f"- `{f}.{c}` carries a time of day and is not related: Direct Lake on SQL does not relate on the date part of a datetime "
                   "(direct-lake-overview.md). Add a date column (for example in a gold view) and relate that." for f, c in timed]
    elif lookalike:
        readme += [f"- None generated: the plan already has a table that looks like a date table ({', '.join(lookalike)}). Mark it as the date "
                   "table in Power BI (Table tools -> Mark as date table) once its date column is unique."]
    else:
        readme += ["- None generated: no fact table has a date column."]
    readme += ["", "## Opening it in Power BI Desktop", "",
               "- If the files came as a zip (the Power BI project from /check), extract the whole zip first and open the `.pbip` from the "
               "extracted folder. Opening the `.pbip` from inside the zip extracts that one file only, and Power BI Desktop stops with "
               "\"definition.pbism is missing\".",
               "- Every `.tmdl` document here starts with an object; one that would hold only comments is not written, because the TMDL "
               "parser refuses it (seen on 30 October 2026 with a relationships.tmdl of one comment line).",
               "- The shop project from /check was opened in Power BI Desktop 2.151 on 30 October 2026; the data shows once the tables are "
               "in a Fabric lakehouse and `expressions.tmdl` names its SQL analytics endpoint."]
    for path in [p for p, c in parts.items() if p.endswith(".tmdl") and not has_object(c)]:
        del parts[path]                 # the rule above, applied to every document (none is expected here; relationships is handled above)
    if changed:                                                    # LFD3
        readme += ["", "## Changes", "", "The change list (docs/CHANGES.md) as it applies to this model; each measure's DAX is built "
                   "from the change's form, not from text.", ""]
        readme += [f"- `{x['id']}` ({x['type']}): {x['said']}." for x in changed["summary"]]
    if _totals.on():                                               # GOLDSUM1
        readme += ["", *_totals.readme(true_totals)]
    readme += ["", "## Files", ""] + [f"- `{p}`" for p in parts] + [""]
    parts["README.generated.md"] = "\n".join(readme)
    summary = {"tables": len(chosen), "roles": {t.name: role_of.get(t.name) for t in chosen},
               "relationships_active": len(active), "relationships_inactive": len(inactive),
               "relationships_not_expressible": len(composite), "keyless": keyless, "composite_keys": multi_key,
               "storage_mode": "directLake (SQL analytics endpoint)", "compatibility_level": COMPATIBILITY_LEVEL,
               "inactive": [{"source": r.source, "columns": r.source_cols, "target": r.target, "rule": r.rule, "why": why,
                             **({"agreement": a} if (a := _agreement(validation, r)) else {})} for r, why in inactive],
               **({"active_by_counts": {"rule": COUNTED_SAID, "relationships": counted,
                                        **({"confirmed_without_match": warned} if warned else {}),
                                        **({"r3_targets": r3} if r3 else {})}}
                  if counted is not None else {"active_by_counts": {"confirmed_without_match": warned}} if warned else {}),
               "not_expressible": [{"source": r.source, "columns": r.source_cols, "target": r.target, "target_columns": r.target_cols,
                                    "rule": r.rule, "why": why_not(r), **({"key_not_unique": True} if r.target in dup else {})}
                                   for r in composite],

               "measures": [{k: m[k] for k in ("table", "name", "expression", "why")} for m in measures],
               **({"left_out_measures": left_out_measures} if left_out_measures else {}),      # MK2
               **({"suggested_left_out": gave_way} if gave_way else {}),                       # OSSMIG2
               "header_amounts": [{"table": t, "column": c, "lines": ls, "summarize_by": "none"} for (t, c), ls in header_level.items()],
               "order_amount": {"measures": [{k: m[k] for k in ("table", "name", "expression", "dimension", "price", "via", "rule", "price_note")}
                                             for m in order_amount["measures"]],
                                "own_amounts": order_amount["own_amounts"], "not_created": order_amount["not_created"]},
               "date_table": ({"name": calendar, "marked_as_date_table": True, "related": date_rels,
                               "not_related": [{"fact": f, "column": c, "why": "datetime with a time of day"} for f, c in timed],
                               "range": (f"{cal_first}-01-01 to {cal_last}-12-31 (the data's years, {date_range[0]} to {date_range[1]})" if cal_from_data
                                         else f"{CALENDAR_FIRST_YEAR}-01-01 to {CALENDAR_LAST_YEAR}-12-31 (placeholder; see README)")} if calendar else None)}
    if _totals.on():                                               # GOLDSUM1
        summary["true_totals"] = true_totals
    if on_gold:                                                    # DPM1
        summary["reads"] = {"layer": "gold", "schema": on_gold["schema"], "said": on_gold["said"]}
        summary.update({k: on_gold[k] for k in ("data_products", "interfaces_list", "left_out", "fact_to_fact_left_out", "not_in_gold",
                                                "not_related", "header_amounts_left_out", "keys_checked", "advanced_analytics")})
        summary["interfaces"] = summary.pop("interfaces_list")
        for g in summary["data_products"]:
            g["measures"] = [m["name"] for m in measures if on_gold["product_of"].get(m["table"]) == g["name"]]
        readme += ["", "## Built on gold, grouped by data product (DPM1)", "", on_gold["said"], ""]
        readme += [f"- Data product `{g['name']}`: perspective `{g['name']}`, tables {', '.join(f'`{t}`' for t in g['tables'])}; its measures "
                   f"sit in the display folder `{g['name']}`." for g in summary["data_products"]]
        readme += [f"- Interface `{i['source']}.{i['column']} -> {i['target']}` ({i['from_product']} -> {i['to_product']}): a relationship "
                   "of the model, marked with the annotation `Krusgraph_Interface`." for i in summary["interfaces"]]
        readme += [f"- `{x['table']}` is not in the model: {x['why']}." for x in on_gold["left_out"]]
        readme += [f"- No relationship from `{x['source']}` to `{x['target']}`: {x['why']}." for x in on_gold["fact_to_fact_left_out"]]
        readme += [f"- `{x['table']}` ({x['data_product']}) has no table in the model: {x['why']}." for x in on_gold["not_in_gold"]]
        readme += [f"- `{x['source']}.{x['column']} -> {x['target']}` is not related: {x['why']}." for x in on_gold["not_related"]]
        aa = on_gold["advanced_analytics"]
        if aa["tables"]:                                           # AA1
            readme += [f"- `{x['table']}` ({x['kind']}): a prediction table in gold, measure `{x['measure']}` in the display folder "
                       f"`{ADVANCED_ANALYTICS}`" + (f", related {x['related']}" if x["related"] else "") + "." for x in aa["tables"]]
        else:
            readme += [f"- The display folder `{ADVANCED_ANALYTICS}` is reserved for prediction tables; TMDL has no empty folder, so it appears "
                       "once something is placed in it (the model's annotation `Krusgraph_AdvancedAnalyticsFolder` names it)."]
        readme += [f"- `{x['table']}` is not added: {x['why']}." for x in aa.get("not_added", [])] + [""]
        if bridge_of:                                              # DL2: the document links' bridges
            b = on_gold["bridges"]
            summary["bridges"] = {"tables": list(b["tables"]), "measures": [], "relationships": bridge_rels,
                                  "not_related": list(b["not_related"]), "said": b["said"]}
            readme += ["## Document links (DL2)", "", b["said"], ""]
            readme += [f"- `{x['source']}.{x['column']} -> {x['target']}.{x['target_column']}`: many to one, filter one way "
                       f"(from `{x['target']}` into `{x['source']}`)" + ("." if x["active"] else f", inactive: {x['why']}.") for x in bridge_rels]
            readme += [f"- `{x['bridge']}` " + (f"({x['side']} side, `{x['table']}`) " if x.get("side") else "") + f"is not related: {x['why']}."
                       for x in b["not_related"]]
            readme += ["- A bridge has no measure and every column is `summarizeBy: none`; no relationship joins two documents, "
                       "so an amount is summed on its own fact only.", ""]
        if xp_tables:                                              # XDP1: the two data products across systems
            xp = on_gold["cross_products"]
            summary["cross_products"] = {"tables": list(xp["tables"]), "measures": [m["name"] for m in xp["measures"]],
                                         "relationships": product_rels, "said": xp["said"]}
            readme += ["## Data products across systems (XDP1)", "", xp["said"], ""]
            readme += [f"- `{x['source']}.{x['column']} -> {x['target']}`: many to one, single direction"
                       + ("." if x["active"] else f", inactive: {x['why']}.") for x in product_rels]
            readme += [f"- `{m['name']}` on `{m['table']}`: {m['why']}." for m in xp["measures"]]
            readme += ["- Every column of these tables is `summarizeBy: none`: only the measures above sum, each over one "
                       "system's table.", ""]
        parts["README.generated.md"] = "\n".join(readme)
    if layer:                                                      # n226: only when columns are combined
        summary["reads"] = {"layer": "silver", "schema": schema, "tables": f"{prefix}<table>", "said": layer["said"]}
        if carried:                                                # LFD9b: none on the pipeline's plain silver tables
            summary["combined_key_columns"] = _combined.describe(carried)
    if binary_left_out:                                            # BIN1: only when a column was binary
        summary["binary_columns_left_out"] = binary_left_out
    if guid_left_out:                                              # GUID1: only when a column was a uniqueidentifier
        summary["guid_columns_left_out"] = guid_left_out
    if guid_kept:                                                  # GUID1: switch on, a model on silver or gold
        summary["guid_columns_as_text"] = guid_kept
    if images:                                                     # BIN2: only with the switch on and an image column
        summary["image_columns"] = _images.model_summary(images)
    if images_not_marked:                                          # SEC4c: KRUSGRAPH_BIN2_OWN, off by default
        summary["image_columns_not_marked"] = images_not_marked
    if flat:
        summary["flat_amounts"] = [{"table": t, "column": c, "header": h, "summarize_by": "none"} for (t, c), h in flat.items()]
    if dup.keys() & names:                                         # n150: only when the rows showed one
        summary["keys_not_unique"] = [{"table": t, "columns": list(k["columns"]), "rows": k["rows"], "distinct": k["distinct"],
                                       "nulls": k["nulls"]} for t, k in dup.items() if t in names]
    if changed:                                                    # LFD3
        summary["changes"] = changed["summary"]
    if roles:                                                      # BL43: opt-in row-level security from BL17's drafts
        _add_roles(original, validation, roles, parts, summary)
    return {"parts": parts, "summary": summary}


CHANGE_FORMATS = {"count": WHOLE, "distinct_count": WHOLE, "ratio": DECIMAL}


def change_dax(measure: dict, column_of, measure_of) -> str:
    """LFD3: the DAX of an add_measure change's canonical `measure`, built from its form and nothing else: count is
    COUNTROWS('t'), distinct_count DISTINCTCOUNT('t'[c]), sum SUM('t'[c]), a measure by name [name], and ratio
    DIVIDE(numerator, denominator), which gives BLANK where the denominator is 0. `column_of(table, column)` and
    `measure_of(name)` give the model's own spelling, or raise LookupError with the reason."""
    if "measure" in measure:
        return "[" + _dax_column(measure_of(measure["measure"])) + "]"
    form = measure["form"]
    if form == "ratio":
        return f"DIVIDE({change_dax(measure['numerator'], column_of, measure_of)}, {change_dax(measure['denominator'], column_of, measure_of)})"
    if form == "count":
        return f"COUNTROWS({_dax_table(column_of(measure['table'], None))})"
    table = column_of(measure["table"], None)
    ref = f"{_dax_table(table)}[{_dax_column(column_of(measure['table'], measure['column']))}]"
    return f"DISTINCTCOUNT({ref})" if form == "distinct_count" else f"SUM({ref})"


def _home(measure: dict, by_name: dict) -> str | None:
    """The table a change's measure sits on: the first table its form names, else that of the first measure it reads."""
    if "measure" in measure:
        m = by_name.get(measure["measure"].casefold())
        return m["table"] if m else None
    if measure["form"] == "ratio":
        for part in ("numerator", "denominator"):
            if "measure" not in measure[part]:
                return measure[part]["table"]
        return _home(measure["numerator"], by_name) or _home(measure["denominator"], by_name)
    return measure["table"]


def _said_measure(measure: dict) -> str:
    if "measure" in measure:
        return f"the measure {measure['measure']}"
    if measure["form"] == "ratio":
        return f"{_said_measure(measure['numerator'])} divided by {_said_measure(measure['denominator'])}"
    if measure["form"] == "count":
        return f"the number of {measure['table']} rows"
    return f"{'the number of distinct values of' if measure['form'] == 'distinct_count' else 'the sum of'} {measure['table']}.{measure['column']}"


def _change_measures(applied: dict, chosen, measures: list[dict], reads: str) -> dict:
    """LFD3: one measure per add_measure change of the list, in its order (a later one may read an earlier one), and per
    change of the list what it does in this model."""
    tables = {t.name: t for t in chosen}
    by_name = {m["name"].casefold(): m for m in measures}
    taken = set(by_name) | {t.name.casefold() for t in chosen} | {c.name.casefold() for t in chosen for c in t.columns}
    added, summary = [], []

    def column_of(table: str, column: str | None) -> str:
        t = tables.get(table) or next((x for x in tables.values() if x.name.casefold() == table.casefold()), None)
        if t is None:
            raise LookupError(f"{table} is not a table of this model")
        if column is None:
            return t.name
        c = next((x.name for x in t.columns if x.name == column), None) or next((x.name for x in t.columns if x.name.casefold() == column.casefold()), None)
        if c is None:
            raise LookupError(f"{t.name} in this model has no column {column}")
        return c

    def measure_of(name: str) -> str:
        m = by_name.get(name.casefold())
        if m is None:
            raise LookupError(f"this model has no measure {name}")
        return m["name"]
    for x in applied["changes"]:
        if x["type"] != "add_measure":
            said = {"filter_rows": "drafted in the silver notebook, which leaves the rows out of the silver tables and so out of the gold "
                                   "views; " + ("this model reads " + reads + ", so they are not in it" if reads != "source" else
                                                "this model reads the source tables, where the rows stay: build it on gold "
                                                "(draft_on_gold) to leave them out"),
                    "add_column": "drafted in the gold views, which carry the column" + (
                        "; this model reads them" if reads == "gold" else f"; this model reads {reads} and does not have it"),
                    "add_link": "in the plan as a relationship, which the model relates on like any other"}[x["type"]]
            summary.append({"id": x["id"], "type": x["type"], "said": said})
            continue
        c = x["change"]
        try:
            if c["name"].casefold() in taken:
                raise LookupError(f"this model already has a measure, table or column named {c['name']}")
            home = _home(c["measure"], by_name)
            if home is None:
                raise LookupError("the measure it reads is not in this model")
            home = column_of(home, None)
            expr = change_dax(c["measure"], column_of, measure_of)
        except LookupError as e:
            summary.append({"id": x["id"], "type": "add_measure", "name": c["name"], "not_added": str(e),
                            "said": f"the measure {c['name']} is not added: {e}"})
            continue
        form = c["measure"].get("form", "ratio")
        fmt = CHANGE_FORMATS.get(form) or number_format(data_type(next(
            (col.data_type for col in tables[home].columns if col.name.casefold() == c["measure"]["column"].casefold()), "")))
        why = f"{_said_measure(c['measure'])} ({form}, from the change contract)"
        m = {"table": home, "name": c["name"], "expression": expr, "format": fmt, "why": why, "change": x["id"],
             "said": f"Added by change {x['id']} (add_measure): {why}"}
        added.append(m)
        by_name[c["name"].casefold()] = m
        taken.add(c["name"].casefold())
        summary.append({"id": x["id"], "type": "add_measure", "name": c["name"], "table": home, "expression": expr,
                        "said": f"the measure {tmdl_name(c['name'])} on {home} = {expr}"})
    return {"measures": added, "summary": summary}


def _add_roles(plan: Plan, validation: dict | None, columns: list[str], parts: dict[str, str], summary: dict) -> None:
    """BL43: BL17's role drafts for `columns`, added to a finished definition when every table a role filters is in it."""
    from . import security_roles as sr
    in_model = {path.rsplit("/", 1)[-1][:-len(".tmdl")] for path in parts if path.startswith("definition/tables/")}
    added, not_added = [], []
    for column in columns:
        try:
            d = sr.draft(plan, column, validation)
        except (KeyError, ValueError) as e:
            not_added.append({"column": column, "why": f"no role is proposed on {column} ({e})"})
            continue
        tables = [t for t, _c in d["reach"]["direct"]]
        missing = [t for t in tables if tmdl_name(t).strip("'") not in in_model and t not in in_model]
        if missing:
            not_added.append({"column": column, "why": f"its tables {', '.join(missing)} are not in this model"})
            continue
        parts.update(d["parts"])
        added.append({"name": d["name"], "column": d["column"], "tables": tables,
                      "not_reached": [t for t, *_ in d["reach"].get("not_reached", [])]})
    if added:
        model = parts["definition/model.tmdl"].rstrip("\n").split("\n")
        ref = f"ref table {tmdl_name(sr.MAP_TABLE)}"
        if ref not in model:
            last = max(i for i, line in enumerate(model) if line.startswith("ref table "))
            model.insert(last + 1, ref)
        parts["definition/model.tmdl"] = "\n".join(model) + "\n"
    summary["security_roles"] = {"added": added, "not_added": not_added, "map_table": sr.MAP_TABLE, "fill_in": sr.FILL_IN,
                        "written": False}
