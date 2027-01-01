"""OSSMIG2 (1 January 2027): the metrics of a semantic layer as measures: ratios, sums of products, filters and metrics that
use other metrics. Behind KRUSGRAPH_MIGRATION_METRICS, off by default, and only together with KRUSGRAPH_MIGRATION_SEMANTIC.

A switch of its own: with the older one on, a metric that is more than one aggregation is listed with the reason, and the
answers, the report and the tools' arguments of a server that already has it on stay as they are, byte for byte.

    semantic.read_file    with the switch on, also the SQL form of a Snowflake semantic view (semantic_ddl.py), and `extra`:
                          what each file says about its metrics, columns and tables beyond the SQL (extras)
    translate             every metric of the read files as DAX (metric_dax.py) or with the reason it is held back
    counted               what has to be counted on the landed rows before a translation holds (two spellings of one text,
                          more than four decimals), and the metrics held back by the count
    add_texts             descriptions of tables and columns into the model's files

Texts. A model's measure, table and column have a description, and a measure a format (TMDL's /// and formatString). Synonyms
have a place of their own in a model, the linguistic schema, which Krusgraph does not write: they stand at the end of the
description ("Also called: ..."), where a person and an agent that reads descriptions see them. A display name becomes the measure's name.
Formats are read from Databricks' page on agent metadata (docs.databricks.com/aws/en/uc-semantics/agent-metadata, read 1
January 2027): number, currency and percentage; a byte format and a short form such as 1.2M have no place and are said."""
from __future__ import annotations

import os
import re

from . import metric_dax as md, semantic
from .metric_sql import Held

ENV = "KRUSGRAPH_MIGRATION_METRICS"
PARAMS = {"create_semantic_model": ("metrics",), "migration_compare": ("by",)}     # not listed, and ignored, with the switch off
MAX_COUNTED = 60                  # columns counted in one call
MAX_TEXT = 1000                   # characters of one description
READ = "1 January 2027"
SOURCES = [
    {"what": "Snowflake: CREATE SEMANTIC VIEW", "source": "https://docs.snowflake.com/en/sql-reference/sql/create-semantic-view", "read": READ},
    {"what": "Snowflake: COUNT_IF", "source": "https://docs.snowflake.com/en/sql-reference/functions/count_if", "read": READ},
    {"what": "Snowflake: arithmetic operators, division", "source": "https://docs.snowflake.com/en/sql-reference/operators-arithmetic", "read": READ},
    {"what": "Databricks: agent metadata in metric views", "source": "https://docs.databricks.com/aws/en/uc-semantics/agent-metadata", "read": READ},
    {"what": "Databricks: joins in metric views", "source": "https://docs.databricks.com/aws/en/uc-semantics/metric-views/joins", "read": READ},
    {"what": "DAX: operators and BLANK", "source": "https://learn.microsoft.com/en-us/dax/dax-operator-reference", "read": READ},
    {"what": "DAX: DIVIDE and the division operator", "source": "https://learn.microsoft.com/en-us/dax/best-practices/dax-divide-function-operator", "read": READ},
    {"what": "Power BI: data types, blanks and text", "source": "https://learn.microsoft.com/en-us/power-bi/connect-data/desktop-data-types", "read": READ},
]


def on(environ=None) -> bool:
    """KRUSGRAPH_MIGRATION_METRICS, and KRUSGRAPH_MIGRATION_SEMANTIC with it. Off by default."""
    env = environ if environ is not None else os.environ
    return env.get(ENV, "").strip().lower() in semantic._ON and semantic.on(env)


def listing(tools: list, environ=None) -> list:
    """tools/list as before with the switch off: the arguments in PARAMS are taken out of a copy of each inputSchema."""
    from ..repo_hints import without
    return tools if on(environ) else without(tools, PARAMS)


# ------------------------------------------------------------------ what a file says beyond the SQL ----------------

