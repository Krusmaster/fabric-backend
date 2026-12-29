"""Declared rules as a file: terms, KPI definitions and rules written by someone who can read the SAP system, counted
against the rows (rules P1 and up; 2026-12-11, round SR5).

Layers 5 and 6 of "SAP business rules: where they live and what Krusgraph checks" (/docs/concepts/sap-business-rules):
what stands in ABAP code and SAP BW only someone with access to the SAP system can read. Krusgraph does not read code
and does not parse BW; it takes what such a person writes down, marks every entry as declared by a rules file, and
counts what can be counted. Nothing is guessed and nothing is accepted on its own: a term becomes a description marked
as declared, a KPI becomes a measure only after its check, and a rule is counted and reported back as held, did not
hold (with the number of rows) or could not be counted (with the reason).

THE FORMAT IS PROVISIONAL. FORMAT and VERSION 0 are a first shape, made before any real example was seen; it will
change once one has been (the docs page says so). One JSON object:

    {"format": "krusgraph-declared-rules", "version": 0,
     "written_by": "a role, never a person's name (e.g. 'SAP team')",
     "terms": [{"table": "VBAK", "column": "AUART", "text": "Order type", "language": "E"}],
     "kpis":  [{"id": "K1", "name": "Order value", "table": "VBAK", "column": "NETWR", "aggregate": "sum",
                "per": "VBAP"}],                                    # per: optional, the table the KPI is counted over
     "rules": [{"id": "P1", "text": "...", "form": "always", "table": "VBAK", "column": "AUART", "values": ["TA"]},
               {"id": "P2", "form": "never", "table": "VBAP", "column": "PSTYV", "values": ["ZZZ"]},
               {"id": "P3", "form": "follows", "table": "VBAP",
                "if": {"column": "PSTYV", "values": ["TANN"]}, "then": {"column": "NETWR", "values": ["0", "0.00"]}}]}

Tables are named as SAP names them (VBAK) or as the plan does (sap_vbak). The rule forms are closed, as for the
customizing rules (sap_terms.py, C3): `always` (every row has a value in the column, or one of `values`), `never` (no
row has one of `values`), `follows` (rows that meet `if` meet `then`, on one table). Anything else is "could not be
counted", with the reason. No free-text rule language.

    load(source)                    -> the file as a dict (a path, JSON text or a dict); FileError when it cannot be read
    check(plan, rows, rules)        -> the deviation report (plan.declared_rules after apply)
    apply(plan, rows, rules)        -> plan with plan.declared_rules set; the drafts read it
    deviations(report)              -> held / did not hold / could not be counted, the answer that goes back
"""
from __future__ import annotations

import json
from pathlib import Path

from .dialects import DATABRICKS, of as dialect_of

FORMAT = "krusgraph-declared-rules"
VERSION = 0
RULE = "declared rules file"
PROVENANCE = "declared by a rules file, not counted"
STATUS = ("provisional format (version 0), made before a real example was seen; every entry is declared by whoever wrote "
          "the file: rules are counted on the rows, KPIs checked before they become measures, terms shown as declared")
FORMS = ("always", "never", "follows")
AGGREGATES = {"sum": "SUM", "count": "COUNTROWS", "distinct_count": "DISTINCTCOUNT", "average": "AVERAGE", "min": "MIN", "max": "MAX"}
EXAMPLES = 5
LIMIT = 200                                     # at most this many rules, KPIs and terms each in one file


class FileError(ValueError):
    """The rules file cannot be read: not JSON, not this format, a newer version, or a list that is not a list."""


def load(source) -> dict:
    if isinstance(source, dict):
        data = source
    else:
        text = str(source)
        if not text.lstrip().startswith("{"):
            text = Path(text).read_text(encoding="utf-8")
        try:
            data = json.loads(text)
        except json.JSONDecodeError as e:
            raise FileError(f"the rules file is not JSON ({e.msg} at line {e.lineno})") from None
    if data.get("format") != FORMAT:
        raise FileError(f"the rules file says format {data.get('format')!r}; this reader takes {FORMAT!r}")
    if not isinstance(data.get("version"), int) or data["version"] > VERSION:
        raise FileError(f"the rules file is version {data.get('version')!r}; this reader takes version {VERSION} (provisional)")
    for part in ("terms", "kpis", "rules"):
        if not isinstance(data.get(part, []), list):
            raise FileError(f"{part} must be a list")
        if len(data.get(part, [])) > LIMIT:
            raise FileError(f"{part} holds {len(data[part])} entries; at most {LIMIT} in one file")
    return data


def _table(plan, name: str):
    from .sap_pack import table_name
    want = str(name or "")
    for t in plan.schema:
        if t.name.lower() == want.lower():
            return t
    for t in plan.schema:
        if table_name(t.name) == table_name(want):
            return t
    return None


def _column(table, name: str) -> str | None:
    for c in table.column_names:
        if c.lower() == str(name or "").lower():
            return c
    return None


def _in(values) -> str:
    return "(" + ", ".join("'" + str(v).replace("'", "''") + "'" for v in values) + ")"


