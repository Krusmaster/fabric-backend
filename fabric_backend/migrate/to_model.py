"""OSSMIG1 (29 December 2026): from an old platform's semantic layer to a semantic model draft in Fabric. Behind
KRUSGRAPH_MIGRATION_SEMANTIC, and only after Fabric has counted: `semantic_layer.model` in migration_compare's answer and in
the local plan_migration with fabric_schema.

    links      a relationship the file declares, whose count holds, and that a model can carry (one column on each side)
    measures   a metric that is one aggregation of one column of one table, or a row count, in DAX by ossie_check.metrics
               (the column's own type decides: COUNT of a TRUE/FALSE column is COUNTA, MAX of one has no DAX equivalent)
    the rest   listed with the reason, nothing dropped in silence

The draft is semantic_model.draft's, on the landed tables the file names, with these links and these measures and nothing
suggested. It is text: nothing is created. Rows, permissions, pipelines, code and reports are not in a semantic layer's
file, so they do not follow (DOES_NOT_FOLLOW).

A measure is only written when it reads the same rows: a Databricks metric view reads a joined table through its join, so an
order's amount is summed once per line there and once in a model, and such a measure is listed instead. A column
that looks like personal data by its name (privacy.py) gets no measure; the DAX is shown for a person to add."""
from __future__ import annotations

import dataclasses
import re

DOES_NOT_FOLLOW = ("the rows", "permissions and masking", "pipelines and schedules", "code (views, procedures, notebooks)", "reports and dashboards")
MAX_LISTED = 200
_REF = re.compile(r"\w+\(('(?:[^']|'')+')(?:\[((?:[^\]]|\]\])+)\])?\)\Z")


def _agg():
    from ..ossie_check import _ID
    return re.compile(rf"\s*(SUM|AVG|MIN|MAX|COUNT)\s*\(\s*(DISTINCT\s+)?({_ID}(?:\s*\.\s*{_ID})*)\s*\)\s*\Z", re.I), re.compile(_ID)


def _column(rd: dict, mt: dict, parts: list[str], schema, tables: dict) -> tuple[str, str] | str:
    """(dataset, column of its table) for a metric's column, or why there is none: a dataset's own field first, unless the
    table also has another column of that name."""
    from .. import ossie
    from ..ossie_check import _plain
    names_ds = {d["name"].lower(): d for d in rd["datasets"]}
    *path, name = [_plain(p) for p in parts]
    if rd["format"] == "databricks":
        if not path and name.lower() in names_ds["source"]["names"]:
            bits = re.findall(_agg()[1], names_ds["source"]["names"][name.lower()])
            if ".".join(bits) != re.sub(r"\s*\.\s*", ".", names_ds["source"]["names"][name.lower()].strip()):
                return f"its field {name} is computed, not one column"
            t = schema[tables["source"]] if "source" in tables else None
            *path, col = [_plain(b) for b in bits]
            if t is not None and t.has(name) and (path not in ([], ["source"]) or col.lower() != name.lower()):
                return f"{name} is both a field and another column of {t.name}, so which one it means is not read"
            name = col
        if path not in ([], ["source"]):
            return (f"its column is in the joined table {'.'.join(path)}: a metric view reads that table through its join (only rows that join, "
                    "and on the one side once per row that points at it), and a model's measure would read the whole table, so the number may differ")
        return "source", name
    if len(path) > 1:
        return "its column has more than a dataset and a column in its name"
    ds = path[0] if path else mt["dataset"]
    if not ds:
        return "its column does not say which dataset it is of"
    d = names_ds.get(str(ds).lower())
    if d is None:
        return f"no dataset {ds} in the file"
    t = schema[tables[d["name"]]] if d["name"] in tables else None
    expr = d["names"].get(name.lower())
    if expr is None:
        return (d["name"], name) if not d["fields"] else f"{name} is not a field of {d['name']}"
    one = ossie._ident(expr)
    if one is None:
        return f"its field {name} is computed, not one column"
    if rd["format"] == "snowflake" and t is not None and one[0].lower() != name.lower() and t.has(name):
        return f"{name} is both a field and another column of {t.name}, so which one it means is not read"
    return d["name"], one[0]


