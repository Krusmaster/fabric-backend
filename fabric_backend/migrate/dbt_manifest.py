"""OSSMIG1 (29 December 2026): dbt's semantic layer, read from `target/semantic_manifest.json` (written by `dbt parse`),
in the shape migrate/semantic.py gives every semantic file. Behind KRUSGRAPH_MIGRATION_SEMANTIC, like the other formats.

Where the names come from: the classes that write and read the file, in the package metricflow 0.214.0 on PyPI
(metricflow_semantic_interfaces/implementations: semantic_manifest.py, semantic_model.py, node_relation.py, metric.py,
elements/entity.py, elements/measure.py), read 29 December 2026. dbt is not imported and not needed here.

- a semantic model is a dataset; its table is node_relation's database, schema_name and alias;
- an entity of type primary is the dataset's key and one of type unique another key; an entity that is `foreign` in one
  model and primary or unique in another is a link from the first to the second (primary or unique in both: OneToOne);
- an entity's `expr` may join columns to one text (`order_id || '-' || line_no`), because dbt has no key of several
  columns. It is read as those columns (semantic.joined), and the columns are what is counted. Any other computed entity is listed and not counted;
- a simple metric over one measure is that measure's aggregation. MetricFlow writes COUNT as SUM(CASE WHEN x IS NOT NULL
  THEN 1 ELSE 0 END) in a manifest it has transformed; both spellings are read (semantic.plain_sql). A metric with a
  filter, a window, an offset, a non-additive dimension, or of another type is listed with the reason."""
from __future__ import annotations

SQL = {"sum": "SUM({})", "min": "MIN({})", "max": "MAX({})", "average": "AVG({})", "count": "COUNT({})",
       "count_distinct": "COUNT(DISTINCT {})"}
NO_SQL = {"sum_boolean": "it counts the rows where a TRUE/FALSE expression is true: an aggregation with a condition",
          "median": "a median is not one of the aggregations Krusgraph writes in DAX",
          "percentile": "a percentile (dbt writes a median as one) is not one of the aggregations Krusgraph writes in DAX"}
TYPES = {"ratio": "a ratio of two metrics", "derived": "a formula over other metrics", "cumulative": "a running total over a window of time",
         "conversion": "a conversion between two events"}
_MODEL = {"name", "node_relation", "entities", "dimensions", "measures", "primary_entity"}
_METRIC = {"name", "type", "type_params", "filter"}


def looks(doc) -> bool:
    return isinstance(doc, dict) and isinstance(doc.get("semantic_models"), list) and any(
        isinstance(m, dict) and isinstance(m.get("node_relation"), dict) for m in doc["semantic_models"])


def _dicts(x) -> list[dict]:
    return [v for v in x if isinstance(v, dict)] if isinstance(x, list) else []


def read(doc: dict) -> dict:
    from . import semantic as s
    datasets, defines, dropped, metrics, left = [], {"measures": [], "dimensions": []}, [], [], s.Left()
    left.rest(doc, {"semantic_models", "metrics", "project_configuration"}, "file")
    uses: dict[str, list[dict]] = {}                          # entity -> where it is, in the file's order
    measures: dict[str, dict] = {}
    asked = {str(((m.get("type_params") or {}).get("measure") or {}).get("name") or "").lower() for m in _dicts(doc.get("metrics"))
             if isinstance(m.get("type_params"), dict) and isinstance((m.get("type_params") or {}).get("measure"), dict)}
    named = {str(m.get("name") or "").lower() for m in _dicts(doc.get("metrics"))}
    proxies = []
    for m in _dicts(doc["semantic_models"]):
        name, at = str(m.get("name") or ""), m.get("node_relation") if isinstance(m.get("node_relation"), dict) else {}
        left.rest(m, _MODEL, "semantic models")
        source = ".".join(str(at[k]) for k in ("database", "schema_name", "alias") if at.get(k)) if at.get("alias") else None
        pk, uniques, why_not = [], [], []
        for e in _dicts(m.get("entities")):
            left.rest(e, {"name", "type", "expr"}, "entities")
            en, kind, expr = str(e.get("name") or ""), str(e.get("type") or "").lower(), str(e.get("expr") or e.get("name") or "")
            cols, shape = s.joined(expr)
            uses.setdefault(en, []).append({"dataset": name, "kind": kind, "expr": expr, "cols": cols, "shape": shape})
            if kind == "natural":
                why_not.append((en, [expr], "not counted: a natural entity is a key only within a period of time"))
            elif kind in ("primary", "unique") and not cols:
                why_not.append((en, [expr], f"not counted: the entity {en} is computed ({s.cut(expr)}), not columns of the table"))
            elif kind == "primary":
                pk = pk or cols
            elif kind == "unique":
                uniques.append(cols)
        for d in _dicts(m.get("dimensions")):
            left.rest(d, {"name", "type", "expr"}, "dimensions")
            defines["dimensions"].append(s.defined("time dimension" if str(d.get("type")).lower() == "time" else "dimension", d.get("name"),
                                                   name, str(d.get("expr") or d.get("name") or "")))
        for x in _dicts(m.get("measures")):
            left.rest(x, {"name", "agg", "expr", "agg_params", "non_additive_dimension", "agg_time_dimension", "create_metric"}, "measures")
            measures[str(x.get("name") or "").lower()] = {**x, "_model": name}
            low = str(x.get("name") or "").lower()
            if x.get("create_metric") and low not in named:     # dbt makes a metric of it; a manifest written before that has none
                proxies.append({"name": x.get("name"), "type": "simple", "type_params": {"measure": {"name": x.get("name")}}})
            elif low not in asked and low not in named:
                left.add("measures", "used by no metric")
        datasets.append({"name": name, "source": source, "not_table": "" if source else "it names no table (node_relation)", "primary_key": pk,
                         "unique_keys": uniques, "fields": None, "names": {}, "keys_not_read": why_not})
    for mt in _dicts(doc.get("metrics")) + proxies:
        left.rest(mt, _METRIC, "metrics")
        got = _metric(mt, measures, s)
        metrics.append(got)
        defines["measures"].append(s.defined("metric", mt.get("name"), got["dataset"], got["said"]))
    return {"model": None, "datasets": datasets, "relationships": _links(uses, dropped, s), "defines": defines, "dropped": dropped,
            "metrics": metrics, "left": left.rows(), "notes": [
                "dbt: a link is an entity two semantic models share, from the model where it is foreign to the one where it is primary or unique"]}


