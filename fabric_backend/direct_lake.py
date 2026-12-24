"""Round DLK1, 22 December 2026: "Is it still Direct Lake?"

Behind the operator switch KRUSGRAPH_DLK1 (off by default; "1", "true", "yes" or "on" switches it on). Off, the
create_semantic_model dry run and verify_build answer byte for byte as before: nothing here is called.

On, both answers carry a `direct_lake` section that says whether the semantic model runs in Direct Lake, and if not,
why. Everything is decided by rules from what Krusgraph already has: the model's TMDL (the draft in the dry run, the
definition read back in verify_build), one read of INFORMATION_SCHEMA.TABLES for the views, and the rows per table the
plan already counted. Nothing here talks to Fabric and nothing changes the model.

What Learn says (read on 22 December 2026):

- Direct Lake overview, https://learn.microsoft.com/en-us/fabric/fundamentals/direct-lake-overview (updated
  17 December 2026): "Direct Lake on SQL analytics endpoints fall back to DirectQuery table storage mode when they
  can't load the data directly from a Delta table, such as when the data source is a SQL view or when the warehouse
  uses SQL-based granular access control. The semantic model property, Direct Lake behavior, controls the fallback
  behavior." Calculated columns on Direct Lake tables: "Not supported" for Direct Lake on SQL. Calculated tables that
  don't reference Direct Lake columns or tables: supported. The guardrails per SKU are GUARDRAILS below. "Direct Lake
  on OneLake doesn't fall back to DirectQuery mode."
- How Direct Lake works, https://learn.microsoft.com/en-us/fabric/fundamentals/direct-lake-how-it-works (updated
  9 September 2026), "When Direct Lake mode is used": no table with SQL RLS, DDM or OLS at the SQL analytics endpoint,
  no table based on an unmaterialized SQL view, no table over a guardrail (Parquet files, row groups, rows), and the
  model refreshed (framed) after the Delta tables were created or changed. "Control fallback with DirectLakeBehavior":
  Automatic (default, falls back silently), DirectLakeOnly (fails with an error; "Use this mode during development"),
  DirectQueryOnly.
- DirectLakeBehavior Enum, https://learn.microsoft.com/en-us/dotnet/api/microsoft.analysisservices.tabular.directlakebehavior
  (Automatic 0, DirectLakeOnly 1, DirectQueryOnly 2; compatibility level 1604 or above), the TOM property
  Model.DirectLakeBehavior.
- TMDL overview, https://learn.microsoft.com/en-us/analysis-services/tmdl/tmdl-overview: "Every TMDL object exposes the
  same properties as TOM", written in camelCase ("Object types, Keywords, Enum values"), read case-insensitively. So
  the TMDL line is `directLakeBehavior: directLakeOnly` under `model Model` in definition/model.tmdl; no Learn page
  shows that line literally, which is why it is read without regard to case. Absent, the value is Automatic.

Where the sources disagree:

1. Object-level security at the SQL analytics endpoint. The overview's comparison table says Direct Lake on SQL
   supports it "but might produce errors when permission is denied" (no fallback); "How Direct Lake works" lists it as
   a fallback cause. Krusgraph reads no endpoint security, so neither reading changes an answer here; it is said as not
   checked.
2. A table over a guardrail. The overview says the guardrails other than model size "are evaluated per query"; "How
   Direct Lake works" says "A single table that exceeds any guardrail limit prevents Direct Lake mode for the entire
   model." This module follows the second, the stricter: a table over the rows limit is said to keep the whole model
   out of Direct Lake on that capacity.

Not checked, said so in every answer: row-level security, dynamic data masking and object-level security set in the
SQL analytics endpoint (the reads Krusgraph already does include no security policy), Parquet files and row groups per
table (out of scope), and the capacity's SKU (it needs Capacity.Read.All, which Krusgraph does not ask for; every SKU's
limit is shown instead).
"""
from __future__ import annotations

import os
import re

ENV = "KRUSGRAPH_DLK1"
_ON = {"1", "true", "yes", "on"}