def _line(x) -> str:
    return " ".join(re.sub(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]+", " ", str(x if x is not None else "")).split())[:MAX_TEXT]


def _about(x: dict) -> dict:
    """{description, synonyms, name} of one thing in a file, as one line each."""
    ai = x.get("ai_context")
    syn = x.get("synonyms") if x.get("synonyms") else ai.get("synonyms") if isinstance(ai, dict) else None
    out = {"description": _line(x.get("description") or x.get("comment")),
           "synonyms": [s for s in (_line(y) for y in semantic._list(syn) if not isinstance(y, (dict, list))) if s][:20], "display": _line(x.get("display_name"))[:128]}
    return {k: v for k, v in out.items() if v}


def said(about: dict) -> str:
    """One description: the file's own words, then its synonyms."""
    d, syn = about.get("description", "").rstrip("."), about.get("synonyms") or []
    return ". ".join(x for x in (d, f"Also called: {', '.join(syn)}" if syn else "") if x)[:MAX_TEXT]


def extras(fmt: str, doc: dict) -> dict:
    """{"metrics": [{why, private, format, ...} in the order semantic.py lists them], "columns": [(dataset, field or
    column, about)], "tables": {dataset: about}, "filter": a metric view's row filter}."""
    L = semantic._list
    out: dict = {"metrics": [], "columns": [], "tables": {}, "filter": None}
    dicts = lambda x: [y for y in L(x) if isinstance(y, dict)]   # noqa: E731
    if fmt == "snowflake":
        def metric(m: dict) -> None:
            over = [str(x.get("dimension")) for x in dicts(m.get("non_additive_dimensions"))]
            why = (f"it is not added up over {', '.join(over)}" if over else
                   "it says which relationships to use (using_relationships)" if m.get("using_relationships") else None)
            out["metrics"].append({**_about(m), "why": why, "private": str(m.get("access_modifier")).lower() == "private_access"})
        for t in dicts(doc.get("tables")):
            out["tables"][str(t.get("name") or "")] = _about(t)
            out["columns"] += [(str(t.get("name") or ""), str(f.get("name") or ""), _about(f))
                               for k in ("dimensions", "time_dimensions", "facts") for f in dicts(t.get(k))]
            for m in dicts(t.get("metrics")):
                metric(m)
        for m in dicts(doc.get("metrics")):
            metric(m)
    elif fmt == "databricks":
        f = doc.get("filter")
        out["filter"] = None if f in (None, "") else str(f)
        out["columns"] = [("source", str(x.get("name") or ""), _about(x)) for x in dicts(doc.get("fields")) + dicts(doc.get("dimensions"))]
        for m in dicts(doc.get("measures")):
            why = next((f"it is computed over a {k}" for k in ("window", "partition") if m.get(k)), None)
            out["metrics"].append({**_about(m), "why": why, "format": m.get("format")})
    elif fmt == "ossie":
        from .. import ossie
        d = ossie.read(doc)["doc"]
        for t in dicts(d.get("datasets")):
            out["tables"][str(t.get("name") or "")] = _about(t)
            out["columns"] += [(str(t.get("name") or ""), str(f.get("name") or ""), _about(f)) for f in dicts(t.get("fields"))]
            out["metrics"] += [_about(m) for m in dicts(t.get("metrics"))]
        out["metrics"] += [_about(m) for m in dicts(d.get("metrics"))]
    else:                                                         # dbt: its own reader says why a metric is not one aggregation
        from .dbt_manifest import _dicts
        out["metrics"] = [_about({**m, "display_name": None}) for m in _dicts(doc.get("metrics"))]
        for t in _dicts(doc.get("semantic_models")):
            out["tables"][str(t.get("name") or "")] = _about(t)
    return out


_CODE = re.compile(r"[A-Z]{3}\Z")


def format_of(said_format, kind: str) -> tuple[str, str | None]:
    """(the measure's formatString, what of the file's format has no place in it)."""
    from ..semantic_model import DECIMAL, WHOLE
    if kind in ("date", "time"):
        return "yyyy-mm-dd", None
    plain = WHOLE if kind in ("count", "int") else DECIMAL
    if not isinstance(said_format, dict) or not said_format.get("type"):
        return plain, None
    t = str(said_format["type"]).lower()
    if t not in ("number", "currency", "percentage"):
        return plain, f"its format {t} has no place in a model's format"
    d = said_format.get("decimal_places") if isinstance(said_format.get("decimal_places"), dict) else {}
    how, places = str(d.get("type") or "").lower(), str(d.get("places", ""))
    n = min(int(places), 10) if places.isdigit() else None
    dec = ("." + ("0" if how == "exact" else "#") * n if n else "") if how in ("exact", "max") and n is not None else \
        ".##########" if how == "all" else ".00" if t != "number" or kind not in ("count", "int") else ""
    lead = "0" if said_format.get("hide_group_separator") is True else "#,0"
    out, left = lead + dec, []
    if t == "percentage":
        out += "%"
    if t == "currency":
        code = str(said_format.get("currency_code") or "").upper()
        if _CODE.match(code):
            out += " " + "".join("\\" + c for c in code)
        else:
            left.append("its currency code is not three letters")
    if str(said_format.get("abbreviation") or "none").lower() != "none":
        left.append(f"its short form ({_line(said_format['abbreviation'])[:20]}) has no place in a model's format")
    return out, "; ".join(left) or None


# ------------------------------------------------------------------ the metrics ------------------------------------

def _links(layer: dict, rd: dict, fits) -> list[md.Link]:
    """The file's relationships with what the count said of each. fits(plan entry) -> why a model cannot carry it, or None."""
    out = []
    for e in layer["links"]:
        if e["declared_in"] != f"declared in the semantic layer ({rd['label']}, {rd['file']}), not enforced":
            continue
        down = e["cardinality"] == "OneToMany"
        child, parent = (e["to"], e["from"]) if down else (e["from"], e["to"])
        x = e.get("plan")
        if not x:
            cc, pc = (e["to_columns"], e["from_columns"]) if down else (e["from_columns"], e["to_columns"])
            out.append(md.Link(e["relationship"], child, parent, tuple(cc), tuple(pc), False, f"it is not counted ({e.get('reason') or e.get('says') or 'no reason given'})"))
            continue
        why = None
        if e["declared_status"] != "holds":
            why = (f"it does not hold: {e.get('says')}" if e["declared_status"] in ("orphans", "duplicates", "nulls")
                   else f"it is not counted ({e.get('says') or e.get('reason')})")
        why = why or fits(x)
        out.append(md.Link(e["relationship"], child, parent, tuple(x["source_cols"]), tuple(x["target_cols"]), why is None, why or ""))
    return out


def scope_of(rd: dict, layer: dict, datasets: list[dict], schema, fits, platform: str | None = None, only=None) -> md.Scope:
    """What the names of one file mean on the landed tables. only: the tables the model has, or None for all."""
    from .. import privacy
    at = {x["dataset"]: x for x in datasets if x["file"] == rd["file"]}
    out = {}
    for d in rd["datasets"]:
        x = at.get(d["name"]) or {}
        t = schema[x["table"]] if "table" in x else None
        why = x.get("why") or "it is not a landed table"
        if t is not None and only is not None and t.name.lower() not in only:
            t, why = None, f"{t.name} is not one of the tables this model is made of"
        if d["name"].lower() in (k.lower() for k in out):
            t, why = None, f"two tables of the file are named {d['name']}"
            out = {k: {**v, "table": None, "why": why} if k.lower() == d["name"].lower() else v for k, v in out.items()}
            continue
        out[d["name"]] = {"table": t, "why": why, "names": d.get("names") or {}, "only_fields": bool(d["fields"])}
    personal = {k: privacy.RULES.get(v.get("rule"), "personal data") for k, v in privacy.personal_columns(schema).items()}
    metrics = {}
    for mt, x in zip(rd["metrics"], rd["extra"]["metrics"] + [{}] * len(rd["metrics"])):
        why = x.get("why")
        if rd["format"] in ("ossie", "dbt"):
            why = why or mt.get("why")
        if why is None and mt.get("dax"):
            why = "it is written in DAX in the file, and another metric's SQL cannot use that"
        key = (str(mt["dataset"] or "").lower(), mt["name"].lower())
        sql = mt["sql"] if rd["format"] == "dbt" else mt["said"]
        metrics[key] = {"name": mt["name"], "dataset": mt["dataset"], "sql": sql,
                        "why": "several metrics of the file have this name" if key in metrics else why}
    return md.Scope(rd["format"], _true_division(rd, platform), out, metrics, _links(layer, rd, fits), personal, rd["extra"].get("filter"))


def _true_division(rd: dict, platform: str | None) -> bool:
    """Whole / whole keeps its decimals: Snowflake and Databricks say so, and Apache Ossie from 0.3.0.dev0 for its own SQL."""
    if rd["format"] in ("snowflake", "databricks"):
        return True
    if rd["format"] == "dbt":
        return platform in ("snowflake", "databricks")
    dialects = {str(x.get("dialect") or "").upper() for x in rd["defines"]["measures"]} - {"DAX"}
    fine = {"SNOWFLAKE", "DATABRICKS"} | ({"OSSIE_SQL_2026", ""} if rd.get("version") == "0.3.0.dev0" else set())
    return dialects <= fine


def translate(readings: list[dict], layer: dict, datasets: list[dict], schema, fits=lambda x: None, platform: str | None = None,
              only=None) -> tuple[list[dict], list[dict]]:
    """(the measures, the metrics held back with their reason). A measure: {file, metric, expression, name, table, dax,
    format, said, notes, tree: metric_dax.Measure, scope}."""
    good, bad = [], []
    label = {r["file"]: r["label"] for r in readings if r.get("read")}
    for rd in (r for r in readings if r.get("read") and r.get("extra")):
        scope = scope_of(rd, layer, datasets, schema, fits, platform, only)
        given = [m for m in rd["metrics"] if m.get("dax")]
        if given:                                                 # DAX the file itself carries: OSSMIG1's reader, as before
            from . import to_model
            ours = [x for x in datasets if only is None or str(x.get("table", "")).lower() in only]
            g, b = to_model.measures([{**rd, "metrics": given}], ours, schema)
            good += [{**m, "base": None, "tree": None, "scope": scope, "notes": [m["note"]] if m.get("note") else [],
                      "said": f"Metric {m['metric']} from {rd['file']} ({label[rd['file']]}), in DAX in the file"} for m in g]
            bad += b
        for n, mt in enumerate(rd["metrics"]):
            if mt.get("dax"):
                continue
            x = rd["extra"]["metrics"][n] if n < len(rd["extra"]["metrics"]) else {}
            entry = {"file": rd["file"], "metric": mt["name"], "expression": str(mt["said"])[:500]}
            me = scope.metrics.get((str(mt["dataset"] or "").lower(), mt["name"].lower())) or {}
            if x.get("private"):
                bad.append({**entry, "why": "it is private in the semantic view: a helper, used inside the metrics that name it"})
                continue
            if me.get("why"):
                bad.append({**entry, "why": me["why"]})
                continue
            try:
                m = md.translate(scope, me["name"], me["dataset"], me["sql"])
            except Held as e:
                bad.append({**entry, "why": str(e)})
                continue
            fmt, left = format_of(x.get("format"), m.kind)
            about = said(x)
            good.append({**entry, "name": x.get("display") or mt["name"], "table": scope.datasets[m.base]["table"].name, "column": None, "dax": m.dax,
                         "format": fmt, "about": about, "notes": m.notes + ([left] if left else []), "tree": m, "scope": scope,
                         "said": ". ".join(y for y in (about, f"Metric {mt['name']} from {rd['file']} ({label[rd['file']]}), translated by rule") if y)})
    return good, bad


def named(good: list[dict], bad: list[dict], schema) -> list[dict]:
    """The measures with names of their own (to_model._named), and that step's notes among the others."""
    from .to_model import _named
    out = _named([{**m, "note": None} for m in good], bad, schema)
    for m in out:
        if m.get("note"):
            m["notes"] = m["notes"] + [m["note"]]
        m["note"] = "; ".join(m["notes"]) or None
    return out


# ------------------------------------------------------------------ what the rows have to say ----------------------

def count_sql(schema: str, needs: list[tuple[str, str, str]], dialect: str = "tsql") -> str:
    """One row per (what, table, column): how many values stand in the way. Counts only, never a value."""
    q = lambda n: "[" + n.replace("]", "]]") + "]"   # noqa: E731
    parts = []
    for n, (what, table, column) in enumerate(needs):
        c, t = q(column), f"{q(schema)}.{q(table)}"
        if what == "decimals":
            parts.append(f"SELECT {n} AS item, SUM(CASE WHEN {c} <> ROUND({c}, 4) THEN 1 ELSE 0 END) AS n FROM {t}")
            continue
        # a bar after the text keeps its last space in the comparison; the binary collation keeps upper and lower case apart
        exact = f"({c} || '|')" if dialect == "sqlite" else f"CONCAT({c}, '|') COLLATE Latin1_General_100_BIN2_UTF8"
        folded = f"LOWER(RTRIM({c}))" + ("" if dialect == "sqlite" else " COLLATE Latin1_General_100_BIN2_UTF8")
        parts.append(f"SELECT {n} AS item, COUNT(DISTINCT {exact}) - COUNT(DISTINCT {folded}) + "
                     f"COALESCE(SUM(CASE WHEN {exact} LIKE '% |' THEN 1 ELSE 0 END), 0) AS n FROM {t} WHERE {c} IS NOT NULL")
    return "\nUNION ALL\n".join(parts)


_STANDS = {"text": "its rows have texts that differ only in upper and lower case or end with a space, and a model keeps one spelling of those",
           "decimals": "its rows have more than four decimals, and a model keeps four of a decimal column"}


def counted(good: list[dict], bad: list[dict], execute, schema: str, dialect: str = "tsql") -> tuple[list[dict], list[str]]:
    """(the measures that hold on the rows, what was counted). The others go to `bad` with the reason."""
    needs = list(dict.fromkeys(n for m in good if m.get("tree") is not None for n in m["tree"].needs_count))
    if not needs:
        return good, []
    got: dict = {}
    failed = None
    if execute is None:
        failed = "the rows were not read"
    else:
        try:
            for r in execute(count_sql(schema, needs[:MAX_COUNTED], dialect)):
                r = {str(k).lower(): v for k, v in dict(r).items()}
                got[needs[int(r["item"])]] = int(r["n"] or 0)
        except Exception as e:                                    # noqa: BLE001 - not counted is a reason, not a crash
            failed = f"the count failed ({type(e).__name__})"
    out = []
    for m in good:
        mine = m["tree"].needs_count if m.get("tree") is not None else []
        why = next((f"{t}.{c}: {_STANDS[w]} ({got[(w, t, c)]} counted)" for w, t, c in mine if got.get((w, t, c))), None) or \
            next((f"{t}.{c} has to be counted first, and {failed or f'only {MAX_COUNTED} columns are counted in one call'}" for w, t, c in mine if (w, t, c) not in got), None)
        if why:
            bad.append({**{k: m[k] for k in ("file", "metric", "expression")}, "why": why, "dax": m["dax"]})
        else:
            out.append(m)
    return out, [f"{t}.{c}: {'no two spellings of one text' if w == 'text' else 'four decimals or fewer'}" for (w, t, c), n in got.items() if not n]


def for_model(readings: list[dict], layer: dict, datasets: list[dict], p, execute, draft, dialect: str = "tsql", platform: str | None = None,
              only=None) -> dict:
    """{good, bad, counted, drafted}: the metrics translated, counted on the rows, and in a draft where every link they
    need is active. draft(good) -> semantic_model.draft's answer."""
    low = lambda a, cols, b: (a.lower(), tuple(c.lower() for c in cols), b.lower())   # noqa: E731
    there = {low(r.source, r.source_cols, r.target) for r in p.relationships}

    def fits(x: dict) -> str | None:
        if low(x["source"], x["source_cols"], x["target"]) not in there:
            return "the plan has no such link"
        return "it joins on several columns, and a model's relationship has one column on each side" if len(x["source_cols"]) > 1 else None

    good, bad = translate(readings, layer, datasets, p.schema, fits, platform, only)
    good, says = counted(named(good, bad, p.schema), bad, execute, p.schema.schema, dialect)
    while True:
        drafted = draft(good)
        idle = {low(x["source"], x["columns"], x["target"]): x["why"] for x in drafted["summary"]["inactive"]}
        off = []
        for m in good:
            t = m.get("tree")
            if t is None:
                continue
            table = lambda d, m=m: m["scope"].datasets[d]["table"].name   # noqa: E731
            x = next((x for x in t.links if low(table(x.child), x.child_cols, table(x.parent)) in idle), None)
            if x is not None:
                off.append(m)
                bad.append({**{k: m[k] for k in ("file", "metric", "expression")}, "dax": m["dax"],
                            "why": f"it needs {x.said()}, which is not active in the model: {idle[low(table(x.child), x.child_cols, table(x.parent))]}"})
        if not off:
            return {"good": good, "bad": bad, "counted": says, "drafted": drafted}
        good = [m for m in good if m not in off]


# ------------------------------------------------------------------ descriptions in the model's files ---------------

def texts(readings: list[dict], datasets: list[dict], schema) -> tuple[dict, dict]:
    """({table: description}, {(table, column): description}) the files give; the first file that says something wins."""
    tables, cols = {}, {}
    for rd in (r for r in readings if r.get("read") and r.get("extra")):
        at = {x["dataset"]: x["table"] for x in datasets if x["file"] == rd["file"] and "table" in x}
        names = {d["name"]: d.get("names") or {} for d in rd["datasets"]}
        for ds, about in rd["extra"]["tables"].items():
            if ds in at and said(about):
                tables.setdefault(at[ds], said(about))
        for ds, field, about in rd["extra"]["columns"]:
            if not said(about):
                continue
            bits = path = [b.strip().strip('"`') for b in str(names.get(ds, {}).get(field.lower()) or field).split(".")]
            if rd["format"] == "databricks" and len(bits) > 1:    # orders.customers.country: the join's own column
                ds, path = ("source" if bits[-2].lower() == "source" else next((d for d in names if d.lower() == bits[-2].lower()), "")), [bits[-1]]
            elif len(bits) == 2 and bits[0].lower() == ds.lower():
                path = bits[1:]
            if ds in at and len(path) == 1:
                c = next((c.name for c in schema[at[ds]].columns if c.name.lower() == path[0].lower()), None)
                if c:
                    cols.setdefault((at[ds], c), said(about))
    return tables, cols


def add_texts(parts: dict, tables: dict, cols: dict) -> int:
    """Descriptions (///) above the tables and columns that have none in the draft's files; how many were written."""
    from ..semantic_model import one_line, tmdl_name
    n = 0
    for t in sorted({*tables, *(t for t, _ in cols)}):
        key = f"definition/tables/{t}.tmdl"
        if key not in parts:
            continue
        want = {f"\tcolumn {tmdl_name(c)}": d for (tt, c), d in cols.items() if tt == t}
        if t in tables:
            want[f"table {tmdl_name(t)}"] = tables[t]
        out = []
        for line in parts[key].split("\n"):
            d = want.get(line)
            if d and not (out and out[-1].lstrip().startswith("///")):
                out.append(("\t" if line.startswith("\t") else "") + f"/// {one_line(d).rstrip('.')}.")
                n += 1
            out.append(line)
        parts[key] = "\n".join(out)
    return n
