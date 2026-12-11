"""Round HL1 (11 December 2026, backlog P-30 step 1): a Direct Lake semantic model and a one-page report on the health
table, per data product, in the customer's own workspace.

P-30 asks for something like Fabric Capacity Metrics for Krusgraph: per data product, the rules `validate_plan` proved,
day by day. Step 1 (this module) is the model and the report; listing them as an app and packaging them are step 2.

What is read: only `krusgraph.health` (`krusgraph_health` on a lakehouse without schemas), the table the pipeline's
check notebook and the daily rules notebook append to (docs/HEALTH.md, sections 1 and 6). Its columns are names, rules,
statuses and counts; this model takes a fixed list of them (COLUMNS) and nothing else, so a column added to the table
later never reaches the model by accident, and no column that looks like personal data by its name can be in it (the
tests check every column with privacy.classify).

No row value is written into the definition. The only literals are Krusgraph's own words for the table's checks and
statuses (`proven`, `pass`, `fail`, `orphans:`, `level:`, `join_sums`) and the data product's plan id (`plan-<hex>`, the
id Krusgraph computes from the plan, checked against health.PLAN_ID), which selects one data product's rows.

Measures (one table, `health`), each on the latest check run in the filter context, so the same measure is the
latest value on a card and the value of each run on a chart over `checked_at`:

  Rules holding                   proven rules with status pass
  Rules broken                    proven rules with status fail
  Rules checked                   proven rules
  Orphan rows                     the counts of the proven `orphans:` rules (rows without their row in the target)
  Doubled totals                  proven `level:` rules that fail: a header amount that no longer holds one value per
                                  header, so a sum over its line rows would count it more than once
  Gold sums that differ           the pipeline check's `join_sums` count (amount columns whose SUM changed in a join)
  Last check                      the latest `checked_at` of the proven rules
  Change since previous check     Rules holding now minus Rules holding in the run before; blank on the first run

The report (one page) draws: cards for Rules holding, Rules broken, Doubled totals and Last check; a line chart of
Rules holding by check run; a bar chart of Orphan rows by relationship (the rule's `object`); a card of the change
since the previous check. It is written in PBIR like create_report's page (report.py), with the same theme.

Status: unit-tested (tests/test_hl1_health_model.py). Built, not run in Fabric: no model or report from this module has
been created in a workspace, and the health table itself has not been written in Fabric yet (backlog P-01).
"""
from __future__ import annotations

import datetime as _dt
import json
import re

from . import health as _health
from . import report as _report
from . import semantic_model as _sm

TABLE = "health"                     # the model's table name, whatever the lakehouse calls it
PAGE = "Health"

# (column in the health table, TMDL dataType, shown in the model). schema_fingerprint is left out: nothing here uses it.
COLUMNS = (("run_id", "string"), ("checked_at", "dateTime"), ("plan_id", "string"), ("check", "string"),
           ("object", "string"), ("rule", "string"), ("status", "string"), ("count", "int64"), ("baseline", "int64"))

# Every string literal a measure may hold, besides the plan id (the tests hold the definition to this list).
WORDS = ("proven", "pass", "fail", "orphans:", "level:", "join_sums")

_LINE = re.compile(r"[\r\n\t]+")


def check_plan_id(plan_id: str) -> str:
    """The plan id as health.PLAN_ID allows it (plan-<hex>); anything else is refused, so it is safe in DAX."""
    p = (plan_id or "").strip()
    if not _health.PLAN_ID.match(p):
        raise ValueError("plan_id: the data product's plan id, plan-<hex> (create_pipeline's answer, health.plan_id)")
    return p


def _col(c: str) -> str:
    return f"'{TABLE}'[{c}]"