LEARN = {
    "overview": "https://learn.microsoft.com/en-us/fabric/fundamentals/direct-lake-overview",
    "how_it_works": "https://learn.microsoft.com/en-us/fabric/fundamentals/direct-lake-how-it-works",
    "behavior": "https://learn.microsoft.com/en-us/dotnet/api/microsoft.analysisservices.tabular.directlakebehavior",
    "tmdl": "https://learn.microsoft.com/en-us/analysis-services/tmdl/tmdl-overview",
}

# Direct Lake overview, "Fabric capacity requirements" (updated 17 December 2026): SKU, Parquet files per table, row
# groups per table, rows per table (millions). Files and row groups are kept for the record only: not counted here.
GUARDRAILS = (
    ("F2", 1_000, 1_000, 300), ("F4", 1_000, 1_000, 300), ("F8", 1_000, 1_000, 300), ("F16", 1_000, 1_000, 300),
    ("F32", 1_000, 1_000, 300), ("F64/FT1/P1", 5_000, 5_000, 1_500), ("F128/P2", 5_000, 5_000, 3_000),
    ("F256/P3", 5_000, 5_000, 6_000), ("F512/P4", 10_000, 10_000, 12_000), ("F1024/P5", 10_000, 10_000, 24_000),
    ("F2048", 10_000, 10_000, 24_000), ("F4096", 10_000, 10_000, 24_000), ("F8192", 10_000, 10_000, 24_000),
)

VIEWS_SQL = "SELECT TABLE_SCHEMA, TABLE_NAME FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_TYPE = 'VIEW'"

BEHAVIORS = {"automatic": "Automatic", "directlakeonly": "DirectLakeOnly", "directqueryonly": "DirectQueryOnly"}

NO_BLOCKER = "Direct Lake, no blocker"

NOT_CHECKED = [
    "Row-level security, dynamic data masking and object-level security set in the SQL analytics endpoint: not checked. "
    "Krusgraph's reads include no security policy of the endpoint; each makes Direct Lake on SQL fall back to DirectQuery "
    "(How Direct Lake works). Security set in the model (its roles) does not.",
    "Parquet files and row groups per table: not counted.",
    "The capacity's SKU: not read (it needs Capacity.Read.All, which Krusgraph does not ask for); the rows limit of every "
    "SKU is shown, so you can read off yours.",
]

SNIPPET = ("model Model\n"
           "\tdirectLakeBehavior: directLakeOnly\n")
SUGGESTION = {
    "said": ("While you test, set the model to fail instead of falling back: with DirectLakeOnly a query that cannot run in "
             "Direct Lake fails with an error, so a fallback is seen at once (How Direct Lake works: \"Use this mode during "
             "development\"). Set it back to Automatic for production. Krusgraph does not change the model: copy the line "
             "into definition/model.tmdl under `model Model`, or set Direct Lake behavior in the model's Properties pane."),
    "tmdl": SNIPPET,
    "tom": "database.Model.DirectLakeBehavior = DirectLakeBehavior.DirectLakeOnly;",
    "check": "EVALUATE TABLETRAITS()  -- [DirectLakeFallbackInfo] is None for a table in Direct Lake",
    "learn": LEARN["how_it_works"],
}


def on(environ=None) -> bool:
    """KRUSGRAPH_DLK1, read at every call."""
    return (os.environ if environ is None else environ).get(ENV, "").strip().lower() in _ON


# ------------------------------------------------------------------ reading TMDL --------------------------------------

def _name(text: str) -> str:
    """A TMDL object name: 'Order Date' (quotes doubled inside) or a bare word."""
    text = text.strip()
    if text.startswith("'"):
        out, i = [], 1
        while i < len(text):
            if text[i] == "'":
                if text[i + 1:i + 2] == "'":
                    out.append("'")
                    i += 2
                    continue
                return "".join(out)
            out.append(text[i])
            i += 1
        return "".join(out)
    return re.split(r"\s|=", text, maxsplit=1)[0]


def _after_name(text: str) -> str:
    """What follows an object's name on its declaration line."""
    text = text.strip()
    if text.startswith("'"):
        i = 1
        while i < len(text):
            if text[i] == "'":
                if text[i + 1:i + 2] == "'":
                    i += 2
                    continue
                return text[i + 1:]
            i += 1
        return ""
    parts = re.split(r"(?=\s|=)", text, maxsplit=1)
    return parts[1] if len(parts) > 1 else ""