def _links(uses: dict, dropped: list, s) -> list[dict]:
    rels = []
    for entity, at in uses.items():
        ones = [u for u in at if u["kind"] in ("primary", "unique")]
        pairs = [(a, b, "ManyToOne") for a in at if a["kind"] == "foreign" for b in ones if a["dataset"] != b["dataset"]]
        pairs += [(a, b, "OneToOne") for i, a in enumerate(ones) for b in ones[i + 1:] if a["dataset"] != b["dataset"]]
        for a, b, card in pairs:
            r = {"name": f"{a['dataset']}__{b['dataset']}__{entity}", "from": a["dataset"], "to": b["dataset"],
                 "from_columns": a["cols"] or [a["expr"]], "to_columns": b["cols"] or [b["expr"]], "cardinality": card,
                 "declared_cardinality": f"the entity {entity}: {a['kind']} in {a['dataset']}, {b['kind']} in {b['dataset']}"}
            if not a["cols"] or not b["cols"]:
                side = a if not a["cols"] else b
                dropped.append({**r, "why": f"not counted: the entity {entity} is computed in {side['dataset']} ({s.cut(side['expr'])}), not columns of the table"})
            elif a["shape"] != b["shape"]:
                dropped.append({**r, "why": f"not counted: the entity {entity} joins its columns in different ways in {a['dataset']} and {b['dataset']}"})
            else:
                if len(a["cols"]) > 1:
                    r["read_as"] = f"{entity} joins these columns to one text; they are counted as a link on the columns"
                rels.append(r)
        if not ones:
            for a in at:
                if a["kind"] == "foreign":
                    dropped.append({"name": f"{a['dataset']}__{entity}", "from": a["dataset"], "to": "", "from_columns": a["cols"] or [a["expr"]], "to_columns": [],
                                    "cardinality": "ManyToOne", "declared_cardinality": None,
                                    "why": f"not counted: no semantic model has the entity {entity} as its primary or unique entity"})
    return rels


def _metric(mt: dict, measures: dict, s) -> dict:
    """{name, dataset, sql, dax, said, why}: `why` when it is more than one aggregation, `said` its text for the list."""
    name, kind = str(mt.get("name") or ""), str(mt.get("type") or "").lower()
    p = mt.get("type_params") if isinstance(mt.get("type_params"), dict) else {}
    out = {"name": name, "dataset": None, "sql": None, "dax": None, "said": kind}
    if kind != "simple":
        parts = [str(x.get("name")) for x in [p.get("numerator"), p.get("denominator"), p.get("measure")] + _dicts(p.get("metrics")) if isinstance(x, dict)]
        said = str(p.get("expr") or "") or (" / " if kind == "ratio" else ", ").join(parts)
        return {**out, "said": f"{kind}: {said}" if said else kind, "why": f"it is {TYPES.get(kind, 'of a type this reader does not know')}, not one aggregation of one column"}
    ref = p.get("measure") if isinstance(p.get("measure"), dict) else {}
    own = p.get("metric_aggregation_params") if isinstance(p.get("metric_aggregation_params"), dict) else None
    m = measures.get(str(ref.get("name") or "").lower())
    if own is not None:                                       # the aggregation on the metric itself (dbt's newer form)
        agg, expr, dataset, rest = own.get("agg"), p.get("expr") or name, own.get("semantic_model"), own
    elif m is not None:
        agg, expr, dataset, rest = m.get("agg"), m.get("expr") or m.get("name"), m["_model"], m
    else:
        return {**out, "why": f"its measure {ref.get('name') or '(none)'} is not in the file"}
    agg, expr = str(agg or "").lower(), str(expr)
    sql = s.plain_sql(SQL[agg].format(expr)) if agg in SQL else None
    out.update(dataset=str(dataset or "") or None, sql=sql, said=sql or f"{agg}({expr})")
    given = [f.get("where_sql_template") for x in (mt.get("filter"), ref.get("filter")) if isinstance(x, dict) for f in _dicts(x.get("where_filters"))]
    if given or mt.get("filter") or ref.get("filter"):
        out["said"] += " where " + " and ".join(str(x) for x in given if x)
        return {**out, "why": "it has a filter on its rows"}
    if rest.get("non_additive_dimension"):
        return {**out, "why": f"it is not added up over {(rest['non_additive_dimension'] or {}).get('name') if isinstance(rest['non_additive_dimension'], dict) else 'a dimension'}"}
    if next((x for x in (p.get("fill_nulls_with"), ref.get("fill_nulls_with")) if x is not None), None) is not None:
        return {**out, "why": "it writes a number where there is no value (fill_nulls_with)"}
    if sql is None:
        return {**out, "why": NO_SQL.get(agg, f"the aggregation {agg or '(none)'} is not one this reader knows")}
    return out