def measures(plan_id: str) -> list[dict]:
    """The model's measures: name, DAX, formatString and a one-line description. Each filters on the plan id."""
    plan = f'{_col("plan_id")} = "{check_plan_id(plan_id)}"'
    proven = f'{_col("check")} = "proven"'
    last = f"VAR _last = CALCULATE(MAX({_col('checked_at')}), {proven}, {plan})"

    def latest(filters: str, what: str = f"COUNTROWS('{TABLE}')") -> str:
        return f"{last} RETURN CALCULATE({what}, {proven}, {plan}, {_col('checked_at')} = _last{filters})"
    holding_at = (lambda at: f"CALCULATE(COUNTROWS('{TABLE}'), {proven}, {plan}, {_col('status')} = \"pass\", "
                             f"{_col('checked_at')} = {at})")
    sums_last = f"VAR _last = CALCULATE(MAX({_col('checked_at')}), {_col('check')} = \"join_sums\", {plan})"
    return [
        {"name": "Rules holding", "format": _sm.WHOLE, "kind": "count",
         "expression": latest(f', {_col("status")} = "pass"'),
         "said": "Proven rules that held in the latest check run in view"},
        {"name": "Rules broken", "format": _sm.WHOLE, "kind": "count",
         "expression": latest(f', {_col("status")} = "fail"'),
         "said": "Proven rules that failed in the latest check run in view"},
        {"name": "Rules checked", "format": _sm.WHOLE, "kind": "count",
         "expression": latest(""),
         "said": "Proven rules checked in the latest check run in view"},
        {"name": "Orphan rows", "format": _sm.WHOLE, "kind": "count",
         "expression": latest(f', LEFT({_col("rule")}, 8) = "orphans:"', f"SUM({_col('count')})"),
         "said": "Rows without their row in the target, summed over the proven orphans rules of the latest check run in view"},
        {"name": "Doubled totals", "format": _sm.WHOLE, "kind": "count",
         "expression": latest(f', LEFT({_col("rule")}, 6) = "level:", {_col("status")} = "fail"'),
         "said": "Header amounts that no longer hold one value per header in the latest check run, so a sum over the line rows would count them more than once"},
        {"name": "Gold sums that differ", "format": _sm.WHOLE, "kind": "count",
         "expression": f"{sums_last} RETURN CALCULATE(SUM({_col('count')}), {_col('check')} = \"join_sums\", {plan}, {_col('checked_at')} = _last)",
         "said": "Amount columns whose sum changed in a gold view's join, in the pipeline check's latest run in view"},
        {"name": "Last check", "format": "yyyy-mm-dd hh:nn", "kind": "time",
         "expression": f"CALCULATE(MAX({_col('checked_at')}), {proven}, {plan})",
         "said": "The time (UTC) of the latest check run of the proven rules in view"},
        {"name": "Change since previous check", "format": "+#,0;-#,0;0", "kind": "count",
         "expression": (f"{last} VAR _prev = CALCULATE(MAX({_col('checked_at')}), {proven}, {plan}, {_col('checked_at')} < _last) "
                        f"RETURN IF(ISBLANK(_prev), BLANK(), {holding_at('_last')} - {holding_at('_prev')})"),
         "said": "Rules holding in the latest check run minus the run before it; blank on the first run"},
    ]


def _one_line(text: str) -> str:
    return _LINE.sub(" ", str(text or "")).strip()


def table_ref(schemas_enabled: bool) -> tuple[str | None, str]:
    """(schemaName or None, entityName) of the health table in the lakehouse."""
    parts = _health.table_parts(bool(schemas_enabled))
    return parts[0], parts[1]