def measures(readings: list[dict], datasets: list[dict], schema) -> tuple[list[dict], list[dict]]:
    """(measures for semantic_model.draft, the metrics that are not one, each with the reason)."""
    from .. import ossie_check as oc, privacy
    from ..semantic_model import data_type, number_format
    personal = privacy.personal_columns(schema)
    agg, _id = _agg()
    good: list[dict] = []
    bad: list[dict] = []
    for rd in (r for r in readings if r.get("read")):
        tables = {x["dataset"]: x["table"] for x in datasets if x["file"] == rd["file"] and "table" in x}
        matched = {d: {"table": t} for d, t in tables.items()}
        plain = [{"name": d["name"]} for d in rd["datasets"]]
        named = [{"name": d["name"], **({"fields": [f for f in d["fields"] if oc.ossie._ident(f["expression"]["sql"])]} if d["fields"] else {})}
                 for d in rd["datasets"]]
        for mt in rd["metrics"]:
            said = {"file": rd["file"], "metric": mt["name"], "expression": mt["said"][:500]}
            if mt.get("why"):
                bad.append({**said, "why": mt["why"]})
                continue
            docs, m = named, dict(mt)
            if not mt["dax"]:
                a = agg.match(mt["sql"] or "")
                if a:
                    hit = _column(rd, mt, _id.findall(a.group(3)), schema, tables)
                    if isinstance(hit, str):
                        bad.append({**said, "why": hit})
                        continue
                    docs, quoted = plain, '"' + hit[1].replace('"', '""') + '"'
                    m = {**mt, "dataset": hit[0], "sql": f"{a.group(1)}({'DISTINCT ' if a.group(2) else ''}{quoted})"}
            got = oc.metrics(schema, {"datasets": docs, "metrics": [m]}, matched)
            if not got["dax"]:
                bad.append({**said, "why": (got["no_dax_equivalent"] + got["not_read"])[0]["why"]})
                continue
            dax = got["dax"][0]["dax"]
            ref = _REF.match(dax)
            table, col = ref.group(1)[1:-1].replace("''", "'"), (ref.group(2) or "").replace("]]", "]")
            if (table, col) in personal:
                bad.append({**said, "why": f"{table}.{col} looks like personal data by its name ({privacy.RULES.get(personal[(table, col)].get('rule'), 'personal data')}); "
                                           "no measure is written on such a column, and a person can add this one", "dax": dax})
                continue
            kind = data_type(next(c.data_type for c in schema[table].columns if c.name == col)) if col else "int64"
            fn = dax.split("(")[0]
            fmt = "#,0" if fn.startswith(("COUNT", "DISTINCT")) else "yyyy-mm-dd" if kind == "dateTime" else number_format("double" if fn == "AVERAGE" else kind)
            good.append({**said, "name": mt["name"], "table": table, "column": col, "dax": dax, "format": fmt,
                         **({"note": got["dax"][0]["note"]} if got["dax"][0].get("note") else {})})
    return _named(good, bad, schema), bad


def _named(good: list[dict], bad: list[dict], schema) -> list[dict]:
    """A measure's name is its own in a model: not another measure's, nor a table's or a column's."""
    taken = {t.name.lower() for t in schema} | {c.lower() for t in schema for c in t.column_names}
    seen: dict[str, dict] = {}
    same: dict[tuple[str, str], str] = {}
    out = []
    for m in good:
        name = " ".join(re.sub(r"[\x00-\x1f\x7f]+", " ", m["name"]).split())[:128] or m["dax"]
        if name.lower() in taken:
            name = f"{name} (metric)"
            m["note"] = "; ".join([x for x in (m.get("note"), f"named {name}: a table or column has the metric's name") if x])
        first = seen.get(name.lower())
        if first is not None:
            bad.append({k: m[k] for k in ("file", "metric", "expression")} | {
                "why": f"the same measure is in {first['file']}" if first["dax"] == m["dax"] else f"another metric has this name ({first['file']}: {first['dax']})", "dax": m["dax"]})
            continue
        seen[name.lower()] = m
        twin = same.setdefault((m["file"], m["dax"]), m["metric"])
        if twin != m["metric"]:              # in a file another tool wrote, one of them may have had a window or a filter
            m["note"] = "; ".join([x for x in (m.get("note"), f"the same DAX as {twin}: check that the file did not lose a window or a filter") if x])
        out.append({**m, "name": name})
    return out


def _info(item: dict | None, schema) -> dict:
    """What draft needs of the Fabric item (as server._source_inputs builds it), or placeholders the draft names."""
    if not item:
        return {"schema": schema}
    kind = item.get("type") or "Lakehouse"
    return {"item_name": item.get("displayName") or "", "item_kind": kind, "schema": schema, "sql_endpoint": item.get("sql_host") or "",
            "sql_db": item.get("sql_db") or item.get("displayName") or "", "schemas_enabled": item.get("schemas_enabled", kind != "Lakehouse")}