def _indent(line: str) -> int:
    expanded = line.replace("    ", "\t")
    return len(expanded) - len(expanded.lstrip("\t"))


def tables(parts: dict) -> list[dict]:
    """The model's tables from its TMDL parts: [{name, partitions: [{name, kind, mode, entity, schema, source}],
    calculated_columns: [names]}]. Kinds as TMDL writes them: entity (Direct Lake), m, calculated."""
    out = []
    for path, text in sorted((parts or {}).items()):
        if not (path.startswith("definition/tables/") and path.endswith(".tmdl")) or not isinstance(text, str):
            continue
        table, part = None, None
        for raw in text.splitlines():
            line = raw.rstrip()
            if not line.strip() or line.strip().startswith("///"):
                continue
            level, body = _indent(line), line.strip()
            if level == 0 and re.match(r"(?i)^table\s", body):
                table = {"name": _name(body[5:]), "partitions": [], "calculated_columns": []}
                out.append(table)
                part = None
                continue
            if table is None:
                continue
            if level == 1:
                part = None
                m = re.match(r"(?i)^(column|partition)\s+(.*)$", body)
                if not m:
                    continue
                rest = _after_name(m.group(2)).strip()
                if m.group(1).lower() == "column":
                    if rest.startswith("="):                    # a column with a DAX expression: a calculated column
                        table["calculated_columns"].append(_name(m.group(2)))
                else:
                    part = {"name": _name(m.group(2)), "kind": rest.lstrip("=").strip().lower(), "mode": "", "entity": "",
                            "schema": "", "source": ""}
                    table["partitions"].append(part)
                continue
            if part is not None and level >= 2:
                m = re.match(r"(?i)^(mode|entityName|schemaName)\s*:\s*(.*)$", body)
                if m:
                    key = {"mode": "mode", "entityname": "entity", "schemaname": "schema"}[m.group(1).lower()]
                    part[key] = m.group(2).strip().strip('"')
                elif re.match(r"(?i)^source\s*=", body):
                    part["source"] += body.split("=", 1)[1].strip()
                elif part["kind"] == "calculated":
                    part["source"] += " " + body
    return out


def behavior(parts: dict) -> dict:
    """The model's DirectLakeBehavior read from definition/model.tmdl: {value, set, said}."""
    text = (parts or {}).get("definition/model.tmdl") or ""
    in_model = False
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line.strip():
            continue
        if _indent(line) == 0:
            in_model = bool(re.match(r"(?i)^model\s", line.strip()))
            continue
        m = re.match(r"(?i)^directLakeBehavior\s*:\s*(\w+)", line.strip())
        if in_model and m:
            value = BEHAVIORS.get(m.group(1).lower(), m.group(1))
            return {"value": value, "set": True, "property": "directLakeBehavior",
                    "said": f"Direct Lake behavior: {value} (directLakeBehavior: {m.group(1)} in definition/model.tmdl)."}
    return {"value": "Automatic", "set": False, "property": "directLakeBehavior",
            "said": "Direct Lake behavior: Automatic, the default (no directLakeBehavior line in definition/model.tmdl): a query "
                    "that cannot run in Direct Lake falls back to DirectQuery without an error."}


def flavour(parts: dict) -> str:
    """'sql' (Sql.Database in a shared expression: Direct Lake on SQL), 'onelake' (AzureStorage.DataLake) or ''."""
    text = (parts or {}).get("definition/expressions.tmdl") or ""
    if re.search(r"(?i)AzureStorage\.DataLake", text):
        return "onelake"
    if re.search(r"(?i)Sql\.Database", text):
        return "sql"
    return ""


# ------------------------------------------------------------------ the checks ----------------------------------------

def _fmt(n: int) -> str:
    return f"{n:,}".replace(",", " ")