def draft(info: dict, name: str, product: str, plan_id: str) -> dict:
    """{"parts": {path: TMDL}, "summary": {...}} of the Direct Lake model on the health table. `info`: sql_endpoint,
    sql_db (or item_name), schemas_enabled (as server._source_inputs gives them)."""
    plan_id = check_plan_id(plan_id)
    product = _one_line(product) or plan_id
    schema, entity = table_ref(info.get("schemas_enabled", True))
    endpoint = info.get("sql_endpoint") or "<sql analytics endpoint host>"
    database = info.get("sql_db") or info.get("item_name") or "<lakehouse name>"
    parts: dict[str, str] = {}
    parts["definition/database.tmdl"] = f"database\n\tcompatibilityLevel: {_sm.COMPATIBILITY_LEVEL}\n"
    parts["definition/model.tmdl"] = "\n".join([
        "model Model", "\tculture: en-US", "\tdefaultPowerBIDataSourceVersion: powerBI_V3", "\tsourceQueryCulture: en-US",
        "\tdataAccessOptions", "\t\tlegacyRedirects", "\t\treturnErrorValuesAsNull", "",
        f'annotation PBI_QueryOrder = ["{_sm.EXPRESSION}"]', "", "annotation __PBI_TimeIntelligenceEnabled = 0", "",
        f"annotation Krusgraph_HealthOf = {product}", "", f"annotation Krusgraph_PlanId = {plan_id}", "",
        f"ref table {TABLE}"]) + "\n"
    parts["definition/expressions.tmdl"] = "\n".join([
        f"expression {_sm.EXPRESSION} =", "\t\tlet", f"\t\t    database = Sql.Database({_sm._m_text(endpoint)}, {_sm._m_text(database)})",
        "\t\tin", "\t\t    database", f"\tlineageTag: {_sm._tag(name, 'expression')}", "",
        "\tannotation PBI_IncludeFutureArtifacts = False", ""])
    lines = [f"table {TABLE}", f"\tlineageTag: {_sm._tag(name, 'table', TABLE)}",
             f"\tsourceLineageTag: [{schema or 'dbo'}].[{entity}]", ""]
    ms = measures(plan_id)
    for m in ms:
        lines += [f"\t/// {m['said']}.", f"\tmeasure {_sm.tmdl_name(m['name'])} = {m['expression']}",
                  f"\t\tformatString: {m['format']}", f"\t\tlineageTag: {_sm._tag(name, 'measure', TABLE, m['name'])}", ""]
    for col, dt in COLUMNS:
        lines += [f"\tcolumn {_sm.tmdl_name(col)}", f"\t\tdataType: {dt}"]
        if dt == "dateTime":
            lines.append("\t\tformatString: yyyy-mm-dd hh:nn")
        elif dt == "int64":
            lines.append("\t\tformatString: 0")
        if col in ("run_id", "plan_id", "baseline"):
            lines.append("\t\tisHidden")
        lines += [f"\t\tlineageTag: {_sm._tag(name, 'column', TABLE, col)}", f"\t\tsourceLineageTag: {col}",
                  "\t\tsummarizeBy: none", f"\t\tsourceColumn: {col}", "", "\t\tannotation SummarizationSetBy = Automatic", ""]
    lines += [f"\tpartition {TABLE} = entity", "\t\tmode: directLake", "\t\tsource", f"\t\t\tentityName: {entity}"]
    if schema:
        lines.append(f"\t\t\tschemaName: {schema}")
    lines += [f"\t\t\texpressionSource: {_sm.EXPRESSION}", "", "\tannotation PBI_ResultType = Table", "",
              "\tannotation Krusgraph_Role = health", ""]
    parts[f"definition/tables/{TABLE}.tmdl"] = "\n".join(lines)
    parts["definition.pbism"] = ('{\n  "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/semanticModel/'
                                 'definitionProperties/1.0.0/schema.json",\n  "version": "4.2",\n  "settings": {}\n}\n')
    assert all(_sm.has_object(t) for p, t in parts.items() if p.endswith(".tmdl"))
    table = ".".join(x for x in (schema, entity) if x)
    return {"parts": parts,
            "summary": {"product": product, "plan_id": plan_id, "reads": table, "columns": [c for c, _ in COLUMNS],
                        "measures": [{"name": m["name"], "means": m["said"]} for m in ms],
                        "storage": "Direct Lake on the SQL analytics endpoint, like create_semantic_model's models",
                        "no_row_values": "The definition holds column names, measures and the plan id; no value from the rows."}}


# ------------------------------------------------------------------ the report's page --------------------------------

def _model_for_format(ms: list[dict]) -> dict:
    """The minimal model report._visual_json reads for a measure's number format."""
    return {"tables": {TABLE: {"columns": {c: {"data_type": dt} for c, dt in COLUMNS},
                               "measures": {m["name"]: {"format_string": m["format"]} for m in ms}}}}


def _measure(m: dict) -> dict:
    return {"table": TABLE, "measure": m["name"], "kind": m["kind"], "expression": m["expression"]}