def build(readings: list[dict], layer: dict, datasets: list[dict], p, validation: dict, item: dict | None = None, rich: dict | None = None) -> dict:
    """semantic_layer.model: the draft, what is in it and what is not. `layer` is semantic.status' answer. OSSMIG2
    (KRUSGRAPH_MIGRATION_METRICS): `rich` {execute, dialect, platform}: the metrics are metrics.py's; it gets `good`."""
    from .. import privacy, semantic_model
    tables = list(dict.fromkeys(x["table"] for x in datasets if "table" in x))
    if not tables:
        return {"says": "No semantic model is drafted: no dataset of the file is a landed table.", "tables": [],
                "metrics_not_in_it": measures(readings, datasets, p.schema)[1][:MAX_LISTED], "does_not_follow": list(DOES_NOT_FOLLOW)}
    low = lambda cols: tuple(c.lower() for c in cols)   # noqa: E731
    key = lambda s, cols, t: (s.lower(), low(cols), t.lower())   # noqa: E731
    rels = {key(r.source, r.source_cols, r.target): r for r in p.relationships}
    inside, outside = {}, []
    for e in layer["links"]:
        x = e.get("plan")
        what = {"relationship": e["relationship"], "link": f"{x['source']}({', '.join(x['source_cols'])}) -> {x['target']}" if x else f"{e['from']} -> {e['to']}"}
        rel = rels.get(key(x["source"], x["source_cols"], x["target"])) if x else None
        if e["declared_status"] != "holds":
            outside.append({**what, "why": e.get("says") or e.get("reason")})
        elif rel is None:
            outside.append({**what, "why": "the plan has no such link"})
        elif len(rel.source_cols) > 1:
            outside.append({**what, "why": f"it holds, but a model's relationship has one column on each side and this one has {len(rel.source_cols)}; "
                                           "create_silver_notebook writes one combined key column, and a model on the silver tables relates on it"})
        else:
            inside.setdefault(key(rel.source, rel.source_cols, rel.target), (rel, what))
    label = {r["file"]: r["label"] for r in readings if r.get("read")}
    smaller = dataclasses.replace(p, relationships=[r for r, _ in inside.values()])

    def drafts(good: list[dict]) -> dict:
        return semantic_model.draft(
            smaller, _info(item, p.schema.schema), tables=tables, validation=validation, combined=False,
            declared_measures=[{"table": m["table"], "column": m["column"], "name": m["name"], "expression": m["dax"], "format": m["format"],
                                "why": f"metric {m['metric']} in {m['file']}",
                                "said": m.get("said") or f"Metric {m['metric']} from {m['file']} ({label[m['file']]}), translated by rule"} for m in good])

    more = {}
    if rich is None:
        good, bad = measures(readings, datasets, p.schema)
        drafted = drafts(good)
    else:                                                        # OSSMIG2
        from . import metrics
        got = metrics.for_model(readings, layer, datasets, smaller, rich.get("execute"), drafts, rich.get("dialect") or "tsql", rich.get("platform"))
        good, bad, drafted = got["good"], got["bad"], got["drafted"]
        more = {"descriptions": metrics.add_texts(drafted["parts"], *metrics.texts(readings, datasets, p.schema)),
                **({"counted_for_metrics": got["counted"]} if got["counted"] else {})}
        rich["good"] = good
    s = drafted["summary"]
    idle = {key(x["source"], x["columns"], x["target"]): x["why"] for x in s["inactive"]}
    personal = [f"{t}.{c}" for (t, c) in privacy.personal_columns(p.schema, tables)]
    links = [{**what, "active": k not in idle, **({"why_inactive": idle[k]} if k in idle else {})} for k, (_r, what) in inside.items()]
    out = {
        "says": (f"A semantic model draft on {len(tables)} landed tables: {len(links)} of {len(layer['links'])} declared relationships and "
                 f"{len(good)} of {len(good) + len(bad)} metrics are in it; the others are listed with the reason. Nothing was created."),
        "tables": tables, "links": links, "links_not_in_it": outside[:MAX_LISTED],
        "measures": [{k: m[k] for k in ("metric", "name", "file", "table", *(("expression", "format", "about") if rich is not None else ()), "dax", "note") if m.get(k)} for m in good[:MAX_LISTED]],
        "metrics_not_in_it": bad[:MAX_LISTED],
        "personal_columns": {"columns": personal, "note": "By name only. The columns are in the draft's tables; hide or remove them before you share the model."} if personal else None,
        "does_not_follow": list(DOES_NOT_FOLLOW),
        "use": {"keys": {t: list(p.keys[t][0]) for t in tables if t in p.keys and t in layer["offered"]["keys"]},
                "confirmed": [{"source": r.source, "source_cols": list(r.source_cols), "target": r.target, "target_cols": list(r.target_cols)} for r, _ in inside.values()],
                "how": "create_semantic_model takes these keys, links and tables (dry run first) and suggests its own measures; the measures above are in the draft's files"},
        **more, "parts": drafted["parts"],
    }
    if rich is not None:
        out["use"]["how"] = ("create_semantic_model takes these keys, links and tables, and the same semantic files in `metrics` (dry run first): "
                             "it adds the measures above to the ones it suggests")
    return {k: v for k, v in out.items() if v is not None}


HOW = "detail=\"full\" returns the draft's files (TMDL)"


def short(layer: dict | None, full: bool, fits=None) -> dict | None:
    """The semantic layer with the draft's files only when they are asked for and `fits(it)`; without a draft, as given."""
    model = (layer or {}).get("model")
    if not model or "parts" not in model or (full and (fits is None or fits(layer))):
        return layer
    why = HOW if not full else "the draft's files do not fit this answer: give a file with fewer tables, or use the local server"
    return {**layer, "model": {**{k: v for k, v in model.items() if k != "parts"}, "files": {"names": list(model["parts"]), "note": why}}}