def _has(expr: str) -> str:
    return f"{expr} IS NOT NULL AND TRIM({expr}) <> ''"


def _where(form: str, rule: dict, col, then_col=None) -> str | None:
    """The condition a row that does NOT hold meets; col/then_col are quoted column expressions."""
    vals = rule.get("values")
    if form == "always":
        return f"NOT ({_has(col)} AND {col} IN {_in(vals)})" if vals else f"NOT ({_has(col)})"
    if form == "never":
        return f"{col} IN {_in(vals)}"
    if form == "follows":
        cond, then = rule["if"], rule["then"]
        meets = f"{col} IN {_in(cond['values'])}" if cond.get("values") else _has(col)
        holds = f"{then_col} IN {_in(then['values'])}" if then.get("values") else _has(then_col)
        return f"{meets} AND NOT ({holds} AND {then_col} IS NOT NULL)"
    return None


def _why_not(plan, rule: dict):
    """(table, column, then column) or the reason the rule cannot be counted."""
    form = rule.get("form")
    if form not in FORMS:
        return f"the form {form!r} is not one of {', '.join(FORMS)}"
    t = _table(plan, rule.get("table"))
    if t is None:
        return f"the table {rule.get('table')!r} has not landed"
    first = (rule.get("if") or {}).get("column") if form == "follows" else rule.get("column")
    col = _column(t, first)
    if col is None:
        return f"{t.name} has no column {first!r}"
    then_col = None
    if form == "follows":
        if not isinstance(rule.get("then"), dict) or not rule["then"].get("column"):
            return "a follows rule needs if and then, each with a column"
        then_col = _column(t, rule["then"]["column"])
        if then_col is None:
            return f"{t.name} has no column {rule['then']['column']!r}"
    if form == "never" and not rule.get("values"):
        return "a never rule needs values"
    return t, col, then_col


def check(plan, rows, rules: dict) -> dict:
    """Every entry of the file checked against the plan and, where it can be, counted on the rows through `rows(sql)`."""
    rules = load(rules)
    d = dialect_of(rows)
    sch = plan.schema.schema
    report = {"rule": RULE, "provenance": PROVENANCE, "status": STATUS, "format": FORMAT, "version": rules["version"],
              "written_by": str(rules.get("written_by") or "")[:80], "terms": [], "kpis": [], "rules": [], "contract": []}
    for i, r in enumerate(rules.get("rules", []), 1):
        rid = str(r.get("id") or f"P{i}")
        entry = {"id": rid, "form": r.get("form"), "text": str(r.get("text") or "")[:300], "table": r.get("table")}
        got = _why_not(plan, r)
        if isinstance(got, str):
            report["rules"].append({**entry, "result": "could not be counted", "why": got})
            continue
        t, col, then_col = got
        bad = _where(r["form"], r, d.quote(col), d.quote(then_col) if then_col else None)
        try:
            n = int(list(rows(f"SELECT COUNT(*) AS n FROM {d.table(sch, t.name)}"))[0]["n"] or 0)
            m = int(list(rows(f"SELECT COUNT(*) AS n FROM {d.table(sch, t.name)} WHERE {bad}"))[0]["n"] or 0)
        except Exception as e:  # noqa: BLE001 - one rule that cannot be counted is said, not raised
            report["rules"].append({**entry, "table": t.name, "result": "could not be counted",
                                    "why": f"the count failed ({type(e).__name__})"})
            continue
        entry.update(table=t.name, rows=n, did_not_hold=m, result="held" if m == 0 else "did not hold",
                     said=(f"held for all {n} row(s) of {t.name}" if m == 0 else f"did not hold for {m} of {n} row(s) of {t.name}"))
        report["rules"].append(entry)
        D = DATABRICKS
        report["contract"].append({
            "table": t.name, "id": f"p-{rid}", "dimension": "validity", "name": f"{rid}: {entry['text'] or r['form']}",
            "description": f"Rows of {t.name} that do not follow {rid} ({r['form']}), {PROVENANCE}.", "counted": m,
            "sql": f"SELECT COUNT(*) AS n FROM {D.table(sch, t.name)} WHERE "
                   + _where(r["form"], r, D.quote(col), D.quote(then_col) if then_col else None)})
    for i, k in enumerate(rules.get("kpis", []), 1):
        report["kpis"].append(_kpi(plan, k, f"K{i}"))
    for x in rules.get("terms", []):
        t = _table(plan, x.get("table"))
        col = _column(t, x.get("column")) if t is not None else None
        text = str(x.get("text") or "").strip()[:200]
        report["terms"].append({"table": t.name if t is not None else x.get("table"), "column": col or x.get("column"),
                                "text": text, "language": str(x.get("language") or ""),
                                "applied": bool(col and text),
                                **({} if col and text else {"why": "no text" if not text else "the table or column has not landed"})})
    report["summary"] = _summary(report)
    return report