def sizes(rows: dict, model_tables: list[dict]) -> list[dict]:
    """Rows per Direct Lake table against the rows limit of every SKU: [{table, rows, smallest_sku, over}] or rows None
    when the plan has not counted them. `rows` maps a source table name (any case) to its row count."""
    by = {str(k).lower(): v for k, v in (rows or {}).items() if v is not None}
    out = []
    for t in model_tables:
        dl = [x for x in t["partitions"] if x["mode"].lower() == "directlake"]
        if not dl:
            continue
        keys = [t["name"].lower()] + [x["entity"].lower() for x in dl if x["entity"]]
        n = next((by[k] for k in keys if k in by), None)
        if n is None:
            out.append({"table": t["name"], "rows": None, "said": f"{t['name']}: rows not counted."})
            continue
        n = int(n)
        fits = [sku for sku, _f, _g, limit in GUARDRAILS if n <= limit * 1_000_000]
        smallest = fits[0] if fits else None
        over = [sku for sku, _f, _g, limit in GUARDRAILS if n > limit * 1_000_000]
        said = (f"{t['name']}: {_fmt(n)} rows, within the rows limit of every SKU." if not over else
                f"{t['name']}: {_fmt(n)} rows, over the rows limit on {', '.join(over)}; it needs {smallest} or larger."
                if smallest else f"{t['name']}: {_fmt(n)} rows, over the rows limit of every SKU.")
        out.append({"table": t["name"], "rows": n, "smallest_sku": smallest, "over": over, "said": said})
    return out


def _views_hit(model_tables: list[dict], views) -> list[dict]:
    names = {(str(s or "").lower(), str(v).lower()) for s, v in views}
    bare = {v for _s, v in names}
    out = []
    for t in model_tables:
        for x in t["partitions"]:
            if x["mode"].lower() != "directlake" or not x["entity"]:
                continue
            ent = x["entity"].lower()
            if ((x["schema"].lower(), ent) in names) if x["schema"] else (ent in bare):
                where = f"{x['schema']}.{x['entity']}" if x["schema"] else x["entity"]
                out.append({"table": t["name"], "view": where})
    return out


def _calc_tables_on_dl(model_tables: list[dict]) -> list[str]:
    """Calculated tables whose DAX names a Direct Lake table: not supported in Direct Lake on SQL."""
    dl = {t["name"].lower() for t in model_tables if any(x["mode"].lower() == "directlake" for x in t["partitions"])}
    out = []
    for t in model_tables:
        for x in t["partitions"]:
            if x["kind"] != "calculated":
                continue
            refs = {m.lower() for m in re.findall(r"'((?:[^']|'')+)'", x["source"])}
            refs |= {m.lower() for m in re.findall(r"\b([A-Za-z_][\w]*)\s*\[", x["source"])}
            if refs & dl:
                out.append(t["name"])
    return out


def _rows_limit_table() -> list[dict]:
    return [{"sku": sku, "rows_per_table_millions": limit} for sku, _f, _g, limit in GUARDRAILS]


