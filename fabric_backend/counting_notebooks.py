"""VALUE2 (2 January 2027): three notebooks that only count, each behind its own operator switch, off by default.

| Switch | Question | Module | Reads |
|---|---|---|---|
| KRUSGRAPH_SUPPLIER_LEAD_TIMES | Do our suppliers deliver when they say? | lead_times.py | EKKO, EKPO, EKET, EKBE |
| KRUSGRAPH_STILL_STOCK | What lies still in the warehouse? | still_stock.py | MARD, MBEW, MATDOC or MKPF and MSEG (known to the pack only with KRUSGRAPH_SAP_MODULES) |
| KRUSGRAPH_INVOICE_PAIRS | Did we pay an invoice twice? | invoice_pairs.py | BSIK and BSAK, or RBKP; BKPF and LFA1 when they are there |

With a switch off nothing changes: analysis_plan has no part for that question and analysis_notebook_draft answers
that the analysis is planned, byte for byte as before. With it on:

    plan_parts(plan)                              what analysis_plan adds: one part per question whose switch is on
    draft(analysis, plan, info, output_schema)    analysis_notebook_draft's answer when `analysis` names one of them
                                                  and its switch is on; None otherwise, and the caller goes on as before

Each notebook holds its counting as one cell of plain Python (the `*_core.py` file, the text the tests run). No model is
trained and nothing is forecast. Krusgraph writes the notebook and runs nothing; the person runs it in Fabric. No new
tool and no changed tool description.
"""
from __future__ import annotations

import json
import os

from . import notebook as _nb
from .infer import PlanInputError

_ON = {"1", "true", "yes", "on"}
MARK = "krusgraph.analysis"
MAX_LINES = 2_000_000
CLIENT = ("MANDT", "RCLNT", "CLIENT")
RULE_WORDS = ("Fixed rules over table and column names, no AI. The notebook counts what the rows say; it forecasts nothing, "
              "and the person decides what to do.")


def on(switch: str, environ=None) -> bool:
    return (os.environ if environ is None else environ).get(switch, "").strip().lower() in _ON


def _modules():
    from . import invoice_pairs, lead_times, still_stock
    return (lead_times, still_stock, invoice_pairs)


def name(analysis) -> str:
    return "".join(ch for ch in str(analysis).upper() if ch.isalnum())


def plan_parts(plan) -> dict:
    """{part name: the part} for the questions whose switch is on; {} with all of them off."""
    return {m.KEY: m.plan_part(plan) for m in _modules() if on(m.SWITCH)}


def draft(analysis, plan, info: dict, output_schema: str = "krusgraph_analysis"):
    for m in _modules():
        if on(m.SWITCH) and name(analysis) in {name(n) for n in m.NAMES}:
            return m.draft(plan, info, output_schema)
    return None


# ------------------------------------------------------------------ what the three modules share ---------------------
def py(v) -> str:
    return json.dumps(v, ensure_ascii=False)


def params(p: dict) -> str:
    return "P = " + json.dumps(p, indent=4, ensure_ascii=False).replace(": null", ": None").replace(": true", ": True").replace(": false", ": False")


def sap_tables(plan, wanted: dict) -> dict:
    """{SAP table: the schema's table or None} by the SAP pack's names, for the names in `wanted`."""
    from . import analysis_plan as _ap
    names = _ap._pack_names(plan)
    by = {}
    for table in sorted(names):
        by.setdefault(_ap._norm(names[table]), table)
    return {k: by.get(_ap._norm(k)) for k in wanted}


def columns(plan, table, fields) -> dict:
    """{SAP field: the table's own column or None}; the client column under `client`."""
    from . import analysis_plan as _ap
    if not table:
        return {}
    out = {f: _ap._column(plan, table, [f]) for f in fields}
    out["client"] = next((c for c in (_ap._column(plan, table, [x]) for x in CLIENT) if c), None)
    return out


HELPERS = '''def q(*parts):
    return ".".join("`" + p.replace("`", "``") + "`" for p in parts)


def source(table):
    return q(SOURCE_SCHEMA, table) if SCHEMAS_ENABLED else q(table)


def read(role, where=""):
    """The rows of one table, each column under its SAP field name. One SELECT per table; nothing is joined in SQL, so no
    row is repeated by a join."""
    table, cols = P["tables"][role], P["columns"][role]
    picked = ", ".join(f"{q(c)} AS {q(f)}" for f, c in cols.items() if c)
    frame = spark.sql(f"SELECT {picked} FROM {source(table)}{where}")
    n = frame.count()
    if n > MAX_LINES:
        raise ValueError(f"{table}: {n} rows, more than MAX_LINES ({MAX_LINES}). Read fewer (one plant or company code, or from a "
                         "later date) or raise MAX_LINES if the driver has the memory. Nothing was counted.")
    return [r.asDict() for r in frame.collect()]


def show(rows, columns):
    print("  " + " | ".join(columns))
    for r in rows:
        print("  " + " | ".join("" if r.get(c) is None else (f"{r[c]:,.2f}".rstrip("0").rstrip(".") if isinstance(r[c], float) else str(r[c]))
                                 for c in columns))'''