def _kpi(plan, k: dict, default_id: str) -> dict:
    from . import amounts
    kid, agg = str(k.get("id") or default_id), str(k.get("aggregate") or "").lower()
    out = {"id": kid, "name": str(k.get("name") or kid)[:120], "table": k.get("table"), "column": k.get("column"),
           "aggregate": agg}
    if agg not in AGGREGATES:
        return {**out, "measure": False, "why": f"the aggregate {agg!r} is not one of {', '.join(AGGREGATES)}"}
    t = _table(plan, k.get("table"))
    if t is None:
        return {**out, "measure": False, "why": f"the table {k.get('table')!r} has not landed"}
    col = _column(t, k.get("column")) if agg != "count" else None
    if agg != "count" and col is None:
        return {**out, "table": t.name, "measure": False, "why": f"{t.name} has no column {k.get('column')!r}"}
    out.update(table=t.name, column=col)
    if col is not None:                                       # OSSIE2: the column's own type decides what DAX takes
        from .dax_types import problem
        if (why := problem(AGGREGATES[agg], next(c.data_type for c in t.columns if c.name == col))):
            return {**out, "measure": False, "why": f"{t.name}.{col}: {why}"}
    per = k.get("per")
    if per:
        p = _table(plan, per)
        if p is None:
            return {**out, "measure": False, "why": f"the table it is counted over, {per!r}, has not landed"}
        linked = any({r.source, r.target} == {p.name, t.name} for r in plan.relationships)
        if p.name != t.name and not linked:
            return {**out, "measure": False, "why": f"no link in the plan between {p.name} and {t.name}"}
        heads = {(f["header"], f["line"]) for f in amounts.header_amounts(plan) if col in f["amount_columns"]}
        if agg == "sum" and (t.name, p.name) in heads:
            return {**out, "measure": False,
                    "why": f"{t.name}.{col} is an amount at the level of {t.name}; summed over {p.name} rows it would count "
                           f"each {t.name} row once per {p.name} row"}
    dax_t = "'" + t.name.replace("'", "''") + "'"
    expr = f"COUNTROWS({dax_t})" if agg == "count" else f"{AGGREGATES[agg]}({dax_t}[{col.replace(']', ']]')}])"
    return {**out, "measure": True, "expression": expr, "why": f"checked: the table and column have landed; {PROVENANCE}"}


def _summary(r: dict) -> list[str]:
    out = []
    for x in r["rules"]:
        out.append(f"{x['id']}: {x.get('said') or 'could not be counted: ' + x['why']}")
    for k in r["kpis"]:
        out.append(f"{k['id']} ({k['name']}): " + ("becomes a measure" if k["measure"] else "not a measure: " + k["why"]))
    applied = sum(1 for x in r["terms"] if x["applied"])
    if r["terms"]:
        out.append(f"terms: {applied} of {len(r['terms'])} applied as descriptions marked as declared")
    return out


def apply(plan, rows, rules) -> object:
    plan.declared_rules = check(plan, rows, rules)
    return plan


def deviations(report: dict) -> dict:
    """What goes back to whoever wrote the file: held, did not hold (with the number of rows), could not be counted
    (with the reason), and the KPIs and terms that could not be used."""
    rs = report.get("rules") or []
    return {"format": FORMAT, "version": report.get("version"),
            "held": [{"id": x["id"], "rows": x["rows"]} for x in rs if x["result"] == "held"],
            "did_not_hold": [{"id": x["id"], "rows": x["rows"], "did_not_hold": x["did_not_hold"]} for x in rs if x["result"] == "did not hold"],
            "could_not_be_counted": [{"id": x["id"], "why": x["why"]} for x in rs if x["result"] == "could not be counted"],
            "kpis_not_measures": [{"id": k["id"], "why": k["why"]} for k in report.get("kpis") or [] if not k["measure"]],
            "terms_not_applied": [{"table": x["table"], "column": x["column"], "why": x["why"]}
                                  for x in report.get("terms") or [] if not x["applied"]]}


def text(report: dict | None, table: str, column: str) -> str | None:
    for x in (report or {}).get("terms") or []:
        if x["applied"] and x["table"] == table and x["column"] == column:
            return x["text"]
    return None


def measures(report: dict | None, tables: set[str], taken: set[str]) -> list[dict]:
    """The KPIs that passed their check, as measures for the semantic model draft, on the model's tables."""
    out = []
    for k in (report or {}).get("kpis") or []:
        if not k["measure"] or k["table"] not in tables:
            continue
        name = k["name"] if k["name"].lower() not in taken else f"{k['name']} ({k['id']})"
        taken.add(name.lower())
        out.append({"table": k["table"], "column": k["column"], "name": name, "expression": k["expression"],
                    "format": "#,0.00" if k["aggregate"] in ("sum", "average", "min", "max") else "0",
                    "said": f"KPI {k['id']}, {PROVENANCE}; checked before it became a measure ({RULE})",
                    "why": f"KPI {k['id']} from a declared rules file ({PROVENANCE}); its table and column have landed and it "
                           "does not sum an amount over rows of a lower level"})
    return out