def check(parts: dict, views=None, rows: dict | None = None, views_not_read: str | None = None,
          not_framed: str | None = None, stage: str = "dry run") -> dict:
    """The `direct_lake` section. `views`: (schema, name) pairs of the endpoint's views, None when not read (then
    `views_not_read` says why). `rows`: rows per source table as the plan counted them. `not_framed`: verify_build's
    refresh finding when the model was never refreshed (framing is a condition of Direct Lake). `stage` is "dry run" or
    "verify"."""
    model_tables = tables(parts)
    kind = flavour(parts)
    warnings: list[dict] = []
    beh = behavior(parts)
    if kind != "onelake":
        if views is not None:
            for hit in _views_hit(model_tables, views):
                warnings.append({"warning": "view", "table": hit["table"],
                                 "said": f"{hit['table']} reads {hit['view']}, a view in the SQL analytics endpoint: Direct Lake on "
                                         "SQL answers it through DirectQuery. Materialize it as a Delta table (a materialized "
                                         "lake view, or a table), or accept DirectQuery for it."})
        for t in model_tables:
            for c in t["calculated_columns"]:
                if any(x["mode"].lower() == "directlake" for x in t["partitions"]):
                    warnings.append({"warning": "calculated_column", "table": t["name"], "column": c,
                                     "said": f"{t['name']}[{c}] is a calculated column on a Direct Lake table: Direct Lake on SQL "
                                             "does not support it. Compute the column in the lakehouse instead."})
        for name in _calc_tables_on_dl(model_tables):
            warnings.append({"warning": "calculated_table", "table": name,
                             "said": f"{name} is a calculated table that references a Direct Lake table: Direct Lake on SQL does "
                                     "not support it."})
    size = sizes(rows or {}, model_tables)
    for s in size:
        if s.get("over"):
            warnings.append({"warning": "rows_guardrail", "table": s["table"], "rows": s["rows"], "over": s["over"],
                             "said": s["said"] + " On those SKUs one table over a guardrail keeps the whole model out of "
                                                 "Direct Lake (How Direct Lake works)."})
    if not_framed:
        warnings.append({"warning": "not_framed", "said": not_framed})
    if beh["value"] == "DirectQueryOnly":
        verdict, runs = "Not Direct Lake: the model is set to DirectQuery only", "no"
    elif warnings and all(w["warning"] == "rows_guardrail" for w in warnings):
        need = max((s["smallest_sku"] for s in size if s.get("over") and s.get("smallest_sku")),
                   key=lambda k: [g[0] for g in GUARDRAILS].index(k), default=None)
        verdict = (f"Direct Lake on {need} or larger, no other blocker; on a smaller capacity not: "
                   if need else "Not Direct Lake on any capacity: ") + "; ".join(
            f"{w['table']} ({_fmt(w['rows'])} rows)" for w in warnings)
        runs = "depends_on_sku"
    elif warnings:
        verdict = ("Not Direct Lake for the tables named: " if beh["value"] == "Automatic"
                   else "Queries on the tables named fail (DirectLakeOnly): ") + "; ".join(
            w.get("table", "the model") + f" ({w['warning'].replace('_', ' ')})" for w in warnings)
        runs = "falls_back" if beh["value"] == "Automatic" else "fails"
    else:
        verdict, runs = NO_BLOCKER, "yes"
    if kind == "onelake":
        beh = {**beh, "said": beh["said"] + " It applies only to Direct Lake on SQL: this model reads OneLake, which never "
                                             "falls back to DirectQuery."}
    out = {"verdict": verdict, "runs_in_direct_lake": runs, "storage": {"sql": "Direct Lake on SQL", "onelake": "Direct Lake on OneLake"}.get(kind, "not told"),
           "warnings": warnings, "behavior": beh, "sizes": size,
           "rows_limit_per_sku": _rows_limit_table(), "not_checked": list(NOT_CHECKED)}
    if views is None and kind != "onelake":
        out["not_checked"].insert(0, f"Views: not read ({views_not_read or 'no connection to the SQL analytics endpoint'}).")
    if runs != "yes" or not beh["set"] or beh["value"] != "DirectLakeOnly":
        out["suggestion"] = dict(SUGGESTION)
    out["said"] = (f"Direct Lake ({stage}): {verdict}. " + beh["said"]
                   + "".join(" " + w["said"] for w in warnings))
    out["learn"] = [LEARN["overview"], LEARN["how_it_works"], LEARN["behavior"]]
    return out


def rows_of(p) -> dict:
    """The rows per table the plan already counted: the row profile's key counts (F2) and the keys checked against the
    rows (n221). Tables never counted are absent."""
    out: dict = {}
    for t, c in ((getattr(p, "profile", None) or {}).get("key_counts") or {}).items():
        if isinstance(c, dict) and c.get("rows") is not None:
            out[t] = c["rows"]
    for t, c in (getattr(p, "checked_keys", None) or {}).items():
        if isinstance(c, dict) and c.get("rows") is not None:
            out.setdefault(t, c["rows"])
    return out


def views_from(rows) -> list[tuple[str, str]]:
    """VIEWS_SQL rows (dicts or tuples) as (schema, name) pairs."""
    out = []
    for r in rows or []:
        if isinstance(r, dict):
            low = {str(k).lower(): v for k, v in r.items()}
            out.append((str(low.get("table_schema") or ""), str(low.get("table_name") or "")))
        else:
            out.append((str(r[0] or ""), str(r[1])))
    return out