def page_visuals(plan_id: str, product: str) -> list[dict]:
    """The page's visuals in report._visual_json's shape, top to bottom, with their positions."""
    by = {m["name"]: m for m in measures(plan_id)}
    M, G, W, H = _report.MARGIN, _report.GAP, _report.PAGE_W, _report.PAGE_H
    inner = W - 2 * M
    title_h, card_h, foot_h = _report.TITLE_H, _report.CARD_H, _report.FOOT_H
    cards = ["Rules holding", "Rules broken", "Doubled totals", "Change since previous check", "Last check"]
    card_titles = {"Rules holding": "Rules holding", "Rules broken": "Rules broken", "Doubled totals": "Doubled totals",
                   "Change since previous check": "Change", "Last check": "Last check (UTC)"}
    out = [{"type": "title", "text": f"{PAGE} · {product}", "title": f"{PAGE} · {product}", "fields": ["title"],
            "pos": {"x": M, "y": M, "width": inner, "height": title_h}}]
    y = M + title_h + G
    w = (inner - G * (len(cards) - 1)) / len(cards)
    for i, c in enumerate(cards):
        out.append({"type": "card", "title": card_titles[c], "measure": _measure(by[c]), "fields": [c],
                    "pos": {"x": M + i * (w + G), "y": y, "width": w, "height": card_h}})
    y += card_h + G
    chart_h = H - M - foot_h - G - y
    half = (inner - G) / 2
    out.append({"type": "lineChart", "title": "Rules holding by check run", "measure": _measure(by["Rules holding"]),
                "category": (TABLE, "checked_at"), "sort": "category", "fields": ["checked_at", "Rules holding"],
                "pos": {"x": M, "y": y, "width": half, "height": chart_h}})
    out.append({"type": "clusteredBarChart", "title": "Orphan rows by relationship", "measure": _measure(by["Orphan rows"]),
                "category": (TABLE, "object"), "sort": "measure", "fields": ["object", "Orphan rows"],
                "pos": {"x": M + half + G, "y": y, "width": half, "height": chart_h}})
    out.append({"type": "footnote", "text": "", "title": "Footnote", "fields": ["footnote"],
                "pos": {"x": M, "y": H - M - foot_h, "width": inner, "height": foot_h}})
    z = 0
    for v in out:
        z += 1000
        v["pos"] = {k: round(x, 2) for k, x in v["pos"].items()} | {"z": z, "tabOrder": z}
    return out


def report_parts(model_id: str, model_name: str, plan_id: str, product: str, created: str = "") -> dict:
    """{"parts": {path: text}, "visuals": [...]} of the one-page PBIR report bound to the model by id."""
    product = _one_line(product) or check_plan_id(plan_id)
    ms = measures(plan_id)
    model = _model_for_format(ms)
    created = created or _dt.datetime.now(_dt.timezone.utc).strftime("%-d %B %Y")
    page = _report._name(model_id, "page", PAGE)
    vs = page_visuals(plan_id, product)
    vs[-1]["text"] = (f"{created}. Created by Krusgraph on {model_name}: the proven rules of plan {plan_id}, "
                      "read from the health table (names, rules, statuses and counts).")
    S = _report.SCHEMA
    version = {"visual": "2.0.0", "page": "2.0.0", "report": "3.1.0"}
    parts = {"definition.pbir": {"$schema": S["pbir"], "version": "4.0",
                                 "datasetReference": {"byConnection": {"connectionString": f"semanticmodelid={model_id}"}}},
             "definition/version.json": {"$schema": S["version"], "version": "2.0.0"},
             "definition/report.json": {"$schema": S["report"],
                                        "themeCollection": {"customTheme": {"name": _report.THEME_FILE, "reportVersionAtImport": version,
                                                                            "type": "RegisteredResources"}},
                                        "resourcePackages": [{"name": "RegisteredResources", "type": "RegisteredResources",
                                                              "items": [{"name": _report.THEME_FILE, "path": _report.THEME_FILE,
                                                                         "type": "CustomTheme"}]}]},
             f"StaticResources/RegisteredResources/{_report.THEME_FILE}": _report.THEME,
             "definition/pages/pages.json": {"$schema": S["pages"], "pageOrder": [page], "activePageName": page},
             f"definition/pages/{page}/page.json": {"$schema": S["page"], "name": page, "displayName": PAGE,
                                                    "displayOption": "FitToPage", "height": _report.PAGE_H, "width": _report.PAGE_W}}
    listed = []
    for v in vs:
        name = _report._name(model_id, page, v["type"], *v["fields"])
        parts[f"definition/pages/{page}/visuals/{name}/visual.json"] = _report._visual_json(v, name, v["pos"], model)
        listed.append({"type": v["type"] if v["type"] not in ("title", "footnote") else "textbox", "title": v.get("text") or v["title"],
                       "fields": v["fields"] if v["type"] not in ("title", "footnote") else [], "name": name,
                       "position": {k: v["pos"][k] for k in ("x", "y", "width", "height")}})
    return {"parts": {k: json.dumps(val, indent=2) for k, val in parts.items()}, "visuals": listed}


def names(name: str) -> dict:
    """The items' display names from the call's base name."""
    return {"model": f"{name}_health", "report": f"{name}_health_report"}


MODEL_DESCRIPTION = "Krusgraph health of {product} ({plan_id}): the proven rules day by day, from the health table"
STATUS = ("Built, not run in Fabric: unit-tested (the TMDL, the report's PBIR parts and the REST calls mocked). No health "
          "model or report has been created in a workspace yet, and the health table itself has not been written in Fabric "
          "(backlog P-01).")