WRITE = '''# Output: Delta tables in OUTPUT_SCHEMA, marked as written by this notebook (table property {mark}); a table of the
# same name without that mark is never replaced.
OWNER = {owner}


def ours_or_absent(name):
    if not spark.catalog.tableExists(name):
        return True
    props = {{r[0]: r[1] for r in spark.sql(f"SHOW TBLPROPERTIES {{name}}").collect()}}
    return props.get("{mark}") == OWNER


def write(table, rows, schema):
    name = q(OUTPUT_SCHEMA, table) if SCHEMAS_ENABLED else q(OUTPUT_SCHEMA + "_" + table)
    if not ours_or_absent(name):
        raise ValueError(f"{{name}} exists and was not written by this notebook; nothing was written. Choose another OUTPUT_SCHEMA.")
    if SCHEMAS_ENABLED:
        spark.sql(f"CREATE SCHEMA IF NOT EXISTS {{q(OUTPUT_SCHEMA)}}")
    spark.createDataFrame(rows, schema).write.format(TABLE_FORMAT).mode("overwrite").option("overwriteSchema", "true").saveAsTable(name)
    spark.sql(f"ALTER TABLE {{name}} SET TBLPROPERTIES ('{mark}' = '{{OWNER}}')")
    print(name, len(rows), "rows written")


def _f(v):
    return None if v is None else float(v)


def _s(v):
    return None if v is None else str(v)
'''


def head(s: dict) -> str:
    """The first lines of every parameter cell."""
    return "\n".join([
        f"SOURCE_SCHEMA = {py(s['source']['schema'])}        # where the tables are",
        f"SCHEMAS_ENABLED = {s['source']['schemas_enabled']}",
        "# Which table and column plays which part. Krusgraph filled this in by name; change a name that is wrong, and",
        "# write None where your table has no such column.",
        params({"tables": s["found"]["tables"], "columns": s["found"]["columns"]})])


def tail(s: dict) -> str:
    return "\n".join([
        "AS_OF = None                     # 'YYYY-MM-DD' to read the tables as of that day; None: today",
        f"MAX_LINES = {MAX_LINES}              # the counting is plain Python on the driver: stop above this many rows of a table",
        f"OUTPUT_SCHEMA = {py(s['output_schema'])}   # the result tables go here, never into the source schema",
        "WRITE_OUTPUT = True              # False: compute and show, write no table",
        'TABLE_FORMAT = "delta"'])


def spec(found: dict | None, info: dict, output_schema: str, analysis: str, question: str, needs: str) -> dict:
    if found is None:
        raise PlanInputError(f"{analysis} needs {needs}; they are not in this schema")
    if found["missing"]:
        raise PlanInputError(f"{analysis} is not ready on this data: missing " + "; ".join(found["missing"]))
    if output_schema.lower() in {str(info.get("schema") or "").lower(), "dbo"}:
        raise PlanInputError("output_schema must be a schema of its own, not the source schema or dbo")
    owner = f"{info.get('item_id') or info.get('item_name') or 'lakehouse'}/{info.get('schema') or 'dbo'}/{analysis}"
    return {"analysis": analysis, "name": question, "found": found, "owner": owner, "output_schema": output_schema,
            "source": {"schema": info.get("schema") or "dbo", "schemas_enabled": bool(info.get("schemas_enabled", True)),
                       "item_name": info.get("item_name") or "", "workspace_id": info.get("workspace_id") or "",
                       "item_id": info.get("item_id") or ""}}


def source_text(s: dict, cells: list) -> str:
    src = s["source"]
    return _nb.fabric_source(cells, _nb.notebook_metadata(src["workspace_id"], src["item_id"], src["item_name"]))


def answer(s: dict, cells: list, outputs: tuple, steps: tuple, monday: str) -> dict:
    """analysis_notebook_draft's answer: the steps and the notebook source; creates nothing, runs nothing."""
    tables = [t for t in s["found"]["tables"].values() if t]
    return {"summary": f"{s['analysis']} {s['name']} A notebook that reads {', '.join(tables)} and writes "
                       + " and ".join(f"{s['output_schema']}.{o}" for o in outputs) + "; nothing was created or run",
            "analysis": s["analysis"], "caveats": s["found"]["caveats"], "steps": list(steps), "on_monday": monday,
            "notebook": {"path": "notebook-content.py", "format": "fabricGitSource", "content": source_text(s, cells)},
            "run": ["In Fabric: import the notebook (or paste the cells), attach it to the lakehouse that holds the tables, and run "
                    "it yourself. Krusgraph created nothing and ran nothing on your data.",
                    "The counting is plain Python in the notebook: no model is trained, nothing is forecast, and no library beyond "
                    "Spark is needed."],
            "note": "Unit-tested on invented rows; not yet run in Fabric. It counts what the rows say and leaves the decision to you."}


def write_cell(s: dict, rows: str, **tables: str) -> str:
    """The output cell: the shared helpers, then `rows`, where each {name} of `tables` becomes that table's name."""
    for k, v in tables.items():
        rows = rows.replace("{" + k + "}", py(v))
    return WRITE.format(mark=MARK, owner=py(s["owner"])) + rows


def missing_part(question: str, key_words: str, next_step: str) -> dict:
    return {"question": question, "readiness": "missing", "missing": [key_words], "next_step": next_step}
